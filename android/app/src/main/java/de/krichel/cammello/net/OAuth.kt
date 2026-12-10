package de.krichel.cammello.net

import de.krichel.cammello.core.Json
import de.krichel.cammello.core.str
import java.net.InetAddress
import java.net.ServerSocket
import java.net.SocketException
import java.net.URLDecoder
import java.security.MessageDigest
import java.security.SecureRandom
import java.util.Base64

/**
 * OAuth 2.0 with PKCE - the same registered client as the desktop
 * (mw_oauth2.py). The redirect URI is compared EXACTLY by the server and
 * cannot be changed, so the phone catches it the same way the desktop
 * does: a tiny server on 127.0.0.1:8127 inside the app.
 */
object OAuth {
    const val CLIENT_ID = "51a96b0f9f224d2408d4ccba1d44d2f7"
    const val AUTHORIZE_URL = "https://meta.wikimedia.org/w/rest.php/oauth2/authorize"
    const val TOKEN_URL = "https://meta.wikimedia.org/w/rest.php/oauth2/access_token"
    const val LOOPBACK_PORT = 8127
    const val REDIRECT_URI = "http://127.0.0.1:$LOOPBACK_PORT/cammello/"

    class OAuthError(msg: String) : Exception(msg)

    data class Tokens(val access: String, val refresh: String, val expiresAt: Long)

    private const val ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789.-_~"
    private val rnd = SecureRandom()

    fun randomString(n: Int) = String(CharArray(n) { ALPHABET[rnd.nextInt(ALPHABET.length)] })

    /** (verifier, challenge) per RFC 7636, S256, 128 characters. */
    fun makePkce(): Pair<String, String> {
        val verifier = randomString(128)
        val digest = MessageDigest.getInstance("SHA-256").digest(verifier.toByteArray(Charsets.US_ASCII))
        return verifier to Base64.getUrlEncoder().withoutPadding().encodeToString(digest)
    }

    fun authorizeUrl(state: String, challenge: String) = AUTHORIZE_URL + "?" + Http.form(linkedMapOf(
        "response_type" to "code", "client_id" to CLIENT_ID, "redirect_uri" to REDIRECT_URI,
        "state" to state, "code_challenge" to challenge, "code_challenge_method" to "S256"))

    private fun tokenRequest(data: Map<String, String>): Tokens {
        val r = try {
            Http.request("POST", TOKEN_URL, data, timeoutMs = 30_000)
        } catch (e: Exception) {
            throw OAuthError("Network error during the token exchange: ${e.message}")
        }
        val payload = try { Json.parse(r.body) } catch (e: Exception) { null }
        val access = payload.str("access_token")
        if (r.code != 200 || access == null) {
            var detail = payload.str("message") ?: payload.str("error") ?: "HTTP ${r.code}"
            payload.str("hint")?.let { detail += " ($it)" }
            throw OAuthError("The token exchange failed: $detail")
        }
        val expiresIn = payload.str("expires_in")?.toDoubleOrNull()?.toLong() ?: 14400L
        return Tokens(access, payload.str("refresh_token") ?: "",
            System.currentTimeMillis() + (expiresIn - 120) * 1000)
    }

    fun exchangeCode(code: String, verifier: String) = tokenRequest(linkedMapOf(
        "grant_type" to "authorization_code", "code" to code, "client_id" to CLIENT_ID,
        "redirect_uri" to REDIRECT_URI, "code_verifier" to verifier))

    /** The answer carries a ROTATED refresh token - persist the new pair. */
    fun refresh(refreshToken: String) = tokenRequest(linkedMapOf(
        "grant_type" to "refresh_token", "refresh_token" to refreshToken, "client_id" to CLIENT_ID))

    /** The bare code or a whole redirect URL pasted from the address bar. */
    fun codeFromInput(text: String?): String {
        val t = (text ?: "").trim()
        if (t.isEmpty()) return ""
        if (t.contains("://") || t.contains("code=")) return query(t)["code"]?.trim() ?: ""
        return t
    }

    fun query(urlOrPath: String): Map<String, String> {
        val q = urlOrPath.substringAfter('?', "").substringBefore('#')
        val out = LinkedHashMap<String, String>()
        for (pair in q.split('&')) {
            if (pair.isEmpty()) continue
            val k = URLDecoder.decode(pair.substringBefore('='), "UTF-8")
            val v = URLDecoder.decode(pair.substringAfter('=', ""), "UTF-8")
            if (k !in out) out[k] = v
        }
        return out
    }

    /**
     * Catches the redirect ?code=…&state=… on 127.0.0.1:8127. Only a code
     * with the expected state is accepted - a stray or forged redirect
     * could otherwise inject a foreign code.
     */
    class Catcher(private val expectedState: String, private val onCode: (String) -> Unit) {
        private var server: ServerSocket? = null
        @Volatile var running = false

        fun start() {
            val s = ServerSocket(LOOPBACK_PORT, 4, InetAddress.getByName("127.0.0.1"))
            s.reuseAddress = true
            server = s
            running = true
            Thread({ loop(s) }, "oauth-catcher").apply { isDaemon = true; start() }
        }

        fun stop() {
            running = false
            try { server?.close() } catch (_: Exception) {}
            server = null
        }

        private fun loop(s: ServerSocket) {
            while (running) {
                val sock = try { s.accept() } catch (e: SocketException) { break } catch (e: Exception) { continue }
                try {
                    sock.soTimeout = 10_000
                    val reader = sock.getInputStream().bufferedReader(Charsets.ISO_8859_1)
                    val requestLine = reader.readLine() ?: ""
                    val path = requestLine.split(' ').getOrNull(1) ?: ""
                    val params = query(path)
                    val code = params["code"] ?: ""
                    val state = params["state"] ?: ""
                    val error = params["error"]
                    val body = when {
                        code.isNotEmpty() && state == expectedState -> {
                            "Cammello ist angemeldet. <a href=\"cammello://signed-in\">Zurück zu Cammello</a>"
                        }
                        code.isNotEmpty() -> "Diese Antwort gehört nicht zur laufenden Anmeldung und wurde ignoriert."
                        error != null -> "Anmeldung abgebrochen: " + error.replace("<", "&lt;")
                        else -> "Warte auf die Anmeldung…"
                    }
                    val html = ("<html><head><meta name=\"viewport\" content=\"width=device-width\"></head>" +
                        "<body style=\"font-family:sans-serif;padding:2em\"><h2>Cammello</h2><p>$body</p></body></html>")
                        .toByteArray(Charsets.UTF_8)
                    sock.getOutputStream().apply {
                        write(("HTTP/1.1 200 OK\r\nContent-Type: text/html; charset=utf-8\r\n" +
                            "Content-Length: ${html.size}\r\nConnection: close\r\n\r\n").toByteArray())
                        write(html)
                        flush()
                    }
                    if (code.isNotEmpty() && state == expectedState) {
                        running = false
                        onCode(code)
                    }
                } catch (_: Exception) {
                } finally {
                    try { sock.close() } catch (_: Exception) {}
                }
            }
            try { s.close() } catch (_: Exception) {}
        }
    }
}
