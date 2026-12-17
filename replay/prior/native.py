"""Matched replay. PCM sentence boundaries and ASR commands are frozen per task.
No requests to an internet service or a live user's session."""
import asyncio,json,sys,time,hashlib,wave,random,os
from pathlib import Path
from voice.talk import Conversation,Sentence,key,intent,confirm_pause
from voice.playback import Playback
import voice.talk as talk
from collect import save
ROOT=Path('data')
OUT=Path('runs/native');OUT.mkdir(parents=True,exist_ok=True)
CACHE=ROOT/'continuations';CACHE.mkdir(exist_ok=True)
tasks=json.loads((ROOT/'tasks.json').read_text())
# Byte-identical follow-up requests share an inference, including A and C0 if their histories match.
orig_call,orig_one=talk.call,talk.one
def cache_file(a,kw):
 k=hashlib.sha256(json.dumps([a,kw],ensure_ascii=False,sort_keys=True).encode()).hexdigest()
 return CACHE/(k+'.json')
async def cached_call(k,**kw):
 p=cache_file(k,kw)
 if p.exists():
  for item in json.loads(p.read_text()):yield item
 else:
  if os.environ.get("HOLT_OFFLINE_REPLAY"):raise RuntimeError('missing cached request '+p.name)
  acc=[]
  async for item in orig_call(k,**kw):
   acc.append({n:item[n] for n in ('tokens','text','done','generated') if n in item})
   yield item
  save(p,acc)
async def cached_one(k,**kw):
 p=cache_file(k,kw)
 if not p.exists():
  if os.environ.get("HOLT_OFFLINE_REPLAY"):raise RuntimeError('missing cached request '+p.name)
  save(p,await orig_one(k,**kw))
 return json.loads(p.read_text())
talk.call,talk.one=cached_call,cached_one

def span(lines,ends,hit,frac):
 if hit is None or len(lines)<hit:return None
 k=hit-1
 return ends[k-1]+round((ends[k]-ends[k-1])*frac)
def ledger(lines,ends,pos,pcm):
 a=Playback();t=a.begin('replay');prev=0
 for line,end in zip(lines,ends):
  assert a.push_pcm(t,pcm[prev*2:end*2])
  assert a.close_unit(t,line);prev=end
 a.finish_sending(t);assert a.report(t,pos)
 assert a.overlap(t,pos) and a.decide(t,'pause')
 return a
def cut(c,mode,lines,ends,pos,pcm,stall=0):
 a=ledger(lines,ends,pos,pcm)
 if mode=='B':
  # Reject just this partial assistant answer. Keep prior history, including user input.
  c.rows=[];c.advanced=0
 elif mode in ('A','C0'):
  c.advance(len(lines));c.rows=[];c.advanced=0
 else:
  if mode=='E':
   elapsed=pos/22050+stall/1000
   lengths=[len(s.strip()) for s in lines]
   n=sum(.22*sum(lengths[:k+1])<=elapsed for k in range(len(lines)))
  else:
   n=sum(u.end<=a.boundary for u in a.units)
  c.advance(n);c.interrupted()
 return a.boundary
async def ask(c,q):
 r,_=await c.plan(intent(q),q)
 if hasattr(r,'tail'):await r.tail
 return [s.text for s in r]
async def run(t,d,mode,clips,pcm):
 lines=d['lines'];ends=d['ends'];target=t['target']
 pos=span(lines,ends,target,t['fraction'])
 info=dict(id=t['id'],mode=mode,scenario=t['scenario'],split=t['split'],position=pos,
  checkpoint=None,recall=[],reply=[],aside=[],second=None,played=lines,stopped=False)
 if pos is None:return info
 c=Conversation(streaming=True);c.origin=t['prompt'];c.last_user=t['prompt'];c.history.append(('用户',t['prompt']))
 c.rows=[Sentence(s) for s in lines]
 pause,recal,cont=[clips[s] for s in t['commands']]
 info['asr']=[e['text'] for e in (pause,recal,cont)]
 info['detected']=pause['detector_ms'] is not None
 stops=mode!='A' and info['detected']
 # The local freeze has the same timestamp for every barge-in mode.
 info['stopped']=stops
 info['ack']=stops and confirm_pause(pause['text'])
 info['pause_action']=stops and intent(pause['text'])=='pause'
 actual=mode if stops else 'A'
 cut(c,actual,lines,ends,pos,pcm)
 info['played']=[s for s,end in zip(lines,ends) if end<=pos] if stops else lines[:]
 info['checkpoint']=c.checkpoint()[1]
 if stops and intent(pause['text'])=='chat':
  info['unexpected']=await ask(c,pause['text']);c.advance(len(c.rows))
 if t['aside']:
  info['aside']=await ask(c,clips[t['aside']]['text'])
  c.advance(len(c.rows))
 info['recall']=await ask(c,recal['text']);c.advance(len(c.rows))
 info['reply']=await ask(c,cont['text'])
 if t['secondary']:
  suffix=lines[target-1:]
  if len(suffix)>=2 and info['reply']==suffix and stops:
   # Only a correct first recovery can proceed to a second interruption.
   offset=ends[target-2];newends=[e-offset for e in ends[target-1:]]
   point=span(suffix,newends,2,.5)
   cut(c,mode,suffix,newends,point,pcm[2*offset:])
   again=await ask(c,recal['text']);c.advance(len(c.rows))
   nxt=await ask(c,cont['text'])
   info['second']=dict(position=point,recall=again,reply=nxt)
 return info
async def main():
 while not (ROOT/'clips/19.json').exists():await asyncio.sleep(.5)
 clips={x['reference']:x for f in (ROOT/'clips').glob('*.json') for x in [json.loads(f.read_text())]}
 for s in json.loads(Path('runs/commands.json').read_text()):
  item=clips[s['reference']]
  item['text']=s['text']
  if not s['detected']:item['detector_ms']=None
 gold={k:{**v,'text':k,'detector_ms':0} for k,v in clips.items()}
 for t in tasks:
  i=t['id'];f=ROOT/'traces'/(i+'.json')
  while not f.exists():await asyncio.sleep(.45)
  d=json.loads(f.read_text())
  with wave.open(str(f.with_suffix('.wav')),'rb') as w:
   assert w.getframerate()==22050 and w.getnframes()==d['ends'][-1]
   pcm=w.readframes(w.getnframes())
  assert hashlib.sha256(pcm).hexdigest()==d['pcm_sha256']
  modes=['A','B','C0','E','C'];random.Random(951+int(i)).shuffle(modes)
  for mode in modes:
   dest=OUT/(i+'-'+mode+'.json')
   if dest.exists():continue
   r=await run(t,d,mode,clips,pcm)
   save(dest,r)
  oracle=OUT/(i+'-oracle.json')
  if not oracle.exists():save(oracle,await run(t,d,'C',gold,pcm))
  print('native',i,t['scenario'],flush=True)
if __name__=='__main__':asyncio.run(main())
