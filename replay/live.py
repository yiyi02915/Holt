"""Timed on-host WebSocket with a PCM sink. No browser or user's microphone."""
import asyncio,json,websockets,audioop,struct,time,sys,traceback
from pathlib import Path
from voice.talk import TalkSession,key
from voice.transport import pack,unpack_mic
from voice.check_talk import unpack
from acoustic import Trigger,pcm_file
from collect import save
from score import read,export,stats
from voice.hearing import model
import numpy as np,wave
root=Path('runs/loop');root.mkdir(exist_ok=True)
def now():return time.perf_counter()*1000
async def server(ws):
 prefix=b''
 async def send(d):
  nonlocal prefix
  if type(d)==dict:
   if d['type']=='start':prefix=b''
   await ws.send(json.dumps(d,ensure_ascii=False))
  else:
   packet=await asyncio.to_thread(pack,d,prefix);prefix=d[-882:]
   await ws.send(packet)
 s=TalkSession('C',send,streaming=True);s.packet_bytes=26460
 try:
  async for m in ws:
   if type(m)==bytes:await s.mic(unpack_mic(m))
   else:
    x=json.loads(m)
    if x['type']=='ack':await s.ack(x['turn'],x['samples'])
    if x['type']=='onset':await s.candidate(x['turn'],x['samples'])
 finally:await s.close()
async def trial(idx,port,clips):
 meta=read('data/tasks.json')[idx]
 questions=['下雨天适合听什么音乐？']+meta['commands']
 events=[];start=now()
 turn=pos=0;buf=bytearray();frozen=False;rendering=False;done=False
 stall={};seq=0;pred=(0,0)
 def note(kind,**kw):events.append(dict(type=kind,turn=turn,at=round(now()-start,2),pos=pos,**kw))
 def query(k,t=None):return [e for e in events if e['type']==k and (t is None or e['turn']==t)]
 async with websockets.connect(f'ws://127.0.0.1:{port}',compression=None) as sk:
  async def listen():
   nonlocal turn,pos,frozen,rendering,done
   async for m in sk:
    if isinstance(m,bytes):
     audio=unpack(m)
     if not query('packet',turn):note('packet')
     buf.extend(audio);continue
    d=json.loads(m);name=d['type']
    if name=='start':turn=d['turn'];pos=0;buf.clear();frozen=rendering=done=False
    if name=='dismiss':frozen=False
    if name in ('hold','stop'):frozen=True
    if name=='stop':buf.clear()
    if name in ('eos','complete'):done=True
    events.append(dict(**d,pos=pos,at=round(now()-start,2)))
  async def sink():
   nonlocal pos,rendering
   tick=now()
   while True:
    if not frozen and turn:
     if buf:
      if not rendering:note('play');rendering=True
      n=min(len(buf),882);pos+=n//2;del buf[:n]
      await sk.send(json.dumps(dict(type='ack',turn=turn,samples=pos)))
     elif rendering and not done:stall[turn]=stall.get(turn,0)+20
    tick+=20;await asyncio.sleep(max(0,(tick-now())/1000))
  async def wait(test,desc,deadline=38):
   begin=now()
   while not test():
    if now()-begin>deadline*1000 or query('error'):raise RuntimeError('waiting '+desc)
    if recv.done():recv.result();raise RuntimeError('socket closed')
    if play.done():play.result()
    await asyncio.sleep(.01)
  async def say(q,overlap=False):
   nonlocal pred,frozen
   f=clips[q]
   with wave.open(str(f.with_suffix('.wav')),'rb') as w:pcm=w.readframes(w.getnframes())
   pcm=bytes(640*8)+pcm+bytes(640*52)
   starts=[];gate=Trigger();on=False
   for n in range(0,len(pcm)-639,640):
    x=np.frombuffer(pcm[n:n+640],'<i2').astype(float)
    if (x*x).mean()>240**2:starts.append(n/32)
   t0=now()
   note('input',q=q,begin=round(t0-start+starts[0],2),end=round(t0-start+starts[-1]+20,2))
   for n in range(0,len(pcm)-639,640):
    await asyncio.sleep(max(0,(t0+n/32+20-now())/1000))
    frame=pcm[n:n+640]
    if overlap and not frozen and not on:
     x=np.frombuffer(frame,'<i2').astype(float)/32768
     _,hit=gate.push(x)
     if hit:
      anchor=max(0,pos-(1 if gate.h>=2 else 4)*441)
      frozen=on=True;note('mute',anchor=anchor)
      await sk.send(json.dumps(dict(type='onset',turn=turn,samples=anchor)))
    data,next_state=audioop.lin2adpcm(frame,2,pred)
    await sk.send(struct.pack('<hB',*pred)+data);pred=next_state
  recv=asyncio.create_task(listen());play=asyncio.create_task(sink())
  err=None
  try:
   await say(questions[0])
   await wait(lambda:turn==1 and query('unit',1) and pos>=query('unit',1)[0]['end']+4500,'first second clause')
   await say(questions[1],True)
   await wait(lambda:len(query('action'))>=2,'pause')
   if query('action')[-1]['action']!='pause':raise RuntimeError('pause misclassified')
   await say(questions[2]);await wait(lambda:query('complete',2),'recall')
   await say(questions[3]);await wait(lambda:query('complete',3),'resume')
  except Exception as exc:err=str(exc)
  finally:
   play.cancel();recv.cancel();await asyncio.gather(play,recv,return_exceptions=True)
  intro=query('unit_start',1);rec=query('unit_start',2);res=query('unit_start',3)
  ack=query('action')[1].get('confirm') if len(query('action'))>=2 else None
  check=dict(interrupt=bool(query('stop',1)),recall=bool(intro and rec and key(rec[0]['text'])==key(intro[0]['text'])),resume=bool(len(intro)>1 and res and key(res[0]['text'])==key(intro[1]['text'])),pause_cue=ack==('别说' not in questions[1]))
  save(root/f'{idx:02d}.json',dict(idx=idx,commands=questions,events=events,check=check,stall_ms=stall,error=err))
  print(idx,check,err,stall,flush=True)
