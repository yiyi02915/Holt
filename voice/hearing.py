"""Microphone front-end. No audio leaves the live connection's memory."""
import os, sys, asyncio, re
from collections import deque
from functools import lru_cache
from pathlib import Path
import numpy as np
from .engine import now,Phase


@lru_cache(maxsize=1)
def model():
    from importlib.metadata import distribution
    import onnxruntime as ort
    path = os.getenv("HOLT_VAD_MODEL")
    if not path:
        path = str(distribution("silero-vad").locate_file("silero_vad/data/silero_vad.onnx"))
    opts=ort.SessionOptions()
    opts.inter_op_num_threads=opts.intra_op_num_threads=1
    return ort.InferenceSession(path,
                                opts,providers=['CPUExecutionProvider'])


class Speech:
    """Each session has its own state. 16 kHz, 512 samples plus 64 of context."""
    def __init__(self):
        self.net=model()
        self.buf=bytearray()
        self.state=np.zeros((2,1,128),np.float32)
        self.x=np.zeros((1,576),np.float32)
        self.rate=np.array(16000,dtype=np.int64)
        self.p=0.
        self.recent=deque(maxlen=4)

    def feed(self,frame):
        self.buf.extend(frame)
        if len(self.buf)<1024:return False
        self.x[0,:64]=self.x[0,-64:]
        self.x[0,64:]=np.frombuffer(self.buf[:1024],'<i2')/32768.
        del self.buf[:1024]
        out,self.state=self.net.run(None,dict(input=self.x,state=self.state,sr=self.rate))
        self.p=float(out[0,0])
        self.recent.append(self.p)
        return True

    def starts(self):
        v=list(self.recent)
        return ((len(v)>=2 and min(v[-2:])>.54 and max(v[-2:])>.72)
                or (self.p>.45 and sum(p>.45 for p in v)>=3))


def end_frames(text,span):
    """Silero already has a short release tail. Preserve pauses after open clauses."""
    s=text.rstrip('。！？，、…,.!? \n')
    if re.search(r'(因为|但是|可是|不过|所以|比如|如果|然后|而且|还有|或者|我想|想要|我想说|我觉得|就是|那个|请帮我|你能不能|帮我|首先|第一|的话|说到|叫做|和|在|把|去|给|要|嗯|呃)$',s):
        return 39
    if text.rstrip().endswith(('，','、','…',',')):return 30
    if s in ('停','停下','暂停','停止','停一下','别说了','等等','继续','接着说'):return 9
    if text.rstrip().endswith(('？','?','！','!')) or s.endswith(('吗','呢','么','吧','呀')):return 12
    return 16 if span<180 else 20


