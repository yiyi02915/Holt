"""Post-hoc ASR prompt sensitivity. Do not use for primary scores or tuning frozen tasks."""
from pathlib import Path
import wave,asyncio,json
from voice.rpc import one,encode
from voice.check_talk import request
from voice.talk import intent
from collect import save
from score import read,export
from voice.rpc import wav
negatives=['积蓄。','我的积蓄不太多。','我想聊聊怎么攒钱。','我想听一首歌。','你刚说的地方在哪里？','雨停了吗？','继续教育是什么意思？','暂停键在哪里？','我并没有让你停。','说到哪儿算哪儿吧。','刚才那种音乐叫什么名字？','这个想法挺有趣的。']
hint='这是中文语音对话。对方可能继续聊天，也可能要求暂停、回忆上一句或继续往下说。请如实转写原话。'
async def main():
 rows=[];folder=Path('runs/asr_probe');folder.mkdir(exist_ok=True)
 for idx,(q,lab) in enumerate([(r['reference'],r['expected']) for r in read('runs/commands.json')[:15]]+[(q,'chat') for q in negatives]):
  dst=folder/f'{idx:02d}.json'
  if not dst.exists():
   audio=Path('data/clips')/f'{idx:02d}.wav' if idx<15 else dst.with_suffix('.wav')
   if not audio.exists():wav(audio,await request(q),16000)
   with wave.open(str(audio),'rb') as w:pcm=w.readframes(w.getnframes())
   d=dict(id=idx,reference=q,label=lab)
   for k,c in [('plain',''),('hint',hint)]:
    x=await one('asr',audio=encode(pcm),language='Chinese',context=c)
    d[k]=x['text'];d[k+'_intent']=intent(x['text'])
   save(dst,d)
  rows.append(read(dst))
 export('runs/hint.csv',rows)
 for subset in (rows[:15],rows[15:]):
  for k in ['plain','hint']:
   print(k,sum(d[k+'_intent']==d['label'] for d in subset),len(subset))
  for d in subset:
   if d['plain_intent']!=d['label'] or d['hint_intent']!=d['label']:print(d)
if __name__=='__main__':asyncio.run(main())
