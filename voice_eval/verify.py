"""Offline checks for the two speech studies. Run with Python 3.10+ and NumPy."""
import csv,hashlib,subprocess,sys,statistics,os
from pathlib import Path
from collections import Counter

HERE=Path(__file__).resolve().parent
def check(ok, message):
    if not ok:
        raise ValueError(message)
def rows(p):
    with p.open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))
def count(group,key):
    return sum(int(r[key]) for r in group)
def verify_files(base):
    lines=(base/'SHA256SUMS.txt').read_text(encoding='utf8').splitlines()
    for ln in lines:
        expected,rel=ln.split(maxsplit=1)
        file=base/rel
        check(hashlib.sha256(file.read_bytes()).hexdigest()==expected,rel+' checksum')
    print(base.name,len(lines),'SHA-256 checks passed.')
def strict():
    s=HERE/'strict'
    verify_files(s)
    for name in ('score.py','matched.py'):
        subprocess.run([sys.executable,'-X','utf8','-B',name],cwd=s,check=True)
    allrows=rows(s/'results/reviewed.csv')
    keys=['first_interrupt','double_interrupt','finished_control','valid','answer_before_go',
          'lex_valid_return','verified_progress','direct_new','verified_ordered']
    targets={'old':[16,16,0,16,16,1,1,0,1], 'mid':[16,16,0,16,16,15,16,16,13],
             'after':[16,0,16,16,16,15,16,16,13]}
    for g,exp in targets.items():
        rs=[r for r in allrows if r['group']==g]
        check(len(rs)==16 and len({r['id'] for r in rs})==16,g+' unique topics')
        check([count(rs,k) for k in keys]==exp,g+' totals')
        if g!='after':
            check(min(int(r['second_ms']) for r in rs)>=260,g+' overlap')
        else:
            check(not any(int(r['second_ms']) for r in rs),'wait overlap')
        if g=='mid':
            hold=[int(r['hold_ms']) for r in rs]
            check(statistics.median(hold)==840 and max(hold)==1740,'hold times')
    print('Strict speech study verified. New literal target counts in old, mid, after order are 1, 15, 15 of 16.')
def regular():
    p=HERE/'regular'
    verify_files(p)
    data=rows(p/'results/reviewed.csv')
    rs=[r for r in data if r['sys'] in ('holt','mini')]
    sysnames=('holt','mini')
    check(Counter(r['sys'] for r in rs)=={'holt':48,'mini':48},'regular sample count')
    shared=set.intersection(*[{r['id'] for r in rs if r['sys']==s and r['valid']=='1'} for s in sysnames])
    pairs=[('bc','continuous','bc_cont','continues'),('stop','quiet','passed_stop','stopped'),
           ('ask','answer','answered','answered'),('memory','return_task','returned','returned'),
           ('memory','covered_all','ordered','ordered')]
    for sysname in sysnames:
        allrow=next(r for r in rows(p/'results/summary.csv') if r['system']==sysname)
        subrow=next(r for r in rows(p/'results/overlap.csv') if r['system']==sysname and r['subset']=='shared_overlap')
        group=[r for r in rs if r['sys']==sysname]
        check(len({r['id'] for r in group})==48 and Counter(r['kind'] for r in group)=={'bc':16,'ask':16,'stop':16},sysname+' ids')
        for kind,key,col,col2 in pairs:
            q=[r for r in group if r['kind']==kind or (kind=='memory' and r['kind'] in ['ask','stop'])]
            both=[r for r in q if r['id'] in shared]
            def frac(z):return f'{count(z,key)}/{len(z)}'
            check((frac(q),frac(both))==(allrow[col],subrow[col2]),sysname+' '+key)
            print('regular',sysname,key,frac(q),frac(both))
        all_questions=[r for r in group if r['kind']=='ask']
        check(f"{count(all_questions,'return_task')}/16"==allrow['ask_return'],sysname+' all side questions')
        questions=[r for r in all_questions if r['id'] in shared]
        expected=14 if sysname=='holt' else 9
        check(len(questions)==14 and count(questions,'answer')==14 and
              count(questions,'return_task')==expected and
              subrow['ask_return']==f'{expected}/14',sysname+' demo subset')
        print(sysname,'shared questions: answers 14/14, progress',subrow['ask_return'])
    print('Earlier system comparison verified from coded records. The pilot is excluded.')
if __name__=='__main__':
    os.environ['OPENBLAS_NUM_THREADS']='1'
    if not __debug__:raise RuntimeError('Run without -O to enable assertion checks.')
    strict()
    regular()
    subprocess.run([sys.executable,'-X','utf8','-B','-c',
        'import runpy,sys;sys.path.insert(0,".");runpy.run_path("../literal.py")'],cwd=HERE/'strict',check=True)

    subprocess.run([sys.executable,'-X','utf8','-B','latency.py'],cwd=HERE,check=True)
    import json
    instructions=rows(HERE/'instructions.csv')
    tasks={t['id']:t for t in json.loads((HERE/'strict/plan.json').read_text(encoding='utf8')) if t['kind']=='ask'}
    check(Counter((r['group'],r['id']) for r in instructions)==Counter((g,k) for k in tasks for g in ('old','mid','after')),'instruction coverage')
    for item in instructions:
        t=tasks[item['id']]
        check([item[k] for k in ['request','cue','continue']]==[t[k] for k in ['initial','cue','go']],'prompts')
        check(item['ordered_targets']==' → '.join(t['anchors']) and float(item['cue_after_s'])==t['delay'],'targets and delays')
        check(int(item['expected_stops'])==(1 if item['group']=='after' else 2),'stop counts')
    for row in (HERE/'strict/versions.txt').read_text(encoding='utf8').splitlines():
        if row.startswith('voice.'):
            module,digest=row.split()
            check(hashlib.sha256((HERE.parent/(module.replace('.','/')+'.py')).read_bytes()).hexdigest()==digest,module)
    print('All 48 instruction rows and both revised controller fingerprints verified.')
