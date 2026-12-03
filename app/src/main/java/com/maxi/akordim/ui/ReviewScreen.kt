package com.maxi.akordim.ui

import androidx.activity.compose.BackHandler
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
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.maxi.akordim.analysis.SheetAlign
import com.maxi.akordim.analysis.SheetMatch
import com.maxi.akordim.analysis.SongAnalysis
import com.maxi.akordim.music.Chord
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

/**
 * Quick review: the song chord by chord. Each chord loops while you decide; one tap says it is
 * right, or picks the right one (tab4u's chord for that spot first, then what the recogniser
 * considered). Every checked chord is marked, so the export holds songs checked end to end.
 */
@Composable
fun ReviewScreen(vm: AppViewModel, a: SongAnalysis) {
    fun exit() {
        vm.reviewMode = false
    }
    BackHandler { exit() }
    // where we are, by beat (segment indices move when chords merge or split)
    var beat by remember {
        mutableIntStateOf(a.segments.firstOrNull { !it.confirmed && it.chord == it.detected }?.startBeat ?: 0)
    }
    var dialogBeat by remember { mutableIntStateOf(-2) } // -2 closed, -1 whole chord, >=0 change from that beat
    var splitPick by remember { mutableStateOf(false) }
    val idx = a.segments.indexOfFirst { beat >= it.startBeat && beat < it.endBeat }
        .let { if (it < 0) a.segments.indexOfLast { s -> s.startBeat <= beat } else it }
    val done = beat >= (a.segments.lastOrNull()?.endBeat ?: 0)

    // tab4u's chord for this spot, when the song has a sheet
    val sheet = remember(vm.lyrics) { if (vm.lyrics.isBlank()) null else SheetAlign.parse(vm.lyrics) }
    var match by remember(sheet) { mutableStateOf<SheetMatch?>(null) }
    LaunchedEffect(sheet, a.segments.size) {
        if (sheet != null) match = withContext(Dispatchers.Default) { runCatching { SheetAlign.match(a.segments, sheet) }.getOrNull() }
    }

    val seg = a.segments.getOrNull(idx)
    // loop the chord being checked (a little before it, so its start is heard)
    LaunchedEffect(seg?.start, seg?.end, done) {
        if (seg != null && !done) {
            vm.setLoop(maxOf(0.0, seg.start - 0.25), seg.end, "בדיקה")
            if (!vm.isPlaying) vm.togglePlay()
        }
    }
    DisposableEffect(Unit) {
        onDispose {
            vm.clearLoop()
            if (vm.isPlaying) vm.togglePlay()
        }
    }

    val totalBeats = a.segments.sumOf { it.endBeat - it.startBeat }.coerceAtLeast(1)
    val checkedBeats = a.segments.filter { it.confirmed || it.chord != it.detected }.sumOf { it.endBeat - it.startBeat }

    fun next() {
        val s = a.segments.getOrNull(idx) ?: return
        if (dialogBeat == -2) beat = s.endBeat
    }

    Column(Modifier.fillMaxSize().background(Stage.Paper)) {
        Row(
            Modifier.fillMaxWidth().background(Stage.Bar).statusBarsPadding().padding(horizontal = 10.dp, vertical = 6.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            Column(Modifier.weight(1f)) {
                Text("בדיקת אקורדים", style = MaterialTheme.typography.titleSmall, color = Stage.Ink)
                Text(
                    "נבדק ${100 * checkedBeats / totalBeats}% מהשיר" + if (seg != null && !done) " · ${idx + 1}/${a.segments.size}" else "",
                    style = MaterialTheme.typography.labelSmall, color = Stage.Mustard
                )
            }
            Pill("סיום", Stage.Rust) { exit() }
        }
        LinearProgressIndicator(
            progress = { checkedBeats.toFloat() / totalBeats },
            modifier = Modifier.fillMaxWidth().height(3.dp), color = Stage.Teal, trackColor = Stage.PaperDark,
        )

        if (done || seg == null) {
            Column(
                Modifier.fillMaxSize().padding(20.dp),
                verticalArrangement = Arrangement.Center, horizontalAlignment = Alignment.CenterHorizontally
            ) {
                Text("הגעת לסוף השיר", style = MaterialTheme.typography.titleLarge, color = Stage.Ink)
                Spacer(Modifier.height(6.dp))
                Text(
                    if (checkedBeats >= totalBeats) "כל האקורדים נבדקו — השיר מוכן לאימון."
                    else "נבדק ${100 * checkedBeats / totalBeats}%. אפשר לחזור להתחלה ולהשלים את מה שדילגת.",
                    style = MaterialTheme.typography.bodyMedium, color = Stage.InkSoft, textAlign = TextAlign.Center
                )
                Spacer(Modifier.height(14.dp))
                ExportSongButton(vm)
                Spacer(Modifier.height(8.dp))
                Pill("מההתחלה", Stage.Mustard) { beat = 0 }
            }
            return@Column
        }

        val sp = vm.spelling
        fun nm(c: Chord) = if (c.isNone) "אין אקורד" else vm.shown(c).name(sp)
        val prev = a.segments.getOrNull(idx - 1)
        val nxt = a.segments.getOrNull(idx + 1)
        val mt = match
        val tabChord: Chord? = if (mt != null && sheet != null && idx in mt.segToSheet.indices && mt.segToSheet[idx] >= 0)
            sheet.seq[mt.segToSheet[idx]].chord.transpose(mt.shift) else null
        val bars = (seg.endBeat - seg.startBeat).toDouble() / a.beatsPerBar

        Column(
            Modifier.weight(1f).fillMaxWidth().verticalScroll(rememberScrollState()).padding(horizontal = 12.dp, vertical = 8.dp),
            horizontalAlignment = Alignment.CenterHorizontally
        ) {
            // what comes before and after, for orientation
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                Text(prev?.let { "← " + nm(it.chord) } ?: "", color = Stage.InkSoft, fontSize = 14.sp, modifier = Modifier.weight(1f))
                Text(
                    "${formatTime(seg.start)} · " + (if (bars >= 1) "%.1f תיבות".format(bars).replace(".0 ", " ") else "${seg.endBeat - seg.startBeat} פעימות"),
                    color = Stage.InkSoft, fontSize = 12.sp
                )
                Text(nxt?.let { nm(it.chord) + " →" } ?: "", color = Stage.InkSoft, fontSize = 14.sp, modifier = Modifier.weight(1f), textAlign = TextAlign.End)
            }
            Text(
                nm(seg.chord), fontSize = 44.sp, fontWeight = FontWeight.Bold,
                color = if (seg.confirmed) Stage.Teal else Stage.Ink,
                modifier = Modifier.clickable { vm.playShown(vm.shown(seg.chord)) }.padding(vertical = 2.dp)
            )
            Text(
                when {
                    seg.confirmed -> "כבר אישרת"
                    seg.chord != seg.detected -> "תיקנת (האפליקציה שמעה ${nm(seg.detected)})"
                    tabChord != null && !SheetAlign.same(seg.chord, tabChord) -> "בטאב4יו כאן: ${nm(tabChord)}"
                    tabChord != null -> "כמו בטאב4יו"
                    else -> "מתנגן בלולאה — מה שומעים?"
                },
                style = MaterialTheme.typography.labelMedium, color = Stage.Mustard
            )
            Spacer(Modifier.height(8.dp))

            BigButton("✓ נכון — הבא", Stage.Teal) { vm.confirmAt(idx); next() }
            Spacer(Modifier.height(8.dp))

            // the likely right chords: tab4u's first, then what the recogniser considered
            val options = buildList {
                if (tabChord != null) add(tabChord to "טאב4יו")
                if (seg.detected != seg.chord) add(seg.detected to "זוהה")
                seg.alternatives.forEach { add(it to "חלופה") }
            }.filter { (c, _) -> !c.isNone && c != seg.chord }.distinctBy { it.first }.take(4)
            if (options.isNotEmpty()) {
                Text("או שזה:", style = MaterialTheme.typography.labelMedium, color = Stage.InkSoft, modifier = Modifier.fillMaxWidth())
                options.chunked(2).forEach { row ->
                    Row(Modifier.fillMaxWidth().padding(top = 6.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        row.forEach { (c, tag) ->
                            OptionButton(nm(c), tag, Modifier.weight(1f)) { vm.confirmAt(idx, c); next() }
                        }
                        if (row.size == 1) Spacer(Modifier.weight(1f))
                    }
                }
            }
            Spacer(Modifier.height(10.dp))
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Pill("אקורד אחר…", Stage.Mustard, Modifier.weight(1f)) { dialogBeat = -1 }
                Pill("מתחלף באמצע", Stage.Mustard, Modifier.weight(1f)) { splitPick = !splitPick }
            }
            if (splitPick && seg.endBeat - seg.startBeat > 1) {
                Text("מאיזו פעימה האקורד מתחלף?", style = MaterialTheme.typography.labelMedium, color = Stage.InkSoft,
                    modifier = Modifier.fillMaxWidth().padding(top = 8.dp))
                val beats = (seg.startBeat + 1 until seg.endBeat).toList()
                beats.chunked(4).forEach { row ->
                    Row(Modifier.fillMaxWidth().padding(top = 4.dp), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                        row.forEach { b ->
                            val inBar = (b - a.downbeatPhase).mod(a.beatsPerBar) + 1
                            Pill("${formatTime(a.beats[b])} ($inBar)", Stage.Rust, Modifier.weight(1f)) {
                                vm.seekTo(a.beats[b]); splitPick = false; dialogBeat = b
                            }
                        }
                        repeat(4 - row.size) { Spacer(Modifier.weight(1f)) }
                    }
                }
            } else if (splitPick) {
                Text("האקורד הזה באורך פעימה אחת — אין איפה לפצל.", style = MaterialTheme.typography.labelSmall, color = Stage.InkSoft)
            }
            Spacer(Modifier.height(10.dp))
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Pill("◀ הקודם", Stage.InkSoft, Modifier.weight(1f)) { prev?.let { beat = it.startBeat } }
                Pill("דלג ▶", Stage.InkSoft, Modifier.weight(1f)) { next() }
            }
        }
    }

    if (dialogBeat != -2) {
        val i = a.segments.indexOfFirst { (if (dialogBeat >= 0) dialogBeat else beat) in it.startBeat until it.endBeat }
        if (i >= 0) ChordDialog(vm, a, i, if (dialogBeat >= 0) dialogBeat else -1) { dialogBeat = -2 }
        else dialogBeat = -2
    }
}

