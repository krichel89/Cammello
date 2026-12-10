package de.krichel.cammello.core

import java.text.Normalizer
import java.util.Locale

/**
 * Kotlin port of the Qt-free parts of cammello/sdc.py, exif.parse_coordinates
 * and langcodes.normalize. The desktop module is the specification: every
 * function here keeps the name and the behaviour of its Python twin, and
 * SdcTest compares the output with what the Python code produces.
 */
object Sdc {

    const val APP_NAME = "Cammello"
    const val TRACKING_CATEGORY_WIKITEXT = "[[Category:Uploaded with Cammello]]"

    val NAME_SEPARATORS = listOf(" at ", " bei ", " à ", " al ", " auf ", " sur ", " on ", " sul ")

    val MUSIC_SEL_NAMES = listOf("komponist", "todesjahr_komponist", "kompositionsjahr",
        "lizenz_komposition", "werk")

    val SD_KEYS = listOf("creator", "copyright", "license", "depicts", "created_during",
        "gallery_suffix", "depicts_override", "coordinates", "object_coordinates") + MUSIC_SEL_NAMES

    private val MERGE_KEYS = setOf("depicts")
    private val OVERRIDE_BASE_ONLY = setOf("gallery_suffix")

    val PROPERTY_MAP = linkedMapOf(
        "creator" to "P170", "copyright" to "P6216", "license" to "P275",
        "depicts" to "P180", "created_during" to "P10408",
        "coordinates" to "P1259", "object_coordinates" to "P9149")

    const val ALT_TEXT_PROPERTY = "P11265"
    const val SOURCE_PROPERTY = "P7482"
    const val SOURCE_OWN_WORK = "Q66458942"
    val OWN_WORK_TEMPLATES = setOf("own", "own work", "self-photographed")

    /** (label, wikitext template, P275 item) - verified QIDs from constants.py. */
    val LICENSE_PRESETS = listOf(
        Triple("CC0 1.0", "{{Cc-zero}}", "Q6938433"),
        Triple("CC BY 4.0", "{{Cc-by-4.0}}", "Q20007257"),
        Triple("CC BY-SA 4.0", "{{Cc-by-sa-4.0}}", "Q18199165"))

    /** (label, P6216 item) - from constants.COPYRIGHT_PRESETS. */
    val COPYRIGHT_PRESETS = listOf(
        "work available with a Creative Commons license" to "Q73566113",
        "copyrighted" to "Q50423863",
        "public domain" to "Q19652")

    val DEPICTS_OVERRIDES = linkedMapOf(
        "no_item" to "WikiPortraits photos needing Wikidata item",
        "not_applicable" to "WikiPortraits photos without identifiable person",
        "unidentified" to "WikiPortraits photos needing identification")

    const val LANG_CODE = "[A-Za-z]{2,3}(?:-[A-Za-z]{4})?(?:-(?:[A-Za-z]{2}|[0-9]{3}))?"

    val IMAGE_EXTS = listOf(".jpg", ".jpeg", ".png", ".gif", ".tif", ".tiff", ".svg", ".webp")

    private val I = RegexOption.IGNORE_CASE
    private val M = RegexOption.MULTILINE

    // ── langcodes.normalize ──────────────────────────────────────────────
    fun normalizeLang(code: String?): String {
        val parts = (code ?: "").trim().replace('_', '-').split('-')
        if (parts.isEmpty() || parts[0].isEmpty()) return ""
        val out = mutableListOf(parts[0].lowercase(Locale.ROOT))
        for (p in parts.drop(1)) {
            out.add(when {
                p.length == 4 && p.all { it.isLetter() } ->
                    p.lowercase(Locale.ROOT).replaceFirstChar { it.uppercaseChar() }
                p.length == 2 && p.all { it.isLetter() } -> p.uppercase(Locale.ROOT)
                else -> p.lowercase(Locale.ROOT)
            })
        }
        return out.joinToString("-")
    }

    fun pyStrip(s: String): String = s.trim { it.isWhitespace() }

