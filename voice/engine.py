"""One controller used by the live server and the paired evaluation.
No network API. Playout reports refer to consumed, mono 22.05 kHz frames.
"""
import asyncio,time,json,math,audioop
from collections import deque
from S2S_pipeline.experiment.playback import Playback,Phase
from .coach import Coach,understand,clean,end_request,DECKS
from .rpc import one,encode
from .audio import output

ASR_CONTEXT="这是中文口语英语词汇课。话题有水果、动物、颜色、交通工具和文具。学生可能说停止、暂停一下、等一下、继续、接着说、往下讲、上一个词、怎么拼写、取消任务，或提出其他问题。"

def now():return time.monotonic_ns()/1e6

async def available_lines(rows):
    """Do not block the synthesizer on the tail of a streamed answer."""
    idx=0
    while True:
        while idx<len(rows):
            yield idx,rows[idx]
            idx+=1
        if not hasattr(rows,'tail'):return
        if rows.tail.done():
            await rows.tail
            return
        rows.changed.clear()
        await rows.changed.wait()

class Session:
    packet_bytes=4410
    asr_context=ASR_CONTEXT
    audio_output=None
    def __init__(self,mode,send,seed=17,cache=True):
        assert mode in ('A','B','C','C0')
        self.mode,self.send,self.seed,self.cache=mode,send,seed,cache
        self.a=Playback()
        self.coach=Coach()
        self.archive=None
        self.task=self.decision=self.partial=None
        self.wait_frames=68
        self.manual=False
        self.explicit=False
        self.input_epoch=0
        self.waiting=False
        self.previous_pcm=b""
        self.overflow=False
        self.serial=0
        self.progress=asyncio.Event()
        self.pre=deque(maxlen=10)
        self.buf=bytearray()
        self.voice=bytearray()
        self.loud=self.quiet=self.count=0
        self.last_noise=0
        self.onset_ack=0
        self.bypass=False
        self.awaiting_resume=False
        self.holding=False
        self.lock=asyncio.Lock()

    async def event(self,kind,**kw):
        await self.send(dict(type=kind,turn=self.a.turn,**kw))

    def active(self):return self.a.accepts(self.a.turn)

    def commit(self):
        n=sum(u.end<=self.a.boundary for u in self.a.units)
        self.coach.advance(n)

    async def ack(self,t,n):
        if self.a.report(t,n):
            self.progress.set()
            if self.a.phase==Phase.DONE:
                self.commit()
                await self.event("complete",**self.memory())

    async def cut(self,forget=False,*,on_interrupt=None):
        turn=self.a.turn
        if self.a.phase!=Phase.HOLD:return
        self.a.decide(turn,'pause')
        self.commit()
        # Commit audible sentences first. A command can close an aside
        # without making its unfinished tail the next resume target.
        (on_interrupt or self.coach.interrupted)()
        if forget:
            self.coach.clear()
            self.archive=None
        self.progress.set()
        await self.event("stop",cut=self.a.boundary,completed=self.coach.cursor)
        if self.task and not self.task.done():
            self.task.cancel()
            await asyncio.gather(self.task,return_exceptions=True)

    async def onset(self,t,samples):
        if t!=self.a.turn or not self.active():return
        if self.mode=='A':
            self.bypass=True
            return
        if not self.a.overlap(t,samples):return
        if self.mode=='B':
            await self.cut(True)
        else:
            await self.event('hold',cut=self.a.frozen)

    def memory(self):
        c=self.archive or self.coach
        return dict(deck=c.deck,completed=c.cursor,last=c.last,archived=self.archive is not None,
                    paused=self.awaiting_resume,has_reply=bool(c.pending or c.deferred_question))

    def end_task(self,remember):
        if remember and self.mode=='C':
            if self.archive is None:
                self.archive=self.coach
            self.coach=Coach()
        else:
            self.archive=None
            self.coach.clear()

    async def silence(self,reason="pause",samples=None,remember=False,confirm=False):
        """Explicit button stop is a priority control, including before initial PCM."""
        self.input_epoch+=1
        self.serial+=1
        if self.decision and not self.decision.done():
            self.decision.cancel()
            await asyncio.gather(self.decision,return_exceptions=True)
        self.reset_input()
        if self.active():
            if self.a.phase!=Phase.HOLD:
                if not self.a.overlap(self.a.turn,samples):
                    self.a.overlap(self.a.turn)
            await self.cut()
        if reason=="cancel":
            self.end_task(remember)
        self.awaiting_resume=reason!="cancel"
        self.waiting=False
        self.holding=False
        await self.event("action",action=reason,confirm=confirm,**self.memory())

    def reset_input(self):
        self.pre.clear()
        self.buf.clear()
        self.voice.clear()
        self.quiet=self.count=self.loud=0
        self.bypass=self.overflow=False
        self.previous_pcm=b''

    async def foreground(self,t,samples,*,defer_hold=False):
        """Retire a previous inference before allowing a new microphone utterance."""
        if self.mode=="A" and self.active():
            self.bypass=True
            return
        if not self.waiting:
            self.input_epoch+=1
            self.waiting=True
            if self.decision and not self.decision.done():
                self.decision.cancel()
                await asyncio.gather(self.decision,return_exceptions=True)
        if not defer_hold and self.active() and self.a.phase!=Phase.HOLD:
            await self.onset(self.a.turn,samples if t==self.a.turn else 0)

    async def unhold(self):
        if self.a.decide(self.a.turn,'continue'):
            self.progress.set()
            await self.event('continue')
            if self.a.phase==Phase.DONE:
                self.commit()
                await self.event('complete',**self.memory())

    async def speak(self,t,rows,met):
        start=now();first=True
        try:
            updated=False
            async for idx,line in available_lines(rows):
                if not updated and hasattr(rows,'tail') and rows.tail.done():
                    await self.event('durations',durations=[round(max(.65,len(r.text)*self.a.seconds_per_char),3) for r in rows])
                    updated=True
                while self.a.accepts(t) and (self.a.phase==Phase.HOLD or self.a.estimate_seconds()>=5.0):
                    self.progress.clear()
                    if self.a.phase==Phase.HOLD:
                        await self.progress.wait()
                    else:
                        await asyncio.wait_for(self.progress.wait(),45)
                if not self.a.accepts(t):return
                estimate=self.a.estimate_seconds(line.text)-self.a.estimate_seconds()
                base=self.a.sent
                await self.event('unit_start',index=idx,start=base,estimate=round(estimate,3),text=line.text)
                async for chunk,cached in (self.audio_output or output)(line.text,self.seed,self.cache):
                    size=self.packet_bytes
                    for i in range(0,len(chunk),size):
                        pcm=chunk[i:i+size]
                        while self.a.phase==Phase.HOLD and self.a.turn==t:
                            self.progress.clear()
                            await self.progress.wait()
                        if not self.a.push_pcm(t,pcm):return
                        emit_latency=first
                        if first:
                            ready=now()
                            met.update(tts_first_ms=round(ready-start,2),cached=cached,
                                       last_voice_to_pcm_ms=round(ready-met['origin'],2))
                            first=False
                        await self.send(pcm)
                        if emit_latency:
                            await self.event("latency",metrics={k:v for k,v in met.items() if k!='origin'})
                        await asyncio.sleep(0)
                if not self.a.close_unit(t,line.text):return
                await self.event('unit',index=idx,end=self.a.sent,start=base,text=line.text,card=line.card)
            if not updated and hasattr(rows,'tail') and self.a.accepts(t):
                await self.event('durations',durations=[round(max(.65,len(r.text)*self.a.seconds_per_char),3) for r in rows])
            if self.a.finish_sending(t):
                await self.event('eos',samples=self.a.sent)
                if self.a.phase==Phase.DONE:
                    self.commit()
                    await self.event('complete',**self.memory())
        except Exception as exc:
            if self.a.accepts(t):
                self.a.overlap(t)
                self.a.decide(t,'pause')
                self.commit()
                self.coach.interrupted()
                await self.event("stop",cut=self.a.boundary)
                await self.event("error",message='语音输出失败 '+type(exc).__name__)
                raise

    async def answer(self,text,met=None):
        if not text.strip():
            if self.a.phase==Phase.HOLD:await self.cut()
            self.awaiting_resume=True
            await self.event("clarify",message="没听清，我先停下。请再说一次。")
            return
        met=met or dict(origin=now(),input='text')
        if self.active() and self.a.phase!=Phase.HOLD:
            if self.mode=='A':
                await self.event('ignored')
                return
            await self.onset(self.a.turn,self.a.ack)
        self.holding=True
        try:
            await self.event('final',text=text)
            ts=now()
            action,res=await understand(text)
            if met.get('input')=='audio' and self.a.phase==Phase.HOLD and action=='free':
                # In a stop-like acoustic near miss, defer rather than improvise.
                import re
                if re.fullmatch(r'(请|先|稍微|麻烦)?[等停听挺提][一1]下(吧|啊)?',clean(text)):
                    action='pause'
                    met['cautious_pause']=True
            if self.awaiting_resume and action=='free' and len(text.strip('。，！？. '))<=3:
                # A short ambiguous command while paused needs disambiguation.
                await self.event("clarify",message="要接着学吗？可以说「继续」或「取消」。")
                return
            self.awaiting_resume=action=='pause' or (self.awaiting_resume and action in ('first','last','spell','feedback','free'))
            met.update(llm_ms=round(now()-ts,2),llm_tokens=res['tokens'],intent=action)
            if self.a.phase==Phase.HOLD:
                if action=='feedback':
                    await self.unhold()
                    await self.event('action',action=action,**self.memory(),metrics={k:v for k,v in met.items() if k!='origin'})
                    return
                await self.cut(self.mode=='C0')
            if action in DECKS:
                self.archive=None
            if self.archive and action in ('resume','restart','first','last','spell','skip'):
                self.coach,self.archive=self.archive,None
            if action=='cancel':
                self.end_task(end_request(text))
                rows=[]
            elif action=='free' or (action=='resume' and self.coach.deferred_question):
                question=text if action=='free' else self.coach.deferred_question
                rows,resp=await self.coach.ask(question)
                met['llm_ms']=round(now()-ts,2)
                met['llm_tokens']+=resp['tokens']
            elif action=='feedback':
                rows=[]
            else:rows=self.coach.plan(action)
            await self.event('action',action=action,**self.memory(),metrics={k:v for k,v in met.items() if k!='origin'})
            if not rows:return
            t=self.a.begin(self.coach.deck or text)
            await self.event('start',user=text,**self.memory())
            self.task=asyncio.create_task(self.speak(t,rows,met))
            self.task.add_done_callback(lambda job:None if job.cancelled() else job.exception())
        finally:self.holding=False

    async def on_partial(self,data,seq):
        try:
            p=await one('asr',audio=encode(data),language='Chinese',context=self.asr_context)
            if seq==self.serial and self.voice and p['text'] and clean(p['text'])!=clean(ASR_CONTEXT):
                await self.event('partial',text=p['text'])
        except (RuntimeError,OSError,asyncio.TimeoutError):pass

    async def decode(self,pcm):
        return await one('asr',audio=encode(pcm),language='Chinese' if len(pcm)<42000 else None,
                         context=self.asr_context)

    async def recognize(self,pcm,mark,epoch):
        self.holding=True
        try:
            async with self.lock:
                start=now()
                result=await self.decode(pcm)
                if epoch!=self.input_epoch or self.voice or self.waiting:return
                stop=now()
                met=dict(origin=mark,input="audio",endpoint_ms=round(start-mark,2),
                       asr_ms=round(stop-start,2),asr_compute_ms=result['compute_ms'])
                content=result['text']
                if not self.asr_context and (clean(content)==clean(ASR_CONTEXT)
                     or len(clean(content))>len(pcm)/32000*13+9):
                    content=''
                    await self.event('asr_rejected',reason='prompt_or_duration')
                await self.answer(content,met)
                self.previous_pcm=b''
        except Exception as exc:
            if self.a.phase==Phase.HOLD:await self.cut()
            self.awaiting_resume=True
            await self.event('error',message='已停播，识别或推理失败 '+type(exc).__name__)
        finally:self.holding=False

    async def finish_input(self):
        """Only complete a turn on confirmed silence or the user's explicit endpoint."""
        if not self.voice:
            if self.waiting:
                self.waiting=False
                if self.a.phase==Phase.HOLD:await self.cut()
                self.awaiting_resume=True
                await self.event('clarify',message='已停播，没有收到清晰语音。')
            return
        extra=max(0,self.quiet-getattr(self,'padding_frames',6))*640
        pcm=bytes(self.voice[:-extra] if extra else self.voice)
        silence_ms=self.quiet*20
        self.voice.clear()
        self.serial+=1
        self.quiet=self.count=0
        self.waiting=False
        await self.event("vad",active=False,silence_ms=silence_ms)
        if self.bypass:
            self.bypass=False
            await self.event('ignored')
            return
        if self.overflow:
            self.overflow=False
            if self.a.phase==Phase.HOLD:await self.cut()
            self.awaiting_resume=True
            await self.event("clarify",message="这段话超过了 50 秒，请分段说。进度已保留。")
            return
        self.previous_pcm=pcm
        self.decision=asyncio.create_task(self.recognize(pcm,self.last_noise,self.input_epoch))

    async def mic(self,data):
        self.buf.extend(data)
        while len(self.buf)>=640:
            frame=bytes(self.buf[:640]);del self.buf[:640]
            level=audioop.rms(frame,2)
            if not self.voice:
                self.pre.append(frame)
                if level>=390:
                    if not self.loud:self.onset_ack=self.a.ack
                    self.loud+=1
                else:self.loud=0
                if self.loud<2:continue
                self.loud=self.quiet=0
                self.serial+=1
                await self.foreground(self.a.turn,min(self.a.sent,self.onset_ack))
                self.voice=bytearray(self.previous_pcm+b''.join(self.pre))
                self.previous_pcm=b''
                self.pre.clear()
                self.last_noise=now()
                self.count=0
                await self.event("vad",active=True)
                continue
            if len(self.voice)<1600000:
                self.voice.extend(frame)
            else:self.overflow=True
            self.count+=1
            self.quiet=self.quiet+1 if level<260 else 0
            if not self.quiet:self.last_noise=now()
            if (self.count%38==0 and self.quiet<4 and not self.bypass and not self.overflow
                    and (not self.partial or self.partial.done())):
                self.partial=asyncio.create_task(self.on_partial(bytes(self.voice[-256000:]),self.serial))
            if not self.manual and self.quiet>=self.wait_frames:
                await self.finish_input()

    async def close(self):
        jobs=[j for j in (self.task,self.partial,self.decision) if j]
        for j in jobs:j.cancel()
        await asyncio.gather(*jobs,return_exceptions=True)
