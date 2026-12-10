package de.krichel.cammello

import de.krichel.cammello.core.Toml
import de.krichel.cammello.core.UploadPlan
import de.krichel.cammello.core.Workflows
import de.krichel.cammello.net.OAuth
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class GoldenTest {
    private fun golden(): String =
        javaClass.classLoader!!.getResourceAsStream("golden.json")!!.readBytes().toString(Charsets.UTF_8)

    @Test
    fun portMatchesDesktop() {
        val fails = GoldenChecks.run(golden())
        assertTrue(fails.joinToString("\n"), fails.isEmpty())
    }

    @Test
    fun pkceAndCodeParsing() {
        val (v, c) = OAuth.makePkce()
        assertEquals(128, v.length)
        assertEquals(43, c.length)
        assertTrue(!c.contains('='))
        assertEquals("abc", OAuth.codeFromInput("http://127.0.0.1:8127/cammello/?code=abc&state=x"))
        assertEquals("abc", OAuth.codeFromInput(" abc "))
        assertTrue(OAuth.authorizeUrl("s", "c").contains("redirect_uri=http%3A%2F%2F127.0.0.1%3A8127%2Fcammello%2F"))
    }

    @Test
    fun prepareBuildsAWholeUpload() {
        val wf = Workflows.BUILTIN[0]
        val batch = UploadPlan.Batch(wf, mapOf(
            "autor" to "[[User:Seewolf|Harald Krichel]]", "quelle" to "{{own}}", "lizenz" to "{{Cc-by-sa-4.0}}",
            "vorlagen" to "{{WikiPortraits Berlinale 2026}}", "kategorien" to "Berlinale 2026; Photographs by X",
            "zeigt" to "Q1", "galerieseite" to "Berlinale 2026", "kamerastandort" to "ignored"),
            licenseQid = "Q18199165", copyrightQid = "Q73566113")
        val f = UploadPlan.FileItem("content://x", "IMG_1.JPG", "Anna Muster at the Berlinale 2026", "2026-02-14 19:30:00",
            caption = "Anna Muster at the Berlinale 2026", depicts = "Q2", gps = 52.5 to 13.4,
            capture = mapOf("exposure_time" to 0.004, "iso" to 800.0))
        val p = UploadPlan.prepare(batch, f)
        assertEquals("Anna Muster at the Berlinale 2026.JPG", p.filename)
        assertTrue(p.wikitext, p.wikitext.contains("[[Category:Berlinale 2026]]"))
        // portraits hides the camera position: no {{Location dec}} even with GPS
        assertTrue(p.wikitext, !p.wikitext.contains("Location dec"))
        assertEquals("Berlinale 2026", p.galleryPage)
        val props = p.claims.map { it.first }
        assertEquals(listOf("P6216", "P275", "P180", "P180", "P6757", "P6789", "P571", "P1163", "P7482"), props)
    }

    @Test
    fun tomlEdgeCases() {
        val t = Toml.parse("a = \"\"\"\nline1\nline2\"\"\"\nb = '''x\\y'''\nc = [\n 'p', # c\n \"q\",\n]\n[t.u]\nk = 1\n")
        assertEquals("line1\nline2", t["a"])
        assertEquals("x\\y", t["b"])
        assertEquals(listOf("p", "q"), t["c"])
    }
}
