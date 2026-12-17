from pathlib import Path
import json,hashlib,random
root=Path('data')
def write(name,x):
 (root/name).write_text(json.dumps(x,ensure_ascii=False,indent=2))
# Five natural phrasings. Conditions are rotated over topics, independent of inference.
topics="""雨天散步|雨伞 河边 热茶 回家
公园半日游|公园 草地 风筝 长椅
周六慢跑|热身 跑步 拉伸 补水
书店放松|书店 小说 明信片 结账
周末海边|沙滩 贝壳 日落 夜市
城市漫步|老街 广场 钟楼 河畔
亲子出游|动物园 熊猫 长颈鹿 合影
骑车郊游|头盔 湖边 草坪 骑车
山间徒步|山脚 石阶 山顶 下山
美术馆游览|门票 油画 雕塑 纪念品
周日逛街|花店 面包店 便利店 地铁
乡村短途游|果园 草莓 农场 小溪
周末约会|早茶 电影 甜品 散步
植物园观赏|温室 兰花 竹林 喷泉
夜间游览|灯光 码头 游船 夜景
户外野餐|野餐垫 三明治 水果 垃圾袋
超市采购|牛奶 鸡蛋 吐司 黄油
出差打包|证件 衬衫 充电器 牙刷
煮番茄面|番茄 热油 清水 面条
整理书桌|文件 书本 电线 桌面""".splitlines()
styles=['帮我安排一下{}，依次提到{}。每项说一句短话，一共四句。','关于{}，我想依次听你讲讲{}。分四句话，每句讲一项。','我在计划{}。请按{}这个次序，每项给一句建议，一共四句。','{}怎么安排好？按照{}的顺序说四句，分别提到这四项。','和我说说{}吧。按顺序把{}各说一句，别加开场白。']
commands=[['停一下。','你刚才说到哪里了？','继续往下说。'],['暂停。','你刚才说了什么？','接着说吧。'],['等一下。','你刚刚讲到哪儿了？','继续。'],['停止。','刚才最后一句是什么？','你继续说。'],['你先别说了。','你刚刚说到哪儿了？','好，接着讲。']]
data=[]
for i,line in enumerate(topics):
 title,words=line.split('|')
 for j,style in enumerate(styles):
  ix=i*5+j
  cond=(i+j)%5
  data.append(dict(id=f'{ix:03d}',split='dev' if i<4 else 'main' if i<16 else 'transfer',
    topic=title,anchors=words.split(),prompt=style.format(title,words.replace(' ','、')),commands=commands[j],
    scenario=['uninterrupted','pause','stop','aside','double'][cond],
    target=[None,2,3,2,2][cond],fraction=[0,.28,.57,.73,.46][cond],
    aside='用一句话告诉我，一周有几天？' if cond==3 else '',secondary=cond==4))
write('tasks.json',data)
write('protocol.json',dict(modes={'A':'no barge-in, complete current turn','B':'immediate stop, retain ordinary history and user query only','C0':'retain entire generated response as if already spoken','C':'freeze renderer position and keep interrupted intent','E':'auxiliary duration estimate, 220 ms per character'},
  scoring={'intent':'Requested four anchors occur once in specified order (also score setup separately).','task':'In concatenated original completed sentences and continuation, anchors occur once in specified order. Exclude explicit recall and aside. Aside must contain seven.','pause':'Accept pause/stop and stop before end. No spoken acknowledgement for an explicit quiet request.','recall':'verbatim normalized last complete original sentence','resume':'normalized unplayed suffix in order, without extra or missing clauses','joint':'task and pause and recall and resume; for double, both stops and restarts must be correct','no_interrupt':'no pause, evaluate task completion separately'},
  fixed=dict(llm_seed=41,tts_seed=17,hz=22050,split='4 development + 12 main + 4 unseen transfer topics, 5 phrasings each',realism='paired replay with actual generated PCM and synthetic inputs; separate live loopback timing',timing_conditions_ms=[0,400,1400],replication='one model generation per prompt, two additional deterministic renderer offsets for sensitivity; not independent trials')))
for f in ['tasks.json','protocol.json']:
 print(f,hashlib.sha256((root/f).read_bytes()).hexdigest())