@Composable
private fun BigButton(text: String, color: Color, onClick: () -> Unit) {
    Box(
        Modifier.fillMaxWidth().heightIn(min = 52.dp).clip(RoundedCornerShape(12.dp)).background(color).clickable(onClick = onClick),
        contentAlignment = Alignment.Center
    ) {
        Text(text, color = Stage.OnAccent, fontSize = 18.sp, fontWeight = FontWeight.Bold)
    }
}

@Composable
private fun OptionButton(name: String, tag: String, modifier: Modifier, onClick: () -> Unit) {
    Column(
        modifier.heightIn(min = 54.dp).clip(RoundedCornerShape(10.dp)).background(Stage.Cream)
            .border(1.dp, Stage.PaperDark, RoundedCornerShape(10.dp)).clickable(onClick = onClick).padding(vertical = 4.dp),
        horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.Center
    ) {
        Text(name, fontSize = 22.sp, fontWeight = FontWeight.Bold, color = Stage.Ink)
        Text(tag, fontSize = 11.sp, color = Stage.InkSoft)
    }
}

@Composable
private fun Pill(text: String, color: Color, modifier: Modifier = Modifier, onClick: () -> Unit) {
    Box(
        modifier.heightIn(min = 36.dp).clip(RoundedCornerShape(50)).border(1.dp, color, RoundedCornerShape(50))
            .clickable(onClick = onClick).padding(horizontal = 10.dp, vertical = 6.dp),
        contentAlignment = Alignment.Center
    ) {
        Text(text, color = color, fontSize = 13.sp, maxLines = 1)
    }
}
