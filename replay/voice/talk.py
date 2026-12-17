"""Holt. Natural voice conversation, grounded in acknowledged playback only."""
import asyncio
from .hearing import Listener
from .rpc import call
from .departure import departure
import re
from collections import deque
from dataclasses import dataclass
from .engine import Session, Phase, now
from .rpc import one, synth, encode

@dataclass(frozen=True)
class Sentence:
    text: str
    card: str = ''

def key(text):
    return re.sub(r"[\W_]+","",text.lower())

def intent(text):
    s=key(text)
    if re.fullmatch(r'(?:你|还|记得|刚才|刚刚|方才|现在|已经|我们|咱们|之前|上次|请问|那)*(?:数|念|报)(?:字)?到(?:哪里|哪儿|哪|几|多少|第几个|什么数字)(?:了|吗|啦|呀|呢|啊|来着|还记得吗|你还记得吗)*',s):
        return 'count_recall'
    s=re.sub(r'(?<=什么)(?:你)?还记得吗$','',s)
    if re.fullmatch(r'(?:请|帮我|把|你|彻底)*(?:清空|清除|忘掉|删除|重置)(?:之前的|所有|全部|当前|这次|刚才的)*(?:记忆|对话|聊天记录|上下文)(?:吧|了)?',s):
        return 'cancel'
    if re.fullmatch(r'(?:嗯|啊|那个|好|行|好的|好了|麻烦|请|你|先|给我|可以|稍微|现在|暂时|立刻|马上|我说)*(?:停|停下|停止|暂停|打住|等等|等|等一等|等一下|稍等|别说|别讲|不要说|不用说|不用再说|别再说|停一停|闭嘴|等会|停一会|停停|安静|先听我说|听我说|让我说完|我还没说完|不要打断我|stop|pause|wait|stoptalking)(?:一下|一会儿|一会|先|讲解|播放|说话|话|回答|播报|说|下来|吧|了|啊|好吗|可以吗|别说了|等一下|停|听我说|让我说完|我还没说完)*',s) or s in ('算了','算了不用再说了','算了不用再说','就这样吧','先别回答','不用继续了','取消任务','结束','结束对话'):
        return 'pause'
    if re.fullmatch(r'(?:好|好了|请|你|那|麻烦|从刚才|可以|再|现在|嗯|刚才的|接着|刚才|接上|接着刚才的|说完了|我说完了)*(?:继续|接着|往下|恢复)(?:说|讲|聊|刚才|刚刚|的|话|内容|播放|往下|下去|上次的|一下|之前|故事|没说完|吧|啊|了|好吗|继续|接着|那个|部分|完成)*',s) or s in ('resume','continue','接着说完','把刚才的说完','可以说了','你说吧','你接着刚才说'):
        return 'resume'
    if re.fullmatch(r'(?:你|我们|咱们|刚才|刚刚|前面|请问|那|上次|之前|刚|所以)*(?:讲到哪|说到哪|聊到哪|说的是什么|讲了什么|说了什么|说了啥|说什么|上句是什么|上一句是什么|最后一句是什么|说到什么地方|在说什么|说啥|最后说了什么|讲到什么地方|再说一遍|重复一下|重复一遍)(?:刚才|刚刚|儿|里|来着|了|啊|吗|呀|呢|吧|上一句)*',s):
        return 'recall'
    if re.fullmatch(r'(?:我刚刚|我刚才|我之前|刚才我|刚刚我)(?:说|问)(?:的|了)?(?:是)?(?:什么|啥)(?:呀|来着|啊|呢|问题)*',s):
        return 'recall_user'
    return 'chat'

def confirm_pause(text):
    # Respect explicit requests for quiet, including "let me finish".
    return intent(text)=='pause' and not re.search(
        '闭嘴|别说|别讲|不要说|不用说|不用再说|别再说|别回答|让我说|听我说|没说完|不要打断|stoptalking|安静',key(text))

