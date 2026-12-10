package de.krichel.cammello

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.Looper
import android.os.PowerManager
import de.krichel.cammello.core.UploadPlan
import de.krichel.cammello.data.Db
import de.krichel.cammello.data.MediaRepo
import de.krichel.cammello.data.Prefs
import de.krichel.cammello.net.ApiError
import de.krichel.cammello.net.CommonsApi
import de.krichel.cammello.net.UploadSource
import java.io.IOException

/**
 * The upload run as a foreground service, so it keeps going with the screen
 * off or the app in the background. Same order as the desktop worker:
 * journal mark BEFORE the request, upload, then structured data and purge,
 * galleries once at the end. A failed SDC call never turns an upload that
 * reached Commons into a failure.
 */
class UploadService : Service() {

    /** What the activity hands over; the service reads it once at start. */
    object Job {
        var batch: UploadPlan.Batch? = null
        var files: List<UploadPlan.FileItem> = emptyList()
        var ignoreWarnings = false
        var skipDone = true
    }

    /** Progress for the screen. Called on the main thread. */
    interface Listener {
        fun onProgress(index: Int, total: Int, name: String, status: String)
        fun onLog(line: String)
        fun onFinished(summary: String)
    }

    companion object {
        const val CHANNEL = "uploads"
        const val ACTION_CANCEL = "de.krichel.cammello.CANCEL"
        @Volatile var running = false
        @Volatile var listener: Listener? = null
        val log = ArrayList<String>()
        private val main = Handler(Looper.getMainLooper())

        fun post(block: (Listener) -> Unit) { main.post { listener?.let(block) } }

        fun addLog(line: String) {
            val stamped = java.text.SimpleDateFormat("HH:mm:ss", java.util.Locale.ROOT).format(java.util.Date()) + "  " + line
            synchronized(log) { log.add(stamped); if (log.size > 2000) log.subList(0, 500).clear() }
            post { it.onLog(stamped) }
        }
    }

