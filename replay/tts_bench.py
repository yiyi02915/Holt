import os,time,json,asyncio,base64,sys,statistics
from pathlib import Path
from voice.rpc import call,one,encode,wav
import numpy as np
from scipy.signal import resample_poly
from audit import edits
from score import norm,export
lines=['今天阳光不错，适合去湖边散散步。','我听着呢。','出门记得带一件薄外套。','可以先坐地铁到公园，再沿着河边慢慢走回去。','带上牛奶、鸡蛋和面包就够了。','下雨天很适合听轻柔的爵士乐。']
async def test(k,hop,text,i):
 start=time.perf_counter();pcm=bytearray();chunks=[]
 async for r in call(k,text=text,voice='中文男',seed=17,hop=hop):
  y=base64.b64decode(r['audio']);chunks.append([round(1000*(time.perf_counter()-start),2),len(y)//2]);pcm.extend(y)
 if i<0:return
 name='base' if k=='tts' else 'hop'+str(hop)
 out=Path('runs/tts');out.mkdir(exist_ok=True)
 wav(out/f'{name}_{i}.wav',pcm)
 acc=0;lag=0.
 for at,sz in chunks:
  lag=max(lag,at-chunks[0][0]-acc/22.05);acc+=sz
 x=np.frombuffer(pcm,'<i2').astype(float)
 a=await one('asr',audio=encode(np.clip(resample_poly(x,320,441),-32768,32767).astype('<i2').tobytes()),language='Chinese',context='')
 y=a['text']
 d=dict(name=name,i=i,text=text,first_ms=chunks[0][0],first_audio_ms=round(chunks[0][1]/22.05,1),starve_ms=round(lag,2),rtf=round(chunks[-1][0]/(len(x)/22.05),3),asr=y,edits=edits(norm(text),norm(y)),chars=len(norm(text)),chunks=chunks)
 print(name,i,d['first_ms'],d['starve_ms'],d['rtf'],y,flush=True)
 return d
async def main():
 for k in ['tts','speed.tts']:await test(k,36,'这是一句热身测试。',-1)
 rows=[]
 for i,txt in enumerate(lines):
  jobs=[('tts',20),('speed.tts',28),('speed.tts',36),('speed.tts',44)]
  for k,hop in jobs[i%4:]+jobs[:i%4]:rows.append(await test(k,hop,txt,i))
  export('runs/tts_bench.csv',rows)
 for name in ['base','hop28','hop36','hop44']:
  sub=[r for r in rows if r['name']==name]
  print(name,len(sub),[statistics.median(r[f] for r in sub) for f in ('first_ms','starve_ms','rtf')],sum(r['edits'] for r in sub))
asyncio.run(main())
