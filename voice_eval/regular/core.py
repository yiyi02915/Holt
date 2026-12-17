import asyncio, json, os, wave, math, time, sys, traceback, random
from pathlib import Path
import numpy as np
def writej(f, x):
 f=Path(f);tmp=f.with_suffix('.tmp'); tmp.write_text(json.dumps(x,ensure_ascii=False));tmp.replace(f)
def wav(f,v,sr):
 with wave.open(str(f),'wb') as w:
  w.setparams((1,2,sr,0,'NONE','NONE'));w.writeframes(v)
def inp(f):
 with wave.open(f,'rb') as w:
  assert w.getframerate()==16000 and w.getnchannels()==1
  v=w.readframes(w.getnframes())
  return v+b'\0'*(-len(v)%640)
def active(a):
 return math.sqrt(np.mean(a.astype(float)**2))>=240
def edges(v,fs=16000):
 w=fs//50
 a=np.frombuffer(v,'<i2'); n=len(a)//w
 ix=np.where(np.sqrt(np.mean(a[:n*w].reshape(-1,w).astype(float)**2,axis=1))>=240)[0]
 if not len(ix):return 0,n
 return int(ix[0]),int(ix[-1]+1)
tasks=json.load(open('plan.json'))

