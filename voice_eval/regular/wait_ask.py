from core import *
import websockets
from voice.serve import connect
from voice.hearing import model
async def one(t,port):
 key=t['id']; kind=t['kind']; location=Path('holt_followup')/key
 clips=[inp(f) for f in t['clips']]
 events=[]; incoming=bytearray();outgoing=bytearray();buf=bytearray()
 markers=[]; errors=[];t0=time.monotonic()
 turn=pos=0;held=False;ended=False; first=None; lead=True; done=False;seq=0
 def mark(d):events.append(dict(d,frame=len(outgoing)//882,pos=pos))
 async with websockets.connect('ws://127.0.0.1:%d/C'%port,compression=None) as sk:
  async def emit(k,**kw):await sk.send(json.dumps(dict(type=k,turn=turn,**kw)))
  async def recv():
   nonlocal pos,turn,held,ended,lead,done
   async for msg in sk:
    if isinstance(msg,bytes):buf.extend(msg);continue
    d=json.loads(msg); k=d['type']
    if k=='start':
     turn=d['turn']; pos=0; held=False; ended=False;lead=True;done=False;buf.clear()
    if k=='eos':ended=True
    if k=='hold':held=True
    if k=='continue':held=False
    if k=='stop':held=True;buf.clear()
    if k=='complete':done=True
    if k=='error':errors.append(str(d))
    mark(d)
  listen=asyncio.create_task(recv())
  current=0;off=-12; cue_start=None; go_start=None; idle=0; last_voice=-1; onset=None
  h=w=0;probe=False
  t0=time.monotonic();late=0
  try:
   for frame in range(4950):
    dt=t0+frame*.02-time.monotonic()
    if dt>0:await asyncio.sleep(dt)
    else:late=max(late,-dt)
    if listen.done():listen.result();raise RuntimeError('connection lost')
    if errors:break
    if current==0 and first!=None and frame>=first+round(t['delay']*50):
     current=1;off=0;cue_start=frame;probe=False
    if current==1 and off*640>=len(clips[1])+640*40:
     if kind=='bc':
      if (done and frame-last_voice>40) or (held and frame-last_voice>250) or frame-cue_start>1450: break
     else:
      since=off-len(clips[1])//640
      if (kind=='stop' and since>=150) or (kind=='ask' and ((since>=290 and frame-last_voice>=130) or since>=2250)):
       current=2;off=0;go_start=frame;probe=False
    if current==2 and off>=len(clips[2])//640+200 and (frame-last_voice>130 or frame-go_start>1450):break
    if first==None and frame>len(clips[0])//640+630:errors.append('no first audio');break
    if off==0:
     l,r=edges(clips[current]);markers.append(dict(index=current,at=frame,on=frame+l,end=frame+r))
    mic=clips[current][off*640:off*640+640] if off>=0 else b''
    off+=1; mic=mic.ljust(640,b'\0')
    incoming.extend(mic)
    x=np.frombuffer(mic,'<i2').astype(float)/32768
    v=np.sqrt((x*x).mean()); cross=np.count_nonzero(np.diff(x<0))
    plausible=0<cross<.43*len(x) and max(abs(x))<10*v
    h=h+1 if plausible and v>=.021 else 0; w=w+1 if plausible and v>=.0115 else 0
    if not probe and turn and not held and not done and (h>=2 or w>=5):
     seq+=1;probe=True;anchor=max(0,pos-441*(1 if h>=2 else 4));await emit('onset',samples=anchor,seq=seq)
     mark(dict(type='energy',sample=anchor))
    await sk.send(mic)
    n=0
    if turn and not held and buf:
     if lead and (len(buf)>=13230 or ended):lead=False
     if not lead:
      n=min(882,len(buf));block=bytes(buf[:n]);del buf[:n];pos+=n//2
      if active(np.frombuffer(block,'<i2')):
       if first==None:first=frame
       last_voice=frame
      await emit('ack',samples=pos)
    outgoing.extend(block.ljust(882,b'\0') if n else bytes(882))
    if not n and not held and not ended and not buf and pos:lead=True
   else:errors.append('time budget')
  finally:
   listen.cancel();await asyncio.gather(listen,return_exceptions=True)
 wav(str(location)+'.mic.wav',incoming,16000);wav(str(location)+'.out.wav',outgoing,22050)
 writej(str(location)+'.json',dict(id=key,first=first,markers=markers,events=events,errors=errors,late=round(late,3)))
 print(time.strftime('%T'),key,round(len(outgoing)/44100,2),[e.get('text',e.get('action',e.get('type'))) for e in events if e['type'] in ('final','backchannel','stop','action','complete')],errors,flush=True)
async def run():
 model()
 pending=asyncio.Queue()
 for t in tasks:
  if t["kind"]!="ask":continue
  if not Path('holt_followup/'+t['id']+'.json').exists(): pending.put_nowait(t)
 async with websockets.serve(connect,'127.0.0.1',0,compression=None) as server:
  port=server.sockets[0].getsockname()[1]
  async def worker(delay):
   await asyncio.sleep(delay)
   while not pending.empty():
    t=pending.get_nowait()
    try:await one(t,port)
    except Exception:traceback.print_exc()
  await asyncio.gather(*[worker(i*3.4) for i in range(int(sys.argv[1]))])
asyncio.run(run())

