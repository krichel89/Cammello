package de.krichel.cammello

import android.app.Activity
import android.graphics.Color
import android.os.Bundle
import android.view.GestureDetector
import android.view.Gravity
import android.view.KeyEvent
import android.view.MotionEvent
import android.view.View
import android.view.ViewGroup
import android.widget.FrameLayout
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.TextView
import de.krichel.cammello.data.MediaRepo
import java.util.concurrent.Executors
import kotlin.math.abs

/**
 * Full-screen culling: swipe left/right for the next/previous photo, swipe
 * up = pick, swipe down = reject, the bottom row sets stars and the queue.
 * With a keyboard attached the desktop keys work too: 1-5, 0, P, X, Q and
 * the arrow keys.
 */
class ViewerActivity : Activity() {
    private var index = 0
    private lateinit var image: ImageView
    private lateinit var info: TextView
    private lateinit var stamp: TextView
    private val loader = Executors.newSingleThreadExecutor()
    private var autoAdvance = true

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        AppState.init(this)
        if (AppState.view.isEmpty()) { finish(); return }
        index = intent.getIntExtra("index", 0).coerceIn(0, AppState.view.size - 1)
        autoAdvance = AppState.prefs.bool("auto_advance", true)
        window.decorView.systemUiVisibility = View.SYSTEM_UI_FLAG_LAYOUT_STABLE or View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY or
            View.SYSTEM_UI_FLAG_HIDE_NAVIGATION or View.SYSTEM_UI_FLAG_FULLSCREEN

