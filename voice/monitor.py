"""Short-lived, local-only dialogue diagnostics. No microphone audio or disk log."""
import asyncio, collections, json, os, socket, struct, sys, time, secrets

def address(port):
    return "\0holt.public.events.%s.%s" % (os.getuid(), port)

class Monitor:
    def __init__(self):
        self.rows = collections.deque(maxlen=1400)
        self.sessions = {}
        self.server = None

    def prune(self):
        while self.rows and self.rows[0]["at"] < time.time() - 1800:
            self.rows.popleft()

    def write(self, sid, event, **fields):
        self.prune()
        self.rows.append(dict(at=round(time.time(),3), sid=sid, event=event, **fields))

    async def read(self, reader, writer):
        try:
            sock=writer.get_extra_info("socket")
            _,uid,_=struct.unpack("3i",sock.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))
            if uid!=os.getuid():return
            self.prune()
            writer.write((json.dumps(dict(open=list(self.sessions),rows=list(self.rows)),ensure_ascii=False)+"\n").encode())
            await writer.drain()
        finally:
            writer.close()

    async def start(self, port):
        self.server=await asyncio.start_unix_server(self.read, path=address(port))
        while True:
            await asyncio.sleep(15)
            self.prune()

class Call:
    def __init__(self, monitor):
        self.store=monitor
        self.sid=secrets.token_hex(3)
        self.kind=None
        self.enabled=False
        self.seq=0
        self.frame_count=0

    def log(self, event, **fields):
        if self.enabled:
            self.store.write(self.sid, event, source=self.kind, **fields)

    def settings(self,m):
        self.enabled=m.get("diagnostics") is True
        if self.enabled:
            self.store.sessions[self.sid]=True
        else:
            self.store.sessions.pop(self.sid,None)
            self.store.rows=collections.deque((v for v in self.store.rows if v['sid']!=self.sid),maxlen=1400)

    def ui(self,m):
        name=m.get("event")
        if name not in ("mic_on","mic_off","mic_error","input","probe","muted","frozen","first_audio","end_button","stalled","unmuted","device_lost","local_stop","heard","retry","buffering","refilled","pause_cue","reused","opus","decode_error"):return
        self.kind=m.get("source") if m.get("source") in ("mic","fixture","text") else "text"
        fields={k:round(m[k],3) for k in ('ms','turn','samples','level','peak','frame','onset','gate','delay','wait','done','rate','vad') if type(m.get(k)) in (int,float) and abs(m[k])<10**10}
        if name=="mic_error":fields["reason"]=str(m.get("reason",""))[:48]
        self.log(name,**fields)

    def server(self,m):
        if not self.enabled or not isinstance(m,dict):return
        kind=m.get("type")
        if kind not in ('endpoint','vad','dismiss','action','stop','hold','overlap_ignored','cue_stop','backchannel','complete','latency','final','error','start','continue','clarify','unit','busy'):return
        fields={k:m[k] for k in ('turn','active','confidence','ms','manual','silence_ms','completed','last','deck','paused','action','cut','card','archived','message','end','interaction','start_frame','end_frame','at_sample','overlap') if k in m}
        if kind in ('final','unit','backchannel'):fields['text']=m.get('text','')[:250]
        if 'metrics' in m:
            fields.update({k:v for k,v in m['metrics'].items() if k in ('endpoint_ms','asr_ms','llm_ms','tts_first_ms','last_voice_to_pcm_ms','input')})
        self.log(kind,**fields)

    def close(self):
        self.log('closed')
        self.store.sessions.pop(self.sid,None)

async def fetch(port):
    r,w=await asyncio.open_unix_connection(address(port))
    try:
        return json.loads(await r.read())
    finally:w.close()

if __name__=='__main__':
    data=asyncio.run(fetch(18769))
    print('connected',data['open'])
    subset=[row for row in data['rows'] if '--all' in sys.argv or row['source']!='fixture']
    for row in subset[-int(os.getenv('LAST',45)):]:
        print(time.strftime('%H:%M:%S',time.localtime(row['at'])),row["sid"],row["source"],row["event"],
              ' '.join(f'{k}={v}' for k,v in row.items() if k not in ('at','event','sid','source')))