    // ── extract_structured_data ──────────────────────────────────────────
    fun extractStructuredData(text: String): Pair<LinkedHashMap<String, String>, String> {
        val sd = LinkedHashMap<String, String>()
        var result = Regex("^#[^\\n]*\\n?", M).replace(text, "")

        for (m in Regex("(?:^|\\n)alt_($LANG_CODE)=([^\\n]+)", I).findAll(result)) {
            sd["alt_" + normalizeLang(m.groupValues[1])] = pyStrip(m.groupValues[2])
        }
        result = Regex("\\nalt_$LANG_CODE=[^\\n]+", I).replace(result, "")
        result = Regex("^alt_$LANG_CODE=[^\\n]+\\n?", setOf(M, I)).replace(result, "")

        for (m in Regex("(?:^|\\n)caption_($LANG_CODE)=([^\\n]+)", I).findAll(result)) {
            sd["caption_" + normalizeLang(m.groupValues[1])] = pyStrip(m.groupValues[2])
        }
        result = Regex("\\ncaption_$LANG_CODE=[^\\n]+", I).replace(result, "")
        result = Regex("^caption_$LANG_CODE=[^\\n]+\\n?", setOf(M, I)).replace(result, "")

        for (key in SD_KEYS) {
            val values = Regex("(?:^|\\n)$key=([^\\n]+)", I).findAll(result)
                .map { pyStrip(it.groupValues[1]) }.filter { it.isNotEmpty() }.toList()
            if (values.isEmpty()) continue
            if (key in MERGE_KEYS) {
                val merged = mutableListOf<String>()
                for (value in values) for (part in value.split(Regex("[;,]"))) {
                    val p = pyStrip(part)
                    if (p.isNotEmpty() && p !in merged) merged.add(p)
                }
                sd[key] = merged.joinToString("; ")
            } else {
                sd[key] = values.last()
            }
            result = Regex("\\n$key=[^\\n]+", I).replace(result, "")
            result = Regex("^$key=[^\\n]+\\n?", setOf(M, I)).replace(result, "")
        }
        return sd to pyStrip(result)
    }

    private fun splitQids(value: String?): List<String> =
        (value ?: "").split(Regex("[;,]")).map { pyStrip(it) }.filter { it.isNotEmpty() }

    // ── merge_descriptions ───────────────────────────────────────────────
    fun mergeDescriptions(baseText: String?, fileText: String?): Pair<String, List<String>> {
        val (baseSd, baseRest) = extractStructuredData(baseText ?: "")
        val (fileSd, fileRest) = extractStructuredData(fileText ?: "")
        val warnings = mutableListOf<String>()
        val merged = LinkedHashMap(baseSd)
        for ((key, v) in fileSd) {
            if (key in OVERRIDE_BASE_ONLY) {
                if (pyStrip(v).isNotEmpty()) warnings.add(
                    "\"$key\" belongs in the base description; the per-file value \"$v\" is ignored.")
                continue
            }
            if (key in MERGE_KEYS) {
                val out = mutableListOf<String>()
                for (q in splitQids(baseSd[key]) + splitQids(v)) if (q !in out) out.add(q)
                if (out.isNotEmpty()) merged[key] = out.joinToString("; ")
                continue
            }
            val old = baseSd[key]
            if (old != null && pyStrip(old) != pyStrip(v)) warnings.add(
                "\"$key\": the per-file value overrides the base (\"$old\" -> \"$v\").")
            merged[key] = v
        }
        val lines = mutableListOf<String>()
        for (k in merged.keys.filter { it.startsWith("caption_") }.sorted()) lines.add("$k=${merged[k]}")
        for (k in SD_KEYS) { val v = merged[k]; if (v != null && pyStrip(v).isNotEmpty()) lines.add("$k=$v") }
        val parts = mutableListOf<String>()
        if (lines.isNotEmpty()) parts.add(lines.joinToString("\n"))
        if (pyStrip(baseRest).isNotEmpty()) parts.add(pyStrip(baseRest))
        if (pyStrip(fileRest).isNotEmpty()) parts.add(pyStrip(fileRest))
        // The alt_ keys are not re-emitted by the Python version either.
        return parts.joinToString("\n") to warnings
    }

    // ── categories ───────────────────────────────────────────────────────
    private val COLLECT_CAT_RE = Regex("\\[\\[\\s*[Cc]ategory\\s*:\\s*([^\\]]+)\\]\\]\\n?")

