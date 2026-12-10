package de.krichel.cammello.core

/** Port of cammello/music.py - wikitext for third-party audio recordings. */
object Music {
    const val ROLE_COMPOSITION = "composition"
    const val ROLE_RECORDING = "recording"

    private val LINK = Regex("\\[\\[:?(?:[a-z][a-z\\w-]*:)?([^|\\]]+)(?:\\|[^\\]]*)?\\]\\]")

    private fun v(values: Map<String, String>, k: String) = Sdc.pyStrip(values[k] ?: "")

    fun plainName(wikitext: String?): String {
        val text = Sdc.pyStrip(wikitext ?: "")
        val m = LINK.find(text) ?: return text
        return Sdc.pyStrip(m.groupValues[1])
    }

    fun authorLine(values: Map<String, String>): String {
        val parts = mutableListOf<String>()
        val composer = v(values, "komponist")
        val recordist = v(values, "aufnehmender")
        val technique = v(values, "aufnahmetechnik")
        if (composer.isNotEmpty()) parts.add("$ROLE_COMPOSITION: $composer")
        if (recordist.isNotEmpty()) {
            val role = if (technique.isNotEmpty()) "$ROLE_RECORDING ($technique)" else ROLE_RECORDING
            parts.add("$role: $recordist")
        }
        return parts.joinToString("\n")
    }

    fun sourceLine(values: Map<String, String>) = v(values, "quelle") + v(values, "quellvorlage")

    fun withDeathyear(template: String?, year: String?): String {
        val text = Sdc.pyStrip(template ?: "")
        val y = Sdc.pyStrip(year ?: "")
        if (text.isEmpty() || y.isEmpty() || text.contains("deathyear")) return text
        if (!(text.startsWith("{{") && text.endsWith("}}") &&
                text.split("{{").size - 1 == 1 && text.split("}}").size - 1 == 1)) return text
        return text.dropLast(2) + "|deathyear=$y}}"
    }

    fun licenseBlock(values: Map<String, String>): String {
        val composition = withDeathyear(values["lizenz_komposition"], values["todesjahr_komponist"])
        val recording = v(values, "lizenz_aufnahme")
        val lines = mutableListOf<String>()
        if (composition.isNotEmpty()) lines += listOf("*$ROLE_COMPOSITION:", composition)
        if (recording.isNotEmpty()) lines += listOf("*performance:", recording)
        return lines.joinToString("\n")
    }

    val CATEGORY_PATTERNS = listOf(
        "Audio files of {instrument} music recorded by {recordist}",
        "Audio files of music of {country}",
        "Audio files of music by {composer}",
        "Audio files of {epoch} music recorded by {recordist}",
        "Audio files of music by {composer} recorded by {recordist}",
        "{work}",
        "Audio files of {form}")

    fun categoryCandidates(values: Map<String, String>, form: String = "sonatas"): List<String> {
        val data = mapOf(
            "instrument" to v(values, "instrument"), "country" to v(values, "land"),
            "epoch" to v(values, "epoche"), "work" to v(values, "werk"),
            "form" to Sdc.pyStrip(form), "composer" to plainName(values["komponist"]),
            "recordist" to plainName(values["aufnehmender"]))
        val out = mutableListOf<String>()
        for (pattern in CATEGORY_PATTERNS) {
            val needed = Regex("\\{(\\w+)\\}").findAll(pattern).map { it.groupValues[1] }.toList()
            if (!needed.all { !data[it].isNullOrEmpty() }) continue
            var name = pattern
            for ((k, value) in data) name = name.replace("{$k}", value)
            if (name !in out) out.add(name)
        }
        return out
    }

    fun informationBlock(values: Map<String, String>, description: String) = listOf(
        "{{Information",
        "|description=$description",
        "|date=${v(values, "kompositionsjahr")}",
        "|source=${sourceLine(values)}",
        "|author=${authorLine(values)}",
        "|permission=${v(values, "genehmigung")}",
        "|other versions=${v(values, "andere_versionen")}",
        "}}").joinToString("\n")

    fun buildWikitext(values: Map<String, String>, description: String,
                      categories: List<String> = emptyList(), extraTemplates: String = ""): String {
        val parts = mutableListOf("=={{int:filedesc}}==\n" + informationBlock(values, description))
        if (extraTemplates.isNotEmpty()) parts.add(extraTemplates)
        val lic = licenseBlock(values)
        if (lic.isNotEmpty()) parts.add("=={{int:license-header}}==\n$lic")
        val cats = categories.filter { it.isNotEmpty() }
        if (cats.isNotEmpty()) parts.add(cats.joinToString("\n"))
        return parts.joinToString("\n\n")
    }
}
