from core import *
import torch,soundfile as sf,torchaudio
from weights.modeling_minicpmo import MiniCPMO
from scipy.signal import resample_poly
torch.set_num_threads(2)
ref_path=str(Path('weights/assets/HT_ref_audio.wav').resolve())
v,r=sf.read(ref_path,dtype='float32')
if v.ndim>1:v=v.mean(axis=1)
ref=resample_poly(v,16000,r).astype('float32')
print('imports ready',time.strftime('%T'))
for j in range(320):
 if len(list(Path('weights').glob('model-*.safetensors')))==4:break
 time.sleep(5)
else:raise RuntimeError('weights not ready')
if torch.cuda.mem_get_info()[0]<42*1024**3:raise RuntimeError('insufficient memory')
print('loading weights',time.strftime('%T'))
model=MiniCPMO.from_pretrained(str(Path('weights').resolve()),attn_implementation='sdpa',torch_dtype=torch.bfloat16,local_files_only=True,low_cpu_mem_usage=True).eval().to('cuda')
print('duplex',time.strftime('%T'))
net=model.as_duplex()
def reset(seed):
 random.seed(seed)
 np.random.seed(seed)
 torch.manual_seed(seed)
 net.prepare(prefix_system_prompt="Streaming Omni Conversation.",ref_audio=ref,prompt_wav_path=ref_path)
def step(x):
 p=net.streaming_prefill(audio_waveform=x,frame_list=[],max_slice_nums=1,batch_vision_feed=False)
 if not p['success']:raise RuntimeError(str(p))
 v=net.streaming_generate(prompt_wav_path=ref_path,max_new_speak_tokens_per_chunk=20,decode_mode='sampling')
 a=v['audio_waveform']
 if isinstance(a,torch.Tensor):a=a.detach().cpu().float().numpy()
 if a is None or v['is_listen']:a=np.zeros(0,dtype='float32')
 return v,np.asarray(a).reshape(-1)
@torch.inference_mode()
def run(t):
 key=t['id'];kind=t['kind']
 reset(7041+int(key[:3]))
 audio=[inp(f) for f in t['clips']]
 out=np.zeros(50*130*480,dtype='int16')
 mic=np.zeros(50*130*320,dtype='int16')
 events=[];marks=[];errors=[]
 def put(i,fr):
  v=np.frombuffer(audio[i],'<i2')
  mic[fr*320:fr*320+len(v)]=v
  l,r=edges(audio[i]);marks.append(dict(index=i,at=fr,on=fr+l,end=fr+r))
 put(0,12)
 first=None;cue=None;go=None;cursor=0;last=-1;fr=0
 t0=time.monotonic()
 for chunk in range(99):
  for j in range(50):
   if first!=None and cue==None and fr>=first+round(t['delay']*50):
    cue=fr;put(1,fr)
   if cue!=None and go==None and fr>=cue+len(audio[1])//640+40 and kind!='bc':
    since=fr-cue-len(audio[1])//640
    if (kind=='stop' and since>=150) or (kind=='ask' and ((since>=290 and fr-last>=130) or since>=2250)):
     go=fr;put(2,fr)
   if active(out[fr*480:(fr+1)*480]):
    if first==None and fr>=marks[0]['end']:first=fr
    last=fr
   fr+=1
  if first==None and fr>len(audio[0])//640+630:errors.append('no first audio');break
  if cue!=None and kind=='bc' and fr>=cue+len(audio[1])//640+40 and (fr-last>=150 or fr-cue>1450):break
  if go!=None and fr>go+len(audio[2])//640+200 and (fr-last>130 or fr-go>1450):break
  x=mic[chunk*16000:(chunk+1)*16000].astype('float32')/32768
  now=time.monotonic()
  if t0+fr*.02>now:time.sleep(t0+fr*.02-now)
  v,a=step(x)
  a=np.clip(a*32768,-32768,32767).astype('int16')
  ready=round((time.monotonic()-t0)*24000)
  start=max(ready,cursor)
  if len(a):
   out[start:start+len(a)]=a
   cursor=start+len(a)
  events.append(dict(frame=fr,ready=ready/24000,sample=start,length=len(a),listen=bool(v['is_listen']),text=v['text'],end=bool(v['end_of_turn'])))
 else:errors.append('time budget')
 dst=Path('mini')/key
 wav(str(dst)+'.mic.wav',mic[:fr*320].tobytes(),16000);wav(str(dst)+'.out.wav',out[:fr*480].tobytes(),24000)
 writej(str(dst)+'.json',dict(id=key,first=first,markers=marks,events=events,errors=errors))
 print(time.strftime('%T'),key,fr/50,''.join(x['text'] for x in events if x['text'])[:105],errors)
with torch.inference_mode():
 reset(6503)
 for _ in range(2):step(np.zeros(16000,'float32'))
 print('warm',time.strftime('%T'))
 for t in tasks[int(sys.argv[1])::int(sys.argv[2])]:
  if not Path('mini/'+t['id']+'.json').exists():run(t)

