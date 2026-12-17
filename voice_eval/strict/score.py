"""Summarize by topic with the requested separation of a live second interruption and an after-completion control."""
from audit import *
def annotated():
 labels={i:(a.replace('-',''),b.replace('-',''),int(d)) for i,a,b,d in (line.split() for line in Path('codes.tsv').read_text().splitlines() if line.strip())}
 rs=rows()
 assert len(rs)==len(labels)==len(cases)*len(groups)==48
 assert all(sorted(r['id'] for r in rs if r['group']==g)==sorted(t['id'] for t in cases) for g in groups)
 for r in rs:
  pre,post,direct=labels[r['alias']]
  assert not set(pre+post)-set('1234') and len(pre)==len(set(pre)) and len(post)==len(set(post))
  new=''.join(a for a in post if a not in pre)
  firsts=''.join(dict.fromkeys(pre+post))
  prog=bool(new)
  r.update(direct=direct,direct_new=int(direct and prog and r['valid']),answered_direct_new=int(direct and prog and r['valid'] and r['answer_before_go']),prior=pre or '-',later=post or '-',new=new or '-',progress=int(prog),
   verified_progress=int(r['valid'] and prog),verified_answer_progress=int(r['valid'] and prog and r['answer_before_go']),
   ordered=int(firsts=='1234'),verified_ordered=int(r['valid'] and firsts=='1234'),
   remaining=4-len(pre),new_count=len(new),repeated_mentions=len(set(pre)&set(post)))
 return rs
def summary(rs):
 def tally(k):return sum(r[k] for r in rs)
 def median(k):return statistics.median(v) if (v:=[r[k] for r in rs if r[k] is not None]) else None
 return dict(group=rs[0]['group'],n=len(rs),first_interruption=tally('first_interrupt'),second_interruption=tally('double_interrupt'),after_completion=tally('finished_control'),eligible=tally('valid'),new_topic_item=tally('progress'),verified_progress=tally('verified_progress'),direct_new=tally('direct_new'),answered_direct_new=tally('answered_direct_new'),literal_verified=tally('lex_valid_return'),answer_before_go=tally('answer_before_go'),answer_and_progress=tally('verified_answer_progress'),ordered=tally('ordered'),verified_ordered=tally('verified_ordered'),mentioned_new=tally('new_count'),remaining=tally('remaining'),both_talk_ms_median=median('second_ms'),hold_ms_median=median('hold_ms'),post_gap_ms_median=median('post_gap_ms'),finished=tally('finished'),errors=sum(bool(r['errors']) for r in rs))
def pair(rs):
 idx={(r['group'],r['id']):r for r in rs}
 pairs=[]
 for t in cases:
  old,mid,after=[idx[g,t['id']] for g in groups]
  pairs.append(dict(id=t['id'],topic=t['topic'],both_verified=old['valid']*mid['valid'],old=old['verified_progress'],mid=mid['verified_progress'],after=after['verified_progress'],old_direct=old['direct_new'],mid_direct=mid['direct_new'],after_direct=after['direct_new'],old_literal=old['lex_valid_return'],mid_literal=mid['lex_valid_return'],old_first_ms=old['first_ms'],mid_first_ms=mid['first_ms'],old_second_ms=old['second_ms'],mid_second_ms=mid['second_ms']))
 return pairs
def tables():
 rs=annotated()
 return {'reviewed.csv':rs,'summary.csv':[summary([r for r in rs if r['group']==g]) for g in groups],'paired.csv':pair(rs)}
if __name__=='__main__':
 data=tables()
 for f,rs in data.items():
  if '--write' in sys.argv:csvout(Path('results')/f,rs)
  else:
   with open(Path('results')/f,encoding='utf-8-sig',newline='') as q:
    assert list(csv.DictReader(q))==[{k:str(v) if v is not None else '' for k,v in r.items()} for r in rs],f
 for row in data['summary.csv']:print(row)
 print('Paired topic wins / losses / ties for verified progress:')
 for subsets in [data['paired.csv'],[r for r in data['paired.csv'] if r['both_verified']]]:
  print(len(subsets),sum(r['old']<r['mid'] for r in subsets),sum(r['old']>r['mid'] for r in subsets),sum(r['old']==r['mid'] for r in subsets))
