"""單場詳細比對：python combat_blind.py 場次 [場次…]，印命中次數平均、5~95% 範圍與最終損血。"""
import sys; sys.dont_write_bytecode=True
from combat_check import *
K=('ss','sh','hs','hh')
def detail(n,N=400):
    L,R,rg=B[n]; C=np.zeros((N,2,4)); F=np.zeros((N,2,2))
    for i in range(N):
        l,k=sim(L,R,random.Random(i),{},ranged=bool(rg),T=7)
        for (s,a),v in k.items():
            if a in K: C[i,s,K.index(a)]=v
        for t,s,kk,d,_ in l: F[i,s,0 if kk=='S' else 1]+=d
    f=lambda x:f'{x.mean():.1f}({np.percentile(x,5):.0f}~{np.percentile(x,95):.0f})'
    print(n,'誤差',round(score(n,{}),2),'｜命中依序為 兵打兵、兵打本體、英雄打兵、英雄打本體')
    for s in(0,1): print('  ','左右'[s],'命中',' '.join(f(C[:,s,j]) for j in range(4)),'｜',"左右"[s]+'方損血 兵',f(F[:,s,0]),'本體',f(F[:,s,1]),'實',[int(v) for v in OBS[n][s,:,-1]])
for n in sys.argv[1:]: detail(n)
