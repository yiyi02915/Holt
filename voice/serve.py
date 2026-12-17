"""Loopback-only web client and PCM stream, one session per connection."""
import asyncio,json,os,sys,signal
from pathlib import Path
from http import HTTPStatus
import websockets
from .rpc import one
from .transport import CUE, pack, unpack_mic, ReplayBlocks
from .talk import TalkSession, intent, confirm_pause
from .monitor import Monitor, Call
MONITOR=Monitor()

PORT=18769
ROOT=Path(__file__).parent
async def page(path,headers):
    assets={'/':('index.html','text/html; charset=utf-8'),'/studio.js':('studio.js','application/javascript'),
            '/render.js':('render.js','application/javascript')}
    if PORT==18769 and path=='/pause.ogg' and CUE.is_file():
        return HTTPStatus.OK,[('Content-Type','audio/ogg'),('Cache-Control','no-store')],CUE.read_bytes()
    if PORT==18769 and path.split('?')[0] in assets and 'Upgrade' not in headers:
        n,m=assets[path.split('?')[0]]
        return HTTPStatus.OK,[('Content-Type',m),('Cache-Control','no-store'),
                              ('X-Content-Type-Options','nosniff')],(ROOT/n).read_bytes()
    if path!='/C' and (PORT==18769 or path not in ('/A','/B','/C0')):return HTTPStatus.NOT_FOUND,[],b''

async def connect(ws,path):
    call=Call(MONITOR)
    opus=False
    reuse=False
    replay=ReplayBlocks()
    prefix=b''
    async def send(d):
        nonlocal prefix
        if isinstance(d,bytes) and opus:
            data=(await replay.encode(d,prefix) if reuse else
                  await asyncio.to_thread(pack,d,prefix))
            prefix=d[-882:]
            d=data
        if isinstance(d,dict):
            if d.get('type') in ('start','unit_start'):prefix=b''
            if d.get('action')=='cancel':replay.slots.clear()
            d["seq"]=call.seq
            call.server(d)
        await ws.send(d if isinstance(d,bytes) else json.dumps(d,ensure_ascii=False))
    session=TalkSession(path[1:],send,streaming=True)
    try:
        await session.event('ready',mode=session.mode,sid=call.sid)
        async for packet in ws:
            if isinstance(packet,bytes):
                if len(packet)%2:
                    try:packet=unpack_mic(packet)
                    except ValueError:await ws.close(1003);break
                await session.mic(packet)
                continue
            m=json.loads(packet)
            k=m.get('type')
            if k=='transport':
                opus=m.get('codec')=='opus'
                reuse=opus and m.get('reuse') is True
                session.packet_bytes=26460 if opus else 4410
            elif k=='diagnostics':
                call.settings(m)
            elif k=='trace':
                call.ui(m)
            elif k=='ack':
                await session.ack(m.get('turn'),m.get('samples'))
            elif k=='onset' and session.mode!='A':
                if type(m.get('seq')) is int:call.seq=m['seq']
                await session.candidate(m.get('turn'),m.get('samples'),cue=m.get('cue') is True)
            elif k=='mic_off':
                await session.mic_off()
            elif k=='finish':
                await session.finish_input()
            elif k=='control' and m.get('action') in ('pause','cancel'):
                await session.silence(m['action'],m.get('samples'))
            elif k=='endpoint':
                session.manual=m.get('kind')=='manual'
                await session.event('endpoint',manual=session.manual,automatic=not session.manual)
            elif k=='options' and PORT!=18769 and not session.a.turn and not session.voice:
                session.cache=False
                session.seed=53 if m.get('seed')==53 else 17
            elif k=='text' and isinstance(m.get('text'),str):
                text=m['text'].strip()[:220]
                priority=intent(text)
                if priority in ('pause','cancel'):
                    await session.silence(priority,m.get('samples'),confirm=confirm_pause(text))
                    continue
                if session.voice or session.waiting:
                    await session.event('busy',message="正在听你说话。说完后再试。")
                    continue
                if session.decision and not session.decision.done():
                    await session.event('busy',message="请稍等，正在处理上一句。")
                    continue
                async def command(query):
                    async with session.lock:
                        try:await session.answer(query)
                        except Exception as exc:await session.event('error',message=type(exc).__name__)
                session.decision=asyncio.create_task(command(text))
            elif k=='reset':
                await session.close()
                await ws.close()
                break
    except (websockets.ConnectionClosed,json.JSONDecodeError):
        pass
    finally:
        call.close()
        await session.close()

async def main():
    from .hearing import model
    model()
    for kind in ('asr','llm27','tts'):
        print(kind,(await one(kind,meta=True))['model'],flush=True)
    expiry=asyncio.create_task(MONITOR.start(PORT))
    await asyncio.sleep(0)
    if expiry.done():expiry.result()
    hosts=[f'http://{h}:{PORT}' for h in ('127.0.0.1','localhost')]
    async with websockets.serve(connect,'127.0.0.1',PORT,origins=hosts,
                               process_request=page,max_size=131072,compression=None):
        print('Listening on',hosts[0],flush=True)
        await asyncio.Future()
if __name__=='__main__':asyncio.run(main())
