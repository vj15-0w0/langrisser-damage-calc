"""重算所有錄影場次，列出實測與模擬的損血。單場命中次數用 combat_blind.py。"""
import json,random,sys,itertools,numpy as np
from concurrent.futures import ProcessPoolExecutor
import os
from combat_sim import *
HERE=os.path.dirname(os.path.abspath(__file__))
W=dict(hp=1671,near=CH,far=SH(500),spd=400,ss=39,sh=0,hs=1,hh=0,hw=wave())
YUN=dict(t=2.0,v=None,n=20,gap=[.03]*3+[.25]+[.03]*4+[.25]+[.03]*4+[.25]+[.03]*4)
FLY=tornado()
B={ # 名稱:(左,右,距離2?)
'z1':(dict(hp=1364,near=SL,far=SH(500),spd=400,ss=1744,sh=1396,hs=1637,hh=1288,hw=wave()),W,0),
'z2':(dict(hp=1424,near=SL,far=SH(500),spd=400,ss=588,sh=778,hs=1328,hh=1288,hw=wave()),dict(W,ss=569,hs=225),0),
'z3':(dict(hp=1303,near=SH(500),far=SH(500),spd=400,ss=581,sh=700,hs=450,hh=1288,hw=wave()),dict(hp=1512,near=SL,far=SL,spd=500,flier=1,ss=496,sh=0,hs=1,hh=0,hw=wave()),0),
'z4':(dict(hp=1545,near=SH(700),far=SH(700),spd=400,ss=1151,sh=900,hs=1637,hh=1288,hw=wave()),dict(W,ss=103),0),
'b1':(dict(hp=1370,near=SL,far=SL,spd=500,flier=1,ss=0,sh=0,act=0),dict(hp=1370,near=SH(1500),far=SH(1500),spd=400,ss=259,sh=0),1),
'b2':(dict(hp=1293,near=SH(1000),far=SH(1000),spd=500,ss=163,sh=0,hs=1,hh=0,hw=spell(hit=.8)),dict(hp=1541,near=CH,far=SH(500),spd=500,ss=0,act=0,hs=459,hh=459,hw=wave(cast=.7)),1),
'b5':(dict(hp=1370,alive=[0,1,2,4,5,6,8,9],hps={0:1370,1:1370,2:1370,4:1370,5:1111,6:852,8:1370,9:75},near=SL,far=SL,spd=500,flier=1,ss=435,sh=0,hs=366,hh=0,hw=FLY),dict(hp=1262,near=SH(1500),far=SH(1500),spd=400,ss=104,sh=0,hs=79,hh=0,hw=wave()),0),
}
B['c1']=(dict(hp=1484,near=SL,far=SH(500),spd=400,ss=973,sh=0,hs=351,hh=966,hw=wave(),hhp=15988),dict(hp=1429,near=SL,far=SL,spd=500,flier=1,ss=688,sh=549,hs=632,hh=483,hw=rush(),hhp=13565),0)
B['c2']=(dict(hp=1370,near=SL,far=SL,spd=500,flier=1,ss=171,sh=0,hs=202,hh=0,hw=FLY,hoff=150,hhp=11695),dict(hp=1484,near=CH,far=SH(500),spd=500,ss=742,sh=444,hs=542,hh=288,hw=wave(),hhp=13815),0)
B['c3']=(dict(hp=1293,near=SH(1000),far=SH(1000),spd=500,ss=25,sh=0,hhp=5922),dict(hp=1484,alive=range(9),hps={**{i:1484 for i in range(8)},8:1111},near=CH,far=SH(500),spd=500,ss=808,sh=444,hs=1024,hh=670,hw=wave(),hhp=13815),0)
B['c4']=(dict(hp=1484,alive=[1,3],hps={1:742,3:1484},near=SL,far=SL,spd=400,act=0,ss=0,sh=0,hhp=15988),dict(hp=1221,near=SH(700),far=SH(700),spd=500,ss=356,sh=254,hs=900,hh=693,hw=spell(hit=1.6,gap=.03),hhp=15061),1)
B['c5']=(dict(hp=1192,near=SH(700),far=SH(700),spd=400,air=1,ss=271,sh=0,hs=259,hh=259,hw=spell(hit=2.1),hhp=15515),dict(hp=1484,near=CH,far=SH(500),spd=500,ss=446,sh=300,hs=599,hh=721,hw=wave(),hhp=13815),0)
B['d1']=(dict(hp=1484,near=SL,far=SH(500),spd=400,ss=838,sh=838,hs=938,hh=1060,hw=wave(),hhp=15988),dict(hp=1484,alive=range(8),hps={**{i:1484 for i in range(7)},7:1130},near=CH,far=SH(500),spd=500,act=0,ss=0,sh=0,hs=484,hh=700,hw=wave(),hhp=11015),0)
B['d2']=(dict(hp=1293,near=SH(1000),far=SH(1000),spd=500,ss=583,sh=300,hs=269,hh=74,hw=spell(hit=.8),hhp=5922),dict(hp=1429,alive=range(8),hps={**{i:1429 for i in range(7)},7:847},near=SL,far=SL,spd=500,flier=1,act=0,ss=0,sh=0,hhp=10851),1)
KR=lambda **k: dict(dict(hp=1396,near=SL,far=SH(500),spd=400,ss=961,sh=950,hs=1011,hh=1011,hw=wave(),hhp=15551),**k)
EL=lambda **k: dict(dict(hp=1484,near=CH,far=SH(500),spd=500,act=0,ss=0,sh=0,hs=335,hh=700,hw=wave(),hhp=11015),**k)
B['e1']=(KR(),EL(alive=range(8),hps={**{i:1484 for i in range(7)},7:1130}),0) # 獠牙中策亂不出手
B['e3']=(KR(ss=976,sh=884,hs=674,hh=923),EL(hs=635,hhp=13778,hps={**{i:1484 for i in range(9)},9:1130}),0)
for n in('z1','z2','z3','z4'): B[n][1]['hhp']=17394; B[n][1]['hfly']=1; B[n][0]['hhp']=14971
B['g1']=(KR(sh=923,hh=923),EL(act=1,ss=315,sh=450,hs=499,hh=489,hhp=13815),0)
B['g2']=(dict(hp=1484,near=SL,far=SH(500),spd=400,ss=955,sh=918,hs=831,hh=799,hw=wave(),hhp=15988),dict(hp=1541,near=CH,far=SH(500),spd=500,ss=225,sh=225,hs=250,hh=250,hw=stab(),hhp=12403),0)
B['h1']=(dict(B['g2'][0],ss=0,sh=857,hs=0,hh=945),EL(alive=[],hs=753,hhp=13815),0) # 茜茜遣散艾爾莎的兵
B['i1']=(KR(ss=920,sh=877,hs=944,hh=600),dict(B['g2'][1],alive=range(9),hps={**{i:1541 for i in range(8)},8:345},ss=202,sh=202,hs=255,hh=255,hhp=7907),0)
B['j1']=(KR(alive=range(7),hps={**{i:1396 for i in range(6)},6:78},ss=619,sh=738,hs=670,hh=670),dict(B['c1'][1],ss=531,sh=547,hs=639,hh=673),0)
# k1、k2：SP 艾爾文「劍魂」打初真澤瑞達＋SP 姬武神。時間軸已扣掉技能過場暫停（PAUSE）
SWD=wave(cast=1.0,gap=.03,v=500); ZR=dict(hp=1370,near=SL,far=SH(500),spd=400,sh=600,hhp=13565)
B['k1']=(dict(hp=1313,near=SL,far=SL,spd=500,flier=1,ss=1021,sh=1021,hs=299,hh=1243,hw=SWD,hhp=13829),dict(ZR,ss=634,sh=634,hs=450,hh=482,hw=javelin()),0)
B['k2']=(dict(hp=1455,near=SL,far=SH(500),spd=400,ss=498,sh=498,hs=299,hh=1243,hw=SWD,hhp=13829),dict(ZR,ss=631,hs=1,hh=0,hw=rush()),0)
B['k3']=(dict(B['k1'][0],ss=823,sh=1220,hs=900),dict(ZR,ss=170,sh=170,hs=346,hh=346,hw=javelin()),0) # 初真改帶重裝步兵
B['k4']=(dict(B['k1'][0],ss=956,sh=930,hs=272,hh=731,hw=rush()),dict(ZR,alive=range(9),hps={**{i:1370 for i in range(8)},8:515},ss=686,sh=686,hs=403,hh=627,hw=javelin(),hhp=11276),0) # 同 k1，但艾爾文用普攻（沒有過場）
B['k5']=(dict(B['k4'][0],hs=285,hh=1126),dict(B['k4'][1],act=0,hs=472),0) # 同 k4，初真改時鐘附魔後中策亂，姬武神不出手
B['k6']=(dict(B['k4'][0],ss=1021,sh=1021,hs=114,hh=482),dict(ZR,ss=634,sh=634,hs=312,hh=482,hw=javelin()),0) # 雙方時鐘附魔、滿血、都還手的普攻；兩邊 hh 沒實測值，借 k1
B['k7']=(dict(B['k6'][0],hs=215,hh=1907,hw=SWD),B['k6'][1],0) # 同 k6，艾爾文改用劍魂；k8 同陣容再錄一次當驗證
B['k8']=B['k7']
# 盲測（2026-12-26）：模型與出手參數在開打前就寫定，只填每下傷害。沒打到的 hs 是估值，不影響實測比對以外的結論
B['m1']=(dict(hp=1455,near=SL,far=SH(500),spd=400,ss=1164,sh=351,hs=1003,hh=824,hw=rush(),hhp=13829),dict(hp=1484,near=CH,far=SH(500),spd=500,ss=1,sh=1,hs=1,hh=99,hw=wave(),hhp=13815),0) # 艾爾文＋暗影百夫長 對 艾爾莎＋獠牙懾服者
B['m2']=(dict(hp=1313,near=SL,far=SL,spd=500,flier=1,ss=969,sh=968,hs=800,hh=576,hw=rush(),hhp=13829),dict(hp=955,near=SL,far=SH(500),spd=400,ss=1,sh=1,hs=265,hh=265,hw=wave(),hhp=15551),0) # 艾爾文＋鋼翼勇士 對 黎加＋武僧；hs=800 是估的
# 第二輪盲測：檢驗挑目標規則
B['n1']=(dict(hp=1455,near=SL,far=SH(500),spd=400,ss=498,sh=498,hs=114,hh=683,hw=rush(),hhp=13829),dict(ZR,ss=631,sh=631,hs=1,hh=1,hw=rush()),0) # 艾爾文＋暗影百夫長 對 初真＋姬武神，普攻；hs=114 借 k6（沒打到）
B['n2']=(dict(hp=1455,near=SL,far=SH(500),spd=400,ss=463,sh=473,hs=565,hh=588,hw=rush(),hhp=13829),dict(hp=1396,near=SL,far=SH(500),spd=400,ss=273,sh=273,hs=319,hh=319,hw=wave(),hhp=15551),0) # 艾爾文＋暗影百夫長 對 黎加＋狂熱者
B['o1']=(dict(B['n2'][0],ss=532,sh=419,hs=1249,hh=721),dict(B['n2'][1],act=0,ss=0,sh=0,hs=318,alive=range(9),hps={**{i:1396 for i in range(8)},8:642},hhp=12864),0) # 同 n2，黎加先中策亂
B['p1']=(dict(B['n2'][0],ss=422,sh=473,hs=515),dict(B['n2'][1],ss=442,sh=442,hs=376,hh=376),0) # 同 n2，重新出擊換亂數
B['q1']=(dict(B['n2'][1],ss=580,sh=580,hs=607,hh=607),dict(B['n1'][1],ss=731,sh=908,hs=532,hh=618),0) # 集火盲測：黎加＋狂熱者 對 初真＋姬武神，普攻；hh=618 是暴擊
B['r1']=(dict(B['g2'][1],ss=244,sh=244,hs=469,hh=469),dict(B['g2'][1],ss=196,sh=196,hs=369,hh=369),0) # 衝鋒兵盲測：雙方都是神崎堇＋聖殿騎士，普攻；hh 沒打到，借 hs
# 第七輪盲測（2026-12-26）：檢驗衝鋒兵找最近、穿過去
TP=lambda ss,hs:dict(B['g2'][1],ss=ss,sh=ss,hs=hs,hh=260)
B['r2']=(TP(343,703),TP(148,322),0) # 同 r1 陣容換亂數；有友軍在旁，每下和 r1 不同
B['r3']=(TP(227,322),TP(284,409),0) # 右方（敵方）主動攻擊
B['t1']=(TP(284,409),TP(227,322),0) # 第八輪盲測：同 r2 佈陣，新亂數
B['t2']=(TP(284,409),TP(227,322),0) # 第八輪盲測：再換一組亂數
B['s1']=(dict(B['z2'][0],hp=1458,ss=189,sh=189,hs=729,hh=600,hhp=15551),dict(B['g2'][1],ss=613,sh=613,hs=248,hh=248),0) # 黎加＋狂戰士 對 神崎堇＋聖殿騎士；兩邊 hh 沒打到，是借值
B['s2']=(dict(B['g2'][0],ss=940,sh=940,hs=726,hh=506),dict(B['g1'][1],ss=592,sh=592,hs=525,hh=470,hhp=13815),0) # 塞姆＋方陣列兵 對 艾爾莎＋獠牙懾服者
# 2026-12-27：會飛的英雄、隔 2 格反擊。u1 與 u3 同一組亂數且狼人沒清光，不列入，只拿來補 u3 開場
B['u3']=(dict(B['n2'][0],ss=210,sh=489,hs=1236,hh=1535),dict(W,hp=1710,ss=262,sh=262,hs=70,hh=70,hhp=17994,hfly=1),0) # 艾爾文＋暗影百夫長 對 相羽新也（會飛）＋鋼鬃狼人；狼人打本體、相羽打兵沒打到，是借值
B['u2']=(dict(hp=1281,near=SH(500),far=SH(500),spd=400,ss=264,sh=264,hs=40,hh=40,hw=spell(hit=.8),hhp=10997),dict(hp=1667,near=SL,far=SH(500),spd=400,ctr2=1,ss=716,sh=716,hs=107,hh=163,hw=wave(cast=.7),hhp=12120),1) # 霧香＋緋霧女侍 隔 2 格打 蘭迪烏斯＋近衛步兵；兩邊兵打本體、霧香打本體沒打到，是借值
# 2026-12-27 避開規則盲測：初真澤瑞達＋姬武神 對 黎加＋狂熱者（w1、w2、v1、v2）或武僧（w3、w4）；偶數場先中策亂。總和另列，才能和舊的 45 場比
def _kz(ss,sh,hs,hh): return dict(ZR,ss=ss,sh=sh,hs=hs,hh=hh,hw=rush(),hhp=19352)
def _rg(hp,ss,h,hhp=22169,last=0,n=8):
    d=dict(hp=hp,near=SL,far=SH(500),spd=400,ss=ss,sh=ss,hs=h,hh=h,hw=wave(),hhp=hhp)
    if last: d.update(act=0,hps={**{i:hp for i in range(n)},n:last},alive=range(n+1))
    return d