    fun collectCategories(text: String?): Pair<MutableList<String>, String> {
        val cats = mutableListOf<String>()
        for (m in COLLECT_CAT_RE.findAll(text ?: "")) {
            val raw = m.value.trimEnd('\n')
            val cat = if (raw.startsWith("[[Category:")) raw else "[[Category:${pyStrip(m.groupValues[1])}]]"
            if (cat !in cats) cats.add(cat)
        }
        return cats to pyStrip(COLLECT_CAT_RE.replace(text ?: "", ""))
    }

    fun normalizeCategoryName(name: String?): String {
        var n = pyStrip(name ?: "")
        n = Regex("^\\[\\[\\s*").replace(n, "")
        n = Regex("\\s*\\]\\]$").replace(n, "")
        n = Regex("^\\s*Category:\\s*", I).replace(n, "")
        return pyStrip(n)
    }

    fun canonicalOverride(value: String?): String {
        val v = pyStrip(value ?: "").lowercase(Locale.ROOT)
        return if (v == "no_person") "not_applicable" else v
    }

    fun wikiportraitsMaintenanceCategory(sd: Map<String, String>, context: String?): String? {
        val cat = DEPICTS_OVERRIDES[canonicalOverride(sd["depicts_override"])] ?: return null
        if (!(context ?: "").lowercase(Locale.ROOT).contains("wikiportraits")) return null
        return "[[Category:$cat]]"
    }

    // ── templates ────────────────────────────────────────────────────────
    fun topLevelTemplateSpans(text: String): List<IntArray> {
        val spans = mutableListOf<IntArray>()
        var i = 0; var depth = 0; var start = -1
        val n = text.length
        while (i < n - 1) {
            if (text[i] == '{' && text[i + 1] == '{') {
                if (depth == 0) start = i
                depth++; i += 2
            } else if (text[i] == '}' && text[i + 1] == '}' && depth > 0) {
                depth--
                if (depth == 0 && start >= 0) { spans.add(intArrayOf(start, i + 2)); start = -1 }
                i += 2
            } else i++
        }
        return spans
    }

    private val LANG_FULL = Regex(LANG_CODE)

    private fun isLanguageTemplate(inner: String): Boolean {
        val name = pyStrip(inner.split("|", limit = 2)[0])
        return LANG_FULL.matches(name) && inner.contains('|')
    }

    fun hoistNonlangTemplates(text: String?): Pair<String, List<String>> {
        val t = text ?: ""
        val kept = StringBuilder()
        val hoisted = mutableListOf<String>()
        var last = 0
        for (span in topLevelTemplateSpans(t)) {
            val inner = t.substring(span[0] + 2, span[1] - 2)
            if (isLanguageTemplate(inner)) continue
            kept.append(t, last, span[0])
            hoisted.add(t.substring(span[0], span[1]))
            last = span[1]
        }
        kept.append(t.substring(last))
        var description = Regex("[ \\t]+\\n").replace(kept.toString(), "\n")
        description = pyStrip(Regex("\\n{3,}").replace(description, "\n\n"))
        val seen = mutableSetOf<String>()
        val unique = mutableListOf<String>()
        for (tmpl in hoisted) {
            val key = tmpl.replace(Regex("\\s+"), "")
            if (seen.add(key)) unique.add(tmpl)
        }
        return description to unique
    }

    private val SECTION_HEADING_RE = Regex(
        "^[ \\t]*=+[ \\t]*\\{\\{[ \\t]*int[ \\t]*:[ \\t]*(?:filedesc|license-header)" +
            "[ \\t]*\\}\\}[ \\t]*=+[ \\t]*$\\n?", setOf(I, M))

    fun stripSectionHeadings(text: String?): Pair<String, Int> {
        val t = text ?: ""
        val count = SECTION_HEADING_RE.findAll(t).count()
        if (count == 0) return t to 0
        var n = SECTION_HEADING_RE.replace(t, "")
        n = pyStrip(Regex("\\n{3,}").replace(n, "\n\n"))
        return n to count
    }

    // ── page text ────────────────────────────────────────────────────────
    private fun fmt6(v: Double) = String.format(Locale.ROOT, "%.6f", v)