def sentences(text):
    text=re.sub(r'[*#_<>\x60•]+','',text).strip()
    text=re.sub(r'([。！？!?])[”」』’]+',r'\1',text)
    text=re.sub(r'(?<=\D)\.(?=\s|$)','。',text)
    chunks=re.findall(r'[^。！？!?\n；;]+[。！？!?；;]?',text)
    if len(chunks)>1 and chunks[-1][-1:] not in '。！？!?；;':
        chunks.pop()
    return [Sentence(t.strip()) for t in chunks if t.strip()] or [Sentence("刚才没听清，请再说一次。")]

SYSTEM=(
    '你叫 Holt（霍尔特），在和对方进行一对一的中文语音聊天。用中文回答，像一个有见识、会倾听的朋友。'
    '直接接住对方刚才的话，第一句简短切题，接着给出具体的细节、理由或例子。回应情绪时先理解感受。'
    '不要每次都用反问结尾。不要列清单、用标题、表情符号、舞台动作或角色前缀。只输出要说出口的话。'
    '准确区分你和对方的经历、说过的话和数量。先核对推算再说结果。只把历史里你说过的完整句子视为对方已听过。'
    '没有实时联网、摄像头感知或设备控制能力。不了解的事要坦白，不虚构新闻、天气或亲身经历。'
    '数字和时间尽量用适合朗读的中文表达。计算以结果开头，按步骤说清每个数字，区分最晚时刻和额外预留。'
    '不评价题目难度，不主动换话题，不说能替人上网查询。不要凭个人偏好推断健康影响，也不要替人猜测原因。'
    '对方分享自己的事时，挑一个细节展开，不逐句夸赞或复述。涉及地点、事实或他人想法时不要编造细节或保证结果。')
STYLE=('用四个简洁的口语短句回答，必要时可有第五句。每句十到十八字，合计约六十字。'
       '一句只讲一件事，用句号、问号或感叹号结尾。避免书面腔、套话、空泛的鼓励、升华与客套收尾。')
NUMBERS='一二三四五六七八九十'
COUNT=re.compile(r'(?:能不能|麻烦|请|帮我|你|给我|来|现在|先|慢慢|一个一个|数|一下)*(?:从)?(?:一|1)(?:开始)?(?:数|念|报|一直|到|一下)*(?:到|至)(?:十|10)(?:吧|吗|好吗|啊|呀|可以吗|给我听)*')
BRIEF=re.compile(r'简短|简单回答|直接告诉我|简洁|简明|只[用说回给答讲]|只要结果|别解释|不用解释|不要解释|几个字|[一二三四五六七八九十两\d]+句|翻译成|怎么读|怎么念|只报|原样|重复我')
def messages(history,text,brief=False):
    system=SYSTEM+('请严格按这次要求的篇幅和格式回答。' if brief else STYLE)
    # https://admissions.cuhk.edu.cn/node/909
    if re.search(r'香港中文大学[（(]?深圳|港中大[（(]?深圳|港中深|cuhk[- ]?sz',text,re.I):
        system+='可核实信息：香港中文大学（深圳）位于深圳市龙岗区，毗邻大运公园。不要捏造其他细节。'
    items=[dict(role='system',content=system)]
    for who,body in list(history)[-20:]:
        role='assistant' if who=='Holt' else 'user'
        if role==items[-1]['role']:items[-1]['content']+=body
        else:items.append(dict(role=role,content=body))
    if len(items)>1 and items[1]['role']=='assistant':items.pop(1)
    while len(items)>2 and sum(len(item['content']) for item in items)>2400:
        items.pop(1)
        if items[1]['role']=='assistant':items.pop(1)
    items.append(dict(role='user',content=text[:260]))
    return items

async def respond(history,text):
    brief=bool(BRIEF.search(text))
    dialog=messages(history,text,brief)
    tokens=0
    best=[]
    for attempt in range(2):
        reply=await one('llm27',messages=dialog,seed=41+attempt)
        tokens+=reply.get('tokens',0)
        answer=re.sub(r'^(?:Holt|霍尔特)[：:]','',reply['text'].strip())
        rows=sentences(answer) if answer else []
        if brief and rows:return rows,tokens
        if len(rows)>len(best):best=rows[:5]
        if len(best)>=4:break
        dialog[0]['content']+='\n刚才的回复过短，请换个说法。写四句，每句都有独立信息，逐句用句号结尾。'
    if not best:raise RuntimeError('empty reply')
    if len(best)<4:
        # Keep the answer if regeneration was still terse. Ask for new details only.
        prefix=''.join(x.text for x in best)
        extra=dialog+[dict(role='assistant',content=prefix),dict(role='user',
            content='顺着你刚说的话，再补充三个简短、具体的细节或例子。不要重复，不要开场白，每句用句号结尾。')]
        more=await one('llm27',messages=extra,seed=47,limit=144)
        tokens+=more.get('tokens',0)
        if more['text'].strip():
            for line in sentences(more['text']):
                if not any(key(line.text)==key(x.text) for x in best):best.append(line)
                if len(best)>=4:break
    return best,tokens

