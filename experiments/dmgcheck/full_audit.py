"""全量對帳：計算器收錄的攻擊端數值 vs 拆包欄位，不抽樣。
  python experiments/dmgcheck/full_audit.py 輸出.json
A 計算器有、拆包找不到依據；B 拆包有、計算器沒收；C 人工例外的文字和目前說明不符。只列差異，是不是錯誤要再看文字。
"""
import sys, re, json, itertools, collections
from pathlib import Path
H = Path(__file__).resolve().parent; R = H.parents[1]; sys.path[:0] = [str(R), str(H.parent)]
from raw_buff import T, SK, BF, SO, EQ, X, pm
import build_mechanics as B
G = json.loads((R / "langrisser_calc_data.json").read_text(encoding="utf-8")); M = G["mechanics"]
OV = json.loads((R / "mechanics_overrides.json").read_text(encoding="utf-8"))
strip = lambda s: re.sub(r"<[^>]+>", "", s or "")
norm = lambda s: re.sub(r"[\s，。、；：:“”\"'‘’\[\]「」()（）]", "", strip(s))
KIND = {"ATMul": ["at"], "MagicMul": ["mg"], "AllMul": ["at", "mg"], "PsyDmgMul": ["dmg"], "MagicDmgMul": ["dmg"], "RangeDmgMul": ["dmg"],
        "BFSkillDmgMul": ["sk"], "SkillDmgMul": ["sk"], "RealSkillDmgMul": ["sk"], "CriticalRateAdd": ["cr"], "CriticalDamageAdd": ["cd"], "IgnoreDFMul": ["ig"]}
RECV = {"PsyDmgRecvMul": "dmg", "MagicDmgRecvMul": "dmg", "RecvCriticalRateAdd": "cr", "RecvCriticalDmgAdd": "cd", "RecvBFSkillDmgMul": "sk"}
STAT = {"buffPctPhys": ["at"], "atkPct": ["at"], "buffPctMag": ["mg"], "magPct": ["mg"], "buffPct": ["at", "mg"], "dmgGen": ["dmg"], "dmgPhys": ["dmg"], "dmgMag": ["dmg"],
        "dmgSkill": ["sk"], "dmgSkillAoe": ["sk"], "critRate": ["cr"], "critDmg": ["cd"], "defIgnore": ["ig"], "defIgnorePhys": ["ig"], "defIgnoreMag": ["ig"],
        "defDebuff": ["dd"], "bothDefDebuff": ["dd", "md"], "mdefDebuff": ["md"], "specialDefDebuff": ["dd"], "specialMdefDebuff": ["md"], "specialBothDefDebuff": ["dd", "md"]}


def raw(sids):
    out = collections.defaultdict(set)
    for v in B.collect_buff_rows([x for s in sids for x in B.skill_buff_ids(SK.get(s))], BF, SK, pm):
        for n, x in v.items():
            m = re.match(r"Hero[12]_(\w+)$", n)
            if not m or not isinstance(x, (int, float)): continue
            k = m.group(1); x = x / 100
            if k in KIND and x > 0: [out[z].add(x) for z in KIND[k]]
            elif k in RECV and x > 0: out[RECV[k]].add(x)
            elif k in ("DFMul", "MagicDFMul", "AllMul") and x < 0:
                if k != "MagicDFMul": out["dd"].add(-x)
                if k != "DFMul": out["md"].add(-x)
    return out


def parsed(e):
    """[(類, 單項數值, 最多層, 說明)]"""
    out = []
    for g in ("passives", "conditions", "sliders"):
        for x in (e or {}).get(g) or []:
            for f in (x.get("effects") or [x]):
                for k in STAT.get(f.get("stat"), []):
                    v = f.get("val", f.get("per"))
                    if isinstance(v, (int, float)): out.append((k, abs(v), x.get("max") or 1, x.get("desc") or " ".join(x.get("descs") or [])))
    return out


def explained(v, pool):
    pool = [p for p in pool if p]
    if any(abs(v - p * n) < .06 or abs(v * n - p) < .06 for p in pool for n in range(1, 11)): return True
    return any(abs(v - sum(c)) < .06 for r in (2, 3) for c in itertools.combinations(pool[:14], r)) or any(abs(v - abs(a - b)) < .06 for a in pool for b in pool)


def covered(p, vals):
    one = [v for v, _ in vals]; full = [v * m for v, m in vals]
    return any(abs(p - x) < .06 for x in one + full) or any(abs(p * n - x) < .06 for x in one + full for n in range(2, 11)) or any(abs(p - v * n) < .06 for v, m in vals for n in range(1, int(m) + 1)) \
        or any(abs(p - sum(c)) < .06 for r in (2, 3) for c in itertools.combinations(one[:12], r))


JC = {r["ID"]: r for r in T["ConfigDataJobConnectionInfo"]}; PRO = {r["ID"]: r for r in T.get("ConfigDataSSRProHeroInfo", [])}
src = []
for h in G["heroes"]:
    for sp in (False, True):
        j = next((j for j in h["jobs"] if bool(j.get("is_sp")) == sp), None)
        if not j or (sp and not j.get("talent_desc")): continue
        ids = (not sp and X.as_list(PRO.get(h["id"], {}).get("TalentSkill_IDs"))) or X.as_list(JC.get(j["conn_id"], {}).get("TalentSkill_IDs"))
        m = M["heroes"].get(str(h["id"])) or {}
        if ids: src.append(("天賦", h["name"] + (" SP" if sp else ""), [ids[-1]], (m.get("sp") or {}) if sp else m, str(h["id"]) in OV["heroes"]))
for k, s in G["skills"].items():
    m = M["skills"].get(k) or {}
    e = m
    if k.isdigit() and int(k) in SK: src.append(("技能", s["name"] + ("" if s.get("is_active") else "（被動）"), [int(k)], e, k in OV["skills"]))
for e in G["equips"]:
    i = X.as_list(EQ.get(e["id"], {}).get("SkillIds"))
    if i: src.append(("裝備", e["name"], [i[-1]], M["equips"].get(str(e["id"])), False))
if __name__ == "__main__":
    res = {"A": [], "B": [], "C": []}; n = collections.Counter(); neg = collections.Counter()
    for t, name, ids, e, ov in src:
        r, p, desc = raw(ids), parsed(e), strip(SK[ids[0]].get("Desc")); n[t] += 1; neg[t] += len(p)
        for k, v, mx, d in p:
            if not explained(v, r.get(k, set())): res["A"].append((t, name, ids[0], k, v, mx, d, sorted(r.get(k, [])), ov))
        by = collections.defaultdict(list); [by[k].append((v, mx)) for k, v, mx, _ in p]
        for k, pool in r.items():
            miss = [x for x in sorted(pool) if not covered(x, by[k])]
            if miss: res["B"].append((t, name, ids[0], k, miss, desc, ov))
        if ov:
            for k, v, mx, d in p:
                if d and norm(d)[:10] not in norm(desc) and norm(d)[-8:] not in norm(desc): res["C"].append((t, name, ids[0], k, v, d, desc))
    print("來源", dict(n), "收錄數值", dict(neg)); print({k: len(v) for k, v in res.items()}, {k: dict(collections.Counter(x[0] for x in v)) for k, v in res.items()})
    Path(sys.argv[1]).write_text(json.dumps(res, ensure_ascii=False, indent=0), encoding="utf-8")
