"""Post-hoc check: on both sides, was the third spoken request already classified as resume?"""
from score import *
def records():
 rs=annotated()
 idx={(r['group'],r['id']):r for r in rs}
 allpairs=[(idx['old',t['id']],idx['mid',t['id']]) for t in cases]
 same=[(a,b) for a,b in allpairs if a['valid'] and b['valid'] and a['third_action']==b['third_action']=='resume']
 result=[]
 for label,pairs in [('all',allpairs),('both_resume',same)]:
  for metric in ['lex_valid_return','verified_progress','direct_new','verified_ordered']:
   result.append(dict(subset=label,n=len(pairs),metric=metric,old=sum(a[metric] for a,b in pairs),mid=sum(b[metric] for a,b in pairs),
    gain=sum(a[metric]<b[metric] for a,b in pairs),loss=sum(a[metric]>b[metric] for a,b in pairs),tie=sum(a[metric]==b[metric] for a,b in pairs)))
 return result
if __name__=='__main__':
 rs=records()
 if '--write' in sys.argv:csvout('results/matched.csv',rs)
 else:
  with open('results/matched.csv',encoding='utf-8-sig',newline='') as q:
   assert list(csv.DictReader(q))==[{k:str(v) for k,v in r.items()} for r in rs]
 for r in rs: print(*r.values())

