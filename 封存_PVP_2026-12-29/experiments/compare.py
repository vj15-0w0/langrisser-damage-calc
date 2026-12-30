"""候選規則比較：現行規則對上一條或多條候選，用全部錄影場次重算，只印會變的場次。
python experiments/compare.py "hk=''" "hk='wait'" [--n 60] [--only z3,l2x] [--seed 90000]
每個引號內是要改的模擬參數（P0 的欄位，見 combat_sim.py）。不改任何檔案。
誤差＝四個損血（左兵、左本體、右兵、右本體）與實測的差，各除以該方總血後相加（%）；命中＝差在總血 10% 內。
"""
import sys,os,random,argparse,statistics as st
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from concurrent.futures import ProcessPoolExecutor
from combat_sim import sim,SH,SL,wave
_M=dict(SH(700),mg=1)
# 盲測場次：每下傷害用實測值。found＝拿來找規則的場次，不算獨立驗證
EXTRA={'bl4':((dict(hp=1484,near=_M,far=_M,spd=400,air=1,ss=468,sh=661,hs=512,hh=706,hhp=22438,hw=dict(t=2.65,v=None,n=20,gap=.04,target='any')),
               dict(hp=1429,near=SL,far=SH(500),spd=400,first=1,ss=649,sh=764,hs=305,hh=352,hhp=16950,hw=wave()),0),(14840,352,9598,0))}
def _hk(e,d,y): # hk1、hk2：hkl 的純盲測，櫻＋沙海傭兵主動、先攻
    import predict as P
    ss,hs,hh=d; return (*P.build([f'真宮寺櫻/沙海傭兵/16950/14290/{ss}/800/{hs}/{hh}/先攻/職業=破邪劍征',e],False,[])[0],0),y
EXTRA['hk1']=_hk('亞德凱摩/仙靈預言者/15515/11920/82/130/163/226/職業=禁忌預視者',(761,360,405),(3184,0,11920,5670))
EXTRA['hk2']=_hk('麗可麗絲/魔女/12506/11420/94/142/63/106/職業=影依聖女',(736,335,586),(1260,0,11420,8204))
def _ho(sol,ls,a,r,rs,b,y): # ho1、ho2：hko 的純盲測，隔 2 格打蘭迪烏斯。兵打本體沒打到過，用估值
    import predict as P
    j=lambda v:'/'.join(map(str,v))
    return (*P.build([f'亞妮艾絲/{sol}/16513/{ls}/{j(a)}/職業=聖者',f'蘭迪烏斯/{r}/18929/{rs}/{j(b)}/反擊遠程/職業=大元帥'],True,[])[0],1),y
EXTRA['ho1']=_ho('大精靈',9800,(16,57,277,394),'近衛步兵',16670,(657,594,169,136),(9800,1496,5129,0))
EXTRA['ho2']=_ho('暗精靈射手',10380,(180,159,203,365),'高地勇士',14890,(610,561,112,166),(10380,2158,7128,0))
def job(a):
    n,P,p,N,seed=a; D=[]
    for i in range(N):
        d=[0]*4
        for x in sim(P[0],P[1],random.Random(seed+i),p,ranged=bool(P[2]),T=8)[0]: d[2*x[1]+(x[2]!='S')]+=x[3]
        D.append(d)
    return [st.median(x) for x in zip(*D)]
def load():
    import numpy as np, combat_check as C, night_check as N
    C.G=np.arange(.6,8,.1); B={**C.B,**N.N,**{k:v[0] for k,v in EXTRA.items()}}
    Y={n:EXTRA[n][1] if n in EXTRA else N.D.get(n) or [float(x) for x in C.obs2(n)[:,:,-1].reshape(-1)] for n in B}
    return B,Y,{n:N.pools(B[n]) for n in B}
def main():
    ap=argparse.ArgumentParser(); ap.add_argument('rules',nargs='+'); ap.add_argument('--n',type=int,default=60); ap.add_argument('--only'); ap.add_argument('--seed',type=int,default=3000); a=ap.parse_args()
    from combat_sim import P0
    V=[('現行',{})]+[(r,eval(f'dict({r})')) for r in a.rules]
    known=set(P0)|{'hk','hks','hkc','hkl'}
    for r,p in V:
        if set(p)-known: sys.exit(f'沒有這個參數：{set(p)-known}（{r}）')
    B,Y,PO=load(); ns=a.only.split(',') if a.only else list(B)
    if set(ns)-set(B): sys.exit(f'沒有這些場次：{set(ns)-set(B)}')
    with ProcessPoolExecutor(6) as ex: O=list(ex.map(job,[(n,B[n],p,a.n,a.seed) for n in ns for _,p in V],chunksize=4))
    T=[[0,0,0,0,0] for _ in V]; k=len(V); rows=[]
    for i,n in enumerate(ns):
        e=[]
        for j in range(k):
            D=O[k*i+j]; q=[(x,y,z) for x,y,z in zip(D,Y[n],PO[n]) if x>0 or y>0]
            e.append(sum(abs(x-y)/max(z,1)*100 for x,y,z in q))
            if n not in EXTRA: T[j][0]+=e[-1]; T[j][1]+=sum(abs(x-y)<=.1*z for x,y,z in q); T[j][2]+=len(q); T[j][3]+=e[-1]<e[0]-3; T[j][4]+=e[-1]>e[0]+3
        if any(abs(x-e[0])>=1.5 for x in e): rows.append(n+(' *' if n in EXTRA else '')+'：'+' → '.join(f'{x:.0f}' for x in e))
    print(f'{len(ns)} 場，每場 {a.n} 次。不含 *（找規則用的盲測場次）的合計：')
    for (r,_),t in zip(V,T): print(f'  {r}：總誤差 {t[0]:.0f}，命中 {t[1]}/{t[2]}，變準 {t[3]}／變差 {t[4]} 場（差 3 以上）')
    print('有變的場次（誤差，順序同上）：\n  '+'\n  '.join(rows or ['無']))
if __name__=='__main__': main()
