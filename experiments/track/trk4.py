# 起步追蹤第 4 版：python trk4.py 場次 → e_場次.json（起步）
import sys,cv2,json,numpy as np
from px import load
from combat_sim import POS
S=1.62; HY={0:49,21:82,42:115,63:149,84:182}
def xy(s,i):
    x,y=POS[i]; X=round(43+S*x+3); return (X,HY[y]) if s==0 else (1080-X,HY[84-y])
def run(n):
    F=[(t,cv2.cvtColor(f,6)) for t,f in load(n,.05,.80)]; res={}; info={}
    cut=lambda g,x,y:g[y-20:y+22,x-22:x+22]
    for s in(0,1):
        k=1-2*s; ref=min(F,key=lambda z:abs(z[0]-.1))[1]; a=8 if s==0 else 1; x8,y8=xy(s,a)
        Ts=[cut(ref,x8,y8)]
        for ps in range(2):
            M=[(t,np.max([cv2.matchTemplate(g,T,5) for T in Ts],0)) for t,g in F]
            for i in range(10) if ps else (a,):
                X,Y=xy(s,i); best=[]
                for v in((500,) if ps==0 else (460,480,500,520,540)):
                    for d in np.arange(.2,.77,.005):
                        sc=[]
                        for t,m in M:
                            x=int(round(X-22+k*S*v*max(0,t-d))); 
                            if 3<x<m.shape[1]-4: sc.append(m[Y-20-9:Y-20+10,x-2:x+3].max())
                        best.append((float(np.mean(sc)),float(d),v))
                b=max(best); b5=max(z for z in best if z[2]==500)
                al=max(z for z in best if z[2]==500 and abs(z[1]-b5[1])>.03)
                res[f'{s}{i}']=round(b5[1],3); info[f'{s}{i}']=(round(b5[0],2),round(b5[0]-al[0],2),round(b[1],3),b[2])
            if ps==0:
                d=res[f'{s}{a}']; t,g=min(F,key=lambda z:abs(z[0]-min(d+.12,.78))); x=int(round(x8+k*S*500*(t-d)))
                m=cv2.matchTemplate(g,Ts[0],5)[y8-30:y8-9,max(0,x-22-12):x-22+13]; j=np.unravel_index(m.argmax(),m.shape); Ts.append(cut(g,max(0,x-34)+j[1]+22,y8-30+j[0]+20))
    fr=cv2.cvtColor(min(F,key=lambda z:abs(z[0]-.72))[1],8); t=min((abs(z[0]-.72),z[0]) for z in F)[1]
    for q,d in res.items():
        s,i=int(q[0]),int(q[1]); X,Y=xy(s,i); x=int(X+(1-2*s)*S*500*max(0,t-d)); cv2.circle(fr,(x,Y),5,(0,0,255) if s==0 else (0,255,0),-1); cv2.putText(fr,str(i),(x+5,Y),0,.7,(255,0,255),2)
    cv2.imwrite(f'trk4_{n}.jpg',fr); json.dump(res,open(f'e_{n}.json','w')); json.dump(info,open(f'i_{n}.json','w'))
if __name__=='__main__': run(sys.argv[1])
