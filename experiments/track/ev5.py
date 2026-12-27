import json,math,random,itertools,sys,numpy as np
from concurrent.futures import ProcessPoolExecutor
import px
from combat_check import B
from combat_sim import sim
G=B['g2'][1]; H=lambda s,h:dict(G,ss=s,sh=s,hs=h,hh=260)
C={'r1':(H(244,469),H(196,369)),'r2':(H(343,703),H(148,322)),'r3':(H(227,322),H(284,409)),'t1':(H(284,409),H(227,322)),'t2':(H(284,409),H(227,322))}
K={('r1',0):[(8,),(18,19)],('r1',1):[(14,15),(16,17)],('r2',0):[(10,11,12,13),None],('r2',1):[(5,),(9,10)],('r3',0):[(6,),(16,)],('r3',1):[(14,15),(16,17)],
 ('t1',0):[(7,8),(14,)],('t1',1):[(6,),(17,)],('t2',0):[(7,8,9),(17,18)],('t2',1):[(7,8,9),(12,)]}
E={n:json.load(open(f'e_{n}.json')) for n in C}; BAD={('r1','09'),('r3','09'),('r1','07'),('r3','07')}
GR=np.arange(.8,1.72,.02)
OB={}
for n in C:
    j=json.load(open(px.js(n))); OB[n]=np.array([[sum(d for t,q,d,_ in j['ev'] if q==w and t-j['t0']<=g) for g in GR] for w in('LS','RS')],float)
def kills(l,d,hp,dm):
    r=hp%dm or dm; x=sorted((x for x in l if x[1]==d and x[4]=='ss' and x[0]<=3),key=lambda x:x[0]); return ([i+1 for i,y in enumerate(x) if y[3]==r]+[25]*2)[:2]
def one(a):
    n,sp,p,i,sg=a; rng=random.Random(7000+i); S=[dict(q,spd=sp) for q in C[n]]; D=E[n]; off=[rng.gauss(0,.01),rng.gauss(0,.01)]
    if p.get('off'): off=[o+p['off'] for o in off]
    for s in(0,1): S[s]['t0s']=[D[f'{s}{k}']+off[s]+rng.gauss(0,.05 if (n,f'{s}{k}') in BAD else sg) if D[f'{s}{k}']<.765 else rng.uniform(.74,.80) for k in range(10)]
    l=sim(*S,rng,{k:v for k,v in p.items() if k!='off'},T=3.)[0]
    return [kills(l,d,S[d]['hp'],S[1-d]['ss']) for d in(0,1)],[[sum(x[3] for x in l if x[1]==d and x[2]=='S' and x[0]<=g) for g in GR] for d in(0,1)]
def lk(X,k,h=.6): return (np.exp(-.5*(((X-np.array(k))/h)**2).sum(1)).sum()+.05)/(len(X)+1)
def evalv(P,V,N=300,sg=.008):
    for name,(sp,p) in V.items():
        out=[];tot=0;te=0
        for n in C:
            Z=list(P.map(one,[(n,sp,p,i,sg) for i in range(N)],chunksize=25)); X=np.array([z[0] for z in Z]); Y=np.array([z[1] for z in Z]).mean(0)
            for d in(0,1):
                ks=K[n,d]; m=sum(1 for k in ks if k); v=np.mean([lk(X[:,d,:m],k) for k in itertools.product(*ks[:m])]); w=.5 if n in('r1','r3') else 1; tot+=w*math.log(v)
                te+=w*np.abs(Y[d]-OB[n][d]).mean()/C[n][1-d]['ss']/8; out.append(f"{n}{'左右'[d]} {v:.3f}[{'/'.join('%.0f'%np.median(X[:,d,j]) for j in(0,1))}]")
        print(f'{name:16s} 對數和 {tot:7.2f} 曲線差 {te:.2f}刀 | '+' '.join(out),flush=True)
if __name__=='__main__':
    new={};old=dict(nr=0,cre=1)
    with ProcessPoolExecutor(5) as P: evalv(P,{f'{r} v{v}':(v,p) for v in(500,475,450,425) for r,p in(('新',new),('舊',old))})
