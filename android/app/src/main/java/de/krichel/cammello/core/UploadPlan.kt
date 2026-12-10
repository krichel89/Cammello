package de.krichel.cammello.core

import java.util.Locale

/**
 * Everything the desktop's mw_upload + UploadWorker do BEFORE a request
 * goes out, as pure functions: compose the description from the workflow
 * fields, merge base and per-file text, and turn the result into the file
 * page, the captions and the claims. No Android, no network - UploadPlanTest
 * runs it on the JVM.
 */
object UploadPlan {

    /** The batch values shared by all files of one upload run. */
    data class Batch(
        val workflow: Workflows.Workflow,
        /** internal field name -> text, as typed in the form */
        val values: Map<String, String>,
        val creatorQid: String = "",
        val copyrightQid: String = "",
        val licenseQid: String = "",
        val otherFields: String = "",
        val captionLang: String = "en",
        val descLang: String = "en",
        val depictsOverride: String = "",
        val captureSdc: Boolean = true,
    )

    data class FileItem(
        val uri: String,
        val sourceName: String,
        val targetName: String = "",
        /** "YYYY-MM-DD HH:MM:SS" like the desktop's date column */
        val date: String = "",
        val caption: String = "",
        val description: String = "",
        val depicts: String = "",
        val gps: Pair<Double, Double>? = null,
        /** exposure_time, f_number, iso, focal_length from EXIF */
        val capture: Map<String, Double> = emptyMap(),
    )

    data class Prepared(
        val filename: String,
        val wikitext: String,
        val labels: Map<String, String>,
        val claims: List<Pair<String, ClaimValue>>,
        val galleryPage: String?,
        val galleryCaption: String,
        val notes: List<String>,
    )

    private fun visible(b: Batch, field: String) = !b.workflow.isHidden(field)
    private fun v(b: Batch, field: String) = if (visible(b, field)) (b.values[field] ?: "").trim() else ""

    /** Lines "en: Text" / "en=Text" / "caption_en=Text" -> caption_xx= lines. */
    fun baseCaptionLines(text: String): List<String> {
        val out = mutableListOf<String>()
        for (line in text.lines()) {
            val m = Regex("^\\s*(?:caption_)?(${Sdc.LANG_CODE})\\s*[:=]\\s*(.+)$").find(line) ?: continue
            out.add("caption_${Sdc.normalizeLang(m.groupValues[1])}=${m.groupValues[2].trim()}")
        }
        return out
    }

    /** _full_base_text: the settings' SDC lines plus the base description. */
    fun baseText(b: Batch): String {
        val parts = mutableListOf<String>()
        val sdc = mutableListOf<String>()
        if (b.creatorQid.isNotBlank()) sdc.add("creator=${b.creatorQid.trim()}")
        if (b.copyrightQid.isNotBlank()) sdc.add("copyright=${b.copyrightQid.trim()}")
        if (b.licenseQid.isNotBlank()) sdc.add("license=${b.licenseQid.trim()}")
        if (sdc.isNotEmpty()) parts.add(sdc.joinToString("\n"))
        val base = mutableListOf<String>()
        if (visible(b, "captions_basis")) base += baseCaptionLines(b.values["captions_basis"] ?: "")
        v(b, "ersteller").let { if (it.isNotEmpty() && b.creatorQid.isBlank()) base.add("creator=$it") }
        v(b, "zeigt").let { if (it.isNotEmpty()) base.add("depicts=$it") }
        if (visible(b, "falls_kein_depicts") && b.depictsOverride.isNotBlank()) base.add("depicts_override=${b.depictsOverride}")
        v(b, "entstanden_waehrend").let { if (it.isNotEmpty()) base.add("created_during=$it") }
        v(b, "galerieseite").let { if (it.isNotEmpty()) base.add("gallery_suffix=$it") }
        v(b, "objektstandort").let { if (it.isNotEmpty()) base.add("object_coordinates=$it") }
        for (c in Workflows.splitList(v(b, "kategorien"))) {
            val n = Sdc.normalizeCategoryName(c)
            if (n.isNotEmpty()) base.add("[[Category:$n]]")
        }
        v(b, "basisbeschreibung").let { if (it.isNotEmpty()) base.add(it) }
        v(b, "zusatz_wikitext").let { if (it.isNotEmpty()) base.add(it) }
        if (base.isNotEmpty()) parts.add(base.joinToString("\n"))
        return parts.joinToString("\n")
    }

    fun fileText(b: Batch, f: FileItem): String {
        val lines = mutableListOf<String>()
        if (f.caption.isNotBlank()) lines.add("caption_${Sdc.normalizeLang(b.captionLang)}=${f.caption.trim().replace('\n', ' ')}")
        if (f.depicts.isNotBlank()) lines.add("depicts=${f.depicts.trim()}")
        if (visible(b, "kamerastandort") && f.gps != null)
            lines.add(String.format(Locale.ROOT, "coordinates=%.6f, %.6f", f.gps.first, f.gps.second))
        if (f.description.isNotBlank()) lines.add("{{${Sdc.normalizeLang(b.descLang)}|1=${f.description.trim()}}}")
        return lines.joinToString("\n")
    }

