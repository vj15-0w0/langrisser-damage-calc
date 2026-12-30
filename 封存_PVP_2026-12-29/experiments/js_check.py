"""確認 PVP 頁（pvp_template.html 的 simulateBattle）與 combat_sim.py 結果相同。改分配規則後必跑。
python experiments/js_check.py 輸出.html，再用瀏覽器開該檔看結果。用同一組亂數，比對四個損血與八個命中次數。
"""
import sys,os,json,math,types; sys.dont_write_bytecode=True
D=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,D)
from concurrent.futures import ProcessPoolExecutor
import combat_sim as K, combat_check as C, night_check as N, compare as CP
K.math=types.SimpleNamespace(**{k:getattr(math,k) for k in('ceil','copysign','floor')},hypot=lambda a,b:math.sqrt(a*a+b*b)) # JS 端用 sqrt，避免最後一位小數不同
class R: # 與 JS 的 btRandom 相同
    def __init__(s,seed): s.a=seed&0xffffffff
    def random(s):
        M=0xffffffff; s.a=(s.a+0x6D2B79F5)&M; a=s.a; x=((a^(a>>15))*(1|a))&M; x=((x+(((x^(x>>7))*(61|x))&M))&M)^x; return ((x^(x>>14))&M)/4294967296
    def uniform(s,a,b): return a+(b-a)*s.random()
    def choice(s,l): return l[math.floor(s.random()*len(l))]
B={**C.B,**N.N,**{k:v[0] for k,v in CP.EXTRA.items()}}
for n,(L,Q,r) in list(B.items())[::4]: # 加上隔 2 格、護盾、反彈、先後攻的變化
    B[n+'_far']=(L,Q,1); B[n+'_sh']=(dict(L,shield=3000,thorn=.2),dict(Q,first=1),0); B[n+'_th']=(dict(L,late=1),dict(Q,thorn=.15,shield=900),0); B[n+'_far2']=(L,dict(Q,ctr2=1),1)
def job(n):
    L,Q,r=B[n]; o=[]
    for i in range(8):
        l,c=K.sim(L,Q,R(500+i),ranged=bool(r),T=8)
        o.append([sum(z[3] for z in l if (z[1],z[2])==k) for k in((0,'S'),(0,'H'),(1,'S'),(1,'H'))]+[c.get((s,k),0) for s in(0,1) for k in('ss','sh','hs','hh')])
    return n,o
def js(q):
    q=dict(q)
    for k in('hps','t0s'):
        if q.get(k): q[k]={str(a):b for a,b in (q[k].items() if isinstance(q[k],dict) else enumerate(q[k]))}
    if q.get('alive') is not None: q['alive']=list(q['alive'])
    return q
PAGE='''<!doctype html><meta charset=utf8><title>模擬器比對</title><body><pre id=o>計算中</pre><script>%s</script><script>
const X=%s;let bad=[],n=0;
for(const c of X)c.o.forEach((o,i)=>{const r=simulateBattle(c.L,c.R,btRandom(500+i),c.r,8),v=[...r.loss,...r.hits];n++;if(v.some((x,j)=>Math.abs(x-o[j])>1e-6))bad.push(c.n+' 第 '+i+' 次');});
o.textContent=n+' 場，不同 '+bad.length+' 場'+(bad.length?'\\n'+bad.slice(0,30).join('\\n'):'，結果一致');</script></body>'''
if __name__=='__main__':
    if len(sys.argv)<2: sys.exit(__doc__)
    h=open(os.path.join(D,'..','pvp_template.html'),encoding='utf8').read().replace('\r\n','\n')
    a,b=h.index('  // ---------------- 完整部隊交戰模擬'),h.index('  const btRandom = seed'); s=h[a:h.index('\n',b)]
    with ProcessPoolExecutor(6) as ex: o=dict(ex.map(job,B,chunksize=4))
    X=json.dumps([dict(n=n,L=js(B[n][0]),R=js(B[n][1]),r=bool(B[n][2]),o=o[n]) for n in B])
    open(sys.argv[1],'w',encoding='utf8').write(PAGE%(s,X)); print(len(B),'組，用瀏覽器開',sys.argv[1])
