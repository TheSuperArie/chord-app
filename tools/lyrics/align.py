"""Per-beat chord truth from the tab4u sheet + the sung words.

For one song of an app export (format 2, with `lyrics` = the tab4u page text):
1. demucs separates the vocals (done by the workflow before this script, vocals.wav)
2. ivrit-ai Hebrew Whisper (faster-whisper) gives every sung word with its time
3. the recognised words are aligned to the sheet's words (repeats the sheet doesn't write
   out are allowed: jumps back to a line start)
4. every sheet chord sits over a word -> it gets that word's time(s) -> snapped to a beat
5. each chord holds until the next one (at most 8 beats) -> truth per beat

Two things about the sheet are unknown and chosen by how well the truth fits the sound
(beat chroma from the export, or the app's chords when there's no sound data):
- transposition (sheet in another key / with capo)
- whether the chord line's columns count from the start of the words line (string order)
  or the other way round (chord line stored left-to-right over right-to-left words).

Output JSON has no lyric text: times, chord tokens and per-beat codes only.
Usage: align.py export.json song_index vocals.wav out.json
"""
import json, os, re, sys
import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'harness'))
import engine as E  # noqa: E402
from tabalign import parse_chord  # noqa: E402

FAM = {'MAJ': 'M', 'DOM7': 'M', 'MAJ7': 'M', 'AUG': 'M', 'MIN': 'm', 'MIN7': 'm',
       'DIM': 'd', 'HDIM': 'd', 'SUS4': 's', 'SUS2': 's'}
NOISE = re.compile(r'^\(?[xX×]\d+\)?$|^\d+[xX×]$|^N\.?C\.?$|^[|:/\-–*.]+$')
NIQQUD = re.compile('[֑-ׇ]')
FINALS = str.maketrans('ךםןףץ', 'כמנפצ')


def norm_word(w):
    w = NIQQUD.sub('', w).translate(FINALS)
    return re.sub(r'[^\w]', '', w).lower()


def clean_tok(t):
    return t.strip("|()[]*',")


def chord_line(line):
    toks = [(m.group(0), m.start()) for m in re.finditer(r'\S+', line)]
    toks = [(t, c) for t, c in toks if not NOISE.match(t)]
    if not toks:
        return None
    out = []
    for t, c in toks:
        p = parse_chord(clean_tok(t))
        if p is None:
            return None
        out.append((clean_tok(t), c, p))
    return out


def parse_sheet(text):
    """[(chords [(tok, col, parsed)], words line or None, chord line length)]"""
    raw = text.replace('\xa0', ' ').replace('\r', '').split('\n')
    if raw and raw[0].startswith('טאב4יו:'):
        raw = raw[1:]
    out, i = [], 0
    while i < len(raw):
        line = raw[i].rstrip()
        cl = chord_line(line) if line.strip() else None
        if cl:
            nxt = raw[i + 1].replace('\xa0', ' ').rstrip() if i + 1 < len(raw) else ''
            if nxt.strip() and chord_line(nxt) is None and not nxt.strip().endswith(':'):
                out.append((cl, nxt, len(line)))
                i += 2
                continue
            out.append((cl, None, len(line)))
        elif line.strip() and not line.strip().endswith(':'):
            out.append(([], line, 0))
        i += 1
    return out


def sheet_words(sheet):
    """Flat list of sheet words: (norm, line_idx, is_line_start, char_start, char_end)."""
    ws = []
    for li, (_, words, _) in enumerate(sheet):
        if not words:
            continue
        first = True
        for m in re.finditer(r'\S+', words):
            n = norm_word(m.group(0))
            if not n:
                continue
            ws.append((n, li, first, m.start(), m.end()))
            first = False
    return ws


def chord_anchors(sheet, ws, reverse):
    """For every chord over words: (word index in ws, parsed chord, token, order in line)."""
    by_line = {}
    for k, w in enumerate(ws):
        by_line.setdefault(w[1], []).append(k)
    out = []
    for li, (chords, words, clen) in enumerate(sheet):
        if not chords or not words or li not in by_line:
            continue
        L = max(len(words), clen, 1)
        idx = by_line[li]
        items = []
        for tok, col, p in chords:
            pos = col if not reverse else max(0, L - col - len(tok))
            # the word under that column: containing it, else the nearest start
            best = min(idx, key=lambda k: 0 if ws[k][3] <= pos < ws[k][4] else min(abs(ws[k][3] - pos), abs(ws[k][4] - pos)) + 1)
            items.append((pos, best, p, tok))
        items.sort(key=lambda x: x[0])
        out += [(b, p, tok) for _, b, p, tok in items]
    return out


