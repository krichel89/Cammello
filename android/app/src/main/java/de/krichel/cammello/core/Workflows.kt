package de.krichel.cammello.core

/**
 * Port of workflow_config.py / workflows.py: the field registry, the
 * built-in workflows and the reader for workflows.toml and .cammello files.
 * Same file format as the desktop, both spellings (English and the German
 * of 0.18.29 and earlier) are read.
 */
object Workflows {

    /** (internal name, English label, takes text, visible by default) */
    data class Field(val name: String, val label: String, val text: Boolean, val defaultOn: Boolean)

    val FIELDS = listOf(
        Field("vorlagen", "Other templates:", true, true),
        Field("basisbeschreibung", "Base description:", true, true),
        Field("captions_basis", "Captions (all files):", false, true),
        Field("autor", "Author:", true, true),
        Field("fotografen_kategorie", "Photographer's category:", true, true),
        Field("ersteller", "Creator (Q-number):", true, true),
        Field("quelle", "Source:", true, true),
        Field("genehmigung", "Permission:", true, true),
        Field("lizenz", "Licence:", true, true),
        Field("zeigt", "Depicts (P180):", true, true),
        Field("falls_kein_depicts", "If no depicts:", false, true),
        Field("kategorien", "Categories:", true, true),
        Field("entstanden_waehrend", "Created during (P10408):", true, true),
        Field("kamerastandort", "Camera position (wikitext + SDC):", false, true),
        Field("objektstandort", "Object position (wikitext + SDC):", false, true),
        Field("galerieseite", "Gallery page:", true, true),
        Field("zusatz_wikitext", "Extra wikitext / comments:", true, true),
        Field("kompositionsjahr", "Year of composition:", true, false),
        Field("quellvorlage", "Source template:", true, false),
        Field("komponist", "Composer:", true, false),
        Field("aufnehmender", "Recorded by:", true, false),
        Field("aufnahmetechnik", "Recording technique:", true, false),
        Field("todesjahr_komponist", "Composer died:", true, false),
        Field("lizenz_komposition", "Licence of the composition:", true, false),
        Field("lizenz_aufnahme", "Licence of the recording:", true, false),
        Field("andere_versionen", "Other versions:", true, false),
        Field("instrument", "Instrument:", true, false),
        Field("epoche", "Period:", true, false),
        Field("werk", "Work (category name):", true, false),
        Field("land", "Country:", true, false),
    )

    val ENGLISH_NAMES = linkedMapOf(
        "vorlagen" to "templates", "basisbeschreibung" to "base_description",
        "captions_basis" to "base_captions", "autor" to "author",
        "fotografen_kategorie" to "photographer_category", "ersteller" to "creator",
        "quelle" to "source", "genehmigung" to "permission", "lizenz" to "license",
        "zeigt" to "depicts", "falls_kein_depicts" to "if_no_depicts",
        "kategorien" to "categories", "entstanden_waehrend" to "created_during",
        "kamerastandort" to "camera_position", "objektstandort" to "object_position",
        "galerieseite" to "gallery_page", "zusatz_wikitext" to "extra_wikitext",
        "kompositionsjahr" to "composition_year", "quellvorlage" to "source_template",
        "komponist" to "composer", "aufnehmender" to "recorded_by",
        "aufnahmetechnik" to "recording_technique", "todesjahr_komponist" to "composer_died",
        "lizenz_komposition" to "composition_license", "lizenz_aufnahme" to "recording_license",
        "andere_versionen" to "other_versions", "instrument" to "instrument",
        "epoche" to "period", "werk" to "work", "land" to "country")

    val FIELD_NAMES = FIELDS.map { it.name }
    val TEXT_FIELDS = FIELDS.filter { it.text }.map { it.name }
    val DEFAULT_OFF = FIELDS.filter { !it.defaultOn }.map { it.name }
    private val TO_INTERNAL = ENGLISH_NAMES.entries.associate { it.value to it.key }

    fun fieldName(name: String): String? = if (name in FIELD_NAMES) name else TO_INTERNAL[name]
    fun externalName(name: String) = ENGLISH_NAMES[name] ?: name
    fun label(name: String) = FIELDS.firstOrNull { it.name == name }?.label ?: name

