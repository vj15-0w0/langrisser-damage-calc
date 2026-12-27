# 起步追蹤第 5 版：用前排兵的實際姿勢與位移曲線當樣板。python trk5.py 場次 → e_場次.json
import sys,cv2,json,numpy as np
from px import load
from trk4 import xy
TM=cv2.matchTemplate; P=60
def cut(g,x,y):
    g=cv2.copyMakeBorder(g,P,P,P,P,cv2.BORDER_REPLICATE); return g[y+P-20:y+P+22,x+P-22:x+P+22]
def track(F,s,i,k):
    X,Y=xy(s,i); ref=min(F,key=lambda z:abs(z[0]-.1))[1]; Ts=[cut(ref,X,Y)]; c=dy=0; o=[]
    for t,g in F:
        b=None
        for T in Ts[:1]+Ts[-3:]:
            m=TM(cv2.copyMakeBorder(g,P,P,P,P,1),T,5); xs=X+k*c+P-22; lo,hi=(xs-9,xs+30) if k>0 else (xs-30,xs+9); y=Y+dy+P-20
            w=m[y-4:y+5,max(0,lo):hi+1]; j=np.unravel_index(w.argmax(),w.shape); z=(float(w.max()),k*(max(0,lo)+j[1]+22-P-X),dy+j[0]-4)
            if b is None or z[0]>b[0]+.0: b=z
        o.append((t,b[1],b[2],b[0])); c,dy=b[1],b[2]; Ts.append(cut(g,X+k*c,Y+dy))
    return o
def start(o): # 位移離開站立位置的時間：用起跑後 4~9 格位移直線回推
    base=np.median([c for t,c,_,_ in o if .25<=t<=.3]); r=[(t,c-base) for t,c,_,_ in o if 8<c-base<110 and t>.25]
    if len(r)<4: return None,base,None
    A=np.polyfit([c for t,c in r],[t for t,c in r],1); return float(A[1]),base,1/A[0]/1.62
def run(n):
    F=[(t,cv2.cvtColor(f,6)) for t,f in load(n,.09,.80)]; res={}; info={}; tr={}
    for s in(0,1):
        k=1-2*s; L=[]
        for a in((8,9) if s==0 else (1,0)):
            o=track(F,s,a,k); d,b,v=start(o); print(n,'左右'[s],a,'前排直接追蹤 起步',d and round(d,3),'速度',v and round(v),'最低分 %.2f'%min(z[3] for z in o)); 
            if d: L.append((d,a,o,b))
        L.sort(key=lambda z:z[0]); d0,a,o,b=L[0]; ld,la,lo,_=L[-1]
        X,Y=xy(s,a); LX,LY=xy(s,la)
        idle=[(t,c,dy,cut(g,LX+k*c,LY+dy)) for (t,g),(_,c,dy,q) in zip(F,lo) if t<ld-.01]
        rn=[(t-d0,c,dy,cut(g,X+k*c,Y+dy)) for (t,g),(_,c,dy,q) in zip(F,o) if t>=d0-.005]
        for i in range(10):
            Xi,Yi=xy(s,i); C={}
            def sc(f,key,tm):
                if (f,key) not in C:
                    _,c,dy,T=tm; g=F[f][1]; x=Xi+k*c-22+P; y=Yi+dy-20+P
                    w=GP[f][max(0,y-7):y+42+7,x-4:x+48]; C[f,key]=float(TM(w,T,5).max()) if w.shape[0]>=42 and w.shape[1]>=44 else 0
                return C[f,key]
            GP=[cv2.copyMakeBorder(g,P,P,P,P,1) for _,g in F] if i==0 else GP
            B=[]
            for d in np.arange(.2,.80,.004):
                v=[]
                for f,(t,g) in enumerate(F):
                    if t<d: j=min(range(len(idle)),key=lambda j:abs(idle[j][0]-t)); v.append(sc(f,j,idle[j]))
                    else:
                        j=min(range(len(rn)),key=lambda j:abs(rn[j][0]-(t-d)))
                        if t-d<=rn[-1][0]+.01: v.append(sc(f,100+j,rn[j]))
                B.append((float(np.mean(v)),float(d),len(v)))
            m=max(B); tp=[z[1] for z in B if z[0]>m[0]-.002]; al=max((z for z in B if abs(z[1]-m[1])>.03),default=(0,0))
            res[f'{s}{i}']=round(float(np.mean(tp)),3) if max(tp)-min(tp)<.03 else round(m[1],3); info[f'{s}{i}']=(round(m[0],2),round(m[0]-al[0],2))
    json.dump(res,open(f'e_{n}.json','w')); json.dump(info,open(f'i_{n}.json','w'))
if __name__=='__main__': run(sys.argv[1])
