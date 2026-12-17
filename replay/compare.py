"""Build a paired comparison using only recorded synthetic trials."""
from pathlib import Path
import csv,json,statistics as st,sys,hashlib
P=Path
def read(dir,name):
 with open(P(dir)/name,newline='',encoding='utf-8-sig') as f:return list(csv.DictReader(f))
def same(left,right,what,keys):
 assert [[v[k] for k in keys] for v in left]==[[v[k] for k in keys] for v in right],what
def sel(rows,**kw):return [r for r in rows if all(r[k]==v for k,v in kw.items())]
def metric(folder,a,m):
 x=sel(read(folder,'loop_summary.csv'),action=a,metric=m)
 assert len(x)==1 and x[0]['n']=='5'
 return float(x[0]['p50'])
def ok(f):
 r=read(f,'loop_checks.csv')
 assert len(r)==5
 return sum(int(not x['error'] and all(x[k]=='True' for k in ('interrupt','pause_cue','recall','resume'))) for x in r)
def commands(folder):
 x=read(folder,'commands.csv')[:15]
 assert len(x)==15
 return sum(a['actual']==a['expected'] for a in x)
def negatives(folder):
 x=read(folder,'negative.csv')
 assert len(x)==12
 return sum(a['actual']=='chat' for a in x)
def results(f):
 rows=sel(read(f,'main.csv'),split='test',mode='C')
 assert len(rows)==1
 return rows[0]
old=P('prior/runs')
if not old.exists():old=P('../Holt_C8_Experiments/runs')
cur=P('runs'); fresh=P('regenerated/runs'); orig=P('control/runs')
a,b,c=map(results,[old,cur,fresh])
assert len(read(fresh,'by_task.csv'))==600 and len(read(cur,'by_task.csv'))==600
for f in (cur,fresh):
 same(read(old,'by_task.csv'),read(f,'by_task.csv'),str(f),('id','split','scenario','mode','setup'))
same(read(orig,'commands.csv'),read(cur,'commands.csv'),'commands',('reference','expected'))
same(read(orig,'commands.csv'),read(old,'commands.csv'),'baseline reproduction',('reference','expected','actual'))
same(read(orig,'negative.csv'),read(cur,'negative.csv'),'distractors',('reference','expected'))
for idx in range(5):
 before,after=[json.load(open(f/'loop'/('%02d.json'%idx))) for f in (orig,cur)]
 assert before['commands']==after['commands']
 assert before['idx']==after['idx']==idx
for i in range(100):
 z=[json.load(open(P(base)/('%03d.json'%i))) for base in ('data/traces','regenerated/data/traces')]
 assert z[0]['lines']==z[1]['lines']
assert len(list(P('regenerated/data/traces').glob('*.wav')))==100
data=[]
def row(group,key,n,x,y,z='',unit='passed'):
 change=round(float(y)-float(x),3)
 data.append([group,key,n,unit,x,y,z,change])
row('ASR','correct intent',15,commands(orig),commands(cur))
row('ASR','ordinary chat remains chat',12,negatives(orig),negatives(cur))
for k in ('task','stop','recall','resume','double','joint'):
 assert a[k+'_n']==b[k+'_n']==c[k+'_n']
 row('C replay',k,a[k+'_n'],a[k],b[k],c[k])
row('loopback','full interaction',5,ok(orig),ok(cur))
for name,keys in [('chat',('endpoint_ms','asr_compute_ms','llm_or_plan_ms','tts_ms','last_acoustic_to_play_ms','stall_ms')),('pause',('local_mute_ms','backend_stop_ms'))]:
 for k in keys:row('loopback',k,5,metric(orig,name,k),metric(cur,name,k),unit='median ms')
for k in ('first_ms','starve_ms','rtf'):
 bench=read(cur,'tts_bench.csv')
 cfg=[sel(bench,name=i) for i in ('base','hop36')]
 same(cfg[0],cfg[1],'TTS',('text','i'))
 row('synthesis tuning',k,6,*[round(st.median(float(r[k]) for r in vs),4) for vs in cfg],unit='median ratio' if k=='rtf' else 'median ms')
for f in (cur,fresh):
 print(str(f),results(f),read(f,'synthesis.csv')[2])
 print('transcription cross-check',[(k,sum(int(a[k]) for a in read(f,'asr_audit.csv')))for k in ('exact','edits','nchars')])
for d in data:print(*d,sep=' | ')
out=P(sys.argv[1] if len(sys.argv)>1 else 'comparison.csv')
with out.open('w',encoding='utf-8-sig',newline='') as f:
 w=csv.writer(f);w.writerow(['test','measure','denominator','unit','before','after','resynthesized','after_minus_before']);w.writerows(data)
