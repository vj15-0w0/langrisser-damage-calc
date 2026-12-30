"""夢戰完整部隊交戰模擬第 7 版（計算器「完整部隊交戰」頁有 JS 版，改規則要一起改）。規則、驗證等級與誤差見 docs/battle-formula.md 第 9 節。

時間單位秒，距離為拆包單位。輸入是每下傷害與每隻血量，輸出扣血時間軸與命中次數。
部隊欄位：hp 每隻血量、near/far 近戰與遠程招、t0s 每隻起步時間（省略＝亂數）、spd 移速、flier=1 空中近戰兵、air=1 空中遠程兵、
ss/sh 士兵打兵與打本體、hs/hh 英雄打兵與打本體、hw 英雄普攻、hhp 本體血量、act=0 士兵不出手、
hfly=1 英雄會飛（JobInfo MoveType 4）、ctr2=1 英雄能在隔 2 格時反擊遠程（蘭迪烏斯）、
first=1 先攻、late=1 後攻（雙方抵消後，較慢的一方士兵與英雄都晚 3 秒）。
shield=數值（整隊共用護盾，扣完士兵與本體才掉血）、thorn=.2（反彈 20%：近戰兵打的彈給那隻兵、英雄打的彈給英雄本體；遠程兵未測）、
near 加 mg=1（魔法彈，目標先死會改打別的兵）。只想預測一場請用 predict.py，招式會自動查表。
P0 的 spread、yw、ywg、fin、gapmin、he、hb、pg 是用錄影校出來的，不是拆包資料。檢查方式：python combat_check.py
"""
import random,math
HD=580; DT=1/60; FSD=3.0 # Combat_HeroDistance、每格時間、Combat_FirstStrikeDelay
POS=[(49,0),(152,0),(110,21),(214,21),(71,42),(174,42),(132,63),(234,63),(90,84),(194,84)]
SL=dict(k='slash',reach=40,hit=.35,end=.40,n=2); CH=dict(k='charge',reach=10,hit=.20,end=.666,n=1)
def SH(v): return dict(k='shoot',reach=1200,hit=.42,end=.43,n=2,speed=v)
# 英雄：第一段時間 t（近戰地波另加飛行）、v、n、gap
def wave(mv=.5,cast=.5,v=600,n=20,gap=.04): return dict(t=.25+mv+cast,v=v,n=n,gap=gap)
def javelin(**k): return wave(mv=.3,cast=.7,**k) # 騎兵英雄對空普攻 1032：欄位前置 0.5+0.7 秒，錄影早 0.2 秒（k4、k5 校正，k6 驗證）
def rush(mv=.6,v=500,n=20,gap=.04,reach=80): return dict(t=.25+mv,v=v,n=n,gap=gap,run=1,reach=reach)
def stab(mv=.5,cast=.6,v=500,n=20,gap=.03,reach=130): return dict(t=.25+mv,v=v,n=n,gap=gap,run=1,reach=reach,cast=cast) # 槍兵近戰 1011
def tornado(t=.6,v=500,per=.43): return dict(t=t,v=v,n=20,gap=.05,tor=per)
def assassin(mv=.5,cast=.5,n=20,gap=.0305): return dict(t=.25+mv+cast,v=None,n=n,gap=gap,kill=1) # 刺客普攻 1101：站原地，隨機抽一隻兵砍到死再換；as1～as3、dd01～dd03 錄影找出
def spell(mv=0,sing=1.,cast=.5,hit=0,n=20,gap=.04,target='any'): return dict(t=.25+mv+sing+cast+hit,v=None,n=n,gap=gap,target=target)
P0=dict(spread=0,hard=0,cycle='rand',D=.5,s0=.25,gr=9999,stop=0,rhg=0,gapmin=24,chg=0,yw=3,order='idx',rgap=640,xgap=500,dx=0,he=.04,fly=0,hb=60,rr=0,wr=0,back=0,pg=24,rt=1,rh=1,thru=1,fifo=1,fin=.3,ywg=1,refund=1,rf=1,rs=80,rm=80,cx=0,cxs='gnd',dm=1,dr=0,lk=1,lyw=3,c2='same',lkc=0,chv=400,hr=1,cre=2,rot=1,ywc=1,nr=1,cr=50,hz=0,hv=.9,hR=50,hh_=0,wk=0,ct=1,dk=0,dkc=0,rv=1,rk=1,hm=1,ret=800,mg=1,hk='body',hkl=1,hko=0) # hko=1（候選，預設關）：地波英雄對註定會死的兵每隻最多補 1 下，都補過就打本體，本體還沒掃到就等；隔 2 格也套用。 hk='body',hkl=1（2026-12-27 起預設）：地波英雄跳過丟出當下就註定被隊友飛行武器打死的兵，沒兵可選就打本體；hk='' 是舊規則。 dm=1（2026-12-27 起預設）：小兵選目標時避開英雄已鎖定、會被英雄打死的兵；dm=2 是舊值（連選定後的攻擊也避開），dm=0 不避開。 rv=1（2026-12-27 起預設）：小兵出手前先「預約」傷害，被隊友預約到會死的兵不再選，沒兵可選就打本體；rv=0 是舊規則。rk=1：刺客每段重查目標，hm=1：刺客只看遠程隊友的預約（近戰揮刀不算）。yw=3：遠程兵找最近的，前後列距離乘 3（舊值 16＝優先同一排）。dk=2 是 rv 之前的補丁（自己 2 刀內殺得死的目標不避開英雄），現已不需要，dkc=1 看當下血量、0 看滿血。 wk=1（動作較符合錄影，但 m1、s2 變差、總誤差 80.72→82.16，預設關）：小兵清完後，砍擊兵打地面英雄走過去砍、打會飛的英雄才投擲（m1、n2、o1、p1 對 z1、u3），wk=0 一律投擲（預設）；ct=1：隔 2 格時射程 1 的兵不出手，英雄有 ctr2 才原地投擲（u2），ct=0 不自動處理。hz=1：衝鋒兵全程水平跑、不停（錄影實測，但整體預測沒變好，預設關），hv 跑速倍率、hR 出手距離、hh_ 額外出手延遲；建議 dict(hz=1,cre=0,cr=9999)。fin：近戰兵陣亡後，這麼多秒內該命中的那一下照打
class U: __slots__=('s','i','x','y','hp','left','st','t0','tg','nh','t','cs','sk','td')
def sim(A,B,rng,p=None,ranged=False,T=5.,log=None):
    p={**P0,**(p or {})}; P=(A,B)
    if ranged and p['ct']: P=tuple(q if q['near']['k']=='shoot' else dict(q,near=q['far'],act=1) if q.get('ctr2') and q['far']['k']=='shoot' else dict(q,act=0) for q in P)
    us=[]; adv=lambda q:q.get('first',0)-q.get('late',0); lag=[FSD if adv(P[1-s])>adv(P[s]) else 0 for s in(0,1)]; spread,hard=p['spread'],p['hard']
    for s in(0,1):
        q=P[s]; alive=q.get('alive',range(10)); hps=q.get('hps')
        for i in alive:
            x,y=POS[i]; u=U(); u.s=s;u.i=i;u.x=x if s==0 else HD-x+(p['xgap'] if ranged else p['dx']);u.y=84-y if s and p['rot'] else y # 右方陣形是左方轉 180 度，不是鏡射（錄影量測）；rot=0 是舊的錯誤站位
            u.hp=hps[i] if hps else q['hp']; u.left=(2 if (P[1-s].get('flier') or P[1-s].get('air')) and not q.get('flier') else q['near']['n']) if q.get('act',1) else 0
            u.st='move';u.t0=p.get('s0',.2)+lag[s]+rng.uniform(0,p['D'])+(p['fly'] if q.get('flier') else 0);u.t0=q['t0s'][i] if q.get('t0s') else u.t0;u.tg=None;u.nh=0;u.t=0;u.cs=0;u.sk=None;u.td=9;us.append(u)
    n0=[len(q.get('alive',range(10))) for q in P]
    shd=[q.get('shield',0) for q in P]; hh=[q.get('hhp',1e9) for q in P]; ev=[]; loss=[]; cnt={}
    def rec(s,k,d,t): # s 攻擊方
        cnt[s,k]=cnt.get((s,k),0)+1
        loss.append((t,1-s,'S' if k in('ss','hs') else 'H',d,k))
    def hit(s,e,k,t,me=None): # me：出刀的小兵（反彈用）
        d=P[s][k]
        th=round(P[1-s].get('thorn',0)*d*P[s].get('rth' if k[0]=='h' else 'rts',1)) if (e.hp if e else hh[1-s])>0 else 0; z=min(shd[1-s],d); shd[1-s]-=z; d-=z
        if e: d=min(d,e.hp); e.hp-=d; e.td=t if e.hp<=0<d else e.td
        else: d=min(d,hh[1-s]); hh[1-s]-=d
        rec(s,k,d,t)
        if th and k in('hs','hh'): z=min(th,hh[s]); hh[s]-=z; loss.append((t,s,'H',z,'th'))
        elif th and me is not None and me.hp>0: z=min(th,me.hp); me.hp-=z; me.td=t if me.hp<=0 else me.td; loss.append((t,s,'S',z,'th'))
    def miss(s): cnt[s,'lost']=cnt.get((s,'lost'),0)+1
    hw=[dict(q['hw'],t=q['hw']['t']+lag[s]) if q.get('hw') else None for s,q in enumerate(P)]; t=0
    stk=[None,None]; doom=set(); once=set() # doom：丟出當下就註定會死的目標（hkl、hko 用）；once：(攻方,兵) 地波英雄打過的兵（hko 用）
    seg=[[],[]]; nx=[0,0]; hp0=[0,HD]; run=[0,0]; wp=[0,0]; tou=[{},{}]
    for s in(0,1):
        if hw[s]:
            g=hw[s]['gap']; gs=[g]*hw[s]['n'] if isinstance(g,float) else g+g[-1:]*40; x=hw[s]['t']
            for k in range(hw[s]['n']): seg[s].append((x,)); x+=gs[k]
    dist=lambda u,e: math.hypot(e.x-u.x,e.y-u.y)
    def booked(s,me=None,fl=0): # fl=1 只算已丟出、還在飛的武器 # s 方已出手、還沒打到的傷害，me 是正在選目標的兵；me=None 表示刺客英雄在選
        c={}; ss=P[s]['ss']
        for v in ([] if fl else us):
            if v.s==s and v is not me and v.tg is not None and v.st=='cast' and v.hp>0 and not(me is None and p['hm'] and v.sk['k']!='shoot'): c[id(v.tg)]=c.get(id(v.tg),0)+ss*max(1,v.nh)
        for z in ev:
            if z[1]==s and z[2] is not None: c[id(z[2])]=c.get(id(z[2]),0)+ss
        T=tou[s].get('T')
        if me is not None and T is not None and T!='H': c[id(T)]=1e9 # 隊友不選刺客正在砍的那隻
        return c
    fly=any(q.get('flier') or q.get('air') for q in P); yw=[p['yw'] if fly or q['near']['k']=='shoot' else p['ywc'] if q['near']['k']=='charge' else p['ywg'] for q in P] # 近戰地面兵互打找最近的；遠程兵或有飛兵時優先同一排
    cx=[p['cx'] if p['cxs']=='all' or not q.get('flier') and (p['cxs']=='atk' or not fly) else 0 for q in P] # 候選規則，預設關：目標一死就收刀、不算出手（n2 支持，d1、e1、e3 反對）；gr=64 是「附近沒別人才收刀」
    sel=lambda u,e: math.hypot(e.x-u.x,(e.y-u.y)*yw[u.s])
    if p['lk'] and not fly: # 近戰地面兵互打：開場就依站位鎖定目標（lyw 是高度權重，結果多半是最前排兩隻），目標死了才重選；lk=0 關掉；衝鋒兵不鎖定、移動中隨時找最近的（lkc=0，r1 排除鎖兩隻後設為預設），lkc=1 是舊規則
        for u in us:
            if P[u.s]['near']['k']!='shoot' and (P[u.s]['near']['k']!='charge' or p['lkc']):
                en=[e for e in us if e.s!=u.s]
                if en: u.tg=min(en,key=lambda e:math.hypot(e.x-u.x,(e.y-u.y)*p['lyw']))
    while t<T and not (p.get('stop') and min(hh)<=0):
        t+=DT
        if p['order']=='shuf': rng.shuffle(us)
        dm=set() # 已被英雄撞上、剩下段數足以打死的兵：隊友不再選他當目標（n2 找出、p1 盲測支持）
        if p['dm']:
            for s in(0,1):
                h=hw[s]; k=1-2*s; m=len(seg[s])
                if not h or not m or h['v'] is None or hh[s]<=0: continue
                if h.get('run'): L_=sorted((e for e in us if e.s!=s and e.hp>0 and run[s] and (e.x-hp0[s])*k<=h['reach']+p['dr']),key=lambda e:e.x*k)
                else: L_=sorted((e for e in us if e.s!=s and e.hp>0 and id(e) in tou[s] and isinstance(tou[s][id(e)],tuple)),key=lambda e:tou[s][id(e)])
                for e in L_:
                    m-=math.ceil(e.hp/max(1,P[s]['hs']))
                    if m<0: break
                    if not p['dk'] or math.ceil((e.hp if p['dkc'] else P[e.s]['hp'])/max(1,P[s]['ss']))>p['dk']: dm.add(id(e))
        for u in us:
            if t<u.t0 or u.hp<=0 and not (p['fin'] and u.st=='cast' and u.sk['k']!='shoot' and u.t-u.td<=p['fin']): continue
            q=P[u.s]
            if p['hz'] and u.hp>0 and q['near']['k']=='charge' and (u.st!='move' or u.cs) and not ((P[1-u.s].get('flier') or P[1-u.s].get('air'))): # 衝鋒兵出手後照樣水平往前跑，不停
                k=1-2*u.s; u.x+=k*min(q['spd']*p['hv']*DT,max(0,((HD if u.s==0 else 0)-u.x)*k-30))
            elif p['chv'] and u.hp>0 and u.sk and u.sk['k']=='charge' and u.tg is not None and u.st in('cast','rec') and t<=u.cs+u.sk['end']: # 衝鋒兵打完繼續往前穿過去，最遠到對方英雄面前（速度 SkillTypeParam1=400、動作 0.666 秒；z2 錄影可見）；chv=0 關掉
                k=1-2*u.s; u.x+=k*min(p['chv']*DT,max(0,((HD if u.s==0 else 0)-u.x)*k-30))
            if cx[u.s]==2 and u.st=='cast' and u.sk['k']=='slash' and u.tg and u.tg.hp<=0 and u.hp>0 and t<u.t: u.left+=1; u.st='move' # 目標一死就收刀
            if u.st=='move':
                if u.left<=0: u.st='done'; continue
                en=[e for e in us if e.s!=u.s and e.hp>0 and id(e) not in dm]
                if p['rv'] and en:
                    c_=booked(u.s,u); en=[e for e in en if c_.get(id(e),0)<e.hp]
                    if u.tg is not None and u.tg not in en: u.tg=None
                sk=q['near'] if en or not n0[1-u.s] or p['wk'] and q['near']['k']=='slash' and not P[1-u.s].get('hfly') else q['far'] # 對方開場就沒兵：走過去近戰打本體（h1）；打到一半清完，看對方英雄會不會飛（wk）
                sp=0 if (sk['k']=='shoot' and p.get('shoot0',1)) else spread
                if en:
                    ld={}
                    if sp or hard:
                        for v in us:
                            if v.s==u.s and v is not u and v.hp>0 and v.tg and v.st in('move','cast'): ld[id(v.tg)]=ld.get(id(v.tg),0)+1
                    if hard and sk['k']!='shoot' and u.left<q['near']['n'] and all(ld.get(id(e),0)>=hard for e in en): en=[]; sk=q['far']
                if en:
                    if (p.get('keep') or p['lk']==1 and (q['near']['k']!='charge' or p['lkc']) or p['lk']==2 and u.left==q['near']['n']) and u.tg and u.tg.hp>0 and id(u.tg) not in dm: e=u.tg
                    else: e=min(en,key=lambda e:sel(u,e)+sp*ld.get(id(e),0)+p.get('wl',0)*e.hp/P[e.s]['hp']); u.tg=e
                    d=dist(u,e)
                    wait=(P[1-u.s].get('flier') or P[1-u.s].get('air')) and not q.get('flier') and sk['k']!='shoot' and p.get('wait',1)
                    if wait and p.get('thr',1) and d-p['gapmin']>sk['reach']+p.get('wr',0): sk=q['far']
                    if (d<=p['hR'] if p['hz'] and sk['k']=='charge' and not wait else d-p['gapmin']<=sk['reach']+(p['chg'] if sk['k']=='charge' else 0)+(p.get('wr',0) if wait else 0)): u.st='cast'; u.sk=sk; u.t=t+sk['hit']+(p['he'] if sk['k']!='shoot' else 0)+(p['hh_'] if p['hz'] and sk['k']=='charge' else 0); u.cs=t; u.left=0 if sk['k']=='charge' else u.left-1; u.nh=2 if sk['k']=='charge' else 1
                    elif not wait and p['hz'] and q['near']['k']=='charge' and ((HD if u.s==0 else 0)-u.x)*(1-2*u.s)>30: # 衝鋒兵只水平前進（五場逐隻追蹤：上下只差 1 像素）
                        if not u.cs: u.x+=(1-2*u.s)*q['spd']*p['hv']*DT
                    elif not wait:
                        m=min(q['spd']*DT,d); u.x+=(e.x-u.x)/d*m; u.y+=(e.y-u.y)/d*m
                elif sk['k'] in('slash','charge'): # 沒有投射招：走到英雄面前打
                    hx=HD if u.s==0 else 0
                    if abs(hx-u.x)-60<=sk['reach']: u.tg=None;u.st='cast';u.sk=sk;u.t=t+sk['hit'];u.cs=t;u.left-=1;u.nh=2 if sk['k']=='charge' else 1
                    else: u.x+=math.copysign(q['spd']*DT,hx-u.x)
                else: u.tg=None; u.sk=sk; u.st='cast'; u.cs=t; u.t=t+sk['hit']; u.left-=1; u.nh=1
            elif u.st=='cast' and t>=u.t:
                sk=u.sk
                if sk['k']=='shoot':
                    if u.tg is None: f=max(0,abs((HD if u.s==0 else 0)-u.x)-60)/sk['speed']
                    else: f=max(0,dist(u,u.tg)-p.get('pg',48))/sk['speed']
                    if ranged: f=p['rgap']/sk['speed']
                    ev.append((t+f,u.s,u.tg,u))
                    if u.tg is not None and booked(u.s,None,1).get(id(u.tg),0)>=u.tg.hp: doom.add(id(u.tg))
                elif u.tg is None: hit(u.s,None,'sh',t,u)
                elif sk['k']=='charge':
                    c0=u.tg if p['nr'] else u # 目標已死時，改打離「死掉那隻」最近的人，不是離自己最近的（r2 閃白畫面找出，i1、s2、c3 支持）；nr=0 是舊規則
                    if p['cre'] and u.nh==2 and u.tg.hp<=0 and u.hp>0 and any(e.s!=u.s and e.hp>0 for e in us) and not(p['cre']==2 and any(e.s!=u.s and e.hp>0 and dist(c0,e)<p['cr'] for e in us)): u.left=1; u.sk=None; u.st='move'; continue # 衝到時目標已死：cr 內有人就當場改打，沒有才重新找目標再衝；cre=1 一律重衝、cre=0 從不重衝
                    qq=[e for e in us if e.s!=u.s and e.hp>0 and dist(c0,e)<(p['cr'] if p['nr'] else 130)]
                    e=u.tg if (u.nh==2 or p['c2']=='same') and u.tg.hp>0 else ((min(qq,key=lambda e:dist(c0,e)) if p['c2']=='same' else rng.choice(qq)) if qq else None) # 衝鋒兩下打同一隻，死了才改打最近的（c3、i1、g1、z2）；c2='rand' 是舊規則
                    if e: hit(u.s,e,'ss',t,u)
                    else: miss(u.s)
                    u.nh-=1
                    if u.nh: u.t=t+.05; continue
                elif u.tg.hp>0: hit(u.s,u.tg,'ss',t,u)
                elif cx[u.s] and sk['k']=='slash': # 揮到時目標已死：這一刀作廢、不算出手
                    if cx[u.s]==3: miss(u.s)
                    elif u.hp>0: u.left+=1; u.st='move'; continue
                elif P[u.s].get('flier') and p.get('rt') or p.get('gr'):
                    qq=[e for e in us if e.s!=u.s and e.hp>0 and (p['dm']!=2 or id(e) not in dm) and dist(u,e)<(p.get('rtr',9999) if P[u.s].get('flier') else p['gr'])]
                    if qq: hit(u.s,min(qq,key=lambda e:dist(u,e)),'ss',t,u)
                    elif p.get('rh' if P[u.s].get('flier') else 'rhg') and not any(e.s!=u.s and e.hp>0 for e in us): hit(u.s,None,'sh',t)
                    else:
                        miss(u.s)
                        if p['refund'] and u.hp>0: # 揮到一半對方士兵死光：這一下不算出手，改衝去打本體（m1、g2）
                            u.left+=1
                            if p['refund']==1: u.st='move'; continue
                else: miss(u.s)
                u.st='rec'; c=p['cycle']
                if c=='rand': u.t=u.cs+sk['end']+(rng.uniform(0,p['D']) if sk['k']=='shoot' else p.get('sg',0)+rng.uniform(0,p.get('sD',p['D'])))
                elif c=='hitend': u.t=t+sk['end']
                elif c=='hitrand': u.t=t+sk['end']+rng.uniform(0,p['D'])
                else: u.t=u.cs+max(sk['hit'],sk['end'])
                u.t=max(u.t,t)
            elif u.st=='rec' and t>=u.t: u.st='move'
        for e in[e for e in ev if e[0]<=t]:
            ev.remove(e)
            if e[2] is None: hit(e[1],None,'sh',t,e[3])
            elif e[2].hp>0: hit(e[1],e[2],'ss',t,e[3])
            elif p.get('re',ranged) or p['mg'] and P[e[1]]['near'].get('mg') and any(x.s!=e[1] and x.hp>0 for x in us): # 貼身戰的箭與投擲：目標先死就落空，不改打別人（z3）
                en=[x for x in us if x.s!=e[1] and x.hp>0]
                if en: hit(e[1],min(en,key=lambda x:dist(x,e[2])),'ss',t,e[3])
                else: hit(e[1],None,'sh',t,e[3])
            else: miss(e[1])
        for s in(0,1):
            if hh[s]<=0:
                for e in us:
                    if e.s==s: e.hp=0 # 本體陣亡，剩下的兵一起倒下（k2）
        for s in(0,1):
            h=hw[s]
            if not h: continue
            q=1-2*s
            if h.get('run'):
                if p['ret'] and not seg[s] and run[s] and hh[s]>0: hp0[s]=(max if q>0 else min)((0,HD)[s],hp0[s]-q*p['ret']*DT); continue
                if p['thru'] and run[s] and 'cast' not in h and hh[s]>0: hp0[s]+=q*min(h['v']*DT,max(0,(hp0[1-s]-hp0[s])*q-60)) # 衝鋒英雄邊打邊衝到對方英雄面前（k2、c1、j1）
                if not seg[s] or t<h['t'] or hh[s]<=0: continue
                en=[e for e in us if e.s!=s and e.hp>0]; f=min(en,key=lambda e:e.x*q) if en else None
                d=((f.x if f else hp0[1-s])-hp0[s])*q
                if p['rf'] and P[1-s]['hw'].get('run') and 'cast' not in h if P[1-s].get('hw') else False: # 雙方都是衝鋒英雄（槍兵近戰不算，20 段會一直打最近的兵，r1）：對方英雄也算在碰撞名單，先碰到的先打（n1）
                    R=80 if 'cast' in h else h['reach']; T0=tou[s]
                    for e in en:
                        if id(e) not in T0 and (e.x-hp0[s])*q<=p['rs']: T0[id(e)]=t
                    if hh[1-s]>0 and (hp0[1-s]-hp0[s])*q<=p['rm']: T0.setdefault('H',t)
                    if not T0: hp0[s]+=q*h['v']*DT; continue
                    if not run[s]: run[s]=1; nx[s]=t+h.get('cast',.05)
                    while seg[s] and t>=nx[s]:
                        al=[(T0[id(e)],(e.x-hp0[s])*q,k,e) for k,e in enumerate(us) if e.s!=s and e.hp>0 and id(e) in T0]
                        if 'H' in T0 and hh[1-s]>0: al.append((T0['H'],0,-1,None))
                        if not al: nx[s]=t; break
                        f=min(al,key=lambda z:z[:3])[3]; seg[s].pop(0); nx[s]+=h['gap']; hit(s,f,'hs' if f else 'hh',t)
                    continue
                if not run[s]:
                    if d>(h['reach'] if 'cast' in h else p.get('rr',h['reach'])): hp0[s]+=q*h['v']*DT; continue
                    run[s]=1; nx[s]=t+h.get('cast',.05)
                while seg[s] and t>=nx[s]:
                    en=[e for e in us if e.s!=s and e.hp>0]
                    if p['hr'] and not en and 'cast' not in h and (hp0[1-s]-hp0[s])*q>h['reach']: nx[s]=t; break # 衝鋒英雄要跑到對方英雄面前才打得到本體（m1）；hr=0 關掉
                    seg[s].pop(0); nx[s]+=h['gap']
                    if en: hit(s,min(en,key=lambda e:e.x*q),'hs',t)
                    else: hit(s,None,'hh',t)
                continue
            if h.get('tor'):
                x0=(0,HD)[s]
                if t<=h['t']+DT and not run[s]: run[s]=[[h['t']+k*h['tor'],5,0] for k in range(4)]
                for w in run[s] or []:
                    if not w[1] or t<w[0]: continue
                    en=[e for e in us if e.s!=s and e.hp>0]; pos=(t-w[0])*h['v']
                    if not w[2]:
                        f=min(en,key=lambda e:e.x*q) if en else None
                        lim=((f.x-x0)*q-p['hb']) if f else HD-60
                        if pos>=lim: w[2]=t
                        else: continue
                    while w[1] and t>=w[2]:
                        w[1]-=1; w[2]+=h['gap']; en=[e for e in us if e.s!=s and e.hp>0]
                        if en: hit(s,min(en,key=lambda e:e.x*q),'hs',t)
                        else: hit(s,None,'hh',t)
                continue
            if h.get('kill'): # 刺客英雄：沒被遠程隊友預約到會死的兵裡隨機抽一隻，砍到死或被預約死才換；沒得選就打本體
                while seg[s] and t>=seg[s][0][0]:
                    seg[s].pop(0); K=tou[s]; e=K.get('T')
                    if e is None or e!='H' and (e.hp<=0 or p['rk'] and booked(s).get(id(e),0)>=e.hp):
                        K.pop('T',None); c=booked(s) if p['rv'] else {}
                        e=K['T']=rng.choice([x for x in us if x.s!=s and x.hp>0 and c.get(id(x),0)<x.hp] or ['H'])
                    hit(s,None if e=='H' else e,'hh' if e=='H' else 'hs',t)
                continue
            if h['v'] is None:
                while seg[s] and t>=seg[s][0][0]:
                    seg[s].pop(0); en=[e for e in us if e.s!=s and e.hp>0]
                    if en: hit(s,min(en,key=lambda e:e.x*q) if h.get('target')=='front' else rng.choice(en),'hs',t)
                    else: hit(s,None,'hh',t)
            else:
                L=h['t']; gap=h['gap'] if isinstance(h['gap'],float) else .04; x0=(0,HD)[s]
                if t<L or not seg[s]: continue
                if ranged:
                    if t<L+500/h['v']: continue
                    while seg[s] and t>=nx[s]:
                        en=[e for e in us if e.s!=s and e.hp>0 and not(p['hko'] and id(e) in doom and (s,id(e)) in once)]; seg[s].pop(0); nx[s]=(nx[s] or t)+gap
                        f=min(en,key=lambda e:e.x*q) if en else None; once.add((s,id(f))); hit(s,f,'hs' if f else 'hh',t)
                    continue
                old=wp[s]; wp[s]=min((t-L)*h['v'],HD-60); T0=tou[s]
                for e in us:
                    if e.s!=s and e.hp>0 and id(e) not in T0:
                        z=(e.x-x0)*q
                        if z<=wp[s]+p['hb'] and (z>=old-p.get('back',0) or old==0): T0[id(e)]=(t,z)
                hz=(hp0[1-s]-x0)*q-(P[1-s].get('hoff',60) if hp0[1-s]==(0,HD)[1-s] else 0)
                if hz<=wp[s]+20: T0.setdefault('H',(t,hz))
                if t<nx[s] or not T0: continue
                nx[s]=max(nx[s],t-DT)
                while seg[s] and t>=nx[s]:
                    c=[((e.x-x0)*q,k,e) for k,e in enumerate(us) if e.s!=s and e.hp>0 and id(e) in T0]
                    if 'H' in T0 and hh[1-s]>0: c.append((hz,-1,None))
                    if not c: break
                    kk=lambda z:T0[id(z[2]) if z[2] else 'H']
                    if p.get('hk'): # 地波英雄跳過已被隊友飛行武器預約打死的兵；全被預約時 body 打本體（預設）、wait 這段不打、front 照舊；hk='' 關閉
                        BK=booked(s,None,0 if p.get('hkc') else 1); so=[z for z in c if z[2] is not None]; H_=[z for z in c if z[2] is None]
                        fr=[z for z in so if (id(z[2]) not in doom if p.get('hkl') else BK.get(id(z[2]),0)<z[2].hp)] # hkl=1：是否必死只在武器丟出時判斷，之後不重算
                        kp=[z for z in so if z[2] is stk[s]] if p.get('hks') else [] # hks=1：只在換目標時檢查，選定後打到死
                        if p['hko']:
                            c=[z for z in so if id(z[2]) not in doom or (s,id(z[2])) not in once]+H_
                            if not c: nx[s]=t+DT/2; break
                        elif kp: c=kp
                        elif fr or H_ and (not so or kk(H_[0])<min(map(kk,so))): c=fr+H_
                        elif p['hk']=='wait': nx[s]=t+DT/2; break
                        elif p['hk']=='body': c=H_ or so
                        else: c=so
                    f=min(c,key=kk if p['fifo'] else lambda z:z[:2])[2]; stk[s]=f; once.add((s,id(f)))
                    seg[s].pop(0); nx[s]+=gap; hit(s,f,'hs' if f else 'hh',t)
    for s in(0,1): cnt['hp',s]=[round(u.hp) for u in us if u.s==s] # 結束時每隻剩多少
    return loss,cnt
