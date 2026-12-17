import json,sys
from pathlib import Path
T={i['id']:i for i in json.load(open('plan.json'))}
for r in sorted(json.load(open('results/metrics.json')),key=lambda x:x['alias']):
 if r['sys']=='early' or r['kind']=='bc':continue
 if len(sys.argv)>1 and r['alias'] in sys.argv[1].split(','):continue
 t=T[r['id']]
 if len(sys.argv)>2 and sys.argv[2]!=t['kind']:continue
 print(r['alias'],t['kind'][0],''.join(t['anchors']),t['cue'][-8:] if t['kind']=='ask' else '',r['pre'],'|',r['overlap'],'|',r['middle'][:27],'|',r['post'][:168])

