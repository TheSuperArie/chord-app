package com.maxi.akordim.analysis

import com.maxi.akordim.music.Chord
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/** Chords over the tab4u words: parsing the saved sheet and lining the song's chords up with it. */
class SheetAlignTest {
    // tab4u writes chord lines left to right over the Hebrew words, so they read reversed here
    private val sheetText = """
טאב4יו: https://www.tab4u.com/tabs/songs/1_x.html

שיר לדוגמה

פתיחה:
E

E        F#m      Aadd9 B* E
אלפיים שנה    אני נודד
E      F#m     Aadd9   B*    C#m
מחפש את הארץ  אותה אני    אוהב

פזמון:
B*  E   E/Eb  C#m   Aadd9
אני מאמין   באמונה שלמה
 B*     E  x2
אהבת ישראל  בנשמה
""".trimIndent()

    private fun c(name: String) = SheetAlign.parseChord(name)!!

    @Test
    fun parsesChordTokens() {
        assertEquals(Chord(4, com.maxi.akordim.music.Quality.MAJ, 3), c("E/Eb"))
        assertEquals(com.maxi.akordim.music.Quality.MIN7, c("F#m7").quality)
        assertEquals(com.maxi.akordim.music.Quality.MAJ, c("Aadd9").quality)
        assertEquals(com.maxi.akordim.music.Quality.HDIM, c("Bm7b5").quality)
        assertTrue(SheetAlign.parseChord("אני") == null)
        assertTrue(SheetAlign.parseChord("Be") == null)
        val s = SheetAlign.parse(sheetText)
        println("SHEET-TEST lines=${s.lines.size} chords=${s.seq.size} url=${s.url} kinds=${s.lines.map { it.kind.name.first() }.joinToString("")}")
        assertEquals(18, s.seq.size)
        assertEquals("https://www.tab4u.com/tabs/songs/1_x.html", s.url)
        assertTrue(s.lines.any { it.kind == LineKind.LABEL && it.words == "פזמון:" })
        assertTrue(s.lines.count { it.kind == LineKind.WORDS && it.chords.isNotEmpty() } == 4)
    }

    @Test
    fun alignsWithRepeatsAndOtherKey() {
        val sheet = SheetAlign.parse(sheetText)
        // the recording: 2 semitones up, verse played twice (sheet writes it once), a passing
        // chord the sheet doesn't have, a 7th where the sheet has a triad, and one wrong chord
        val verse = listOf("E", "B", "A", "F#m", "E", "C#m", "B", "A", "F#m", "E")
        val chorus = listOf("A", "C#m", "E/Eb", "E", "B", "E", "B")
        val song = listOf("E") + verse + listOf("G") + verse + chorus + chorus
        val played = song.mapIndexed { i, n ->
            var ch = c(n).transpose(2)
            if (i == 4) ch = c("F#m7").transpose(2)   // 7th vs sheet F#m -> family
            if (i == 14) ch = c("D").transpose(2)     // wrong chord
            ch
        }
        var beat = 0
        val segs = played.map { ch ->
            ChordSegment(beat, beat + 4, beat * 0.5, (beat + 4) * 0.5, ch, ch, emptyList(), 1f).also { beat += 4 }
        }
        val t0 = System.currentTimeMillis()
        val m = SheetAlign.match(segs, sheet)!!
        val ms = System.currentTimeMillis() - t0
        println("SHEET-TEST shift=${m.shift} exact=${m.exact} family=${m.family} differ=${m.differ} missing=${m.missing} ms=$ms path=${m.segToSheet.joinToString(",")}")
        assertEquals(2, m.shift)
        assertTrue("passing G is outside the sheet", m.segToSheet[11] == -1)
        assertTrue("most of the sheet matches", m.exact >= 15)
        assertEquals(0, m.missing)
    }
}