class Listener:
    padding_frames=4

    def setup_listener(self):
        self.vad=Speech()
        # Count 20 ms packets across mic restarts for the lifetime of the socket.
        # Boundaries are in capture time, not ASR response time.
        self.mic_frame=self.speech_start=self.speech_end=0
        self.probe_frame=0
        self.overlap_turn=None  # 0 denotes a local acknowledgement clip.
        self.interrupting=False
        self.pre=deque(maxlen=18)
        self.preview=None
        self.preview_pcm=None
        self.probe=None
        self.hint=''
        self.last_prob=0.
        self.wait_frames=16

    def forget_preview(self):
        if self.preview and not self.preview.done():self.preview.cancel()
        self.preview=None
        self.preview_pcm=None

    async def candidate(self,t,samples,cue=False):
        # An energy probe only anchors capture and the last sample before
        # overlap. It has no authority to change the playback state.
        if self.voice or self.waiting:
            await self.event('vad',active=True)
            return
        if (self.active() and t==self.a.turn and type(samples) is int and
                0<=samples<=self.a.sent) or (cue and t==0 and not self.active()):
            self.probe=[t,0 if cue else samples,0]
            self.probe_frame=self.mic_frame
        else:
            await self.event('dismiss')

    async def mic(self,data):
        self.buf.extend(data)
        while len(self.buf)>=640:
            frame=bytes(self.buf[:640])
            del self.buf[:640]
            self.mic_frame+=1
            fresh=self.vad.feed(frame)
            p=self.vad.p
            if not self.voice:
                self.pre.append(frame)
                if self.probe:self.probe[2]+=1
                if not (fresh and self.vad.starts()):
                    if self.probe and (self.probe[2]>=16 or (self.probe[2]>=9 and p<.20)):
                        self.probe=None
                        await self.event('dismiss')
                    continue
                pos=self.probe[1] if self.probe and self.probe[0]==self.a.turn else self.a.ack
                # The client probe has already seen at least two loud packets.
                # Otherwise include the short Silero confirmation window.
                start=self.probe_frame-1 if self.probe else self.mic_frame-min(len(self.pre),5)
                self.speech_start=max(self.speech_end,start)
                cue=self.probe and self.probe[0]==0 and not self.active()
                self.overlap_turn=None
                self.interrupting=False
                if self.mode=='C' and cue:
                    self.overlap_turn=0
                elif (self.mode=='C' and self.active() and self.a.ack>0
                      and self.a.phase!=Phase.HOLD):
                    self.overlap_turn=self.a.turn
                self.onset_ack=pos
                self.probe=None
                self.serial+=1
                await self.foreground(self.a.turn,pos,defer_hold=self.overlap_turn is not None)
                # Strip leading digital silence without clipping quiet speech or
                # unvoiced initials. Keep real low-level room sound for context.
                while len(self.pre)>2 and not any(self.pre[0]):
                    self.pre.popleft()
                self.voice=bytearray(self.previous_pcm+b''.join(self.pre))
                self.previous_pcm=b''
                self.pre.clear()
                self.quiet=self.count=0
                self.last_noise=now()
                self.hint=''
                self.last_prob=p
                await self.event('vad',active=True,confidence=round(p,3))
                continue

            if len(self.voice)<1600000:self.voice.extend(frame)
            else:self.overflow=True
            self.count+=1
            if p>=.30:
                self.quiet=0
                self.last_noise=now()
                self.last_prob=max(p,self.last_prob)
                self.forget_preview()
                self.hint=''
            else:
                self.quiet+=1
            early=self.overlap_turn is not None and not self.interrupting
            due=self.count in (12,24,40) if early and self.count<60 else self.count%30==0
            if (due and self.quiet<2 and not self.overflow and
                    (not self.partial or self.partial.done())):
                self.partial=asyncio.create_task(self.on_partial(bytes(self.voice[-256000:]),self.serial))
            if self.manual or self.bypass:continue
            if self.quiet==self.padding_frames and not self.overflow:
                self.preview_pcm=bytes(self.voice)
                self.preview=asyncio.create_task(self._preview(self.preview_pcm))
            if self.preview and self.preview.done() and not self.preview.cancelled():
                guess=self.preview.result()
                if guess and not self.hint:
                    self.hint=guess.get('text','')
                    if early:await self.consider_interrupt(self.hint)
            self.wait_frames=end_frames(self.hint,self.count)
            if self.short_feedback(self.hint,self.mic_frame-self.quiet-self.speech_start):
                # Wait for a possible continuation such as "嗯，不过…".
                self.wait_frames=16
            if self.preview and not self.preview.done() and self.quiet<21:
                # Continue receiving audio while the endpoint transcript is arriving.
                # Never lock the microphone reader while waiting for the model.
                continue
            if self.quiet>=self.wait_frames:
                await self.finish_input()

    async def _preview(self,pcm):
        try:return await super().decode(pcm)
        except (OSError,RuntimeError,ValueError,asyncio.TimeoutError):return None

    async def decode(self,pcm):
        if self.preview and self.preview_pcm==pcm:
            result=await self.preview
            if result is not None:return result
        return await super().decode(pcm)

    def short_feedback(self,text,frames):
        return False

    async def event(self,kind,**fields):
        if kind=='partial' and self.overlap_turn is not None and not self.interrupting:
            await self.consider_interrupt(fields['text'])
            if not self.interrupting:return
        if kind=='vad':
            fields['overlap']=self.overlap_turn is not None and not self.interrupting
            fields['start_frame']=self.speech_start
            if not fields['active']:fields['end_frame']=self.speech_end
        elif kind in ('backchannel','overlap_ignored','cue_stop') or (kind=='final' and fields.get('interaction') in ('speech','interrupt')):
            fields['start_frame']=self.speech_start
        await super().event(kind,**fields)

    async def finish_input(self):
        if not self.voice:
            if self.probe:
                self.probe=None
                await self.event('dismiss')
            return
        self.speech_end=max(self.speech_start+1,self.mic_frame-self.quiet)
        self.vad.recent.clear()
        await super().finish_input()

    def reset_input(self):
        self.overlap_turn=None
        self.interrupting=False
        self.forget_preview()
        self.probe=None
        self.vad=Speech()
        super().reset_input()

    async def close(self):
        self.forget_preview()
        self.coach.discard_tasks()
        await super().close()
