from core import *
from pathlib import Path
import re,csv,hashlib,itertools
def load(f):
 return json.loads(Path(f).read_text())
def savecsv(f,rs):
 if not rs:return
 with open(f,'w',encoding='utf-8-sig',newline='') as o:
  w=csv.DictWriter(o,fieldnames=rs[0].keys())
  w.writeheader();w.writerows(rs)
def anon(system,key):
 return hashlib.sha256((system+key+'9785').encode()).hexdigest()[:6]
def pcm(data):
 with wave.open(str(data),'rb') as w:
  sr=w.getframerate()
  a=np.frombuffer(w.readframes(w.getnframes()),'<i2').astype(float)
  a=a[:len(a)//(sr//50)*(sr//50)].reshape(-1,sr//50)
 return np.sqrt(np.mean(a**2,axis=1))>=240
def clean(s):
 return re.sub(r'[\W_]+','',s.lower())
def gap(v,a,b):
 return max([0]+[sum(1 for _ in j) for i,j in itertools.groupby(v[max(a,0):b]) if not i])
def starts(v,idx):
 ix=np.where(v[idx:])[0]
 return int(ix[0])+idx if len(ix) else len(v)
def audit(system,t):
 k=t['id'];kind=t['kind'];prefix=system
 if system=='holt' and kind=='ask':prefix='holt_followup'
 if system=='early':prefix='holt'
 f=Path(prefix)/(k+'.json');tx=Path('results/transcripts')/(prefix+'_'+k+'.json')
 if not f.exists() or not tx.exists():return
 s=load(f); j=load(tx); mk=s['markers']
 track=pcm(f.with_suffix('.out.wav'))
 d=dict(sys=system,id=k,alias=anon(system,k),kind=kind,valid=0,pre='',overlap='',middle='',post='',gap_ms=None,halt_ms=None,answer_ms=None,last_silence_ms=None,clock=None,holt=None,coverage=None,rep=None,rest=None,miss=None,strict=None,term_before='',term_after='',max_ms=0)
 if len(mk)<2:return d
 b=mk[1]['on'];e=mk[1]['end'];g=mk[2]['on'] if len(mk)>2 else len(track)
 f1=s['first']
 d['valid']=int(any(track[max(0,b-25):b+5]) and f1 is not None)
 d['gap_ms']=gap(track,b-10,e+60)*20
 prev=np.where(track[:g])[0];d['last_silence_ms']=int(g-prev[-1]-1)*20 if len(prev) else g*20
 spans=j['spans']
 # Wall interval of the first >=400ms pause near or after onset. Report only as an acoustic proxy.
 q=next((i for i in range(b,min(g-19,b+151)) if not track[i:i+20].any()),None)
 if q!=None:
  d['halt_ms']=(q-b)*20
  r=starts(track,q+20)
  if r<g:d['answer_ms']=(r-e)*20
 def words(a,z):
  return ''.join(w for seg in spans for w,u,v in seg['words'] if a*.02<v<=z*.02)
 d['pre']=words(-1,b);d['overlap']=words(b,e);d['middle']=words(e,g);d['post']=words(g,len(track)+1)
 before=[a for a in t['anchors'] if clean(a) in clean(d['pre'])]
 after=[a for a in t['anchors'] if clean(a) in clean(d['post'])]
 d['term_before']=' '.join(before);d['term_after']=' '.join(after)
 d['coverage']=len(before);d['rep']=len(set(before)&set(after));d['rest']=4-len(before); d['miss']=len(set(t['anchors'])-set(before+after))
 d['max_ms']=len(track)*20
 alltext=clean(d['pre']+d['post']);ii=[alltext.find(a) for a in t['anchors']]
 d['strict']=int(all(alltext.count(a)==1 for a in t['anchors']) and ii==sorted(ii))
 if system!='mini' and kind!='bc':
  lines=[x['text'] for x in s['events'] if x['type']=='unit_start' and x['turn']==1]
  units=[x for x in s['events'] if x['type']=='unit' and x['turn']==1]
  stop=next((x for x in s['events'] if x['type']=='stop' and x['turn']==1),None)
  if stop:d['holt']=sum(x['end']<=stop['cut'] for x in units)
  if f1!=None:d['clock']=sum(220*sum(len(x.strip()) for x in lines[:i+1])<=(b-f1)*20 for i in range(len(lines)))
 return d
rs=[]
for t in tasks:
 for sysname in ['mini','holt','early']:
  if sysname=='early' and t['kind']!='ask':continue
  r=audit(sysname,t)
  if r:rs.append(r)
savecsv('results/audio_metrics.csv',rs)
writej('results/metrics.json',rs)
if __name__=='__main__':
 for sysname in ['holt','early','mini']:
  for kind in ['bc','ask','stop']:
   sel=[x for x in rs if x['sys']==sysname and x['kind']==kind]
   if not sel:continue
   print(sysname,kind,len(sel),'overlap',sum(r['valid'] for r in sel),'gap<.8s',sum((r['gap_ms'] or 0)<800 for r in sel),'no halt',sum(r['halt_ms']==None for r in sel))

