import asyncio,os,json,base64,time,wave
from pathlib import Path

async def call(kind, **kw):
    if kind in ('tts','asr'):kind='holt10.'+kind
    if kind=='llm27':kind='llm_live'
    r,w=await asyncio.open_unix_connection("\0holt.public."+str(os.getuid())+"."+kind, limit=3000000)
    try:
        w.write(json.dumps(kw,ensure_ascii=False).encode()+b'\n')
        await w.drain()
        while line:=await asyncio.wait_for(r.readline(),35):
            obj=json.loads(line)
            if obj.get('error'): raise RuntimeError(obj['error'])
            yield obj
    finally:
        w.close()
        await w.wait_closed()

async def one(kind, **kw):
    result=[x async for x in call(kind,**kw)]
    if not result: raise RuntimeError(kind+" failed")
    return result[0]

def encode(data):return base64.b64encode(data).decode()

async def synth(text,voice='中文女',seed=42):
    # Keep the original worker available. Retry only before any samples were emitted.
    if voice=='中文男' and os.environ.get('HOLT_FAST_TTS','1')=='1':
        emitted=False
        try:
            async for obj in call('holt17.tts',text=text,voice=voice,seed=seed):
                block=base64.b64decode(obj['audio'])
                if not block:continue
                emitted=True
                yield block
            if emitted:return
        except (OSError, RuntimeError, asyncio.TimeoutError):
            if emitted:raise
    async for obj in call("tts",text=text,voice=voice,seed=seed):
        yield base64.b64decode(obj['audio'])

def wav(path,data,rate=22050):
    with wave.open(str(path),'wb') as f:
        f.setparams((1,2,rate,0,"NONE","NONE"))
        f.writeframes(data)

if __name__=='__main__':
    async def status():
        for k in ('asr','llm27','tts'):
            try:print(k,(await one(k,meta=True))['model'])
            except OSError:print(k,'offline')
    asyncio.run(status())
