package de.krichel.cammello.net

import de.krichel.cammello.core.Json
import de.krichel.cammello.core.Sdc
import de.krichel.cammello.core.arr
import de.krichel.cammello.core.has
import de.krichel.cammello.core.obj
import de.krichel.cammello.core.str
import java.io.InputStream
import java.security.MessageDigest

/** Where the access token comes from; refresh() returns the new one or null. */
interface TokenSource {
    fun access(): String?
    fun refresh(): String?
}

class ApiError(msg: String, val code: String? = null, val retried: Boolean = false) : Exception(msg)
class EditConflict(msg: String) : Exception(msg)

/** A local file to upload, readable more than once (retry, sha1 check, chunks). */
class UploadSource(val name: String, val size: Long, val open: () -> InputStream)

/**
 * Port of api.MediaWikiApi for the OAuth 2.0 path: Bearer header, one
 * refresh-and-retry on an expired token, retries on 429/5xx with the
 * server's Retry-After, CSRF token cache, plain and chunked upload, SDC,
 * purge, existence check and conflict-safe gallery edits.
 */
class CommonsApi(
    private val tokens: TokenSource,
    private val log: (String) -> Unit = {},
    val apiUrl: String = "https://commons.wikimedia.org/w/api.php",
    private val sleep: (Long) -> Unit = { Thread.sleep(it) },
) {
    companion object {
        val RETRY_STATUS = setOf(429, 500, 502, 503, 504)
        val RETRY_WAITS = listOf(3, 8, 20)
        const val RETRY_AFTER_MAX = 120
        const val CHUNKED_ABOVE = 95L * 1024 * 1024
        const val CHUNK_SIZE = 4 * 1024 * 1024
        const val COMMENT = "Uploaded with Cammello"
    }

    private var csrf: String? = null
    var lastRetried = false
        private set
    @Volatile var cancelled = false

    private fun bearerExpired(r: Response): Boolean {
        if (r.code == 401) return true
        if (r.code == 200) {
            val err = try { Json.parse(r.body).obj("error").str("code") } catch (e: Exception) { null }
            return err?.startsWith("mwoauth-invalid-authorization") == true
        }
        return false
    }

    private fun send(method: String, desc: String, params: Map<String, String>, file: FilePart?,
                     timeoutMs: Int, onProgress: ((Long, Long) -> Unit)?): Response {
        var token = tokens.access() ?: throw ApiError("Not signed in.")
        lastRetried = false
        var refreshed = false
        var attempt = 0
        while (true) {
            val r = try {
                Http.request(method, apiUrl, params, mapOf("Authorization" to "Bearer $token"), file, timeoutMs, onProgress)
            } catch (e: Exception) {
                throw ApiError("Network error during $desc: ${e.message ?: e}")
            }
            if (!refreshed && bearerExpired(r)) {
                refreshed = true
                val fresh = try { tokens.refresh() } catch (e: Exception) { log("Bearer refresh failed: ${e.message}"); null }
                if (fresh != null) {
                    log("Access token expired - refreshed, retrying $desc once.")
                    token = fresh
                    continue
                }
                return r
            }
            if (r.code !in RETRY_STATUS || attempt >= RETRY_WAITS.size) return r
            var wait = RETRY_WAITS[attempt]
            r.header("Retry-After")?.trim()?.toIntOrNull()?.let { wait = maxOf(wait, minOf(RETRY_AFTER_MAX, it)) }
            log("HTTP ${r.code} during $desc - retry ${attempt + 1}/${RETRY_WAITS.size} in $wait s.")
            lastRetried = true
            attempt++
            sleep(wait * 1000L)
        }
    }

    private fun json(r: Response, desc: String): Any? {
        if (r.code != 200) throw ApiError("HTTP ${r.code} during $desc. Response: ${r.body.take(2000)}")
        return try { Json.parse(r.body) } catch (e: Exception) {
            throw ApiError("Non-JSON response during $desc (rate limit, maintenance or file too large). Response: ${r.body.take(2000)}")
        }
    }

    private fun errorOf(data: Any?): Pair<String, String>? {
        if (!data.has("error")) return null
        val err = data.obj("error")
        return (err.str("code") ?: "unknown") to (err.str("info") ?: Json.write(err))
    }

    fun get(desc: String, params: Map<String, String>): Any? =
        json(send("GET", desc, params + mapOf("format" to "json"), null, 60_000, null), desc)

    fun csrfToken(): String {
        csrf?.let { return it }
        val d = get("csrf token", mapOf("action" to "query", "meta" to "tokens", "type" to "csrf"))
        val t = d.obj("query").obj("tokens").str("csrftoken") ?: throw ApiError("No CSRF token received.")
        if (t == "+\\") throw ApiError("Not signed in (anonymous token).")
        csrf = t
        return t
    }

    fun clearToken() { csrf = null }

    fun whoami(): String {
        val d = get("userinfo", mapOf("action" to "query", "meta" to "userinfo"))
        errorOf(d)?.let { throw ApiError(it.second, it.first) }
        val info = d.obj("query").obj("userinfo")
        val name = info.str("name")
        if (name.isNullOrEmpty() || info.has("anon")) throw ApiError("The server did not recognise the sign-in.")
        return name
    }

    /** POST with CSRF; one new token on badtoken. -> (result, retried) */
    fun post(desc: String, data: Map<String, String>, file: FilePart? = null, timeoutMs: Int = 120_000,
             onProgress: ((Long, Long) -> Unit)? = null): Pair<Any?, Boolean> {
        for (attempt in 1..2) {
            val params = LinkedHashMap(data)
            params["token"] = csrfToken()
            params["format"] = "json"
            val r = send("POST", desc, params, file, timeoutMs, onProgress)
            val retried = lastRetried
            val result = json(r, desc)
            val err = errorOf(result) ?: return result to retried
            if (err.first in setOf("badtoken", "invalid-csrf-token") && attempt == 1) {
                log("badtoken - fetching new token, retrying."); clearToken(); continue
            }
            if (err.first in setOf("assertuserfailed", "mustbeloggedin") && attempt == 1) {
                log("Session lost - refreshing the sign-in, retrying.")
                clearToken()
                if (try { tokens.refresh() } catch (e: Exception) { null } != null) continue
            }
            throw ApiError("[${err.first}] ${err.second}", err.first, retried)
        }
        throw ApiError("$desc failed after retry (badtoken).")
    }

    // ── upload ───────────────────────────────────────────────────────────
    fun upload(filename: String, src: UploadSource, wikitext: String, ignoreWarnings: Boolean,
               onProgress: ((Long, Long) -> Unit)? = null): Boolean {
        log("Uploading \"$filename\" (${"%.1f".format(src.size / 1e6)} MB)…")
        val t0 = System.currentTimeMillis()
        val ok = if (src.size > CHUNKED_ABOVE) uploadChunked(filename, src, wikitext, ignoreWarnings, onProgress)
        else {
            val data = linkedMapOf("action" to "upload", "filename" to filename, "text" to wikitext,
                "comment" to COMMENT, "assert" to "user")
            if (ignoreWarnings) data["ignorewarnings"] = "1"
            val part = FilePart("file", src.name, src.size, src.open)
            val (result, retried) = try {
                post("upload $filename", data, part, 600_000, onProgress)
            } catch (e: ApiError) {
                if (e.code == "fileexists-no-change" && e.retried && storedAlready(filename, src)) return true
                throw e
            }
            outcome(result, filename, src, retried)
        }
        val took = (System.currentTimeMillis() - t0) / 1000.0
        if (ok && took >= 1.0 && src.size > 0) log("✓ Uploaded: \"$filename\" (${"%.1f".format(took)} s, ${"%.1f".format(src.size / 1e6 / took)} MB/s)")
        else if (ok) log("✓ Uploaded: \"$filename\"")
        return ok
    }

    private fun outcome(result: Any?, filename: String, src: UploadSource, retried: Boolean): Boolean {
        val up = result.obj("upload")
        val res = up.str("result")
        if (res == "Success") return true
        val warnings = up.obj("warnings")
        if (warnings.isNotEmpty()) {
            if (retried && warnings.containsKey("exists") && storedAlready(filename, src)) return true
            if (warnings.containsKey("badfilename"))
                throw ApiError("MediaWiki would store \"$filename\" as \"${warnings["badfilename"]}\". Please rename the file.")
            throw ApiError("Warnings: " + warnings.entries.joinToString(", ") { "${it.key}=${Json.write(it.value)}" }, "warnings")
        }
        throw ApiError("Upload failed (result=$res). Response: ${Json.write(result).take(2000)}")
    }

    fun sha1(src: UploadSource): String {
        val md = MessageDigest.getInstance("SHA-1")
        src.open().use { input ->
            val buf = ByteArray(1024 * 1024)
            while (true) { val n = input.read(buf); if (n < 0) break; md.update(buf, 0, n) }
        }
        return md.digest().joinToString("") { "%02x".format(it) }
    }

    fun storedAlready(filename: String, src: UploadSource): Boolean {
        return try {
            val d = get("sha1 check", mapOf("action" to "query", "titles" to "File:$filename",
                "prop" to "imageinfo", "iiprop" to "sha1", "formatversion" to "2"))
            val page = d.obj("query").arr("pages").firstOrNull()
            val remote = page.arr("imageinfo").firstOrNull().str("sha1")
            val same = !remote.isNullOrEmpty() && remote == sha1(src)
            if (same) log("✓ \"$filename\" was stored by the first attempt (the file on Commons is identical).")
            same
        } catch (e: Exception) {
            log("Could not compare \"$filename\" with Commons: ${e.message}"); false
        }
    }

    private fun uploadChunked(filename: String, src: UploadSource, wikitext: String, ignoreWarnings: Boolean,
                              onProgress: ((Long, Long) -> Unit)?): Boolean {
        log("\"$filename\" is larger than ${CHUNKED_ABOVE / 1024 / 1024} MB - chunked upload.")
        var filekey: String? = null
        var offset = 0L
        while (offset < src.size) {
            if (cancelled) throw ApiError("Cancelled during the chunked upload.")
            val chunk = readChunk(src, offset)
            val data = linkedMapOf("action" to "upload", "stash" to "1", "filename" to filename,
                "filesize" to src.size.toString(), "offset" to offset.toString(), "ignorewarnings" to "1",
                "assert" to "user")
            filekey?.let { data["filekey"] = it }
            val start = offset
            val (result, _) = post("upload $filename (chunk at $offset)", data,
                FilePart("chunk", src.name, chunk.size.toLong()) { chunk.inputStream() }, 300_000) { sent, _ ->
                onProgress?.invoke(start + sent, src.size)
            }
            val up = result.obj("upload")
            val res = up.str("result")
            filekey = up.str("filekey") ?: filekey
            if (res == "Success") break
            if (res != "Continue") throw ApiError("Chunked upload stopped (result=$res). Response: ${Json.write(result).take(2000)}")
            val newOffset = up.str("offset")?.toDoubleOrNull()?.toLong() ?: -1L
            if (newOffset <= offset) throw ApiError("Chunked upload: the server did not advance past byte $offset.")
            offset = newOffset
        }
        if (filekey == null) throw ApiError("Chunked upload: no file key received.")
        val data = linkedMapOf("action" to "upload", "filename" to filename, "filekey" to filekey,
            "text" to wikitext, "comment" to COMMENT, "assert" to "user")
        if (ignoreWarnings) data["ignorewarnings"] = "1"
        val (result, retried) = try {
            post("upload $filename (publish)", data, null, 600_000)
        } catch (e: ApiError) {
            if (e.code == "fileexists-no-change" && e.retried && storedAlready(filename, src)) return true
            throw e
        }
        return outcome(result, filename, src, retried)
    }

    private fun readChunk(src: UploadSource, offset: Long): ByteArray {
        src.open().use { input ->
            var skipped = 0L
            while (skipped < offset) {
                val n = input.skip(offset - skipped)
                if (n <= 0) { if (input.read() < 0) throw ApiError("File ended early."); skipped++ } else skipped += n
            }
            val len = minOf(CHUNK_SIZE.toLong(), src.size - offset).toInt()
            val buf = ByteArray(len)
            var got = 0
            while (got < len) { val n = input.read(buf, got, len - got); if (n < 0) break; got += n }
            if (got != len) throw ApiError("File ended early at byte ${offset + got}.")
            return buf
        }
    }

    // ── structured data, purge, existence ────────────────────────────────
    fun pageId(filename: String): Long? {
        val d = get("page-id", mapOf("action" to "query", "titles" to "File:$filename"))
        val pages = d.obj("query").obj("pages")
        val page = pages.values.firstOrNull() ?: return null
        val id = page.str("pageid")?.toDoubleOrNull()?.toLong()
        return if (id == null || id <= 0) null else id
    }

    fun setStructuredData(pageId: Long, payload: Map<String, Any?>) {
        post("wbeditentity M$pageId", linkedMapOf("action" to "wbeditentity", "id" to "M$pageId",
            "data" to Json.write(payload), "assert" to "user"))
        log("✓ Structured data set for M$pageId.")
    }

    fun purge(title: String): Boolean = try {
        val r = send("POST", "purge $title", mapOf("action" to "purge", "titles" to title,
            "forcelinkupdate" to "1", "format" to "json"), null, 60_000, null)
        val d = json(r, "purge")
        val ok = d.arr("purge").any { it.has("purged") }
        if (ok) log("✓ Purged (with link update): $title")
        ok
    } catch (e: Exception) { log("Purge failed for $title: ${e.message}"); false }

    fun existingPages(titles: List<String>): Set<String> {
        val found = mutableSetOf<String>()
        for (chunk in titles.filter { it.isNotEmpty() }.chunked(50)) {
            val q = get("page-exists", mapOf("action" to "query", "titles" to chunk.joinToString("|"))).obj("query")
            val back = HashMap<String, String>()
            for (n in q.arr("normalized")) { val to = n.str("to"); val from = n.str("from"); if (to != null && from != null) back[to] = from }
            for (page in q.obj("pages").values) {
                if (page.has("missing")) continue
                val title = page.str("title") ?: continue
                found.add(back[title] ?: title); found.add(title)
            }
        }
        return found
    }

    // ── gallery ──────────────────────────────────────────────────────────
    data class Page(val text: String?, val base: String, val start: String)

    fun readPage(title: String): Page {
        val d = get("read $title", mapOf("action" to "query", "titles" to title, "prop" to "revisions",
            "rvprop" to "content|timestamp", "rvslots" to "main", "curtimestamp" to "1", "formatversion" to "2"))
        errorOf(d)?.let { throw ApiError("[${it.first}] ${it.second}", it.first) }
        val page = d.obj("query").arr("pages").firstOrNull()
        val start = d.str("curtimestamp") ?: ""
        if (page == null || page.has("invalid")) throw ApiError("Could not read page \"$title\". Not editing it.")
        if (page.has("missing")) return Page(null, "", start)
        val rev = page.arr("revisions").firstOrNull()
        val text = rev.obj("slots").obj("main").str("content")
            ?: throw ApiError("Could not read page \"$title\" (no content). Not editing it.")
        return Page(text, rev.str("timestamp") ?: "", start)
    }

    fun setPageContent(title: String, content: String, summary: String, base: String?, start: String?, create: Boolean) {
        val data = linkedMapOf("action" to "edit", "title" to title, "text" to content, "summary" to summary, "assert" to "user")
        if (!base.isNullOrEmpty()) data["basetimestamp"] = base
        if (!start.isNullOrEmpty()) data["starttimestamp"] = start
        if (create) data["createonly"] = "1"
        try {
            post("edit $title", data)
        } catch (e: ApiError) {
            if (e.code in setOf("editconflict", "articleexists", "pagedeleted")) throw EditConflict(e.message ?: "")
            throw e
        }
        log("✓ Gallery \"$title\" updated.")
    }

    fun updateGallery(title: String, entries: List<Pair<String, String>>) {
        log("Updating gallery \"$title\" (${entries.size} entries)…")
        val newEntries = Sdc.galleryEntries(entries)
        val tries = 3
        for (attempt in 1..tries) {
            val page = readPage(title)
            try {
                setPageContent(title, Sdc.galleryText(page.text, newEntries), COMMENT, page.base, page.start, page.text == null)
                return
            } catch (e: EditConflict) {
                if (attempt == tries) throw ApiError("Gallery \"$title\" kept changing while it was being updated (${e.message}). " +
                    "The uploads are fine; add the files to the gallery by hand.")
                log("Gallery \"$title\" was changed by someone else meanwhile - reading it again ($attempt/${tries - 1}).")
            }
        }
    }
}
