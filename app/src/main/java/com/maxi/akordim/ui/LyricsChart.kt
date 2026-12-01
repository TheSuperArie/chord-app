package com.maxi.akordim.ui

import android.widget.Toast
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.layout.Layout
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalLayoutDirection
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextDirection
import androidx.compose.ui.unit.Constraints
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.maxi.akordim.analysis.LineKind
import com.maxi.akordim.analysis.Sheet
import com.maxi.akordim.analysis.SheetAlign
import com.maxi.akordim.analysis.SheetChord
import com.maxi.akordim.analysis.SheetLine
import com.maxi.akordim.analysis.SheetMatch
import com.maxi.akordim.analysis.SongAnalysis
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

private val Differ = Color(0xFFFF5A5F)
private val HEBREW = Regex("[֐-׿]")

/**
 * The song as a tab4u-style sheet: the words from tab4u, and over every chord of the sheet
 * the chord the app heard there (big) with tab4u's chord under it (small, grey).
 * Same = white, same chord but another kind (7, slash...) = amber, different = red.
 */
@Composable
fun LyricsChart(vm: AppViewModel, a: SongAnalysis, modifier: Modifier, onChord: (Int) -> Unit) {
    val text = vm.lyrics
    if (text.isBlank()) {
        Column(
            modifier.padding(24.dp),
            verticalArrangement = Arrangement.Center,
            horizontalAlignment = Alignment.CenterHorizontally
        ) {
            Text("עוד אין מילים לשיר הזה", style = MaterialTheme.typography.titleMedium, color = Stage.Ink)
            Spacer(Modifier.height(6.dp))
            Text(
                "מביאים את האקורדים והמילים מטאב4יו, והאקורדים שהאפליקציה שמעה יופיעו מעל המילים.",
                style = MaterialTheme.typography.bodySmall, color = Stage.InkSoft, textAlign = TextAlign.Center
            )
            Spacer(Modifier.height(12.dp))
            OutlinedButton(onClick = { vm.showTab4u = true }) { Text("חיפוש בטאב4יו") }
        }
        return
    }
    val sheet = remember(text) { SheetAlign.parse(text) }
    var match by remember(sheet, a) { mutableStateOf<SheetMatch?>(null) }
    var busy by remember(sheet, a) { mutableStateOf(true) }
    LaunchedEffect(sheet, a) {
        match = withContext(Dispatchers.Default) { runCatching { SheetAlign.match(a.segments, sheet) }.getOrNull() }
        busy = false
    }
    val rtl = remember(text) { HEBREW.containsMatchIn(text) }
    val mt = match
    // where we are: segment -> sheet chord -> line
    val curSheet = if (mt != null && vm.segmentIndex in mt.segToSheet.indices) mt.segToSheet[vm.segmentIndex] else -1
    val curLine = remember(curSheet, sheet) {
        if (curSheet < 0) -1 else sheet.lines.indexOfFirst { l -> l.chords.any { it.seq == curSheet } }
    }
    val listState = rememberLazyListState()
    LaunchedEffect(curLine) {
        if (curLine >= 0 && vm.isPlaying) listState.animateScrollToItem((curLine + 1 - 2).coerceAtLeast(0))
    }

    LazyColumn(
        state = listState,
        modifier = modifier,
        contentPadding = androidx.compose.foundation.layout.PaddingValues(horizontal = 8.dp, vertical = 4.dp),
    ) {
        item { CompareHeader(vm, sheet, mt, busy) }
        itemsIndexed(sheet.lines) { li, line ->
            when (line.kind) {
                LineKind.BLANK -> Spacer(Modifier.height(10.dp))
                LineKind.LABEL -> Text(
                    line.words, style = MaterialTheme.typography.labelLarge, color = Stage.Mustard,
                    modifier = Modifier.fillMaxWidth().padding(top = 4.dp),
                    textAlign = if (rtl) TextAlign.Right else TextAlign.Left
                )
                else -> SheetLineView(vm, a, line, mt, rtl || HEBREW.containsMatchIn(line.words), li == curLine, curSheet, onChord)
            }
        }
        item { Spacer(Modifier.height(10.dp)) }
    }
}

