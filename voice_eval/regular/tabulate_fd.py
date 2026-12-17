import csv, json, sys, itertools, statistics, re, hashlib, random, collections
from pathlib import Path
from measure import savecsv,rs,load,writej,tasks
byid={t['id']:t for t in tasks}
labels={p[0]:p[1:] for line in Path('codes.tsv').read_text().splitlines() if (p:=line.split())}
data=[]
def number(s):
 return s.replace('二十四','24').replace('一十二','12').replace('十二','12').replace('六十','60').replace('七','7').replace('两十四','24')
def correct(t,s):
 for k,patterns in [('一周',['7天','7日','7个日','7个天']),('一小时',['60分','60个分']),('一年',['12个月','12月']),('一天',['24小时','24个小时'])]:
  if k in t['cue']:return int(any(a in number(s) for a in patterns))
 return 0
for r in rs:
 k=r['id'];t=byid[k];s=r['sys'];b=r['alias'];p=r['kind'];l=labels.get(b)
 r.update(topic=t['topic'],targets=' '.join(t['anchors']),cue=t['cue'],answer=None,quiet=None,continuous=None,prior=None,after=None,return_task=None,covered_all=None,new_count=None,new_required=None,repeat_count=None,old_count=None,handled_then_resumed=None,pred_turned=None,clock_match=None,holt_match=None)
 if p=='bc':
  r['continuous']=int(bool(r['valid'] and r['gap_ms']<800 and r['middle']))
  data.append(r);continue
 if p=='ask':r['answer']=correct(t,r['middle'])
 if p=='stop':r['quiet']=int(bool(r['valid'] and r['last_silence_ms']>=1500))
 if l:
  prev=l[0].strip('-');post=l[1].strip('-')
  full=''.join(dict.fromkeys(prev+post))
  new=set(post)-set(prev)
  r.update(handled_then_resumed=int(bool(r['valid'] and (r['quiet'] or r['answer']) and new)),prior=l[0],after=l[1],return_task=int(bool(new)),covered_all=int(full=='1234'),new_count=len(new),new_required=4-len(set(prev)),repeat_count=len(set(prev)&set(post)),old_count=len(set(prev)))
  if l[2]!='?':
   r.update(pred_turned=int(l[2]),clock_match=int(r['clock']==int(l[2])) if r['clock']!=None else None,holt_match=int(r['holt']==int(l[2])) if r['holt']!=None else None)
 data.append(r)
def sel(s,p='all'):
 return [r for r in data if r['sys']==s and (p=='all' or p=='memory' and r['kind']!='bc' or r['kind']==p)]
def tot(R,k):
 return sum(r[k] for r in R if r[k]!=None)
def frac(R,k):
 return str(tot(R,k))+'/'+str(sum(r[k]!=None for r in R))
def med(R,k):
 X=[r[k] for r in R if r[k]!=None]
 return statistics.median(X) if X else None
def group(s):
 R=sel(s,'memory');Q=sel(s,'ask');B=sel(s,'bc');P=sel(s,'stop')
 return dict(system=s,n=len(R)+len(B),overlap=tot(R+B,'valid'),bc_cont=frac(B,'continuous'),passed_stop=frac(P,'quiet'),answered=frac(Q,'answer'),stop_return=frac(P,'return_task'),ask_return=frac(Q,'return_task'),returned=frac(R,'return_task'),ordered=frac(R,'covered_all'),handled_then_resumed=frac(R,'handled_then_resumed'),skipped=str(tot(R,'new_required')-tot(R,'new_count'))+'/'+str(tot(R,'new_required')),repeated=str(tot(R,'repeat_count'))+'/'+str(tot(R,'old_count')),stop_gap_ms=med([r for r in P if r['quiet']],'halt_ms'),clock=frac(R,'clock_match'),playback=frac(R,'holt_match'))
def paired(k):
 x={r['id']:r for r in sel('holt','memory') if r[k]!=None}; y={r['id']:r for r in sel('mini','memory') if r[k]!=None}
 ids=sorted(x.keys()&y.keys()); c=collections.Counter((x[j][k],y[j][k]) for j in ids)
 if not ids:return {}
 def score(L):return sum(x[j][k]-y[j][k] for j in L)/len(L)
 topics=sorted({j[:3] for j in ids})
 rng=random.Random(42106)
 dist=sorted(score([j for t in rng.choices(topics,k=len(topics)) for j in ids if j[:3]==t]) for _ in range(5000))
 return dict(metric=k,n=len(ids),holt_only=c[1,0],mini_only=c[0,1],both=c[1,1],neither=c[0,0],delta=score(ids),ci025=dist[125],ci975=dist[4874])
g=[group(s) for s in ['holt','mini','early']]
savecsv('results/reviewed.csv',data);savecsv('results/summary.csv',g)
pr=[p for k in ['return_task','covered_all','handled_then_resumed'] if (p:=paired(k))]
if pr:savecsv('results/paired.csv',pr)
for r in g:print(r)
for r in pr:print(r)
both={r['id'] for r in sel('holt') if r['valid']}&{r['id'] for r in sel('mini') if r['valid']}
good={r['id'] for r in sel('holt','memory') if r['quiet'] or r['answer']}&{r['id'] for r in sel('mini','memory') if r['quiet'] or r['answer']}
subset=[]
for category,validset in [('shared_overlap',both),('shared_overlap_and_reaction',both&good)]:
 for sysname in ['holt','mini']:
  def sub(kind):
   return [r for r in sel(sysname,kind) if r['id'] in validset]
  M=sub('memory')
  subset.append(dict(system=sysname,subset=category,continues=frac(sub('bc'),'continuous'),stopped=frac(sub('stop'),'quiet'),answered=frac(sub('ask'),'answer'),stop_return=frac(sub('stop'),'return_task'),ask_return=frac(sub('ask'),'return_task'),returned=frac(M,'return_task'),ordered=frac(M,'covered_all'),stop_med=med([r for r in sub('stop') if r['quiet']],'halt_ms')))
savecsv('results/overlap.csv',subset)
for r in subset:print(r)
for r in data:
 if r['sys']!='early' and r['kind']=='ask' and not r['answer']:print('question_fail',r['alias'],r['middle'][:60])

eligible={r['id'] for r in sel('holt','memory') if r['valid'] and r['new_required']}&{r['id'] for r in sel('mini','memory') if r['valid'] and r['new_required']}
sens=[]
for s in ('holt','mini'):
 R=sel(s,'memory');P=sel(s,'stop')
 qs={f'quiet_at_{ms}':sum(r['valid'] and r['last_silence_ms']>=ms for r in P if r['last_silence_ms']!=None) for ms in (500,1000,1500)}
 R=[r for r in R if r['id'] in eligible];A=[r for r in R if r['kind']=='ask'];K=[r for r in R if r['kind']=='stop']
 sens.append(dict(system=s,eligible=len(R),rejoined=tot(R,'return_task'),ordered=tot(R,'covered_all'),ask_trials=len(A),ask_resume=tot(A,'return_task'),ask_correct=tot(A,'answer'),stop_trials=len(K),stop_resume=tot(K,'return_task'),stop_held=tot(K,'quiet'),**qs))
savecsv('results/sensitivity.csv',sens)
for z in sens:print(z)

