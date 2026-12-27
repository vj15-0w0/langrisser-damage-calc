"""盲測 hko 候選規則（註定會死的兵每隻最多補 1 下）：隔 2 格打蘭迪烏斯，看他反擊的 20 下怎麼分。預測寫定用，開打後不改。
python blind_ho.py [步兵每把倍率=1] [蘭迪烏斯倍率=1] [對手倍率=1]
"""
import sys,random
import predict as P
from combat_sim import sim
f,g,e=[float(x) for x in sys.argv[1:4]]+[1.]*(3-len(sys.argv[1:4]))
# 蘭迪烏斯旁邊 1 格有友軍、雙方生命 +100% 的估值。名稱：(對手 本體血 兵血 兵打兵 兵打本體 英打兵 英打本體)，(蘭迪烏斯 同順序)
S={'ho1':('亞妮艾絲/大精靈',(16513,9800,110,57,343,394),'蘭迪烏斯/近衛步兵',(18929,16670,649,587,194,173)),
   'ho2':('亞妮艾絲/暗精靈射手',(16513,10380,296,261,299,365),'蘭迪烏斯/高地勇士',(18929,14890,671,617,232,217))} # 2026-12-27 開打前依戰前預覽更新；第一版（塞貝莉雅、皇家騎士）見 blind_2026-12-27.md
R=[('現行',{}),('補1下',dict(hko=1))]
def run(n,p,N=300,M=sim):
    a,x,b,y=S[n]; w=[]; t=lambda q,v,k,h:f'{q}/{v[0]}/{v[1]}/{v[2]*k:.0f}/{v[3]*k:.0f}/{v[4]*h:.0f}/{v[5]*h:.0f}'
    X,mv=P.build([t(a,x,e,e)+'/職業=聖者',t(b,y,f,g)+'/反擊遠程/職業=大元帥'],True,w); o=[]
    for i in range(N):
        l=M(X[0],X[1],random.Random(60000+i),p,ranged=True,T=8)[0]
        o.append([sum(z[4]==k and z[1]==0 for z in l) for k in('ss','hs','hh')]+[sum(z[3] for z in l if z[1]==s and (z[2]=='S')==q) for s,q in((0,True),(0,False),(1,True),(1,False))])
    return [sorted(v) for v in zip(*o)],mv,w
if __name__=='__main__':
    for n in S:
        for k,(r,p) in enumerate(R):
            q,mv,w=run(n,p); s=lambda v:f'{v[150]:.0f}（{v[15]:.0f}～{v[284]:.0f}）'
            if not k: print(n,S[n][0],'→',S[n][2],mv,w or '')
            print(f'  {r}：蘭迪烏斯打兵 {s(q[1])}、打本體 {s(q[2])} 下，步兵命中 {s(q[0])}；損血 對手兵 {s(q[3])}、對手本體 {s(q[4])}、步兵 {s(q[5])}、蘭迪烏斯 {s(q[6])}')