    fun row(b: Batch, f: FileItem): MutableMap<String, String> {
        val row = linkedMapOf(
            "date" to f.date, "author" to v(b, "autor"), "source" to v(b, "quelle"),
            "permission" to v(b, "genehmigung"), "license_text" to v(b, "lizenz"),
            "other_templates" to v(b, "vorlagen"), "photographer_category" to v(b, "fotografen_kategorie"),
            "other_fields" to b.otherFields.trim(), "template" to "Information")
        if (b.workflow.isMusic) for (n in Workflows.DEFAULT_OFF) row[n] = v(b, n)
        return row
    }

    /**
     * The worker's pre-upload half for one file. `existingCategories` is the
     * one network question (music categories) and is only called for the
     * music workflow.
     */
    fun prepare(b: Batch, f: FileItem, existingCategories: (List<String>) -> Set<String> = { emptySet() }): Prepared {
        val notes = mutableListOf<String>()
        val filename = Sdc.normalizeCommonsFilename(f.targetName.ifBlank { f.sourceName }, f.sourceName)
        val (descAll, mergeWarnings) = Sdc.mergeDescriptions(baseText(b), fileText(b, f))
        notes += mergeWarnings
        val row = row(b, f)
        val page = page(row, descAll, b.workflow.isMusic, existingCategories)
        notes += page.notes
        val sd = page.sd
        // Structured data, in the order the worker builds it.
        val labels = LinkedHashMap<String, String>()
        val claims = mutableListOf<Pair<String, ClaimValue>>()
        for ((key, value) in sd) {
            when {
                key.startsWith("caption_") -> labels[key.substring(8)] = value
                key.startsWith("alt_") -> if (value.isNotBlank()) claims.add(Sdc.ALT_TEXT_PROPERTY to ClaimValue.Mono(value.trim(), key.substring(4)))
                key in Sdc.PROPERTY_MAP -> {
                    val prop = Sdc.PROPERTY_MAP.getValue(key)
                    when (key) {
                        "coordinates", "object_coordinates" ->
                            Sdc.parseCoordinates(value)?.let { claims.add(prop to ClaimValue.Coord(it.first, it.second)) }
                        "depicts" -> for (q in value.split(Regex("[;,]"))) { val t = q.trim(); if (t.isNotEmpty()) claims.add(prop to ClaimValue.Item(t)) }
                        else -> claims.add(prop to ClaimValue.Item(value))
                    }
                }
            }
        }
        if (b.captureSdc) {
            for ((key, prop, unit) in listOf(
                Triple("exposure_time", "P6757", "Q11574"), Triple("f_number", "P6790", null),
                Triple("iso", "P6789", null), Triple("focal_length", "P2151", "Q174789"))) {
                f.capture[key]?.let { claims.add(prop to ClaimValue.Quantity(it, unit)) }
            }
            val datePart = (row["date"] ?: "").take(10)
            if (Regex("^\\d{4}-\\d{2}-\\d{2}$").matches(datePart)) claims.add("P571" to ClaimValue.Time(datePart))
            val mime = when (Sdc.splitext(f.sourceName).second.lowercase(Locale.ROOT)) {
                ".jpg", ".jpeg" -> "image/jpeg"; ".png" -> "image/png"; ".tif", ".tiff" -> "image/tiff"
                ".webp" -> "image/webp"; else -> null
            }
            if (mime != null) claims.add("P1163" to ClaimValue.Str(mime))
            val bare = (row["source"] ?: "").trim().trim('{', '}', ' ').trim().lowercase(Locale.ROOT)
            if (bare in Sdc.OWN_WORK_TEMPLATES) claims.add(Sdc.SOURCE_PROPERTY to ClaimValue.Item(Sdc.SOURCE_OWN_WORK))
        }
        if (b.workflow.statements.isNotEmpty()) {
            claims += Sdc.statementClaims(b.workflow.statements, claims.map { it.first }.toSet())
        }
        val gallery = sd["gallery_suffix"]?.trim()?.ifEmpty { null }
        return Prepared(filename, page.wikitext, labels, claims, gallery, sd["caption_en"] ?: "", notes)
    }

    class Page(val wikitext: String, val sd: Map<String, String>, val notes: List<String>)

