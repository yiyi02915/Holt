"""Acoustic fidelity check on a prespecified subset. No transcript prompt."""
import asyncio, json, wave,hashlib,sys,time
from pathlib import Path
import numpy as np
from scipy.signal import resample_poly
from voice.rpc import encode,one
from score import read,norm,export
from collect import save
def edits(a,b):
 r=list(range(len(b)+1))
 for i,x in enumerate(a):
  p=r;r=[i+1]
  for j,y in enumerate(b):r.append(min(1+r[j],1+p[j+1],(x!=y)+p[j]))
 return r[-1]
async def audit():
 data=read('data/tasks.json');out=[];path=Path('runs/audit');path.mkdir(exist_ok=True)
 # rotate across the 4 non-control types, before reading outcomes
 for topic in range(4,20):
  kind=1+topic%4
  t=data[topic*5+((kind-topic%5)%5)];i=t['id'];tr=Path('data/traces')/(i+'.json')
  while not tr.is_file():await asyncio.sleep(2)
  d=read(tr);idx=t['target']-2
  if len(d['lines'])<t['target']:
   print(i,'cannot place cut');continue
  start=0 if idx==0 else d['ends'][idx-1];end=d['ends'][idx]
  dest=path/(i+'.json')
  if not dest.exists():
   with wave.open(str(tr.with_suffix('.wav')),'rb') as w:
    w.setpos(start);pcm=w.readframes(end-start)
   x=np.frombuffer(pcm,'<i2').astype(float)
   y=np.clip(resample_poly(x,320,441),-32768,32767).astype('<i2').tobytes()
   r=await one('asr',language='Chinese',context='',audio=encode(y))
   a=norm(d['lines'][idx]);b=norm(r['text'])
   save(dest,dict(id=i,split=t['split'],scenario=t['scenario'],start=start,end=end,ref=d['lines'][idx],recognized=r['text'],nchars=len(a),edits=edits(a,b),exact=int(a==b)))
  out.append(read(dest));print(i,out[-1]['edits'],out[-1]['nchars'],flush=True)
 export('runs/asr_audit.csv',out)
 print('ASR audit',len(out),sum(r['exact'] for r in out),sum(r['edits'] for r in out),sum(r['nchars'] for r in out))
if __name__=='__main__':asyncio.run(audit())
