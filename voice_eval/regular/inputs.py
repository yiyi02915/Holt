"""Optional regeneration in a fresh folder. Use the bundled inputs for exact replay."""
import asyncio, json
from pathlib import Path
import numpy as np
from scipy.signal import resample_poly
from voice.rpc import synth, wav

async def main():
    directory=Path('inputs')
    directory.mkdir(exist_ok=False)
    clips=json.loads(Path(__file__).with_name('clips.json').read_text(encoding='utf8'))
    for text,name in clips.items():
        buf=b''.join([p async for p in synth(text, '中文女', 109)])
        raw=np.frombuffer(buf, dtype='<i2').astype(float)
        pcm=np.clip(resample_poly(raw,320,441),-32768,32767).astype('<i2').tobytes()
        assert len(pcm)>1000
        wav(Path(name),pcm,16000)
        print(name,len(pcm)/32000,text,flush=True)
        await asyncio.sleep(.12)
if __name__=='__main__':
    asyncio.run(main())
