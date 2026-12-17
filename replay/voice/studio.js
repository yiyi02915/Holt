"use strict";
const $=id=>document.getElementById(id)
let ws,play,speaker,mic,recorder,stream,turn=0,pos=0,units=[],total=0,held=false,onset=0
const state=t=>{if($("status").textContent!==t)$("status").textContent=t}
let seq=0,freezeAt=0,gotFirst=false,localTalking=false,firstAbove=0,peak=0,serialClock=0
let started=0,lastLevel=0,sourceMode='text',trackEpoch=0
function trace(event,extra={}){
 if($('privacy').checked)send({type:'trace',source:sourceMode,event,turn,samples:pos,frame:frameCount,ms:performance.now(),...extra})
}
function settings(){send({type:"diagnostics",diagnostics:$("privacy").checked})}
$('privacy').onchange=settings
function meter(v){
 const bars=$('level').children
 const count=Math.round(Math.min(1,Math.sqrt(v*6))*bars.length)
 for(let i=0;i<bars.length;i++)bars[i].classList.toggle('lit',i<count)
 if($("signalLabel"))$("signalLabel").textContent=stream?"麦克风":"麦克风未开"
}
function waitClock(t){
 if($('waiting').textContent!==t)$('waiting').textContent=t
}
let floor=.003,probe=false,armed=true,low=0,strong=0,weak=0,firstSoft=0,softPos=0
function resetDetector(){
 floor=.003;probe=false;armed=true;low=strong=weak=0
}
// Play confirmations outside the conversation clock. No turn, history or ACK.
const cueFile=typeof fetch==='function'?fetch('/pause.ogg').then(r=>r.ok?r.arrayBuffer():null).catch(()=>null):null
let cueAudio=null,cueSource=null,cueEpoch=0,cueTimer=null,codecReady=false
let decodeQueue=Promise.resolve(),playEpoch=0,lastVoice=-Infinity
function cancelCue(){
 cueEpoch++
 if(cueTimer!==null){clearInterval(cueTimer);cueTimer=null}
 if(cueSource){
   cueSource.onended=null
   cueSource.stop();cueSource.disconnect();cueSource=null;jaw()
 }
}
function negotiate(){
 if(codecReady){send({type:'transport',codec:'opus'});trace('opus')}
}
async function primeCue(ctx){
 try{
   const encoded=await cueFile
   if(!encoded)return
   const clip=await ctx.decodeAudioData(encoded.slice(0))
   if(ctx!==play||clip.duration<.5)return
   cueAudio=clip;codecReady=true;negotiate()
 }catch{trace('decode_error')}
}
const pauseLine='我先停下，等你继续。'
async function confirmPause(){
 if(cueSource)return
 const request=++cueEpoch
 try{
   if(!play||play.state!=='running')await output()
   if(!cueAudio)await cueReady
   if(request!==cueEpoch||!cueAudio||localTalking||gate||turn&&!muting||ws?.readyState!==1)return
   const node=play.createBufferSource(),start=play.currentTime
   node.buffer=cueAudio;node.connect(play.destination)
   const audio=cueAudio.getChannelData(0)
   node.onended=()=>{
     if(node!==cueSource)return
     clearInterval(cueTimer);cueTimer=null;cueSource=null;node.disconnect();jaw()
     if(!turn&&!localTalking&&!gate)state(stream?'正在听':'已停止，进度保留')
   }
   node.start();cueSource=node;trace('pause_cue')
   label('subtitle',pauseLine)
   cueTimer=setInterval(()=>{
     const end=Math.min(audio.length,Math.floor((play.currentTime-start)*cueAudio.sampleRate))
     let power=0
     for(let i=Math.max(0,end-882);i<end;i++)power+=audio[i]*audio[i]
     jaw(Math.sqrt(power/882))
   },40)
 }catch{trace('decode_error')}
}
let cueReady=Promise.resolve()
function enqueue(data){
 if(!turn||!speaker)return
 const epoch=playEpoch,id=turn
 decodeQueue=decodeQueue.then(async()=>{
   if(epoch!==playEpoch||id!==turn)return
   if(!data){speaker.port.postMessage({type:'end',turn:id});return}
   const h=new DataView(data)
   if(data.byteLength>14&&h.getUint32(0)===0x484f5031&&h.getUint32(10)===0x4f676753){
     const count=h.getUint32(4,true),trim=h.getUint16(8,true)
     const buf=await play.decodeAudioData(data.slice(10))
     if(epoch!==playEpoch||id!==turn)return
     const audio=buf.getChannelData(0)
     if(!count||count>22050||audio.length+4<trim+count)throw Error('short block')
     const pcm=new Int16Array(count)
     for(let i=0;i<count;i++)pcm[i]=Math.max(-32768,Math.min(32767,Math.round((audio[i+trim]||0)*32768)))
     data=pcm.buffer
   }
   speaker.port.postMessage({turn:id,type:'pcm',data},[data])
 }).catch(()=>{
   if(epoch!==playEpoch||id!==turn)return
   codecReady=false;trace('decode_error');send({type:'transport',codec:'pcm'})
   stopNow('pause',false);flush()
   note('语音已切回兼容模式。说「继续」可以接上。')
 })
}
// 20 ms IMA ADPCM blocks. Each carries its initial state, including after silence.
const steps=[7,8,9,10,11,12,13,14,16,17,19,21,23,25,28,31,34,37,41,45,50,55,60,66,73,80,88,97,107,118,130,143,157,173,190,209,230,253,279,307,337,371,408,449,494,544,598,658,724,796,876,963,1060,1166,1282,1411,1552,1707,1878,2066,2272,2499,2749,3024,3327,3660,4026,4428,4871,5358,5894,6484,7132,7845,8630,9493,10442,11487,12635,13899,15289,16818,18500,20350,22385,24623,27086,29794,32767]
const shifts=[-1,-1,-1,-1,2,4,6,8]
function micEncoder(){
 let sample=0,index=0
 return frame=>{
   const bytes=new Uint8Array(163)
   new DataView(bytes.buffer).setInt16(0,sample,true);bytes[2]=index
   for(let i=0;i<320;i++){
     const diff=frame[i]-sample
     let d=Math.abs(diff),step=steps[index],code=0,delta=step>>3
     for(let mask=4;mask;mask>>=1,step>>=1){
       if(d>=step){d-=step;delta+=step;code|=mask}
     }
     sample=Math.max(-32768,Math.min(32767,sample+(diff<0?-delta:delta)))
     index=Math.max(0,Math.min(88,index+shifts[code]))
     bytes[3+(i>>1)]|=(code|(diff<0?8:0))<<(i%2?0:4)
   }
   return bytes
 }
}
function observe(frame){
 let e=0,top=0,cross=0,last=frame[0]
 for(const n of frame){
   e+=n*n;top=Math.max(top,Math.abs(n))
   if((last<0)!==(n<0))cross++
   last=n
 }
 const rms=Math.sqrt(e/frame.length),v=rms/32768,now=performance.now()
 peak=Math.max(peak,v)
 if(now-lastLevel>48){meter(v);lastLevel=now}
 const hard=Math.min(.065,Math.max(.021,floor*4.2))
 const soft=Math.min(.044,Math.max(.0115,floor*2.75))
 // Suppress short, high-crest clicks and broadband hiss. All PCM still
 // reaches Silero, including quiet or unvoiced consonants.
 const plausible=cross>0&&cross<frame.length*.43&&top<rms*10
 if(!localTalking&&!probe&&v<hard)floor+=((v>floor ? .013 : .09)*(v-floor))
 if(v<soft*.8){if(++low>=4)armed=true}else low=0
 if(plausible&&v>=hard){
    if(!strong){onset=pos;firstAbove=now}
    strong++
 }else strong=0
 if(plausible&&v>=soft){
    if(!weak){softPos=pos;firstSoft=now}
    weak++
 }else weak=0
 if(strong>=2||weak>=5){lastVoice=now;cancelCue()}
 if(localTalking){
   if(v>Math.max(.006,floor*1.8))lastSound=now
   waitClock($("endpoint").value==="manual"?"说完请点「我说完了」":"正在听")
 }else if(turn&&!held&&armed&&!gate&&!muting&&!probe&&(strong>=2||weak>=5)){
    probe=true;armed=false;gate=true;seq++;freezeAt=now
    muteHere()
    const fast=strong>=2, anchor=fast?onset:softPos
    send({type:"onset",turn,samples:anchor,seq})
    trace("muted",{onset:anchor,delay:now-(fast?firstAbove:firstSoft)+20,level:v,gate:seq})
 }
 if(now-serialClock>2500){
    trace("input",{peak,level:v,vad:localTalking?1:0})
    serialClock=now;peak=0
 }
}
function note(t,who="note"){
 const el=document.createElement('div')
 el.className=who;el.textContent=t
 const root=$("history")
 if(who==="note"&&root.lastElementChild?.textContent===t)return
 if(who!=="note"&&root.firstElementChild?.dataset.welcome)root.firstElementChild.remove()
 root.appendChild(el);root.scrollTop=root.scrollHeight
}
const send=m=>{if(ws?.readyState===1)ws.send(JSON.stringify(m))}
const portrait=$("avatar").getContext('2d',{alpha:false})
const poses=new Map()
let pose="",speakingUntil=0,envelope=0,levelIndex=0
function draw(key){
 if(poses.has(key)&&key!==pose){
   portrait.drawImage(poses.get(key),0,0,512,512)
   pose=key
   $("avatarState").hidden=true
 }
}
async function loadPose(key){
 const img=new Image();img.crossOrigin="anonymous"
 img.src="http://127.0.0.1:18773/"+key+".jpg"
 await img.decode();poses.set(key,img)
}
async function avatar(){
 try{
   await loadPose("l0");draw("l0")
   await Promise.all(Array.from({length:9},(_,i)=>loadPose("v"+i)))
   for(let i=1;i<39;i+=4)await Promise.all([0,1,2,3].filter(n=>i+n<39).map(n=>loadPose("l"+(i+n))))
   setInterval(()=>{
     if(performance.now()<speakingUntil&&(cueSource||!held&&turn))return
     draw('l'+Math.round(19-19*Math.cos(performance.now()/1250)))
   },65)
 }catch{
   if(!pose)$("avatarState").textContent="本机形象未连接 · 语音仍可用"
   setTimeout(avatar,10000)
 }
}
avatar()
function jaw(amp=null){
 if(amp===null){speakingUntil=0;envelope=0;levelIndex=0;draw("v0");return}
 speakingUntil=performance.now()+240
 envelope=.36*envelope+.64*Math.max(0,amp-.004)
 const target=Math.min(7,Math.round(Math.sqrt(envelope*6)*7))
 levelIndex+=Math.max(-3,Math.min(3,target-levelIndex))
 draw("v"+levelIndex)
}
let gate=false,muting=false,recordSource=null,gain,frameCount=0,flushBatch=null
setInterval(()=>{
 const t=$("timer")
 if(!t)return
 const elapsed=started?Math.floor((performance.now()-started)/1000):0
 t.textContent=fmt(elapsed)
},500)
function memory(m){
 if(m.completed===undefined||!m.conversation)return
 $("memoryState").textContent=m.has_reply?"可继续":m.paused?"已停止":"本次对话"
 $("memory").textContent=m.last?("上次说到「"+m.last+"」"):m.topic?("待续 · "+m.topic):"随时打断，说「继续」就能接着聊。"
}
function muteHere(){
 if(held)return
 held=true;jaw()
 if(turn)speaker?.port.postMessage({type:"hold",turn})
 if(gain)gain.gain.value=0
}
function releaseHere(){
 held=false
 if(gain)gain.gain.value=1
 if(turn)speaker?.port.postMessage({type:"continue",turn})
}
function flush(){
 playEpoch++;decodeQueue=Promise.resolve()
 if(turn)speaker?.port.postMessage({type:"stop",turn})
 turn=pos=total=0;units=[];held=false;strong=weak=0;jaw()
}
// One clock for the user turn, another for consumed audio (which may stall).
let building=false,phase="",since=null,lastSound=null,source="",durations=[],highWater=0,lastRendered=null
const label=(id,t)=>{if($(id).textContent!==t)$(id).textContent=t}
const fmt=seconds=>[Math.floor(seconds/60),Math.floor(seconds%60)].map(n=>String(n).padStart(2,'0')).join(':')
function clearWait(message="等待对话",hint="随时可以插话，我会等你说完。"){
 phase="";since=null;lastSound=null;source=""
 $("delay").className="";label("delay",message);label("responseHint",hint)
}
function listen(){
 clearWait("正在听","我会等你说完。")
 lastSound=performance.now()
}
function tick(){
 if(turn&&gotFirst&&!held&&!gate&&lastRendered!==null&&(!total||pos<total)&&performance.now()-lastRendered>850)state("声音缓冲中…")
 if(!phase||since===null)return
 const seconds=Math.max(0,(performance.now()-since)/1000)
 const slow=seconds>=2.5
 $("delay").className=slow?"busy slow":"busy"
 label("delay",phase+" · "+seconds.toFixed(1)+" 秒")
 label("responseHint",slow?"这次稍慢，还在准备回答。你可以继续说。":
   source==="mic"?"从最后一次发声开始计时。":"从发送文字开始计时。")
}
setInterval(tick,100)
function pending(next){
 if(since===null){
   source=lastSound!==null?"mic":"text"
   since=lastSound??performance.now()
 }
 phase=next;tick()
}
function audible(samples){
 if(since===null)return
 const seconds=Math.max(0,(performance.now()-since)/1000-samples/22050)
 const from=source==="mic"?"最后发声至开始播放。":"发送文字至开始播放。"
 clearWait("响应 "+seconds.toFixed(1)+" 秒",from)
}
function resetTimeline(){
 label("duration","00:00 / --:--");label("sentence","回答进度");$("bar").value=0
}
function progress(){
 const u=units.find(x=>x.start<=pos&&x.end>pos)
 for(const e of units)if(!e.logged&&e.end<=pos){
   e.logged=true;note(e.text,"bubble");label("subtitle",e.text)
 }
 if(u&&pos>u.start)label("subtitle",u.text)
 let estimate=0
 for(let i=0;i<durations.length;i++){
    const x=units[i]
    estimate+=x&&Number.isFinite(x.end)?x.end-x.start:
      Math.max(durations[i]*22050,x?pos-x.start+2205:0)
 }
 const length=total||Math.max(pos+2205,estimate)
 const n=durations.length
 const current=u?u.index+1:units.length||1
 if(n)label("sentence",building?"第 "+current+" 句":"第 "+Math.min(current,n)+" / "+n+" 句")
 label("duration",fmt(pos/22050)+" / "+(total?"":"约 ")+fmt(length/22050))
 highWater=Math.max(highWater,Math.min(total?1:.98,pos/length))
 $("bar").value=highWater
}
function receive(data){
 if(data instanceof ArrayBuffer){
   if(data.byteLength)enqueue(data)
   return
 }
 const m=JSON.parse(data),k=m.type
 const old=m.seq!=null&&m.seq<seq&&gate

 memory(m)
 if(k==="busy"){note(m.message);return}
 if(k==="ready"){state("准备就绪");$("net").className="indicator online";$("net").textContent="已连接";return}
 if(k==="partial"){$("partial").textContent=m.text;return}
 if(k==="final"){if(old)return;pending("思考中");gate=false;waitClock("");note(m.text,"bubble me");$("partial").textContent="";state("正在理解");return}
 if(k==="dismiss"){
   if(old||muting||!probe||localTalking)return
   probe=false;gate=false
   if(turn===m.turn){releaseHere();state(gotFirst?"Holt 正在说":"准备播放")}
   return
 }
 if(k==="vad"){
   if(old||muting)return
   probe=false;localTalking=m.active
   $("ear").className=m.active?"hot":""
   if(m.active){
     cancelCue();gate=true;muteHere();listen();state("我在听，请说完");waitClock("正在听")
   }else{
     pending("识别中");waitClock("正在识别");state("正在识别")
   }
   return
 }
 if(k==="clarify"){
   if(old)return
   probe=gate=localTalking=muting=false;waitClock("");$("partial").textContent=""
   clearWait(stream?"正在听":"等待对话")
   if(m.message.includes('50 秒'))note(m.message)
   state(stream?"正在听":"准备就绪")
   $("subtitle").textContent=m.has_reply?"我先停下，等你继续。":"我在听。"
   return
 }
 if(k==="error"){if(old)return;clearWait("未能回答");gate=false;waitClock("");muting=false;note(m.message);flush();state("请重试");return}
 if(k==="action"){
   const action=m.action
   if(action==="pause"||action==="cancel"){
     const spoken=m.confirm&&!old&&!muting&&!localTalking&&!gate&&performance.now()-lastVoice>140
     if(action==="cancel")cancelCue()
     muting=false;probe=false;if(!old){clearWait(action==="pause"?"已停止":"等待对话");gate=false;localTalking=false;waitClock("")}flush()
     state(action==="pause"?"已停止，进度保留":m.archived?"已结束，进度保留":"对话记忆已清除")
     $("subtitle").textContent=action==="pause"||m.archived?pauseLine:"已清空对话记忆"
     if(spoken)confirmPause()
   }
   if(action==="cancel"){$("history").replaceChildren();resetTimeline()}
 }
 if(k==="start"){
   cancelCue();flush();building=!!m.loading;durations=m.durations||[];highWater=0;gotFirst=false;turn=m.turn;if(!gate&&!muting)pending("准备声音");speaker.port.postMessage(m);if(gate||muting)muteHere();else releaseHere();$("subtitle").textContent="正在准备语音…";state("准备播放");progress();return
 }
 if(!turn||m.turn!==turn)return
 if(k==="durations"){durations=m.durations;building=false;progress();return}
 if(k==="unit_start"){
   if(m.index===0) speaker.port.postMessage({type:'lead',turn,samples:Math.round(22050*(m.text.length <= 14 ? 0.24 : 0.18))})
   units.push({...m,end:Infinity,logged:false})
 }
 if(k==="unit"){const u=units.find(e=>e.index===m.index);if(u)Object.assign(u,m);else units.push({...m,logged:false});progress()}
 if(k==="eos"){total=m.samples;building=false;enqueue(null);progress()}
 if(k==="hold"||k==="continue"){
   if(k==="hold"||gate||muting)muteHere();else releaseHere()
   strong=weak=0;jaw();state(held?"我在听，请说完":"继续播放")
 }
 if(k==="stop"){state("已打断");flush()}
 if(k==="complete"){
   progress();flush();state(stream?"正在听":"等待下一句")
   $("bar").value=1
 }
}
async function output(){
 if(!play||play.state==="closed"){
   play=new AudioContext({sampleRate:22050})
   await play.resume()
   cueReady=primeCue(play)
   await play.audioWorklet.addModule('/render.js')
   speaker=new AudioWorkletNode(play,"pcm",{outputChannelCount:[1],processorOptions:{mic:false}})
   speaker.port.onmessage=({data:m})=>{
     if(m.turn!==turn||!turn)return
     if(m.type==="buffering"||m.type==="refilled"){
       trace(m.type,{wait:m.wait||0})
       if(m.type==="buffering"&&!held&&!gate)state("声音缓冲中…")
       return
     }
     if(m.type==="frozen"){
       trace("frozen",{samples:m.samples,delay:performance.now()-freezeAt,gate:seq})
       return
     }
     if(!gotFirst&&!held&&!gate){gotFirst=true;audible(m.samples);trace("first_audio",{samples:m.samples})}
     lastRendered=performance.now();pos=m.samples;progress();send(m)
     if(!held){jaw(m.amp);state("Holt 正在说")}
   }
   gain=play.createGain();speaker.connect(gain).connect(play.destination)
 }else if(play.state==="suspended")await play.resume()
}
function stopMic(){
 cancelCue()
 started=0;trackEpoch++;if(stream)trace("mic_off")
 stream?.getTracks().forEach(t=>t.stop());stream=null
 if(mic&&mic.state!=="closed")mic.close()
 mic=null;recorder=null
 recordSource=null;flushBatch=null;frameCount=0;localTalking=false;resetDetector();peak=0;gate=false;meter(0);waitClock("");document.body.classList.remove("active");$("ear").className=""
 $("mic").textContent="开启麦克风";$("mic").classList.remove("danger")
}
function connect(){
 stopMic();flush();seq=0;sourceMode="text";muting=false;gate=false;memory({conversation:true,completed:0})
 const prev=ws;ws=null;prev?.close()
 $("net").className="indicator";$("net").textContent="正在连接"
 $("history").replaceChildren();$("partial").textContent="";$("bar").value=0
 clearWait();resetTimeline();$("subtitle").textContent="你好，今天想聊些什么？"
 note("我是 Holt。最近有什么想聊的吗？")
 $("history").firstElementChild.dataset.welcome="1"
 const sock=new WebSocket("ws://"+location.host+"/C");ws=sock;sock.binaryType="arraybuffer"
 sock.onopen=()=>{if(sock===ws){settings();endpoint();negotiate()}}
 sock.onmessage=e=>{if(sock===ws)receive(e.data)}
 sock.onclose=()=>{if(sock!==ws)return;stopMic();flush();clearWait("连接断开");$("net").className="indicator";$("net").textContent="连接断开";state("请点击新对话")}
}
async function say(text){
 if(!text.trim())return
 if(ws?.readyState!==1)return note("等待连接后再试。")
 try{
   cancelCue();await output()
   if(/^(停止|暂停|清空记忆|停一下|停下|停止说话|先停一下|stop|pause)[。！.!]?$/i.test(text.trim())){
     return stopNow(text.trim().startsWith("清空")?"cancel":"pause")
   }
   if(turn&&!gate){freezeAt=performance.now();muteHere()}
   if(!phase&&!localTalking&&!gate){sourceMode="text";lastSound=null;pending("思考中")}
   send({type:'text',text:text.trim()})
 }catch(e){note("播放初始化失败　"+e.message)}
}
function stopNow(action="pause",feedback=true){
 if(!feedback||action!=="pause")cancelCue()
 const sample=pos
 trace("local_stop");freezeAt=performance.now();localTalking=false;muting=true;gate=false;probe=false;strong=weak=0
 clearWait("已停止");muteHere();state("已静音");$("partial").textContent=""
 send({type:"control",action,turn,samples:sample})
 if(feedback&&action==="pause")confirmPause()
}
$("quiet").onclick=()=>stopNow()
function endpoint(){send({type:"endpoint",kind:$("endpoint").value})}
$("endpoint").onchange=endpoint
$("finish").onclick=()=>{
 if(!stream){note("请先开启麦克风，或直接输入问题。");return}
 localTalking=false;trace("end_button");flushBatch?.();send({type:"finish"})
}
async function capture(){
 const socket=ws,epoch=++trackEpoch
 sourceMode="mic"
 if(socket?.readyState!==1)throw Error("请先连接服务。")
 await output()
 mic=new AudioContext({sampleRate:16000})
 await mic.resume()
 {
   if(!navigator.mediaDevices?.getUserMedia)throw Error("浏览器不支持麦克风，请在 Chrome 或 Edge 打开此页。")
   const acquired=await navigator.mediaDevices.getUserMedia({audio:{channelCount:1,echoCancellation:true,noiseSuppression:true,autoGainControl:false}})
   if(socket!==ws||epoch!==trackEpoch){acquired.getTracks().forEach(x=>x.stop());return}
   stream=acquired
   const track=stream.getAudioTracks()[0]
   track.onended=()=>{if(epoch===trackEpoch){trace('device_lost');stopNow('pause',false);stopMic();note("麦克风已断开，请重新开启。")}}
 }
 if(socket!==ws||epoch!==trackEpoch)return
 await mic.audioWorklet.addModule("/render.js")
 recorder=new AudioWorkletNode(mic,'pcm',{processorOptions:{mic:true}})
 const encodeFrame=micEncoder()
 let batch=new Int16Array(320),n=0
 flushBatch=()=>{if(n&&socket.readyState===1){batch.fill(0,n);socket.send(encodeFrame(batch));n=0}}
 recorder.port.onmessage=({data:m})=>{
   if(socket!==ws||socket.readyState!==1||!stream)return
   sourceMode="mic";const samples=new Int16Array(m.pcm);frameCount+=samples.length
   for(const x of samples){batch[n++]=x;if(n===batch.length){observe(batch);socket.send(encodeFrame(batch));n=0}}
 }
 serialClock=performance.now()
 trace("mic_on",{rate:mic.sampleRate})
 {if($("permission"))$("permission").hidden=true;started=performance.now();document.body.classList.add("active")}
 recordSource=mic.createMediaStreamSource(stream)
 recordSource.connect(recorder).connect(mic.destination)
 {$("mic").textContent="关闭麦克风";$("mic").classList.add("danger");state("正在听");clearWait("正在听")}
}
$("mic").onclick=async()=>{
 if(stream){flushBatch?.();if(gate||localTalking||probe)stopNow('pause',false);stopMic();if(!turn)state("麦克风已关闭");return}
 $("mic").disabled=true
 try{await capture()}
 catch(e){
   trace('mic_error',{reason:e.name});stopMic();state("麦克风未开启")
   if(e.name==="NotAllowedError"&&$("permission"))$("permission").hidden=false
   note(({NotAllowedError:"请允许麦克风权限。如果内置浏览器无法授权，请在 Edge 或 Chrome 打开当前链接。",NotFoundError:"找不到输入设备，请连接麦克风后重试。",NotReadableError:"麦克风正被占用，请关闭其他独占录音的应用。"})[e.name]||"未能开启麦克风　"+e.message)
 }
 finally{$("mic").disabled=false}
}
document.querySelector("form").onsubmit=e=>{e.preventDefault();say($("text").value);$("text").value=""}
for(const b of document.querySelectorAll("[data-say]"))b.onclick=()=>say(b.dataset.say)
$("reset").onclick=connect
if($("copyLink"))$("copyLink").onclick=async()=>{
 try{await navigator.clipboard.writeText(location.origin+"/");$("copyLink").textContent="已复制"}
 catch{$("copyLink").textContent=location.origin}
}
window.onpagehide=()=>{stopMic();flush();ws?.close();play?.close()}
connect()
