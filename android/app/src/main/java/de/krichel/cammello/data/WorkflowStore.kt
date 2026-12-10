package de.krichel.cammello.data

import android.content.Context
import android.net.Uri
import de.krichel.cammello.core.Workflows
import java.io.File

/**
 * Where the workflows come from on the phone:
 *  - workflows.toml, imported from the desktop (~/Cammello/workflows.toml)
 *    through the file picker; without it the built-ins apply,
 *  - workflows.d (*.cammello): campaign files - the ones that ship with
 *    Cammello are copied once (campaigns_seen.txt, same rule as the
 *    desktop), more can be imported.
 */
class WorkflowStore(private val ctx: Context) {
    private val dir = File(ctx.filesDir, "workflows.d")
    private val main = File(ctx.filesDir, "workflows.toml")
    private val seen = File(dir, "campaigns_seen.txt")
    var loaded: Workflows.Loaded = Workflows.Loaded(Workflows.BUILTIN, null, emptyList())
        private set

    fun load(): Workflows.Loaded {
        seedCampaigns()
        val extras = (dir.listFiles { f -> f.name.endsWith(".cammello") } ?: emptyArray())
            .sortedBy { it.name }.map { it.name to it.readText() }
        loaded = Workflows.load(if (main.exists()) main.readText() else null, extras)
        return loaded
    }

    fun hasMainFile() = main.exists()

    private fun seedCampaigns() {
        dir.mkdirs()
        val already = if (seen.exists()) seen.readLines().map { it.trim() }.toMutableSet() else mutableSetOf()
        val bundled = try { ctx.assets.list("campaigns")?.toList() ?: emptyList() } catch (e: Exception) { emptyList() }
        var changed = false
        for (name in bundled.filter { it.endsWith(".cammello") }) {
            if (name in already) continue
            val target = File(dir, name)
            if (!target.exists()) ctx.assets.open("campaigns/$name").use { input -> target.outputStream().use { input.copyTo(it) } }
            already.add(name); changed = true
        }
        if (changed) seen.writeText(already.sorted().joinToString("\n") + "\n")
    }

    /** Import a picked file: workflows.toml replaces the main file, anything else goes to workflows.d. */
    fun import(uri: Uri, displayName: String): String {
        val bytes = ctx.contentResolver.openInputStream(uri)?.use { it.readBytes() } ?: throw IllegalStateException("cannot read")
        if (bytes.size > 64 * 1024) throw IllegalArgumentException("file too large for a workflow file")
        val text = String(bytes, Charsets.UTF_8)
        val warnings = mutableListOf<String>()
        Workflows.fromToml(de.krichel.cammello.core.Toml.parse(text), warnings) // throws when unusable
        val safe = displayName.replace(Regex("[^A-Za-z0-9._ -]"), "_").ifBlank { "import.cammello" }
        if (safe.lowercase() == "workflows.toml") main.writeText(text)
        else {
            dir.mkdirs()
            File(dir, if (safe.endsWith(".cammello")) safe else "$safe.cammello").writeText(text)
        }
        load()
        return safe
    }

    fun removeMainFile() { main.delete(); load() }
}