NEW={'w1':(_kz(617,781,670,825),_rg(1396,580,384),0),'w2':(_kz(641,558,1012,906),_rg(1396,0,388,19508,642),0),
'w3':(_kz(662,781,602,672),_rg(955,203,384),0),'w4':(_kz(705,558,909,738),_rg(955,0,388,19508,607,6),0),
'v1':(_kz(617,781,552,672),_rg(1396,580,384),0),'v2':(_kz(641,558,833,738),_rg(1396,0,388,19482,642),0)}
B.update(NEW)
# 2026-12-27 刺客英雄（普攻 1101）。as＝找規則用；dd＝純刀光或隔 2 格；b＝凍結後才錄。總和另列。沒打到的 sh/hh 是估值
def _as(hp,ss,sh,hs,hh,hhp,near=SL,**k): return dict(dict(hp=hp,near=near,far=SH(500),spd=400,ss=ss,sh=sh,hs=hs,hh=hh,hw=assassin(),hhp=hhp),**k)
def _sw(hs,hhp,hp=1541,**k): return _as(hp,0,0,hs,hs,hhp,act=0,**k) # 近戰兵隔 2 格不參戰，只有英雄出刀
def _lj(ss,hs,**k): return dict(dict(hp=1396,near=SL,far=SH(500),spd=400,ss=ss,sh=ss,hs=hs,hh=hs,hw=wave(),hhp=22169),**k) # 黎加＋狂熱者
_idle=lambda: _lj(0,0,act=0,hw=None); _one=lambda v,k:{**{i:v for i in range(10)},7:k}; _S5=SH(500)
ASN={'as1':(_as(1508,721,749,241,200,21002),_lj(447,216),0),'as2':(_sw(358,21002),_idle(),1),'as3':(_as(1251,964,647,223,175,15940,_S5),_lj(319,222),0),
'dd01':(_sw(598,21002),_sw(550,21002),1),'dd02':(_sw(339,15207,1370,hps=_one(1370,740)),_sw(390,15207,1370,hps=_one(1370,740)),1),'dd03':(_as(1323,467,400,198,198,16915,_S5),_idle(),1),
'b1x':(_as(1323,623,537,279,229,16915,_S5),_as(1323,378,330,189,160,16915,_S5),1),'b2x':(_as(1541,771,867,237,200,21002),_lj(511,257),0),
'b3x':(_as(1370,829,704,253,200,15940),_lj(362,155,hps=_one(1396,754),hhp=21149),0),'b5x':(_as(1334,495,450,0,0,12131,SH(1500),far=SH(1500),hw=None),_idle(),1),
'b6x':(_as(1541,1084,1002,596,529,21002),_as(1323,57,50,28,25,11206,_S5),0),'b7x':(_as(1370,1533,683,304,280,15940),_as(1541,402,380,365,340,13755,hps=_one(1541,832)),0),
'b8x':(_as(1323,78,60,1,1,16137,_S5,hps=_one(1323,714)),_as(1370,782,770,228,220,10308),0)}
B.update(ASN)
PAUSE={k:(1.05,1.08) for k in('k1','k2','k3','k7','k8')} # 這個時間之後的事件要往前挪幾秒
FIX5=[(2.10+.04*i,0,'H',721) for i in range(9)]
G=np.arange(.6,3.4,.1)
def curves(loss):
    o=np.zeros((2,2,len(G)))
    for t,s,c,d,*_ in loss: o[s,0 if c=='S' else 1]+=d*(G>=t)
    return o
