"""Training labels for fine-tuning BTC: tab4u truth (tools/lyrics/truth) re-timed by sound, per beat as a
BTC class (root*14 + quality), only songs whose truth fits the sound. Run from repo root."""
import glob, json, sys
sys.path.insert(0, 'tools/harness'); sys.path.insert(0, 'tools/lyrics')
import numpy as np, engine as E
from common import parse_key
from evaltruth_lib import refine

QIDX = {'MIN': 0, 'MAJ': 1, 'DIM': 2, 'AUG': 3, 'MIN7': 6, 'MAJ7': 8, 'DOM7': 9, 'HDIM': 11, 'SUS2': 12, 'SUS4': 13}
exp = json.load(open(sorted(glob.glob('tools/lyrics/input/*.json'))[-1]))
by = {s['title']: s for s in exp['songs']}
out = []
for f in sorted(glob.glob('tools/lyrics/truth/*.json')):
    t = json.load(open(f))
    if t['words_matched'] < 0.35 * max(t['words_recognised'], 1) or t['beats_labeled'] == 0:
        continue
    s = by[t['title']]
    S = E.Song(s['features'], parse_key(s['key']), s['bpb'], s['downbeatPhase'])
    ev = sorted((e['beat'], (int(e['code'].split(':')[0]), e['code'].split(':')[1])) for e in t['events'])
    tr = refine(ev, S.chroma, len(s['beats']))
    fit = float(np.mean([S.chroma[b] @ E.template(c) for b, c in enumerate(tr) if c and b < len(S.chroma)]))
    lab = [-1 if c is None else c[0] * 14 + QIDX[c[1]] for c in tr]
    out.append(dict(title=s['title'], file=s.get('file') or s['title'], fit=round(fit, 3), beats=s['beats'], labels=lab))
    print(f"{fit:.3f} {sum(1 for x in lab if x >= 0):4d} {s['title']}")
json.dump(out, open('tools/btc/ft/labels.json', 'w'), ensure_ascii=False)
print(len(out), 'songs')
