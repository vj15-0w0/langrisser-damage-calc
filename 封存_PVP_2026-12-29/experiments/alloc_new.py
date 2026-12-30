"""獨立場次的分配成績：dc～dl 是分配規則定案（2026-12-27）之後才錄的，用目前的每下傷害重算，和錄影比損血。
python experiments/alloc_new.py　約 30 秒。每下傷害是修正後的值（看過答案），分配規則沒有拿這些場次調過。
"""
import re,json,glob,os,sys,subprocess
from concurrent.futures import ThreadPoolExecutor
R=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP={'dk1':'被護衛攔走，場景是錯的對象'}
FIX={('dc5','守本體'):(6413,'逐格看 15604→9191'),('de2','守本體'):(5432,'血量讀錯'),('dg2','攻本體'):(2372,'血量讀錯'),('dj3','攻本體'):(0,'血量讀錯'),
     ('dk2','攻士兵'):(7993-7314,'讀數從固傷後開始'),('dk2','守本體'):(0,'血量讀錯'),('dh1','攻士兵'):(None,'對手被降攻，場景沒寫'),
     ('dj3','守本體'):(None,'初始職業魔術師，計算器沒收，招式不同；當時手動算 5057／4620 算中')}
def one(f):
    n=os.path.basename(f)[:-4]; t=subprocess.run([sys.executable,os.path.join(R,'experiments/dmgcheck/check.py'),f],capture_output=True,encoding='utf8',cwd=R).stdout
    d=json.load(open(os.path.join(R,'experiments/battles',n+'.json'),encoding='utf8')); act={}
    P=re.findall(r'  (攻|守) (士兵|本體)  (\d+)（(\d+)～(\d+)）／(\d+)',t); pool={p[0]+p[1]:int(p[5]) for p in P}
    for c,(_,a) in d['first'].items():
        e=[x for x in d['ev'] if x[1]==c]; act[c]=(a,e[-1][3] if e else a)
    s=open(f,encoding='utf8').read(); full={}
    for w,b in zip('攻守',re.split(r'\n守=',s,maxsplit=1)):
        for k,q in (('士兵',r'^士兵血量=\d+/(\d+)'),('本體',r'^血量=\d+/(\d+)')):
            g=re.search(q,b,re.M)
            if g: full[w+k]=int(g[1])
    m=min(({'L':'攻','R':'守'},{'L':'守','R':'攻'}),key=lambda m:sum(abs(pool.get(m[c[0]]+('本體' if c[1]=='H' else '士兵'),0)-v[0]) for c,v in act.items()))
    out=[]
    for w,k,med,_,_,tot in P:
        key=w+k; c=next((c for c in act if m[c[0]]==w and (c[1]=='H')==(k=='本體')),None); real=act[c][0]-act[c][1] if c else None
        if (n,key) in FIX: real=FIX[n,key][0]
        if real is None or (not real and not int(med)): continue
        out.append((key,int(med),real,(int(med)-real)/full.get(key,int(tot))*100))
    return n,out
if __name__=='__main__':
    F=[f for f in sorted(glob.glob(os.path.join(R,'experiments/scenes/*.txt'))) if os.path.basename(f)[:-4] not in SKIP]
    with ThreadPoolExecutor(6) as ex: L=list(ex.map(one,F))
    A=[(n,*x) for n,o in L for x in o]; bad=[x for x in A if abs(x[4])>10]
    print(len(F),'場；算中',len(A)-len(bad),'/',len(A),'；全中',sum(all(abs(x[3])<=10 for x in o) for _,o in L),'場')
    for x in bad: print('  沒中',x[0],x[1],f'估 {x[2]}／實 {x[3]}（{x[4]:+.0f}%）')
