package de.krichel.cammello

import android.app.Activity
import android.content.Context
import android.graphics.Color
import android.graphics.Typeface
import android.text.Editable
import android.text.InputType
import android.text.TextWatcher
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.widget.AdapterView
import android.widget.ArrayAdapter
import android.widget.Button
import android.widget.CheckBox
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.Spinner
import android.widget.TextView

/** Tiny helpers for building the screens in code - no XML, no AndroidX. */
object Ui {
    const val ACCENT = 0xFF3366CC.toInt()
    const val MUTED = 0xFF777777.toInt()
    const val OK = 0xFF2E7D32.toInt()
    const val BAD = 0xFFC62828.toInt()

    fun dp(ctx: Context, v: Int) = (v * ctx.resources.displayMetrics.density + 0.5f).toInt()

    fun vbox(ctx: Context, pad: Int = 0) = LinearLayout(ctx).apply {
        orientation = LinearLayout.VERTICAL
        val p = dp(ctx, pad); setPadding(p, p, p, p)
    }

    fun hbox(ctx: Context) = LinearLayout(ctx).apply {
        orientation = LinearLayout.HORIZONTAL
        gravity = Gravity.CENTER_VERTICAL
    }

    fun text(ctx: Context, s: String, size: Float = 15f, bold: Boolean = false, color: Int? = null) = TextView(ctx).apply {
        text = s; textSize = size
        if (bold) setTypeface(typeface, Typeface.BOLD)
        color?.let { setTextColor(it) }
    }

    fun heading(ctx: Context, s: String) = text(ctx, s, 18f, true).apply {
        setPadding(0, dp(ctx, 16), 0, dp(ctx, 6))
    }

    fun button(ctx: Context, s: String, onClick: () -> Unit) = Button(ctx).apply {
        text = s; isAllCaps = false
        setOnClickListener { onClick() }
    }

    fun edit(ctx: Context, value: String, hint: String = "", multiLine: Boolean = false, onChange: ((String) -> Unit)? = null) =
        EditText(ctx).apply {
            setText(value); this.hint = hint
            inputType = if (multiLine) InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_MULTI_LINE
            else InputType.TYPE_CLASS_TEXT
            if (multiLine) { minLines = 2; maxLines = 8; gravity = Gravity.TOP or Gravity.START }
            onChange?.let { cb ->
                addTextChangedListener(object : TextWatcher {
                    override fun beforeTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
                    override fun onTextChanged(s: CharSequence?, a: Int, b: Int, c: Int) {}
                    override fun afterTextChanged(s: Editable?) { cb(s?.toString() ?: "") }
                })
            }
        }

    fun check(ctx: Context, label: String, value: Boolean, onChange: (Boolean) -> Unit) = CheckBox(ctx).apply {
        text = label; isChecked = value
        setOnCheckedChangeListener { _, b -> onChange(b) }
    }

    fun spinner(ctx: Context, items: List<String>, selected: Int, onPick: (Int) -> Unit): Spinner {
        val sp = Spinner(ctx)
        sp.adapter = ArrayAdapter(ctx, android.R.layout.simple_spinner_dropdown_item, items)
        if (selected in items.indices) sp.setSelection(selected, false)
        sp.onItemSelectedListener = object : AdapterView.OnItemSelectedListener {
            override fun onItemSelected(p: AdapterView<*>?, v: View?, pos: Int, id: Long) { onPick(pos) }
            override fun onNothingSelected(p: AdapterView<*>?) {}
        }
        return sp
    }

    fun labeled(ctx: Context, label: String, view: View): LinearLayout = vbox(ctx).apply {
        addView(text(ctx, label, 13f, color = MUTED).apply { setPadding(0, dp(ctx, 8), 0, 0) })
        addView(view, ViewGroup.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT))
    }

    fun weight(w: Float = 1f) = LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, w)
    fun matchWrap() = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT)
    fun matchMatch() = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT)

    fun divider(ctx: Context) = View(ctx).apply {
        setBackgroundColor(Color.LTGRAY)
        layoutParams = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(ctx, 1)).apply {
            topMargin = dp(ctx, 8); bottomMargin = dp(ctx, 8)
        }
    }

    fun toast(a: Activity, s: String) = android.widget.Toast.makeText(a, s, android.widget.Toast.LENGTH_LONG).show()

    fun stars(n: Int) = if (n <= 0) "" else "★".repeat(n)
}
