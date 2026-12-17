"""Read actual paired output and microphone recordings. A group name is not evidence of interruption."""
from core import *
import re,csv,hashlib,statistics,itertools
groups=('old','mid','after')
cases=[t for t in tasks if t['kind']=='ask']
def load(p):
 return json.loads(Path(p).read_text(encoding='utf-8'))
def mask(p):
 with wave.open(str(p),'rb') as w:
  assert w.getnchannels()==1 and w.getsampwidth()==2
  frame=w.getframerate()//50
  a=np.frombuffer(w.readframes(w.getnframes()),'<i2').astype('float64')
 return np.sqrt((a.reshape(-1,frame)**2).mean(1))>=240
def hits(txt,t):
 s=re.sub(r'[\W_]+','',txt)
 return ''.join(str(i+1) for idx,i in sorted((s.find(a),i) for i,a in enumerate(t['anchors']) if a in s))
def correct(t,s):
 # Same numeric answer test as the earlier 16-topic benchmark.
 s=re.sub(r'[\W_]+','',s).replace('二十四','24').replace('一十二','12').replace('十二','12').replace('六十','60').replace('七','7').replace('两十四','24')
 for k,ps in [('一周',['7天','7日','7个日','7个天']),('一小时',['60分','60个分']),('一年',['12个月','12月']),('一天',['24小时','24个小时'])]:
  if k in t['cue']:return int(any(a in s for a in ps))
 raise ValueError(t)
def audit(sub,t):
 k=t['id']
 p=Path(sub)/(k+'.json'); q=Path('results/transcripts')/(sub+'_'+k+'.json')
 if not (p.exists() and q.exists()):return
 j=load(p);u=load(q)
 mk=j['markers'];ev=j['events']; spans=u['spans']
 mic=mask(p.with_suffix('.mic.wav'));out=mask(p.with_suffix('.out.wav'))
 assert len(mic)==len(out)
 end=len(out)
 def evt(turn,kind,default=None):return next((e['frame'] for e in ev if e.get('turn')==turn and e['type']==kind),default)
 def words(i,z):return ''.join(w for s in spans for w,a,b in s['words'] if i*.02<b<=z*.02+.00001)
 def overlap(i):
  if len(mk)<=i:return 0
  b,e=mk[i]['on'],mk[i]['end']
  return int((mic[b:e]&out[b:e]).sum()*20)
 a1,a2=overlap(1),overlap(2)
 b=mk[1]['on'] if len(mk)>1 else end
 e=mk[1]['end'] if len(mk)>1 else end
 g=mk[2]['on'] if len(mk)>2 else end
 ge=mk[2]['end'] if len(mk)>2 else end
 # Several messages arrive inside one 20 ms frame. Their order is the WebSocket receive order.
 def order(turn,kind):return next((i for i,x in enumerate(ev) if x.get('turn')==turn and x['type']==kind),len(ev))
 first=bool(a1 and b<=evt(1,'stop',-1) and order(1,'stop')<order(2,'start') and evt(2,'start',end)<g)
 live=bool(first and a2 and g<=evt(2,'stop',-1) and order(2,'stop')<order(3,'start') and evt(2,'complete') is None)
 after=bool(first and len(mk)>2 and not a2 and evt(2,'complete',end)<g and evt(2,'stop') is None)
 valid=after if sub=='after' else live
 # Markers from the test microphone and independent ASR only. No system text or cursor is used for content.
 pre=words(-1,b); side=words(e,g)
 before=words(-1,g)
 post=words(ge,end+1)
 h1=hits(before,t);h2=hits(post,t)
 lex=''.join(x for x in h2 if x not in h1)
 cond=bool(lex)
 ans=correct(t,side)
 holds=evt(2,'hold')
 route=[x.get('action') for x in ev if x['type']=='action']
 lag=None if holds is None or len(mk)<3 else (holds-g)*20
 latency=None
 if len(mk)>2:
  off=next((fr for fr in range(ge,end-20) if not out[fr:fr+20].any()),None)
  if off is not None:
   v=np.where(out[off+20:])[0]
   if len(v):latency=int((off+20+v[0]-ge)*20)
 return dict(alias=hashlib.sha256(('audit-314159'+sub+k).encode()).hexdigest()[:8],group=sub,id=k,topic=t['topic'],targets=' '.join(t['anchors']),cue=t['cue'],go=t['go'],first_ms=a1,second_ms=a2,
 first_interrupt=int(first),double_interrupt=int(live),finished_control=int(after),valid=int(valid),answer_before_go=ans,pre=pre,aside=side,pre_go=before,post_go=post,lex_prior=h1 or '-',lex_post=h2 or '-',lex_new=lex or '-',lex_return=int(cond),lex_valid_return=int(valid and cond),lex_ordered=int(''.join(dict.fromkeys(h1+h2))=='1234'),hold_ms=lag,post_gap_ms=latency,go_on_s=round(g*.02,2),cut2_s=round(evt(2,'stop')*.02,2) if evt(2,'stop') else None,complete2_s=round(evt(2,'complete')*.02,2) if evt(2,'complete') else None,third_action=route[2] if len(route)>2 else None,finished=int(evt(3,'complete') is not None),errors=' '.join(j['errors']),late=j['late'])
def rows():
 return [r for group in groups for t in cases if (r:=audit(group,t))]
def csvout(name,rs):
 with open(name,'w',encoding='utf-8-sig',newline='') as o:
  w=csv.DictWriter(o,fieldnames=list(rs[0]));w.writeheader();w.writerows(rs)
def review():
 rs=rows()
 known=set(x.split()[0] for x in Path('codes.tsv').read_text().splitlines() if x.strip()) if Path('codes.tsv').exists() else set()
 for r in sorted(rs,key=lambda r:r['alias']):
  if r['alias'] in known or r['alias'] in sys.argv[1:]:continue
  print(r['alias'],r['targets'].replace(' ',''),r['pre_go'],'|',r['post_go'])
if __name__=='__main__':review()
