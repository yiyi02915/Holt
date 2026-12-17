"""Conservative time subtraction for spoken departure questions."""
import re
DIGITS="零一二三四五六七八九"
N=r'[0-9零一二两三四五六七八九十]{1,3}'
def parse(s):
    s=s.replace('两','二')
    if not s:return 0
    if s.isdecimal():return int(s)
    if '十' in s:
        a,b=s.split('十')
        return (DIGITS.index(a) if a else 1)*10+(DIGITS.index(b) if b else 0)
    return int(''.join(str(DIGITS.index(x)) for x in s))

def say(n):
    if n<10:return DIGITS[n]
    if n>=100 and n<1000:
        return DIGITS[n//100]+'百'+(('零' if n%100<10 else '')+('一' if 10<=n%100<20 else '')+say(n%100) if n%100 else '')
    if n<100:return (DIGITS[n//10] if n>=20 else '')+'十'+(DIGITS[n%10] if n%10 else '')
    return str(n)

def time_of(minutes):
    h,m=divmod(minutes%1440,60)
    return ('前一天' if minutes<0 else '')+say(h)+'点'+(('零' if m<10 else '')+say(m)+'分' if m else '整')

def departure(text):
    if not re.search(r'几点(?:钟)?(?:得|要|钟|就|该|能|可以|应该|从家|左右)*(?:出发|走|出门|动身)',text):return
    clock=re.findall(fr'(凌晨|早上|上午|下午|晚上|中午)?({N})(?:点(半|{N}分?)?|[:：]([0-5]\d))',text)
    lead=re.findall(fr'提前({N})(小时|个小时|分钟)',text)
    trip=re.findall(fr'(?:路上|路程|车程|坐车|开车|打车|到机场|到车站|到火车站|通勤)(?:大概|大约|需要|得|要|花|约|是|用|耗时|有|一共)*({N})(分钟|小时|个小时)',text)
    if len(clock)!=1 or len(lead)!=1 or len(trip)!=1:return
    if re.search(r'小时(?:半|[一二三四五六七八九十\d])|半个?小时|一刻|三刻|点一[刻钟]|点钟过',text):return
    part,h,m,d=clock[0]
    try:
        h=parse(h)
        m=30 if m=='半' else parse(d or m.rstrip('分'))
        travel=parse(trip[0][0])*(60 if '小时' in trip[0][1] else 1)
        early=parse(lead[0][0])*(60 if '小时' in lead[0][1] else 1)
    except ValueError:return
    if not 0<=h<24 or not 0<=m<60 or min(early,travel)<=0 or early+travel>=1440:return
    if part in ('下午','晚上','中午') and 1<=h<12:h+=12
    if part=='凌晨' and h==12:h=0
    due=60*h+m
    arrive=due-early
    leave=arrive-travel
    delta=say(early//60)+'小时' if early%60==0 else say(early)+'分钟'
    return (f'最晚要在{time_of(leave)}出发。'
            f'从{time_of(due)}往前推{delta}，你得在{time_of(arrive)}到。'
            f'再减掉路上的{say(travel)}分钟，刚好就是这个时间。'
            f'想多留十分钟余量的话，就在{time_of(leave-10)}走。')
