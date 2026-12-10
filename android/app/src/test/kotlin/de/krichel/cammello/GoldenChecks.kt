package de.krichel.cammello

import de.krichel.cammello.core.ClaimValue
import de.krichel.cammello.core.Json
import de.krichel.cammello.core.Music
import de.krichel.cammello.core.PyFormat
import de.krichel.cammello.core.Sdc
import de.krichel.cammello.core.Toml
import de.krichel.cammello.core.UploadPlan
import de.krichel.cammello.core.Workflows

/**
 * Feeds the inputs of golden.json (made by android/tools/make_golden.py from
 * the DESKTOP code) to the Kotlin port and lists every difference. Plain
 * Kotlin, so it runs as a JUnit test in CI and from the command line.
 */
object GoldenChecks {

    @Suppress("UNCHECKED_CAST")
    private fun m(x: Any?) = x as Map<String, Any?>
    private fun s(x: Any?) = x as String?
    @Suppress("UNCHECKED_CAST")
    private fun strMap(x: Any?) = (x as Map<String, Any?>).mapValues { it.value as String }
    @Suppress("UNCHECKED_CAST")
    private fun strList(x: Any?) = (x as List<Any?>).map { it as String }

    /** Re-serialise so number spelling (1e-06 vs 1.0E-6) does not count. */
    private fun canon(x: Any?): String = Json.write(normalize(x))
    private fun normalize(x: Any?): Any? = when (x) {
        is Map<*, *> -> x.entries.sortedBy { it.key.toString() }.associate { it.key.toString() to normalize(it.value) }
        is List<*> -> x.map { normalize(it) }
        is Number -> x.toDouble()
        else -> x
    }

    fun run(goldenText: String): List<String> {
        val fails = mutableListOf<String>()
        val cases = Json.parse(goldenText) as List<*>
        for ((i, c) in cases.withIndex()) {
            val case = m(c)
            val kind = case["kind"] as String
            val inp = m(case["in"])
            val out = m(case["out"])
            fun check(what: String, expected: Any?, actual: Any?) {
                if (canon(expected) != canon(actual)) fails.add("#$i $kind $what\n  expected: ${canon(expected)}\n  actual:   ${canon(actual)}")
            }
            try {
                when (kind) {
                    "merge" -> {
                        val (text, warnings) = Sdc.mergeDescriptions(s(inp["base"]), s(inp["file"]))
                        check("text", out["text"], text)
                        check("warnings", out["warnings"], warnings)
                    }
                    "page" -> {
                        val p = UploadPlan.page(strMap(inp["row"]), s(inp["desc"])!!, false)
                        check("wikitext", out["wikitext"], p.wikitext)
                        check("sd", out["sd"], p.sd)
                        val claims = mutableListOf<Pair<String, ClaimValue>>()
                        val labels = LinkedHashMap<String, String>()
                        for ((key, value) in p.sd) when {
                            key.startsWith("caption_") -> labels[key.substring(8)] = value
                            key.startsWith("alt_") -> claims.add(Sdc.ALT_TEXT_PROPERTY to ClaimValue.Mono(value.trim(), key.substring(4)))
                            key in Sdc.PROPERTY_MAP -> {
                                val prop = Sdc.PROPERTY_MAP.getValue(key)
                                when (key) {
                                    "coordinates", "object_coordinates" -> Sdc.parseCoordinates(value)?.let { claims.add(prop to ClaimValue.Coord(it.first, it.second)) }
                                    "depicts" -> value.split(Regex("[;,]")).map { it.trim() }.filter { it.isNotEmpty() }.forEach { claims.add(prop to ClaimValue.Item(it)) }
                                    else -> claims.add(prop to ClaimValue.Item(value))
                                }
                            }
                        }
                        check("payload", out["payload"], UploadPlan.sdcPayload(labels, claims))
                    }
                    "filename" -> {
                        val r = try { Sdc.normalizeCommonsFilename(s(inp["target"]), s(inp["source"])!!) } catch (e: IllegalArgumentException) { null }
                        if (out.containsKey("error")) { if (r != null) fails.add("#$i filename ${inp["target"]}: expected an error, got '$r'") }
                        else check("name ${inp["target"]}", out["ok"], r)
                    }
                    "gallery" -> {
                        val entries = (inp["entries"] as List<*>).map { val l = it as List<*>; (l[0] as String) to (l[1] as String) }
                        val e = Sdc.galleryEntries(entries)
                        check("entries", out["entries"], e)
                        check("text", out["text"], Sdc.galleryText(s(inp["existing"]), e))
                    }
                    "statements" -> {
                        val claims = Sdc.statementClaims(strMap(inp["s"]), strList(inp["taken"]).toSet()).map { (p, v) ->
                            listOf(p, when (v) { is ClaimValue.Item -> v.qid; is ClaimValue.Str -> listOf("string", v.text); else -> v.toString() })
                        }
                        check("claims", out["claims"], claims)
                    }
                    "quantity" -> check("amount ${inp["amount"]}", out["s"], PyFormat.plusG10((inp["amount"] as Number).toDouble()))
                    "music" -> {
                        val values = strMap(inp["values"])
                        check("wikitext", out["wikitext"], Music.buildWikitext(values, s(inp["desc"])!!, strList(inp["cats"]), s(inp["extra"])!!))
                        check("candidates", out["candidates"], Music.categoryCandidates(values))
                    }
                    "deathyear" -> check("${inp["t"]}", out["s"], Music.withDeathyear(s(inp["t"]), s(inp["y"])))
                    "workflows" -> {
                        val w = mutableListOf<String>()
                        val got = Workflows.fromToml(Toml.parse(s(inp["text"])!!), w).map {
                            linkedMapOf("key" to it.key, "label" to it.label, "date" to it.date, "hide" to it.hide,
                                "show" to it.show, "preset" to it.preset, "set" to it.set, "example" to it.example,
                                "statements" to it.statements)
                        }
                        check("entries ${inp["name"]}", out["entries"], got)
                        check("warning count ${inp["name"]}", out["warnings"], w.size)
                    }
                    else -> fails.add("#$i unknown kind $kind")
                }
            } catch (e: Exception) {
                fails.add("#$i $kind threw $e")
            }
        }
        return fails
    }

    @JvmStatic
    fun main(args: Array<String>) {
        val text = java.io.File(args.firstOrNull() ?: "app/src/test/resources/golden.json").readText()
        val fails = run(text)
        fails.forEach { println("FAIL $it") }
        println(if (fails.isEmpty()) "ALL GOLDEN CASES PASS" else "${fails.size} FAILURE(S)")
        if (fails.isNotEmpty()) System.exit(1)
    }
}
