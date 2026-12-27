"""盲測 hkl 候選規則：櫻＋沙海傭兵（主動、先攻）打飛行遠程兵。預測寫定用，開打後不改。python blind_hk.py [士兵每把倍率=1] [英雄倍率=1] [same]（same＝沒有先攻）"""
import sys,random
import predict as P
from combat_sim import sim

a=[x for x in sys.argv[1:] if x!='same']; f=float(a[0]) if a else 1; g=float(a[1]) if len(a)>1 else 1; first='' if 'same' in sys.argv else '/先攻'
R=[('現行',dict(hk='')),('新規則＋打本體',dict(hk='body',hkl=1)),('新規則＋等',dict(hk='wait',hkl=1)),('每下重查＋打本體',dict(hk='body',hkl=0)),('選定打到死',dict(hk='body',hkl=0,hks=1))] # 現行＝盲測當時的舊規則
S={'亞德凱摩':(770,870,360,408,'亞德凱摩/仙靈預言者/15515/11920/80/128/161/223/職業=禁忌預視者'),'麗可麗絲':(744,866,341,405,'麗可麗絲/魔女/12506/11420/94/142/65/106/職業=影依聖女')}
for n,(ss,sh,hs,hh,e) in S.items():
    w=[]; X,mv=P.build([f'真宮寺櫻/沙海傭兵/16950/14290/{ss*f:.0f}/{sh*f:.0f}/{hs*g:.0f}/{hh*g:.0f}{first}/職業=破邪劍征',e],False,w)
    print(n,'每把',round(ss*f),'英打兵',round(hs*g),'英打本體',round(hh*g),mv,w or '')
    for r,p in R:
        H=[];N=[];D=[]
        for i in range(300):
            l=sim(X[0],X[1],random.Random(50000+i),p,T=8)[0]
            H.append(sum(x[4]=='hh' and x[1]==1 for x in l)); N.append(sum(x[4]=='ss' and x[1]==1 for x in l)); D.append([sum(x[3] for x in l if x[1]==s and (x[2]=='S')==b) for s,b in((0,True),(0,False),(1,True),(1,False))])
        q=lambda v,z:sorted(v)[int(z*299)]
        print(f'  {r}：櫻打本體 {q(H,.5)} 下（{q(H,.05)}～{q(H,.95)}），兵命中 {q(N,.5)}（{q(N,.05)}～{q(N,.95)}），損血中位 櫻兵/櫻/敵兵/敵英 '+'/'.join(str(round(q([d[k] for d in D],.5))) for k in range(4)))
