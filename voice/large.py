"""Holt text inference. The server owns one private RPC endpoint on the host."""
import os, json, socket, struct, time, traceback, logging
from contextlib import suppress

def main():
    import torch
    from vllm import LLM, SamplingParams
    kind="llm_live"
    model="Qwen3.5-27B"
    llm=LLM(model=os.path.join(os.environ["MODELS"],model),
            max_model_len=4096, max_num_seqs=2, dtype="bfloat16",
            enforce_eager=True, enable_prefix_caching=True, gdn_prefill_backend="triton",
            gpu_memory_utilization=.78, disable_log_stats=True,
            limit_mm_per_prompt={"image":0,"video":0})
    tokenizer=llm.get_tokenizer()
    info=dict(model=model,device=torch.cuda.get_device_name(0),dtype='bfloat16')
    def run(req):
        msg=req.get("messages") or [{"role":"user","content":req["prompt"]}]
        prompt=tokenizer.apply_chat_template(msg,tokenize=False,
                        add_generation_prompt=True,enable_thinking=False)
        opts=SamplingParams(temperature=.55,top_p=.92,top_k=20,
                            repetition_penalty=1.06,seed=req.get('seed',41),
                            max_tokens=min(256,req.get('limit',210)))
        if req.get('stream'):
            engine=llm.llm_engine
            rid=str(time.monotonic_ns())
            ids=tokenizer.encode(prompt,add_special_tokens=False)
            engine.add_request(rid,{'prompt_token_ids':ids},opts)
            finished=False
            try:
                while not finished:
                    for result in engine.step():
                        if result.request_id!=rid:continue
                        finished=result.finished
                        seq=result.outputs[0]
                        # Cumulative snapshots, so a dropped frame never loses text.
                        yield dict(text=seq.text,tokens=len(ids),generated=len(seq.token_ids),
                                   finish=seq.finish_reason,done=finished)
            finally:
                if not finished:engine.abort_request([rid])
            return
        result=llm.generate([prompt],opts,use_tqdm=False)[0]
        answer=result.outputs[0]
        yield dict(text=answer.text.strip(),tokens=len(result.prompt_token_ids),
                   generated=len(answer.token_ids),finish=answer.finish_reason)

    logging.getLogger().setLevel(logging.ERROR)
    def send(c,d):
        c.sendall(json.dumps(d,ensure_ascii=False).encode()+b"\n")

    with socket.socket(socket.AF_UNIX) as server:
        server.bind("\0holt.public."+str(os.getuid())+"."+kind)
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
                                except (BrokenPipeError,ConnectionResetError): break
                except torch.cuda.OutOfMemoryError:
                    traceback.print_exc()
                    raise
                except Exception as e:
                    traceback.print_exc()
                    with suppress(OSError):send(c,dict(error=str(e)[:500]))


if __name__=="__main__":main()
