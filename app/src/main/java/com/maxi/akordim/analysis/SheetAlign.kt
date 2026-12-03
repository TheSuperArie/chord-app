package com.maxi.akordim.analysis

import com.maxi.akordim.music.Chord
import com.maxi.akordim.music.Notes
import com.maxi.akordim.music.Quality

/**
 * A tab4u sheet (chord lines + word lines, as saved with the song) and how the
 * recognised chords line up with it.
 */

/** One chord written in the sheet. [col] = its character column in the chord line. */
class SheetChord(val token: String, val chord: Chord, val col: Int, val seq: Int)

enum class LineKind { CHORDS, WORDS, LABEL, BLANK }

/** A display line: chords (maybe none) and the words under them (maybe none). */
class SheetLine(
    val kind: LineKind,
    val chords: List<SheetChord>,
    val words: String,
    /** Characters in the chord line, used to place each chord over the words. */
    val chordLen: Int,
)

class Sheet(val lines: List<SheetLine>, val seq: List<SheetChord>, val lineStart: BooleanArray, val url: String)

/** How the song's chords map onto the sheet. */
class SheetMatch(
    /** Semitones added to the sheet so it sounds like the recording (sheet in another key / capo). */
    val shift: Int,
    /** For every segment of the song: the sheet chord it was matched to, -1 = not in the sheet. */
    val segToSheet: IntArray,
    /** For every sheet chord: the segment whose chord is shown (most beats), -1 = none. */
    val sheetToSeg: IntArray,
    /** Sheet chords that matched exactly / by family (same root and triad) / not at all. */
    val exact: Int, val family: Int, val differ: Int, val missing: Int,
)

object SheetAlign {
    private val HEBREW = Regex("[\u0590-\u05FF]")
    private val TOKEN = Regex("^([A-Ga-g])([#b]?)([^/\\s]*)(?:/([A-Ga-g][#b]?))?$")
    private val LETTER = mapOf('C' to 0, 'D' to 2, 'E' to 4, 'F' to 5, 'G' to 7, 'A' to 9, 'B' to 11)
    private val NOISE = Regex("^\\(?[xX×]\\d+\\)?$|^\\d+[xX×]$|^N\\.?C\\.?$|^[|:/\\-–*.]+$")

    private fun pc(letter: Char, acc: String): Int =
        Notes.pc(LETTER.getValue(letter.uppercaseChar()) + when (acc) { "#" -> 1; "b" -> -1; else -> 0 })

    private fun quality(s: String): Quality? = when {
        s.isEmpty() -> Quality.MAJ
        s.startsWith("maj7") || s.startsWith("maj9") || s.startsWith("M7") || s.startsWith("ma7") || s.startsWith("Δ") -> Quality.MAJ7
        s == "maj" || s == "M" -> Quality.MAJ
        s.startsWith("m7b5") || s.startsWith("m7-5") || s.startsWith("ø") -> Quality.HDIM
        s.startsWith("dim") || s == "o" || s == "°" || s == "o7" -> Quality.DIM
        s.startsWith("aug") || s == "+" || s == "+5" -> Quality.AUG
        s.contains("sus2") -> Quality.SUS2
        s.contains("sus") || s == "4" -> Quality.SUS4
        s.startsWith("mmaj") || s.startsWith("m(maj") || s.startsWith("mM") -> Quality.MIN
        s.startsWith("m7") || s.startsWith("m9") || s.startsWith("m11") || s.startsWith("min7") -> Quality.MIN7
        s.startsWith("m") -> Quality.MIN // m, min, m6, madd9
        s == "2" || s == "add2" -> Quality.MAJ
        s[0] == '7' || s[0] == '9' || s.startsWith("11") || s.startsWith("13") -> Quality.DOM7
        s == "6" || s == "5" || s.startsWith("add") || s == "(add9)" || s == "6/9" -> Quality.MAJ
        else -> null
    }

    /** A chord token as written in tab4u (B*, Am7/G, F#m, Aadd9, ...) or null when it isn't one. */
    fun parseChord(raw: String): Chord? {
        val t = raw.trim('|', '(', ')', '[', ']', '*', '\'', ',')
        val m = TOKEN.matchEntire(t) ?: return null
        val (l, acc, suf, bass) = m.destructured
        if (l[0].isLowerCase() && suf.isNotEmpty() && suf[0].isLetter() && suf[0] != 'm') return null
        val q = quality(suf) ?: return null
        val root = pc(l[0], acc)
        val b = if (bass.isNotEmpty()) pc(bass[0], bass.drop(1)) else -1
        return Chord(root, q, b)
    }

