"""Check 15 frozen spoken commands through Holt ADPCM,VAD,preview and fallback ASR."""
import asyncio,audioop,json,struct,time,wave,copy
from pathlib import Path
from voice.talk import TalkSession,intent
from voice.transport import unpack_mic
from voice.hearing import model
from collect import save
from score import read,export
class Probe(TalkSession):
 async def answer(self,text,met=None):
  self.text=text;self.met={k:v for k,v in (met or {}).items() if k!='origin'}
  self.forget_preview()
async def main():
 model();rows=[]
 for f in sorted(Path('runs/asr_probe').glob('*.json'))[15:]:
  d=read(f);events=[]; d.update(expected=d['label'],text=d['plain'],actual=d['plain_intent'])
  async def write(evt):events.append(evt)
  s=Probe('C',write,streaming=True);s.text='';s.met={}
  if d['expected']=='pause':
   t=s.a.begin('audio active');s.a.push_pcm(t,bytes(22050*12));s.a.report(t,22050)
  else:
   # Real continuation requests follow an interrupted assistant reply.
   s.awaiting_resume=True
  with wave.open(str(f.with_suffix('.wav')),'rb') as w:pcm=w.readframes(w.getnframes())
  pcm=bytes(640*8)+pcm+bytes(640*55)
  pred=(0,0);base=time.monotonic()
  for j in range(0,len(pcm)-639,640):
   await asyncio.sleep(max(0,base+(j+640)/32000-time.monotonic()))
   enc,new=audioop.lin2adpcm(pcm[j:j+640],2,pred)
   await s.mic(unpack_mic(struct.pack('<hB',*pred)+enc));pred=new
  if s.decision:await asyncio.wait_for(s.decision,10)
  await s.close()
  r=dict(id=d['id'],reference=d['reference'],expected=d['expected'],direct=d['text'],direct_intent=d['actual'],text=s.text,detected=any(x['type']=='vad' and x['active'] for x in events),actual=intent(s.text) if s.text else 'miss',**s.met)
  rows.append(r);print(r['id'],r['reference'],r['text'],r['actual'],flush=True)
 save(Path('runs/negative.json'),rows)
 export('runs/negative.csv',[{k:r.get(k) for k in rows[0]} for r in rows])
if __name__=='__main__':asyncio.run(main())