    data class Workflow(
        val key: String, val label: String, val date: String? = null,
        val hide: List<String> = emptyList(), val show: List<String> = emptyList(),
        val preset: Map<String, String> = emptyMap(), val set: Map<String, String> = emptyMap(),
        val example: Map<String, String> = emptyMap(), val statements: Map<String, String> = emptyMap(),
        val origin: String? = null,
    ) {
        fun hidden(): List<String> {
            val out = hide.toMutableList()
            for (n in DEFAULT_OFF) if (n !in show && n !in out) out.add(n)
            return out
        }
        fun isHidden(field: String) = field in hidden()
        /** The music workflow switches default-off fields on (workers: row['music']). */
        val isMusic get() = show.isNotEmpty()
    }

    const val DEFAULT_KEY = "portraits"

    val BUILTIN = listOf(
        Workflow("portraits", "Events/Portraits", hide = listOf("kamerastandort", "objektstandort", "captions_basis")),
        Workflow("buildings", "Buildings and Landscapes", hide = listOf("entstanden_waehrend")),
        Workflow("music", "Music and audio",
            hide = listOf("entstanden_waehrend", "kamerastandort", "objektstandort", "zeigt", "galerieseite"),
            show = DEFAULT_OFF.toList(), preset = mapOf("quelle" to ""),
            example = mapOf(
                "komponist" to "[[:en:Felix Mendelssohn|Felix Mendelssohn]]",
                "lizenz_komposition" to "{{PD-old-auto-expired}}",
                "todesjahr_komponist" to "1847", "instrument" to "organ", "land" to "Germany")),
    )

    private fun pick(raw: Map<*, *>, en: String, de: String): Any? = if (raw.containsKey(en)) raw[en] else raw[de]

    private fun cleanMap(raw: Any?, where: String, warnings: MutableList<String>): Map<String, String> {
        val out = LinkedHashMap<String, String>()
        if (raw == null) return out
        if (raw !is Map<*, *>) { warnings.add("$where: expected a section"); return out }
        for ((given, value) in raw) {
            val name = fieldName(given.toString())
            if (name == null || name !in TEXT_FIELDS) {
                warnings.add("$where: $given ignored (${if (name == null) "unknown field" else "field takes no text"})")
                continue
            }
            if (value !is String) { warnings.add("$where: $given ignored (not text)"); continue }
            out[name] = value
        }
        return out
    }

    private fun cleanStatements(raw: Any?, where: String, warnings: MutableList<String>): Map<String, String> {
        val out = LinkedHashMap<String, String>()
        if (raw == null) return out
        if (raw !is Map<*, *>) { warnings.add("$where: expected a section"); return out }
        for ((given, v) in raw) {
            val prop = given.toString().trim().uppercase()
            if (!Sdc.STATEMENT_PROPERTY_RE.matches(prop)) { warnings.add("$where: $given ignored (not a property like P123)"); continue }
            var value: Any? = v
            if (value is List<*> && value.all { it is String })
                value = value.map { (it as String).trim() }.filter { it.isNotEmpty() }.joinToString("; ")
            if (value !is String) { warnings.add("$where: $given ignored (not text)"); continue }
            val t = value.trim()
            if (t.isEmpty() || t.any { it.code < 32 }) { warnings.add("$where: $given ignored (empty or control characters)"); continue }
            out[prop] = t
        }
        return out
    }

    private fun fieldList(raw: Any?, option: String, where: String, warnings: MutableList<String>): List<String> {
        if (raw == null) return emptyList()
        val list = when (raw) { is String -> listOf(raw); is List<*> -> raw; else -> { warnings.add("$where: $option is not a list"); return emptyList() } }
        val out = mutableListOf<String>()
        for (g in list) {
            val n = fieldName(g.toString())
            if (n == null) warnings.add("$where: $option '$g' is not a field name") else if (n !in out) out.add(n)
        }
        return out
    }

    private val DATE_RE = Regex("^(\\d{4})(?:-(\\d{2})(?:-(\\d{2}))?)?$")