    private val LABEL = Regex("^(פזמון|בית|מעבר|פתיחה|סיום|גשר|סולו|קודה|Chorus|Verse|Bridge|Intro|Outro)\\b.*", RegexOption.IGNORE_CASE)
    private fun isLabel(t: String) = (t.length <= 24 && t.endsWith(":")) || (t.length <= 12 && LABEL.matches(t))

    /** Splits the saved text into lines; a chord line followed by a word line becomes one pair. */
    fun parse(text: String): Sheet {
        val raw = text.replace(' ', ' ').replace("\r", "").split('\n')
        var url = ""
        val out = ArrayList<SheetLine>()
        val seq = ArrayList<SheetChord>()
        val starts = ArrayList<Boolean>()
        var i = 0
        if (raw.isNotEmpty() && raw[0].startsWith("טאב4יו:")) { url = raw[0].removePrefix("טאב4יו:").trim(); i = 1 }
        fun chordLine(line: String): List<Pair<String, Int>>? {
            val toks = Regex("\\S+").findAll(line).map { it.value to it.range.first }.toList()
            if (toks.isEmpty()) return null
            val chords = toks.filter { !NOISE.matches(it.first) }
            if (chords.isEmpty()) return null
            return if (chords.all { parseChord(it.first) != null }) chords else null
        }
        while (i < raw.size) {
            val line = raw[i].trimEnd()
            val cl = chordLine(line)
            when {
                line.isBlank() -> {
                    if (out.lastOrNull()?.kind != LineKind.BLANK) out.add(SheetLine(LineKind.BLANK, emptyList(), "", 0))
                }
                cl != null -> {
                    val next = raw.getOrNull(i + 1)?.replace(' ', ' ')?.trimEnd()
                    val words = if (next != null && next.isNotBlank() && chordLine(next) == null && !isLabel(next.trim())) next else null
                    // over Hebrew words tab4u's chord line runs left to right: the first chord in the
                    // text is the one at the END of the sung line - so reverse it and count columns
                    // from the start (right side) of the words
                    val hebrew = words != null && HEBREW.containsMatchIn(words)
                    val len = maxOf(line.length, words?.length ?: 0)
                    val ordered = if (hebrew) cl.reversed().map { (tok, col) -> tok to maxOf(0, len - col - tok.length) } else cl
                    val chords = ordered.mapIndexed { k, (tok, col) ->
                        starts.add(k == 0)
                        SheetChord(tok, parseChord(tok)!!, col, seq.size).also { seq.add(it) }
                    }
                    out.add(SheetLine(if (words != null) LineKind.WORDS else LineKind.CHORDS, chords, words ?: "", len))
                    if (words != null) i++
                }
                else -> {
                    val t = line.trim()
                    out.add(SheetLine(if (isLabel(t)) LineKind.LABEL else LineKind.WORDS, emptyList(), t, 0))
                }
            }
            i++
        }
        return Sheet(out, seq, starts.toBooleanArray(), url)
    }

    /** 0..1 how alike two chords sound (detected [a] vs sheet [b]). */
    fun similarity(a: Chord, b: Chord): Double {
        if (a.isNone || b.isNone) return 0.0
        var s = if (a.root == b.root) {
            when {
                a.quality == b.quality -> 1.0
                a.quality.triad == b.quality.triad -> 0.82
                else -> 0.45
            }
        } else {
            val pa = a.pitchClasses.toSet()
            val pb = b.pitchClasses.toSet()
            0.55 * pa.intersect(pb).size / maxOf(pa.size, pb.size)
        }
        if (a.hasSlash || b.hasSlash) s += if (a.bassNote == b.bassNote) 0.08 else -0.06
        return s.coerceIn(0.0, 1.0)
    }

    fun sameFamily(a: Chord, b: Chord) = !a.isNone && !b.isNone && a.root == b.root && a.quality.triad == b.quality.triad
    fun same(a: Chord, b: Chord) = sameFamily(a, b) && a.quality == b.quality && a.bassNote == b.bassNote

    private const val NEG = -1e18