    fun buildPhotoWikitext(
        row: Map<String, String>, description: String, categories: List<String>,
        otherTemplates: String = "", licenseText: String = "",
        coords: Pair<Double, Double>? = null, objectCoords: Pair<Double, Double>? = null,
    ): String {
        val info = StringBuilder("{{${row["template"] ?: "Information"}\n")
        info.append("|description=$description\n")
        row["date"]?.takeIf { it.isNotEmpty() }?.let { info.append("|date=$it\n") }
        row["author"]?.takeIf { it.isNotEmpty() }?.let { info.append("|author=$it\n") }
        row["source"]?.takeIf { it.isNotEmpty() }?.let { info.append("|source=$it\n") }
        row["permission"]?.takeIf { it.isNotEmpty() }?.let { info.append("|permission=$it\n") }
        row["other_fields"]?.takeIf { it.isNotEmpty() }?.let { info.append("|other fields=$it\n") }
        info.append("}}")
        val parts = mutableListOf("== {{int:filedesc}} ==\n$info")
        if (coords != null) parts.add("{{Location dec|${fmt6(coords.first)}|${fmt6(coords.second)}}}")
        if (objectCoords != null) parts.add("{{Object location dec|${fmt6(objectCoords.first)}|${fmt6(objectCoords.second)}}}")
        if (otherTemplates.isNotEmpty()) parts.add(otherTemplates)
        if (licenseText.isNotEmpty()) parts.add("== {{int:license-header}} ==\n$licenseText")
        val cats = categories.joinToString("\n")
        if (cats.isNotEmpty()) parts.add(cats)
        return parts.joinToString("\n")
    }

    // ── exif.parse_coordinates ───────────────────────────────────────────
    fun parseCoordinates(text: String?): Pair<Double, Double>? {
        if (text.isNullOrEmpty()) return null
        val parts = text.split(Regex("[;,]")).map { pyStrip(it) }.filter { it.isNotEmpty() }
        if (parts.size != 2) return null
        val lat = parts[0].toDoubleOrNull() ?: return null
        val lon = parts[1].toDoubleOrNull() ?: return null
        if (lat.isNaN() || lon.isNaN()) return null
        if (lat < -90.0 || lat > 90.0 || lon < -180.0 || lon > 180.0) return null
        return lat to lon
    }

    fun extractNameFromCaption(caption: String?): String? {
        if (caption.isNullOrEmpty()) return caption
        for (sep in NAME_SEPARATORS) if (caption.contains(sep)) return pyStrip(caption.split(sep)[0])
        return caption
    }

    // ── file names ───────────────────────────────────────────────────────
    private val TITLE_SPACE_RE = Regex("[ _\\u00a0\\u1680\\u180e\\u2000-\\u200a\\u2028\\u2029\\u202f\\u205f\\u3000]+")
    private val PERCENT_RE = Regex("%[0-9A-Fa-f]{2}")
    private val ENTITY_RE = Regex("&(?:[A-Za-z0-9\\u0080-\\u00ff]+|#[0-9]+|#x[0-9A-Fa-f]+);")
    private val FORBIDDEN_TITLE_CHARS = "#<>[]|{}".toSet()
    private val ILLEGAL_FILENAME_CHARS = ":/\\".toSet()
    private val CHAR_NAMES = mapOf(':' to "colon", '/' to "slash", '\\' to "backslash")

    fun normalizeTitleSpacing(name: String?): String {
        var t = Normalizer.normalize(name ?: "", Normalizer.Form.NFC)
        t = t.replace("‎", "").replace("‏", "")
        return pyStrip(TITLE_SPACE_RE.replace(t, " "))
    }

    /** os.path.splitext on the last path component. */
    fun splitext(name: String): Pair<String, String> {
        val slash = name.lastIndexOf('/')
        val base = name.substring(slash + 1)
        var dot = base.lastIndexOf('.')
        if (dot <= 0) return name to ""
        // Leading dots are part of the stem ("..jpg" has no extension in Python? it has: '.' + '.jpg')
        var lead = 0
        while (lead < base.length && base[lead] == '.') lead++
        if (dot < lead) return name to ""
        dot += slash + 1
        return name.substring(0, dot) to name.substring(dot)
    }

