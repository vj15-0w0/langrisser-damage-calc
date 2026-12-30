"""錄影與血量 json 的位置：目前資料夾有就用，沒有就找「文件/夢戰錄影」與 experiments/battles"""
import os
V=os.path.expanduser('~/Documents/夢戰錄影'); B=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),'battles')
def _f(n,d):
    p=n if os.path.exists(n) else os.path.join(d,n)
    if not os.path.exists(p): raise SystemExit('找不到 '+n)
    return p
def mkv(n): return _f(n+'.mkv',V)
def js(n): return _f(n+'.json',B)

def fit(f,cy=536.5):
    """戰鬥畫面依視窗寬度等比縮放、上下置中；寬度不是 1184 時放回 1184 的座標，判讀位置才對得上"""
    h,w=f.shape[:2]
    if w==1184: return f
    import cv2,numpy as np
    k=1184/w; return cv2.warpAffine(f,np.float32([[k,0,0],[0,k,cy-k*cy]]),(1184,1040),flags=cv2.INTER_CUBIC)
