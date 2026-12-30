"""全覆蓋：每位英雄（含 SP）、士兵、裝備、被動、共鳴攻守各至少上場一次，不靠亂數抽樣。python experiments/dmgcheck/cover.py 第幾份 共幾份 輸出.json [英雄血% 士兵血% 移動]"""
import sys, json, re, collections, itertools
sys.dont_write_bytecode = True
import check as C
part, tot, dst = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]; HP, SP, MV = [int(x) for x in sys.argv[4:7]] or (100, 100, 3)
P = json.loads((C.R / "langrisser_calc_data.json").read_text(encoding="utf-8")); SO = {s["id"]: s for s in P["soldiers"]}
eq = itertools.cycle([e["name"] for e in P["equips"]]); res = itertools.cycle([r["name"] for r in P["resonances"]]); used = collections.Counter(); sides = []
for h in P["heroes"]:
    ps = [P["skills"][str(i)] for i in h["skills"] if str(i) in P["skills"]]; ps = [k["name"] for k in ps if "[被動]" in (k.get("desc") or "")]
    jobs = [j for j in h["jobs"] if j.get("is_sp")][:1] + [j for j in h["jobs"] if not j.get("is_sp")][:1]
    for n in range(max(len(jobs), -(-len(ps) // 3))):
        s = min((i for i in h["soldier_ids"] if i in SO), key=lambda i: used[i]); used[s] += 1
        sides.append({"hero": h["name"], "job": jobs[n % len(jobs)]["name"], "star": 6, "sol": SO[s]["name"], "eq": [next(eq) for _ in range(4)], "res": next(res), "skills": ps[n * 3:n * 3 + 3],
                      "v": {}, "H": HP, "S": SP, "move": MV, "ally": "012"[len(sides) % 3], "state": "", "buffed": len(sides) % 2 == 0, "debuffed": len(sides) % 4 < 2})
miss = [s for s in SO if s not in used]; N = len(sides); sc = []
for i in range(N): sc.append({"dist": 1 if i % 3 else 2, "runs": 1, "side": [dict(sides[i]), dict(sides[(i + 7) % N])]})
mine = sc[part::tot]; out = []
for i in range(0, len(mine), 35): out += C.run(mine[i:i + 35], False)
rows = []
for s, t in zip(mine, out):
    if t.startswith("錯誤"): rows.append(["錯誤", "", t[:200], s["side"][0]["hero"], s["side"][1]["hero"]]); continue
    for sd, st, x, why in re.findall(r"  ([攻守])｜([^｜]+)｜(.+)\n        → (.+)", t.split("【待補")[0]): rows.append([st, sd, x, why, s["side"]["攻守".index(sd)]["hero"]])
json.dump({"場": len(mine), "全部": N, "沒上場的士兵": [SO[i]["name"] for i in miss], "rows": rows}, open(dst, "w", encoding="utf8"), ensure_ascii=False)
