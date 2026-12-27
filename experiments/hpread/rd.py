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
if __name__=='__main__':
    for n in sys.argv[1:]: run(n)
