# 起步追蹤第 6 版：由前排往後排，扣掉被前面的兵擋住的像素。python trk6.py 場次 → e_場次.json
import sys,cv2,json,numpy as np
from px import load
from trk4 import xy
from trk5 import track,start,cut,P
def run(n):
    F=[(t,cv2.cvtColor(f,6)) for t,f in load(n,.09,.79)]; GP=[cv2.copyMakeBorder(g,P,P,P,P,1).astype(np.float32) for _,g in F]; lib={}; res={}; info={}
    for s in(0,1):
        k=1-2*s; L=[]
        for a in((8,9) if s==0 else (1,0)):
            o=track(F,s,a,k); d,b,v=start(o)
            if d: L.append((d,a,o))
        L.sort(key=lambda z:z[0]); d0,a,o=L[0]; ld,la,lo=L[-1]; X,Y=xy(s,a); LX,LY=xy(s,la)
        idle=[(t,c,dy,cut(g,LX+k*c,LY+dy).astype(np.float32)) for (t,g),(_,c,dy,q) in zip(F,lo) if t<ld-.01]
        rn=[(t-d0,c,dy,cut(g,X+k*c,Y+dy).astype(np.float32)) for (t,g),(_,c,dy,q) in zip(F,o) if t>=d0-.005 and q>.6]
        lib[s]=(idle,rn,k)
    def at(s,i,d,t):
        idle,rn,k=lib[s]
        if t<d: z=min(idle,key=lambda z:abs(z[0]-t))
        else: z=min(rn,key=lambda z:abs(z[0]-(t-d)))
        ex=725*max(0,t-d-rn[-1][0]-.01) if t>=d else 0
        X,Y=xy(s,i); return X+k*(z[1]+ex),Y+z[2],z[3],ex==0
    order=sorted([(s,i) for s in(0,1) for i in range(10)],key=lambda q:-xy(*q)[1]); done=[]; yy,xx=np.mgrid[-20:22,-22:22]
    for s,i in order:
        B=[]; Y0=xy(s,i)[1]; fr=[z for z in done if xy(*z[:2])[1]>Y0]
        occ=[[at(*z,t)[:2] for z in fr] for t,_ in F]; ca={}
        for d in np.arange(.2,.80,.004):
            num=den=0
            for f,(t,_) in enumerate(F):
                x,y,T,ok=at(s,i,d,t)
                if not ok or not 0<x<1070: continue
                x=int(round(x)); key=(f,x,y,id(T))
                if key not in ca:
                    M=np.ones((42,44),bool)
                    for ox,oy in occ[f]:
                        ax=np.abs(x+xx-ox); ry=y+yy-oy; M&=~((ax<27)&(ry>-24)|(ax<8)&(ry>-42)|(ax<48)&(ry>18))
                    w=M.mean(); best=0
                    if w>.25:
                        t0=T[M]; t0=t0-t0.mean(); nt=np.sqrt((t0**2).sum())
                        for jy in(-1,0,1):
                            for jx in(-3,-1,1,3):
                                g=GP[f][y+jy-20+P:y+jy+22+P,x+jx-22+P:x+jx+22+P]
                                if g.shape!=(42,44): continue
                                g=g[M]; g=g-g.mean(); best=max(best,float((g*t0).sum()/(np.sqrt((g**2).sum())*nt+1e-6)))
                    ca[key]=(w if w>.25 else 0,best)
                w,b=ca[key]; num+=w*b; den+=w
            B.append((num/(den+1.5),float(d),den))
        m=max(B); al=max(z for z in B if abs(z[1]-m[1])>.03); tp=[z[1] for z in B if z[0]>m[0]-.003 and abs(z[1]-m[1])<.02]
        res[f'{s}{i}']=round(float(np.mean(tp)),3); info[f'{s}{i}']=(round(m[0],2),round(m[0]-al[0],2)); done.append((s,i,res[f'{s}{i}']))
    json.dump(res,open(f'e_{n}.json','w')); json.dump(info,open(f'i_{n}.json','w'))
    o=[]
    for ta in(.5,.6,.68):
        t,f=min(load(n,ta-.03,ta+.03),key=lambda z:abs(z[0]-ta)); f=f.copy()
        for s,i in order[::-1]:
            x,y,_,_=at(s,i,res[f'{s}{i}'],t); q=(int(x)-8,int(y)+6); cv2.putText(f,str(i),q,0,.8,(0,0,0),5); cv2.putText(f,str(i),q,0,.8,(80,80,255) if s==0 else (0,255,0),2)
        o.append(f[:230,60:1010])
    cv2.imwrite(f'trk6_{n}.jpg',np.vstack(o))
if __name__=='__main__': run(sys.argv[1])
