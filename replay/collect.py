import asyncio,json,hashlib,time,sys
from pathlib import Path
from voice.talk import Conversation
from voice.rpc import synth,one,encode,wav
from voice.check_talk import request
from voice.hearing import Speech
from voice.talk import intent
import numpy as np
root=Path('data')
for name in ['responses','clips','traces']: (root/name).mkdir(exist_ok=True)
tasks=json.loads((root/'tasks.json').read_text())
def save(f,d):
 temp=f.with_suffix('.partial')
 temp.write_text(json.dumps(d,ensure_ascii=False))
 temp.replace(f)
async def inputs():
 clips=list(dict.fromkeys([q for t in tasks for q in t['commands']]+[t['aside'] for t in tasks if t['aside']]+['你是谁？可以介绍一下自己吗？','下雨天适合听什么音乐？','我先停下，等你继续。','你给我从一数到十。']))
 for i,q in enumerate(clips):
  out=root/'clips'/f'{i:02d}.json'
  if out.exists():continue
  pcm=await request(q)
  wav(out.with_suffix('.wav'),pcm,16000)
  p=Speech();stamp=None;offset=None
  padded=bytes(640*16)+pcm+bytes(640*30)
  for n in range(0,len(padded)-639,640):
   frame=padded[n:n+640]
   if offset is None and (np.frombuffer(frame,'<i2').astype(float)**2).mean()>240**2:offset=n//32
   if p.feed(frame) and p.starts() and stamp is None:stamp=n//32+20
  r=await one('asr',audio=encode(pcm),language='Chinese',context='')
  save(out,dict(id=i,reference=q,text=r['text'],expected=intent(q),actual=intent(r['text']),asr_compute_ms=r['compute_ms'],onset_ms=offset,confirm_ms=stamp,detector_ms=stamp-offset if stamp and offset else None))
  print('input',i,q,r['text'],flush=True)
async def generate():
 for task in tasks:
  i=task['id'];f=root/'responses'/(i+'.json')
  if f.exists():continue
  c=Conversation(True)
  start=time.monotonic()
  rows,tokens=await c.plan('chat',task['prompt'])
  first=time.monotonic()
  if hasattr(rows,'tail'):await rows.tail
  save(f,dict(id=i,lines=[r.text for r in rows],first_sentence_ms=round((first-start)*1000,2),full_ms=round((time.monotonic()-start)*1000,2)))
  print('generated',i,len(rows),flush=True)
async def audio():
 import wave
 for task in tasks:
  i=task['id'];f=root/'traces'/(i+'.json')
  if f.exists():continue
  src=root/'responses'/(i+'.json')
  while not src.exists():await asyncio.sleep(.5)
  q=json.loads(src.read_text()); ends=[];lat=[];pcm=bytearray()
  for line in q['lines']:
   start=time.monotonic();first=None
   async for chunk in synth(line,'中文男',17):
    if first is None:first=round((time.monotonic()-start)*1000,2)
    pcm.extend(chunk)
   assert first and len(pcm)//2>(ends[-1] if ends else 0)
   ends.append(len(pcm)//2);lat.append(first)
  wav(f.with_suffix('.wav'),pcm)
  save(f,dict(**q,ends=ends,first_chunk_ms=lat,pcm_sha256=hashlib.sha256(pcm).hexdigest()))
  print('PCM',i,ends,flush=True)
async def main():
 meta={k:await one(k,meta=True) for k in ('asr','tts','llm27')}
 save(root/'models.json',meta)
 await asyncio.gather(generate(),acoustic())
async def acoustic():
 await inputs()
 await audio()
if __name__=='__main__':asyncio.run(main())
