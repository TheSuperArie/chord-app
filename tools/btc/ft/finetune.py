"""Fine-tunes BTC (large vocabulary) on the user's songs with the tab4u truth from labels.json.

Features are computed exactly like the app does (11025 Hz mono -> multi-rate CQT, tools/btc/cqtmr.py),
so the tuned weights fit the app's front end. Cross-validation on held-out songs first (baseline vs
tuned, per epoch), then a final model on all songs with the best epoch count -> btc-ft.npz.

Usage: finetune.py BTC_REPO DATA_DIR LABELS OUT_DIR [--minfit 0.65] [--evalfit 0.7] [--folds 4]
       [--lrs 3e-5,1e-4] [--epochs 12]
"""
import argparse, glob, json, os, re, subprocess, sys, time, unicodedata
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
import cqtmr  # noqa: E402

SR, HOP, T = 11025, 1024, 108
AUDIO = ('.mp3', '.m4a', '.wav', '.ogg', '.opus', '.flac', '.aac', '.webm', '.mp4')
QFAM = ['m', 'M', 'd', 'M', 'm', 'M', 'm', 'm', 'M', 'M', 'd', 'd', 's', 's']  # BTC quality -> family


def norm(s):
    s = re.sub(r'\.(' + '|'.join(e[1:] for e in AUDIO) + r')$', '', s, flags=re.I)
    return re.sub(r'[\W_]+', '', unicodedata.normalize('NFC', s).lower())


def decode(path):
    raw = subprocess.run(['ffmpeg', '-loglevel', 'error', '-i', path, '-ac', '1', '-ar', str(SR), '-f', 'f32le', '-'],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).copy()


