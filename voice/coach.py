"""Bilingual micro-lessons. Qwen chooses one valid teaching action per utterance."""
import re
from dataclasses import dataclass
from .rpc import one

DECKS={
 'fruit': [('苹果','apple'), ('香蕉','banana'), ('橙子','orange')],
 'animal':[('小猫','cat'),('小狗','dog'),('小鸟','bird')],
 'color':[('红色','red'),('蓝色','blue'),('绿色','green')],
 'travel':[('火车','train'),('飞机','plane'),('公交车','bus')],
 'school':[('书本','book'),('铅笔','pencil'),('书包','bag')],
}
ACTIONS={'A':'fruit','B':'animal','C':'color','D':'travel','E':'school','F':'resume',
         'G':'last','H':'spell','I':'pause','J':'cancel','K':'feedback','L':'restart',
         'M':'free','N':'first','O':'skip'}
PROMPT="""你是中英单词老师。根据学生最新一句话判断意图，只输出一个大写字母。
A 开始或改学水果类。B 动物类。C 颜色类。D 交通工具。E 文具或校园用品。
F 继续原任务或接着说。G 重复刚讲完的词，或问上一个是什么。
H 刚才的词怎么拼写。I 停止说话、先暂停或等一下，保留原任务。J 明确取消或忘掉任务。K 嗯嗯、好的、对等简短回应，不接管话轮。
L 从头再来。M 其他提问。N 第一个词是什么。O 跳过当前一个。
“等等，换成动物吧”选 B；“刚刚完整说完的是什么”选 G；“先等一等”选 I。
学生说「%s」
字母"""
def clean(text):
    return re.sub(r"[\W_]+","",text.lower())

def end_request(text):
    """End this activity without erasing the recoverable context."""
    return bool(re.fullmatch(
        r'(?:(?:算了|好了|行了)(?:你|请)?(?:不用|别|不要)(?:再|继续)?(?:说|讲|读|播|回答|讲解)|'
        r'(?:请|先|就|直接)*(?:结束(?:这次|本次|当前|这个)?(?:任务|讲解|课程|学习|练习|对话)?|到这儿|到这里))'
        r'(?:了|吧|啦|啊)*',clean(text)))

def control(text):
    key=clean(text)
    # Matching the whole phrase protects e.g. “别停止” or “停止是什么意思”.
    if re.fullmatch(r'(?:麻烦|请|你|请你|先|给我|帮我|可以|稍微|现在|暂时|立刻|马上)*(?:停|停下|停止|暂停|打住|等等|等|等一等|等一下|稍等|先别说|别说|别讲|不要说|别再说|停一停|闭嘴|stop|pause|wait|stoptalking)(?:一下|一会儿|一会|先|半天|讲解|播放|说话|回答|播报|说|下来|吧|了|啊|好吗|可以吗)*',key):
        return 'pause'
    if end_request(text):return "cancel"
    if re.fullmatch(r'(?:请|你|帮我|彻底|直接)*(?:取消|清空|忘掉|忘记|清除|删除|重置)(?:这组|本次|刚才的|这个|之前的|当前|所有|学习|全部|当前的)*(?:任务|课程|单词|对话|记忆|练习)?(?:吧|了)?', key) or key in ('cancel','不用了取消吧'):
        return 'cancel'
    if re.fullmatch(r'(?:请|继续|你|麻烦|接着|从刚才|帮我|再|可以)*(?:继续|接着|往下|恢复)(?:说|讲|学习|读|播放|播报|下去|上次的|一下|刚才的|内容|单词|吧|啊|了|好吗)*',key) or key in ('resume','continue'):
        return 'resume'
    return None

