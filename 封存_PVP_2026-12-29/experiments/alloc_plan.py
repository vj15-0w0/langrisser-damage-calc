"""分配測試清單的試算：8 組陣容，各挑 3 個英雄攻擊設定，算出開打前的預測。python experiments/alloc_plan.py（約 40 秒）
每下傷害來自計算器、英雄無裝備無技能，只用來挑設定；評分時一律改用錄影量到的傷害（alloc_score.py）。
  --全部 列出所有臨界點；換算 每隻血量 攻擊%:英打兵 攻擊%:英打兵　用同組已錄的兩場，算臨界點要調幾 %"""
import sys, re, math, os
sys.dont_write_bytecode = True
H = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [H + "/dmgcheck", H]
import check as C, predict as P
from concurrent.futures import ProcessPoolExecutor
T2 = (101, 201, 301, 401, 601)  # 精銳槍兵、精銳步兵、精銳騎兵、獅鷲騎兵、精靈：計算器沒收二級兵，試算時臨時加進去
P1, P2, M, F = ("帕恩", "英雄"), ("帕恩", "突擊騎士"), ("霧香", "龍翼弓奏者"), ("法娜", "龍騎統帥")
L, Z = ("黎加", "熾天之陽", "精銳步兵"), ("蘭迪烏斯", "大元帥", "精銳槍兵")
G = [("A1", 1, P1 + ("重裝步兵",), L), ("A2", 1, P1 + ("精銳步兵",), L), ("B1", 1, P2 + ("重裝騎兵",), L[:2] + ("重裝步兵",)), ("B2", 1, P2 + ("精銳騎兵",), L),
     ("C1", 2, M + ("獨翼之矢",), Z[:2] + ("近衛槍兵",)), ("C2", 2, M + ("精靈",), Z), ("D1", 1, F + ("星虹天馬",), L), ("D2", 1, F + ("獅鷲騎兵",), L)]
PICK = {"A1": ("4 下剛好", "4 下差一點", "7 下差一點"), "A2": ("3 下剛好", "3 下差一點", "5 下差一點"), "B1": ("3 下剛好", "3 下差一點", "4 下差一點"), "B2": ("2 下剛好", "3 下剛好", "3 下差一點"),
        "C1": ("4 下剛好", "4 下差一點", "3 下剛好"), "C2": ("2 下剛好", "2 下差一點", "3 下差一點"), "D1": ("2 下剛好", "5 下剛好", "6 下剛好"), "D2": ("2 下剛好", "2 下差一點", "3 下差一點")}
def add_t2():
    """在暫存資料夾做一份含二級兵的資料給 check.py 用，不動正式檔。武僧用同法算出 955 血，與遊戲相同"""
    import json, shutil, tempfile, raw_buff as R
    from pathlib import Path
    J = json.loads((C.R / "langrisser_calc_data.json").read_text(encoding="utf-8")); K = ("HP", "AT", "DF", "MagicDF")
    for i in T2:
        s = R.SO[i]; q = dict(next(x for x in J["soldiers"] if x["army_id"] == s["Army_ID"]), id=i, name=s["Name"], is_sp=False, skill_desc="", is_melee=bool(s.get("IsMelee")), atk=[s.get("MeleeATK_ID"), s.get("RangeATK_ID")],
            spd=s.get("MoveSPD_INI") or 400, fly=s.get("MoveType") == 4, ini={k: s[k + "_INI"] for k in K}, up={k: s[k + "_UP"] for k in K}, tech_pct={}, trait=dict(passives=[], conditions=[], sliders=[]), melee_free=False, magic=False, trait_data=[])
        J["soldiers"].append(q)
        for a in q["atk"]:
            if str(a) not in J["attack_moves"]: J["attack_moves"][str(a)] = P.M["skills"][str(a)]
    for h in J["heroes"]: h["soldier_ids"] = h["soldier_ids"] + list(T2)
    d = Path(tempfile.mkdtemp()); [shutil.copy(C.R / f, d) for f in ("index.html", "pvp_template.html", "account_export.json")]; s = json.dumps(J, ensure_ascii=False)
    (d / "langrisser_calc_data.json").write_text(s, encoding="utf-8"); (d / "langrisser_calc_data.js").write_text("window.LANGRISSER_CALC_DATA = " + s + ";", encoding="utf-8"); C.R = d
def sd(h, j, s, mv, p=None):
    q = {"hero": h, "job": j, "star": 6, "sol": s, "eq": ["無"] * 4, "res": "無", "skills": [], "v": {}, "H": 100, "S": 100, "move": mv, "ally": "0", "state": "", "buffed": False, "debuffed": False}
    if p: q["panel"] = {"攻": p}
    return q
