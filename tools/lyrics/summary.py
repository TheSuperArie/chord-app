"""Collects the per-song results into truth/ (no lyric text) and SUMMARY.md."""
import glob, json, os, re, sys

src, dst = sys.argv[1], sys.argv[2]
os.makedirs(dst, exist_ok=True)
rows, tot = [], {k: dict(n=0, root=0, fam=0, exact=0) for k in ('app', 'detected')}
for f in sorted(glob.glob(os.path.join(src, '**', '*.json'), recursive=True)):
    r = json.load(open(f, encoding='utf-8'))
    slug = re.sub(r'[\W_]+', '-', r['title']).strip('-')[:40]
    json.dump(r, open(os.path.join(dst, f"{slug}.json"), 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    rows.append(r)
    r['ok'] = r['words_matched'] >= 0.35 * max(r['words_recognised'], 1) and r['beats_labeled'] > 0
    if not r['ok']:
        continue  # the sheet is probably another song / version
    for k in tot:
        c = r['compare'][k]
        for m in ('root', 'fam', 'exact'):
            tot[k][m] += c[m] * c['n']
        tot[k]['n'] += c['n']
if not rows:
    sys.exit('no results')
lines = ['# Lyrics truth - AI word timing vs the app', '',
         '| song | sheet | words matched | labeled beats | shift | reversed | app root / family / exact | detected root / family / exact |',
         '|---|---|---|---|---|---|---|---|']
for r in rows:
    a, d = r['compare']['app'], r['compare']['detected']
    lines.append(f"| {r['title'][:30]}{'' if r['ok'] else ' (not counted)'} | {r.get('sheet', 'app')} | {r['words_matched']}/{r['words_recognised']} | {r['beats_labeled']}/{r['beats']} | {r['shift']} | {r['reverse']} | "
                 f"{a['root']} / {a['fam']} / {a['exact']} | {d['root']} / {d['fam']} / {d['exact']} |")
lines.append('')
for k, t in tot.items():
    n = max(t['n'], 1)
    lines.append(f"**{k}** over {t['n']} beats: root {t['root']/n:.3f}, family {t['fam']/n:.3f}, exact {t['exact']/n:.3f}")
open(os.path.join(dst, 'SUMMARY.md'), 'w', encoding='utf-8').write('\n'.join(lines) + '\n')
print('\n'.join(lines))
