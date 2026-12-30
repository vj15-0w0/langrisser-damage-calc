"""新解讀器（decode_fx）對現行機制資料的差異：python experiments/dmgcheck/decode_diff.py [輸出.json]"""
import collections, json, sys
sys.path[:0] = ['experiments/dmgcheck', 'experiments', '.']; sys.dont_write_bytecode = True
import full_audit as F, decode_fx as D
SPLIT = {"buffPct": ("buffPctPhys", "buffPctMag"), "atkPct": ("buffPctPhys",), "magPct": ("buffPctMag",), "dmgGen": ("dmgPhys", "dmgMag"), "defIgnore": ("defIgnorePhys", "defIgnoreMag"), "bothDefDebuff": ("defDebuff", "mdefDebuff")}
G = F.G; M = G['mechanics']; d = D.Decoder(F.SK, F.BF, F.pm)
def old(m):
    o = {}
    for k in ('passives', 'conditions', 'sliders'):
        for x in (m or {}).get(k) or []:
            for e in x.get('effects') or [x]:
                v = e.get('val', e.get('per'))
                for s in SPLIT.get(e['stat'], (e['stat'],)): o.setdefault((s, round(float(v or 0), 2)), []).append((k[0], x.get('max'), e.get('who'), (x.get('desc') or ' '.join(x.get('descs') or []) or x.get('label') or '')[:60]))
    return o
def new(rows):
    o = {}
    for r in rows:
        for s in SPLIT.get(r['stat'], (r['stat'],)): o.setdefault((s, round(r['val'], 2)), []).append(r)
    return o
E = {e['name']: e for e in G['equips']}; H = {h['name']: str(h['id']) for h in G['heroes']}; res = []
for t, n, i, p, ov in F.src:
    a = p
    A, B = old(a), new(d.decode(i[0]))
    if t == '裝備':
        for q in E[n].get('skill_props') or []:
            m = q['prop_code'].replace('PropertyModifyType_Hero2_', '').replace('PropertyModifyType_Hero1_', '')
            if m in D.OWN: A.setdefault((D.OWN[m], round(q['value'] / 100, 2)), []).append(('prop', None, 'hero', '無條件屬性'))
    for k in A.keys() | B.keys(): res.append({'src': t, 'name': n, 'id': i[0], 'ov': bool(ov), 'key': k, 'old': A.get(k), 'new': [{x: r.get(x) for x in ('who', 'max', 'unit', 'when', 'via', 'state', 'if')} for r in B[k]] if k in B else None})
c = collections.Counter((r['src'], '一致' if r['old'] and r['new'] else '只有舊' if r['old'] else '只有新(當下)' if any(x['when'] == 'now' for x in r['new']) else '只有新(狀態)') for r in res)
for s in ('天賦', '技能', '裝備'): print(s, {k[1]: v for k, v in sorted(c.items()) if k[0] == s})
if len(sys.argv) > 1: json.dump(res, open(sys.argv[1], 'w', encoding='utf8'), ensure_ascii=False)
