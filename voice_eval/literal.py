"""Recompute primary counts from new PCM, events and timestamped ASR without review labels."""
from audit import audit, groups, cases
from statistics import median

for group in groups:
    records = [audit(group, t) for t in cases]
    if len(records)!=16 or not all(records):
        raise SystemExit('Need all 16 sessions and their transcripts for '+group)
    print(group, 'n=',len(records))
    for key in ['valid','double_interrupt','finished_control','answer_before_go','lex_valid_return']:
        print(key, sum(r[key] for r in records))
    holds=[r['hold_ms'] for r in records if r['hold_ms'] is not None]
    if holds:
        print('hold ms median, maximum',median(holds),max(holds))
