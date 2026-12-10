package de.krichel.cammello.data

import android.content.ContentValues
import android.content.Context
import android.database.sqlite.SQLiteDatabase
import android.database.sqlite.SQLiteOpenHelper

/** One photo of the open folder with everything the user set on it. */
data class Photo(
    val uri: String,
    val name: String,
    val size: Long,
    val modified: Long,
    var date: String = "",
    var rating: Int = 0,
    /** 1 = pick, -1 = reject, 0 = unflagged */
    var flag: Int = 0,
    var queued: Boolean = false,
    var caption: String = "",
    var description: String = "",
    var depicts: String = "",
    var target: String = "",
    var lat: Double? = null,
    var lon: Double? = null,
    var mime: String = "",
)

data class JournalEntry(
    val id: Long, val run: Long, val uri: String, val target: String, val status: String,
    val error: String, val gallery: String, val caption: String, val time: Long,
)

/**
 * Culling state, the upload queue and the upload journal. Kept in the app's
 * own database rather than XMP sidecars: on Android a folder picked through
 * the system dialog may be read-only, and a sidecar next to every photo
 * would need write access to it.
 */
class Db(ctx: Context) : SQLiteOpenHelper(ctx, "cammello.db", null, 1) {

    companion object {
        const val IN_FLIGHT = "in_flight"
        const val DONE = "done"
        const val FAILED = "failed"
        const val UNREADABLE = "unreadable"
        const val PENDING = "pending"
    }

    override fun onCreate(db: SQLiteDatabase) {
        db.execSQL("""CREATE TABLE photo (uri TEXT PRIMARY KEY, rating INTEGER DEFAULT 0,
            flag INTEGER DEFAULT 0, queued INTEGER DEFAULT 0, caption TEXT DEFAULT '',
            description TEXT DEFAULT '', depicts TEXT DEFAULT '', target TEXT DEFAULT '')""")
        db.execSQL("""CREATE TABLE journal (id INTEGER PRIMARY KEY AUTOINCREMENT, run INTEGER,
            uri TEXT, target TEXT, status TEXT, error TEXT DEFAULT '', gallery TEXT DEFAULT '',
            caption TEXT DEFAULT '', time INTEGER)""")
        db.execSQL("CREATE INDEX journal_run ON journal(run)")
    }

    override fun onUpgrade(db: SQLiteDatabase, oldVersion: Int, newVersion: Int) {}

    /** Fill the stored state into freshly listed photos. */
    fun load(photos: List<Photo>) {
        val byUri = photos.associateBy { it.uri }
        readableDatabase.rawQuery("SELECT uri, rating, flag, queued, caption, description, depicts, target FROM photo", null).use { c ->
            while (c.moveToNext()) {
                val p = byUri[c.getString(0)] ?: continue
                p.rating = c.getInt(1); p.flag = c.getInt(2); p.queued = c.getInt(3) != 0
                p.caption = c.getString(4) ?: ""; p.description = c.getString(5) ?: ""
                p.depicts = c.getString(6) ?: ""; p.target = c.getString(7) ?: ""
            }
        }
    }

    fun save(p: Photo) {
        val v = ContentValues().apply {
            put("uri", p.uri); put("rating", p.rating); put("flag", p.flag); put("queued", if (p.queued) 1 else 0)
            put("caption", p.caption); put("description", p.description); put("depicts", p.depicts); put("target", p.target)
        }
        writableDatabase.insertWithOnConflict("photo", null, v, SQLiteDatabase.CONFLICT_REPLACE)
    }

    fun journalAdd(run: Long, uri: String, target: String, status: String, error: String = "",
                   gallery: String = "", caption: String = ""): Long {
        val v = ContentValues().apply {
            put("run", run); put("uri", uri); put("target", target); put("status", status)
            put("error", error); put("gallery", gallery); put("caption", caption); put("time", System.currentTimeMillis())
        }
        return writableDatabase.insert("journal", null, v)
    }

    fun journalSet(id: Long, status: String, target: String? = null, error: String? = null,
                   gallery: String? = null, caption: String? = null) {
        val v = ContentValues().apply {
            put("status", status); put("time", System.currentTimeMillis())
            target?.let { put("target", it) }; error?.let { put("error", it) }
            gallery?.let { put("gallery", it) }; caption?.let { put("caption", it) }
        }
        writableDatabase.update("journal", v, "id=?", arrayOf(id.toString()))
    }

    fun journal(limit: Int = 500): List<JournalEntry> {
        val out = mutableListOf<JournalEntry>()
        readableDatabase.rawQuery("SELECT id, run, uri, target, status, error, gallery, caption, time FROM journal ORDER BY id DESC LIMIT $limit", null).use { c ->
            while (c.moveToNext()) out.add(JournalEntry(c.getLong(0), c.getLong(1), c.getString(2) ?: "",
                c.getString(3) ?: "", c.getString(4) ?: "", c.getString(5) ?: "", c.getString(6) ?: "",
                c.getString(7) ?: "", c.getLong(8)))
        }
        return out
    }

    /** Uris that went up already - a resume must not upload them twice. */
    fun doneUris(): Set<String> {
        val out = mutableSetOf<String>()
        readableDatabase.rawQuery("SELECT DISTINCT uri FROM journal WHERE status=?", arrayOf(DONE)).use { c ->
            while (c.moveToNext()) out.add(c.getString(0))
        }
        return out
    }

    fun clearJournal() { writableDatabase.delete("journal", null, null) }
}
