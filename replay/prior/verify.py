"""Recompute all runs in memory from snapshots. No socket calls or writes to traces."""
import os
os.environ['HOLT_OFFLINE_REPLAY']='1'
import asyncio,json,wave,hashlib,collections
from pathlib import Path
from score import read
import native
async def verify():
 clips={read(f)['reference']:read(f) for f in Path('data/clips').glob('*.json')}
 for q in read('runs/commands.json'):
  x=clips[q['reference']];x['text']=q['text']
  if not q['detected']:x['detector_ms']=None
 gold={k:{**v,'text':k,'detector_ms':0} for k,v in clips.items()}
 counter=collections.Counter()
 for t in native.tasks:
  i=t['id'];f=Path('data/traces')/(i+'.json');d=read(f)
  with wave.open(str(f.with_suffix('.wav')),'rb') as w:
   assert w.getframerate()==22050 and w.getnframes()==d['ends'][-1]
   pcm=w.readframes(w.getnframes())
  assert hashlib.sha256(pcm).hexdigest()==d['pcm_sha256']
  for mode in ('A','B','C0','E','C','oracle'):
   r=await native.run(t,d,mode if mode!='oracle' else 'C',gold if mode=='oracle' else clips,pcm)
   assert r==read(f'runs/native/{i}-{mode}.json'),(i,mode)
   counter[t['split']]+=1
 print('All 100 PCM digests matched. Offline state replays matched:',dict(counter))
 assert sum(counter.values())==600
if __name__=='__main__':asyncio.run(verify())
