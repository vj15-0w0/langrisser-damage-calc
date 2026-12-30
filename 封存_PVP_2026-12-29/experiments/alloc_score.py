"""分配測試評分：每下傷害從錄影讀，不用計算器。錄影左方是我方（攻），資料在 experiments/battles/名稱.json
  python experiments/alloc_score.py 找 a11 a12 a13         同組三場一起列扣血：三場都有＝士兵打的，只在一場出現＝英雄打的
  python experiments/alloc_score.py 評 a11 A1 攻四數 守四數  四數＝兵打兵/兵打本體/英打兵/英打本體，錄影沒出現的寫 -
損血差在總血 10% 內、打本體下數落在預測範圍（容許多或少 1 下）才算通過
例：… 評 a11 A1 1093/1031/458/288 114/-/1/-"""
import sys, os, json, hashlib
from collections import Counter
sys.dont_write_bytecode = True
H = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [H + "/dmgcheck", H]
import predict as P, exact as X
FROZEN = "fec610eb"  # combat_sim.py＋predict.py 的指紋。改了規則就不能再算同一輪盲測
def finger(): return hashlib.md5(b"".join(open(f"{H}/{f}", "rb").read().replace(b"\r\n", b"\n") for f in ("combat_sim.py", "predict.py"))).hexdigest()[:8]
def load(n): return json.load(open(f"{H}/battles/{n}.json", encoding="utf-8"))
def drops(d, k): return Counter(e[2] for e in d["ev"] if e[1] == k and e[2] > 0)
def find(ns):
    D = [load(n) for n in ns]
    for k, t in (("RS", "我方打對手兵"), ("RH", "我方打對手本體"), ("LS", "對手打我方兵"), ("LH", "對手打我方本體")):
        cs = [drops(d, k) for d in D]; same = [v for v in cs[0] if all(any(abs(v - w) <= 1 for w in c) for c in cs)] if len(D) > 1 else []
        print(f"{t}｜每場都有：" + ("、".join(f"{v}×{cs[0][v]}" for v in sorted(same, key=lambda v: -cs[0][v])[:5]) or "無"))
        for n, c in zip(ns, cs): print(f"    {n}：" + ("、".join(f"{v}×{m}" for v, m in c.most_common(8) if not any(abs(v - s) <= 1 for s in same)) or "無"))
def score(n, team, texts, ranged, left="L"):
    """team＝((英雄,職業,兵),(…))；回傳是否通過"""
    d = load(n)
    if left == "R": d = {"first": {"LR"[k[0] == "L"] + k[1]: v for k, v in d["first"].items()}, "ev": [[e[0], "LR"[e[1][0] == "L"] + e[1][1], *e[2:]] for e in d["ev"]]}
    for k in ("LS", "RS", "LH", "RH"):
        if k not in d["first"]:
            if k[1] == "S": print(f"  作廢：讀不到 {k} 的血量"); return None
            print(f"  注意：讀不到 {k} 的血量，當成沒受傷，要看畫面確認"); d["first"][k] = [0, 99999]
    hp = {k: v[1] for k, v in d["first"].items()}; act = {k: hp[k] - ([e for e in d["ev"] if e[1] == k] or [[0, 0, 0, hp[k]]])[-1][3] for k in hp}
    V = [[None if x.strip() == "-" else round(float(x)) for x in t.split("/")] for t in texts]; ok = True; body = [None, None]
    if any(len(v) != 4 for v in V): sys.exit("每方要四個數字，沒出現的寫 -")
    for s, foe in ((0, "R"), (1, "L")):
        for part, a, b in (("S", 0, 2), ("H", 1, 3)):
            cnt = drops(d, foe + part)
            if not cnt: continue
            p = (V[s][a] or 1, V[s][b] or 1); small = [v for v in cnt if v > 1]; ex = X.fit(small, cnt, p, hp[foe + "S"] / 10 if part == "S" else 0)[1]
            miss = sum(cnt[v] for v, e in ex.items() if not e); tot = sum(cnt[v] for v in small)
            if part == "H": body[s] = [sum(cnt[v] * e[i] for v, e in ex.items() if e) + (cnt[1] if i and p[1] <= 1 else 0) for i in (0, 1)] if not miss else None
            if miss > max(1, tot * .15): ok = False; print(f"  作廢：{'攻守'[s]}方打{'兵' if part == 'S' else '本體'}有 {miss}/{tot} 筆扣血湊不出來，填的傷害不對或混進別的傷害：" + "、".join(str(v) for v, e in ex.items() if not e)[:80])
            for i, v, q in ((0, V[s][a], "兵"), (1, V[s][b], "英雄")):
                if v and v > 1 and not any(e and e[i] for e in ex.values()): print(f"  注意：{'攻守'[s]}方{q}的 {v:g} 在錄影完全沒用到")
    if not ok: return None
    blank = [f"{'攻守'[s]}方{X.K[i]}" for s in (0, 1) for i in range(4) if V[s][i] is None]
    for v in V: v[1] = v[1] or v[0] or 1; v[3] = v[3] or v[2] or 1; v[0] = v[0] or 1; v[2] = v[2] or 1
    T = ["/".join(map(str, [h, sol, hp[k + "H"], hp[k + "S"], *v])) + "/職業=" + j + ("/反擊遠程" if ranged and k == "R" else "") for (h, j, sol), k, v in zip(team, "LR", V)]
    w = []; Q, _ = P.build(T, ranged, w); o, c = P.predict(Q, ranged, 300); good = True
    for i, (k, t) in enumerate((("LS", "我方兵"), ("LH", "我方本體"), ("RS", "對手兵"), ("RH", "對手本體"))):
        m = P.pct([x[i] for x in o], .5); e = (m - act[k]) / hp[k]; good &= abs(e) <= .1; print(f"  {t} 估 {m:.0f}／實 {act[k]}（{e:+.0%}）{'中' if abs(e) <= .1 else '沒中'}")
    for s in (0, 1):
        for i, q in ((0, "兵"), (1, "英雄")):
            z = [x[s * 4 + (1 if i == 0 else 3)] for x in c]; lo, hi = P.pct(z, .05), P.pct(z, .95)
            if body[s] is None: 
                if hi: print(f"  {'攻守'[s]}方{q}打本體 估 {lo}～{hi} 下，實測" + ("沒有扣本體血" if not act["RL"[s] + "H"] else "拆不出來")); good &= not (lo > 0 and not act["RL"[s] + "H"])
                continue
            r = body[s][i]; good &= lo - 1 <= r <= hi + 1; print(f"  {'攻守'[s]}方{q}打本體 估 {lo}～{hi}／實 {r} 下 {'中' if lo - 1 <= r <= hi + 1 else '沒中'}")
    if blank: print("  錄影沒出現、用打兵的數字代替：" + "、".join(blank))
    print(f"  → {'通過' if good else '沒通過'}"); return good
def main(a):
    if len(a) > 1 and a[0] == "找": return find(a[1:])
    if len(a) != 5 or a[0] != "評": sys.exit(__doc__)
    import alloc_plan as L
    g = next((g for g in L.G if g[0] == a[2]), None) or sys.exit("沒有這一組：" + a[2])
    if finger() != FROZEN: print(f"  ⚠ 分配規則已改過（{finger()}，凍結時 {FROZEN}），這場不能算盲測")
    print(f"== {a[1]}（{a[2]}）"); score(a[1], g[2:], a[3:], g[1] == 2)
if __name__ == "__main__": main(sys.argv[1:])
