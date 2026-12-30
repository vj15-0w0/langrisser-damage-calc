"""單體攻擊技能的命中時間表（直接讀拆包）：python experiments/skill_times.py [技能名稱…]，不給名稱就印統計。
首段時間＝0.25＋起手 HeroMoveDelay＋吟唱 Time_Sing＋放出 Time_EffCast1＋命中 Time_Hit（秒），與 combat_sim 的 spell() 同一算法。"""
import sys,os,json
from collections import Counter
H=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,H)
def table():
    a,sys.argv=sys.argv,['x']
    import raw_buff as R
    sys.argv=a; d=json.load(open(H+'/../langrisser_calc_data.json',encoding='utf-8'))['skills']; d=d.values() if isinstance(d,dict) else d; out=[]
    for s in d:
        r=R.SK.get(s['id']) if not isinstance(s['id'],str) else R.SK.get(int(s['id']))
        if not r or s.get('is_aoe') or not s.get('is_attack') or not s.get('is_active',True) or not s.get('mult'): continue
        g=lambda k:r.get(k) or 0; f=[g(k)/1000 for k in('HeroMoveDelay','Time_Sing','Time_EffCast1','Time_Hit')]
        out.append(dict(id=s['id'],name=s['name'],mult=s['mult'],type=g('SkillType'),mv=f[0],sing=f[1],cast=f[2],hit=f[3],t=round(.25+sum(f),3),n=g('HitCountMax'),gap=(R.X.as_list(r.get('Time_MultiHit')) or [40])[0]/1000,magic=s.get('is_magic')))
    return out
if __name__=='__main__':
    T=table(); names=sys.argv[1:]
    if names:
        for x in T:
            if x['name'] in names: print(x)
        raise SystemExit
    print('單體攻擊技能',len(T),'個；SkillType',dict(Counter(x['type'] for x in T)))
    V=[x for x in T if x['type']==4]; print('無飛行類',len(V))
    for k,t in(('hit','命中時間 Time_Hit'),('t','首段打到的時間'),('gap','每段間隔'),('n','段數'),('mv','起手'),('sing','吟唱'),('cast','放出')): print(f'  {t}：'+'、'.join(f'{v}秒×{c}' if k!='n' else f'{v}段×{c}' for v,c in Counter(x[k] for x in V).most_common(9)))
