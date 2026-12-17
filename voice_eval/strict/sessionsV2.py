from core import *
import websockets
from voice.serve import connect
from voice.hearing import model
from basevoice.serve import connect as control
async def one(t,port,group):
 key=t['id']; kind=t['kind']; location=Path(group)/key; aside_voiced=0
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
   for frame in range(7000):
    dt=t0+frame*.02-time.monotonic()
    if dt>0:await asyncio.sleep(dt)
    else:late=max(late,-dt)
    if listen.done():listen.result();raise RuntimeError('connection lost')
    if errors:break
    if current==0 and first!=None and frame>=first+round(t['delay']*50) and not done and last_voice==frame-1:
     current=1;off=0;cue_start=frame;probe=False
    if current==0 and first!=None and (done or frame>first+1500):errors.append('first interruption missed');break
    if current==1 and off*640>=len(clips[1])+640*40:
     since=off-len(clips[1])//640
     if since>=2250:errors.append('no valid second cue');break
     if group!='after' and turn==2 and done:errors.append('aside ended early');break
     if (group!='after' and turn==2 and not held and not done and aside_voiced>=110 and last_voice==frame-1) or (group=='after' and turn==2 and done and since>=290 and frame-last_voice>=130):
      current=2;off=0;go_start=frame;probe=False
    if current==2 and off>=len(clips[2])//640+200:
     if turn>=3 and done and frame-last_voice>60:break
     if frame-go_start>3000:errors.append('response timeout');break
    if first==None and frame>len(clips[0])//640+1250:errors.append('no first audio');break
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
       if turn==2:aside_voiced+=1
      await emit('ack',samples=pos)
    outgoing.extend(block.ljust(882,b'\0') if n else bytes(882))
    if not n and not held and not ended and not buf and pos:lead=True
   else:errors.append('time budget')
  finally:
   listen.cancel();await asyncio.gather(listen,return_exceptions=True)
 wav(str(location)+'.mic.wav',incoming,16000);wav(str(location)+'.out.wav',outgoing,22050)
 writej(str(location)+'.json',dict(id=key,group=group,aside_voiced=aside_voiced,first=first,markers=markers,events=events,errors=errors,late=round(late,3)))
 print(time.strftime('%T'),group,key,round(len(outgoing)/44100,2),[e.get('text',e.get('action',e.get('type'))) for e in events if e['type'] in ('final','backchannel','stop','action','complete')],errors,flush=True)
async def run():
 model()
 pending=asyncio.Queue()
 cases=[t for t in tasks if t['kind']=='ask']
 for i,t in enumerate(cases):
  for group,item in [('mid',t),('after',cases[(i+8)%len(cases)]),('old',cases[(i+4)%len(cases)])]:
   if not Path(group+'/'+item['id']+'.json').exists(): pending.put_nowait((item,group))
 async with websockets.serve(connect,'127.0.0.1',0,compression=None) as server, websockets.serve(control,'127.0.0.1',0,compression=None) as baseline:
  async def worker(delay):
   await asyncio.sleep(delay)
   while not pending.empty():
    t,group=pending.get_nowait()
    port=(baseline if group=='old' else server).sockets[0].getsockname()[1]
    try:await one(t,port,group)
    except Exception:traceback.print_exc()
  await asyncio.gather(*[worker(i*3.4) for i in range(int(sys.argv[1]))])
asyncio.run(run())