def obs(n):
    j=json.load(open(os.path.join(HERE,'battles',n+'.json'))); at,dt=PAUSE.get(n,(9,0)); T=lambda t:t-j['t0']-(dt if t-j['t0']>at+.1 else 0); return curves([(T(t),0 if q[0]=='L' else 1,q[1],d) for t,q,d,_ in j['ev'] if d>0 and not(n=='k2' and d==7224) and not(n=='n1' and d==7598) and not(n in('k1','k3') and d in(13560,-13560) and t-j['t0']<3.8 and n=='k1')])
FIX={'u2':[(2.585+.04*i,0,'H',163) for i in range(12)],'u3':[(1.42+.04*i,0,'H',70) for i in range(20)]+[(1.90,1,'H',1535),(1.95,1,'H',1535)]+[(2.59,1,'H',489) for i in range(6)],'j1':[(2.07+.05*i,0,'H',673) for i in range(12)]+[(2.35,0,'H',547),(2.60,0,'H',547),(2.30,1,'H',738)],'i1':[(1.77+.04*i,1,'H',d) for i,d in enumerate([600]*7+[877]+[600]*4+[430])],'g2':[(1.80+.04*i,1,'H',799) for i in range(12)]+[(2.37,1,'H',918),(2.42,1,'H',918),(2.55,1,'H',918)],'d1':[(2.05+.04*i,1,'H',1060) for i in range(10)]+[(2.47,1,'H',415)],'c5':FIX5,'c1':[(1.70+.044*i,1,'H',966) for i in range(14)]+[(2.38,0,'H',483),(2.42,0,'H',483),(2.70,0,'H',549)],'c2':[(1.97+.04*i,0,'H',288) for i in range(14)]+[(2.85,0,'H',444)]}
def obs2(n):
    if n not in FIX: return obs(n)
    j=json.load(open(os.path.join(HERE,'battles',n+'.json')))
    if n=='u3': # 錄影開場掉格，起點晚 0.69 秒：用同一組亂數的 u1 對齊（右兵前幾下），左兵扣血整段借 u1（兩場最後都剩 9661）
        k=json.load(open(os.path.join(HERE,'battles','u1.json'))); j=dict(t0=j['t0']-.69,ev=[e for e in j['ev'] if e[1]!='LS']+[[e[0]-k['t0']+j['t0']-.69]+e[1:] for e in k['ev'] if e[1]=='LS'])
    return curves([(t-j['t0'],0 if q[0]=='L' else 1,q[1],d) for t,q,d,_ in j['ev'] if q[1]=='S']+FIX[n])
