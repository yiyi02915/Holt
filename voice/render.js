class PCM extends AudioWorkletProcessor {
  constructor(options) {
    super()
    this.mic=options.processorOptions.mic
    this.clear()
    this.port.onmessage=({data:m})=>{
      if(m.type==="start"){this.clear();this.id=m.turn}
      if(m.turn!==this.id)return
      if(m.type==="stop")this.clear()
      if(m.type==="pcm"){
        const x=new Int16Array(m.data)
        if(x.length){this.q.push(x);this.queued+=x.length}
      }
      if(m.type==="end")this.end=true
      if(m.type==="lead"&&!this.samples)this.lead=m.samples
      if(m.type==="hold"){this.paused=true;this.port.postMessage({type:"frozen",turn:this.id,samples:this.samples})}
      if(m.type==="continue")this.paused=false
    }
  }
  clear(){this.id=0;this.q=[];this.pos=0;this.samples=0;this.last=0;this.power=0;this.paused=false
    this.queued=0;this.end=false;this.priming=true;this.empty=0;this.lead=6615;this.waited=0
  }
  process(inputs,outputs){
    if(this.mic){
      const v=inputs[0][0]
      if(!v)return true
      const out=new Int16Array(v.length)
      let e=0
      for(let i=0;i<v.length;i++){out[i]=Math.round(32767*Math.max(-1,Math.min(1,v[i])));e+=v[i]*v[i]}
      this.port.postMessage({pcm:out.buffer,level:Math.sqrt(e/v.length)},[out.buffer])
      return true
    }
    if(!this.id||this.paused)return true
    const v=outputs[0][0]
    if(!this.queued){
      if(this.samples&&!this.end){
        this.empty+=v.length
        if(!this.priming&&this.empty>=882){
          this.priming=true
          this.port.postMessage({type:'buffering',turn:this.id,samples:this.samples})
        }
      }
      return true
    }
    if(this.priming){
      // Keep a bigger reserve if a short first sentence could run out before
      // the next synthesis. Bound the extra wait and always drain a short tail.
      this.waited+=v.length
      if(this.samples)this.empty+=v.length
      const target=this.samples?13671:(this.waited>30870?6615:this.lead)
      if(!this.end&&this.queued<target)return true
      this.priming=false
      if(this.samples)this.port.postMessage({type:'refilled',turn:this.id,samples:this.samples,wait:this.empty/22.05})
    }
    this.empty=0
    for(let i=0;i<v.length&&this.q.length;i++){
      v[i]=this.q[0][this.pos++]/32768
      this.power+=v[i]*v[i]
      this.samples++;this.queued--
      if(this.pos===this.q[0].length){this.pos=0;this.q.shift()}
    }
    if(this.samples-this.last>=882||!this.q.length){
      const amp=Math.sqrt(this.power/(this.samples-this.last))
      this.last=this.samples;this.power=0
      this.port.postMessage({type:"ack",turn:this.id,samples:this.samples,amp})
    }
    return true
  }
}
registerProcessor("pcm",PCM)