try:
    from rapidfuzz.fuzz import ratio as _ratio
except ImportError:  # local runs without rapidfuzz
    from difflib import SequenceMatcher
    def _ratio(a, b):
        return 100.0 * SequenceMatcher(None, a, b).ratio()


def sim(a, b):
    if not a or not b:
        return 0.0
    if min(len(a), len(b)) <= 2:  # short words: only the same word counts
        return 1.0 if a == b else 0.0
    return _ratio(a, b) / 100.0


def align_words(rec, ws):
    """Viterbi: recognised word i -> sheet word j or -1 (not in sheet)."""
    n, m = len(rec), len(ws)
    if n == 0 or m == 0:
        return [-1] * n
    U = m
    starts = np.array([w[2] for w in ws])
    S = np.array([[sim(r, w[0]) for w in ws] for r in rec])
    em = 2.0 * (S - 0.55)
    NEG = -1e9
    V = np.full(m + 1, NEG)
    V[:m] = em[0] - np.where(starts, 0.5, 1.5)
    V[0] = em[0, 0]
    V[U] = -0.2
    back = np.zeros((n, m + 1), int)
    for i in range(1, n):
        nv = np.full(m + 1, NEG)
        ba = int(np.argmax(V[:m]))
        bestAll = V[ba]
        for j in range(m):
            cands = [(V[j] - 0.8, j)]  # whisper split a word
            if j >= 1: cands.append((V[j - 1], j - 1))
            for s, pen in ((2, 0.4), (3, 0.8), (4, 1.2), (5, 1.6)):
                if j >= s: cands.append((V[j - s] - pen, j - s))
            if starts[j]: cands.append((bestAll - 1.5, ba))
            cands.append((V[U] - (0.3 if starts[j] else 1.0), U))
            b, bj = max(cands)
            nv[j] = b + em[i, j]
            back[i, j] = bj
        b, bj = max((V[U] - 0.0, U), (bestAll - 0.6, ba))
        nv[U] = b - 0.2
        back[i, U] = bj
        V = nv
    st = int(np.argmax(V))
    path = [0] * n
    for i in range(n - 1, -1, -1):
        path[i] = -1 if st == U else st
        if i > 0:
            st = back[i, st]
    # keep only real matches
    return [j if j >= 0 and S[i, j] >= 0.6 else -1 for i, j in enumerate(path)]


def passes(path, rec_t):
    """Split matched (j, t) into passes through the sheet (a new pass when j goes back or leaps)."""
    pts = [(j, t) for j, t in zip(path, rec_t) if j >= 0]
    out, cur = [], []
    for j, t in pts:
        if cur and (j < cur[-1][0] or j - cur[-1][0] > 12):
            out.append(cur)
            cur = []
        cur.append((j, t))
    if cur:
        out.append(cur)
    return [p for p in out if len(p) >= 3]


def events_for(anchors, ps):
    """Chord events (time, parsed, token): each anchor word inside a pass gets an interpolated time."""
    ev = []
    for p in ps:
        js = np.array([j for j, _ in p], float)
        ts = np.array([t for _, t in p], float)
        lo, hi = js[0] - 1, js[-1] + 1
        for w, c, tok in anchors:
            if lo <= w <= hi:
                ev.append((float(np.interp(w, js, ts)), c, tok))
    ev.sort(key=lambda e: e[0])
    return ev


def truth_beats(ev, beats, max_len=8):
    nb = len(beats)
    out = [None] * nb
    bt = np.array(beats)
    marks = []
    for t, c, tok in ev:
        b = int(np.argmin(np.abs(bt - t)))
        marks.append((b, c, tok))
    for k, (b, c, tok) in enumerate(marks):
        e = marks[k + 1][0] if k + 1 < len(marks) else b + 4
        e = min(e, b + max_len, nb)
        for x in range(b, e):
            out[x] = c
    return out, marks


def code(c, sh):
    r, q, bass, _ = c
    return f"{(r + sh) % 12}:{q}:{(bass + sh) % 12}"


def fit_score(truth, sh, song, S):
    """How well the truth (shifted by sh) explains the sound / the app's chords."""
    tot, n = 0.0, 0
    if S is not None:
        for b, c in enumerate(truth):
            if c is None or b >= len(S.chroma):
                continue
            tot += float(S.chroma[b] @ E.template(((c[0] + sh) % 12, c[1])))
            n += 1
    else:
        app = app_beats(song, 'c')
        for b, c in enumerate(truth):
            if c is None or b >= len(app) or app[b] is None:
                continue
            (r, q), _ = app[b]
            tot += 1.0 if (r == (c[0] + sh) % 12 and FAM[q] == FAM[c[1]]) else (0.4 if r == (c[0] + sh) % 12 else 0.0)
            n += 1
    return tot / max(n, 1), n