OBS={n:obs2(n) for n in B}
def score(n,p,N=40,full=False):
    L,R,rg=B[n]; X=np.stack([curves(sim(L,R,random.Random(1000+i),p,ranged=bool(rg),T=3.4)[0]) for i in range(N)]); Y=OBS[n]
    sc=np.maximum(np.array([[10*L['hp'],17000],[10*R['hp'],17000]]),1)[:,:,None]
    a=np.abs(X-Y).mean(0); b=np.abs(X-X[::-1]).mean(0)/2
    r=float(((a-b)/sc).mean()*100)
    if full: return r,X[:,:,:,-1].mean(0),np.percentile(X[:,:,:,-1],[5,95],axis=0),Y[:,:,-1]
    return r
def ev(p): return p,{n:round(score(n,p),2) for n in B}
# 先攻場：西布莉（先攻）＋吸血蝙蝠 vs 神崎堇＋聖殿騎士，反擊在 3 秒後，所以分開列
B4=(dict(hp=1489,near=SL,far=SL,spd=500,flier=1,first=1,ss=707,sh=738,hs=516,hh=253,hw=rush(),hhp=20926),
    dict(hp=1467,alive=range(8),near=CH,far=SH(500),spd=500,ss=300,sh=300,hs=268,hh=268,hw=spell(mv=.5,sing=0,cast=.7,hit=.08),hhp=11831))
