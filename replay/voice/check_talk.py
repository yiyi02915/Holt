"""Timed local WebSocket smoke test. Synthetic utterances, no user audio."""
import asyncio,json,time,os,sys
from pathlib import Path
import numpy as np
from scipy.signal import resample_poly
import websockets
from .rpc import synth
import audioop, io, struct, soundfile as sf

def unpack(m):
    sig,n,trim=struct.unpack_from('<4sIH',m)
    assert sig==b'HOP1'
    x,r=sf.read(io.BytesIO(m[10:]),dtype='float32')
    assert 0<=len(x)*22050-(n+trim)*r<22050 and np.isfinite(x).all()
    return np.clip(resample_poly(x,147,160)[trim:trim+n]*32768,-32768,32767).astype('<i2').tobytes()

async def request(text):
    x=b''.join([b async for b in synth(text,'中文女',109)])
    return np.clip(resample_poly(np.frombuffer(x,dtype='<i2').astype(float),320,441),-32768,32767).astype('<i2').tobytes()

async def main(dest):
    port=int(os.getenv('HOLT_PORT',18775))
    if port==18769:raise RuntimeError('Use an isolated test service')
    prompts=['你是谁？可以介绍一下自己吗？','停一下。','你刚才说到哪儿了？','继续往下说。','下雨天适合听什么音乐？']
    clips=[await request(q) for q in prompts]
    origin=f'http://127.0.0.1:{port}'
    events=[]
    start=time.monotonic()
    pos=turn=0
    paused=False
    pending=bytearray()
    payload=[0,0]
    predictor=(0,0)
    ready=asyncio.Event()
    async with websockets.connect(f'ws://127.0.0.1:{port}/C',origin=origin,compression=None) as ws:
        async def send(**kw):
            await ws.send(json.dumps(kw))
        async def read():
            nonlocal turn,pos,paused
            async for m in ws:
                if isinstance(m,bytes):
                    audio=unpack(m)
                    payload[0]+=len(m)
                    payload[1]+=len(audio)
                    pending.extend(audio)
                    continue
                row=json.loads(m)
                name=row['type']
                row.update(at=round(time.monotonic()-start,3),sink_position=pos)
                events.append(row)
                if name in ('vad','start','stop','hold','final','unit','action','error','complete','clarify'):
                    print(name,row.get('text',row.get('action','')),row.get('last'),row.get('silence_ms'),pos,flush=True)
                if name=='start':
                    turn=row['turn'];pos=0;pending.clear();paused=False
                if name=='dismiss':paused=False
                if name in ('stop','hold'):paused=True
                if name=='stop':pending.clear()
                if name=='error':raise RuntimeError(row)
        async def render():
            nonlocal pos
            while True:
                if pending and not paused:
                    n=min(882,len(pending))
                    del pending[:n]
                    pos+=n//2
                    await send(type='ack',turn=turn,samples=pos)
                    u=next((e for e in events if e['type']=='unit' and e['turn']==1),None)
                    if turn==1 and u and pos>u['end']+4200:ready.set()
                await asyncio.sleep(.02)
        async def mic(data):
            nonlocal predictor
            codes,state=audioop.lin2adpcm(data.ljust(640,b'\0'),2,predictor)
            await ws.send(struct.pack('<hB',*predictor)+codes)
            predictor=state
        async def say(i):
            pcm=clips[i]+bytes(640*49)
            t=time.monotonic()
            for n in range(0,len(pcm),640):
                await mic(pcm[n:n+640])
                await asyncio.sleep(max(0,t+(n+640)/32000-time.monotonic()))
        async def wait(name,t):
            for _ in range(1200):
                if any(e['turn']==t and e['type']==name for e in events):return
                await asyncio.sleep(.04)
            raise TimeoutError((name,t))
        jobs=[asyncio.create_task(x()) for x in (read,render)]
        try:
            await send(type='transport',codec='opus')
            await send(type='endpoint',kind='auto')
            await say(0)
            await asyncio.wait_for(ready.wait(),16)
            # A loud synthetic fan transient is initially frozen but must
            # neither retire the reply nor create another turn.
            paused=True
            before=pos
            await send(type='onset',turn=1,samples=before,seq=1)
            x=np.arange(6400)/16000
            fan=(1450*np.sin(2*np.pi*85*x)).astype('<i2').tobytes()
            for j in range(0,len(fan),640):
                await mic(fan[j:j+640])
                await asyncio.sleep(.02)
            await wait('dismiss',1)
            assert not any(e['type'] in ('hold','stop') for e in events)
            assert not paused
            paused=True
            await send(type='onset',turn=1,samples=pos,seq=2)
            await say(1)
            await wait('action',1)
            assert [e['action'] for e in events if e['type']=='action']==['chat','pause']
            assert [e['confirm'] for e in events if e['type']=='action']==[False,True]
            await say(2)
            await wait('complete',2)
            await say(3)
            await wait('complete',3)
            await say(4)
            await wait('complete',4)
        finally:
            for job in jobs:job.cancel()
            await asyncio.gather(*jobs,return_exceptions=True)
            dest.write_text(json.dumps(events,ensure_ascii=False,indent=2))
    def spoken(t):return [e['text'] for e in events if e['turn']==t and e['type']=='unit']
    actions=[e['action'] for e in events if e['type']=='action']
    assert actions==['chat','pause','recall','resume','chat'],actions
    assert spoken(2)==spoken(1)[:1] and len(spoken(3))>=1
    # A true mid-sentence interruption can prevent 'unit' from ever arriving.
    # Its text is available in 'unit_start', before a single sample is sent.
    started=[e for e in events if e['turn']==1 and e['type']=='unit_start']
    assert len(started)>=2 and spoken(3)[:1]==[started[1]['text']]
    hold=next(e for e in events if e['turn']==1 and e['type']=='hold')
    assert hold['cut']>=started[1]['start']
    assert not any(e['type']=='start' and e['turn']==2 and e['at']<hold['at'] for e in events)
    endpoints=[e['silence_ms'] for e in events if e['type']=='vad' and not e['active']]
    assert len(endpoints)==5 and all(0<d<=800 for d in endpoints),endpoints
    print('endpoints',endpoints)
    assert all(e.get('durations') for e in events if e['type']=='start')
    assert len(spoken(4)) in (4,5),spoken(4)
    user_lines=[e['text'] for e in events if e['type']=='final']
    assert '音乐' in user_lines[-1],user_lines
    latency=next(e for e in events if e['turn']==4 and e['type']=='latency')['metrics']
    print('Last voice to first PCM',latency)
    print('compressed bytes, PCM bytes, factor',payload,round(payload[1]/payload[0],2))
    assert payload[0]<payload[1]*.35
    print('PASS',actions,spoken(3),spoken(4))

if __name__=='__main__':asyncio.run(main(Path(sys.argv[1])))
