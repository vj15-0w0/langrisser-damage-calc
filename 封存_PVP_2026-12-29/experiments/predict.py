"""部隊互打預測：給雙方陣容與每下傷害，算出四個損血（士兵、本體）的中位數與 5～95% 範圍。

  python predict.py 左方 右方 [隔2格] [次數=300]
  左方（進攻方）、右方的寫法，用 / 分開：
    英雄/兵種/本體血量/士兵總血量/兵打兵/兵打本體/英雄打兵/英雄打本體[/選項...]
  選項：先攻、後攻、不還手、兵不出手、反擊遠程（隔 2 格也能還手的地面英雄，如蘭迪烏斯）、
        職業=名稱（普攻依職業不同時指定）、護盾=3154（整隊共用）、反彈=20、兵剩=10450（開打前已受傷時的士兵剩餘總血，士兵總血量仍填滿血）

例：python predict.py 艾爾文/獨角獸/21038/13130/1512/1294/1242/822/先攻 古恩/暗黑衛隊/19066/19450/1/1/1/1

每下傷害填遊戲裡實際的數字（士兵每人出 2 下、英雄 20 段，衝鋒兵一次撞 2 下）。普攻與兵種的出手方式查 combat_moves.json（拆包匯出）。
只支援普攻；技能沒有收。準確度與沒把握的情況見 docs/battle-formula.md 第 9 節。
"""
import difflib,json,os,random,sys,unicodedata
from combat_sim import *
M=json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'combat_moves.json'),encoding='utf8'))
MEASURED={1021,1011,1012,1031,1032,1041,1061,1071,1072,1082,1083,1084,1097,1101}
def attack(i,warn):
    a=M['skills'].get(str(i)); i%=10000 # 961031 這類角色專用版，動作與 1031 相同
    if not a: raise SystemExit(f'招式 {i} 查不到')
    if i not in MEASURED: warn.append(f"英雄普攻「{a['name']}」沒有實測過，時間照拆包欄位推")
    s={k:a[k]/1000 for k in('mv','sing','cast','hit','gap')}; n=max(1,a['n'])*max(1,a['ac'])
    if i==1011: return stab()
    if i==1032: return javelin()
    if i==1101: return assassin()
    if i==1041: return tornado()
    if a['type']==3: return rush(mv=s['mv'])
    if a['type']==2 and a['ac']==1: return wave(mv=s['mv'],cast=s['cast'],v=a['v'],gap=s['gap'] or .04)
    if a['type']==2: return dict(t=.25+s['mv']+s['sing']+s['cast']+s['hit']+.6,v=None,n=n,gap=a['end']/1000/2,target='front')
    return spell(mv=s['mv'],sing=s['sing'],cast=s['cast'],hit=s['hit'],n=n,gap=s['gap'] or .04)
def alike(x,d): return difflib.get_close_matches(x,d,6,.3) or sorted(k for k in d if set(k)&set(x))[:8]
def soldier(i):
    a=M['skills'][str(i)]
    if a['type']==1: return SL
    if a['type']==3: return CH
    return dict(SH(a['v'] or 500),mg=int(a['fly']==212)) # 212 是魔法彈，目標先死會改打別的兵
def parse(t):
    f=[unicodedata.normalize('NFKC',x).strip() for x in t.split('/')]
    if len(f)<8: raise SystemExit('欄位不足：'+t+'\n'+__doc__)
    opt={}
    for o in f[8:]: k,_,v=o.partition('='); opt[k]=v or 1
    bad=set(opt)-{'先攻','後攻','不還手','兵不出手','反擊遠程','職業','護盾','反彈','兵剩'}
    if bad: raise SystemExit('看不懂的選項：'+'、'.join(bad))
    return f[:2],[float(x) for x in f[2:8]],opt
