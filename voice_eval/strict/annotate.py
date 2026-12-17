from core import *
from qwen_asr import Qwen3ASRModel
import torch,soundfile as sf
from scipy.signal import resample_poly
root=str(Path(os.environ['HOLT_EVAL_MODELS']).expanduser())+os.sep
torch.set_num_threads(2)
cfg=dict(dtype=torch.bfloat16,device_map='cuda:0')
net=Qwen3ASRModel.from_pretrained(root+'Qwen3-ASR-1.7B',**cfg,max_inference_batch_size=3,max_new_tokens=400,forced_aligner=root+'Qwen3-ForcedAligner-0.6B',forced_aligner_kwargs=cfg)
print('ASR ready')
def align(f):
 audio,sr=sf.read(f.with_suffix('.out.wav'),dtype='float32')
 j=json.load(open(f));mk=j['markers']; idx=int(0.02*sr)
 st=max(0,(j['first'] or 0)-14)
 if len(mk)<2: 
  return dict(error='no overlap',spans=[])
 b=mk[1]['on'];end=mk[1]['end'];go=mk[2]['on'] if len(mk)>2 else len(audio)//idx
 # Only recorded signals, no text/event labels.
 def segment(start,stop):
  a=audio[start*idx:stop*idx]
  return resample_poly(a,16000,sr).astype('float32')
 cut=[(st,go),(go,len(audio)//idx)] if len(mk)>2 else [(st,len(audio)//idx)]
 spans=[]
 for l,r in cut:
  x=segment(l,r)
  if len(x)<1600 or np.max(abs(x))<.005:continue
  v=net.transcribe(audio=(x,16000),language="Chinese",return_time_stamps=True)[0]
  marks=[(z.text,round(z.start_time+l*.02,3),round(z.end_time+l*.02,3)) for z in (v.time_stamps or [])]
  spans.append(dict(start=l,stop=r,text=v.text,words=marks))
 return dict(id=f.stem,markers=mk,spans=spans)
folder=Path('results/transcripts');folder.mkdir(exist_ok=True)
for it in range(1800):
 n=0
 for sub in ['mid','after','old']:
  for f in sorted(Path(sub).glob('*.json')):
   dest=folder/(sub+'_'+f.name)
   if dest.exists():n+=1;continue
   try:
    val=align(f);writej(dest,val);print(time.strftime('%T'),sub,f.stem,[(s['text'][:12],len(s['words'])) for s in val['spans']]);n+=1
   except Exception:traceback.print_exc();sys.exit(2)
 if n>=48:break
 time.sleep(3)