async def run():
 clips={read(p)['reference']:p for p in Path('data/clips').glob('*.json')}
 model()
 async with websockets.serve(server,'127.0.0.1',0,compression=None) as ws:
  for i in range(5):
   if not (root/f'{i:02d}.json').exists():await trial(i,ws.sockets[0].getsockname()[1],clips)
def summary():
 out=[];gates=[]
 for f in sorted(root.glob('*.json')):
  d=read(f);ev=d['events'];idx=d['idx']
  q=lambda name:[x for x in ev if x['type']==name]
  for z in q('latency'):
   t=z['turn'];m=z['metrics'];prev=[x for x in q('input') if x['at']<z['at']]
   play=[x for x in q('play') if x['turn']==t]
   if not prev or not play:continue
   inp=prev[-1]
   out.append(dict(session=idx,turn=t,intent=('misroute' if t!=1 and m['intent']=='chat' else m['intent']),endpoint_ms=m['endpoint_ms'],asr_compute_ms=m['asr_compute_ms'],asr_residual_ms=m['asr_ms'],llm_or_plan_ms=m['llm_ms'],tts_ms=m['tts_first_ms'],server_ms=m['last_voice_to_pcm_ms'],last_acoustic_to_play_ms=round(play[0]['at']-inp['end'],2),stall_ms=d['stall_ms'].get(str(t),0)))
  if len(q('input'))>=2:
   at=q('input')[1]['begin']
   field=lambda name:round(q(name)[0]['at']-at,2) if q(name) else None
   gates.append(dict(session=idx,local_mute_ms=field('mute'),vad_hold_ms=field('hold'),backend_stop_ms=field('stop'),**d['check'],error=d['error']))
 if out:export('runs/loop_detail.csv',out)
 if gates:export('runs/loop_checks.csv',gates)
 rates=[]
 for intent in ('chat','recall','resume','misroute'):
  for k in ['endpoint_ms','asr_compute_ms','asr_residual_ms','llm_or_plan_ms','tts_ms','server_ms','last_acoustic_to_play_ms','stall_ms']:
   rates.append(dict(action=intent,metric=k,**stats([v[k] for v in out if v['intent']==intent])))
 for k in ('local_mute_ms','vad_hold_ms','backend_stop_ms'):
  rates.append(dict(action='pause',metric=k,**stats([v[k] for v in gates if v[k]!=None])))
 export('runs/loop_summary.csv',rates)
 print('full sequence',sum(not v['error'] and all(v[k] for k in ['interrupt','recall','resume','pause_cue']) for v in gates),'of',len(gates))
if __name__=='__main__':
 if '--summary' not in sys.argv:asyncio.run(run())
 summary()
