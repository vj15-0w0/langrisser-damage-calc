"""查拆包原始效果：python experiments/raw_buff.py 團結的意志 "[SP] 近衛步兵" ...（技能、天賦、裝備特效、士兵名稱，完全相同才算）
看 Property 的 Hero2／Soldier2 分辨給英雄或士兵；Super…RecvMul 是獨立相乘的減傷；天賦有 3～6 星四個階段。
第一次會讀遊戲檔（約 1 分鐘），之後用暫存。只讀遊戲資料檔，不碰執行中的遊戲。"""
import sys,pickle,os,tempfile
sys.path.insert(0,os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import extract_game_data as X
from pathlib import Path
P=os.path.join(tempfile.gettempdir(),'langrisser_raw.pkl')
if os.path.exists(P): T,en=pickle.load(open(P,'rb'))
else:
    d=Path('C:/Users/vj/Desktop/LangrisserPC/client/Langrisser_Data'); sc,en=X.build_descriptor_schema((d/'il2cpp_data/Metadata/global-metadata.dat').read_bytes()); raw={}
    for bp in X.find_latest_config_bundles(d):
        for _,nd in X.read_bundle(bp.read_bytes()):
            if len(nd)<20: continue
            for o in X.read_serialized_file_objects(nd):
                n,r=X.read_table_monobehaviour(o)
                if n in X.NEEDED_TABLES and r: raw[n]=r
    T={n:[X.decode_message(r,n,sc) for r in v] for n,v in raw.items()}; pickle.dump((T,en),open(P,'wb'))
ix=lambda n:{r['ID']:r for r in T.get(n,[]) if 'ID' in r}
SK,BF,SO,EQ,TT,TL,HE=[ix('ConfigData'+n) for n in('SkillInfo','BuffInfo','SoldierInfo','EquipmentInfo','TrainingTechInfo','TrainingTechLevelInfo','HeroInfo')]
pm=en.get('PropertyModifyType',{})
def buff(b,dep=0,seen=None):
    seen=seen or set(); r=BF.get(b)
    if not r or b in seen or dep>3: return
    seen.add(b); print('   '*dep+'  B',b,{k:(pm.get(v,v) if k.startswith('Property') and k.endswith('ID') else v) for k,v in r.items() if k not in('ID','Icon','Name','EffectName','Desc','Description') and v not in(0,'',None,[],False)}, r.get('Name',''))
    for k,v in r.items():
        if 'Buff' in k or k.startswith('Param'):
            for y in X.as_list(v):
                try: y=int(y)
                except: continue
                if y in BF and y>1000 and y!=10000: buff(y,dep+1,seen)
def skill(i,t=''):
    s=SK.get(i,{}); print('\n#',t,i,s.get('Name'),X.strip_tags(s.get('Desc') or s.get('Description') or '')[:160]); 
    for b in X.as_list(s.get('PassiveBuffs_ID')): buff(b)
if __name__=='__main__':
    for n in sys.argv[1:]:
        ids=[i for i,s in SK.items() if s.get('Name')==n]+[X.as_list(s.get('Skills_ID'))[-1] for i,s in SO.items() if X.as_list(s.get('Skills_ID')) and i<6300 and ('[SP] ' if i>=5000 else '')+(s.get('Name') or '')==n]
        for i in dict.fromkeys(ids): skill(i,n)
        if not ids: print('找不到',n)
