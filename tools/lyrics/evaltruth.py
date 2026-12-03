"""Local evaluation: truth events re-timed by sound (each tab4u chord may move -3..+3 beats), then AI engine (export) vs classic harness engine. Run from repo root."""
import json,glob,sys
sys.path.insert(0,'tools/harness')
import numpy as np, engine as E
from common import parse_key
d=json.load(open('tools/lyrics/input/akordim-shirim-2026-12-03-1008.json'))
by={s['title']:s for s in d['songs']}
def app(s):
    out=[None]*len(s['beats'])
    for c in s['chords']:
        if c['c']=='N': continue
        r,q,b=c['c'].split(':')
        for k in range(c['sb'],c['eb']): out[k]=(int(r),q)
    return out
def refine(ev, chroma, nb, W=3, maxlen=8):
    # ev: [(beat, (r,q))] sorted; choose new start p_k in [b-W, b+W], increasing
    K=len(ev); T=[E.template(c) for _,c in ev]
    sc=np.array([[float(chroma[b]@T[k]) if b < len(chroma) else 0 for b in range(nb)] for k in range(K)])
    cs=np.concatenate([np.zeros((K,1)),np.cumsum(sc,1)],1)
    opts=[list(range(max(0,b-W),min(nb-1,b+W)+1)) for b,_ in ev]
    def segval(k,p,q):  # chord k from p to q (exclusive), capped
        q=min(q,p+maxlen,nb); return cs[k,q]-cs[k,p] if q>p else -1e9
    V=[{p:0.0 for p in opts[0]}]; B=[{}]
    for k in range(1,K):
        v={};bk={}
        for p in opts[k]:
            best=None
            for pp,val in V[-1].items():
                if pp>=p: continue
                x=val+segval(k-1,pp,p)
                if best is None or x>best[0]: best=(x,pp)
            if best: v[p]=best[0]; bk[p]=best[1]
        if not v:  # no increasing option: keep prior
            v={p:max(V[-1].values()) for p in opts[k]}; bk={p:max(V[-1],key=V[-1].get) for p in opts[k]}
        V.append(v);B.append(bk)
    last=max(V[-1],key=lambda p:V[-1][p]+segval(K-1,p,p+4))
    ps=[last]
    for k in range(K-1,0,-1): ps.append(B[k][ps[-1]])
    ps=ps[::-1]
    out=[None]*nb
    for k,(p,(b,c)) in enumerate(zip(ps,ev)):
        e=ps[k+1] if k+1<K else p+4
        e=min(e,p+maxlen,nb)
        for x in range(p,e): out[x]=c
    return out
R=[0,0,0,0];N=0;rows=[]
for f in sorted(glob.glob('tools/lyrics/truth/*.json')):
    t=json.load(open(f))
    if t['words_matched'] < 0.35*max(t['words_recognised'],1) or t['beats_labeled']==0: continue
    s=by[t['title']]; a=app(s)
    S=E.Song(s['features'],parse_key(s['key']),s['bpb'],s['downbeatPhase'])
    ev=[(e['beat'],(int(e['code'].split(':')[0]),e['code'].split(':')[1])) for e in t['events']]
    ev.sort(key=lambda x:x[0])
    tr=refine(ev,S.chroma,len(s['beats']))
    ok=m=ft=fa=0
    for b,c in enumerate(tr):
        if c is None or a[b] is None or b>=len(S.chroma): continue
        m+=1; ok+=a[b][0]==c[0]; ft+=S.chroma[b]@E.template(c); fa+=S.chroma[b]@E.template(a[b])
    rows.append((round(ft/m,3),round(fa/m,3),round(ok/m,3),m,t['title'][:22]))
for r in sorted(rows): print(r)
good=[r for r in rows if r[0]>=0.7]
print('all', round(sum(r[2]*r[3] for r in rows)/sum(r[3] for r in rows),3), 'good fit>=.7:', len(good), round(sum(r[2]*r[3] for r in good)/max(1,sum(r[3] for r in good)),3))