@Composable
private fun CompareHeader(vm: AppViewModel, sheet: Sheet, mt: SheetMatch?, busy: Boolean) {
    Column(
        Modifier.fillMaxWidth().padding(vertical = 4.dp).clip(RoundedCornerShape(10.dp)).background(Stage.Cream)
            .border(1.dp, Stage.PaperDark, RoundedCornerShape(10.dp)).padding(horizontal = 10.dp, vertical = 6.dp)
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text("טאב4יו מול האפליקציה", style = MaterialTheme.typography.labelLarge, color = Stage.Ink, modifier = Modifier.weight(1f))
            Text(
                "דף אחר", style = MaterialTheme.typography.labelMedium, color = Stage.Mustard,
                modifier = Modifier.clip(RoundedCornerShape(50)).clickable { vm.showTab4u = true }.padding(horizontal = 8.dp, vertical = 2.dp)
            )
            ExportSongButton(vm, small = true)
        }
        when {
            busy -> Text("משווה…", style = MaterialTheme.typography.bodySmall, color = Stage.InkSoft)
            sheet.seq.size < 2 -> Text(
                "לא מצאתי שורות אקורדים בדף השמור — אפשר להביא דף אחר.",
                style = MaterialTheme.typography.bodySmall, color = Stage.InkSoft
            )
            mt == null -> Text("לא הצלחתי להשוות לדף הזה.", style = MaterialTheme.typography.bodySmall, color = Stage.InkSoft)
            else -> {
                val total = (mt.exact + mt.family + mt.differ).coerceAtLeast(1)
                fun pct(x: Int) = "${Math.round(100.0 * x / total)}%"
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                    Legend(Stage.Ink, "זהים ${pct(mt.exact)}")
                    Legend(Stage.Rust, "קרובים ${pct(mt.family)}")
                    Legend(Differ, "שונים ${pct(mt.differ)}")
                }
                val sh = if (mt.shift > 6) mt.shift - 12 else mt.shift
                if (sh != 0) Text(
                    "הדף בטאב4יו כתוב בסולם אחר (או עם קאפו) — האקורדים שלו הוזזו ב-${if (sh > 0) "+" else ""}$sh חצאי טונים כדי להשוות.",
                    style = MaterialTheme.typography.bodySmall, color = Stage.InkSoft
                )
                if (mt.missing > 0) Text(
                    "${mt.missing} אקורדים בדף לא נמצאו בהקלטה (מסומנים ?).",
                    style = MaterialTheme.typography.bodySmall, color = Stage.InkSoft
                )
                Text(
                    "למעלה: מה שהאפליקציה שמעה · למטה באפור: טאב4יו. לחיצה על אקורד — לתקן אותו.",
                    style = MaterialTheme.typography.bodySmall, color = Stage.InkSoft
                )
            }
        }
    }
}

@Composable
private fun Legend(color: Color, text: String) {
    Row(verticalAlignment = Alignment.CenterVertically) {
        Box(Modifier.size(8.dp).clip(CircleShape).background(color))
        Spacer(Modifier.width(4.dp))
        Text(text, style = MaterialTheme.typography.labelMedium, color = Stage.InkSoft)
    }
}

