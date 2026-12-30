"""斬殺線試算：對手本體剩多少血時，這一下剛好有一半機率殺得掉。python experiments/kill_line.py [模版] [次數=400]
用 24 場分配測試的每下傷害（錄影量到的，換算到攻擊 +100%）當模版，把英雄普攻換成單體技能再模擬。
假設（未實測）：技能每下傷害＝普攻 × 技能倍率；無飛行技能每段在活著的兵裡隨機挑一隻，兵全死才打本體。
本體的血設成無限大，統計總共吃多少傷害；這個總數的中位數就是斬殺線（八成把握＝第 20 百分位）。"""
import sys,os,random
from concurrent.futures import ProcessPoolExecutor
H=os.path.dirname(os.path.abspath(__file__)); sys.path[:0]=[H]
import predict as P
from combat_sim import sim,spell
# 名稱：(隔2格, 左隊, 右隊, 左血量, 右血量, 左四數 +100%, 右四數)；左四數由同組兩三場內插到 +100%
G={'帕恩＋重裝步兵→黎加＋精銳步兵':(0,'帕恩/重裝步兵','黎加/精銳步兵','英雄',(13831,13130),(17501,10380),(603,608,351,356),(230,230,216,216)),
'帕恩＋重裝騎兵→黎加＋重裝步兵':(0,'帕恩/重裝騎兵','黎加/重裝步兵','突擊騎士',(13058,12280),(17501,14270),(530,447,554,409),(208,208,279,279)),
'霧香＋獨翼之矢→蘭迪烏斯＋近衛槍兵':(1,'霧香/獨翼之矢','蘭迪烏斯/近衛槍兵','龍翼弓奏者',(14733,12210),(17758,13060),(482,486,487,491),(488,488,96,96)),
'法娜＋星虹天馬→黎加＋精銳步兵':(0,'法娜/星虹天馬','黎加/精銳步兵','龍騎統帥',(13130,13700),(17501,10380),(467,477,378,386),(115,115,153,153))}
SK={'帕恩':[('英雄烈斬',1.7,1.85),('自由之刃',1.4,1.55)],'霧香':[('壓制射擊',1.25,2.05)],'法娜':[]} # (名稱, 倍率, 首段秒數)，間隔都 0.03 秒
JR={'黎加':'熾天之陽','蘭迪烏斯':'大元帥'}
def one(z):
    g,name,mult,t,seeds=z; r,a,b,job,ha,hb,va,vb=G[g]; v=list(va); v[2]=round(v[2]*mult); v[3]=round(v[3]*mult); w=[]
    T=['/'.join(map(str,[a,*ha,*v]))+f'/職業={job}','/'.join(map(str,[b,*hb,*vb]))+'/職業='+JR[b.split('/')[0]]+('/反擊遠程' if r else '')]
    Q,_=P.build(T,bool(r),w); Q[1]['hhp']=1e9
    if t: Q[0]['hw']=dict(spell(),t=t,gap=.03)
    R=[]
    for s in seeds:
        loss,c=sim(Q[0],Q[1],random.Random(s),ranged=bool(r),T=8); R.append((sum(x[3] for x in loss if (x[1],x[2])==(1,'H')),c.get((0,'hh'),0),c.get((0,'sh'),0),sum(x[3] for x in loss if (x[1],x[2])==(1,'S'))))
    return g,name,mult,v,R
q=lambda v,p:sorted(v)[min(len(v)-1,int(p*len(v)))]
if __name__=='__main__':
    n=next((int(x[3:]) for x in sys.argv[1:] if x.startswith('次數=')),400); pick=[x for x in sys.argv[1:] if not x.startswith(('次數=','--'))]; J=[]
    for g in G:
        if pick and not any(x in g for x in pick): continue
        S=[('普攻',1,0)]+SK[g.split('＋')[0]]
        if '--同倍率' in sys.argv: S=[('普攻（倍率同技能）' if not s[2] and m!=1 else s[0],m,s[2]) for s in S for m in ({s[1]} if s[2] else {x[1] for x in S})]
        J+=[(g,*s,range(n)) for s in S]
    with ProcessPoolExecutor() as ex:
        last=''
        for g,name,m,v,R in ex.map(one,J):
            if g!=last: print(f'\n{g}（我方攻擊 +100%）'); last=g
            D=[x[0] for x in R]; print(f"  {name} ×{m}，每下打兵 {v[2]}、打本體 {v[3]}：斬殺線 {q(D,.5):.0f}（八成把握 {q(D,.2):.0f}，運氣好 {q(D,.8):.0f}）；英雄打本體 {q([x[1] for x in R],.5)} 下、士兵打本體 {q([x[2] for x in R],.5)} 下；全打本體是 {v[3]*20}")
