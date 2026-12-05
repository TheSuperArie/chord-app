import json,glob
R=''  # run from repo root
d=json.load(open(R+'tools/lyrics/input/akordim-shirim-2026-12-03-1008.json'))
L={s['title']:s for s in json.load(open(R+'tools/btc/ft/labels.json'))}
Q={0:'MIN',1:'MAJ',2:'DIM',3:'AUG',6:'MIN7',8:'MAJ7',9:'DOM7',11:'HDIM',12:'SUS2',13:'SUS4'}
out=[]
for s in d['songs']:
    lab=L.get(s['title'])
    tab=None
    if lab and len(lab['labels'])==len(s['beats']):
        full=[None if x<0 else f"{x//14}:{Q[x%14]}:-1" for x in lab['labels']]
        tab=[[i,c] for i,c in enumerate(full) if i==0 or c!=full[i-1]]
    out.append(dict(t=s['title'],f=s['file'],k=s['key'],bpm=round(s['bpm'],1),bpb=s['bpb'],dp=s['downbeatPhase'],
      dur=round(s['duration'],2),eng=s['eng'],bt=[round(b,3) for b in s['beats']],
      seg=[[c['sb'],c['eb'],c['c'],c['d']] for c in s['chords']],tab=tab,fit=lab and lab['fit']))
json.dump(out,open('songs.json','w'),ensure_ascii=False,separators=(',',':'))
print(len(out),sum(1 for o in out if o['tab']))