async def understand(text):
    result=await one("llm",prompt=PROMPT%text[:250],labels=''.join(ACTIONS))
    a=ACTIONS[result['text']]
    key=clean(text)
    fixed={'cancel':('取消','cancel'),
           'pause':('暂停','停一下','等一下','等等','先等等','pause','wait'),
           'feedback':('嗯','嗯嗯','哦','哦哦','对','好的','对对','mhm','uhhuh','okay'),
           'resume':('继续','接着说','继续讲','接着讲','请继续','resume','continue')}
    for name,values in fixed.items():
        if key in values:a=name
    if re.search(r'(第[一1]个|最开始|第一个词|firstword)',key) and a not in DECKS and a!='spell':
        a='first'
    elif re.fullmatch(r'(?:请|麻烦|你|给我|帮我|再|重复|复述|说|读|念|一下|一遍|告诉我|刚才|刚刚)*'
                      r'上[一1](?:项|个|条|句|词|讲)(?:讲的|读的|说的|是|什么|哪个|哪一|单词|词|个|来着|呢|啊|吗|呀|吧)*', key):
        a='last'
    # No inferred cancellation may destroy the task.
    return control(text) or ('pause' if a=='cancel' else a),result

@dataclass(frozen=True)
class Line:
    text:str
    card:str=''
    def __post_init__(self):
        if not self.text.strip(): raise ValueError("empty line")

def cards(deck):
    return [Line(f"{cn}，{en}。",en) for cn,en in DECKS[deck]]

class Coach:
    def __init__(self):
        self.deck=None
        self.cursor=0
        self.last=None
        self.dialog=[]
        self.pending=[]
        self.open_question=None
        self.deferred_question=None
        self.task=None
        self.base=0
        self.rows=[]
        self.advanced=0

    def clear(self):
        self.__init__()

    def advance(self,n):
        # Only complete, aligned units are eligible to advance a suspended task.
        for line in self.rows[self.advanced:n]:
            if line.card:
                self.last=line.card
                self.cursor+=1
        if self.open_question and n>self.advanced:
            self.dialog.append((self.open_question,''.join(x.text for x in self.rows[self.advanced:n])))
            self.dialog=self.dialog[-5:]
        self.advanced=n

    def interrupted(self):
        if self.open_question:
            self.pending=self.rows[self.advanced:]
        self.open_question=None

    def plan(self,a):
        if a=='cancel':
            self.clear()
            return []
        if a=='pause':
            return []
        if a in DECKS:
            self.clear()
            self.deck=a
            self.task=a
        self.open_question=None
        if a=='resume' and self.pending:
            self.rows,self.pending=self.pending,[]
            self.advanced=0
            self.open_question='继续刚才的问题'
            return self.rows
        if a=='restart' and self.deck:
            self.cursor=0
            self.last=None
        if a=='skip' and self.deck:
            self.cursor=min(3,self.cursor+1)
        self.rows=[]
        self.advanced=0
        self.base=self.cursor
        if not self.deck:
            self.rows=[Line("想学水果、动物，还是颜色？")]
        elif a in ('first','last','spell'):
            idx=0 if a=='first' and self.cursor else self.cursor-1
            if idx<0:
                self.rows=[Line("还没有完整读完一个词。")]
            else:
                cn,en=DECKS[self.deck][idx]
                msg=f"{cn}，{en}。"
                if a=='spell':msg=f"{en}，拼作，"+'，'.join(en.upper())+"。"
                self.rows=[Line(msg)]
        elif self.cursor>=len(DECKS[self.deck]):
            self.rows=[Line("这组三个词都学完了。")]
        else:
            self.rows=cards(self.deck)[self.cursor:]
        return self.rows

    async def ask(self,text):
        context='无' if not self.deck else str(DECKS[self.deck][:self.cursor])
        self.deferred_question=text
        response=await one("llm",prompt="已完成的问答："+str(self.dialog)[-500:]+"。你是青禾，一位亲切的英语老师。已完整读过的单词为"+context+
                     "。用一句简短中文直接回答这个问题，可穿插英文，不要列表或符号，限三十字。问题："+text[:180])
        self.open_question=text
        self.deferred_question=None
        answer=re.sub(r'[*#_<>]','',response['text']).strip()[:80]
        self.advanced=0
        self.rows=[Line(x.strip()) for x in re.split(r'(?<=[。！？])',answer) if x.strip()] or [Line("请换个说法。")]
        return self.rows,response
