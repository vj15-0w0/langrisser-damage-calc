# 每隻兵閃白時間：python vic.py 場次
import sys,cv2,json,numpy as np
import px
from px import load
from trk4 import xy
n=sys.argv[1]; E=json.load(open(f'e_{n}.json')); j=json.load(open(px.js(n))); out=[]
F=load(n,.68,1.32); o=[]
for t,f in F:
    w=(f.min(2)>238).astype(np.uint8); w=cv2.morphologyEx(w,cv2.MORPH_OPEN,np.ones((5,5))); r=[]
    for q,d in E.items():
        s,i=int(q[0]),int(q[1]); X,Y=xy(s,i); x=int(X+(1-2*s)*(-9+725*max(0,t-d)))
        if not 60<x<1010: continue
        # 身體範圍：頭盔到馬身；只算白色佔比
        a=w[max(0,Y-10):Y+75,x-32:x+32].mean(); r.append((round(float(a),2),'LR'[s]+str(i)))
    out.append((t,sorted(r,reverse=True)[:5]))
for t,r in out:
    e=[f"{q}{d}" for T,q,d,_ in j['ev'] if abs(T-j['t0']-t)<.004 and q[1]=='S']; print(f'{t:.3f}',' '.join(f'{b}:{a:.2f}' for a,b in r if a>.12),'|',' '.join(e))
