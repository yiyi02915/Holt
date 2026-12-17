"""Deterministic boundary tests. Model calls and PCM are doubles only in this file."""
import asyncio
import unittest
from unittest.mock import patch
from .coach import control, end_request
from .engine import Session
from S2S_pipeline.experiment.playback import Phase


async def fake_audio(text, seed, cache):
    for _ in range(3):
        yield bytes(200), False


async def intent(text):
    return control(text) or text, {'tokens': 1}


class ReferenceIntent(unittest.IsolatedAsyncioTestCase):
    async def test_previous_is_not_first_even_when_the_model_confuses_them(self):
        from .coach import understand
        with patch('voice.coach.one', return_value={'text': 'N', 'tokens': 1}):
            for text in ['上一项是什么？', '上一个单词是什么？', '上一条是什么？']:
                self.assertEqual((await understand(text))[0], 'last')
            self.assertEqual((await understand('第一个词是什么？'))[0], 'first')
        with patch('voice.coach.one', return_value={'text': 'H', 'tokens': 1}):
            self.assertEqual((await understand('上一个词怎么拼？'))[0], 'spell')


class StopMemory(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.events = []
        async def send(event):
            self.events.append(event)
        self.s = Session('C', send)
        for module, fake in [('voice.engine.output', fake_audio),
                             ('voice.engine.understand', intent)]:
            p = patch(module, fake)
            p.start()
            self.addCleanup(p.stop)
        self.addAsyncCleanup(self.s.close)

    def kinds(self, kind):
        return [e for e in self.events if isinstance(e, dict) and e['type'] == kind]

    async def play(self, text):
        await self.s.answer(text)
        await self.s.task
        return self.s.a.turn

    async def finish(self):
        await self.s.ack(self.s.a.turn, self.s.a.sent)
        self.assertEqual(self.s.a.phase, Phase.DONE)

    async def test_double_stop_freezes_onset_even_when_ack_arrives_late(self):
        t = await self.play('fruit')
        await self.s.ack(t, 420)
        await self.s.onset(t, 400)
        await self.s.ack(t, 900)
        await self.s.silence()
        await self.s.silence()
        self.assertEqual((self.s.coach.cursor, self.s.coach.last), (1, 'apple'))
        self.assertEqual(self.s.a.boundary, 400)
        await self.play('last')
        self.assertEqual(self.s.a.units[0].text, '苹果，apple。')
        await self.finish()
        await self.play('继续')
        await self.s.ack(t, 600)
        self.assertEqual(self.s.a.ack, 0)
        self.assertEqual([u.text for u in self.s.a.units], ['香蕉，banana。', '橙子，orange。'])
        await self.finish()
        self.assertEqual(self.s.coach.cursor, 3)

    async def test_before_first_packet(self):
        await self.s.answer('animal')
        await self.s.silence()
        self.assertEqual(self.s.a.sent, 0)
        self.assertEqual(self.s.coach.cursor, 0)
        await self.play('继续')
        self.assertEqual(self.s.a.units[0].text, '小猫，cat。')

    async def test_end_activity_keeps_snapshot_until_explicit_erase(self):
        for text in ['算了，不用再说。', '算了不用再说了', '就到这里吧']:
            self.assertTrue(end_request(text))
            t = await self.play('color')
            await self.s.ack(t, 600)
            await self.s.answer(text)
            self.assertIsNone(self.s.coach.deck)
            self.assertEqual(self.s.memory()['last'], 'blue')
            self.assertTrue(self.s.memory()['archived'])
            await self.play('继续')
            self.assertEqual([u.text for u in self.s.a.units], ['绿色，green。'])
            await self.s.silence('cancel')
            self.assertIsNone(self.s.memory()['deck'])
            self.assertIsNone(self.s.archive)

    async def test_manual_waits_through_long_silence(self):
        t = await self.play('animal')
        await self.s.ack(t, 347)
        self.s.manual = True
        loud = b'\x00\x07' * 320
        await self.s.mic(loud * 3 + bytes(640 * 480))
        self.assertEqual(self.s.a.phase, Phase.HOLD)
        self.assertFalse(self.kinds('continue'))
        self.assertIsNone(self.s.decision)
        with patch('voice.engine.one', return_value={'text': '停止', 'compute_ms': 1}):
            await self.s.finish_input()
            await self.s.decision
        self.assertEqual(self.s.coach.cursor, 1)
        self.assertEqual(self.s.a.phase, Phase.PAUSED)

    async def test_split_utterance_is_one_request(self):
        t = await self.play('fruit')
        await self.s.ack(t, 315)
        loud = b'\x00\x07' * 320
        await self.s.mic(loud * 4 + bytes(640 * 43) + loud * 4 + bytes(640 * 67))
        self.assertEqual(self.s.a.phase, Phase.HOLD)
        self.assertIsNone(self.s.decision)
        with patch('voice.engine.one', return_value={'text': 'last', 'compute_ms': 1}):
            await self.s.mic(bytes(640))
            await self.s.decision
            await self.s.task
        self.assertEqual(len(self.kinds('start')), 2)
        self.assertEqual(self.s.a.units[0].text, '苹果，apple。')

    async def test_silence_after_unclear_input_does_not_restart(self):
        t = await self.play('animal')
        await self.s.foreground(t, 610)
        await self.s.finish_input()
        self.assertTrue(self.kinds('clarify'))
        self.assertFalse(self.kinds('continue'))
        self.assertEqual(self.s.memory()['last'], 'dog')

    async def test_stop_during_free_generation(self):
        waiting = asyncio.Event()
        async def slow(*args, **kwargs):
            waiting.set()
            await asyncio.Future()
        with patch('voice.coach.one', slow):
            self.s.decision = asyncio.create_task(self.s.answer('free'))
            await asyncio.wait_for(waiting.wait(), 1)
            await self.s.silence()
            self.assertTrue(self.s.memory()['has_reply'])
            self.assertFalse(self.kinds('start'))
        with patch('voice.coach.one', return_value={'text': '第一句。第二句。', 'tokens': 7}):
            t = await self.play('继续')
        await self.s.ack(t, 305)
        await self.s.silence()
        await self.play('继续')
        self.assertEqual([u.text for u in self.s.a.units], ['第二句。'])
        await self.finish()

    async def test_timing_is_emitted_once_per_turn(self):
        await self.play('school')
        await self.finish()
        self.assertEqual(len(self.kinds('latency')), 1)

    async def test_controls(self):
        for word in ['停止', '请暂停一下', '停', '等一下', '先别说', 'Stop!']:
            self.assertEqual(control(word), 'pause')
        for word in ['停止的英文怎么说', '不要停止', '我没有要取消任务']:
            self.assertIsNone(control(word))
        self.assertEqual(control('清空记忆'), 'cancel')
        self.assertFalse(end_request('取消任务'))
