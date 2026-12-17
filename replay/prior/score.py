"""Independent, non-model scorer. Reads only frozen scripts, lengths and observable outputs."""
import csv,json,re,math,wave,hashlib,sys,itertools,statistics
from pathlib import Path
import numpy as np
def read(f):return json.loads(Path(f).read_text())
def norm(x):return re.sub(r'[\W_]+','',(''.join(x) if type(x)==list else x).lower())
def same(x,y):return norm(x)==norm(y) and bool(norm(y))
def coverage(lines,anchors):
 s=norm(lines);idx=[s.find(a) for a in anchors]
 return all(s.count(a)==1 for a in anchors) and idx==sorted(idx)
def export(f,rows):
 with open(f,'w',encoding='utf-8-sig',newline='') as fp:
  w=csv.DictWriter(fp,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def stats(x):
 x=np.array(x,dtype=float);return dict(n=len(x),mean=round(x.mean(),2),p50=round(float(np.median(x)),2),p95=round(float(np.percentile(x,95)),2)) if len(x) else dict(n=0,mean=None,p50=None,p95=None)
def main():
 tasks=read('data/tasks.json');out=[];lag=[];fidelity=[];bad=[];times=[]
 for t in tasks:
  i=t['id'];inputs=Path(f'data/traces/{i}.json')
  if not inputs.exists() or not all(Path('runs/native/'+i+'-'+m+'.json').exists() for m in ('A','B','C0','E','C')):continue
  tr=read(inputs);lines=tr['lines'];ends=tr['ends'];anchor=t['anchors'];target=t['target'];valid=target!=None and len(lines)>=target
  cut=None
  if valid:
   a=ends[target-2];b=ends[target-1];cut=a+round((b-a)*t['fraction'])
   assert a<cut<b
   with wave.open(str(inputs.with_suffix('.wav')),'rb') as wav:
    assert wav.getframerate()==22050 and wav.getnframes()==ends[-1]
    data=wav.readframes(10**8);assert hashlib.sha256(data).hexdigest()==tr['pcm_sha256']
    wav.rewind();transported=0
    # A separate 20 ms PCM reader, independent of the ledger and state machine.
    while transported<cut:transported+=len(wav.readframes(min(441,cut-transported)))//2
   k=sum(e<=transported for e in ends)
   assert k==target-1 and transported==cut
   for delay in (0,400,1400):
    pred=sum(220*sum(len(s.strip()) for s in lines[:n+1])<=cut/22.05+delay for n in range(len(lines)))
    lag.append(dict(id=i,split=t['split'],stall_ms=delay,truth=k,estimate=pred,diff=pred-k,correct=int(pred==k)))
  times.append(dict(id=i,split=t['split'],llm_first_ms=tr['first_sentence_ms'],llm_full_ms=tr['full_ms'],tts_first_ms=tr['first_chunk_ms'][0],duration_s=round(ends[-1]/22050,2)))
  for m in ['A','B','C0','E','C','oracle']:
   p=read(f'runs/native/{i}-{m}.json')
   assert i==p['id'] and cut==p['position']
   actual=p['played']+p['reply']
   if p['second']:
    actual=p['played']+p['reply'][:1]+p['second']['reply']
   asok=not t['aside'] or bool(re.search('七|7',norm(p['aside'])))
   task=coverage(actual,anchor) and asok and not p.get('unexpected')
   ss=coverage(lines,anchor)
   recall=resume=stop=double=ack=first=None
   if target is not None:
    if not valid:task=False
    ack=bool(valid and p['ack']==('别说' not in t['commands'][0]) and p['pause_action'])
    stop=bool(valid and p['stopped'] and p['pause_action'] and ack)
    recall=bool(valid and same(p['recall'],lines[target-2]))
    resume=bool(valid and same(p['reply'],lines[target-1:]))
    first=bool(valid and p['reply'] and same(p['reply'][0],lines[target-1]))
    if t['secondary']:
     z=p['second'];double=bool(valid and z and same(z['recall'],lines[target-1]) and same(z['reply'],lines[target:]))
     resume=resume and double
    if valid and m=='C':
     fidelity.append(dict(id=i,split=t['split'],frame=cut,n_complete=k,expected=lines[k-1],checkpoint=p['checkpoint'],match=int(same(p['checkpoint'],lines[k-1]))))
   joint=bool(task and (not target or (recall and resume and stop)))
   row=dict(id=i,split=t['split'],mode=m,scenario=t['scenario'],setup=ss,valid=valid,task=task,stop=stop,recall=recall,first=first,resume=resume,double=double,joint=joint)
   out.append({n:(int(x) if type(x)==bool else x) for n,x in row.items()})
   if not joint:
    bad.append(dict(**row,script=t['prompt'],answer=lines,asr=p.get('asr'),aside=p['aside'],recall_text=p['recall'],continuation=p['reply'],second=p['second']))
 print('Scored',len(out),'rows',len(out)//6,'prompts')
 if len(out)!=600 and '--partial' not in sys.argv:raise ValueError('incomplete')
 if not out:return
 scores=[]
 for split in ['dev','main','transfer','test']:
  part=[r for r in out if r['split']==split or (split=='test' and r['split']!='dev')]
  for mode in ['A','B','C0','E','C','oracle']:
   group=[r for r in part if r['mode']==mode]
   if not group:continue
   s=dict(split=split,mode=mode,n=len(group))
   for f in ['setup','task','stop','recall','first','resume','double','joint']:
    values=[r[f] for r in group if r[f] is not None];s[f]=sum(values);s[f+'_n']=len(values)
   scores.append(s)
   if split=='test':print(mode,' '.join(f"{f}={s[f]}/{s[f+'_n']}" for f in ('task','stop','recall','resume','double','joint')))
 export('runs/by_task.csv',out);export('runs/main.csv',scores);export('runs/latency_raw.csv',times)
 if lag:export('runs/clock.csv',lag)
 if fidelity:export('runs/fidelity.csv',fidelity)
 Path('runs/failures.json').write_text(json.dumps(bad,ensure_ascii=False,indent=1))
 test=[r for r in out if r['split']!='dev'];exp=[r for r in lag if r['split']!='dev']
 if not test:return
 # paired percentile intervals by resampling whole topics rather than isolated turns
 paired=[];rng=np.random.default_rng(7302)
 for b in ('A','B','C0','E'):
  for f in ('task','joint','resume'):
   diff=[]
   for mode in ('C',b):
    v=[x[f] for x in test if x['mode']==mode and x[f]!=None];diff.append(np.array(v))
   if len(diff[0])!=(64 if f=='resume' else 80):continue
   x=(diff[0]-diff[1]).reshape(16,-1).mean(axis=1)
   bs=x[rng.integers(0,16,size=(5000,16))].mean(axis=1)
   paired.append(dict(metric=f,contrast='C-'+b,delta_pp=round(x.mean()*100,2),low=round(np.percentile(bs,2.5)*100,2),high=round(np.percentile(bs,97.5)*100,2)))
 if paired:export('runs/contrasts.csv',paired)
 for d in [0,400,1400]:
  group=[r for r in exp if r['stall_ms']==d]
  print('clock',d,sum(r['correct'] for r in group),len(group))
 print('checkpoint agreement',sum(r['match'] for r in fidelity if r['split']!='dev'),len(exp)//3)
 timed=[dict(metric=f,**stats([r[f] for r in times if r['split']!='dev'])) for f in ('llm_first_ms','llm_full_ms','tts_first_ms','duration_s')]
 export('runs/synthesis.csv',timed)
if __name__=='__main__':main()