    private fun cleanDate(raw: Any?, where: String, warnings: MutableList<String>): String? {
        if (raw == null) return null
        val m = DATE_RE.matchEntire(raw.toString().trim().take(10))
        if (m != null) {
            val y = m.groupValues[1].toInt()
            val mo = m.groupValues[2].ifEmpty { "1" }.toInt()
            val d = m.groupValues[3].ifEmpty { "1" }.toInt()
            if (mo in 1..12 && d in 1..31) return String.format(java.util.Locale.ROOT, "%04d-%02d-%02d", y, mo, d)
        }
        warnings.add("$where: date ignored (use \"2026\", \"2026-11\" or \"2026-11-24\")")
        return null
    }

    /** Parsed TOML -> workflows. Throws IllegalArgumentException when nothing is usable. */
    fun fromToml(data: Map<String, Any?>, warnings: MutableList<String>, origin: String? = null): List<Workflow> {
        val entries = data["workflow"] as? List<*>
        if (entries.isNullOrEmpty()) throw IllegalArgumentException("no [[workflow]] block found")
        val out = mutableListOf<Workflow>()
        val seen = mutableSetOf<String>()
        entries.forEachIndexed { idx, raw ->
            val where = "workflow #${idx + 1}"
            if (raw !is Map<*, *>) { warnings.add("$where: ignored (not a section)"); return@forEachIndexed }
            val key = (pick(raw, "key", "schluessel") as? String)?.trim()
            if (key.isNullOrEmpty()) { warnings.add("$where: ignored (no key)"); return@forEachIndexed }
            if (!seen.add(key)) { warnings.add("$where: ignored (key $key used twice)"); return@forEachIndexed }
            var label = (raw["name"] as? String)?.trim()
            if (label.isNullOrEmpty()) { label = key; warnings.add("$where: no name, using the key") }
            out.add(Workflow(
                key = key, label = label, date = cleanDate(raw["date"], where, warnings),
                hide = fieldList(pick(raw, "hide_fields", "felder_aus"), "hide_fields", where, warnings),
                show = fieldList(pick(raw, "show_fields", "felder_an"), "show_fields", where, warnings),
                preset = cleanMap(pick(raw, "prefill", "vorbelegung"), "$where prefill", warnings),
                set = cleanMap(pick(raw, "set", "setzen"), "$where set", warnings),
                example = cleanMap(pick(raw, "example", "beispiel"), "$where example", warnings),
                statements = cleanStatements(raw["statements"], "$where statements", warnings),
                origin = origin))
        }
        if (out.isEmpty()) throw IllegalArgumentException("no usable workflow in the file")
        return out
    }

    data class Loaded(val workflows: List<Workflow>, val error: String?, val warnings: List<String>)

    /**
     * The main file (or the built-ins when it is missing or broken) plus the
     * extra .cammello files. A workflow from an extra file never replaces one
     * of the main file with the same key.
     */
    fun load(mainText: String?, extras: List<Pair<String, String>>): Loaded {
        val warnings = mutableListOf<String>()
        var error: String? = null
        var main = BUILTIN
        if (mainText != null) {
            try {
                main = fromToml(Toml.parse(mainText), warnings)
            } catch (e: Exception) {
                error = e.message ?: e.toString()
                main = BUILTIN
            }
        }
        val all = main.toMutableList()
        val keys = main.map { it.key }.toMutableSet()
        for ((name, text) in extras) {
            try {
                for (wf in fromToml(Toml.parse(text), warnings, name)) {
                    if (keys.add(wf.key)) all.add(wf) else warnings.add("$name: key ${wf.key} already used, ignored")
                }
            } catch (e: Exception) {
                warnings.add("$name: ${e.message}")
            }
        }
        return Loaded(all, error, warnings)
    }

    /** Main workflows first, then campaigns newest first (by date). */
    fun dropdownOrder(all: List<Workflow>): List<Workflow> {
        val main = all.filter { it.origin == null }
        val camp = all.filter { it.origin != null }.sortedByDescending { it.date ?: "" }
        return main + camp
    }

    /** "A; B\nC" -> ["A","B","C"] - the separator the categories field uses. */
    fun splitList(text: String?): List<String> =
        (text ?: "").split(Regex("[;\\n]")).map { it.trim() }.filter { it.isNotEmpty() }
}
