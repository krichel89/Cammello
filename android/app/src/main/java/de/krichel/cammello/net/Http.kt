package de.krichel.cammello.net

import java.io.ByteArrayOutputStream
import java.io.InputStream
import java.io.OutputStream
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder

/** One file part of a multipart request. `open` is called again for a retry. */
class FilePart(val field: String, val filename: String, val size: Long, val open: () -> InputStream)

class Response(val code: Int, val body: String, val headers: Map<String, List<String>>) {
    fun header(name: String): String? =
        headers.entries.firstOrNull { it.key.equals(name, ignoreCase = true) }?.value?.firstOrNull()
}

/** Plain HttpURLConnection - no third-party HTTP client in the APK. */
object Http {
    var userAgent = "Cammello-Android (https://github.com/krichel89/Cammello; https://commons.wikimedia.org/wiki/User:Seewolf)"

    fun form(params: Map<String, String>): String = params.entries.joinToString("&") {
        URLEncoder.encode(it.key, "UTF-8") + "=" + URLEncoder.encode(it.value, "UTF-8")
    }

    fun request(
        method: String, url: String, params: Map<String, String> = emptyMap(),
        headers: Map<String, String> = emptyMap(), file: FilePart? = null,
        timeoutMs: Int = 120_000, onProgress: ((Long, Long) -> Unit)? = null,
    ): Response {
        val full = if (method == "GET" && params.isNotEmpty()) url + "?" + form(params) else url
        val c = URL(full).openConnection() as HttpURLConnection
        c.requestMethod = method
        c.connectTimeout = 30_000
        c.readTimeout = timeoutMs
        c.instanceFollowRedirects = true
        c.setRequestProperty("User-Agent", userAgent)
        c.setRequestProperty("Accept-Encoding", "identity")
        for ((k, v) in headers) c.setRequestProperty(k, v)
        try {
            if (method == "POST") {
                c.doOutput = true
                if (file == null) {
                    val body = form(params).toByteArray(Charsets.UTF_8)
                    c.setRequestProperty("Content-Type", "application/x-www-form-urlencoded; charset=UTF-8")
                    c.setFixedLengthStreamingMode(body.size)
                    c.outputStream.use { it.write(body) }
                } else {
                    writeMultipart(c, params, file, onProgress)
                }
            }
            val code = c.responseCode
            val stream = (if (code >= 400) c.errorStream else c.inputStream)
            val text = stream?.use { readAll(it) } ?: ""
            return Response(code, text, c.headerFields.filterKeys { it != null })
        } finally {
            c.disconnect()
        }
    }

    private fun writeMultipart(c: HttpURLConnection, params: Map<String, String>, file: FilePart,
                               onProgress: ((Long, Long) -> Unit)?) {
        val boundary = "----Cammello" + java.util.UUID.randomUUID().toString().replace("-", "")
        c.setRequestProperty("Content-Type", "multipart/form-data; boundary=$boundary")
        val head = ByteArrayOutputStream()
        for ((k, v) in params) {
            head.write("--$boundary\r\nContent-Disposition: form-data; name=\"${esc(k)}\"\r\n\r\n".toByteArray())
            head.write(v.toByteArray(Charsets.UTF_8))
            head.write("\r\n".toByteArray())
        }
        head.write(("--$boundary\r\nContent-Disposition: form-data; name=\"${esc(file.field)}\"; " +
            "filename=\"${esc(file.filename)}\"\r\nContent-Type: application/octet-stream\r\n\r\n").toByteArray(Charsets.UTF_8))
        val tail = "\r\n--$boundary--\r\n".toByteArray()
        val headBytes = head.toByteArray()
        if (file.size >= 0) c.setFixedLengthStreamingMode(headBytes.size + file.size + tail.size)
        else c.setChunkedStreamingMode(256 * 1024)
        c.outputStream.use { out ->
            out.write(headBytes)
            file.open().use { copy(it, out, file.size, onProgress) }
            out.write(tail)
        }
    }

    private fun esc(s: String) = s.replace("\"", "%22").replace("\r", "").replace("\n", "")

    private fun copy(input: InputStream, out: OutputStream, total: Long, onProgress: ((Long, Long) -> Unit)?) {
        val buf = ByteArray(256 * 1024)
        var sent = 0L
        var lastReport = 0L
        while (true) {
            val n = input.read(buf)
            if (n < 0) break
            out.write(buf, 0, n)
            sent += n
            if (onProgress != null && (sent - lastReport >= 1_000_000 || sent == total)) {
                onProgress(sent, total); lastReport = sent
            }
        }
        if (total >= 0 && sent != total) throw java.io.IOException("file changed while uploading ($sent of $total bytes)")
    }

    fun readAll(input: InputStream): String {
        val bos = ByteArrayOutputStream()
        input.copyTo(bos)
        return bos.toString("UTF-8")
    }
}