    /**
     * The worker's page-building half: description_all + batch row -> file
     * page. Pure; `existingCategories` is only asked in the music workflow.
     */
    fun page(row0: Map<String, String>, descAll: String, music: Boolean,
             existingCategories: (List<String>) -> Set<String> = { emptySet() }): Page {
        val notes = mutableListOf<String>()
        val row = LinkedHashMap(row0)
        val (sd, clean0) = Sdc.extractStructuredData(descAll)
        var cleanDesc = clean0
        var otherTemplates = row["other_templates"] ?: ""
        var licenseText = row["license_text"] ?: ""
        for (k in listOf("author", "source", "permission", "other_fields")) row[k] = Sdc.stripSectionHeadings(row[k]).first
        cleanDesc = Sdc.stripSectionHeadings(cleanDesc).first
        otherTemplates = Sdc.stripSectionHeadings(otherTemplates).first
        licenseText = Sdc.stripSectionHeadings(licenseText).first

        val (cats, afterCats) = Sdc.collectCategories(cleanDesc)
        cleanDesc = afterCats
        val seen = cats.toMutableSet()
        val (hoistedDesc, hoisted) = Sdc.hoistNonlangTemplates(cleanDesc)
        cleanDesc = hoistedDesc
        if (hoisted.isNotEmpty()) {
            val packed = otherTemplates.replace(Regex("\\s+"), "")
            val additions = hoisted.filter { it.replace(Regex("\\s+"), "") !in packed }
            if (additions.isNotEmpty()) {
                val joined = additions.joinToString("\n")
                otherTemplates = if (otherTemplates.isNotBlank()) Sdc.pyStrip(otherTemplates.trimEnd() + "\n" + joined) else joined
            }
        }
        if (!music) {
            val pcat = Sdc.normalizeCategoryName((row["photographer_category"] ?: "").replace(Regex("[\\[\\]{}|<>#]"), ""))
            if (pcat.isNotEmpty()) {
                val line = "[[Category:$pcat]]"
                if (seen.add(line)) cats.add(line)
            }
        }
        if (seen.add(Sdc.TRACKING_CATEGORY_WIKITEXT)) cats.add(Sdc.TRACKING_CATEGORY_WIKITEXT)
        Sdc.wikiportraitsMaintenanceCategory(sd, cats.joinToString(" ") + " " + otherTemplates)?.let {
            if (seen.add(it)) cats.add(it)
        }

        val wikitext: String
        if (music) {
            val values = LinkedHashMap(row)
            values["quelle"] = row["source"] ?: ""
            values["genehmigung"] = row["permission"] ?: ""
            for (k in Sdc.MUSIC_SEL_NAMES) sd[k]?.takeIf { it.isNotEmpty() }?.let { values[k] = it }
            val candidates = Music.categoryCandidates(values).filter { "[[Category:$it]]" !in seen }
            if (candidates.isNotEmpty()) {
                val existing = try { existingCategories(candidates.map { "Category:$it" }) } catch (e: Exception) {
                    notes.add("Categories could not be checked (${e.message}); none were added automatically."); emptySet()
                }
                for (c in candidates) {
                    if ("Category:$c" in existing) { cats.add("[[Category:$c]]"); seen.add("[[Category:$c]]") }
                    else notes.add("Category \"$c\" does not exist on Commons and was skipped.")
                }
            }
            wikitext = Music.buildWikitext(values, cleanDesc, cats, otherTemplates)
        } else {
            val coords = Sdc.parseCoordinates(sd["coordinates"])
            if (coords == null && !sd["coordinates"].isNullOrBlank()) notes.add("Coordinates unusable, skipped: ${sd["coordinates"]}")
            val obj = Sdc.parseCoordinates(sd["object_coordinates"])
            if (obj == null && !sd["object_coordinates"].isNullOrBlank()) notes.add("Object coordinates unusable, skipped: ${sd["object_coordinates"]}")
            wikitext = Sdc.buildPhotoWikitext(row, cleanDesc, cats, otherTemplates, licenseText, coords, obj)
        }

        return Page(wikitext, sd, notes)
    }

    /** The wbeditentity payload (labels + deduplicated claims), or null when empty. */
    fun sdcPayload(labels: Map<String, String>, claims: List<Pair<String, ClaimValue>>): Map<String, Any?>? {
        val labelsData = LinkedHashMap<String, Any?>()
        for ((lang, value) in labels) if (value.isNotEmpty()) labelsData[lang] = linkedMapOf("language" to lang, "value" to value)
        val claimsData = mutableListOf<Any?>()
        val seen = mutableSetOf<String>()
        for ((prop, value) in claims) {
            val dv = value.datavalue() ?: continue
            if (!seen.add(Json.write(listOf(prop, dv)))) continue
            claimsData.add(linkedMapOf(
                "mainsnak" to linkedMapOf("snaktype" to "value", "property" to prop, "datavalue" to dv),
                "type" to "statement", "rank" to "normal"))
        }
        if (labelsData.isEmpty() && claimsData.isEmpty()) return null
        val data = LinkedHashMap<String, Any?>()
        if (labelsData.isNotEmpty()) data["labels"] = labelsData
        if (claimsData.isNotEmpty()) data["claims"] = claimsData
        return data
    }
}