    fun normalizeCommonsFilename(target: String?, sourceName: String): String {
        var name = pyStrip(target ?: "")
        for (prefix in listOf("file:", "datei:")) {
            if (name.lowercase(Locale.ROOT).startsWith(prefix)) { name = pyStrip(name.substring(prefix.length)); break }
        }
        if (name.isEmpty()) name = pyStrip(sourceName.substringAfterLast('/'))
        if (name.isEmpty()) throw IllegalArgumentException("Empty target filename.")
        name = normalizeTitleSpacing(name)
        if (name.isEmpty()) throw IllegalArgumentException("Empty target filename.")
        val srcExt = splitext(sourceName).second
        val (stem, ext) = splitext(name)
        if (ext.lowercase(Locale.ROOT) !in IMAGE_EXTS && ext.lowercase(Locale.ROOT) !in AUDIO_EXTS) {
            if (srcExt.isEmpty()) throw IllegalArgumentException(
                "Source file has no extension; please specify an extension in the target filename.")
            name += srcExt
        } else if (stem != stem.trimEnd()) {
            name = stem.trimEnd() + ext
        }
        val badFile = name.filter { it in ILLEGAL_FILENAME_CHARS }.toSortedSet()
        if (badFile.isNotEmpty()) throw IllegalArgumentException(
            "Illegal character(s) in target filename: " +
                badFile.joinToString(", ") { "\"$it\" (${CHAR_NAMES[it]})" } +
                ". MediaWiki forbids these in file names. Please rename (e.g. \":\" → \" –\").")
        val bad = name.filter { it in FORBIDDEN_TITLE_CHARS || it.code < 32 }.toSortedSet()
        if (bad.isNotEmpty()) throw IllegalArgumentException(
            "Invalid characters in target filename: " + bad.joinToString(" ") { "'$it'" } +
                " (not allowed: # < > [ ] | { } and control characters).")
        if (name.contains('�')) throw IllegalArgumentException(
            "Target filename contains the Unicode replacement character.")
        if (PERCENT_RE.containsMatchIn(name)) throw IllegalArgumentException(
            "Target filename contains a percent sequence (e.g. \"%20\"). Please write the character itself.")
        if (ENTITY_RE.containsMatchIn(name)) throw IllegalArgumentException(
            "Target filename contains an HTML character reference (e.g. \"&amp;\"). Please write the character itself.")
        if (name.contains("~~~")) throw IllegalArgumentException(
            "Target filename contains \"~~~\", which MediaWiki reserves for signatures.")
        val st = splitext(name).first
        if (st == "." || st == ".." || st.startsWith("./") || st.startsWith("../") ||
            st.contains("/./") || st.contains("/../") || st.endsWith("/.") || st.endsWith("/..")
        ) throw IllegalArgumentException("Target filename looks like a relative path.")
        if (name.isNotEmpty() && name[0].isLowerCase()) name = name[0].uppercaseChar() + name.substring(1)
        if (name.toByteArray(Charsets.UTF_8).size > 240) throw IllegalArgumentException(
            "Target filename too long (max. ~240 bytes).")
        return name
    }

    /** Audio extensions Commons accepts; the music workflow uploads these. */
    val AUDIO_EXTS = listOf(".ogg", ".oga", ".opus", ".flac", ".wav", ".mp3", ".webm")

    // ── gallery ──────────────────────────────────────────────────────────
    fun galleryEntries(entries: List<Pair<String, String>>): String {
        val sb = StringBuilder()
        for ((fname, caption) in entries) {
            var name = extractNameFromCaption(caption)
            if (!name.isNullOrEmpty()) {
                name = name.replace("|", "-").replace("\n", " ").replace("\r", "").replace("<", "&lt;")
                sb.append("File:$fname|$name\n")
            } else sb.append("File:$fname\n")
        }
        return sb.toString()
    }

    fun galleryText(existing: String?, newEntries: String): String {
        val open = "<gallery mode=\"packed-hover\" heights=\"240\">"
        val close = "</gallery>"
        if (!existing.isNullOrEmpty() && existing.contains(close)) {
            val idx = existing.lastIndexOf(close)
            return existing.substring(0, idx) + newEntries + existing.substring(idx)
        }
        if (!existing.isNullOrEmpty()) return existing.trimEnd() + "\n\n" + open + "\n" + newEntries + close
        return open + "\n" + newEntries + close
    }

