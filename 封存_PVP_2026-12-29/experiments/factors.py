"""單體技能打本體的段數受什麼影響：每次只改一個因素，其餘固定，看英雄 20 段裡打到本體的中位數。
python experiments/factors.py　基準：無飛行技能（拆包 SkillType 4，佔單體技能 84%），隨機打活兵；雙方近戰兵、士兵血 1500。
這是現行模擬器的推算，不是實測。
"""
import sys,os,random,statistics as st
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
from combat_sim import sim,SL,CH,SH,spell,P0
def run(t=1.75,gap=.03,seg=3,ally=3,anear=SL,foe=4,fnear=SL,spd=400,fspd=400,dead=0,first=0,ranged=False,rv=1,n=120):
    H=1500; k=lambda s:H/s+1; hw=dict(t=t,v=None,n=20,gap=gap,target='any')
    A=dict(hp=H,near=anear,far=SH(500),spd=spd,ss=k(ally),sh=100,hs=k(seg),hh=100,hhp=1e6,hw=hw,first=first)
    B=dict(hp=H,near=fnear,far=SH(500),spd=fspd,ss=k(foe),sh=10,hs=10,hh=10,hhp=1e6,hw=dict(hw,t=9))
    if dead: B['alive']=list(range(10-dead))
    R=[]
    for i in range(n): R.append(sum(1 for x in sim(A,B,random.Random(i),dict(P0,rv=rv),ranged=ranged,T=8)[0] if x[1]==1 and x[2]=='H' and x[4]=='hh'))
    return st.median(R)
C=[('技能出手時間（秒）','t',(1.0,1.5,2.0,2.5)),('每段間隔（秒）','gap',(.02,.03,.04,.06)),('英雄幾段打死一隻','seg',(1,2,3,4,6)),
('我方士兵幾刀打死一隻','ally',(1,2,3,4,99)),('我方士兵招式','anear',(SL,CH,SH(500),SH(1000))),('對方士兵幾刀打死我方一隻','foe',(1,2,4,99)),('對方士兵招式','fnear',(SL,CH,SH(500))),
('我方士兵移動速度','spd',(300,400,600)),('對方士兵移動速度','fspd',(300,400,600)),('對方開打前少幾隻','dead',(0,2,4,6)),('我方先攻','first',(0,1)),('隔 2 格','ranged',(False,True))]
if __name__=='__main__':
    print('基準',run())
    for name,k,vs in C: print(f'{name}：'+'、'.join(f"{v['k']+(str(v.get('speed','')) if v['k']=='shoot' else '') if isinstance(v,dict) else v}→{run(**{k:v}):g}" for v in vs))
