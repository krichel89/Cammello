package de.krichel.cammello.core

/**
 * The subset of TOML 1.0 that workflows.toml and .cammello files use:
 * comments, [table], [[array.of.tables]], dotted headers and dotted keys,
 * bare/quoted keys, basic/literal/multi-line strings, arrays (also over
 * several lines), integers, floats, booleans and dates (kept as text).
 * Inline tables are read as well. Anything else is a TomlError, which
 * the caller turns into "built-in workflows take over" - the same contract
 * as the desktop's tomllib path.
 */
object Toml {
    class TomlError(msg: String) : Exception(msg)

    fun parse(text: String): MutableMap<String, Any?> {
        val root = LinkedHashMap<String, Any?>()
        val p = P(text.replace("\r\n", "\n"))
        var current: MutableMap<String, Any?> = root
        while (true) {
            p.skipWsNl()
            if (p.eof()) break
            if (p.peek() == '[') {
                val arrayTable = p.s.startsWith("[[", p.i)
                p.i += if (arrayTable) 2 else 1
                p.ws()
                val keys = p.keyPath()
                p.ws()
                if (!p.s.startsWith(if (arrayTable) "]]" else "]", p.i)) p.fail("expected ]")
                p.i += if (arrayTable) 2 else 1
                p.endOfLine()
                current = if (arrayTable) {
                    val parent = descend(root, keys.dropLast(1), p)
                    val list = (parent.getOrPut(keys.last()) { ArrayList<Any?>() } as? MutableList<Any?>)
                        ?: p.fail("${keys.last()} is not an array of tables")
                    val t = LinkedHashMap<String, Any?>()
                    list.add(t)
                    t
                } else descend(root, keys, p)
                continue
            }
            val keys = p.keyPath()
            p.ws()
            if (p.eof() || p.peek() != '=') p.fail("expected =")
            p.i++
            p.ws()
            val value = p.value()
            p.endOfLine()
            val target = descend(current, keys.dropLast(1), p)
            if (target.containsKey(keys.last())) p.fail("duplicate key ${keys.last()}")
            target[keys.last()] = value
        }
        return root
    }

    @Suppress("UNCHECKED_CAST")
    private fun descend(start: MutableMap<String, Any?>, keys: List<String>, p: P): MutableMap<String, Any?> {
        var cur = start
        for (k in keys) {
            cur = when (val existing = cur[k]) {
                null -> LinkedHashMap<String, Any?>().also { cur[k] = it }
                is MutableMap<*, *> -> existing as MutableMap<String, Any?>
                is MutableList<*> -> (existing.lastOrNull() as? MutableMap<String, Any?>) ?: p.fail("$k is not a table")
                else -> p.fail("$k is not a table")
            }
        }
        return cur
    }

