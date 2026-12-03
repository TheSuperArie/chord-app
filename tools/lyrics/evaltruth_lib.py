"""Re-timing of tab4u truth events by sound (shared by evaltruth and the BTC fine-tune labels)."""
import numpy as np
import engine as E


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
