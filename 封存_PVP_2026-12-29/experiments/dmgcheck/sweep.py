"""拿全部英雄隨機配對跑一遍 check.py，找出會當掉的組合，並統計最常見的「沒算」「不一致」。python experiments/dmgcheck/sweep.py [亂數種子] [--核心 資料夾]"""
import sys, json, random, re, collections
sys.dont_write_bytecode = True
import check as C
a = [x for x in sys.argv[1:]]; core = a.pop(a.index("--核心") + 1) if "--核心" in a else None
rnd = random.Random(int(next((x for x in a if x.isdigit()), 1)))
P = json.loads((C.R / "langrisser_calc_data.json").read_text(encoding="utf-8")); SO = {s["id"]: s for s in P["soldiers"]}; EQ = [e["name"] for e in P["equips"]]
def side(h):
    ps = [P["skills"][str(i)] for i in h["skills"] if str(i) in P["skills"]]; ps = [k["name"] for k in ps if "[被動]" in (k.get("desc") or "")]
    hp = rnd.choice([100, 100, 85, 60])
    return {"hero": h["name"], "job": rnd.choice(h["jobs"])["name"], "star": rnd.choice([3, 5, 6, 6]), "sol": SO[rnd.choice([i for i in h["soldier_ids"] if i in SO])]["name"],
            "eq": [rnd.choice(EQ) if rnd.random() < .6 else "無" for _ in range(4)], "res": rnd.choice(P["resonances"])["name"], "skills": rnd.sample(ps, min(3, len(ps))),
            "v": {}, "H": hp, "S": rnd.choice([100, 70, 40]), "move": rnd.choice([0, 3]), "ally": rnd.choice("012"), "state": "", "buffed": rnd.random() < .5, "debuffed": rnd.random() < .5}
hs = P["heroes"][:]; rnd.shuffle(hs); hs += hs[:len(hs) % 2]
sc = [{"dist": rnd.choice([1, 1, 2]), "runs": 10, "side": [side(hs[i]), side(hs[i + 1])]} for i in range(0, len(hs), 2)]
find = a.pop(a.index("--找") + 1) if "--找" in a else None  # 印出含這段文字的場次條件
out = []
for i in range(0, len(sc), 35): out += C.run(sc[i:i + 35], False, core)
bad = [(s["side"][0]["hero"], s["side"][1]["hero"], t[:200]) for s, t in zip(sc, out) if t.startswith("錯誤")]
if find:
    for s, t in zip(sc, out):
        for ln in re.findall(r"  ([攻守])｜([^｜]+｜.+\n        → .+)", t.split("【待補")[0]):
            if find in ln[1]: k = "攻守".index(ln[0]); print(ln[0], ln[1], "\n   距離", s["dist"], *({z: q[z] for z in ("hero", "job", "sol", "H", "S", "ally", "move")} for q in (s["side"][k], s["side"][1 - k])), sep="  ")
    sys.exit()
n = collections.Counter(); c = collections.defaultdict(list); per = []
for t in out:
    m = re.findall(r"  [攻守]｜([^｜]+)｜(.+)\n        → (.+)", t.split("【待補")[0]); per.append(len(m))
    for st, x, why in m: n[st] += 1; c[st].append((x[:95], why[:110]))
print(f"{len(out)} 場，出錯 {len(bad)} 場；每場必看條數 中位數 {sorted(per)[len(per)//2]}、最多 {max(per)}；" + "、".join(f"{k} {v}" for k, v in n.items()))
for b in bad[:10]: print("  錯誤", *b)
for st in ("⚠不一致", "沒算", "待確認"):
    print(f"\n== {st} =="); [print(f"  {k}×{x}\n      {y}") for (x, y), k in collections.Counter(c[st]).most_common(45)]