    private class P(val s: String) {
        var i = 0
        var line = 1
        fun eof() = i >= s.length
        fun peek() = s[i]
        fun fail(msg: String): Nothing = throw TomlError("line ${lineAt()}: $msg")
        fun lineAt() = s.substring(0, minOf(i, s.length)).count { it == '\n' } + 1
        fun ws() { while (!eof() && (s[i] == ' ' || s[i] == '\t')) i++ }
        fun comment() { if (!eof() && s[i] == '#') while (!eof() && s[i] != '\n') i++ }
        fun skipWsNl() {
            while (!eof()) {
                ws(); comment()
                if (!eof() && s[i] == '\n') i++ else break
            }
        }
        fun endOfLine() {
            ws(); comment()
            if (!eof()) { if (s[i] != '\n') fail("unexpected '${s[i]}'"); i++ }
        }
        fun keyPath(): List<String> {
            val out = mutableListOf<String>()
            while (true) {
                ws()
                out.add(key())
                ws()
                if (!eof() && s[i] == '.') { i++; continue }
                return out
            }
        }
        fun key(): String {
            if (eof()) fail("expected a key")
            if (s[i] == '"') return basic()
            if (s[i] == '\'') return literal()
            val start = i
            while (!eof() && (s[i].isLetterOrDigit() && s[i].code < 128 || s[i] == '_' || s[i] == '-')) i++
            if (start == i) fail("expected a key")
            return s.substring(start, i)
        }
        fun value(): Any? {
            if (eof()) fail("expected a value")
            return when {
                s.startsWith("\"\"\"", i) -> multiBasic()
                s.startsWith("'''", i) -> multiLiteral()
                s[i] == '"' -> basic()
                s[i] == '\'' -> literal()
                s[i] == '[' -> array()
                s[i] == '{' -> inlineTable()
                s.startsWith("true", i) -> { i += 4; true }
                s.startsWith("false", i) -> { i += 5; false }
                else -> scalar()
            }
        }
        fun scalar(): Any {
            val start = i
            while (!eof() && s[i] !in ",]}#\n" && !(s[i] == ' ' && !isDateTimeSpace())) i++
            val t = s.substring(start, i).trim()
            if (t.isEmpty()) fail("expected a value")
            if (Regex("^\\d{4}-\\d{2}-\\d{2}.*").matches(t) || Regex("^\\d{2}:\\d{2}.*").matches(t)) return t
            val clean = t.replace("_", "")
            clean.toLongOrNull()?.let { return it }
            if (clean.startsWith("0x")) clean.substring(2).toLongOrNull(16)?.let { return it }
            clean.toDoubleOrNull()?.let { return it }
            fail("cannot read value '$t'")
        }
        // "1979-05-27 07:32:00" - a space between date and time belongs to the value.
        fun isDateTimeSpace(): Boolean {
            val before = s.substring(maxOf(0, i - 10), i)
            return Regex("\\d{4}-\\d{2}-\\d{2}$").containsMatchIn(before) &&
                i + 1 < s.length && s[i + 1].isDigit()
        }
        fun basic(): String {
            i++
            val sb = StringBuilder()
            while (true) {
                if (eof() || s[i] == '\n') fail("unterminated string")
                val c = s[i++]
                if (c == '"') return sb.toString()
                if (c == '\\') escape(sb) else sb.append(c)
            }
        }
        fun escape(sb: StringBuilder) {
            if (eof()) fail("bad escape")
            when (val e = s[i++]) {
                'b' -> sb.append('\b'); 't' -> sb.append('\t'); 'n' -> sb.append('\n')
                'f' -> sb.append('\u000c'); 'r' -> sb.append('\r'); '"' -> sb.append('"')
                '\\' -> sb.append('\\')
                'u', 'U' -> {
                    val n = if (e == 'u') 4 else 8
                    if (i + n > s.length) fail("bad unicode escape")
                    val cp = s.substring(i, i + n).toIntOrNull(16) ?: fail("bad unicode escape")
                    sb.appendCodePoint(cp); i += n
                }
                else -> fail("bad escape \\$e")
            }
        }
        fun literal(): String {
            i++
            val start = i
            while (!eof() && s[i] != '\'' && s[i] != '\n') i++
            if (eof() || s[i] != '\'') fail("unterminated string")
            return s.substring(start, i).also { i++ }
        }
        fun multiBasic(): String {
            i += 3
            if (!eof() && s[i] == '\n') i++
            val sb = StringBuilder()
            while (true) {
                if (eof()) fail("unterminated string")
                if (s.startsWith("\"\"\"", i)) {
                    i += 3
                    // up to two extra quotes belong to the content
                    while (!eof() && s[i] == '"' && sb.length >= 0) { sb.append('"'); i++ }
                    return sb.toString()
                }
                val c = s[i++]
                if (c == '\\') {
                    // line-ending backslash: trim the newline and following whitespace
                    var j = i
                    while (j < s.length && (s[j] == ' ' || s[j] == '\t')) j++
                    if (j < s.length && s[j] == '\n') {
                        i = j
                        while (!eof() && s[i].isWhitespace()) i++
                    } else escape(sb)
                } else sb.append(c)
            }
        }
        fun multiLiteral(): String {
            i += 3
            if (!eof() && s[i] == '\n') i++
            val end = s.indexOf("'''", i)
            if (end < 0) fail("unterminated string")
            var stop = end
            while (stop + 3 < s.length && s[stop + 3] == '\'') stop++
            return s.substring(i, stop).also { i = stop + 3 }
        }
        fun array(): List<Any?> {
            i++
            val out = ArrayList<Any?>()
            while (true) {
                skipWsNl()
                if (eof()) fail("unterminated array")
                if (s[i] == ']') { i++; return out }
                out.add(value())
                skipWsNl()
                if (eof()) fail("unterminated array")
                if (s[i] == ',') { i++; continue }
                if (s[i] == ']') { i++; return out }
                fail("expected , or ] in array")
            }
        }
        fun inlineTable(): Map<String, Any?> {
            i++
            val out = LinkedHashMap<String, Any?>()
            ws()
            if (!eof() && s[i] == '}') { i++; return out }
            while (true) {
                val keys = keyPath()
                ws()
                if (eof() || s[i] != '=') fail("expected =")
                i++; ws()
                val v = value()
                descend(out, keys.dropLast(1), this)[keys.last()] = v
                ws()
                if (eof()) fail("unterminated inline table")
                if (s[i] == ',') { i++; ws(); continue }
                if (s[i] == '}') { i++; return out }
                fail("expected , or }")
            }
        }
    }
}
