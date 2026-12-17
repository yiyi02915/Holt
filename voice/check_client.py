"""Exercise the actual shipped JS in a server-side sandbox. No requests, audio, or browser."""
from html.parser import HTMLParser
from pathlib import Path
import re, sys, json
import quickjs

class Markup(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids=set()
    def handle_starttag(self,tag,attrs):
        key=dict(attrs).get('id')
        if key:
            assert key not in self.ids,key
            self.ids.add(key)
root=Path('voice')
html=Path(sys.argv[1] if len(sys.argv)>1 else root/'index.html').read_text()
js=Path(sys.argv[2] if len(sys.argv)>2 else root/'studio.js').read_text()
page=Markup()
page.feed(html)
assert not set(re.findall(r"""\$\(["'](\w+)["']\)""",js))-page.ids
for term in ('联调','验收','测试','fixture','打断后遗忘','停播无记忆','轮流说话','测试输入','交互模式','Qwen','快速 ·','连续静音 3 秒','还在听 ·','我说完了','"manual"','id="endpoint"'):
    assert term not in html+js,term
assert 'data-say="暂停"' not in html and 'data-say="停止"' not in html
ctx=quickjs.Context()
ctx.eval('const ids='+json.dumps(sorted(page.ids)))
ctx.eval("""
let time=0
const performance={now:()=>time},setInterval=()=>0,setTimeout=()=>0
const window={},location={host:'isolated'},navigator={}
function el(){return {value:0,textContent:'',dataset:{},children:[],
 classList:{toggle(){},remove(){},add(){}},getContext(){return {}},
 replaceChildren(){this.firstElementChild=this.lastElementChild=null},
 remove(){},appendChild(x){this.firstElementChild??=x;this.lastElementChild=x}}}
const nodes=Object.fromEntries(ids.map(k=>[k,el()]))
const document={body:el(),getElementById:k=>nodes[k],querySelector:el,querySelectorAll:()=>[],createElement:el}
class WebSocket{constructor(url){if(url!=='ws://isolated/C')throw Error(url);this.readyState=1}send(){}close(){}}
class Image{decode(){return new Promise(()=>{})}}
class AudioWorkletProcessor{constructor(){this.port={postMessage:m=>messages.push(m)}}}
const messages=[],clearInterval=()=>{}
const registerProcessor=()=>{}
function assert(x,m){if(!x)throw Error(m)}
""".replace("this.firstElementChild??=x","this.firstElementChild=this.firstElementChild||x"))
ctx.eval(Path(sys.argv[3] if len(sys.argv)>3 else root/'render.js').read_text())
ctx.eval(js)
ctx.eval("""
const commands=[]
speaker={port:{postMessage(m){commands.push(m.type)}}}
gain={gain:{value:1}}
assert(!ids.includes("endpoint")&&!ids.includes("voiceMode")&&!ids.includes("finish"),"auto only")
assert(["chunkTrack","userTrack","holtTrack","eventTrack"].every(k=>ids.includes(k)),"four aligned lanes")
controls()
assert($('quiet').disabled&&$('resume').disabled&&$('recall').disabled&&$('recallUser').disabled,'empty controls')
const recv=(type,d={})=>receive(JSON.stringify({type,turn:1,...d}))
const frame=v=>{time+=20;observe(Int16Array.from({length:320},(_,i)=>v*Math.sin(i*.1)))}
recv('ready')
for(let i=0;i<350;i++)frame(0)
assert(!held&&!phase&&!localTalking,'idle listening')
recv('start',{durations:[1,1,1,1]})
frame(1650)
assert(!held,'one-frame click')
frame(1650)
assert(!held&&!gate&&probe&&!localTalking,'voice onset must not freeze')
recv('dismiss',{seq})
assert(!held&&!gate&&!probe,'noise resumes')
for(let i=0;i<8;i++)frame(0)
for(let i=0;i<5;i++)frame(560)
assert(!held&&probe,'soft onset')
commands.length=0
recv('vad',{active:true,seq,overlap:true})
recv('dismiss',{seq})
assert(!held&&localTalking&&!gate,'overlap keeps playing')
frame(1600)
recv('vad',{active:false,seq,overlap:true})
recv('backchannel',{seq,text:'嗯'})
assert(!held&&!gate&&!localTalking&&gain.gain.value===1&&commands.length===0,'no render commands for backchannel')
recv('vad',{active:true,seq,overlap:true})
recv('hold',{seq})
assert(held&&localTalking&&gain.gain.value===0,'confirmed interrupt freezes audio')
frame(1600)
for(let i=0;i<12;i++)frame(0)
assert(localTalking,'client has no endpoint timer')
recv('vad',{active:false});recv('stop');recv('final',{text:'q'})
time+=3300;tick()
assert($('delay').className.includes('slow'),'delay')
recv('action',{action:'chat',conversation:true,completed:0})
recv('start',{durations:[1,1,1,1]})
assert($('topic').textContent==='q','topic tracked')
controls()
assert(!$('quiet').disabled&&$('resume').disabled&&$('recall').disabled,'in progress controls')
recv('unit_start',{index:0,start:0,text:'x'})
audible(0)
assert($('delay').textContent.includes('3.5'),'latency includes quiet time')
pos=11025;progress()
assert($("memory").textContent!=="x","unheard sentence")
assert($('bar').value===.125&&$('duration').textContent.includes('约'),'estimate')
recv('unit',{index:0,start:0,end:22050,text:'x'})
pos=22050;progress()
assert($("memory").textContent==="x","only after playout")
assert($('bar').value===.25,'first sentence')
recv('unit_start',{index:1,start:22050,text:'y'})
pos=32000;progress()
assert($('bar').value>.25&&$('sentence').textContent.includes('2 / 4'),'no reset')
const before=$('bar').value
recv('stop');recv('action',{action:'pause',conversation:true,completed:1,has_reply:true,last:'x',topic:'q',can_recall_user:true})
controls()
assert($('quiet').disabled&&!$('resume').disabled&&!$('recall').disabled&&!$('recallUser').disabled,'paused controls')
assert($("memory").textContent==="x"&&$("topic").textContent==="q"&&$("memoryState").textContent==="可继续","pause checkpoint")
assert($('bar').value===before&&!phase,'pause')
recv('final',{text:'r'});recv('start',{durations:[2,2,2]})
recv('eos',{samples:110250})
pos=110250;recv('complete')
assert($('bar').value===1&&$('duration').textContent==='00:05 / 00:05','completion')
recv('action',{action:'cancel'})
assert($('bar').value===0,'reset')
assert($("memory").textContent!=="x"&&$("topic").textContent!=="q","memory cleared")
""")
ctx.eval("""
let plays=0,stops=0
cueAudio={getChannelData:()=>new Float32Array(33075),sampleRate:22050}
play={state:'running',currentTime:0,createBufferSource(){return {
 connect(){},start(){plays++},stop(){stops++},disconnect(){}
}}}
recv('action',{action:'pause',confirm:true})
assert(plays===1&&!turn&&pos===0,'voice confirmation has no playout cursor')
frame(1650);frame(1650)
assert(stops===0&&cueSource,'candidate cannot cut a confirmation')
recv('vad',{active:true,overlap:true,seq})
recv('vad',{active:false,overlap:true,seq})
recv('backchannel',{seq,text:'对'})
assert(stops===0&&cueSource,'ack leaves confirmation playing')
recv('cue_stop',{seq})
assert(stops===1&&!cueSource,'actual interrupt stops the confirmation')
recv('action',{action:'pause',confirm:false})
assert(plays===1,'explicit request for quiet')
stopNow()
recv('stop');recv('action',{action:'pause'})
assert(plays===2,'one confirmation per button')
stopMic()
assert(stops===2&&!cueSource,'mic off cancels cue')
stopNow('pause',false);recv('action',{action:'pause'})
assert(plays===2,'no cue after losing mic')
const worklet=new PCM({processorOptions:{mic:false}})
const push=(type,len=0,id=7)=>worklet.port.onmessage({data:{type,turn:id,data:new Int16Array(len).buffer}})
const render=()=>worklet.process([],[[new Float32Array(128)]])
push('start');push('pcm',4000);render()
assert(!worklet.samples,'prebuffer retains cursor')
push('pcm',4000);render();push('hold');render()
assert(worklet.samples===128,'paused even during prefetch')
push('continue')
for(let i=0;i<90;i++)render()
assert(worklet.samples===8000&&messages.filter(m=>m.type==='buffering').length===1,'underrun counted once')
push('pcm',80);render()
assert(worklet.samples===8000,'refill does not advance cursor')
push('end');render()
assert(worklet.samples===8080&&messages[messages.length-1].samples===8080,'short tail')
push('stop');push('start',0,8);push('pcm',16000);render()
assert(worklet.samples===0,'stale PCM never enters the next turn')
""")
import audioop, math, struct
predictor=(0,0)
for j in range(5):
    data=[int(7000*math.sin(.13*(i+j*320))) for i in range(320)]
    ctx.eval('globalThis.frameIMA='+json.dumps(data))
    raw=bytes(json.loads(ctx.eval('JSON.stringify(Array.from((globalThis.encoderIMA||(globalThis.encoderIMA=micEncoder()))(frameIMA)))')))
    payload,next_pred=audioop.lin2adpcm(struct.pack('<320h',*data),2,predictor)
    assert raw==struct.pack('<hB',*predictor)+payload
    predictor=next_pred
print('PASS server JS, controls, isolation, timing, progress, interruption, cue, IMA and buffer')
