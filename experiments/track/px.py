import sys,os
sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),'../hpread')); sys.path.insert(0,os.path.join(os.path.dirname(os.path.abspath(__file__)),'..'))
from paths import mkv,js
import cv2,json,numpy as np,itertools,os
def load(n,a=-.2,b=1.05):
    t0=json.load(open(js(n)))['t0'];v=cv2.VideoCapture(mkv(n));o=[]
    while 1:
        ok=v.grab(); t=v.get(0)/1000-t0
        if not ok or t>b: break
        if t>=a:
            f=v.retrieve()[1]; o.append((t,f[300:620,60:1130]))
    return o
if __name__=='__main__':
    F={n:[(t,cv2.resize(cv2.cvtColor(f,6),None,fx=.5,fy=.5).astype(np.float32)) for t,f in load(n)] for n in('r1','r2','r3')}
    for a,b in itertools.combinations(F,2):
        print(a,b)
        for ta in(.0,.2,.3,.4,.5,.6,.7):
            fa=min(F[a],key=lambda z:abs(z[0]-ta))[1]
            c=[(float(np.abs(fa-fb).mean()),round(t-ta,3)) for t,fb in F[b] if abs(t-ta)<.12]
            same=[float(np.abs(fa-fb).mean()) for t,fb in F[a] if .012<abs(t-ta)<.06]
            print(ta,'最小差',min(c,default=None),'自己隔1~3格',min(same,default=None))
