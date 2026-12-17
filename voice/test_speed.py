import asyncio,os,unittest
from unittest.mock import patch,AsyncMock
from .talk import TalkSession
from . import rpc
class TestFastVoice(unittest.IsolatedAsyncioTestCase):
 async def test_fallback_before_first_pcm(self):
  calls=[]
  async def worker(kind,**kw):
   calls.append(kind)
   if kind=='holt17.tts':raise ConnectionRefusedError()
   yield dict(audio=rpc.encode(b'one'))
  with patch('voice.rpc.call',worker),patch.dict(os.environ,HOLT_FAST_TTS='1'):
   self.assertEqual([p async for p in rpc.synth('hello','中文男')],[b'one'])
  self.assertEqual(calls,['holt17.tts','tts'])
 async def test_no_double_play(self):
  calls=[]
  async def worker(kind,**kw):
   calls.append(kind)
   yield dict(audio=rpc.encode(b'one'))
   raise ConnectionResetError()
  with patch('voice.rpc.call',worker),patch.dict(os.environ,HOLT_FAST_TTS='1'):
   with self.assertRaises(ConnectionResetError):
    [p async for p in rpc.synth('hello','中文男')]
  self.assertEqual(calls,['holt17.tts'])
 async def test_state_scoped_recognition(self):
  for paused,word,topic,want,calls in ((True,'积蓄。','音乐','继续。',1),(True,'嗯。','音乐','嗯。',0),(False,'积蓄。','音乐','积蓄。',0),(True,'积蓄。','工资和存款','积蓄。',0),(True,'你刚刚说过哪儿啊？','音乐','刚才说到哪里了？',0)):
   with self.subTest(phrase=word,topic=topic,paused=paused):
    s=TalkSession('C',AsyncMock(),streaming=True)
    s.awaiting_resume=paused
    with patch.object(s.coach,'checkpoint',return_value=(topic,'')),patch('voice.hearing.Listener.decode',new=AsyncMock(return_value={'text':word,'compute_ms':1})),patch('voice.talk.one',new=AsyncMock(return_value={'text':'继续。','compute_ms':1})) as retry:
     self.assertEqual((await s.decode(bytes(6400)))['text'],want)
     self.assertEqual(retry.await_count,calls)
    await s.close()
