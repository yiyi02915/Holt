"""Package only the controlled experiment, never pilot, cache, service secrets, or model weights."""
import zipfile,hashlib,csv,json,sys
from pathlib import Path
from score import tables
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def create():
 out=Path("Holt_Resume_v2.zip")
 assert not out.exists()
 t=tables()
 assert all(x['n']==16 for x in t['summary.csv'])
 files=[Path(s) for s in ('README.txt','plan.json','core.py','sessionsV2.py','run_checked.py','annotate.py','audit.py','score.py','codes.tsv','holt.patch','tests.patch','versions.txt','pack.py','results/summary.csv','results/paired.csv','results/reviewed.csv','matched.py','results/matched.csv')]
 for group in ('mid','after','old'):
  for pat in ('*.json','*.out.wav','*.mic.wav'):
   items=sorted(Path(group).glob(pat));assert len(items)==16
   files+=items
 files+=sorted(Path('results/transcripts').glob('*.json'))
 files+=sorted({Path(k) for r in json.load(open('plan.json')) if r['kind']=='ask' for k in r['clips']})
 sums=[]
 with zipfile.ZipFile(out,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=3) as z:
  for p in files:
   b=p.read_bytes();sums.append(hashlib.sha256(b).hexdigest()+'  '+str(p));z.writestr(p.as_posix(),b)
  z.writestr('SHA256SUMS.txt','\n'.join(sums)+'\n')
 with zipfile.ZipFile(out) as z:assert z.testzip() is None
 print('verified',len(files),'files',out.stat().st_size,digest(out))
if __name__=='__main__':create()