        val root = FrameLayout(this).apply { setBackgroundColor(Color.BLACK) }
        image = ImageView(this).apply { scaleType = ImageView.ScaleType.FIT_CENTER }
        root.addView(image, FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT))
        info = TextView(this).apply {
            setTextColor(Color.WHITE); textSize = 13f; setShadowLayer(3f, 1f, 1f, Color.BLACK)
            val p = Ui.dp(this@ViewerActivity, 10); setPadding(p, p * 3, p, p)
        }
        root.addView(info, FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.TOP))
        stamp = TextView(this).apply { textSize = 64f; setShadowLayer(6f, 2f, 2f, Color.BLACK); alpha = 0f }
        root.addView(stamp, FrameLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.CENTER))

        val bar = LinearLayout(this).apply {
            orientation = LinearLayout.HORIZONTAL; setBackgroundColor(0xAA000000.toInt())
            val p = Ui.dp(this@ViewerActivity, 4); setPadding(p, p, p, p * 4)
        }
        fun btn(label: String, action: () -> Unit) = TextView(this).apply {
            text = label; setTextColor(Color.WHITE); textSize = 20f; gravity = Gravity.CENTER
            val p = Ui.dp(this@ViewerActivity, 10); setPadding(0, p, 0, p)
            setOnClickListener { action() }
        }
        bar.addView(btn("✕") { setFlag(-1) }, Ui.weight())
        for (n in 1..5) bar.addView(btn("$n★") { setRating(n) }, Ui.weight())
        bar.addView(btn("✓") { setFlag(1) }, Ui.weight())
        bar.addView(btn("⬆") { toggleQueue() }, Ui.weight())
        root.addView(bar, FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT, Gravity.BOTTOM))

        val detector = GestureDetector(this, object : GestureDetector.SimpleOnGestureListener() {
            override fun onDown(e: MotionEvent) = true
            override fun onFling(e1: MotionEvent?, e2: MotionEvent, vx: Float, vy: Float): Boolean {
                val dx = e2.x - (e1?.x ?: e2.x)
                val dy = e2.y - (e1?.y ?: e2.y)
                val min = Ui.dp(this@ViewerActivity, 60)
                if (abs(dx) > abs(dy) && abs(dx) > min) { go(if (dx < 0) 1 else -1); return true }
                if (abs(dy) > abs(dx) && abs(dy) > min) { setFlag(if (dy < 0) 1 else -1); return true }
                return false
            }
            override fun onSingleTapConfirmed(e: MotionEvent): Boolean {
                bar.visibility = if (bar.visibility == View.VISIBLE) View.GONE else View.VISIBLE
                info.visibility = bar.visibility
                return true
            }
        })
        image.setOnTouchListener { _, ev -> detector.onTouchEvent(ev) }
        setContentView(root)
        showCurrent()
    }

    private val current get() = AppState.view[index]

    private fun showCurrent() {
        val p = current
        info.text = buildString {
            append("${index + 1}/${AppState.view.size}  ${p.name}\n")
            if (p.date.isNotEmpty()) append(p.date).append("   ")
            append(when { p.flag > 0 -> "✓ Pick"; p.flag < 0 -> "✕ " + Txt.t("Rejected"); else -> "" })
            append("  ").append(Ui.stars(p.rating))
            if (p.queued) append("  ⬆ ").append(Txt.t("in the queue"))
        }
        image.tag = p.uri
        if (MediaRepo.isAudio(p.name)) { image.setImageBitmap(null); return }
        val side = maxOf(resources.displayMetrics.widthPixels, resources.displayMetrics.heightPixels)
        AppState.media.bitmap(p.uri, 320)?.let { image.setImageBitmap(it) }
        loader.execute {
            val bmp = AppState.media.bitmap(p.uri, side)
            runOnUiThread { if (image.tag == p.uri && bmp != null) image.setImageBitmap(bmp) }
            // Prefetch the next one so swiping does not wait.
            AppState.view.getOrNull(index + 1)?.let { if (!MediaRepo.isAudio(it.name)) AppState.media.bitmap(it.uri, side) }
        }
    }

    private fun go(delta: Int) {
        val n = index + delta
        if (n < 0 || n >= AppState.view.size) return
        index = n
        showCurrent()
    }

    private fun flash(s: String, color: Int) {
        stamp.text = s; stamp.setTextColor(color)
        stamp.alpha = 1f
        stamp.animate().alpha(0f).setStartDelay(250).setDuration(400).start()
    }

    private fun setFlag(f: Int) {
        val p = current
        p.flag = if (p.flag == f) 0 else f
        AppState.db.save(p)
        flash(if (f > 0) "✓" else "✕", if (f > 0) Ui.OK else Ui.BAD)
        if (p.flag != 0 && autoAdvance) go(1) else showCurrent()
    }

    private fun setRating(n: Int) {
        val p = current
        p.rating = if (p.rating == n) 0 else n
        AppState.db.save(p)
        flash(Ui.stars(n), 0xFFFFC107.toInt())
        showCurrent()
    }

    private fun toggleQueue() {
        val p = current
        p.queued = !p.queued
        AppState.db.save(p)
        flash("⬆", Ui.ACCENT)
        showCurrent()
    }

    override fun onKeyDown(keyCode: Int, event: KeyEvent): Boolean {
        when (keyCode) {
            KeyEvent.KEYCODE_DPAD_RIGHT, KeyEvent.KEYCODE_SPACE -> go(1)
            KeyEvent.KEYCODE_DPAD_LEFT -> go(-1)
            in KeyEvent.KEYCODE_1..KeyEvent.KEYCODE_5 -> setRating(keyCode - KeyEvent.KEYCODE_0)
            KeyEvent.KEYCODE_0 -> { current.rating = 0; AppState.db.save(current); showCurrent() }
            KeyEvent.KEYCODE_P -> setFlag(1)
            KeyEvent.KEYCODE_X -> setFlag(-1)
            KeyEvent.KEYCODE_Q -> toggleQueue()
            else -> return super.onKeyDown(keyCode, event)
        }
        return true
    }

    override fun onDestroy() {
        loader.shutdownNow()
        setResult(RESULT_OK)
        super.onDestroy()
    }
}
