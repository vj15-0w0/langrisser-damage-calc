"""本體損血偏差統計：全部場次的模擬與實測差、依攻守分類的平均、偏差超過 5% 的場次與發生機率。python body_bias.py"""
import sys,os,random; sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import numpy as np, compare as c
from combat_sim import sim
from concurrent.futures import ProcessPoolExecutor
def one(a):
    n,X,i=a; l,k=sim(X[0],X[1],random.Random(9000+i),ranged=bool(X[2]),T=8); d=[0]*4
    for x in l: d[2*x[1]+(x[2]!='S')]+=x[3]
    return d+[k.get((s,'hh'),0) for s in(0,1)]
if __name__=='__main__':
    B,Y,PO=c.load(); N=200; ns=list(B)
    with ProcessPoolExecutor(6) as ex: R=list(ex.map(one,[(n,B[n],i) for n in ns for i in range(N)],chunksize=100))
    o=[]
    for j,n in enumerate(ns):
        r=np.array(R[j*N:(j+1)*N],float); L=B[n]
        for v in(0,1): # v 受害方
            y=Y[n][2*v+1]; m=r[:,2*v+1]; tot=PO[n][2*v+1]
            if y<=0 and np.median(m)<=0: continue
            A,D=L[1-v],L[v]; h=A.get('hw') or {}
            kind='無' if not h else '衝鋒' if h.get('run') and not h.get('cast') else '槍' if h.get('run') else '龍捲' if h.get('tor') else '刺客' if h.get('kill') else '法術' if h.get('v') is None else '地波'
            wiped=Y[n][2*v]>=.97*PO[n][2*v]
            hi=(m>=y-1).mean(); lo=(m<=y+1).mean(); dh=(y-np.median(m))/max(A['hh'],1)
            o.append((n,'左右'[v],kind,A['near']['k'],'飛' if D.get('flier') or D.get('air') else '地','兵清光' if wiped else '兵有剩',y,np.median(m),(np.median(m)-y)/tot*100,dh,hi,lo,(np.mean(m)-y)/tot*100))
    print('場次數',len(o),'平均偏差（模擬中位-實測，佔總血）%.1f%%'%np.mean([x[8] for x in o]),'用模擬平均算 %.1f%%'%np.mean([x[12] for x in o]))
    import itertools
    for key,nm in((lambda x:x[5],'剩兵'),(lambda x:x[2],'攻方英雄'),(lambda x:x[3],'攻方兵'),(lambda x:x[4],'受方')):
        for k,g in itertools.groupby(sorted(o,key=key),key): g=list(g); e=[x[8] for x in g]; print(f'  {nm} {k}: {len(g)} 個 平均 {np.mean(e):+.1f}% 低估>5% {sum(x<-5 for x in e)} 高估>5% {sum(x>5 for x in e)}')
    print('偏差超過 5% 的：'); 
    for x in sorted(o,key=lambda x:x[8]):
        if abs(x[8])>5: print(f'  {x[0]}{x[1]} {x[2]}+{x[3]} 打{x[4]} {x[5]} 實{x[6]:.0f} 模{x[7]:.0f} 差{x[8]:+.0f}% ＝{x[9]:+.1f} 下；模擬≥實測機率 {x[10]*100:.0f}% ≤實測 {x[11]*100:.0f}%')