    /**
     * Walks through the song's chords and the sheet together: each segment either is the
     * next sheet chord, stays on the same one (the recogniser split it), skips a little,
     * jumps to the start of a line (repeats the sheet doesn't write out), or isn't in the
     * sheet (instrumental parts). Tried in all 12 keys; the best fit wins.
     */
    fun match(segments: List<ChordSegment>, sheet: Sheet): SheetMatch? {
        val m = sheet.seq.size
        val n = segments.size
        if (m < 2 || n < 2) return null
        var best: Pair<Double, Int>? = null
        for (sh in 0 until 12) {
            val score = run(segments, sheet, sh, null)
            if (best == null || score > best.first + 1e-9) best = score to sh
        }
        val sh = best!!.second
        val path = IntArray(n)
        run(segments, sheet, sh, path)
        // per sheet chord: the detected chord with the most beats (the earlier one on a tie)
        val sheetToSeg = IntArray(m) { -1 }
        val beatsFor = HashMap<Int, LinkedHashMap<Chord, IntArray>>() // chord -> (beats, first segment)
        for (i in 0 until n) {
            val j = path[i]
            if (j < 0) continue
            val beats = (segments[i].endBeat - segments[i].startBeat).coerceAtLeast(1)
            val e = beatsFor.getOrPut(j) { LinkedHashMap() }.getOrPut(segments[i].chord) { intArrayOf(0, i) }
            e[0] += beats
        }
        for ((j, counts) in beatsFor) {
            var bestBeats = -1
            for ((_, e) in counts) if (e[0] > bestBeats) { bestBeats = e[0]; sheetToSeg[j] = e[1] }
        }
        var ex = 0; var fam = 0; var diff = 0; var miss = 0
        for (j in 0 until m) {
            val s = sheetToSeg[j]
            if (s < 0) { miss++; continue }
            val d = segments[s].chord
            val t = sheet.seq[j].chord.transpose(sh)
            when {
                same(d, t) -> ex++
                sameFamily(d, t) -> fam++
                else -> diff++
            }
        }
        return SheetMatch(sh, path, sheetToSeg, ex, fam, diff, miss)
    }

    /** Viterbi over (segment, sheet chord | outside). Fills [path] when given. Returns the best score. */
    private fun run(segments: List<ChordSegment>, sheet: Sheet, sh: Int, path: IntArray?): Double {
        val m = sheet.seq.size
        val n = segments.size
        val u = m // "not in the sheet"
        val chords = sheet.seq.map { it.chord.transpose(sh) }
        val starts = sheet.lineStart
        val back = if (path != null) Array(n) { IntArray(m + 1) } else null
        var v = DoubleArray(m + 1)
        fun emit(i: Int, j: Int): Double {
            val sgm = segments[i]
            if (j == u) return 0.0
            val w = ((sgm.endBeat - sgm.startBeat) / 2.0).coerceIn(0.5, 2.0)
            return w * (similarity(sgm.chord, chords[j]) - 0.4)
        }
        for (j in 0 until m) v[j] = emit(0, j) + when {
            j == 0 -> 0.0
            starts[j] -> -1.0
            else -> -1.6
        }
        v[u] = 0.0
        for (i in 1 until n) {
            val nv = DoubleArray(m + 1) { NEG }
            var bestAll = NEG; var bestAllJ = 0
            for (j in 0 until m) if (v[j] > bestAll) { bestAll = v[j]; bestAllJ = j }
            for (j in 0 until m) {
                var b = v[j] - 0.15; var bj = j // stay
                if (j >= 1 && v[j - 1] > b) { b = v[j - 1]; bj = j - 1 } // next
                if (j >= 2 && v[j - 2] - 0.5 > b) { b = v[j - 2] - 0.5; bj = j - 2 }
                if (j >= 3 && v[j - 3] - 1.0 > b) { b = v[j - 3] - 1.0; bj = j - 3 }
                if (starts[j] && bestAll - 1.2 > b) { b = bestAll - 1.2; bj = bestAllJ } // jump to a line start
                val fromU = v[u] - if (starts[j]) 0.3 else 0.8
                if (fromU > b) { b = fromU; bj = u }
                nv[j] = b + emit(i, j)
                back?.get(i)?.set(j, bj)
            }
            // into "not in the sheet"
            var b = v[u]; var bj = u
            if (bestAll - 0.3 > b) { b = bestAll - 0.3; bj = bestAllJ }
            nv[u] = b
            back?.get(i)?.set(u, bj)
            v = nv
        }
        var st = 0
        for (j in 0..m) if (v[j] > v[st]) st = j
        if (path != null && back != null) {
            for (i in n - 1 downTo 0) {
                path[i] = if (st == u) -1 else st
                if (i > 0) st = back[i][st]
            }
        }
        return v[st]
    }
}