def build(texts,ranged,warn):
    raw=[parse(t) for t in texts]; job=[]; so=[]
    for (h,s),_,o in raw:
        js=M['heroes'].get(h)
        if not js: raise SystemExit(f'找不到英雄「{h}」，相近的有：'+'、'.join(alike(h,M['heroes'])))
        if s and s!='無' and s not in M['soldiers']: raise SystemExit(f'找不到兵種「{s}」，相近的有：'+'、'.join(alike(s,M['soldiers'])))
        if '職業' in o:
            js=[j for j in js if j[0]==o['職業']]
            if not js: raise SystemExit(f"{h} 沒有職業「{o['職業']}」，有："+'、'.join(j[0] for j in M['heroes'][h]))
        if len({tuple(j[1:]) for j in js})>1: warn.append(f"{h} 不同職業普攻不同（"+'、'.join(f"{j[0]}={M['skills'][str(j[1])]['name']}" for j in js)+f'），這次用 {js[-1][0]}，要換請加「職業=」')
        job.append(js[-1]); so.append(M['soldiers'].get(s))
    P=[]
    for k in(0,1):
        (h,s),(hhp,shp,ss,sh,hs,hh),o=raw[k]; e=so[1-k]; air=e[3] if e else job[1-k][3]
        i=job[k][2 if ranged or air else 1]; q=dict(ss=ss,sh=sh,hs=hs,hh=hh,hhp=hhp,hw=None if '不還手' in o else attack(i,warn),hfly=job[k][3])
        if ranged and '不還手' not in o and M['skills'][str(job[k][1])]['type'] in(1,3) and k==1 and '反擊遠程' not in o: q['hw']=None; warn.append(f'{h} 是近戰英雄，隔 2 格當成不還手；會還手請加「反擊遠程」')
        n=10
        if so[k]:
            a,b,spd,fl,_=so[k]; near,far=soldier(a),soldier(b); q.update(hp=shp/10,near=near,far=far,spd=spd)
            if fl: q['air' if near['k']=='shoot' else 'flier']=1
            if fl and near['k']!='shoot': q['far']=near
        else: n=0; q.update(hp=1,near=SL,far=SH(500),spd=400)
        if not n: q['alive']=[]
        elif '兵剩' in o: # 預先受傷時由編號後面的兵先倒，最後一隻可能殘血（錄影判讀的既有慣例）
            r=float(o['兵剩']); m=min(10,math.ceil(r/q['hp']-1e-9)); q['alive']=range(m); q['hps']={i:q['hp'] for i in range(m)}
            if m: q['hps'][m-1]=r-q['hp']*(m-1)
        if '兵不出手' in o: q['act']=0
        if '反擊遠程' in o: q['ctr2']=1
        if '先攻' in o: q['first']=1
        if '後攻' in o: q['late']=1
        if '護盾' in o: q['shield']=float(o['護盾'])
        if '反彈' in o: q['thorn']=float(o['反彈'])/100
        P.append(q)
    return P,[M['skills'][str(j[2 if ranged or (so[1-k][3] if so[1-k] else job[1-k][3]) else 1])]['name'] for k,j in enumerate(job)]
def predict(P,ranged=False,n=300,seed=0):
    """回傳 n 次模擬的 [左兵,左本體,右兵,右本體] 損血與命中次數"""
    out=[]; hit=[]
    for i in range(n):
        loss,c=sim(P[0],P[1],random.Random(seed+i),ranged=ranged,T=8)
        out.append([sum(z[3] for z in loss if (z[1],z[2])==k) for k in((0,'S'),(0,'H'),(1,'S'),(1,'H'))])
        hit.append([c.get((s,k),0) for s in(0,1) for k in('ss','sh','hs','hh')])
    return out,hit
def pct(v,q): v=sorted(v); return v[min(len(v)-1,int(q*len(v)))]
def main(a):
    ranged='隔2格' in a; n=next((int(x[3:]) for x in a if x.startswith('次數=')),300); a=[x for x in a if '/' in x]
    if len(a)!=2: raise SystemExit(__doc__)
    warn=[]; P,mv=build(a,ranged,warn); out,hit=predict(P,ranged,n); nm=[x.split('/')[:2] for x in a]
    print(f"{nm[0][0]}＋{nm[0][1]}（{mv[0]}）→ {nm[1][0]}＋{nm[1][1]}（{mv[1]}），{'隔 2 格' if ranged else '貼身'}，模擬 {n} 次")
    for w in dict.fromkeys(warn): print('  注意：'+w)
    tot=[x for q in P for x in (sum(q['hps'].values()) if 'hps' in q else q['hp']*len(q.get('alive',range(10))),q['hhp'])]
    for k,t in enumerate(('左 士兵','左 本體','右 士兵','右 本體')):
        v=[o[k] for o in out]; m=pct(v,.5); print(f'{t}  總血 {tot[k]:7.0f}  損血 {m:7.0f}（{pct(v,.05):.0f}～{pct(v,.95):.0f}）  剩 {max(0,tot[k]-m):7.0f}  死光機率 {sum(x>=tot[k]-.5 for x in v)/n:4.0%}')
    print('括號是模擬 5～95% 範圍，實測只包住約 7～9 成，偏窄；抓誤差請用中位數 ±10% 總血（盲測約 9 成落在裡面）')
    h=[pct([z[k] for z in hit],.5) for k in range(8)]
    for s in(0,1): print(f"{'左右'[s]}方出手（中位數） 兵打兵 {h[4*s]}、兵打本體 {h[4*s+1]}、英雄打兵 {h[4*s+2]}、英雄打本體 {h[4*s+3]}")
if __name__=='__main__': main(sys.argv[1:])