def app_beats(song, field):
    nb = max([c['eb'] for c in song['chords']] or [0])
    out = [None] * nb
    for c in song['chords']:
        x = c[field]
        if x in ('N', None) or str(x).startswith('-1'):
            continue
        r, q, b = x.split(':')
        b = int(b) if int(b) >= 0 else int(r)  # -1 = no slash = bass on the root
        for k in range(c['sb'], c['eb']):
            out[k] = ((int(r), q), b)
    return out


def compare(truth, sh, song):
    res = {}
    for field, name in (('c', 'app'), ('d', 'detected')):
        app = app_beats(song, field)
        t = dict(n=0, root=0, fam=0, exact=0)
        for b, c in enumerate(truth):
            if c is None or b >= len(app):
                continue
            t['n'] += 1
            if app[b] is None:
                continue
            (r, q), bass = app[b]
            R, Q, B = (c[0] + sh) % 12, c[1], (c[2] + sh) % 12
            t['root'] += r == R
            t['fam'] += r == R and FAM[q] == FAM[Q]
            t['exact'] += r == R and q == Q and bass == B
        n = max(t['n'], 1)
        res[name] = dict(n=t['n'], root=round(t['root'] / n, 3), fam=round(t['fam'] / n, 3), exact=round(t['exact'] / n, 3))
    return res


def main(export_path, idx, words_path, out_path, sheet_path=None):
    d = json.load(open(export_path))
    song = d['songs'][int(idx)]
    source = 'app'
    if not song.get('lyrics'):
        if not sheet_path or not os.path.exists(sheet_path):
            print(f"ALIGN {song['title'][:30]!r}: no tab4u sheet - skipped")
            return
        song['lyrics'] = open(sheet_path, encoding='utf-8').read()
        source = 'auto'
    url = song['lyrics'].split('\n', 1)[0].removeprefix('טאב4יו:').strip() if song['lyrics'].startswith('טאב4יו:') else ''

    rec = json.load(open(words_path))  # [{w, s, e, p}]
    rec_n = [norm_word(x['w']) for x in rec]
    keep = [i for i, w in enumerate(rec_n) if w]
    rec_n = [rec_n[i] for i in keep]
    rec_t = [rec[i]['s'] for i in keep]
    sheet = parse_sheet(song['lyrics'])
    ws = sheet_words(sheet)
    path = align_words(rec_n, ws)
    ps = passes(path, rec_t)
    S = None
    if 'features' in song:
        from common import parse_key
        S = E.Song(song['features'], parse_key(song['key']), song['bpb'], song['downbeatPhase'])
    best = None
    for reverse in (False, True):
        anchors = chord_anchors(sheet, ws, reverse)
        ev = events_for(anchors, ps)
        truth, marks = truth_beats(ev, song['beats'])
        for sh in range(12):
            f, n = fit_score(truth, sh, song, S)
            if best is None or f > best[0]:
                best = (f, reverse, sh, truth, marks, n)
    f, reverse, sh, truth, marks, n = best
    matched = sum(1 for j in path if j >= 0)
    out = dict(
        title=song['title'], file=song.get('file'), engine=song.get('eng'), sheet=source, url=url,
        shift=sh, reverse=reverse, fit=round(f, 4),
        words_recognised=len(rec_n), words_sheet=len(ws), words_matched=matched,
        passes=len(ps), beats=len(song['beats']), beats_labeled=sum(1 for c in truth if c is not None),
        events=[dict(beat=b, tok=tok, code=code(c, sh)) for b, c, tok in marks],
        truth=[code(c, sh) if c else None for c in truth],
        compare=compare(truth, sh, song),
    )
    json.dump(out, open(out_path, 'w'), ensure_ascii=False, indent=1)
    c = out['compare']['app']
    print(f"ALIGN {song['title'][:30]!r} [{source}]: words {matched}/{len(rec_n)} matched (sheet {len(ws)}), passes {len(ps)}, "
          f"shift {sh}, reverse {reverse}, fit {f:.3f}, labeled {out['beats_labeled']}/{out['beats']} beats | "
          f"app root {c['root']} fam {c['fam']} exact {c['exact']}")


if __name__ == '__main__':
    main(*sys.argv[1:6])
