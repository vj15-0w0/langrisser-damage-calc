import cv2,numpy as np
R={'LH':(400,735,520,775),'LS':(425,795,545,835),'RH':(660,735,780,775),'RS':(640,795,765,835)}
def mask(c):
    b,g,r=[c[:,:,i].astype(int) for i in range(3)]
    return ((r>150)&(r-b>45)&(g>70)).astype(np.uint8)
def glyphs(c):
    m=mask(c); n,l,s,_=cv2.connectedComponentsWithStats(m,8); o=[]
    for i in range(1,n):
        x,y,w,h,a=s[i]
        if h>=14 and h<=32 and w>=7 and w<=70 and a>40: o.append((x,y,w,h,(l[y:y+h,x:x+w]==i).astype(np.uint8)))
    return sorted(o,key=lambda g:g[0])
def norm(g): return cv2.resize(g.astype(np.float32),(16,24),interpolation=cv2.INTER_AREA)
