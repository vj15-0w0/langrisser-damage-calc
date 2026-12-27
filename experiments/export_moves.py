# 從拆包表匯出「名稱→招式」查表，給 predict.py 用：python export_moves.py 拆包表資料夾 combat_moves.json
# 拆包表資料夾要有 tables.pkl、t2.pkl、t3.pkl（解析後的 ConfigData 表，暫存檔，不在專案內）
import json,sys,unicodedata
import pickle,os
O=sys.argv[1]+'/'
D={}
for f in('tables.pkl','t2.pkl','t3.pkl'): D.update(pickle.load(open(O+f,'rb'))['T'])
E={k[10:]:{r.get('ID'):r for r in v if isinstance(r,dict)} for k,v in D.items()}
SKI,JOB,SOL,FLY,ARMY=E['SkillInfo'],E['JobInfo'],E['SoldierInfo'],E['FlyObjectInfo'],E['ArmyInfo']
def sd(i):
    s=SKI.get(i)
    if not s: return None
    g=lambda k:s.get(k) or 0
    fl=FLY.get(g('SkillTypeParam1')) or {}
    return dict(id=i,type=s.get('SkillType'),mv=g('HeroMoveDelay'),sing=g('Time_Sing'),cast=g('Time_EffCast1'),m1=g('Time_EffMagic1'),hit=g('Time_Hit'),end=g('Time_End'),n=g('HitCountMax'),ac=g('AttackCount'),dist=g('AttackDistance'),mh=s.get('Time_MultiHit'),v=fl.get('Speed'),tt=fl.get('TrackType'),grav=fl.get('Gravity'),power=s.get('Power'))
JC=E['JobConnectionInfo']; H={}; S={}; K=set()
for h in E['HeroInfo'].values():
    js=[]
    for c in [h.get('JobConnection_ID')]+(h.get('UseableJobConnections_ID') or []):
        j=JC.get(c) or {}; jb=JOB.get(j.get('Job_ID') or j.get('JobID'))
        if not jb or not jb.get('MeleeATK_ID'): continue
        r=[jb['Name'],jb['MeleeATK_ID'],jb.get('RangeATK_ID') or jb['MeleeATK_ID'],int(jb.get('MoveType')==4)]
        if r not in js: js.append(r)
    if js and h.get('Name') and h.get('UseableJobConnections_ID') and h['Name'] not in H: H[h['Name']]=js; K|={x for j in js for x in j[1:3]}
for s in sorted(SOL.values(),key=lambda r:(not r.get('Useable'),-(r.get('Rank') or 0))):
    if s.get('Name') in S or not s.get('MeleeATK_ID'): continue
    S[s['Name']]=[s['MeleeATK_ID'],s.get('RangeATK_ID') or s['MeleeATK_ID'],s.get('MoveSPD_INI'),int(s.get('MoveType')==4),int(bool(s.get('IsMelee')))]; K|=set(S[s['Name']][:2])
A={}
for k in K:
    s=SKI.get(k)
    if not s: continue
    d=sd(k); A[k]=dict(name=s.get('Name'),type=d['type'],mv=d['mv'],sing=d['sing'],cast=d['cast'],hit=d['hit'],end=d['end'],n=d['n'],ac=d['ac'],gap=(d['mh'] or [0])[0],v=d['v'],fly=s.get('SkillTypeParam1') if d['type']==2 else None)
nk=lambda s:unicodedata.normalize('NFKC',s)
H={nk(k):[[nk(j[0])]+j[1:] for j in v] for k,v in H.items()}; S={nk(k):v for k,v in S.items()}
json.dump(dict(heroes=H,soldiers=S,skills=A),open(sys.argv[2],'w',encoding='utf8'),ensure_ascii=False,separators=(',',':'))
print(len(H),len(S),len(A)); 
