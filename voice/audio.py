"""Warm shared deck audio. No ASR hypotheses, LLM actions or memory cached."""
import asyncio, hashlib,json,os,time
from pathlib import Path
from .rpc import synth,one
from .coach import DECKS,cards
ROOT=Path("cache/voice/v1")
def path(text,seed):
    return ROOT/(hashlib.sha256((str(seed)+'|中文女|'+text).encode()).hexdigest()+'.pcm')

async def output(text,seed=42,cache=True):
    from .bilingual import new_path,generate
    word=next(((cn,en) for deck in DECKS.values() for cn,en in deck if f"{cn}，{en}。"==text),None)
    dest=new_path(text,seed) if word else path(text,seed)
    if cache and dest.is_file():
        yield dest.read_bytes(),True
        return
    if word:
        eng=False
        async for voice,chunk in generate(*word,seed):
            if voice=='英文女' and not eng:
                yield bytes(4410),False
                eng=True
            yield chunk,False
    else:
        async for chunk in synth(text,seed=seed):
            yield chunk,False

async def main():
    ROOT.mkdir(parents=True,exist_ok=True)
    meta={k:await one(k,meta=True) for k in ('asr','llm','tts')}
    Path('config/c8-models.json').write_text(json.dumps(meta,indent=2,ensure_ascii=False))
    texts=[line.text for d in DECKS for line in cards(d)]+['想学水果、动物，还是颜色？','还没有完整读完一个词。','这组三个词都学完了。']
    for seed in (17,53):
        for text in texts:
            dest=path(text,seed)
            if dest.is_file():continue
            t=time.monotonic();chunks=[];first=None
            async for chunk in synth(text,seed=seed):
                if not chunks:first=time.monotonic()-t
                chunks.append(chunk)
            buf=b''.join(chunks)
            assert len(buf)>8000,(text,len(buf))
            dest.with_suffix('.tmp').write_bytes(buf)
            dest.with_suffix('.tmp').replace(dest)
            print(json.dumps(dict(seed=seed,text=text,first_ms=round(first*1000,1),total_ms=round((time.monotonic()-t)*1000,1),
              chunks=len(chunks),duration_ms=round(len(buf)/44.1,1),sha256=hashlib.sha256(buf).hexdigest()),ensure_ascii=False),flush=True)
if __name__=='__main__':asyncio.run(main())
