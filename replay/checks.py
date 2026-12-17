"""Fast checks requiring no GPU, no user audio, no models."""
import unittest,asyncio,random,json
from pathlib import Path
from paired import ledger,cut,ask
from voice.talk import Conversation,Sentence,intent,confirm_pause
from score import coverage,same
class Checks(unittest.IsolatedAsyncioTestCase):
 def setUp(self):
  self.lines=['甲一。','乙二。','丙三。','丁四。']
  self.ends=[22050*i for i in range(1,5)]
  self.pcm=bytes(2*self.ends[-1])
 def turn(self,m,n):
  c=Conversation();c.origin='上个计划';c.history.append(('用户','上个计划'));c.rows=[Sentence(s) for s in self.lines]
  cut(c,m,self.lines,self.ends,n,self.pcm);return c
 def test_boundaries(self):
  for p in [0,1,22049,22050,22051,44100,88199]:
   c=self.turn('C',p);self.assertEqual(c.cursor,p//22050)
   self.assertTrue(c.stack)
 def test_history(self):
  for m,k in [('A',4),('B',0),('C0',4),('C',1)]:
   c=self.turn(m,35000)
   self.assertEqual(c.history[0],('用户','上个计划'))
   self.assertEqual(c.cursor,k)
 async def test_restart(self):
  for p in [1,22049,22050,33075,74001]:
   c=self.turn('C',p)
   self.assertEqual(await ask(c,'继续。'),self.lines[p//22050:])
 def test_commands(self):
  for item in json.loads(Path('data/tasks.json').read_text()):
   self.assertEqual(list(map(intent,item['commands'])),['pause','recall','resume'])
   self.assertEqual(confirm_pause(item['commands'][0]),'别说' not in item['commands'][0])
 def test_checker(self):
  self.assertTrue(coverage(self.lines,list('甲乙丙丁')))
  for bad in [self.lines[1:],self.lines+self.lines[:1],list(reversed(self.lines))]:
   self.assertFalse(coverage(bad,list('甲乙丙丁')))
  self.assertFalse(same('',[]));self.assertFalse(same(self.lines,self.lines[1:]))
 def test_splits(self):
  rows=json.loads(Path('data/tasks.json').read_text());self.assertEqual(len({d['prompt'] for d in rows}),100)
  groups=[set(d['topic'] for d in rows if d['split']==k) for k in ['dev','main','transfer']]
  self.assertEqual([len(g) for g in groups],[4,12,4]);self.assertEqual(len(set.union(*groups)),20)
if __name__=='__main__':unittest.main()
