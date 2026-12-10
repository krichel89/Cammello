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
import de.krichel.cammello.data.Prefs
import de.krichel.cammello.net.CommonsApi
import de.krichel.cammello.net.OAuth

/**
 * Keeps the sign-in alive while the browser is in front. Without a
 * foreground service Android freezes (or kills) the app as soon as the
 * browser takes over, so nobody answers the redirect to 127.0.0.1:8127 and
 * the browser shows a network error. The service owns the loopback catcher,
 * the PKCE verifier and the token exchange, so it also survives the
 * activity being destroyed meanwhile.
 */
class SignInService : Service() {

    companion object {
        private const val CHANNEL = "signin"
        private const val NOTE_ID = 2
        private const val TIMEOUT_MS = 10 * 60 * 1000L
        private const val EXTRA_URL = "url"

        @Volatile var running = false
            private set
        @Volatile private var verifier = ""
        @Volatile private var state = ""
        @Volatile private var catcher: OAuth.Catcher? = null
        @Volatile private var instance: SignInService? = null
        private val main = Handler(Looper.getMainLooper())

        /** Called on the main thread with the result line once the sign-in ends. */
        @Volatile var onResult: ((String) -> Unit)? = null

        /**
         * Starts the catcher in a foreground service and returns the address
         * the caller opens in the browser. The activity opens it itself: a
         * service may not start activities from the background.
         */
        fun begin(ctx: Context): String {
            stop(ctx)
            val st = OAuth.randomString(32)
            val (v, challenge) = OAuth.makePkce()
            state = st
            verifier = v
            val i = Intent(ctx, SignInService::class.java).putExtra(EXTRA_URL, "1")
            if (Build.VERSION.SDK_INT >= 26) ctx.startForegroundService(i) else ctx.startService(i)
            return OAuth.authorizeUrl(st, challenge)
        }

        fun stop(ctx: Context) {
            catcher?.stop(); catcher = null
            ctx.stopService(Intent(ctx, SignInService::class.java))
        }

        /** Manual fallback: the whole address from the browser's address bar. Returns an error or null. */
        fun paste(ctx: Context, text: String): String? {
            val st = OAuth.query(text)["state"]
            if (st != null && st != state) return Txt.t("This answer does not belong to the running sign-in.")
            val code = OAuth.codeFromInput(text)
            if (code.isEmpty() || verifier.isEmpty()) return Txt.t("No code found - start the sign-in first.")
            catcher?.stop(); catcher = null
            exchange(ctx.applicationContext, code)
            return null
        }

        private fun exchange(ctx: Context, code: String) {
            val v = verifier
            verifier = ""  // a code can be redeemed once; a second callback must not retry it
            if (v.isEmpty()) return
            Thread({
                val prefs = Prefs(ctx)
                val msg = try {
                    prefs.saveTokens(OAuth.exchangeCode(code, v))
                    val name = CommonsApi(prefs.tokenSource).whoami()
                    prefs.username = name
                    Txt.t("Signed in as ") + name
                } catch (e: Exception) {
                    prefs.clearTokens()
                    "✗ " + (e.message ?: e.toString())
                }
                main.post {
                    instance?.finishWith(msg) ?: run { catcher?.stop(); catcher = null }
                    onResult?.invoke(msg)
                }
            }, "oauth-exchange").start()
        }
    }

    private val timeout = Runnable { finishWith(Txt.t("Sign-in timed out - please start it again.")) }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        instance = this
        running = true
        startForegroundCompat(note(Txt.t("Waiting for the sign-in in the browser…"), true))
        if (intent?.getStringExtra(EXTRA_URL) == null) { finishWith(null); return START_NOT_STICKY }
        val c = OAuth.Catcher(state) { code -> exchange(applicationContext, code) }
        try {
            c.start()
        } catch (e: Exception) {
            val msg = Txt.t("Port 8127 is busy: ") + e.message
            finishWith(msg); onResult?.invoke(msg)
            return START_NOT_STICKY
        }
        catcher = c
        main.removeCallbacks(timeout)
        main.postDelayed(timeout, TIMEOUT_MS)
        return START_NOT_STICKY
    }

    /** Ends the service; a non-null message stays as a normal notification. */
    private fun finishWith(msg: String?) {
        main.removeCallbacks(timeout)
        catcher?.stop(); catcher = null
        running = false
        if (Build.VERSION.SDK_INT >= 24) stopForeground(STOP_FOREGROUND_REMOVE) else @Suppress("DEPRECATION") stopForeground(true)
        if (msg != null) getSystemService(NotificationManager::class.java).notify(NOTE_ID, note(msg, false))
        instance = null
        stopSelf()
    }

    override fun onDestroy() {
        main.removeCallbacks(timeout)
        if (instance === this) { catcher?.stop(); catcher = null; instance = null; running = false }
        super.onDestroy()
    }

    private fun startForegroundCompat(n: Notification) {
        if (Build.VERSION.SDK_INT >= 29) startForeground(NOTE_ID, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC)
        else startForeground(NOTE_ID, n)
    }

    private fun note(text: String, ongoing: Boolean): Notification {
        val nm = getSystemService(NotificationManager::class.java)
        if (Build.VERSION.SDK_INT >= 26 && nm.getNotificationChannel(CHANNEL) == null)
            nm.createNotificationChannel(NotificationChannel(CHANNEL, Txt.t("Sign-in"), NotificationManager.IMPORTANCE_LOW))
        val open = PendingIntent.getActivity(this, 2, Intent(this, MainActivity::class.java)
            .addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP), PendingIntent.FLAG_IMMUTABLE)
        val b = if (Build.VERSION.SDK_INT >= 26) Notification.Builder(this, CHANNEL) else @Suppress("DEPRECATION") Notification.Builder(this)
        return b.setSmallIcon(android.R.drawable.ic_lock_idle_lock)
            .setContentTitle("Cammello").setContentText(text).setContentIntent(open)
            .setOngoing(ongoing).setAutoCancel(!ongoing).setOnlyAlertOnce(true)
            .build()
    }
}
