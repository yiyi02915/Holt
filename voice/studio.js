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
let floor=.003,probe=false,overlapping=false,probeAt=0,armed=true,low=0,strong=0,weak=0,firstSoft=0,softPos=0
function resetDetector(){
 floor=.003;probe=overlapping=false;probeAt=0;armed=true;low=strong=weak=0
}
// Play confirmations outside the conversation clock. No turn, history or ACK.
const cueFile=typeof fetch==='function'?fetch('/pause.ogg').then(r=>r.ok?r.arrayBuffer():null).catch(()=>null):null
let cueAudio=null,cueSource=null,cueEpoch=0,cueTimer=null,codecReady=false
let decodeQueue=Promise.resolve(),playEpoch=0,lastVoice=-Infinity
function cancelCue(){
 cueEpoch++
 if(cueTimer!==null){clearInterval(cueTimer);cueTimer=null}
 if(cueSource){
   tracks.endCue()
   cueSource.onended=null
   cueSource.stop();cueSource.disconnect();cueSource=null;jaw()
 }
}
function negotiate(){
 if(codecReady){send({type:'transport',codec:'opus',reuse:true});trace('opus')}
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
     tracks.endCue(true)
     clearInterval(cueTimer);cueTimer=null;cueSource=null;node.disconnect();jaw()
     if(!turn&&!localTalking&&!gate)state(stream?'正在听':'已暂停，进度保留')
   }
   node.start();cueSource=node;tracks.cue();trace('pause_cue')
   label('subtitle',pauseLine)
   cueTimer=setInterval(()=>{
     const end=Math.min(audio.length,Math.floor((play.currentTime-start)*cueAudio.sampleRate))
     let power=0
     for(let i=Math.max(0,end-882);i<end;i++)power+=audio[i]*audio[i]
     const amp=Math.sqrt(power/882)
     tracks.cueTick();jaw(amp)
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
 const voiced=strong>=2||weak>=5
 tracks.frame(voiced,now,voiced?(strong>=2?firstAbove:firstSoft):null,v)
 if(voiced)lastVoice=now
 if(localTalking){
   if(v>Math.max(.006,floor*1.8))lastSound=now
   if(!overlapping)waitClock("正在听")
 }else if((turn||cueSource)&&!held&&armed&&!gate&&!muting&&!probe&&!overlapping&&voiced){
    // A local edge is evidence for capture timing only. Keep rendering PCM,
    // mouth motion and playback ACKs at full volume until a turn is claimed.
    probe=true;armed=false;seq++
    const fast=strong>=2,anchor=fast?onset:softPos
    probeAt=(fast?firstAbove:firstSoft)-20
    send({type:"onset",turn,samples:anchor,seq,cue:!!cueSource})
    trace("probe",{onset:anchor,delay:now-probeAt,level:v,gate:seq})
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
let topic='',intent='',finalText='',checkpoint=false,hasLast=false,hasUser=false
function controls(){
 const online=ws?.readyState===1
 const ready=online&&!muting&&!gate
 const idle=ready&&!turn&&!phase&&!probe&&!overlapping&&!localTalking
 $('quiet').disabled=!(ready&&(turn||phase||cueSource))
 $('resume').disabled=!(idle&&checkpoint)
 $('recall').disabled=!(idle&&hasLast)
 $('recallUser').disabled=!(idle&&hasUser)
 $('hint').textContent=checkpoint&&!turn?'说「继续」或点继续，从没说完的那句接上。':'直接开口就能打断，暂停后可说「继续」。'
}
function detail(id,text,empty){
 const node=$(id)
 node.textContent=text||empty
 node.classList.toggle('empty',!text)
}
function resetMemory(){
 topic=intent=finalText='';checkpoint=hasLast=hasUser=false
 detail("topic","","还没有开始对话")
 detail("memory","","这里会保留说完的最后一句。")
 label("topicLabel","最近话题");label("memoryState","本次对话")
 $("memoryState").classList.toggle('ready',false)
}
function memory(m){
 if(m.type==='final')finalText=m.text
 if(m.type==='action'){
   intent=m.action
   if(intent==='cancel'){resetMemory();return}
   if(intent==='chat'&&finalText)topic=finalText
 }
 if(m.completed===undefined||!m.conversation)return
 checkpoint=!!m.has_reply;hasLast=!!m.last;hasUser=!!m.can_recall_user
 $("memoryState").textContent=checkpoint?"可继续":m.paused?"已暂停":"本次对话"
 $("memoryState").classList.toggle('ready',checkpoint)
 label("topicLabel",checkpoint?"待续话题":"最近话题")
 detail("topic",m.topic||topic,"还没有开始对话")
 detail("memory",m.last,checkpoint?"这段话还没说完第一句。":"这里会保留说完的最后一句。")
}
function muteHere(){
 if(held)return
 held=true;tracks.breakOutput();jaw()
 if(turn)speaker?.port.postMessage({type:"hold",turn})
 if(gain)gain.gain.value=0
}
function releaseHere(){
 held=false
 if(gain)gain.gain.value=1
 if(turn)speaker?.port.postMessage({type:"continue",turn})
}
function flush(){
 tracks.breakOutput()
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
 controls()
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
   e.logged=true;tracks.completed(turn,e);note(e.text,"bubble");label("subtitle",e.text)
   if(!checkpoint&&!held&&!gate&&(intent==='chat'||intent==='resume'))detail('memory',e.text,'')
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
// Keep only the most recent 128 compressed Holt packets in this connection.
// Process the cache protocol before turn gating, including packets arriving after a stop.
const replayBlocks=new Map()
function receive(data){
 if(data instanceof ArrayBuffer){
   if(data.byteLength>=8){
     const view=new DataView(data),magic=view.getUint32(0),id=view.getUint32(4,true)
     if(magic===0x48535431){
       data=data.slice(8)
       replayBlocks.set(id,data)
       if(replayBlocks.size>128)replayBlocks.delete(replayBlocks.keys().next().value)
     }else if(magic===0x48524631){
       data=replayBlocks.get(id)
       if(!data){
         send({type:'transport',codec:'opus',reuse:false})
         stopNow('pause',false);flush()
         note('已保留进度。说「继续」可重新接收声音。')
         return
       }
       trace('reused')
     }
   }
   if(data.byteLength)enqueue(data)
   return
 }
 const m=JSON.parse(data),k=m.type
 const old=m.seq!=null&&m.seq<seq&&gate

 // Classification can trail playback. Resolve by capture frame, never by latest row.
 if(k==='backchannel'||k==='final'||k==='overlap_ignored')tracks.verdict(m)
 if(k==='backchannel'||k==='overlap_ignored'){
   if(old||turn&&m.turn!==turn||muting||localTalking)return
   probe=overlapping=gate=false;probeAt=0;lastSound=null
   waitClock("");$("partial").textContent=""
   // A label never controls the renderer or the clock of the current reply.
   if(!turn&&!cueSource)state(stream?"正在听":"等待下一句")
   return
 }
 if(k==='cue_stop'){if(!old&&!muting){cancelCue();overlapping=false}return}
 if(!old||k==='action'&&m.action==='cancel')memory(m)
 if(k==="busy"){note(m.message);return}
 if(k==="ready"){state("准备就绪");$("net").className="indicator online";$("net").textContent="已连接";return}
 if(k==="partial"){$("partial").textContent=m.text;return}
 if(k==="final"){if(old)return;overlapping=probe=false;probeAt=0;pending("思考中");gate=false;waitClock("");note(m.text,"bubble me");$("partial").textContent="";state("正在理解");return}
 if(k==="dismiss"){
   if(old||muting||!probe||localTalking)return
   tracks.dismiss();probe=false;probeAt=0
   return
 }
 if(k==="vad"){
   if(old||muting)return
   tracks.vad(m)
   probe=false;localTalking=m.active
   $("ear").className=m.active?"hot":""
   overlapping=!!m.overlap
   if(overlapping){
     if(m.active){lastSound=lastVoice>0?lastVoice:performance.now();if(!probeAt)probeAt=lastSound}
     return
   }
   if(m.active){
     cancelCue();gate=true;muteHere();listen();state("我在听，请说完");waitClock("正在听")
   }else{
     pending("识别中");waitClock("正在识别");state("正在识别")
   }
   return
 }
 if(k==="clarify"){
   if(old)return
   tracks.unresolved()
   overlapping=probe=gate=localTalking=muting=false;probeAt=0;waitClock("");$("partial").textContent=""
   clearWait(stream?"正在听":"等待对话")
   if(m.message.includes('50 秒'))note(m.message)
   state(stream?"正在听":"准备就绪")
   $("subtitle").textContent=m.has_reply?"我先停下，等你继续。":"我在听。"
   return
 }
 if(k==="error"){if(old)return;overlapping=probe=false;clearWait("未能回答");gate=false;waitClock("");muting=false;note(m.message);flush();state("请重试");return}
 if(k==="action"){
   const action=m.action
   if(action==="pause"||action==="cancel"){
     const spoken=m.confirm&&!old&&!muting&&!localTalking&&!gate&&performance.now()-lastVoice>140
     if(action==="cancel"){cancelCue();replayBlocks.clear();tracks.clear(false);lastVoice=-Infinity}
     muting=false;overlapping=probe=false;probeAt=0;if(!old){clearWait(action==="pause"?"已暂停":"等待对话");gate=false;localTalking=false;waitClock("")}flush()
     state(action==="pause"?"已暂停，进度保留":m.archived?"已结束，进度保留":"对话记忆已清除")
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
   if(m.index===0&&durations.length>1&&m.text.length<=14)
     speaker.port.postMessage({type:'lead',turn,samples:26460})
   units.push({...m,end:Infinity,logged:false})
 }
 if(k==="unit"){const u=units.find(e=>e.index===m.index);if(u)Object.assign(u,m);else units.push({...m,logged:false});progress()}
 if(k==="eos"){total=m.samples;building=false;enqueue(null);progress()}
 if(k==="hold"||k==="continue"){
   if(k==="hold"&&!held){
     freezeAt=performance.now()
     if(overlapping||probe){
       gate=true;overlapping=probe=false
       const heardAt=lastSound
       listen();lastSound=heardAt??lastSound;waitClock("正在听")
       trace("muted",{onset:pos,delay:probeAt?freezeAt-probeAt:0,gate:seq})
     }
   }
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
     lastRendered=performance.now()
     if(!held&&!gate&&!muting)tracks.played(turn,pos,m.samples,lastRendered,units)
     pos=m.samples;progress();send(m)
     if(!held&&!gate&&!muting){jaw(m.amp);state("Holt 正在说")}
   }
   gain=play.createGain();speaker.connect(gain).connect(play.destination)
 }else if(play.state==="suspended")await play.resume()
}
function stopMic(){
 tracks.stopInput()
 cancelCue()
 started=0;trackEpoch++;if(stream)trace("mic_off")
 stream?.getTracks().forEach(t=>t.stop());stream=null
 if(mic&&mic.state!=="closed")mic.close()
 mic=null;recorder=null
 recordSource=null;flushBatch=null;frameCount=0;localTalking=false;lastVoice=-Infinity;resetDetector();peak=0;gate=false;meter(0);waitClock("");document.body.classList.remove("active");$("ear").className=""
 $("mic").textContent="开启麦克风";$("mic").classList.remove("danger")
}
function connect(){
 replayBlocks.clear()
 stopMic();flush();seq=0;sourceMode="text";muting=false;gate=false;lastVoice=-Infinity
 tracks.clear();resetMemory()
 const prev=ws;ws=null;prev?.close();controls()
 $("net").className="indicator";$("net").textContent="正在连接"
 $("history").replaceChildren();$("partial").textContent="";$("bar").value=0
 clearWait();resetTimeline();$("subtitle").textContent="你好，今天想聊些什么？"
 note("我是 Holt。最近有什么想聊的吗？")
 $("history").firstElementChild.dataset.welcome="1"
 const sock=new WebSocket("ws://"+location.host+"/C");ws=sock;sock.binaryType="arraybuffer"
 sock.onopen=()=>{if(sock===ws){settings();negotiate()}}
 sock.onmessage=e=>{if(sock===ws)receive(e.data)}
 sock.onclose=()=>{if(sock!==ws)return;replayBlocks.clear();stopMic();flush();clearWait("连接断开");$("net").className="indicator";$("net").textContent="连接断开";state("请点击新对话")}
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
 tracks.stopInput()
 trace("local_stop");freezeAt=performance.now();localTalking=false;muting=true;gate=false;overlapping=probe=false;probeAt=0;strong=weak=0
 clearWait("已暂停");muteHere();state("已静音");$("partial").textContent=""
 send({type:"control",action,turn,samples:sample})
 if(feedback&&action==="pause")confirmPause()
}
$("quiet").onclick=()=>{
 if(cueSource&&!turn){cancelCue();state(stream?'正在听':'已暂停');controls();return}
 if(!muting&&!gate&&(turn||phase))stopNow()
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
 flushBatch=()=>{if(n&&socket.readyState===1){tracks.frame(false,performance.now());batch.fill(0,n);socket.send(encodeFrame(batch));n=0}}
 recorder.port.onmessage=({data:m})=>{
   if(socket!==ws||epoch!==trackEpoch||socket.readyState!==1||!stream)return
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
 if(stream){flushBatch?.();if(gate||localTalking&&!overlapping)stopNow('pause',false);else send({type:'mic_off'});stopMic();if(!turn)state("麦克风已关闭");return}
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
window.onpagehide=()=>{stopMic();flush();tracks.clear();ws?.close();play?.close()}
// A single monotonic clock for two *segment* lanes. Keep timing and snippets
// for 30 s. The 20 ms packet index survives a mic toggle, not a new socket.
// VAD closes a user chunk; ASR can revise that exact chunk after another starts.
function createTracks(){
 const canvas=[$("userTrack"),$("holtTrack")],ctx=canvas.map(c=>c.getContext("2d"))
 const reduced=window.matchMedia?.('(prefers-reduced-motion: reduce)')
 const times=new Float64Array(2048),levels=new Float32Array(2048)
 const bins=new Map()
 const plots=[$('chunkTrack'),...canvas,$('eventTrack')]
 const pens=[plots[0].getContext('2d'),...ctx,plots[3].getContext('2d')]
 let base=performance.now(),dirty=true
 function packet(t,kind){
   const i=Math.floor((t-base)/500),at=base+i*500
   let b=bins.get(i)
   if(!b){
     b={id:'C'+(i+1),kind:'chunk',start:at,end:t}
     bins.set(i,b)
     if(bins.size>65)bins.delete(bins.keys().next().value)
   }
   b.end=t;b[kind]=true
 }
 const kinds={speech:'说话',playing:'播放',backchannel:'附和',interrupt:'打断',cue:'确认',pending:'识别中',unknown:'未听清'}
 let frameNo=0,clips=[],ids=[0,0],input=null,ghost=null,output=null,ack=null
 let seconds=12,focus=null,hover=null,stamp=-Infinity,previous='',palette
 function append(lane,start,kind,attrs){
   const row={lane,start,end:start,kind,id:(lane?'H':'U')+(++ids[lane]),...attrs}
   clips.push(row)
   if(clips.length>256)clips.shift()
   previous=''
   return row
 }
 function captureTime(n,first){
   const k=first?n+1:n
   if(k>0&&k<=frameNo&&frameNo-k<times.length)return times[k%times.length]-(first?20:0)
   return performance.now()
 }
 function frame(loud,t,onset,level=0){
   times[++frameNo%times.length]=t;levels[frameNo%times.length]=level
   packet(t,'mic')
   if(ghost&&t-ghost.end>360)ghost=null
   if(loud&&!input){
     if(!ghost)ghost={lane:0,start:Math.max(t-140,onset-20),kind:'pending',id:'…',cue:!!cueSource}
     ghost.end=t
   }
   if(input&&loud)input.end=t
 }
 function vad(m){
   if(!Number.isInteger(m.start_frame))return
   let row=clips.find(c=>c.frame===m.start_frame)
   if(m.active){
     if(row)return
     const at=captureTime(m.start_frame,true)
     const local=ghost&&ghost.end>=at-120&&ghost.start<=at+370?ghost:null
     const start=local?local.start:at
     input=append(0,start,'pending',{frame:m.start_frame,cutCue:!!(local?.cue||cueSource)})
     input.end=Math.max(start+20,local?.end??start+20,Math.min(performance.now(),start+140))
     if(local)ghost=null
   }else if(row){
     row.end=Math.max(row.start+20,captureTime(m.end_frame,false))
     row.closed=true
     if(input===row)input=null
   }
 }
 function verdict(m){
   if(!Number.isInteger(m.start_frame))return
   const row=clips.find(c=>c.frame===m.start_frame)
   if(!row||row.kind!=='pending')return
   row.kind=m.type==='backchannel'?'backchannel':m.type==='overlap_ignored'?'unknown':m.interaction==='interrupt'?'interrupt':'speech'
   row.text=m.text
   previous=''
 }
 function unresolved(){
   const row=clips.slice().reverse().find(c=>c.kind==='pending'&&c.closed)
   if(row)row.kind='unknown'
   previous=''
 }
 function stopInput(){
   if(input){input.kind='unknown';input.closed=true}
   ghost=input=null
 }
 function dismiss(){ghost=null}
 function breakOutput(){output=null}
 function played(id,from,to,t,rows){
   if(to<=from)return
   packet(t,'out')
   // Split at each real TTS boundary, even when a worklet report spans two.
   for(const u of rows){
     const a=Math.max(from,u.start),b=Math.min(to,u.end)
     if(b<=a)continue
     const start=t-(to-a)/22.05,finish=t-(to-b)/22.05
     if(!output||output.turn!==id||output.unit!==u.index||start-output.end>120){
       output=append(1,start,'playing',{turn:id,unit:u.index,samples:0})
     }
     output.end=Math.max(output.end,finish)
     output.samples+=b-a
   }
 }
 function completed(id,u){
   // Only the final piece may expose a completed sentence.
   const last=clips.slice().reverse().find(c=>c.turn===id&&c.unit===u.index)
   if(last)last.text=u.text
 }
 function cue(){ack=append(1,performance.now(),'cue',{})}
 function cueTick(){if(ack){ack.end=performance.now();packet(ack.end,'out')}}
 function endCue(done=false){
   if(!ack)return
   cueTick()
   if(done)ack.text=pauseLine
   ack=null
 }
 function clear(socket=true){
   if(socket)frameNo=0
   times.fill(0);levels.fill(0);bins.clear();base=performance.now()
   input=ghost=output=ack=hover=focus=null
   clips=[];ids=[0,0];previous=''
   label('bcCount','0');label('cutCount','0')
   label('chunkId','语音片段');label('chunkText','每格 0.5 秒，点按查看详情')
   $('inspect').title=''
 }
 function range(n){
   seconds=n;hover=focus=null
   $('shortRange').setAttribute('aria-pressed',String(n===12))
   $('longRange').setAttribute('aria-pressed',String(n===30))
   const cells=$("ruler").children
   for(let i=0;i<3;i++)cells[i].textContent='−'+(n-i*n/3)+'s'
   previous=''
 }
 const color=c=>c.kind==='backchannel'?palette[2]:c.kind==='interrupt'?palette[3]:palette[c.lane]
 const span=()=>seconds*1000
 function visible(t){
   return clips.filter(c=>c.end>t-span()).concat(ghost?[ghost]:[])
 }
 function inspect(row,t){
   const a=$('chunkId'),b=$('chunkText')
   if(!row){
     label('chunkId','语音片段');label('chunkText','每格 0.5 秒，点按查看详情')
     a.style.color='';$('inspect').title='';return
   }
   const duration=row.samples?row.samples/22050:(row.end-row.start)/1000
   const paused=row===input||row===ghost
   if(row.kind==='chunk'){
     label('chunkId',row.id+' · 0.5s')
     const what=row.mic&&row.out?'麦克风与 Holt':row.mic?'麦克风采集':'Holt 播放'
     label('chunkText',what+' · '+(Math.max(0,t-row.start)/1000).toFixed(1)+' 秒前')
     a.style.color=palette[0];$('inspect').title=what;return
   }
   const type=paused?'说话中':kinds[row.kind]
   const detail=row.text||(row.kind==='cue'?'暂停回应':row.lane?'第 '+(row.unit+1)+' 句'+(row===output?'':' · 未播完'):
     paused?'正在听你说':'等待识别结果')
   const key=row.id+' · '+type+' '+duration.toFixed(1)+'s'
   a.style.color=color(row)
   label('chunkId',key);label('chunkText',row.kind==='unknown'?'没有收到清晰语音':detail)
   $('inspect').title=key+'　'+b.textContent
 }
 const interaction=c=>c.kind==='backchannel'||c.kind==='interrupt'
 function rows(lane,t,list){
   if(lane===0)return Array.from(bins.values()).filter(b=>b.start+500>t-span())
   if(lane===3)return list.filter(interaction)
   return list.filter(c=>c.lane===lane-1)
 }
 function paint(lane,t,list,chosen){
   const c=plots[lane],p=pens[lane],w=c.clientWidth,h=c.clientHeight
   if(!w||!h)return
   const ratio=Math.min(window.devicePixelRatio||1,2)
   const width=Math.round(w*ratio),height=Math.round(h*ratio)
   if(c.width!==width||c.height!==height){c.width=width;c.height=height}
   p.setTransform(ratio,0,0,ratio,0,0);p.clearRect(0,0,w,h)
   const middle=h*.5,ink=palette[0],x=at=>w-(t-at)*w/span()
   function line(a,b,y,z,col,alpha=.25,size=1){
     p.globalAlpha=alpha;p.strokeStyle=col;p.lineWidth=size
     p.beginPath();p.moveTo(a,b);p.lineTo(y,z);p.stroke()
   }
   function pill(a,b,height,col,alpha,rounded=height/2,y=middle){
     const len=Math.max(1,b-a)
     p.fillStyle=col;p.globalAlpha=alpha;p.beginPath()
     p.roundRect(a,y-height*.5,len,height,Math.min(rounded,len*.5))
     p.fill()
   }
   line(0,middle,w,middle,ink,.23)
   const segments=rows(lane,t,list)
   if(lane===0){
     for(const b of segments){
       const a=x(b.start),end=x(Math.min(t,b.start+500))
       pill(a,end-Math.min(2,100*w/span()),Math.min(17,h*.58),ink,b===chosen ? .97 : .45,3)
     }
   }else if(lane===1){
     // Draw only measured mic energy. ASR verdicts never push the trace to the right.
     for(const seg of segments)pill(x(seg.start),x(seg.end),h*.86,color(seg),seg===chosen ? .22 : .09,4)
     p.strokeStyle=ink;p.globalAlpha=.98;p.lineWidth=1.7;p.lineJoin='round'
     p.beginPath()
     let high=0,lastX=-10,sign=1
     for(let n=Math.max(1,frameNo-Math.ceil(span()/20)-40);n<=frameNo;n++){
       const k=n%times.length,at=times[k]
       if(!at||at<t-span())continue
       const a=x(at)
       if(a-lastX>Math.max(7,w*120/span()))p.moveTo(a,middle)
       high=Math.max(high,levels[k])
       if(a-lastX<2.1)continue
       const size=Math.min(1,Math.log1p(Math.max(0,high-.003)*70)/2.2)
       if(size>.015){sign=-sign;p.lineTo(a,middle+sign*h*.43*size)}
       else p.moveTo(a,middle)
       high=0;lastX=a
     }
     p.stroke()
   }else if(lane===2){
     for(const seg of segments){
       const a=x(seg.start),b=x(seg.end),hh=Math.min(15,h*.55)
       pill(a,Math.max(a+2,b-2),hh,palette[1],seg===chosen ? 1 : seg.kind==='cue' ? .48 : .86)
       const left=Math.max(a,0),len=b-left
       if(len>=31&&hh>=12){
         p.font='600 10px system-ui';p.textAlign='center';p.textBaseline='middle'
         p.globalAlpha=.96;p.fillStyle=palette[4]
         if(p.measureText(seg.id).width<len-8)p.fillText(seg.id,(left+b-2)*.5,middle+.5)
       }
     }
   }
   const events=list.filter(interaction)
   for(const [index,seg] of events.entries()){
     const a=x(seg.start),b=x(seg.end),col=color(seg)
     if(lane===0)continue
     p.setLineDash([2.7,2.5])
     line(a,lane===1?middle:0,a,lane===3?middle:h,col,.92,1.4)
     p.setLineDash([])
     if(lane===1){
       line(a-3,middle+1,a,middle-3,col,1,1.6)
       line(a,middle-3,a+3,middle+1,col,1,1.6)
     }
     if(lane===3){
       const hh=Math.min(17,h*.6)
       pill(a-2,Math.max(a+5,b),hh,col,seg===chosen?1:.92)
       const code=seg.kind==='backchannel'?'BC':'INT',left=Math.max(a-2,0)
       p.font='bold 10px system-ui';p.textBaseline='middle';p.textAlign='center'
       const width=Math.max(20,p.measureText(code).width+7)
       if(hh>12&&b-left>=width){
         p.fillStyle=palette[4];p.globalAlpha=1;p.fillText(code,(left+b)/2,middle+.5)
       }else{
         // A short acknowledgement may occupy only a few pixels. Keep its
         // true width and put the abbreviation in nearby empty space.
         const prev=index?x(events[index-1].end)+6:0
         const next=index+1<events.length?x(events[index+1].start)-3:w
         const right=Math.max(a+5,b)+1
         const start=left-2-width>=prev?left-2-width:right+width<=next?right:null
         if(start!==null){
           pill(start,start+width,12,palette[5],1,2)
           p.fillStyle=col;p.fillText(code,start+width/2,middle+.5)
         }
       }
     }
   }
   if(chosen&&!interaction(chosen)){
     p.setLineDash([3,3])
     line(x(chosen.start),0,x(chosen.start),h,ink,.65)
     p.setLineDash([])
   }
   p.globalAlpha=1
 }
 function draw(){
   const t=performance.now(),life=t-30000
   clips=clips.filter(c=>c===input||c===output||c===ack||c.end>=life)
   for(const [i,b] of bins)if(b.start+500<life)bins.delete(i)
   if(ghost&&t-ghost.end>420)ghost=null
   if(hover&&hover.end<t-span())hover=null
   if(focus&&focus.end<t-span())focus=null
   const list=visible(t),events=list.filter(interaction)
   const live=!!stream&&t-lastVoice<240
   const speaking=!!ack||!!output&&t-output.end<180
   const empty=!list.length&&!bins.size
   if(previous==='idle'&&empty&&!dirty)return
   dirty=false;previous=empty?'idle':'drawing'
   $('userLane').classList.toggle('live',live)
   $('holtLane').classList.toggle('live',speaking)
   label('bcCount',String(events.filter(c=>c.kind==='backchannel').length))
   label('cutCount',String(events.filter(c=>c.kind==='interrupt').length))
   const chosen=hover||focus
   const latest=events[events.length-1]
   inspect(chosen||(latest&&t-latest.end<3800?latest:list[list.length-1]),t)
   for(let k=0;k<4;k++)paint(k,t,list,chosen)
 }
 function theme(){
   const style=getComputedStyle(document.documentElement)
   palette=['--mic-track','--voice-track','--bc','--cut','--on-block','--mint'].map(k=>style.getPropertyValue(k).trim())
   dirty=true
 }
 function loop(){
   requestAnimationFrame(loop)
   const t=performance.now()
   if(document.hidden||t-stamp<(reduced?.matches?220:40))return
   stamp=t;draw()
 }
 $('shortRange').onclick=()=>range(12)
 $('longRange').onclick=()=>range(30)
 if(typeof requestAnimationFrame==='function'&&pens.every(Boolean)){
   theme()
   window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change',theme)
   const resize=new ResizeObserver(()=>{dirty=true})
   plots.forEach((c,lane)=>{
     resize.observe(c)
     const hit=e=>{
       const box=c.getBoundingClientRect(),t=performance.now()
       const at=t-span()*(1-(e.clientX-box.left)/box.width),slop=4*span()/box.width
       const rs=rows(lane,t,visible(t))
       return rs.reverse().find(s=>at>=s.start-slop&&at<=(lane===0?s.start+500:s.end)+slop)||null
     }
     c.onpointermove=e=>{if(e.pointerType==='mouse'&&!focus){hover=hit(e);dirty=true}}
     c.onpointerleave=c.onpointercancel=()=>{hover=null;dirty=true}
     c.onclick=e=>{
       const row=hit(e)
       focus=focus===row?null:row;hover=null;dirty=true
     }
     c.onkeydown=e=>{
       if(e.key==='Escape'){focus=hover=null;dirty=true;return}
       if(!['ArrowRight','ArrowLeft'].includes(e.key))return
       e.preventDefault()
       const t=performance.now(),rs=rows(lane,t,visible(t)),index=rs.indexOf(focus)
       hover=null;dirty=true
       const next=index<0?rs.length-1:index+(e.key==='ArrowRight'?1:-1)
       focus=rs[Math.min(rs.length-1,Math.max(0,next))]||null
     }
     c.onblur=()=>{hover=focus=null;dirty=true}
   })
   loop()
 }
 return {frame,vad,verdict,unresolved,stopInput,dismiss,breakOutput,played,completed,cue,cueTick,endCue,clear}
}
const tracks=createTracks()
connect()
