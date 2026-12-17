"""Offline generated acoustic challenges, no mic, external files or demonstration UI."""
import asyncio, json
import numpy as np
from scipy.signal import butter,sosfilt
from .hearing import Speech
from .check_talk import request

def evaluate(x):
    pcm=(np.clip(x,-.995,.995)*32767).astype('<i2')
    buf=pcm.tobytes()
    detector=Speech()
    old=0
    old_at=confirmed_at=None
    for n in range(0,len(buf)-639,640):
        frame=buf[n:n+640]
        level=np.sqrt((np.frombuffer(frame,dtype='<i2').astype('float32')**2).mean())
        old=old+1 if level>=390 else 0
        if old>=2 and old_at is None:old_at=n//32+20
        if detector.feed(frame) and detector.starts() and confirmed_at is None:confirmed_at=n//32+20
    return old_at,confirmed_at

def normalized(x,level):
    return x*level/max(np.sqrt((x*x).mean()),.00001)

async def main():
    rng=np.random.default_rng(9604)
    t=np.arange(48000)/16000
    cases=[]
    for amplitude in [.008,.018,.035,.075]:
        white=rng.normal(size=len(t))
        for name,a in [('hiss',white),('fan',sosfilt(butter(3,350,fs=16000,output='sos'),white)),
                       ('hum',np.sin(2*np.pi*60*t)+.2*np.sin(2*np.pi*120*t)),
                       ('keys',white*np.exp(-100*(t%.26))),
                       ('thump',np.sin(2*np.pi*80*t)*np.exp(-27*(t%.75))),
                       ('wind',white*np.maximum(0,np.sin(2*np.pi*t))**3)]:
            cases.append((name,amplitude,*evaluate(normalized(a,amplitude))))
    print('non-speech',len(cases),'old',sum(a!=None for _,_,a,_ in cases),
          'confirmed',sum(b!=None for _,_,_,b in cases),flush=True)
    for v in cases:
        if v[-1]!=None:print('false',v)
    positives=[]
    for q in ['停。','停一下。','继续往下说。','下雨天适合听什么音乐？','先等一下，我还没说完。']:
        y=np.frombuffer(await request(q),'<i2').astype(float)/32768
        for level,bg in [(.06,0),(.011,.001),(.035,.009),(.02,.006)]:
            speech=np.pad(normalized(y,level),(8000,16000))
            noise=normalized(rng.normal(size=len(speech)),bg)
            old,hit=evaluate(speech+noise)
            positives.append((q,level,bg,None if hit is None else hit-500))
    print('speech',len(positives),'confirmed',sum(v[-1]!=None for v in positives))
    print(json.dumps(positives,ensure_ascii=False))
    assert not any(b!=None for _,_,_,b in cases)
    assert all(v[-1]!=None and v[-1]>=0 for v in positives)
if __name__=='__main__':asyncio.run(main())