@Composable
private fun SheetLineView(
    vm: AppViewModel, a: SongAnalysis, line: SheetLine, mt: SheetMatch?, rtl: Boolean,
    isCurrent: Boolean, curSheet: Int, onChord: (Int) -> Unit,
) {
    val context = LocalContext.current
    Column(
        Modifier.fillMaxWidth().padding(vertical = 1.dp).clip(RoundedCornerShape(6.dp))
            .background(if (isCurrent) Stage.Mustard.copy(alpha = 0.14f) else Color.Transparent)
            .padding(horizontal = 4.dp, vertical = 2.dp)
    ) {
        if (line.chords.isNotEmpty()) {
            val positional = line.words.isNotBlank()
            val len = maxOf(line.chordLen, line.words.length, 1)
            ChordRow(rtl, if (positional) line.chords.map { it.col.toFloat() / len } else null) {
                line.chords.forEach { sc ->
                    val seg = when {
                        mt == null -> -1
                        sc.seq == curSheet -> vm.segmentIndex
                        else -> mt.sheetToSeg[sc.seq]
                    }
                    ChordChip(vm, a, sc, seg, mt, sc.seq == curSheet) {
                        if (seg >= 0) onChord(seg)
                        else Toast.makeText(context, "האקורד הזה לא נמצא בהקלטה", Toast.LENGTH_SHORT).show()
                    }
                }
            }
        }
        if (line.words.isNotBlank()) {
            Text(
                line.words,
                style = MaterialTheme.typography.bodyLarge.copy(
                    textDirection = if (rtl) TextDirection.Rtl else TextDirection.Ltr, fontSize = 16.sp
                ),
                color = Stage.Ink,
                textAlign = if (rtl) TextAlign.Right else TextAlign.Left,
                modifier = Modifier.fillMaxWidth()
            )
        }
    }
}

/** App chord over tab4u chord, coloured by how much they agree. */
@Composable
private fun ChordChip(vm: AppViewModel, a: SongAnalysis, sc: SheetChord, seg: Int, mt: SheetMatch?, now: Boolean, onClick: () -> Unit) {
    val sheetChord = sc.chord.transpose(mt?.shift ?: 0)
    val detected = a.segments.getOrNull(seg)?.chord
    val plain = (mt?.shift ?: 0) == 0 && vm.transpose == 0 && vm.capo == 0 && !vm.simpleChords
    val tabName = if (plain) sc.token.trim('*', '|', '(', ')', '[', ']') else vm.shown(sheetChord).name(vm.spelling)
    val appName = detected?.let { if (it.isNone) "·" else vm.shown(it).name(vm.spelling) } ?: "?"
    val color = when {
        detected == null -> Stage.InkSoft
        SheetAlign.same(detected, sheetChord) -> Stage.Ink
        SheetAlign.sameFamily(detected, sheetChord) -> Stage.Rust
        else -> Differ
    }
    val edited = seg >= 0 && a.segments[seg].chord != a.segments[seg].detected
    Column(
        Modifier.clip(RoundedCornerShape(5.dp))
            .background(if (now) Stage.Mustard.copy(alpha = 0.55f) else Stage.Cream)
            .border(1.dp, if (edited) Stage.Teal else color.copy(alpha = 0.5f), RoundedCornerShape(5.dp))
            .clickable(onClick = onClick)
            .padding(horizontal = 4.dp, vertical = 1.dp),
        horizontalAlignment = Alignment.CenterHorizontally
    ) {
        Text(appName, fontSize = 14.sp, fontWeight = FontWeight.Bold, color = if (now) Stage.OnAccent else color, maxLines = 1, softWrap = false)
        Text(tabName, fontSize = 10.sp, color = if (now) Stage.OnAccent else Stage.InkSoft, maxLines = 1, softWrap = false)
    }
}

/**
 * Places the chips over the words: each at the same share of the width as its column in the
 * tab4u chord line (from the right for Hebrew); pushed along when they would overlap, and
 * wrapped to another row when the line is too narrow. [fractions] null = one after another.
 */