print('--- classic engine vs AI on good songs')
tot={'ai':[0,0,0],'cl':[0,0,0]}
FAM = {'MAJ':'M','DOM7':'M','MAJ7':'M','AUG':'M','MIN':'m','MIN7':'m','DIM':'d','HDIM':'d','SUS4':'s','SUS2':'s'}
for f in sorted(glob.glob('tools/lyrics/truth/*.json')):
    t=json.load(open(f))
    if t['words_matched'] < 0.35*max(t['words_recognised'],1) or t['beats_labeled']==0: continue
    s=by[t['title']]; a=app(s)
    S=E.Song(s['features'],parse_key(s['key']),s['bpb'],s['downbeatPhase'])
    ev=sorted([(e['beat'],(int(e['code'].split(':')[0]),e['code'].split(':')[1])) for e in t['events']])
    tr=refine(ev,S.chroma,len(s['beats']))
    ft=np.mean([S.chroma[b]@E.template(c) for b,c in enumerate(tr) if c and b<len(S.chroma)])
    if ft<0.7: continue
    segs=E.run(S); pb=E.per_beat(segs,len(S.chroma))
    cl=[None if (v is None or v[0] is None) else v[0] for v in pb]
    for name,pred in (('ai',a),('cl',cl)):
        for b,c in enumerate(tr):
            if c is None or b>=len(pred) or pred[b] is None: continue
            tot[name][0]+=1; tot[name][1]+=pred[b][0]==c[0]; tot[name][2]+=pred[b][0]==c[0] and FAM[pred[b][1]]==FAM[c[1]]
for k,(n,r,fm) in tot.items(): print(k, n, 'root', round(r/n,3), 'family', round(fm/n,3))

print('--- AI errors by type (good songs)')
from collections import Counter
cnt=Counter(); n=0
for f in sorted(glob.glob('tools/lyrics/truth/*.json')):
    t=json.load(open(f))
    if t['words_matched'] < 0.35*max(t['words_recognised'],1) or t['beats_labeled']==0: continue
    s=by[t['title']]; a=app(s)
    S=E.Song(s['features'],parse_key(s['key']),s['bpb'],s['downbeatPhase'])
    ev=sorted([(e['beat'],(int(e['code'].split(':')[0]),e['code'].split(':')[1])) for e in t['events']])
    tr=refine(ev,S.chroma,len(s['beats']))
    if np.mean([S.chroma[b]@E.template(c) for b,c in enumerate(tr) if c and b<len(S.chroma)])<0.7: continue
    for b,c in enumerate(tr):
        if c is None or a[b] is None: continue
        n+=1
        p=a[b]; iv=(p[0]-c[0])%12; ft,fp=FAM[c[1]],FAM[p[1]]
        if iv==0 and ft==fp: k='ok'
        elif iv==0: k=f'same root {ft}->{fp}'
        elif (iv,ft,fp) in ((9,'M','m'),(3,'m','M')): k='relative maj/min'
        elif (iv,ft,fp) in ((4,'M','m'),(8,'m','M')): k='mediant (C->Em / Am->F)'
        elif iv in (5,7): k=f'4th/5th {ft}->{fp}'
        else: k=f'other iv{iv} {ft}->{fp}'
        cnt[k]+=1
for k,v in cnt.most_common(14): print(f'{v/n:.3f} {k}')

print('--- away from truth chord changes (>=2 beats from a change)')
tot={'ai':[0,0,0],'cl':[0,0,0]}
for f in sorted(glob.glob('tools/lyrics/truth/*.json')):
    t=json.load(open(f))
    if t['words_matched'] < 0.35*max(t['words_recognised'],1) or t['beats_labeled']==0: continue
    s=by[t['title']]; a=app(s)
    S=E.Song(s['features'],parse_key(s['key']),s['bpb'],s['downbeatPhase'])
    ev=sorted([(e['beat'],(int(e['code'].split(':')[0]),e['code'].split(':')[1])) for e in t['events']])
    tr=refine(ev,S.chroma,len(s['beats']))
    if np.mean([S.chroma[b]@E.template(c) for b,c in enumerate(tr) if c and b<len(S.chroma)])<0.7: continue
    segs=E.run(S); pb=E.per_beat(segs,len(S.chroma))
    cl=[None if (v is None or v[0] is None) else v[0] for v in pb]
    for b,c in enumerate(tr):
        if c is None or b<2 or b+2>=len(tr) or any(tr[x]!=c for x in range(b-2,b+3)): continue
        for name,pred in (('ai',a),('cl',cl)):
            if b>=len(pred) or pred[b] is None: continue
            tot[name][0]+=1; tot[name][1]+=pred[b][0]==c[0]; tot[name][2]+=pred[b][0]==c[0] and FAM[pred[b][1]]==FAM[c[1]]
for k,(n,r,fm) in tot.items(): print(k, n, 'root', round(r/n,3), 'family', round(fm/n,3))
