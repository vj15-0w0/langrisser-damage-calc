"""audit_findings.json 的待查項目自動比對目前資料：python experiments/dmgcheck/audit_match.py [--寫入]
分類：已收、漏收（附拆包路徑原因）、只影響範圍傷害或暴擊、要先有狀態、拆包無此值"""
import collections, json, re, sys
sys.path[:0] = ['experiments/dmgcheck', 'experiments', '.']; sys.dont_write_bytecode = True
import full_audit as F, decode_fx as D, battle_fx as X
P = 'experiments/dmgcheck/audit_findings.json'; A = json.load(open(P, encoding='utf8')); G = F.G; M = G['mechanics']; BFX = G['battle_fx']; L = F.X.as_list
d = D.Decoder(F.SK, F.BF, F.pm); H = {h['name']: h for h in G['heroes']}; EQ = {e['id']: e for e in G['equips']}
RECV = re.compile(r'(Hero|Soldier)2_(DFMul|MagicDFMul|AllMul|PsyDmgRecvMul|MagicDmgRecvMul|SuperPsyDmgRecvMul|SuperMagicDmgRecvMul|RangeDmgRecvMul|RecvBFSkillDmgMul|RecvCriticalRateAdd|RecvCriticalDmgAdd)$')
def sid(r):
    i = r['id']
    return next((x[0] for t, n, x, _, _ in F.src if n == r['name'] and t == ('天賦' if r['來源'][0] == 't' else '裝備' if r['來源'][0] == 'e' else '技能')), i if i in F.SK else None)
def walk(b, path=(), seen=()):
    x = F.BF.get(b)
    if not x or b in seen or len(seen) > 6: return
    t = x.get('BuffType'); own = [(m[1], m[2], x.get(f'Property{i}_Value')) for i in range(1, 6) for m in [RECV.search(str(F.pm.get(x.get(f'Property{i}_ID'), '')))] if m]
    yield path + (t,), own, x
    for p in range(1, 8):
        for k in L(x.get(f'BuffTypeParam{p}')):
            if isinstance(k, int) and k > 10000 and k in F.BF: yield from walk(k, path + (t,), seen + (b,))
NAME = {e['name']: e['id'] for e in G['equips']}
def eid(r): return r['id'] if r['id'] in EQ and EQ[r['id']]['name'] == r['name'] else NAME.get(r['name'], r['id'])
def fx(r):
    k = r['來源'][0]; i = str(eid(r) if k == 'e' else r['id'])
    if k == 't': h = H.get(r['name']) or {}; return sum((x or [] for q in ('', '_sp') for x in BFX['talents'].get(f"{h.get('id')}{q}") or []), [])
    return (BFX[{'e': 'equips', 's': 'skills'}[k]] if not r['來源'].startswith('soldier') else BFX['soldiers']).get(i) or []
def mech(r):
    k = r['來源'][0]
    m = M['heroes'].get(str((H.get(r['name']) or {}).get('id'))) if k == 't' else M['soldiers' if r['來源'].startswith('soldier') else 'equips' if k == 'e' else 'skills'].get(str(eid(r) if k == 'e' else r['id']))
    return [e.get('val', e.get('per')) for q in (m or {}, (m or {}).get('sp') or {}, (m or {}).get('passive_only') or {}) for g in ('passives', 'conditions', 'sliders') for x in q.get(g) or [] for e in x.get('effects') or [x]]
out = collections.defaultdict(list)
for r in A:
    if r['狀態'] != '待查': continue
    if 'props' in r['應為'] or '不可當無條件' in r['應為']:  # 已用「頁面實算 vs 拆包無條件」全裝備比對過
        out['已收'].append(r); continue
    want = r['應為'] + ' ' + r['文字']; nums = {float(x) for x in re.findall(r'(\d+(?:\.\d+)?)', re.sub(r'生命\S{0,6}\d+%', '', r['應為']))} or {float(x) for x in re.findall(r'(\d+(?:\.\d+)?)%', r['文字'])}
    dfn = '防禦端' in r['應為'] or '防禦端' in r['收錄']
    if dfn:
        got = {abs(e['v']) for e in fx(r)} | {abs(e.get('max', 0)) for e in fx(r)}
        if nums & got: out['已收'].append(r); continue
        s = r['id'] if r['來源'].startswith('soldier') else sid(r); why = []
        sk = F.SK.get(s) or {}
        for f in ('PassiveBuffs_ID', 'SelfBuffs_ID', 'Buffs_ID', 'TargetBuffs_ID'):
            for b in L(sk.get(f)):
                for path, own, x in walk(b):
                    for who, st, v in own:
                        if v and abs(v) / 100 in nums: why.append((f[:4], st, path, bool(sk.get('IsActiveSkill'))))
        if not why: out['拆包無此值'].append(r); continue
        why.sort(key=lambda w: (w[0] != 'Pass', any(t not in D.NOW for t in w[2])))
        f, st, path, act = why[0]
        if all(w[1].startswith('Recv') for w in why): c = '只影響範圍傷害或暴擊'
        elif f != 'Pass': c = '要先施放技能'
        elif any(t not in D.NOW for t in path): c = '要先有狀態'
        else: c = '漏收：' + ('主動技能附帶被動 ' if act else '') + '>'.join(D.__dict__.get('BT', {}).get(t, str(t)) for t in path)
        r['_'] = st; out[c].append(r)
    else:
        got = {abs(float(v)) for v in mech(r) if v is not None}
        out['已收' if nums & got else '攻擊端未收'].append(r)
for c, v in sorted(out.items(), key=lambda z: -len(z[1])):
    print(c, len(v), dict(collections.Counter(r['把握'] for r in v)))
    if c not in ('已收', '只影響範圍傷害或暴擊', '要先施放技能', '要先有狀態'): print('   ', '｜'.join(f"{r['name']}:{r['應為'][:34]}" for r in v[:7 if '漏' in c else 5]))
if '--寫入' in sys.argv:
    for c, v in out.items():
        for r in v: r['比對'] = c; r.pop('_', None)
    json.dump(A, open(P, 'w', encoding='utf8'), ensure_ascii=False, indent=1)
