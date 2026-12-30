from hpread import *
from paths import mkv
import json,itertools
def run(n):
    S=series(mkv(n)); f,e=events(S); 
    if not f: print('沒讀到血量'); return
    t0=min(v[0] for v in f.values()); json.dump(dict(t0=t0,first=f,ev=e),open(n+'.json','w'))
    print(n,'t0',round(t0,3),{q:v[1] for q,v in f.items()})
    for q in R:
        E=[(round(t-t0,2),d) for t,k,d,_ in e if k==q]; last=[x for _,k,_,x in e if k==q][-1:]
        if E: print(' ',q,'→',last[0],' 次數',len(E),' '.join(f'{t}:{d}' for t,d in E))
    for j,q in enumerate(R):  # 某一欄尾端讀不到、別欄還讀得到，代表可能漏掉最後幾下
        i=max((i for i,(_,r) in enumerate(S) if r[j] is not None),default=-1); m=sum(any(x is not None for x in r) for _,r in S[i+1:])
        if m>=30: print(f'  ⚠ {q} 尾端有 {m} 格讀不到，最後血量要看畫面（fr.py 抓 3.2 秒之後）')
if __name__=='__main__':
    for n in sys.argv[1:]: run(n)
