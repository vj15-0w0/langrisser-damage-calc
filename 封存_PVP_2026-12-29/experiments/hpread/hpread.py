"""hpread.py video → 逐格讀四個血量，輸出變化事件"""
import cv2,numpy as np,sys,os
from seg import *
from paths import fit
H=os.path.dirname(os.path.abspath(__file__))
LB={0:1,1:7,2:4,3:0,4:9,6:0,7:3,8:1,9:9,10:2,11:8,12:3,14:1,15:5,16:6,17:4,18:6,19:2,20:9,21:7,22:1,23:9,24:5,25:0,26:6,27:5,29:8,30:3,31:8,32:1,33:8,34:4,35:0,36:9,38:3,39:9,40:9,41:3,42:0,43:8,44:3,45:9,46:6,48:6}
CL=np.load(os.path.join(H,'cl.npy')); TK=sorted(LB); TT=np.stack([CL[i] for i in TK])
def trim(g):
    ys,xs=np.nonzero(g)
    return g[ys.min():ys.max()+1,xs.min():xs.max()+1] if len(ys)>40 else None
def one(g):
    g=trim(g)
    if g is None or not 14<=g.shape[0]<=28 or not 7<=g.shape[1]<=23: return 9,None
    d=np.abs(TT-norm(g)).mean((1,2)); i=d.argmin()
    # 1 的寬度約 9～13，其他都在 17 以上：寬高不合就不採
    if (LB[TK[i]] in (1,7))!=(g.shape[1]<=15): return 9,None
    return d[i],LB[TK[i]]
CEN={'LH':(52,60),'LS':(53,61),'RH':(60,68),'RS':(55,64)}
def num(c,q=None):
    s='';px=None;x0=None
    G=[g for g in glyphs(c) if 18<=g[3]<=30]
    for x,y,w,h,g in G:
        e,v=one(g); v=[v]
        if e>.17 and w>24:
            best=(9,None)
            for k in range(7,w-7):
                e1,v1=one(g[:,:k]); e2,v2=one(g[:,k:])
                if v1 is not None and v2 is not None and max(e1,e2)<best[0]: best=(max(e1,e2),[v1,v2])
            e,v=best
        if e>.19: continue
        if px is not None and x-px>12: return None
        s+=''.join(map(str,v)); px=x+w; x0=x if x0 is None else x0
    if not s: return None
    if q and not CEN[q][0]<=(x0+px)/2<=CEN[q][1]: return None
    return int(s)
def series(p):
    v=cv2.VideoCapture(p); out=[]; memo={}
    while 1:
        ok,f=v.read()
        if not ok: break
        t=v.get(0)/1000; r=[]; f=fit(f)
        for q,(a,b,c,d) in R.items():
            x=f[b:d,a:c]; k=(q,mask(x).tobytes())
            if k not in memo: memo[k]=num(x,q)
            r.append(memo[k])
        out.append((t,r))
    return out
def events(S):
    ev=[]; first={}
    for j,q in enumerate(R):
        cur=None; init=None
        vals=[(t,r[j]) for t,r in S]
        for i,(t,x) in enumerate(vals):
            if x is None or x==cur: continue
            nxt=[y for _,y in vals[i+1:i+5]]
            if cur is None:
                if len(nxt)==4 and all(y==x for y in nxt): cur=x; first[q]=(t,x)
                continue
            # 合理性：下降、且不是少讀一位數
            if x<cur and (x in nxt[:1] or any(y is not None and y<=x for y in nxt[:3])): 
                fut=[y for _,y in vals[i+1:i+12] if y is not None]
                if fut and max(fut)>x and fut.count(cur)>2: continue
                ev.append((round(t,3),q,cur-x,x)); cur=x
            elif x>cur and nxt[:3].count(x)==3: ev.append((round(t,3),q,cur-x,x)); cur=x
    return first,sorted(ev)
if __name__=='__main__':
    for p in sys.argv[1:]:
        S=series(p); f,e=events(S); print(os.path.basename(p),f)
        import collections
        for q in R:
            c=collections.Counter(d for _,k,d,_ in e if k==q); print(' ',q,'末值',[x for _,k,_,x in e if k==q][-1:],dict(c.most_common(9)))