class LiveRows(list):
    """Playback may start with a stable sentence while the rest is generated."""
    def __init__(self):
        super().__init__()
        self.changed=asyncio.Event()

    def cancel(self):
        if not self.tail.done():self.tail.cancel()

async def streamed(history,text):
    brief=bool(BRIEF.search(text))
    dialog=messages(history,text,brief)
    rows=LiveRows()
    first=asyncio.Event()
    tokens=0

    async def collect():
        nonlocal tokens
        try:
            async for item in call('llm27',messages=dialog,stream=True,seed=41):
                tokens=item['tokens']
                answer=re.sub(r'^(?:Holt|霍尔特)[：:]','',item['text'].strip())
                if not answer:continue
                ready=sentences(answer)
                if not item['done']:
                    ready=[s for s in ready if s.text.endswith(tuple('。！？!?；;'))]
                if not brief:ready=ready[:5]
                # An already spoken prefix is immutable.
                if len(ready)>len(rows):
                    rows.extend(ready[len(rows):])
                    first.set()
                    rows.changed.set()
            if not rows:raise RuntimeError('empty reply')
            if not brief and len(rows)<4:
                extra=dialog+[dict(role='assistant',content=''.join(r.text for r in rows)),
                              dict(role='user',content='再补充三个简短、具体的细节或例子，不重复，不要开场白。')]
                reply=await one('llm27',messages=extra,seed=47,limit=140)
                if reply['text'].strip():
                    for s in sentences(reply['text']):
                        if not any(key(s.text)==key(x.text) for x in rows):rows.append(s)
                        if len(rows)>=4:break
        finally:
            first.set()
            rows.changed.set()

    rows.tail=asyncio.create_task(collect())
    rows.tail.add_done_callback(lambda j:None if j.cancelled() else j.exception())
    try:
        await first.wait()
        if not rows:await rows.tail
    except BaseException:
        rows.cancel()
        raise
    return rows,tokens