@Composable
private fun ChordRow(rtl: Boolean, fractions: List<Float>?, content: @Composable () -> Unit) {
    CompositionLocalProvider(LocalLayoutDirection provides LayoutDirection.Ltr) {
        Layout(content = content, modifier = Modifier.fillMaxWidth().padding(bottom = 1.dp)) { measurables, cons ->
            val w = if (cons.hasBoundedWidth) cons.maxWidth else 1000
            val ps = measurables.map { it.measure(Constraints(maxWidth = w)) }
            val gap = 4.dp.roundToPx()
            val xs = IntArray(ps.size)
            val rows = IntArray(ps.size)
            var row = 0
            var end = 0
            var first = true
            ps.forEachIndexed { k, p ->
                val want = fractions?.getOrNull(k)?.let { (it * w).toInt() } ?: 0
                var x = if (first) want else maxOf(want, end + gap)
                if (x + p.width > w) {
                    val clamped = (w - p.width).coerceAtLeast(0)
                    if (first || clamped >= end + gap) x = clamped
                    else { row++; x = 0 }
                }
                xs[k] = x; rows[k] = row
                end = x + p.width
                first = false
            }
            val rowH = (ps.maxOfOrNull { it.height } ?: 0) + 2.dp.roundToPx()
            layout(w, if (ps.isEmpty()) 0 else rowH * (row + 1)) {
                ps.forEachIndexed { k, p ->
                    val x = if (rtl) w - xs[k] - p.width else xs[k]
                    p.place(x, rows[k] * rowH)
                }
            }
        }
    }
}

/** Exports only the open song (same file format as the full export). */
@Composable
fun ExportSongButton(vm: AppViewModel, small: Boolean = false) {
    val context = LocalContext.current
    var export by remember { mutableStateOf<Triple<String, Int, Int>?>(null) }
    val name = remember(export) { songExportName(vm.song?.title ?: "song") }
    if (small) Text(
        "ייצוא השיר", style = MaterialTheme.typography.labelMedium, color = Stage.Mustard,
        modifier = Modifier.clip(RoundedCornerShape(50)).clickable { vm.exportSong { t, n, m -> export = Triple(t, n, m) } }
            .padding(horizontal = 8.dp, vertical = 2.dp)
    ) else OutlinedButton(onClick = { vm.exportSong { t, n, m -> export = Triple(t, n, m) } }) { Text("ייצוא השיר הזה") }

    export?.let { (text, n, missing) ->
        AlertDialog(
            onDismissRequest = { export = null },
            containerColor = Stage.Cream,
            title = { Text("ייצוא השיר") },
            text = {
                Text(
                    if (n == 0) "השיר עוד לא נשמר בספרייה — נסה שוב אחרי שהניתוח מסתיים."
                    else "קובץ אחד עם השיר הזה בלבד: האקורדים שהאפליקציה זיהתה, מה שתיקנת, נתוני הצליל" +
                        (if (vm.lyrics.isNotBlank()) " והדף מטאב4יו." else ".") +
                        (if (missing > 0) "\n\nנתוני הצליל של השיר עוד נאספים ברקע — אם אפשר, חכה כחצי דקה עם השיר פתוח וייצא שוב." else ""),
                    style = MaterialTheme.typography.bodyMedium
                )
            },
            confirmButton = {
                if (n > 0) TextButton(onClick = {
                    val where = saveToDownloads(context, name, text)
                    Toast.makeText(context, if (where != null) "נשמר: $where" else "השמירה נכשלה", Toast.LENGTH_LONG).show()
                    if (where != null) export = null
                }) { Text("שמירה בהורדות") }
            },
            dismissButton = {
                Row {
                    if (n > 0) TextButton(onClick = {
                        if (!shareTextFile(context, name, text))
                            Toast.makeText(context, "אין אפליקציה לשליחה — אפשר לשמור בהורדות", Toast.LENGTH_SHORT).show()
                    }) { Text("שליחה") }
                    TextButton(onClick = { export = null }) { Text("סגור") }
                }
            }
        )
    }
}

private fun songExportName(title: String): String {
    val t = title.replace(Regex("[^\\p{L}\\p{N}]+"), "-").trim('-').take(40).ifBlank { "song" }
    return "akordim-shir-$t-" + java.text.SimpleDateFormat("yyyy-MM-dd-HHmm", java.util.Locale.US).format(java.util.Date()) + ".json"
}
