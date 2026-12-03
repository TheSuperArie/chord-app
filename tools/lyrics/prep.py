"""Finds the app export in the downloaded Drive folder and matches its songs (those with a
tab4u sheet) to the audio files. Writes plan.json and prints the job matrix."""
import json, os, re, sys, unicodedata
from rapidfuzz.fuzz import ratio

AUDIO = ('.mp3', '.m4a', '.wav', '.ogg', '.opus', '.flac', '.aac', '.webm', '.mp4', '.3gp', '.amr', '.wma')


def norm(s):
    s = re.sub(r'\.(' + '|'.join(e[1:] for e in AUDIO) + r')$', '', s, flags=re.I)  # not "01. name"
    s = unicodedata.normalize('NFC', s).lower()
    return re.sub(r'[\W_]+', '', s)


def main(data):
    files = []
    for root, _, fs in os.walk(data):
        files += [os.path.join(root, f) for f in fs]
    exports = []
    for f in files:
        if f.lower().endswith('.json'):
            try:
                d = json.load(open(f, encoding='utf-8'))
            except Exception:
                continue
            if isinstance(d, dict) and d.get('app') == 'akordim' and 'songs' in d:
                exports.append((f, d))
    audio = [f for f in files if f.lower().endswith(AUDIO)]
    print(f"PREP files={len(files)} audio={len(audio)} exports={[os.path.basename(e[0]) for e in exports]}", file=sys.stderr)
    if not exports:
        # no export yet: a test run - separation + word recognition on the first 2 songs only
        print("PREP no app export (akordim-*.json) in the folder - test run on 2 songs, no alignment", file=sys.stderr)
        plan = [dict(n=k, export='', idx=-1, audio=os.path.relpath(a, data)) for k, a in enumerate(sorted(audio)[:2])]
        json.dump(plan, open(os.path.join(data, 'plan.json'), 'w'), ensure_ascii=False, indent=1)
        print(json.dumps({'include': [dict(n=p['n']) for p in plan]}))
        return
    # every song with a sheet, newest export wins for a title
    plan, seen = [], set()
    for f, d in sorted(exports, key=lambda e: e[1].get('exported', ''), reverse=True):
        for i, s in enumerate(d['songs']):
            if s['title'] in seen:
                continue
            want = norm(s.get('file') or s['title'])
            best = max(audio, key=lambda a: (norm(os.path.basename(a)) == want, ratio(norm(os.path.basename(a)), want)), default=None)
            if best is None:
                continue
            sc = 100 if norm(os.path.basename(best)) == want else ratio(norm(os.path.basename(best)), want)
            if sc < 80:
                print(f"PREP no audio for {s['title']!r} (best {os.path.basename(best)!r} {sc:.0f})", file=sys.stderr)
                continue
            seen.add(s['title'])
            plan.append(dict(n=len(plan), export=os.path.relpath(f, data), idx=i, audio=os.path.relpath(best, data),
                             title=s['title'], has_sheet=bool(s.get('lyrics')), url=s.get('tab4u_url', '')))
    no_sheet = sum(1 for p in plan if not p['has_sheet'])
    print(f"PREP songs to align={len(plan)} (without a tab4u sheet from the app, fetched automatically: {no_sheet})", file=sys.stderr)
    json.dump(plan, open(os.path.join(data, 'plan.json'), 'w'), ensure_ascii=False, indent=1)
    print(json.dumps({'include': [dict(n=p['n']) for p in plan]}))


if __name__ == '__main__':
    main(sys.argv[1])