class Conversation:
    def __init__(self,streaming=False):
        self.streaming=streaming
        self.history=deque(maxlen=20)
        self.stack=deque(maxlen=5)
        self.rows=[]
        self.origin=self.last=self.last_user=self.deferred=''
        self.advanced=self.cursor=0
        self.repeat=False
        self.number=None
        self.restored=''

    def discard_tasks(self):
        for rows in [self.rows]+[e[1] for e in self.stack]:
            if isinstance(rows,LiveRows):rows.cancel()

    def clear(self):
        self.discard_tasks()
        self.__init__(self.streaming)

    def advance(self,n):
        if self.repeat or n<=self.advanced:return
        for row in self.rows[self.advanced:n]:
            self.last=row.text
            if row.card=='number':self.number=key(row.text)
            self.cursor+=1
            self.history.append(('Holt',row.text))
        self.advanced=n

    def interrupted(self):
        if self.repeat:return
        if self.advanced<len(self.rows) or (isinstance(self.rows,LiveRows) and not self.rows.tail.done()):
            if len(self.stack)==self.stack.maxlen and isinstance(self.stack[0][1],LiveRows):
                self.stack[0][1].cancel()
            self.stack.append((self.origin,self.rows,self.last if self.advanced else self.restored,self.advanced))
        self.rows=[]
        self.advanced=0

    def checkpoint(self):
        if self.deferred:return self.deferred,''
        if self.stack:return self.stack[-1][0],self.stack[-1][2]
        return '',self.last

    async def plan(self,action,text):
        self.advanced=0
        self.restored=''
        self.repeat=action in ('recall','recall_user','count_recall')
        self.rows=[]
        if self.repeat:
            topic,said=self.checkpoint()
            if action=='count_recall':
                if self.number is None:msg='这次对话里我还没有开始报数。'
                elif not self.number:msg='第一个数还没完整说完。'
                else:msg='刚才数到了'+self.number+'。'
            elif action=='recall_user':
                msg=('你刚才说，'+self.last_user) if self.last_user else '我还没有听到上一句。'
            elif said:
                msg=said
            elif topic:
                msg='刚才你说，'+topic[:50]+'。我的第一句话还没说完。'
            else:
                msg='我还没有说完第一句话。'
            self.rows=[Sentence(msg.replace('。。','。'))]
            return self.rows,0
        if action=='resume' and not self.deferred and self.stack:
            origin,rows,said,offset=self.stack[-1]
            if isinstance(rows,LiveRows):await asyncio.shield(rows.tail)
            self.stack.pop()
            self.origin,self.rows,self.restored=origin,rows[offset:],said
            if self.rows:return self.rows,0
        if action=='resume' and self.deferred:
            text=self.deferred
        elif action=='resume':
            if not self.history:
                self.repeat=True
                self.rows=[Sentence('还没有被打断的内容，你想聊点什么？')]
                return self.rows,0
            text='顺着刚才的话题自然地继续往下说，不要重复。'
        else:
            self.last_user=text
        self.origin=self.deferred=text
        s=key(text)
        tokens=0
        if schedule:=departure(text):
            self.rows=sentences(schedule)[:1 if BRIEF.search(text) else 4]
        elif COUNT.fullmatch(s):
            self.number=''
            self.rows=[Sentence(n+'。','number') for n in NUMBERS]
        elif re.search(r'天气|下雨|气温|几度|晴天|降雨',s) and not re.search(r'为什么|原理|英文|翻译|故事|假如|假设|如果|诗|通常|一般|我说|刚才我|天气好时|天气不好时|适合|音乐',s) and re.search(r'今|明天|后天|现在|这周|这两天|最近|怎么样|如何|预报|查|会不会|多少|几度',s) and not BRIEF.search(text):
            self.rows=sentences('我现在查不到实时天气。要是准备出门，可以先看一下当地的逐小时预报。除了气温，也留意一下降雨概率。你把预报里的数字念给我，我可以帮你想想怎么穿。')
        elif re.fullmatch(r'(?:你好|嗨|请问|那|你是谁|你叫什么名字|你叫什么|你是干什么的|你能做什么|可以|你|能不能|能|介绍一下自己|自我介绍一下|作个自我介绍|介绍一下你自己|吗|呀|啊|呢|吧|好不好)+',s) and re.search(r'介绍|谁|叫什么|干什么|能做什么',s):
            self.rows=sentences('我是霍尔特，你的语音助手。平时可以陪你聊聊生活里的事。遇到拿不定主意的事，我们也可以一起琢磨。想插话的时候，直接开口就行。')
        elif re.fullmatch(r'(?:嗯|哎|喂|你好|我|还是|怎么|好像|现在)*(?:听不到|听不见)(?:你|你的|你说的|你说话的)?(?:声音|说话|说什么|啊|呀|呢|了)*',s):
            self.rows=sentences('我收到了你说的话。听不到我的声音的话，先看一下浏览器标签页有没有静音。再确认声音是不是从耳机或者其他设备播放了。你也可以先看这里的文字，咱们接着聊。')
        else:
            self.rows,tokens=await (streamed if self.streaming else respond)(self.history,text)
        self.history.append(('用户',text))
        self.deferred=''
        return self.rows,tokens

