package de.krichel.cammello.data

import android.content.ContentResolver
import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Matrix
import android.media.ExifInterface
import android.net.Uri
import android.provider.DocumentsContract
import android.provider.OpenableColumns
import android.util.LruCache
import de.krichel.cammello.core.Sdc
import java.util.Locale

/** Listing, EXIF and thumbnails for photos reached through the system picker. */
class MediaRepo(private val ctx: Context) {
    private val cr: ContentResolver = ctx.contentResolver
    private val cache = object : LruCache<String, Bitmap>(48 * 1024 * 1024) {
        override fun sizeOf(key: String, value: Bitmap) = value.byteCount
    }

    companion object {
        val PHOTO_EXTS = listOf(".jpg", ".jpeg", ".png", ".webp", ".tif", ".tiff", ".gif")
        fun ext(name: String) = Sdc.splitext(name).second.lowercase(Locale.ROOT)
        fun isAudio(name: String) = ext(name) in Sdc.AUDIO_EXTS
        fun mimeOf(name: String) = when (ext(name)) {
            ".jpg", ".jpeg" -> "image/jpeg"; ".png" -> "image/png"; ".webp" -> "image/webp"
            ".tif", ".tiff" -> "image/tiff"; ".gif" -> "image/gif"; else -> ""
        }
    }

    /** All photos (and audio files) below a folder picked with OPEN_DOCUMENT_TREE. */
    fun listTree(tree: Uri, maxDepth: Int = 3): List<Photo> {
        val out = mutableListOf<Photo>()
        val rootId = DocumentsContract.getTreeDocumentId(tree)
        walk(tree, rootId, 0, maxDepth, out)
        out.sortWith(compareBy({ it.modified }, { it.name }))
        return out
    }

    private fun walk(tree: Uri, docId: String, depth: Int, maxDepth: Int, out: MutableList<Photo>) {
        val children = DocumentsContract.buildChildDocumentsUriUsingTree(tree, docId)
        val cols = arrayOf(DocumentsContract.Document.COLUMN_DOCUMENT_ID, DocumentsContract.Document.COLUMN_DISPLAY_NAME,
            DocumentsContract.Document.COLUMN_MIME_TYPE, DocumentsContract.Document.COLUMN_SIZE,
            DocumentsContract.Document.COLUMN_LAST_MODIFIED)
        cr.query(children, cols, null, null, null)?.use { c ->
            while (c.moveToNext()) {
                val id = c.getString(0) ?: continue
                val name = c.getString(1) ?: continue
                val mime = c.getString(2) ?: ""
                if (mime == DocumentsContract.Document.MIME_TYPE_DIR) {
                    if (depth < maxDepth && !name.startsWith(".")) walk(tree, id, depth + 1, maxDepth, out)
                    continue
                }
                val e = ext(name)
                if (e !in PHOTO_EXTS && e !in Sdc.AUDIO_EXTS) continue
                out.add(Photo(DocumentsContract.buildDocumentUriUsingTree(tree, id).toString(), name,
                    if (c.isNull(3)) -1 else c.getLong(3), if (c.isNull(4)) 0 else c.getLong(4), mime = mimeOf(name)))
            }
        }
    }

