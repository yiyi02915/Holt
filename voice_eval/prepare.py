"""Stage a fresh strict experiment. Never run in or change the published evidence."""
from pathlib import Path
import argparse,hashlib,json,shutil,subprocess

suite = Path(__file__).resolve().parent
repo, archive = suite.parent, suite/'strict'

def prepare(dest):
    dest=dest.expanduser().resolve()
    if dest == repo or repo in dest.parents:
        raise SystemExit('Choose a new directory outside this checkout.')
    dest.mkdir(parents=True,exist_ok=False)
    for group in ['old','mid','after','results']:
        (dest/group).mkdir()
    shutil.copy2(suite/'literal.py',dest/'literal.py')
    for name in ['plan.json','core.py','run_checked.py','sessionsV2.py',
                 'annotate.py','audit.py','score.py','matched.py']:
        shutil.copy2(archive/name,dest/name)
    shutil.copytree(archive/'inputs',dest/'inputs')
    shutil.copytree(repo/'voice',dest/'voice',ignore=shutil.ignore_patterns('__pycache__','*.pyc','*.ogg','frames','cache'))
    for diff in ('holt.patch','tests.patch'):
        subprocess.run(['git','-c','core.autocrlf=false','apply','--no-index','-R',
                        str(archive/diff)],check=True,cwd=dest)
    (dest/'voice').rename(dest/'basevoice')
    shutil.copytree(repo/'voice',dest/'voice',ignore=shutil.ignore_patterns('__pycache__','*.pyc','*.ogg','frames','cache'))
    for row in (archive/'versions.txt').read_text(encoding='utf8').splitlines():
        if row.startswith(('voice.','basevoice.')):
            module, expected=row.split()
            p=dest/(module.replace('.','/')+'.py')
            if hashlib.sha256(p.read_bytes()).hexdigest()!=expected:
                raise SystemExit(f'Unexpected implementation: {module}')
    tasks=[t for t in json.loads((dest/'plan.json').read_text(encoding='utf8')) if t['kind']=='ask']
    if len(tasks)!=16 or not all((dest/f).is_file() for t in tasks for f in t['clips']):
        raise SystemExit('Incomplete paired inputs')
    print(f'Prepared {dest} with 16 inputs, 4 verified modules and 0 prior sessions.')

if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('folder',type=Path)
    prepare(ap.parse_args().folder)
