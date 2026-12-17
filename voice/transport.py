"""Wire formats. All progress, subtitles and memory stay on the original PCM clock."""
import asyncio, audioop, io, os, struct
from pathlib import Path
import numpy as np
import soundfile as sf
from scipy.signal import resample_poly

CUE=Path(__file__).resolve().parent.parent/'cache'/'holt-pause.ogg'
PHRASE='我先停下，等你继续。'

def pack(pcm,prefix=b''):
    # Prime the encoder at block boundaries. The browser crops this overlap.
    x=np.frombuffer(prefix+pcm,dtype='<i2')
    samples=resample_poly(x.astype(np.float32)/32768,160,147)
    buf=io.BytesIO()
    sf.write(buf,samples,24000,format='OGG',subtype='OPUS')
    return struct.pack('<4sIH',b'HOP1',len(pcm)//2,len(prefix)//2)+buf.getvalue()

def unpack_mic(data):
    if len(data)==163 and data[2]<=88:
        return audioop.adpcm2lin(data[3:],2,struct.unpack_from('<hB',data))[0]
    raise ValueError('invalid IMA microphone block')

async def prepare():
    if CUE.is_file() and CUE.stat().st_size>512:return
    CUE.parent.mkdir(exist_ok=True)
    from .rpc import synth
    pcm=b''.join([b async for b in synth(PHRASE,'中文男',17)])
    if not 22050<len(pcm)<176400:raise ValueError('invalid confirmation')
    tmp=CUE.with_suffix(f'.{os.getpid()}.tmp')
    tmp.write_bytes(pack(pcm)[10:])
    os.replace(tmp,CUE)

if __name__=='__main__':asyncio.run(prepare())
class ReplayBlocks:
    """Match exact PCM plus the Opus priming context. Each client owns 128 slots."""
    def __init__(self):
        self.slots={}
        self.serial=0

    async def encode(self,pcm,prefix):
        import hashlib
        key=(len(prefix),hashlib.sha256(prefix+pcm).digest())
        if key in self.slots:
            return struct.pack('<4sI',b'HRF1',self.slots[key])
        data=await asyncio.to_thread(pack,pcm,prefix)
        self.serial+=1
        self.slots[key]=self.serial
        if len(self.slots)>128:self.slots.pop(next(iter(self.slots)))
        return struct.pack('<4sI',b'HST1',self.serial)+data