    /** Single files picked with OPEN_DOCUMENT (multiple). */
    fun describe(uri: Uri): Photo? {
        cr.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE), null, null, null)?.use { c ->
            if (c.moveToFirst()) {
                val name = c.getString(0) ?: return null
                return Photo(uri.toString(), name, if (c.isNull(1)) -1 else c.getLong(1), System.currentTimeMillis(), mime = mimeOf(name))
            }
        }
        return null
    }

    /** Date, GPS and capture settings. Only JPEG/WebP/PNG carry what we read; others stay empty. */
    fun readExif(p: Photo, capture: MutableMap<String, Double>? = null) {
        if (isAudio(p.name)) return
        try {
            cr.openInputStream(Uri.parse(p.uri))?.use { input ->
                val ex = ExifInterface(input)
                val dt = ex.getAttribute(ExifInterface.TAG_DATETIME_ORIGINAL) ?: ex.getAttribute(ExifInterface.TAG_DATETIME)
                if (!dt.isNullOrBlank()) p.date = dt.trim().replaceFirst(":", "-").replaceFirst(":", "-")
                val ll = FloatArray(2)
                @Suppress("DEPRECATION")
                if (ex.getLatLong(ll)) {
                    // The float API loses precision; recompute from the rationals when present.
                    val lat = dms(ex.getAttribute(ExifInterface.TAG_GPS_LATITUDE), ex.getAttribute(ExifInterface.TAG_GPS_LATITUDE_REF))
                    val lon = dms(ex.getAttribute(ExifInterface.TAG_GPS_LONGITUDE), ex.getAttribute(ExifInterface.TAG_GPS_LONGITUDE_REF))
                    p.lat = lat ?: ll[0].toDouble(); p.lon = lon ?: ll[1].toDouble()
                }
                if (capture != null) {
                    ex.getAttributeDouble(ExifInterface.TAG_EXPOSURE_TIME, -1.0).takeIf { it > 0 }?.let { capture["exposure_time"] = it }
                    ex.getAttributeDouble(ExifInterface.TAG_F_NUMBER, -1.0).takeIf { it > 0 }?.let { capture["f_number"] = it }
                    @Suppress("DEPRECATION")
                    ex.getAttributeInt(ExifInterface.TAG_ISO_SPEED_RATINGS, -1).takeIf { it > 0 }?.let { capture["iso"] = it.toDouble() }
                    ex.getAttributeDouble(ExifInterface.TAG_FOCAL_LENGTH, -1.0).takeIf { it > 0 }?.let { capture["focal_length"] = it }
                }
            }
        } catch (_: Exception) {
        }
    }

    private fun dms(value: String?, ref: String?): Double? {
        if (value.isNullOrBlank()) return null
        return try {
            val parts = value.split(",").map { r ->
                val (n, d) = r.trim().split("/").let { it[0].toDouble() to (it.getOrNull(1)?.toDouble() ?: 1.0) }
                n / d
            }
            if (parts.size != 3) return null
            val v = parts[0] + parts[1] / 60.0 + parts[2] / 3600.0
            if (ref?.trim()?.uppercase(Locale.ROOT) in setOf("S", "W")) -v else v
        } catch (e: Exception) { null }
    }

    fun size(uri: String): Long {
        cr.query(Uri.parse(uri), arrayOf(OpenableColumns.SIZE), null, null, null)?.use { c ->
            if (c.moveToFirst() && !c.isNull(0)) return c.getLong(0)
        }
        return -1
    }

    fun open(uri: String) = cr.openInputStream(Uri.parse(uri)) ?: throw java.io.FileNotFoundException(uri)

    private fun orientation(uri: String): Int = try {
        cr.openInputStream(Uri.parse(uri))?.use {
            ExifInterface(it).getAttributeInt(ExifInterface.TAG_ORIENTATION, ExifInterface.ORIENTATION_NORMAL)
        } ?: ExifInterface.ORIENTATION_NORMAL
    } catch (e: Exception) { ExifInterface.ORIENTATION_NORMAL }

    /** A bitmap no larger than `maxSide`, turned upright. Cached by uri and size. */
    fun bitmap(uri: String, maxSide: Int): Bitmap? {
        val key = "$uri@$maxSide"
        cache.get(key)?.let { return it }
        return try {
            val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
            cr.openInputStream(Uri.parse(uri))?.use { BitmapFactory.decodeStream(it, null, bounds) }
            if (bounds.outWidth <= 0) return null
            var sample = 1
            while (maxOf(bounds.outWidth, bounds.outHeight) / (sample * 2) >= maxSide) sample *= 2
            val opts = BitmapFactory.Options().apply { inSampleSize = sample; inPreferredConfig = Bitmap.Config.RGB_565 }
            var bmp = cr.openInputStream(Uri.parse(uri))?.use { BitmapFactory.decodeStream(it, null, opts) } ?: return null
            val deg = when (orientation(uri)) {
                ExifInterface.ORIENTATION_ROTATE_90 -> 90f
                ExifInterface.ORIENTATION_ROTATE_180 -> 180f
                ExifInterface.ORIENTATION_ROTATE_270 -> 270f
                else -> 0f
            }
            if (deg != 0f) bmp = Bitmap.createBitmap(bmp, 0, 0, bmp.width, bmp.height, Matrix().apply { postRotate(deg) }, true)
            cache.put(key, bmp)
            bmp
        } catch (e: Exception) { null } catch (e: OutOfMemoryError) { cache.evictAll(); null }
    }
}
