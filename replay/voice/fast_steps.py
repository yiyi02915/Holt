"""Single-stream CUDA Graph adapter for CosyVoice SFT TransformerEncoder.
Keep eager prefill. Pad past keys on the left so ESPnet relative distances are unchanged.
The private worker serializes utterances. Replay buffers are never shared across workers."""
import torch,time,types
class PollClock:
 def __getattr__(self,k): return getattr(time,k)
 @staticmethod
 def sleep(sec): time.sleep(.010 if sec==.1 else sec)
@torch.inference_mode()
def accelerate(m):
 net=m.model.llm.llm
 eager=net.forward_chunk
 stream=torch.cuda.Stream()
 dt=next(net.parameters()).dtype
 def step(x,kv,cnn,mask):
  return eager(x,offset=kv.size(2),required_cache_size=-1,att_cache=kv,cnn_cache=cnn,att_mask=mask)
 def init():
  x=torch.randn(1,12,1024,device='cuda',dtype=dt)
  _,a,c=eager(x,offset=0,required_cache_size=-1,att_mask=torch.ones(1,12,12,device='cuda',dtype=torch.bool).tril())
  print('CACHE',a.shape,c.shape,flush=True)
  blocks={}
  for cap in [96,240,512]:
   q=x[:,:1].clone()
   kv=torch.zeros((*a.shape[:2],cap,a.size(-1)),device='cuda',dtype=dt)
   mask=torch.ones(1,1,cap+1,device='cuda',dtype=torch.bool)
   for _ in range(3):step(q,kv,c,mask)
   stream.synchronize()
   g=torch.cuda.CUDAGraph()
   with torch.cuda.graph(g,stream=stream):
    y,new,cn=step(q,kv,c,mask)
   blocks[cap]=(q,kv,mask,g,y,new,cn)
  def wrapped(xs,offset,required_cache_size=-1,att_cache=None,cnn_cache=None,att_mask=None,**kw):
   if (xs.size(1)!=1 or att_cache is None or not 0<offset<=512 or offset!=att_cache.size(2)
       or required_cache_size!=-1 or xs.size(0)!=1 or xs.dtype!=dt or kw):
    return eager(xs,offset,required_cache_size,att_cache,cnn_cache,att_mask,**kw)
   cap=96 if offset<=96 else 240 if offset<=240 else 512
   q,kv,mask,g,y,new,cn=blocks[cap]
   q.copy_(xs);kv[:,:,-offset:].copy_(att_cache)
   mask[:,:,:cap-offset].fill_(False);mask[:,:,cap-offset:].fill_(True)
   g.replay()
   return y,new[:,:,-(offset+1):],cn
  for n in [12,65,96,97,195,240,241,355,511]:
   b=a.repeat(1,1,(n+11)//12,1)[:,:,:n].contiguous()
   q=x[:,2:3].clone();mask=torch.ones(1,1,1,device='cuda',dtype=torch.bool)
   ref=step(q,b,c,mask)
   got=wrapped(q,n,-1,b,c,mask)
   err=(got[0]-ref[0]).abs().max().item()
   diff=(got[1]-ref[1]).abs().max().item()
   cos=torch.nn.functional.cosine_similarity(got[0],ref[0],dim=-1).item()
   print('PARITY',n,err,diff,cos,flush=True)
   assert cos>.99999 and err<.005 and diff<.01
  return wrapped
 stream.wait_stream(torch.cuda.current_stream())
 with torch.cuda.stream(stream):net.forward_chunk=init()
 torch.cuda.synchronize()
 # Restrict poll changes to this instance's tts function, not the global time module.
 fn=type(m.model).tts
 if hasattr(fn,'__code__'):
  local=types.FunctionType(fn.__code__,dict(fn.__globals__,time=PollClock()),fn.__name__,fn.__defaults__,fn.__closure__)
  local.__kwdefaults__=fn.__kwdefaults__
  m.model.tts=types.MethodType(local,m.model)
 m.model.token_min_hop_len=36
 m.model.stream_scale_factor=1.25