def feats_and_times(y):
    """Same chunking as the app: 10 s pieces, frame j of piece c at c*10 + j*HOP/SR."""
    F = cqtmr.features(y)
    times, s, step = [], 0, 110250
    while len(y) > s + step:
        times += [s / SR + j * HOP / SR for j in range(1 + step // HOP)]
        s += step
    times += [s / SR + j * HOP / SR for j in range(1 + (len(y) - s) // HOP)]
    times = np.array(times[:len(F)])
    return F.astype(np.float32), times


def frame_labels(times, beats, labels):
    b = np.searchsorted(np.array(beats), times, side='right') - 1
    lab = np.full(len(times), -1, np.int64)
    w = np.zeros(len(times), np.float32)
    for i, bi in enumerate(b):
        if 0 <= bi < len(labels) and labels[bi] >= 0:
            lab[i] = labels[bi]
            edge = (bi > 0 and labels[bi - 1] != labels[bi]) or (bi + 1 < len(labels) and labels[bi + 1] != labels[bi])
            w[i] = 0.5 if edge else 1.0
    return lab, w


def load_songs(data, labels_path, minfit):
    files = [f for f in glob.glob(os.path.join(data, '**', '*'), recursive=True) if f.lower().endswith(AUDIO)]
    byname = {norm(os.path.basename(f)): f for f in files}
    songs, used = [], set()
    for s in sorted(json.load(open(labels_path)), key=lambda s: -s['fit']):
        if s['fit'] < minfit:
            continue
        a = byname.get(norm(s['file'])) or byname.get(norm(s['title']))
        if not a or a in used:
            continue
        used.add(a)
        t0 = time.time()
        cache = a + '.cqt.npz'
        if os.path.exists(cache):
            z = np.load(cache); F, tm = z['F'], z['t']
        else:
            F, tm = feats_and_times(decode(a)); np.savez(cache, F=F, t=tm)
        lab, w = frame_labels(tm, s['beats'], s['labels'])
        songs.append(dict(title=s['title'], fit=s['fit'], F=F, t=tm, lab=lab, w=w, beats=np.array(s['beats']), blab=s['labels']))
        print(f"  {s['fit']:.2f} {len(F):5d} frames {int((lab >= 0).sum()):5d} labelled  {time.time() - t0:4.1f}s  {s['title']}", flush=True)
    return songs


def build_model(repo, torch):
    sys.path.insert(0, repo)
    if not hasattr(np, 'float'):
        np.float = float  # the BTC repo uses the old alias
    import yaml
    from btc_model import BTC_model
    cfg = yaml.safe_load(open(os.path.join(repo, 'run_config.yaml')))
    cfg['model']['num_chords'] = 170
    ck = torch.load(os.path.join(repo, 'test', 'btc_model_large_voca.pt'), map_location='cpu', weights_only=False)
    m = BTC_model(config=cfg['model'])
    m.load_state_dict(ck['model'])
    return m, float(ck['mean']), float(ck['std'])


def logits_of(m, x, torch):
    h, _ = m.self_attn_layers(x)
    return m.output_layer.output_projection(h)


def predict(m, F, mean, std, torch):
    m.eval()
    f = (F - mean) / std
    n = len(f); pad = (-n) % T
    f = np.pad(f, ((0, pad), (0, 0)))
    with torch.no_grad():
        x = torch.tensor(f).view(-1, T, 144)
        lg = logits_of(m, x, torch).reshape(-1, 170)[:n]
        return torch.softmax(lg, -1).numpy()


def beat_eval(P, s):
    """Per beat: probabilities summed over its frames, collapsed to (root, family); vs the truth."""
    root = fam = n = 0
    b = np.searchsorted(s['beats'], s['t'], side='right') - 1
    for bi, lab in enumerate(s['blab']):
        if lab < 0:
            continue
        idx = np.nonzero(b == bi)[0]
        if len(idx) == 0:
            continue
        p = P[idx].sum(0)[:168].reshape(12, 14)
        acc = {}
        for r in range(12):
            for q in range(14):
                k = (r, QFAM[q]); acc[k] = acc.get(k, 0) + p[r, q]
        (pr, pf) = max(acc, key=acc.get)
        tr, tf = lab // 14, QFAM[lab % 14]
        n += 1; root += pr == tr; fam += pr == tr and pf == tf
    return root, fam, n


def evaluate(m, songs, mean, std, torch):
    R = Fm = N = 0
    for s in songs:
        r, f, n = beat_eval(predict(m, s['F'], mean, std, torch), s)
        R += r; Fm += f; N += n
    return R / max(N, 1), Fm / max(N, 1), N


def windows(songs, rng, per_epoch):
    out = []
    for _ in range(per_epoch):
        s = songs[rng.integers(len(songs))]
        n = len(s['F'])
        st = rng.integers(0, max(1, n - T))
        out.append((s, st))
    return out


def batch(items, mean, std, rng, torch, aug=True):
    X = np.zeros((len(items), T, 144), np.float32); Y = np.full((len(items), T), -1, np.int64); W = np.zeros((len(items), T), np.float32)
    floor = (np.log(1e-6) - mean) / std
    for i, (s, st) in enumerate(items):
        f = (s['F'][st:st + T] - mean) / std; y = s['lab'][st:st + T].copy(); w = s['w'][st:st + T]
        k = int(rng.integers(-5, 7)) if aug else 0
        if k:
            sh = 2 * k
            g = np.full_like(f, floor)
            if sh > 0: g[:, sh:] = f[:, :-sh]
            else: g[:, :sh] = f[:, -sh:]
            f = g
            ok = y >= 0
            y[ok] = ((y[ok] // 14 + k) % 12) * 14 + y[ok] % 14
        X[i, :len(f)] = f; Y[i, :len(y)] = y; W[i, :len(w)] = w
    return torch.tensor(X), torch.tensor(Y), torch.tensor(W)


def train(m, songs, mean, std, lr, epochs, torch, rng, evalset=None, log=''):
    opt = torch.optim.Adam(m.parameters(), lr=lr)
    total = sum(len(s['F']) for s in songs)
    per_epoch = max(64, 2 * total // T)
    hist = []
    for ep in range(1, epochs + 1):
        m.train(); t0 = time.time(); L = 0.0
        items = windows(songs, rng, per_epoch)
        for i in range(0, len(items), 16):
            X, Y, W = batch(items[i:i + 16], mean, std, rng, torch)
            lg = logits_of(m, X, torch)
            ce = torch.nn.functional.cross_entropy(lg.reshape(-1, 170), Y.reshape(-1).clamp(min=0), reduction='none')
            mask = (Y.reshape(-1) >= 0).float() * W.reshape(-1)
            loss = (ce * mask).sum() / mask.sum().clamp(min=1)
            opt.zero_grad(); loss.backward(); opt.step(); L += float(loss)
        line = f"{log} lr {lr:g} epoch {ep:2d} loss {L / max(1, len(items) // 16):.3f} ({time.time() - t0:.0f}s)"
        if evalset is not None:
            r, f, n = evaluate(m, evalset, mean, std, torch)
            hist.append((r, f)); line += f" | held-out root {r:.3f} family {f:.3f} ({n} beats)"
        print(line, flush=True)
    return hist


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('repo'); ap.add_argument('data'); ap.add_argument('labels'); ap.add_argument('out')
    ap.add_argument('--minfit', type=float, default=0.65); ap.add_argument('--evalfit', type=float, default=0.7)
    ap.add_argument('--folds', type=int, default=4); ap.add_argument('--lrs', default='3e-5,1e-4')
    ap.add_argument('--epochs', type=int, default=12)
    a = ap.parse_args()
    import torch
    torch.set_num_threads(os.cpu_count() or 4)
    os.makedirs(a.out, exist_ok=True)
    print('loading songs', flush=True)
    songs = load_songs(a.data, a.labels, a.minfit)
    print(f'{len(songs)} songs', flush=True)
    # the torch model must give what the app's port gives (numpy reference of the Kotlin code)
    import btcnp
    m0, mean0, std0 = build_model(a.repo, torch)
    P = predict(m0, songs[0]['F'][:1000], mean0, std0, torch)
    L = btcnp.BTC(os.path.join(a.repo, 'test', 'btc_model_large_voca.pt')).logits(songs[0]['F'][:1000])
    print('CHECK torch vs app port: argmax agree', float((P.argmax(1) == L.argmax(1)).mean()), flush=True)
    rng = np.random.default_rng(0)
    order = rng.permutation(len(songs))
    folds = [[songs[i] for i in order[k::a.folds]] for k in range(a.folds)]
    report = {}
    base = []
    for k in range(a.folds):
        ev = [s for s in folds[k] if s['fit'] >= a.evalfit]
        m, mean, std = build_model(a.repo, torch)
        base.append(evaluate(m, ev, mean, std, torch))
        print(f'fold {k}: baseline held-out root {base[-1][0]:.3f} family {base[-1][1]:.3f} ({base[-1][2]} beats)', flush=True)
    bw = sum(b[2] for b in base)
    report['baseline'] = dict(root=sum(b[0] * b[2] for b in base) / bw, family=sum(b[1] * b[2] for b in base) / bw, beats=bw)
    print('BASELINE', report['baseline'], flush=True)
    best = None
    for lr in [float(x) for x in a.lrs.split(',')]:
        curves = []
        for k in range(a.folds):
            tr = [s for j in range(a.folds) if j != k for s in folds[j]]
            ev = [s for s in folds[k] if s['fit'] >= a.evalfit]
            torch.manual_seed(k)
            m, mean, std = build_model(a.repo, torch)
            curves.append((train(m, tr, mean, std, lr, a.epochs, torch, np.random.default_rng(k), ev, f'fold {k}'), base[k][2]))
        for ep in range(a.epochs):
            w = sum(c[1] for c in curves)
            r = sum(c[0][ep][0] * c[1] for c in curves) / w; f = sum(c[0][ep][1] * c[1] for c in curves) / w
            print(f'CV lr {lr:g} epoch {ep + 1:2d}: held-out root {r:.3f} family {f:.3f}', flush=True)
            report.setdefault('cv', []).append(dict(lr=lr, epoch=ep + 1, root=r, family=f))
            if best is None or f > best[0]:
                best = (f, r, lr, ep + 1)
    report['best'] = dict(family=best[0], root=best[1], lr=best[2], epochs=best[3])
    print('BEST', report['best'], 'vs BASELINE', report['baseline'], flush=True)
    # final model on every song
    torch.manual_seed(0)
    m, mean, std = build_model(a.repo, torch)
    train(m, songs, mean, std, best[2], best[3], torch, np.random.default_rng(0), None, 'final')
    sd = {k: v.detach().numpy() for k, v in m.state_dict().items()}
    np.savez(os.path.join(a.out, 'btc-ft.npz'), mean=mean, std=std, **sd)
    json.dump(report, open(os.path.join(a.out, 'report.json'), 'w'), indent=1)


if __name__ == '__main__':
    main()