def one(z):
    d, a, b, pa, pb, h, hs, hh, n = z; j = lambda x, H1, S1, v, o="": "/".join(map(str, [x[0], x[2], H1, S1, *v])) + "/職業=" + x[1] + o
    Q, _ = P.build([j(a, h[1], h[0], [pa[0], pa[1], hs, hh]), j(b, h[3], h[2], pb, "/反擊遠程" if d == 2 else "")], d == 2, [])
    Q[0]["hhp"] *= 2; Q[1]["hhp"] *= 2  # 雙方英雄生命調 +100%，本體不會提早死
    o, c = P.predict(Q, d == 2, n); q = lambda v: [P.pct(v, x) for x in (.05, .5, .95)]
    return q([x[3] for x in c]), [q([x[i] for x in o]) for i in range(4)]
def convert(hp, pts):
    """用同組已錄的場次（攻擊%:英打兵）換算臨界點要調幾 %"""
    p = sorted(tuple(map(float, x.split(":"))) for x in pts); k = (p[-1][1] - p[0][1]) / (p[-1][0] - p[0][0])
    for n in range(1, 7): print(f"{n} 下剛好 {p[0][0] + (hp / n * 1.03 - p[0][1]) / k:+.0f}%、差一點 {p[0][0] + (hp / n * .97 - p[0][1]) / k:+.0f}%")
def main():
    if "換算" in sys.argv: i = sys.argv.index("換算"); return convert(float(sys.argv[i + 1]), sys.argv[i + 2:])
    add_t2()
    S = [{"dist": d, "runs": 2, "side": [sd(*a, 2, p), sd(*b, 0)]} for _, d, a, b in G for p in (None, 2000, 3000)]; T = C.run(S)
    jobs = []; meta = []
    for i, (g, d, a, b) in enumerate(G):
        r = [[[int(v) for v in m.split()] for m in re.findall(r"^\s+[攻守] [^\n]*?((?:\s+\d+){4})\s*$", t.split("【每下傷害】")[1].split("【損血】")[0], re.M)] for t in T[3 * i:3 * i + 3]]
        h = [int(x) for x in re.findall(r"^\s+[攻守] (?:士兵|本體) .*?／(\d+)", T[3 * i], re.M)]; k = (r[2][0][2] - r[1][0][2]) / 1000; k2 = (r[2][0][3] - r[1][0][3]) / 1000
        base = 2000 - r[1][0][2] / k + r[0][0][2] / k; hp = h[2] / 10; cand = [(0, "基準", r[0][0][2])]
        for n in range(1, 8):
            for w, f in (("剛好", 1.03), ("差一點", .97)):
                pc = (hp / n * f - r[0][0][2]) / k / base * 100
                if -50 <= pc <= 97: cand.append((round(pc), f"{n} 下{w}", hp / n * f))
        if "--全部" not in sys.argv: cand = [next(c for c in cand if c[1] == w) for w in PICK[g]]
        low = lambda pc: round(((1 + pc / 100) / .8 - 1) * 100)
        for pc, w, hs in cand: jobs.append((d, a, b, r[0][0], r[0][1], h, round(hs), max(1, round(r[0][0][3] + base * pc / 100 * k2)), 120)); meta.append((i, pc, w + (f"（攻擊低兩成時 {low(pc):+}%）" if pc or "下" in w else "")))
    with ProcessPoolExecutor(6) as ex: R = list(ex.map(one, jobs))
    for i, (g, d, a, b) in enumerate(G):
        X = [(m, j, r) for m, j, r in zip(meta, jobs, R) if m[0] == i]; j = X[0][1]
        print(f"== {g} {a[0]}＋{a[2]} → {b[0]}＋{b[2]}，兵 {math.ceil(j[5][2] / 10 / j[3][0])} 下死、對手兵 {math.ceil(j[5][0] / 10 / j[4][0])} 下打死我方")
        for m, q, r in X: print(f"  攻擊 {m[1]:+}% {m[2]} 英打兵 {q[6]} 打本體 {r[0][0]}～{r[0][1]}～{r[0][2]} 下；損血 兵 {r[1][2][1] / q[5][2]:.0%} 本體 {r[1][3][1] / q[5][3] / 2:.0%}；我方兵 {r[1][0][1] / q[5][0]:.0%} 本體 {r[1][1][1] / q[5][1] / 2:.0%}")
if __name__ == "__main__": main()