    private var worker: Thread? = null
    private var api: CommonsApi? = null
    @Volatile private var cancelled = false
    private var wake: PowerManager.WakeLock? = null

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == ACTION_CANCEL) {
            cancelled = true
            api?.cancelled = true
            addLog(Txt.t("Cancel requested - the file in progress is finished first."))
            return START_NOT_STICKY
        }
        if (running) return START_NOT_STICKY
        val batch = Job.batch ?: run { stopSelf(); return START_NOT_STICKY }
        val files = Job.files
        running = true
        cancelled = false
        startForegroundCompat(notification(Txt.t("Preparing upload…"), 0, files.size))
        wake = (getSystemService(Context.POWER_SERVICE) as PowerManager)
            .newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "cammello:upload").apply { acquire(6 * 60 * 60 * 1000L) }
        worker = Thread({ run(batch, files) }, "upload").also { it.start() }
        return START_NOT_STICKY
    }

    private fun startForegroundCompat(n: Notification) {
        if (Build.VERSION.SDK_INT >= 29) startForeground(1, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC)
        else startForeground(1, n)
    }

    private fun notification(text: String, done: Int, total: Int): Notification {
        val nm = getSystemService(NotificationManager::class.java)
        if (Build.VERSION.SDK_INT >= 26 && nm.getNotificationChannel(CHANNEL) == null)
            nm.createNotificationChannel(NotificationChannel(CHANNEL, Txt.t("Uploads"), NotificationManager.IMPORTANCE_LOW))
        val open = PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java)
            .addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP), PendingIntent.FLAG_IMMUTABLE)
        val cancel = PendingIntent.getService(this, 1, Intent(this, UploadService::class.java).setAction(ACTION_CANCEL),
            PendingIntent.FLAG_IMMUTABLE)
        val b = if (Build.VERSION.SDK_INT >= 26) Notification.Builder(this, CHANNEL) else @Suppress("DEPRECATION") Notification.Builder(this)
        return b.setSmallIcon(android.R.drawable.stat_sys_upload)
            .setContentTitle("Cammello").setContentText(text).setContentIntent(open)
            .setOngoing(running).setOnlyAlertOnce(true)
            .setProgress(total, done, total == 0)
            .apply { if (running) addAction(Notification.Action.Builder(null, Txt.t("Cancel"), cancel).build()) }
            .build()
    }

    private fun notify(text: String, done: Int, total: Int) {
        getSystemService(NotificationManager::class.java).notify(1, notification(text, done, total))
    }

    private fun run(batch: UploadPlan.Batch, files: List<UploadPlan.FileItem>) {
        val prefs = Prefs(this)
        val db = Db(this)
        val media = MediaRepo(this)
        val a = CommonsApi(prefs.tokenSource, { addLog(it) })
        api = a
        val runId = System.currentTimeMillis()
        val galleries = LinkedHashMap<String, MutableList<Pair<String, String>>>()
        var ok = 0; var sdcFailures = 0; var unreadable = 0; var failed = 0; var skipped = 0
        var cancelledAt = -1
        val done = if (Job.skipDone) db.doneUris() else emptySet()
        addLog("=== Upload run started: ${files.size} file(s) ===")
        try {
            a.whoami().let { addLog("Signed in as $it.") }
        } catch (e: Exception) {
            addLog("✗ ${e.message}")
            finish(Txt.t("Not signed in or no connection: ") + e.message)
            return
        }
        for ((i, f) in files.withIndex()) {
            if (cancelled) { cancelledAt = i; break }
            var name = f.targetName.ifBlank { f.sourceName }
            post { it.onProgress(i, files.size, name, Txt.t("Uploading…")) }
            notify("${i + 1}/${files.size}  $name", i, files.size)
            if (f.uri in done) {
                skipped++
                addLog("Skipped (already uploaded according to the journal): ${f.sourceName}")
                post { it.onProgress(i, files.size, name, "↷ " + Txt.t("Already uploaded")) }
                continue
            }
            var jid = -1L
            val prepared: UploadPlan.Prepared
            try {
                prepared = UploadPlan.prepare(batch, f) { titles -> a.existingPages(titles) }
                name = prepared.filename
                prepared.notes.forEach { addLog("$name: $it") }
                jid = db.journalAdd(runId, f.uri, name, Db.IN_FLIGHT)
                val size = media.size(f.uri)
                if (size < 0) throw IOException("cannot read the file size")
                val src = UploadSource(f.sourceName, size) { media.open(f.uri) }
                a.upload(name, src, prepared.wikitext, Job.ignoreWarnings) { sent, total ->
                    val pct = if (total > 0) (sent * 100 / total).toInt() else 0
                    post { it.onProgress(i, files.size, name, "${Txt.t("Uploading…")} $pct %") }
                }
            } catch (e: IOException) {
                unreadable++
                addLog("✗ Cannot read \"${f.sourceName}\": ${e.message}")
                if (jid >= 0) db.journalSet(jid, Db.UNREADABLE, error = e.message ?: "")
                else db.journalAdd(runId, f.uri, name, Db.UNREADABLE, e.message ?: "")
                post { it.onProgress(i, files.size, name, "✗ " + Txt.t("Unreadable")) }
                continue
            } catch (e: Exception) {
                failed++
                val msg = e.message ?: e.javaClass.simpleName
                addLog("✗ Error for \"$name\": $msg")
                if (jid >= 0) db.journalSet(jid, Db.FAILED, error = msg)
                else db.journalAdd(runId, f.uri, name, Db.FAILED, msg)
                post { it.onProgress(i, files.size, name, "✗ $msg") }
                continue
            }
            // From here on the file EXISTS on Commons.
            var sdcOk = true
            try {
                val payload = UploadPlan.sdcPayload(prepared.labels, prepared.claims)
                if (payload != null) {
                    a.clearToken()
                    val pid = a.pageId(name)
                    if (pid != null) {
                        a.setStructuredData(pid, payload)
                        if (prepared.claims.any { it.first == "P180" }) a.purge("File:$name")
                    } else addLog("SDC skipped: no page id for \"$name\".")
                }
                prepared.galleryPage?.let { galleries.getOrPut(it) { mutableListOf() }.add(name to prepared.galleryCaption) }
                db.journalSet(jid, Db.DONE, gallery = prepared.galleryPage ?: "", caption = prepared.galleryCaption)
            } catch (e: Exception) {
                sdcOk = false; sdcFailures++
                val msg = (e as? ApiError)?.message ?: e.toString()
                addLog("Uploaded \"$name\", but structured data failed: $msg")
                db.journalSet(jid, Db.DONE, error = "SDC: $msg")
            }
            ok++
            post { it.onProgress(i, files.size, name, "✓ " + Txt.t(if (sdcOk) "Done" else "Uploaded (SDC failed)")) }
        }
        for ((page, entries) in galleries) {
            try { a.updateGallery(page, entries) } catch (e: Exception) { addLog("✗ Gallery error ($page): ${e.message}") }
        }
        val total = files.size
        val sdcNote = if (sdcFailures > 0) " " + Txt.t("{n} of them without structured data.").replace("{n}", "$sdcFailures") else ""
        val summary = if (cancelledAt >= 0)
            Txt.t("Cancelled: {ok}/{total} file(s) uploaded, {skipped} not started.")
                .replace("{ok}", "$ok").replace("{total}", "$total").replace("{skipped}", "${total - cancelledAt}") + sdcNote
        else {
            var s = Txt.t("Done: {ok}/{total} file(s) uploaded.").replace("{ok}", "$ok").replace("{total}", "$total") + sdcNote
            if (failed > 0) s += " " + Txt.t("{n} failed (see the log).").replace("{n}", "$failed")
            if (unreadable > 0) s += " " + Txt.t("{n} could not be read.").replace("{n}", "$unreadable")
            if (skipped > 0) s += " " + Txt.t("{n} skipped (already uploaded).").replace("{n}", "$skipped")
            s
        }
        addLog("=== $summary ===")
        finish(summary)
    }

    private fun finish(summary: String) {
        running = false
        try { wake?.release() } catch (_: Exception) {}
        post { it.onFinished(summary) }
        if (Build.VERSION.SDK_INT >= 24) stopForeground(STOP_FOREGROUND_DETACH) else @Suppress("DEPRECATION") stopForeground(false)
        notify(summary, 1, 1)
        stopSelf()
    }
}
