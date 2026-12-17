"""Turn safety checks for the default conversational service, no devices needed."""
import asyncio
import unittest
from unittest.mock import patch
from .talk import TalkSession, Conversation, intent, sentences
from .engine import Phase, ASR_CONTEXT, now
from .monitor import Monitor, Call

async def fake(self,text,seed,cache):
    yield bytes(400), False

class TestHolt(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.events=[]
        async def send(r):self.events.append(r)
        self.s=TalkSession('C',send)
        self.real_output=self.s.audio_output
        p=patch.object(TalkSession,'audio_output',fake)
        p.start()
        self.addCleanup(p.stop)
        self.addAsyncCleanup(self.s.close)

    async def play(self,text):
        await self.s.answer(text)
        if self.s.task and not self.s.task.cancelled():
            await self.s.task

    async def done(self):
        await self.s.ack(self.s.a.turn,self.s.a.sent)

    async def ask(self):
        with patch("voice.talk.one",return_value={'text':'山上有座小屋。屋里住着一位画家。他养了一只猫。'}):
            await self.play("用三句话讲一个故事")

    async def start_aside(self):
        await self.ask()
        await self.s.ack(1,250)
        await self.play('你是谁？')
        await self.s.ack(2,240)
        self.assertEqual(len(self.s.coach.stack),1)

    async def test_resume_during_aside_returns_to_parent(self):
        await self.start_aside()
        await self.s.onset(2,240)
        await self.s.answer('继续往下说。',{'input':'audio','origin':now()})
        await self.s.task
        self.assertEqual([u.text for u in self.s.a.units],['屋里住着一位画家。','他养了一只猫。'])
        self.assertFalse(self.s.coach.stack)
        self.assertIn('你的语音助手',str(self.s.coach.history))
        self.assertNotIn('陪你聊聊',str(self.s.coach.history))
        self.assertEqual([e['turn'] for e in self.events if isinstance(e,dict) and e['type']=='stop'],[1,2])

    async def test_explicit_pause_of_aside_keeps_both_checkpoints(self):
        await self.start_aside()
        await self.play('暂停')
        self.assertEqual(len(self.s.coach.stack),2)
        await self.play('继续')
        self.assertIn('陪你聊聊',self.s.a.units[0].text)
        await self.done()
        await self.play('继续')
        self.assertEqual(self.s.a.units[0].text,'屋里住着一位画家。')

    async def test_aside_homophone_needs_confirmation_and_no_financial_context(self):
        await self.start_aside()
        await self.s.onset(2,240)
        for topic,second,want in [('你是谁','继续。','继续。'),('你是谁','积蓄。','积蓄。'),
                                  ('谈谈工资','继续。','积蓄。')]:
            self.s.coach.origin=topic
            with patch('voice.engine.one',return_value={'text':'积蓄。','compute_ms':7}), patch(
                    'voice.talk.one',return_value={'text':second,'compute_ms':8}):
                result=await self.s.decode(bytes(17000))
            self.assertEqual(result['text'],want)

    async def test_stop_does_not_forget_or_commit_unsaid(self):
        await self.ask()
        await self.s.ack(1,275)
        await self.s.silence()
        await self.s.silence()
        self.assertEqual(self.s.memory()['last'],'山上有座小屋。')
        self.assertNotIn('画家',str(self.s.coach.history))
        await self.play('你说了什么呀？刚才。')
        self.assertEqual([r.text for r in self.s.a.units],['山上有座小屋。'])
        await self.done()
        await self.play('继续往下说。')
        self.assertEqual([x.text for x in self.s.a.units],['屋里住着一位画家。','他养了一只猫。'])
        await self.s.ack(1,400)
        self.assertEqual(self.s.a.ack,0)
        await self.done()
        self.assertFalse(self.s.memory()['has_reply'])

    async def test_first_sentence_unfinished(self):
        await self.ask()
        await self.s.ack(1,80)
        await self.s.answer('停一下')
        self.assertFalse(self.s.memory()['last'])
        await self.play('刚才说到哪儿了')
        self.assertIn('没说完',self.s.a.units[0].text)
        await self.done()
        await self.play('继续')
        self.assertEqual(self.s.a.units[0].text,'山上有座小屋。')

    def mark_voice(self):
        # Force speech decisions to exercise exact state-machine boundaries.
        from collections import deque
        class Marked:
            recent=deque()
            p=0.
            def feed(self,b):
                self.p=float(any(b))
                return True
            def starts(self):return self.p>.5
        self.s.vad=Marked()

    async def test_adaptive_endpoint_restarts(self):
        self.mark_voice()
        await self.ask()
        await self.s.ack(1,230)
        loud=b'\x00\x07'*320
        await self.s.mic(loud*3+bytes(10*640))
        self.assertIsNone(self.s.decision)
        self.assertEqual(self.s.a.phase,Phase.PLAYING)
        await self.s.mic(loud*2+bytes(10*640))
        self.assertIsNone(self.s.decision)
        with patch('voice.engine.one',return_value={'text':'停一下','compute_ms':1}) as request:
            await self.s.mic(bytes(11*640))
            await self.s.decision
            self.assertEqual(request.call_args.kwargs['context'],'')
        self.assertEqual(self.s.a.phase,Phase.PAUSED)
        vad=[e for e in self.events if isinstance(e,dict) and e.get('type')=='vad']
        self.assertLessEqual(vad[-1]['silence_ms'],420)
        self.assertEqual(self.s.memory()['last'],'山上有座小屋。')

    async def test_prompt_leak_does_not_cut_or_switch_subject(self):
        self.mark_voice()
        await self.ask()
        await self.s.ack(1,215)
        with patch('voice.engine.one',return_value={'text':ASR_CONTEXT,'compute_ms':1}):
            await self.s.mic(b'\x00\x07'*960+bytes(640*150))
            await self.s.decision
        self.assertEqual(self.s.a.phase,Phase.PLAYING)
        self.assertEqual(self.events[-1]['type'],'overlap_ignored')
        self.assertNotIn(ASR_CONTEXT,str(self.events))

    async def test_user_and_assistant_are_distinct(self):
        await self.ask()
        await self.done()
        await self.play('我刚才说了什么？')
        self.assertIn('讲一个故事',self.s.a.units[0].text)
        await self.done()
        await self.play('你刚才说到哪了？')
        self.assertEqual('他养了一只猫。',self.s.a.units[0].text)

    async def test_interrupt_before_model_reply(self):
        started=asyncio.Event()
        async def slow(*a,**k):
            started.set()
            await asyncio.Future()
        with patch('voice.talk.one',slow):
            self.s.decision=asyncio.create_task(self.s.answer('用一句话推荐一本小说'))
            await asyncio.wait_for(started.wait(),1)
            await self.s.silence()
            self.assertEqual(self.s.memory()['topic'],'用一句话推荐一本小说')
        with patch('voice.talk.one',return_value={'text':'试试小王子。'}):
            await self.play('继续')
        self.assertEqual(self.s.a.units[0].text,'试试小王子。')

    async def test_followup_then_resume(self):
        await self.ask()
        await self.s.ack(1,202)
        await self.play('你是谁？可以介绍一下自己吗？')
        self.assertIn('霍尔特',self.s.a.units[0].text)
        await self.done()
        await self.play('继续')
        self.assertEqual(self.s.a.units[0].text,'屋里住着一位画家。')
        await self.s.silence('cancel')
        self.assertFalse(self.s.memory()['has_reply'])
        self.assertFalse(self.s.coach.history)

    async def test_weather_and_general_intent(self):
        await self.play('今天天气怎么样呀？')
        self.assertIn('查不到',self.s.a.units[0].text)
        for q in ('水果真好吃','你不要停止','想去看海','我喜欢学英语','你为什么不继续说话'):
            self.assertEqual(intent(q),'chat')
        for q in ('等一下','先别说','暂停','停止','等等我还没说完'):
            self.assertEqual(intent(q),'pause')

    async def test_count_never_guesses(self):
        await self.play('你给我从一数到十。')
        self.assertEqual(len(self.s.a.units),10)
        await self.s.ack(1,708)
        await self.s.silence()
        await self.play('你现在数到几了？')
        self.assertEqual(self.s.a.units[0].text,'刚才数到了三。')
        await self.done()
        await self.play('继续')
        self.assertEqual(self.s.a.units[0].text,'四。')
        self.assertEqual(self.s.a.units[-1].text,'十。')
        await self.done()
        await self.play('你刚才数到哪里了？')
        self.assertEqual(self.s.a.units[0].text,'刚才数到了十。')

    async def test_chat_quality_and_role_grounding(self):
        with patch('voice.talk.one',side_effect=[{'text':'太短。'},
                {'text':'甲。乙。丙。丁。戊。己。'}]) as send:
            await self.play('晚上想去散步')
            self.assertEqual(len(self.s.a.units),5)
            self.assertEqual(send.call_count,2)
            self.assertEqual(send.call_args.kwargs['messages'][-1]['content'],'晚上想去散步')
        start=next(e for e in self.events if isinstance(e,dict) and e['type']=='start')
        self.assertEqual(len(start['durations']),5)
        await self.s.ack(1,410)
        await self.s.silence()
        await self.play('你刚才说了什么？你还记得吗？')
        self.assertEqual(self.s.a.units[0].text,'乙。')
        await self.done()
        await self.play('继续')
        self.assertEqual(self.s.a.units[0].text,'丙。')

    async def test_two_stops_preserve_same_boundary(self):
        await self.ask()
        await self.s.ack(1,320)
        await self.s.silence()
        await self.play('继续')
        await self.s.ack(2,30)
        await self.s.silence()
        self.assertEqual(self.s.memory()['last'],'山上有座小屋。')
        await self.play('继续')
        self.assertEqual(self.s.a.units[0].text,'屋里住着一位画家。')

    async def test_followup_if_model_is_terse(self):
        with patch('voice.talk.one',side_effect=[{'text':'甲。乙。'}, {'text':'甲。'},
                    {'text':'乙。丙。丁。'}]):
            await self.play('聊聊你对音乐的看法')
        self.assertEqual([x.text for x in self.s.a.units],['甲。','乙。','丙。','丁。'])

    async def test_backchannel_preserves_playout_and_original_question(self):
        self.mark_voice()
        await self.ask()
        await self.s.ack(1,300)
        before=list(self.s.coach.history)
        for i,text in enumerate(('嗯。','对。','对，对。','没错。','嗯，对。')):
            with patch('voice.engine.one',return_value={'text':text,'compute_ms':1}):
                await self.s.candidate(1,self.s.a.ack)
                await self.s.mic(bytes([0,7])*320*16+bytes(640*5))
                await self.s.preview
                self.assertEqual(self.s.a.phase,Phase.PLAYING)
                await self.s.ack(1,310+i*10)
                await self.s.mic(bytes(640*16))
                await self.s.decision
            self.assertEqual(self.s.a.phase,Phase.PLAYING)
            self.assertEqual((self.s.a.turn,self.s.a.ack),(1,310+i*10))
            self.assertEqual(self.events[-1]['type'],'backchannel')
            self.assertFalse([m for m in self.events if isinstance(m,dict)
                              and m['type'] in ('hold','stop','continue')])
            self.assertEqual(before,list(self.s.coach.history))
            self.assertFalse(self.s.coach.stack)
            self.assertFalse(self.s.awaiting_resume)
            self.assertEqual(self.s.mic_frame,37*(i+1))
            off=[e for e in self.events if isinstance(e,dict) and e['type']=='vad' and not e['active']][-1]
            self.assertEqual(off['end_frame'],i*37+16)
            self.assertLess(off['start_frame'],off['end_frame'])
        await self.done()
        self.assertEqual(self.s.coach.cursor,3)
        self.assertEqual(self.s.coach.last_user,'用三句话讲一个故事')

    async def test_delayed_ack_preserves_finished_reply(self):
        self.mark_voice()
        await self.ask()
        await self.s.ack(1,520)
        await self.s.mic(bytes([0,7])*320*5)
        await self.done()
        with patch('voice.engine.one',return_value={'text':'对。','compute_ms':1}):
            await self.s.mic(bytes(640*25))
            await self.s.decision
        self.assertEqual(self.events[-1]['type'],'backchannel')
        self.assertEqual(self.s.a.phase,Phase.DONE)
        self.assertEqual(self.s.coach.cursor,3)
        self.assertFalse(self.s.coach.stack)

    async def test_real_interrupt_after_ack_prefix_waits_for_endpoint(self):
        self.mark_voice()
        await self.ask()
        await self.s.ack(1,220)
        await self.s.candidate(1,220)
        await self.s.mic(bytes([0,7])*320*6)
        await self.s.consider_interrupt('嗯，对。')
        await self.s.ack(1,425)
        self.assertEqual(self.s.a.phase,Phase.PLAYING)
        await self.s.consider_interrupt('嗯，但是我想问')
        self.assertEqual(self.s.a.phase,Phase.HOLD)
        self.assertFalse(self.s.decision)
        self.assertEqual(self.s.a.frozen,220)
        with patch('voice.engine.one',return_value={'text':'停一下。','compute_ms':1}):
            await self.s.mic(bytes(640*26))
            await self.s.decision
        self.assertEqual(self.s.a.phase,Phase.PAUSED)
        self.assertEqual(self.s.memory()['last'],'山上有座小屋。')
        self.assertEqual(self.events[-3]['interaction'],'interrupt')

    async def test_closing_mic_during_probe_leaves_output_running(self):
        self.mark_voice()
        await self.ask()
        await self.s.ack(1,275)
        await self.s.mic(bytes([0,7])*320*6)
        await self.s.mic_off()
        self.assertFalse(self.s.waiting or self.s.voice)
        self.assertEqual(self.s.a.phase,Phase.PLAYING)
        self.assertFalse(self.s.coach.stack)

    async def test_cue_ack_never_cancels_the_local_clip(self):
        self.mark_voice()
        await self.s.candidate(0,0,cue=True)
        with patch('voice.engine.one',return_value={'text':'嗯。','compute_ms':1}):
            await self.s.mic(bytes([0,7])*320*6+bytes(640*26))
            await self.s.decision
        self.assertEqual([e['type'] for e in self.events],['vad','vad','backchannel'])

    async def test_overlap_requires_audio_and_an_acknowledged_reply(self):
        await self.ask()
        await self.s.onset(1,0)
        self.assertFalse(self.s.short_feedback('对。',20))
        await self.s.unhold()
        await self.s.ack(1,255)
        self.assertFalse(self.s.short_feedback('对。',20))
        await self.s.onset(1,255)
        for text in ('不对','嗯，但是我想问','对吗','是的？','等一下','先别说了','听我说','继续','嗯，停一下','咳'):
            self.assertFalse(self.s.short_feedback(text,25),text)
        self.assertFalse(self.s.short_feedback('对。',85))
        self.s.speech_end=18
        await self.s.answer('嗯，停一下。',{'input':'audio'})
        self.assertEqual(self.s.a.phase,Phase.PAUSED)
        self.assertEqual(self.events[-1]['action'],'pause')
        self.assertEqual(self.events[-3]['interaction'],'interrupt')
        await self.play('继续')
        self.assertEqual(self.s.a.units[0].text,'屋里住着一位画家。')
        await self.s.ack(2,100)
        await self.play('暂停')
        self.assertEqual(self.events[-3]['interaction'],'text')

    async def test_second_pass_short_feedback_only_for_ambiguous_audio(self):
        await self.ask()
        await self.s.ack(1,300)
        await self.s.onset(1,300)
        self.s.speech_end=19
        for first,want in [('赤达。','是的。'),('不对。','不对。'),('谁？','谁？'),('停。','停。'),('是吗？','是吗？')]:
            with patch('voice.engine.one',return_value={'text':first,'compute_ms':9}), patch(
                    'voice.talk.one',return_value={'text':'是的。','compute_ms':8}):
                result=await self.s.decode(bytes(17000))
                self.assertEqual(result['text'],want)
                if first=='赤达。':self.assertEqual(result['compute_ms'],17)

    async def test_uncertain_filler_without_timing_preserves_interruption(self):
        await self.ask()
        await self.s.ack(1,300)
        await self.s.onset(1,300)
        await self.s.answer('嗯。',{'input':'audio'})
        self.assertEqual(self.s.memory()['last'],'山上有座小屋。')
        self.assertTrue(self.s.memory()['has_reply'])
        await self.play('继续')
        self.assertEqual(self.s.a.units[0].text,'屋里住着一位画家。')

    async def test_incomplete_phrase_gets_more_time(self):
        self.mark_voice()
        with patch('voice.engine.one',return_value={'text':'我想','compute_ms':1}):
            await self.s.mic(bytes([0,7])*1920+bytes(640*6))
            await self.s.preview
            await self.s.mic(bytes(640*20))
            self.assertFalse(self.s.decision)
            await self.s.mic(bytes([0,7])*960)
            self.assertIsNone(self.s.preview)
            self.assertFalse(self.s.coach.history)

    async def test_stop_discards_preview(self):
        self.mark_voice()
        with patch('voice.engine.one',return_value={'text':'你好','compute_ms':1}):
            await self.s.mic(bytes([0,7])*960+bytes(640*6))
            await self.s.preview
            await self.s.silence()
            await self.s.mic(bytes(640*151))
            self.assertFalse(self.s.task)
            self.assertIsNone(self.s.preview)
            self.assertFalse(self.s.coach.history)

    async def test_noise_never_retires_a_turn(self):
        await self.ask()
        await self.s.ack(1,290)
        await self.s.candidate(1,290)
        await self.s.mic(bytes(640*40))
        self.assertTrue(any(isinstance(r,dict) and r['type']=='dismiss' for r in self.events))
        self.assertEqual(self.s.a.phase,Phase.PLAYING)
        self.assertFalse(self.s.waiting)
        self.assertEqual(self.s.a.ack,290)
        await self.s.candidate(1,290)
        await self.s.silence()
        await self.s.mic(bytes(640*50))
        self.assertEqual(self.s.a.phase,Phase.PAUSED)
        self.assertTrue(self.s.memory()['has_reply'])

    async def test_voice_during_generation_and_stopping_early(self):
        sent=asyncio.Event()
        async def chunks(*args,**kw):
            yield dict(text='首句。',done=False,tokens=3)
            await sent.wait()
            yield dict(text='首句。第二句。第三句。第四句。',done=True,tokens=3)
        self.s.coach.streaming=True
        with patch('voice.talk.call',chunks):
            await self.s.answer('找个话题')
            await asyncio.sleep(.01)
            self.assertEqual(self.s.a.units[0].text,'首句。')
            await self.s.ack(1,200)
            await self.s.silence()
            self.assertEqual(self.s.memory()['last'],'首句。')
            sent.set()
            await self.play('继续')
            self.assertEqual([x.text for x in self.s.a.units],['第二句。','第三句。','第四句。'])

    async def test_confirmation_is_not_an_answer(self):
        await self.ask()
        await self.s.ack(1,275)
        for command,ok in [('停一下',True),('等一下，别说了。',True),('别说了',True),('先别说话',True),('别出声',False),('停一下，不用回复',False),('听我说',False),('暂停',True)]:
            await self.s.answer(command)
            self.assertEqual(self.events[-1]['action'],'pause')
            self.assertEqual(self.events[-1]['confirm'],ok)
            self.assertEqual(self.s.memory()['last'],'山上有座小屋。')
            self.assertEqual(self.s.a.turn,1)
        await self.play('继续')
        self.assertEqual(self.s.a.units[0].text,'屋里住着一位画家。')

    async def test_stream_second_before_completion(self):
        tail=asyncio.Event()
        async def chunks(*a,**kw):
            yield dict(text='第一句。第',tokens=4,done=False)
            await asyncio.sleep(.005)
            yield dict(text='第一句。第二句。第',tokens=8,done=False)
            await tail.wait()
            yield dict(text='第一句。第二句。第三句。第四句。',tokens=16,done=True)
        self.s.coach.streaming=True
        with patch('voice.talk.call',chunks):
            await self.s.answer('随便说说')
            await asyncio.sleep(.04)
            self.assertEqual([x.text for x in self.s.a.units],['第一句。','第二句。'])
            tail.set()
            await asyncio.wait_for(self.s.task,1)
            self.assertEqual(len(self.s.a.units),4)

    async def test_keep_only_finished_audio_and_clear_on_cancel(self):
        from .talk import TalkSession
        # The class mock above replaces audio_output. Use the production method.
        real=self.real_output
        seen=[]
        async def chunks(text,voice,seed):
            seen.append(text)
            yield b'abc'
            yield b'def'
        async def render(text):return [p async for p in real(text,17,False)]
        with patch('voice.talk.synth',chunks):
            first=await render("完整")
            stream=real("未完",17,False)
            await stream.__anext__()
            await stream.aclose()
            self.s.repeating=True
            repeated=await render("完整")
            await render("未完")
            self.assertEqual(seen,["完整","未完","未完"])
            self.assertEqual([p for p,c in first],[p for p,c in repeated])
            self.assertTrue(all(c for p,c in repeated))
            await self.s.silence('cancel')
            self.assertFalse(self.s.voices)

    async def test_cache_protocol_is_session_scoped(self):
        import struct
        from .transport import ReplayBlocks
        cache=ReplayBlocks()
        pcm=bytes(4800)
        original=await cache.encode(pcm,b'')
        ref=await cache.encode(pcm,b'')
        self.assertEqual(original[8:12],b'HOP1')
        self.assertEqual(ref,struct.pack('<4sI',b'HRF1',1))
        self.assertEqual((await cache.encode(pcm,b'00'))[:4],b'HST1')
        self.assertEqual((await ReplayBlocks().encode(pcm,b''))[:4],b'HST1')

    async def test_no_idle_input_or_action(self):
        await self.s.mic(bytes(640*550))
        self.assertFalse(self.s.decision or self.s.voice or self.s.waiting or self.events)

    async def test_departure_time(self):
        from .departure import departure
        self.assertIn('四点二十分',departure('七点的飞机，到机场要四十分钟，提前两小时到，几点出发？'))
        self.assertIn('十六点零五分',departure('下午六点半的火车，路上要55分钟，希望提前90分钟到，几点走？'))
        self.assertIn('前一天二十三点',departure('凌晨一点开会，提前一小时到，路上一小时，几点出发'))
        self.assertIsNone(departure('我下午几点出发？'))

    async def test_diagnostics_private_and_clearable(self):
        m=Monitor()
        c=Call(m)
        c.server({'type':'final','text':'sanity'})
        self.assertFalse(m.rows)
        c.settings({'diagnostics':True})
        c.server({'type':'final','text':'sanity'})
        self.assertEqual(len(m.rows),1)
        c.settings({'diagnostics':False})
        self.assertFalse(m.rows)