def show_first(N=300):
    import collections
    c=collections.Counter(); t1=[]; tot=np.zeros((2,2)); en=[]
    for i in range(N):
        l,k=sim(*B4,random.Random(1000+i),{},T=6.5); c.update(k)
        t1.append(min(t for t,s,*_ in l if s==0)); en.append(max(t for t,s,kk,*_ in l if s==1 and kk=='S'))
        for t,s,kk,d,_ in l: tot[s,0 if kk=='S' else 1]+=d
    print('b4 先攻：蝙蝠打兵/本體 實 16/4 模',c[0,'ss']/N,'/',c[0,'sh']/N,' 英雄打兵/本體 實 7/13 模',c[0,'hs']/N,'/',c[0,'hh']/N)
    print('   清兵時間 實 2.07 模',round(sum(en)/N,2),' 反擊第一下 實 4.53 模',round(sum(t1)/N,2),' 損血 左兵 實 5003 右本體 實 6241 模',(tot/N).round().tolist())
def show(n):
    r,m,pc,y=score(n,{},N=300,full=True)
    return n,r,[f'{y[s,k]:.0f}/{m[s,k]:.0f}({pc[0][s,k]:.0f}~{pc[1][s,k]:.0f})' for s in(0,1) for k in(0,1)]
if __name__=='__main__':
    print('場 誤差 | 左兵 實/模(5~95%) | 左本體 | 右兵 | 右本體'); tot=new=asn=0
    with ProcessPoolExecutor(6) as ex:
        for n,r,o in ex.map(show,B): tot+=r; new+=r*(n in NEW); asn+=r*(n in ASN); print(n,round(r,2),' | '.join(o))
    print('總和（原 45 場）',round(tot-new-asn,2),' 避開規則盲測 6 場',round(new,2),' 刺客 13 場',round(asn,2)); show_first()
