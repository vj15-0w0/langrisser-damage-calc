# crop2.py name x0 y0 x1 y1 cols scale t...
import cv2,numpy as np,sys,json
from paths import mkv,js,fit
n=sys.argv[1]; x0,y0,x1,y1,c=map(int,sys.argv[2:7]); s=float(sys.argv[7]); Q=sorted(float(x) for x in sys.argv[8:])
t0=json.load(open(js(n)))['t0']; v=cv2.VideoCapture(mkv(n)); o=[]
while Q:
    ok,f=v.read()
    if not ok: break
    f=fit(f)
    if v.get(0)/1000-t0>=Q[0]-.004: o.append(cv2.putText(cv2.resize(f[y0:y1,x0:x1],None,fx=s,fy=s),f'{Q[0]}',(5,18),0,.6,(0,255,255),2)); Q.pop(0)
while len(o)%c:o.append(o[0]*0)
cv2.imwrite('x.jpg',np.vstack([np.hstack(o[i:i+c]) for i in range(0,len(o),c)]))