class TalkSession(Listener,Session):
    asr_context=''
    async def audio_output(self,text,seed,cache):
        async for p in synth(text,voice='中文男',seed=seed):
            yield p,False
    def __init__(self,*args,streaming=False,**kwargs):
        super().__init__(*args,**kwargs)
        self.coach=Conversation(streaming)
        self.cache=False
        self.setup_listener()

    async def decode(self,pcm):
        primary=await super().decode(pcm)
        text=primary['text']
        # Only a paused answer can justify disambiguating a short control phrase.
        # Preserve a user's statement about money or a place as ordinary chat.
        if self.coach.stack or self.coach.deferred or self.awaiting_resume:
            s=key(text)
            if intent(text)=='chat' and re.fullmatch(
                 r'(?:你|咱们|我们)?(?:刚刚|刚才|方才|之前)(?:说|聊|讲)(?:过|到|到过)(?:哪里|哪儿|哪|什么地方)(?:了|来着|啊|呀|呢|啦)*',s):
                primary['original']=text
                primary['text']='刚才说到哪里了？'
            elif intent(text)=='chat' and len(s)<=4 and len(pcm)<48500:
                money=bool(re.search(r'存钱|工资|存款|理财|积蓄|储蓄|薪水|收入',str(self.coach.checkpoint())))
                if not money:
                    alt=await one('asr',audio=encode(pcm),language='Chinese',context='这是中文语音对话。对方可能继续聊天，也可能要求暂停、回忆上一句或继续往下说。请如实转写原话。')
                    primary['compute_ms']+=alt['compute_ms']
                    if intent(alt['text']) in {'resume','recall'}:
                        primary['original']=text
                        primary['text']=alt['text']
        # A short overlapping utterance may be a command. Only permit a safe
        # pause from a contextual second pass. Never turn it into a new topic.
        if (self.a.phase==Phase.HOLD and len(pcm)<38000 and len(key(text))<=6
                and intent(text)=='chat' and not re.search('慢|快|谁|你好|怎么|什么|多少',text)):
            other=await one('asr',audio=encode(pcm),language='Chinese',
                            context='普通话自然对话，停一下，等一下，继续。')
            if intent(other['text'])=='pause':
                primary['text']=other['text']
                primary['compute_ms']+=other['compute_ms']
        return primary

    def end_task(self,remember):
        if not remember:self.coach.clear()

    def memory(self):
        c=self.coach
        topic,said=c.checkpoint()
        return dict(deck=None,completed=c.cursor,last=said or None,paused=self.awaiting_resume,
                    has_reply=bool(topic),topic=topic[:90],conversation=True)

    async def answer(self,text,met=None):
        self.forget_preview()
        if (met or {}).get('input')=='audio' and re.fullmatch(r'[嗯呃唔咳]+',key(text)):
            if self.a.phase==Phase.HOLD:await self.cut()
            self.awaiting_resume=bool(self.coach.stack or self.coach.deferred)
            await self.event('clarify',message='我在听。',**self.memory())
            return
        if not text.strip():
            if self.a.phase==Phase.HOLD:await self.cut()
            self.awaiting_resume=True
            await self.event('clarify',message='没听清，已停下。你可以继续说。',**self.memory())
            return
        met=met or dict(origin=now(),input='text')
        if self.active() and self.a.phase!=Phase.HOLD:
            if self.mode=='A':
                await self.event('ignored')
                return
            await self.onset(self.a.turn,self.a.ack)
        await self.event('final',text=text)
        start=now()
        action=intent(text)
        if self.a.phase==Phase.HOLD:
            await self.cut(self.mode=='C0')
        if action in ('cancel','pause'):
            if action=='cancel':self.coach.clear()
            self.awaiting_resume=action=='pause'
            rows,tokens=[],0
        else:
            self.awaiting_resume=False
            rows,tokens=await self.coach.plan(action,text)
        met.update(llm_ms=round(now()-start,2),llm_tokens=tokens,intent=action)
        await self.event('action',action=action,confirm=action=='pause' and confirm_pause(text),metrics={k:v for k,v in met.items() if k!='origin'},**self.memory())
        if not rows:return
        t=self.a.begin(self.coach.origin or text)
        loading=isinstance(rows,LiveRows) and not rows.tail.done()
        durations=[round(max(.65,self.a.estimate_seconds(r.text)),3) for r in rows]
        if loading:durations.extend([2.8]*max(0,4-len(rows)))
        await self.event('start',user=text,durations=durations,loading=loading,**self.memory())
        self.task=asyncio.create_task(self.speak(t,rows,met))
        self.task.add_done_callback(lambda j:None if j.cancelled() else j.exception())
