"""One read-only local model per process. JSON over a private Linux socket."""
import os, sys, json, traceback, time, socket, struct, base64, hashlib, logging, random
from pathlib import Path
import numpy as np
import torch
from importlib.metadata import version
from contextlib import suppress

kind = sys.argv[1]
fast_voice = (kind == 'tts' and os.getenv('HOLT_FAST_TTS')=='1')
root = Path(os.environ["MODELS"])
names = {"asr":"Qwen3-ASR-0.6B","tts":"CosyVoice-300M-SFT","llm":"Qwen2.5-Omni-7B"}
checkpoint = root / names[kind]
torch.set_num_threads(3)
info = dict(model=names[kind], torch=torch.__version__, gpu=torch.cuda.get_device_name(),
            config_hashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest()
                           for p in checkpoint.glob("*") if p.suffix in (".yaml",".json")})

def seed(i):
    random.seed(i)
    np.random.seed(i)
    torch.manual_seed(i)
seed(42)
if kind == "asr":
    from qwen_asr import Qwen3ASRModel
    m = Qwen3ASRModel.from_pretrained(str(checkpoint),dtype=torch.bfloat16,
                                      device_map="cuda:0",max_new_tokens=80)
    info["version"] = version("qwen-asr")
    def run(req):
        x = np.frombuffer(base64.b64decode(req["audio"]),dtype="<i2").astype("float32")/32768
        y = m.transcribe(audio=(x,16000),language=req.get("language"),context=req.get("context",""))
        yield dict(text=y[0].text, language=y[0].language)
elif kind == "tts":
    r = Path(os.environ["REPO"])
    sys.path[:0] = [str(r),str(r/"third_party/Matcha-TTS")]
    from cosyvoice.cli.cosyvoice import CosyVoice
    m = CosyVoice(str(checkpoint),load_jit=False,load_trt=False,fp16=False)
    m.model.token_min_hop_len = 20
    m.model.stream_scale_factor = 1.6
    if fast_voice:
        from fast_steps import accelerate
        accelerate(m)
    info.update(voices=m.list_available_spks(), sample_rate=m.sample_rate, hop=m.model.token_min_hop_len,accelerated=fast_voice)
    def run(req):
        seed(req.get("seed",42))
        text=req["text"]
        for part in m.inference_sft(text, req.get("voice","中文女"),stream=True,
                                    text_frontend=False):
            x=part["tts_speech"].flatten().detach().cpu().numpy()
            if x.size:
                pcm=(np.clip(x,-1,1)*32767).astype("<i2").tobytes()
                yield dict(audio=base64.b64encode(pcm).decode(), samples=len(x))
else:
    import transformers
    from transformers import Qwen2_5OmniForConditionalGeneration,Qwen2_5OmniProcessor
    info["transformers"]=transformers.__version__
    p=Qwen2_5OmniProcessor.from_pretrained(str(checkpoint))
    m=Qwen2_5OmniForConditionalGeneration.from_pretrained(str(checkpoint),
        dtype=torch.bfloat16,device_map={"":"cuda:0"},attn_implementation="sdpa",
        enable_audio_output=False).eval().thinker
    @torch.inference_mode()
    def infer(req):
        text=p.apply_chat_template([dict(role='user',content=[
            {'type':'text','text':req['prompt']}])],tokenize=False,add_generation_prompt=True)
        x=p(text=text,return_tensors='pt').to('cuda')
        m.rope_deltas=None
        labels=req.get("labels","")
        if labels:
            ids=[p.tokenizer.encode(ch,add_special_tokens=False)[0] for ch in labels]
            scores=m(**x,use_cache=False).logits[0,-1,ids].float().softmax(-1).cpu().tolist()
            return dict(text=labels[int(np.argmax(scores))],scores=dict(zip(labels,scores)),
                        tokens=len(x.input_ids[0]),generated=1)
        y=m.generate(**x,max_new_tokens=64,do_sample=False)
        response=y[0,x.input_ids.size(-1):]
        return dict(text=p.tokenizer.decode(response,skip_special_tokens=True),
                    tokens=len(x.input_ids[0]),generated=response.size(0))
    def run(req):
        yield infer(req)

logging.getLogger().setLevel(logging.ERROR)
def send(c,d):
    c.sendall(json.dumps(d,ensure_ascii=False).encode()+b"\n")

with socket.socket(socket.AF_UNIX) as server:
    server.bind("\0holt.public."+str(os.getuid())+(".holt17." if fast_voice else ".holt10.")+kind)
    server.listen(8)
    print("READY",kind,flush=True)
    while True:
        c,_=server.accept()
        with c:
            if struct.unpack("3i",c.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))[1]!=os.getuid():
                continue
            c.settimeout(35)
            try:
                with c.makefile("rb") as io:
                    req=json.loads(io.readline(2100000))
                if req.get("meta"):
                    send(c,info)
                else:
                    start=time.perf_counter()
                    connected=True
                    for out in run(req):
                        if connected:
                            try: send(c,dict(**out,compute_ms=round(1000*(time.perf_counter()-start),2)))
                            except (BrokenPipeError,ConnectionResetError): connected=False
            except torch.cuda.OutOfMemoryError:
                traceback.print_exc()
                raise
            except Exception as e:
                traceback.print_exc()
                with suppress(OSError):send(c,dict(error=str(e)[:500]))