    // ── statements ───────────────────────────────────────────────────────
    val STATEMENT_PROPERTY_RE = Regex("^P[1-9]\\d{0,9}$")
    private val STATEMENT_QID_RE = Regex("^Q[1-9]\\d{0,12}$")

    fun statementClaims(statements: Map<String, String>, taken: Set<String> = emptySet()): List<Pair<String, ClaimValue>> {
        val out = mutableListOf<Pair<String, ClaimValue>>()
        for ((prop, text) in statements) {
            if (!STATEMENT_PROPERTY_RE.matches(prop)) continue
            if (prop in taken || pyStrip(text).isEmpty()) continue
            val parts = text.split(';').map { pyStrip(it) }.filter { it.isNotEmpty() }
            if (parts.isNotEmpty() && parts.all { STATEMENT_QID_RE.matches(it) }) {
                for (q in parts.distinct()) out.add(prop to ClaimValue.Item(q))
            } else out.add(prop to ClaimValue.Str(pyStrip(text)))
        }
        return out
    }
}

/** A structured-data claim value, mirroring api._datavalue's tagged tuples. */
sealed class ClaimValue {
    data class Item(val qid: String) : ClaimValue()
    data class Coord(val lat: Double, val lon: Double) : ClaimValue()
    data class Time(val isoDate: String) : ClaimValue()
    data class Quantity(val amount: Double, val unitQid: String?) : ClaimValue()
    data class Str(val text: String) : ClaimValue()
    data class Mono(val text: String, val lang: String) : ClaimValue()

    /** The Wikibase datavalue, or null when the value is unusable. */
    fun datavalue(): Map<String, Any?>? = when (this) {
        is Coord -> mapOf("type" to "globecoordinate", "value" to linkedMapOf(
            "latitude" to lat, "longitude" to lon, "altitude" to null,
            "precision" to 1e-6, "globe" to "http://www.wikidata.org/entity/Q2"))
        is Time -> mapOf("type" to "time", "value" to linkedMapOf(
            "time" to "+${isoDate}T00:00:00Z", "timezone" to 0, "before" to 0, "after" to 0,
            "precision" to 11, "calendarmodel" to "http://www.wikidata.org/entity/Q1985727"))
        is Mono -> mapOf("type" to "monolingualtext", "value" to linkedMapOf("text" to text, "language" to lang))
        is Str -> mapOf("type" to "string", "value" to text)
        is Quantity -> mapOf("type" to "quantity", "value" to linkedMapOf(
            "amount" to PyFormat.plusG10(amount),
            "unit" to (if (unitQid.isNullOrEmpty()) "1" else "http://www.wikidata.org/entity/$unitQid")))
        is Item -> {
            val m = Regex("^Q(\\d+)$", RegexOption.IGNORE_CASE).matchEntire(qid.trim())
            if (m == null) null else {
                val n = m.groupValues[1].toLong()
                mapOf("type" to "wikibase-entityid", "value" to linkedMapOf(
                    "entity-type" to "item", "numeric-id" to n, "id" to "Q$n"))
            }
        }
    }
}

/** Python's '%+.10g' - the exact amount string api._datavalue sends. */
object PyFormat {
    fun plusG10(v: Double): String {
        if (v == 0.0) return "+0"
        val sign = if (v < 0) "-" else "+"
        val bd = java.math.BigDecimal(Math.abs(v)).round(java.math.MathContext(10))
        val exp = bd.precision() - bd.scale() - 1
        return if (exp < -4 || exp >= 10) {
            val unscaled = bd.unscaledValue().toString().trimEnd('0').ifEmpty { "0" }
            val mant = if (unscaled.length > 1) unscaled[0] + "." + unscaled.substring(1) else unscaled
            val e = if (exp < 0) "-" + String.format(Locale.ROOT, "%02d", -exp) else "+" + String.format(Locale.ROOT, "%02d", exp)
            "$sign${mant}e$e"
        } else {
            sign + bd.stripTrailingZeros().toPlainString()
        }
    }
}
