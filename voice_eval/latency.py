"""Latency from strict WebSocket logs and actual software playback, in milliseconds."""
from pathlib import Path
import csv,json,statistics,sys,wave
import numpy as np

ROOT=Path(__file__).resolve().parent
fields=('endpoint_ms','asr_ms','asr_compute_ms','llm_ms','tts_first_ms','last_voice_to_pcm_ms','played_ms')
def turns(base):
    for group in ('old','mid','after'):
        for file in sorted((base/group).glob('*_ask.json')):
            d=json.loads(file.read_text(encoding='utf-8'))
            with wave.open(str(file.with_suffix('.out.wav')),'rb') as f:
                assert (f.getframerate(),f.getsampwidth(),f.getnchannels())==(22050,2,1)
                y=np.frombuffer(f.readframes(f.getnframes()),'<i2').reshape(-1,441)
            mask=np.einsum('ij,ij->i',y,y,dtype=np.float64)>=441*240**2
            events=d['events']
            starts=[e for e in events if e['type']=='start']
            measures=[e for e in events if e['type']=='latency']
            assert len(starts)==len(measures)==len(d['markers'])==3,file
            for i,(m,s,e) in enumerate(zip(d['markers'],starts,measures)):
                assert s['turn']==e['turn']==i+1
                end=starts[i+1]['frame'] if i<2 else len(mask)
                # Restrict the search to the new reply. Late audio of the previous turn is excluded.
                on=s['frame']+int(np.flatnonzero(mask[s['frame']:end])[0])
                assert on>=m['end']
                u=e['metrics']
                yield dict(group=group,id=d['id'],turn=i+1,intent=u['intent'],cached=int(u['cached']),
                           **{k:u[k] for k in fields[:-1]},played_ms=(on-m['end'])*20)

def summarize(rows):
    for g in ('old','mid','after'):
        for t in (1,2,3):
            part=[r for r in rows if r['group']==g and r['turn']==t]
            assert len(part)==16
            yield dict(group=g,turn=t,n=len(part),cache_hits=sum(r['cached'] for r in part),
                       **{k:round(statistics.median(r[k] for r in part),2) for k in fields})
def check(name,rows):
    p=ROOT/name
    if '--write' in sys.argv:
        with p.open('w',encoding='utf8',newline='') as f:
            w=csv.DictWriter(f,list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    else:
        with p.open(encoding='utf8',newline='') as f:
            if list(csv.DictReader(f))!=[{k:str(v) for k,v in row.items()} for row in rows]:
                raise ValueError('Mismatched latency data in '+str(p))
if __name__=='__main__':
    if not __debug__:raise RuntimeError('Run without -O')
    data=list(turns(ROOT/'strict'))
    summary=list(summarize(data))
    check('latency_turns.csv',data)
    check('latency_medians.csv',summary)
    print(len(data),'turns verified. Median cue end to first voiced playback in revised turn 3:',
          summary[5]['played_ms'],'ms')
