package de.krichel.cammello

import android.app.Activity
import android.app.AlertDialog
import android.content.Intent
import android.graphics.Color
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.widget.BaseAdapter
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.GridView
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView
import de.krichel.cammello.core.Sdc
import de.krichel.cammello.core.UploadPlan
import de.krichel.cammello.core.Workflows
import de.krichel.cammello.data.Db
import de.krichel.cammello.data.MediaRepo
import de.krichel.cammello.data.Photo
import de.krichel.cammello.net.CommonsApi
import de.krichel.cammello.net.OAuth
import java.util.concurrent.Executors

class MainActivity : Activity(), UploadService.Listener {

    companion object {
        const val REQ_TREE = 1
        const val REQ_FILES = 2
        const val REQ_WORKFLOW = 3
        const val REQ_VIEWER = 4
        const val TAB_CULL = 0
        const val TAB_UPLOAD = 1
        const val TAB_JOURNAL = 2
        const val TAB_SETTINGS = 3
    }

    private val bg = Executors.newSingleThreadExecutor()
    private val thumbs = Executors.newFixedThreadPool(3)
    private lateinit var content: FrameLayout
    private val tabButtons = mutableListOf<TextView>()
    private var tab = TAB_CULL
    private var catcher: OAuth.Catcher? = null
    private var verifier = ""

