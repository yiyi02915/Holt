"""Synthetic, no microphone. Front end simulation and actual Silero on 20 ms PCM."""
from pathlib import Path
import numpy as np,json,wave
from scipy.signal import butter,sosfilt
from voice.hearing import Speech
from voice.check_noise import normalized
from collect import save
def pcm_file(f):
 with wave.open(str(f.with_suffix('.wav')),'rb') as w:return np.frombuffer(w.readframes(w.getnframes()),'<i2').astype(float)/32768
class Trigger:
 def __init__(self):
  self.floor=.003;self.h=self.w=0;self.loud=0
 def push(self,x):
  v=np.sqrt((x*x).mean());cross=np.count_nonzero(np.diff(np.r_[False,x<0]))
  hard=min(.065,max(.021,self.floor*4.2));soft=min(.044,max(.0115,self.floor*2.75))
  plausible=0<cross<len(x)*.43 and max(abs(x))<10*v
  if v<hard:self.floor+=(.013 if v>self.floor else .09)*(v-self.floor)
  self.h=self.h+1 if plausible and v>=hard else 0
  self.w=self.w+1 if plausible and v>=soft else 0
  self.loud=self.loud+1 if v*32768>=390 else 0
  return self.loud>=2,self.h>=2 or self.w>=5
def evaluate(signal,start=None):
 x=(np.clip(signal,-.995,.995)*32767).astype('<i2')
 det=Speech();gate=Trigger();out=dict(energy=None,local=None,silero=None)
 for j in range(0,len(x)-319,320):
  y=x[j:j+320]
  energy,local=gate.push(y.astype(float)/32768.)
  active=det.feed(y.tobytes()) and det.starts()
  for col,ok in zip(out,(energy,local,active)):
   if ok and out[col] is None:out[col]=int(j/16+20-(start or 0))
 return out
def main():
 rng=np.random.default_rng(9604)
 t=np.arange(48000)/16000;data=[]
 for level in [.005,.008,.018,.035,.055,.075]:
  white=rng.normal(size=len(t))
  for name,a in [('hiss',white),('fan',sosfilt(butter(3,350,fs=16000,output='sos'),white)),('hum',np.sin(2*np.pi*60*t)+.2*np.sin(2*np.pi*120*t)),('keys',white*np.exp(-100*(t%.26))),('thump',np.sin(2*np.pi*80*t)*np.exp(-27*(t%.75))),('wind',white*np.maximum(0,np.sin(2*np.pi*t))**3)]:
   data.append(dict(kind='noise',name=name,level=level,**evaluate(normalized(a,level))))
 for f in sorted(Path('data/clips').glob('*.json'))[:15]:
  meta=json.loads(f.read_text());s=pcm_file(f)
  delay=500+(meta['onset_ms']-320)
  for level,noise in [(.06,0),(.011,.001),(.035,.009),(.02,.006)]:
   signal=np.pad(normalized(s,level),(8000,16000));signal+=normalized(rng.normal(size=len(signal)),noise)
   data.append(dict(kind='speech',name=meta['reference'],level=level,noise=noise,**evaluate(signal,delay)))
 assert len(data)==96
 save(Path('runs/acoustics.json'),data)
 for kind in ('noise','speech'):
  group=[d for d in data if d['kind']==kind]
  print(kind,len(group))
  for c in ('energy','local','silero'):
   times=[r[c] for r in group if r[c] is not None]
   print(c,len(times),sum(t<0 for t in times),np.percentile(times,[50,95]) if times else '')
if __name__=='__main__':main()
