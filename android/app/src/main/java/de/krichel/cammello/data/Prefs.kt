package de.krichel.cammello.data

import android.content.Context
import android.content.SharedPreferences
import de.krichel.cammello.net.OAuth
import de.krichel.cammello.net.TokenSource

/**
 * Settings and the sign-in. The tokens live in the app's private storage
 * (MODE_PRIVATE): other apps cannot read it, and Android's backup is
 * switched off in the manifest so the refresh token never leaves the phone.
 */
class Prefs(ctx: Context) {
    val sp: SharedPreferences = ctx.getSharedPreferences("cammello", Context.MODE_PRIVATE)

    fun get(key: String, def: String = ""): String = sp.getString(key, def) ?: def
    fun put(key: String, value: String) { sp.edit().putString(key, value).apply() }
    fun bool(key: String, def: Boolean) = sp.getBoolean(key, def)
    fun putBool(key: String, value: Boolean) { sp.edit().putBoolean(key, value).apply() }

    var folderUri: String
        get() = get("folder_uri")
        set(v) = put("folder_uri", v)

    var workflowKey: String
        get() = get("workflow", "portraits")
        set(v) = put("workflow", v)

    var username: String
        get() = get("username")
        set(v) = put("username", v)

    fun saveTokens(t: OAuth.Tokens) {
        sp.edit().putString("access", t.access).putString("refresh", t.refresh)
            .putLong("expires_at", t.expiresAt).commit()
    }

    fun clearTokens() {
        sp.edit().remove("access").remove("refresh").remove("expires_at").remove("username").commit()
    }

    val signedIn get() = get("refresh").isNotEmpty() || get("access").isNotEmpty()

    /** Field values of the upload form, kept per workflow field name. */
    fun field(name: String) = get("field_$name")
    fun setField(name: String, value: String) = put("field_$name", value)

    val tokenSource = object : TokenSource {
        override fun access(): String? = synchronized(this@Prefs) {
            val a = get("access")
            if (a.isEmpty()) return refresh()
            if (System.currentTimeMillis() >= sp.getLong("expires_at", 0L)) return refresh() ?: a
            a
        }

        /** The server rotates the refresh token: the new pair is stored at once. */
        override fun refresh(): String? = synchronized(this@Prefs) {
            val r = get("refresh")
            if (r.isEmpty()) return null
            val t = OAuth.refresh(r)
            saveTokens(t)
            t.access
        }
    }
}