    // upload screen state
    private var progressBox: LinearLayout? = null
    private val progressRows = HashMap<Int, TextView>()
    private var summaryView: TextView? = null
    private var logView: TextView? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        AppState.init(this)
        val root = Ui.vbox(this)
        val bar = Ui.hbox(this).apply { setBackgroundColor(0xFF20242C.toInt()) }
        for ((i, label) in listOf("Culling", "Upload", "Journal", "Settings").withIndex()) {
            val b = Ui.text(this, Txt.t(label), 15f, true, Color.WHITE).apply {
                gravity = Gravity.CENTER
                val p = Ui.dp(this@MainActivity, 14); setPadding(0, p, 0, p)
                setOnClickListener { show(i) }
            }
            tabButtons.add(b)
            bar.addView(b, Ui.weight())
        }
        root.addView(bar, Ui.matchWrap())
        content = FrameLayout(this)
        root.addView(content, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))
        setContentView(root)
        val wanted = mutableListOf<String>()
        if (Build.VERSION.SDK_INT >= 33) wanted.add("android.permission.POST_NOTIFICATIONS")
        // Without it Android strips the GPS position from photos of the media provider.
        if (Build.VERSION.SDK_INT >= 29) wanted.add("android.permission.ACCESS_MEDIA_LOCATION")
        if (wanted.isNotEmpty()) requestPermissions(wanted.toTypedArray(), 9)
        restoreFolder()
        show(if (UploadService.running) TAB_UPLOAD else TAB_CULL)
        handleDeepLink(intent)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        handleDeepLink(intent)
    }

    private fun handleDeepLink(intent: Intent?) {
        if (intent?.data?.scheme == "cammello" && tab != TAB_SETTINGS) show(TAB_SETTINGS)
    }

    override fun onResume() {
        super.onResume()
        UploadService.listener = this
        if (tab == TAB_CULL) refreshGrid()
    }

    override fun onPause() {
        super.onPause()
        if (UploadService.listener === this) UploadService.listener = null
    }

    override fun onDestroy() {
        catcher?.stop()
        super.onDestroy()
    }

    private fun show(i: Int) {
        tab = i
        tabButtons.forEachIndexed { idx, b -> b.setBackgroundColor(if (idx == i) Ui.ACCENT else Color.TRANSPARENT) }
        content.removeAllViews()
        progressBox = null; summaryView = null; logView = null
        content.addView(when (i) {
            TAB_CULL -> cullScreen()
            TAB_UPLOAD -> uploadScreen()
            TAB_JOURNAL -> journalScreen()
            else -> settingsScreen()
        })
    }

    // ═════════════════════════════ Culling ═════════════════════════════
    private var grid: GridView? = null
    private var cullInfo: TextView? = null

    private fun restoreFolder() {
        val p = AppState.prefs
        if (AppState.photos.isNotEmpty()) return
        val folder = p.folderUri
        val picked = p.get("picked_uris")
        if (folder.isEmpty() && picked.isEmpty()) return
        bg.execute {
            val list = try {
                if (folder.isNotEmpty()) AppState.media.listTree(Uri.parse(folder))
                else picked.lines().filter { it.isNotBlank() }.mapNotNull { AppState.media.describe(Uri.parse(it)) }
            } catch (e: Exception) { emptyList() }
            loaded(list)
        }
    }

    private fun loaded(list: List<Photo>) {
        AppState.db.load(list)
        AppState.photos = list
        runOnUiThread { if (tab == TAB_CULL) refreshGrid() }
        // EXIF date/GPS in the background; the grid does not wait for it.
        bg.execute { for (p in list) AppState.media.readExif(p) }
    }

    private fun cullScreen(): View {
        val box = Ui.vbox(this, 6)
        val row = Ui.hbox(this)
        row.addView(Ui.button(this, Txt.t("Open folder")) {
            startActivityForResult(Intent(Intent.ACTION_OPEN_DOCUMENT_TREE), REQ_TREE)
        }, Ui.weight())
        row.addView(Ui.button(this, Txt.t("Pick photos")) {
            startActivityForResult(Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                .setType("*/*").putExtra(Intent.EXTRA_MIME_TYPES, arrayOf("image/*", "audio/*"))
                .putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true), REQ_FILES)
        }, Ui.weight())
        box.addView(row, Ui.matchWrap())
        val row2 = Ui.hbox(this)
        row2.addView(Ui.spinner(this, AppState.FILTERS.map { Txt.t(it) }, AppState.filter) {
            if (AppState.filter != it) { AppState.filter = it; refreshGrid() }
        }, Ui.weight())
        row2.addView(Ui.button(this, Txt.t("Picks → queue")) {
            var n = 0
            for (p in AppState.photos) if (p.flag > 0 && !p.queued) { p.queued = true; AppState.db.save(p); n++ }
            Ui.toast(this, Txt.t("{n} photo(s) added to the upload queue.").replace("{n}", "$n"))
            refreshGrid()
        })
        box.addView(row2, Ui.matchWrap())
        cullInfo = Ui.text(this, "", 13f, color = Ui.MUTED)
        box.addView(cullInfo)
        val g = GridView(this).apply {
            numColumns = GridView.AUTO_FIT
            columnWidth = Ui.dp(this@MainActivity, 110)
            stretchMode = GridView.STRETCH_COLUMN_WIDTH
            horizontalSpacing = Ui.dp(this@MainActivity, 3); verticalSpacing = Ui.dp(this@MainActivity, 3)
            adapter = GridAdapter()
            setOnItemClickListener { _, _, pos, _ ->
                startActivityForResult(Intent(this@MainActivity, ViewerActivity::class.java).putExtra("index", pos), REQ_VIEWER)
            }
            setOnItemLongClickListener { _, _, pos, _ ->
                val p = AppState.view[pos]
                p.queued = !p.queued; AppState.db.save(p)
                refreshGrid(); true
            }
        }
        grid = g
        box.addView(g, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))
        refreshGrid()
        return box
    }

    private fun refreshGrid() {
        AppState.applyFilter()
        (grid?.adapter as? BaseAdapter)?.notifyDataSetChanged()
        val all = AppState.photos
        cullInfo?.text = if (all.isEmpty()) Txt.t("No folder open. Tap a photo to view it full screen; long press puts it in the upload queue.")
        else Txt.t("{shown} of {all} shown · {picks} picks · {queued} in the queue")
            .replace("{shown}", "${AppState.view.size}").replace("{all}", "${all.size}")
            .replace("{picks}", "${all.count { it.flag > 0 }}").replace("{queued}", "${all.count { it.queued }}")
    }

    private inner class GridAdapter : BaseAdapter() {
        override fun getCount() = AppState.view.size
        override fun getItem(pos: Int) = AppState.view[pos]
        override fun getItemId(pos: Int) = pos.toLong()
        override fun getView(pos: Int, convert: View?, parent: ViewGroup?): View {
            val cell = (convert as? FrameLayout) ?: FrameLayout(this@MainActivity).apply {
                val size = Ui.dp(this@MainActivity, 110)
                layoutParams = ViewGroup.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, size)
                addView(ImageView(this@MainActivity).apply { scaleType = ImageView.ScaleType.CENTER_CROP; setBackgroundColor(0xFF333333.toInt()) },
                    FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT))
                addView(TextView(this@MainActivity).apply {
                    setTextColor(Color.WHITE); textSize = 12f; setShadowLayer(3f, 1f, 1f, Color.BLACK)
                    val p = Ui.dp(this@MainActivity, 3); setPadding(p, p, p, p)
                }, FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.BOTTOM))
            }
            val p = AppState.view[pos]
            val img = cell.getChildAt(0) as ImageView
            val label = cell.getChildAt(1) as TextView
            label.text = listOfNotNull(
                when { p.flag > 0 -> "✓"; p.flag < 0 -> "✕"; else -> null },
                Ui.stars(p.rating).ifEmpty { null },
                if (p.queued) "⬆" else null).joinToString(" ")
            cell.alpha = if (p.flag < 0) 0.45f else 1f
            img.tag = p.uri
            img.setImageBitmap(null)
            if (MediaRepo.isAudio(p.name)) {
                label.text = "♪ " + p.name + "\n" + label.text
                return cell
            }
            thumbs.execute {
                val bmp = AppState.media.bitmap(p.uri, 320)
                runOnUiThread { if (img.tag == p.uri) img.setImageBitmap(bmp) }
            }
            return cell
        }
    }

    // ═════════════════════════════ Upload ══════════════════════════════
    private fun currentWorkflow(): Workflows.Workflow {
        val all = AppState.workflows.loaded.workflows
        return all.firstOrNull { it.key == AppState.prefs.workflowKey } ?: all.firstOrNull() ?: Workflows.BUILTIN[0]
    }

    private fun uploadScreen(): View {
        val scroll = ScrollView(this)
        val box = Ui.vbox(this, 12)
        scroll.addView(box)
        val prefs = AppState.prefs
        val wfs = Workflows.dropdownOrder(AppState.workflows.loaded.workflows)
        val wf = currentWorkflow()

        box.addView(Ui.heading(this, Txt.t("Workflow")))
        box.addView(Ui.spinner(this, wfs.map { it.label }, wfs.indexOfFirst { it.key == wf.key }) { pos ->
            val picked = wfs[pos]
            if (picked.key != prefs.workflowKey) {
                prefs.workflowKey = picked.key
                // [workflow.set] REPLACES the field on a pick by the user, prefill only fills empty ones.
                for ((k, v) in picked.set) prefs.setField(k, v)
                for ((k, v) in picked.preset) if (prefs.field(k).isEmpty()) prefs.setField(k, v)
                show(TAB_UPLOAD)
            }
        }, Ui.matchWrap())

        val queue = AppState.queue
        box.addView(Ui.heading(this, Txt.t("Files ({n})").replace("{n}", "${queue.size}")))
        if (queue.isEmpty()) box.addView(Ui.text(this, Txt.t("The upload queue is empty. Mark photos in the culling view (long press, or ⬆ in the full-screen view)."), color = Ui.MUTED))
        for (p in queue) box.addView(queueRow(p), Ui.matchWrap())

        box.addView(Ui.heading(this, Txt.t("For all files")))
        val hidden = wf.hidden()
        for (f in Workflows.FIELDS) {
            if (f.name in hidden) continue
            when (f.name) {
                "falls_kein_depicts" -> {
                    val keys = listOf("") + Sdc.DEPICTS_OVERRIDES.keys
                    val labels = listOf(Txt.t("(depicts required)"), Txt.t("No Wikidata item yet"), Txt.t("Not applicable"), Txt.t("Unidentified"))
                    box.addView(Ui.labeled(this, Txt.t(f.label), Ui.spinner(this, labels, keys.indexOf(prefs.get("depicts_override"))) {
                        prefs.put("depicts_override", keys[it])
                    }))
                }
                "kamerastandort" -> box.addView(Ui.check(this, Txt.t("Camera position from the photo's GPS (wikitext + SDC)"),
                    prefs.bool("camera_position", true)) { prefs.putBool("camera_position", it) })
                "captions_basis" -> box.addView(Ui.labeled(this, Txt.t(f.label),
                    Ui.edit(this, prefs.field(f.name), "en: …\nde: …", true) { prefs.setField(f.name, it) }))
                "objektstandort" -> box.addView(Ui.labeled(this, Txt.t(f.label),
                    Ui.edit(this, prefs.field(f.name), "48.137154, 11.576124") { prefs.setField(f.name, it) }))
                "lizenz" -> {
                    val presets = Sdc.LICENSE_PRESETS
                    val idx = presets.indexOfFirst { it.second == prefs.field("lizenz").trim() }
                    val licenceEdit = Ui.edit(this, prefs.field("lizenz"), wf.example["lizenz"] ?: "{{Cc-by-sa-4.0}}") { prefs.setField("lizenz", it) }
                    box.addView(Ui.labeled(this, Txt.t(f.label), Ui.spinner(this, presets.map { it.first } + Txt.t("Other (type below)"),
                        if (idx >= 0) idx else presets.size) { pos ->
                        if (pos < presets.size) {
                            licenceEdit.setText(presets[pos].second)
                            prefs.put("license_qid", presets[pos].third)
                            if (prefs.get("copyright_qid").isEmpty()) prefs.put("copyright_qid", "Q73566113")
                        }
                    }))
                    box.addView(licenceEdit, Ui.matchWrap())
                }
                else -> if (f.text) {
                    val multi = f.name in setOf("vorlagen", "basisbeschreibung", "kategorien", "zusatz_wikitext", "autor")
                    box.addView(Ui.labeled(this, Txt.t(f.label),
                        Ui.edit(this, prefs.field(f.name), wf.example[f.name] ?: hintFor(f.name), multi) { prefs.setField(f.name, it) }))
                }
            }
        }
        box.addView(Ui.labeled(this, Txt.t("Licence item (P275):"),
            Ui.edit(this, prefs.get("license_qid"), "Q18199165") { prefs.put("license_qid", it) }))
        box.addView(Ui.labeled(this, Txt.t("Copyright status (P6216):"),
            Ui.edit(this, prefs.get("copyright_qid"), "Q73566113") { prefs.put("copyright_qid", it) }))
        box.addView(Ui.labeled(this, Txt.t("Other fields (|other fields=):"),
            Ui.edit(this, prefs.get("other_fields"), "{{Credit line | …}}") { prefs.put("other_fields", it) }))
        val langs = Ui.hbox(this)
        langs.addView(Ui.labeled(this, Txt.t("Caption language"), Ui.edit(this, prefs.get("caption_lang", "en"), "en") { prefs.put("caption_lang", it.trim()) }), Ui.weight())
        langs.addView(Ui.labeled(this, Txt.t("Description language"), Ui.edit(this, prefs.get("desc_lang", "en"), "en") { prefs.put("desc_lang", it.trim()) }), Ui.weight())
        box.addView(langs, Ui.matchWrap())
        if (wf.statements.isNotEmpty())
            box.addView(Ui.text(this, Txt.t("Workflow statements: ") + wf.statements.entries.joinToString(", ") { "${it.key}=${it.value}" }, 13f, color = Ui.MUTED))

        box.addView(Ui.divider(this))
        val actions = Ui.hbox(this)
        actions.addView(Ui.button(this, Txt.t("Preview")) { preview() }, Ui.weight())
        actions.addView(Ui.button(this, Txt.t("Upload")) { startUpload() }.apply { setTextColor(Ui.ACCENT) }, Ui.weight())
        box.addView(actions, Ui.matchWrap())
        box.addView(Ui.check(this, Txt.t("Ignore warnings (e.g. duplicates)"), prefs.bool("ignore_warnings", false)) { prefs.putBool("ignore_warnings", it) })

        progressRows.clear()
        progressBox = Ui.vbox(this).also { box.addView(it, Ui.matchWrap()) }
        summaryView = Ui.text(this, "", 15f, true).also { box.addView(it) }
        if (UploadService.running) summaryView?.text = Txt.t("Upload running…")
        box.addView(Ui.button(this, Txt.t("Cancel upload")) {
            startService(Intent(this, UploadService::class.java).setAction(UploadService.ACTION_CANCEL))
        })
        return scroll
    }

    private fun hintFor(name: String) = when (name) {
        "autor" -> "[[User:Seewolf|Harald Krichel]]"
        "quelle" -> "{{own}}"
        "zeigt", "entstanden_waehrend", "ersteller" -> "Q…"
        "kategorien" -> Txt.t("Category A; Category B")
        "galerieseite" -> "Berlinale 2026"
        else -> ""
    }

    private fun queueRow(p: Photo): View {
        val row = Ui.hbox(this).apply { setPadding(0, Ui.dp(this@MainActivity, 4), 0, Ui.dp(this@MainActivity, 4)) }
        val img = ImageView(this).apply { scaleType = ImageView.ScaleType.CENTER_CROP; setBackgroundColor(0xFF333333.toInt()) }
        val s = Ui.dp(this, 64)
        row.addView(img, LinearLayout.LayoutParams(s, s))
        val txt = Ui.text(this, rowText(p), 13f).apply { setPadding(Ui.dp(this@MainActivity, 8), 0, 0, 0) }
        row.addView(txt, Ui.weight())
        row.setOnClickListener { editFile(p) { txt.text = rowText(p) } }
        row.setOnLongClickListener {
            p.queued = false; AppState.db.save(p); show(TAB_UPLOAD); true
        }
        if (!MediaRepo.isAudio(p.name)) thumbs.execute {
            val bmp = AppState.media.bitmap(p.uri, 160)
            runOnUiThread { img.setImageBitmap(bmp) }
        }
        return row
    }

    private fun rowText(p: Photo) = buildString {
        append(p.target.ifBlank { p.name })
        if (p.caption.isNotBlank()) append("\n“").append(p.caption).append("”")
        if (p.depicts.isNotBlank()) append("\n").append(Txt.t("depicts")).append(": ").append(p.depicts)
        if (p.description.isNotBlank()) append("\n").append(p.description.take(80))
    }

    private fun editFile(p: Photo, done: () -> Unit) {
        val box = Ui.vbox(this, 16)
        val target = Ui.edit(this, p.target, p.name)
        val caption = Ui.edit(this, p.caption, Txt.t("e.g. Anna Muster at the Berlinale 2026"))
        val depicts = Ui.edit(this, p.depicts, "Q…; Q…")
        val desc = Ui.edit(this, p.description, "", true)
        box.addView(Ui.labeled(this, Txt.t("File name on Commons"), target))
        box.addView(Ui.labeled(this, Txt.t("Caption") + " (${AppState.prefs.get("caption_lang", "en")})", caption))
        box.addView(Ui.labeled(this, Txt.t("Depicts (P180):"), depicts))
        box.addView(Ui.labeled(this, Txt.t("Description") + " (${AppState.prefs.get("desc_lang", "en")})", desc))
        box.addView(Ui.text(this, listOf(p.date, if (p.lat != null) "GPS %.5f, %.5f".format(p.lat, p.lon) else "")
            .filter { it.isNotEmpty() }.joinToString(" · "), 12f, color = Ui.MUTED))
        AlertDialog.Builder(this).setTitle(p.name).setView(ScrollView(this).apply { addView(box) })
            .setPositiveButton(Txt.t("Save")) { _, _ ->
                p.target = target.text.toString().trim(); p.caption = caption.text.toString().trim()
                p.depicts = depicts.text.toString().trim(); p.description = desc.text.toString().trim()
                AppState.db.save(p); done()
            }
            .setNeutralButton(Txt.t("Copy to all")) { _, _ ->
                p.caption = caption.text.toString().trim(); p.depicts = depicts.text.toString().trim()
                p.description = desc.text.toString().trim(); p.target = target.text.toString().trim()
                AppState.db.save(p)
                AlertDialog.Builder(this).setTitle(Txt.t("Copy to all files in the queue?"))
                    .setMessage(Txt.t("Caption, depicts and description of this file replace those of the other queued files."))
                    .setPositiveButton(Txt.t("Copy")) { _, _ ->
                        for (q in AppState.queue) if (q !== p) { q.caption = p.caption; q.depicts = p.depicts; q.description = p.description; AppState.db.save(q) }
                        show(TAB_UPLOAD)
                    }.setNegativeButton(Txt.t("Cancel"), null).show()
            }
            .setNegativeButton(Txt.t("Cancel"), null).show()
    }

    private fun buildBatch(): UploadPlan.Batch {
        val prefs = AppState.prefs
        val wf = currentWorkflow()
        val values = Workflows.FIELDS.associate { it.name to prefs.field(it.name) }
        return UploadPlan.Batch(
            workflow = wf, values = values,
            creatorQid = "", copyrightQid = prefs.get("copyright_qid"), licenseQid = prefs.get("license_qid"),
            otherFields = prefs.get("other_fields"),
            captionLang = prefs.get("caption_lang", "en").ifBlank { "en" },
            descLang = prefs.get("desc_lang", "en").ifBlank { "en" },
            depictsOverride = prefs.get("depicts_override"),
            captureSdc = prefs.bool("capture_sdc", true))
    }

    private fun fileItem(p: Photo, capture: Map<String, Double>): UploadPlan.FileItem {
        val gps = if (AppState.prefs.bool("camera_position", true) && p.lat != null && p.lon != null) p.lat!! to p.lon!! else null
        return UploadPlan.FileItem(uri = p.uri, sourceName = p.name, targetName = p.target, date = p.date,
            caption = p.caption, description = p.description, depicts = p.depicts, gps = gps, capture = capture)
    }

    private fun problems(batch: UploadPlan.Batch, queue: List<Photo>): List<String> {
        val out = mutableListOf<String>()
        if (!AppState.prefs.signedIn) out.add(Txt.t("Not signed in (Settings)."))
        if ((batch.values["lizenz"] ?: "").isBlank() && !batch.workflow.isMusic) out.add(Txt.t("No licence set."))
        if ((batch.values["autor"] ?: "").isBlank() && !batch.workflow.isMusic) out.add(Txt.t("No author set."))
        val needDepicts = !batch.workflow.isHidden("zeigt") && batch.depictsOverride.isBlank() && (batch.values["zeigt"] ?: "").isBlank()
        val noDepicts = if (needDepicts) queue.count { it.depicts.isBlank() } else 0
        if (noDepicts > 0) out.add(Txt.t("{n} file(s) without depicts (P180).").replace("{n}", "$noDepicts"))
        val names = mutableMapOf<String, Int>()
        for (p in queue) {
            try {
                val n = Sdc.normalizeCommonsFilename(p.target.ifBlank { p.name }, p.name)
                names[n] = (names[n] ?: 0) + 1
            } catch (e: IllegalArgumentException) { out.add("${p.name}: ${e.message}") }
        }
        names.filter { it.value > 1 }.keys.forEach { out.add(Txt.t("File name used twice: ") + it) }
        return out
    }

    private fun preview() {
        val queue = AppState.queue
        if (queue.isEmpty()) { Ui.toast(this, Txt.t("The upload queue is empty.")); return }
        val batch = buildBatch()
        bg.execute {
            val p = queue[0]
            val cap = HashMap<String, Double>()
            AppState.media.readExif(p, cap)
            val text = try {
                val prep = UploadPlan.prepare(batch, fileItem(p, cap))
                buildString {
                    append("File:").append(prep.filename).append("\n\n").append(prep.wikitext)
                    append("\n\n— SDC —\n")
                    prep.labels.forEach { (l, v) -> append("caption $l: $v\n") }
                    prep.claims.forEach { (prop, v) -> append("$prop: $v\n") }
                    prep.galleryPage?.let { append("\n").append(Txt.t("Gallery")).append(": $it\n") }
                    prep.notes.forEach { append("\n⚠ $it") }
                }
            } catch (e: Exception) { "✗ ${e.message}" }
            val probs = problems(batch, queue)
            runOnUiThread {
                val tv = Ui.text(this, (if (probs.isNotEmpty()) probs.joinToString("\n") { "⚠ $it" } + "\n\n" else "") + text, 12f).apply {
                    setTextIsSelectable(true); typeface = android.graphics.Typeface.MONOSPACE
                    val pad = Ui.dp(this@MainActivity, 12); setPadding(pad, pad, pad, pad)
                }
                AlertDialog.Builder(this).setTitle(Txt.t("Preview (first file)"))
                    .setView(ScrollView(this).apply { addView(tv) }).setPositiveButton("OK", null).show()
            }
        }
    }

    private fun startUpload() {
        if (UploadService.running) { Ui.toast(this, Txt.t("An upload is already running.")); return }
        val queue = AppState.queue
        if (queue.isEmpty()) { Ui.toast(this, Txt.t("The upload queue is empty.")); return }
        val batch = buildBatch()
        val probs = problems(batch, queue)
        val go = {
            summaryView?.text = Txt.t("Preparing upload…")
            bg.execute {
                val items = queue.map { p ->
                    val cap = HashMap<String, Double>()
                    AppState.media.readExif(p, cap)
                    fileItem(p, cap)
                }
                UploadService.Job.batch = batch
                UploadService.Job.files = items
                UploadService.Job.ignoreWarnings = AppState.prefs.bool("ignore_warnings", false)
                UploadService.Job.skipDone = AppState.prefs.bool("skip_done", true)
                runOnUiThread {
                    val i = Intent(this, UploadService::class.java)
                    if (Build.VERSION.SDK_INT >= 26) startForegroundService(i) else startService(i)
                }
            }
        }
        if (probs.isEmpty()) {
            AlertDialog.Builder(this).setTitle(Txt.t("Upload {n} file(s) to Commons?").replace("{n}", "${queue.size}"))
                .setPositiveButton(Txt.t("Upload")) { _, _ -> go() }.setNegativeButton(Txt.t("Cancel"), null).show()
        } else {
            AlertDialog.Builder(this).setTitle(Txt.t("Please check"))
                .setMessage(probs.joinToString("\n") { "• $it" })
                .setPositiveButton(Txt.t("Upload anyway")) { _, _ -> go() }
                .setNegativeButton(Txt.t("Back"), null).show()
        }
    }

    override fun onProgress(index: Int, total: Int, name: String, status: String) {
        val box = progressBox ?: return
        val tv = progressRows.getOrPut(index) { Ui.text(this, "", 13f).also { box.addView(it) } }
        tv.text = "${index + 1}/$total  $name — $status"
        tv.setTextColor(when { status.startsWith("✓") -> Ui.OK; status.startsWith("✗") -> Ui.BAD; else -> Color.DKGRAY })
    }

    override fun onLog(line: String) {
        logView?.let { it.append(line + "\n") }
    }

    override fun onFinished(summary: String) {
        summaryView?.text = summary
        // Done files leave the queue; failed ones stay for another try.
        val done = AppState.db.doneUris()
        for (p in AppState.photos) if (p.queued && p.uri in done) { p.queued = false; AppState.db.save(p) }
        Ui.toast(this, summary)
    }

    // ═════════════════════════════ Journal ═════════════════════════════
    private fun journalScreen(): View {
        val box = Ui.vbox(this, 12)
        val row = Ui.hbox(this)
        row.addView(Ui.button(this, Txt.t("Show log")) { showLog() }, Ui.weight())
        row.addView(Ui.button(this, Txt.t("Failed → queue")) {
            val failed = AppState.db.journal().filter { it.status != Db.DONE }.map { it.uri }.toSet() - AppState.db.doneUris()
            var n = 0
            for (p in AppState.photos) if (p.uri in failed && !p.queued) { p.queued = true; AppState.db.save(p); n++ }
            Ui.toast(this, Txt.t("{n} photo(s) added to the upload queue.").replace("{n}", "$n"))
        }, Ui.weight())
        box.addView(row, Ui.matchWrap())
        val entries = AppState.db.journal()
        val galleries = entries.mapNotNull { it.gallery.ifBlank { null } }.distinct()
        if (galleries.isNotEmpty()) {
            box.addView(Ui.heading(this, Txt.t("Gallery pages")))
            for (g in galleries) box.addView(Ui.text(this, "▸ $g", 15f, color = Ui.ACCENT).apply {
                setPadding(0, Ui.dp(this@MainActivity, 6), 0, Ui.dp(this@MainActivity, 6))
                setOnClickListener { openWiki(g) }
            })
        }
        box.addView(Ui.heading(this, Txt.t("Uploads")))
        if (entries.isEmpty()) box.addView(Ui.text(this, Txt.t("Nothing uploaded yet."), color = Ui.MUTED))
        val list = Ui.vbox(this)
        val fmt = java.text.SimpleDateFormat("dd.MM. HH:mm", java.util.Locale.GERMANY)
        for (e in entries) {
            val sym = when (e.status) { Db.DONE -> if (e.error.isEmpty()) "✓" else "✓!"; Db.IN_FLIGHT -> "…"; else -> "✗" }
            val tv = Ui.text(this, "$sym  ${e.target}\n${fmt.format(java.util.Date(e.time))}" +
                (if (e.error.isNotEmpty()) "  ·  ${e.error.take(200)}" else ""), 13f,
                color = if (e.status == Db.DONE) Color.BLACK else Ui.BAD).apply {
                setPadding(0, Ui.dp(this@MainActivity, 6), 0, Ui.dp(this@MainActivity, 6))
                if (e.status == Db.DONE) setOnClickListener { openWiki("File:" + e.target) }
            }
            list.addView(tv)
        }
        box.addView(list)
        box.addView(Ui.button(this, Txt.t("Clear journal")) {
            AlertDialog.Builder(this).setTitle(Txt.t("Clear journal?"))
                .setMessage(Txt.t("Without the journal, a resumed upload no longer knows which files are already on Commons."))
                .setPositiveButton(Txt.t("Clear")) { _, _ -> AppState.db.clearJournal(); show(TAB_JOURNAL) }
                .setNegativeButton(Txt.t("Cancel"), null).show()
        })
        return ScrollView(this).apply { addView(box) }
    }

    private fun openWiki(title: String) {
        startActivity(Intent(Intent.ACTION_VIEW, Uri.parse("https://commons.wikimedia.org/wiki/" + Uri.encode(title.replace(' ', '_'), "/:"))))
    }

    private fun showLog() {
        val tv = Ui.text(this, synchronized(UploadService.log) { UploadService.log.joinToString("\n") }.ifEmpty { Txt.t("The log is empty.") }, 11f).apply {
            setTextIsSelectable(true); typeface = android.graphics.Typeface.MONOSPACE
            val pad = Ui.dp(this@MainActivity, 10); setPadding(pad, pad, pad, pad)
        }
        logView = tv
        AlertDialog.Builder(this).setTitle("Log").setView(ScrollView(this).apply { addView(tv) })
            .setPositiveButton("OK") { _, _ -> logView = null }.show()
    }

    // ═════════════════════════════ Settings ════════════════════════════
    private fun settingsScreen(): View {
        val box = Ui.vbox(this, 12)
        val prefs = AppState.prefs
        box.addView(Ui.heading(this, Txt.t("Sign-in")))
        box.addView(Ui.text(this, if (prefs.signedIn) Txt.t("Signed in as ") + prefs.username.ifEmpty { "?" } else Txt.t("Not signed in."),
            15f, color = if (prefs.signedIn) Ui.OK else Ui.BAD))
        val row = Ui.hbox(this)
        row.addView(Ui.button(this, Txt.t("Sign in with Wikimedia")) { signIn() }, Ui.weight())
        row.addView(Ui.button(this, Txt.t("Sign out")) { prefs.clearTokens(); show(TAB_SETTINGS) }, Ui.weight())
        box.addView(row, Ui.matchWrap())
        box.addView(Ui.button(this, Txt.t("Paste code manually")) { pasteCode() })
        box.addView(Ui.text(this, Txt.t("The browser returns to http://127.0.0.1:8127 - Cammello catches the answer there. If that fails, copy the address from the browser and paste it here."), 12f, color = Ui.MUTED))

        box.addView(Ui.heading(this, Txt.t("Workflows")))
        val loaded = AppState.workflows.loaded
        box.addView(Ui.text(this, (if (AppState.workflows.hasMainFile()) Txt.t("Own workflows.toml") else Txt.t("Built-in workflows")) +
            " · " + Txt.t("{n} workflow(s)").replace("{n}", "${loaded.workflows.size}")))
        loaded.error?.let { box.addView(Ui.text(this, Txt.t("workflows.toml could not be read, built-in workflows apply: ") + it, 13f, color = Ui.BAD)) }
        if (loaded.warnings.isNotEmpty()) box.addView(Ui.text(this, loaded.warnings.joinToString("\n") { "⚠ $it" }, 12f, color = Ui.MUTED))
        val wrow = Ui.hbox(this)
        wrow.addView(Ui.button(this, Txt.t("Import file")) {
            startActivityForResult(Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*"), REQ_WORKFLOW)
        }, Ui.weight())
        wrow.addView(Ui.button(this, Txt.t("Built-in")) {
            AppState.workflows.removeMainFile(); show(TAB_SETTINGS)
        }, Ui.weight())
        box.addView(wrow, Ui.matchWrap())
        box.addView(Ui.text(this, Txt.t("Import workflows.toml from the desktop (~/Cammello/) or a .cammello campaign file."), 12f, color = Ui.MUTED))

        box.addView(Ui.heading(this, Txt.t("Options")))
        box.addView(Ui.check(this, Txt.t("Capture settings, date and source as structured data (EXIF)"), prefs.bool("capture_sdc", true)) { prefs.putBool("capture_sdc", it) })
        box.addView(Ui.check(this, Txt.t("Skip files the journal lists as uploaded"), prefs.bool("skip_done", true)) { prefs.putBool("skip_done", it) })
        box.addView(Ui.check(this, Txt.t("Culling: next photo after pick/reject"), prefs.bool("auto_advance", true)) { prefs.putBool("auto_advance", it) })

        box.addView(Ui.heading(this, Txt.t("About")))
        val version = try { packageManager.getPackageInfo(packageName, 0).versionName } catch (e: Exception) { "?" }
        box.addView(Ui.text(this, "Cammello für Android – Version $version\nhttps://github.com/krichel89/Cammello", 14f))
        return ScrollView(this).apply { addView(box) }
    }

    private fun signIn() {
        catcher?.stop()
        val state = OAuth.randomString(32)
        val (v, challenge) = OAuth.makePkce()
        verifier = v
        val c = OAuth.Catcher(state) { code -> finishSignIn(code) }
        try {
            c.start()
        } catch (e: Exception) {
            Ui.toast(this, Txt.t("Port 8127 is busy: ") + e.message); return
        }
        catcher = c
        AppState.prefs.put("oauth_state", state)
        startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(OAuth.authorizeUrl(state, challenge))))
    }

    private fun pasteCode() {
        val input = EditText(this).apply { hint = "http://127.0.0.1:8127/cammello/?code=…" }
        AlertDialog.Builder(this).setTitle(Txt.t("Paste code manually")).setView(input)
            .setPositiveButton("OK") { _, _ ->
                val text = input.text.toString()
                val state = OAuth.query(text)["state"]
                if (state != null && state != AppState.prefs.get("oauth_state")) {
                    Ui.toast(this, Txt.t("This answer does not belong to the running sign-in.")); return@setPositiveButton
                }
                val code = OAuth.codeFromInput(text)
                if (code.isEmpty() || verifier.isEmpty()) Ui.toast(this, Txt.t("No code found - start the sign-in first."))
                else { catcher?.stop(); finishSignIn(code) }
            }.setNegativeButton(Txt.t("Cancel"), null).show()
    }

    private fun finishSignIn(code: String) {
        val v = verifier
        bg.execute {
            val msg = try {
                val t = OAuth.exchangeCode(code, v)
                AppState.prefs.saveTokens(t)
                val name = CommonsApi(AppState.prefs.tokenSource).whoami()
                AppState.prefs.username = name
                Txt.t("Signed in as ") + name
            } catch (e: Exception) {
                AppState.prefs.clearTokens()
                "✗ " + (e.message ?: e.toString())
            }
            runOnUiThread {
                catcher?.stop(); catcher = null
                Ui.toast(this, msg)
                if (tab == TAB_SETTINGS) show(TAB_SETTINGS)
            }
        }
    }

    // ═════════════════════════════ Results ═════════════════════════════
    @Deprecated("framework API")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode == REQ_VIEWER) { refreshGrid(); return }
        if (resultCode != RESULT_OK || data == null) return
        val flags = Intent.FLAG_GRANT_READ_URI_PERMISSION
        when (requestCode) {
            REQ_TREE -> {
                val tree = data.data ?: return
                try { contentResolver.takePersistableUriPermission(tree, flags) } catch (_: Exception) {}
                AppState.prefs.folderUri = tree.toString()
                AppState.prefs.put("picked_uris", "")
                Ui.toast(this, Txt.t("Reading folder…"))
                bg.execute { loaded(try { AppState.media.listTree(tree) } catch (e: Exception) { emptyList() }) }
            }
            REQ_FILES -> {
                val uris = mutableListOf<Uri>()
                data.clipData?.let { cd -> for (i in 0 until cd.itemCount) uris.add(cd.getItemAt(i).uri) }
                data.data?.let { if (it !in uris) uris.add(it) }
                for (u in uris) try { contentResolver.takePersistableUriPermission(u, flags) } catch (_: Exception) {}
                AppState.prefs.folderUri = ""
                AppState.prefs.put("picked_uris", uris.joinToString("\n"))
                bg.execute { loaded(uris.mapNotNull { AppState.media.describe(it) }) }
            }
            REQ_WORKFLOW -> {
                val uri = data.data ?: return
                val name = AppState.media.describe(uri)?.name ?: "import.cammello"
                try {
                    val saved = AppState.workflows.import(uri, name)
                    Ui.toast(this, Txt.t("Imported: ") + saved)
                } catch (e: Exception) {
                    Ui.toast(this, Txt.t("Not a usable workflow file: ") + e.message)
                }
                show(TAB_SETTINGS)
            }
        }
    }
}
