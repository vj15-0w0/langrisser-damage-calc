"""賽後驗算：錄影的每一筆扣血，要能用估算的每下傷害（加上打死時的殘血）精確湊出來。合格標準是差 1 以內，不是 10%。
  python experiments/dmgcheck/exact.py dl1 dl2 …（不寫就跑全部；讀 experiments/scenes 與 experiments/battles）
  --自測     反向測試：故意把估算改錯 ±3%，還判「對」的就是工具放水
每一方列四種傷害：對＝估算差 1 以內就能湊出錄影；證據弱＝只有 1 筆用到，不算對；✗＝湊不出來，會列出錄影最多的扣血；沒出現＝錄影完全用不到這個傷害，先懷疑那個人根本沒出手（dk3）
單筆扣血可能是殘血或好幾下疊在一起，不可以直接拿來和估算比（dk3 的 270＝1484−607×2）"""
import sys, re, json
from pathlib import Path
from functools import lru_cache
sys.dont_write_bytecode = True
import check as C
S, B = C.R / "experiments/scenes", C.R / "experiments/battles"
K = ("兵打兵", "兵打本體", "英打兵", "英打本體")


def pieces(hp, p, start):
    """打死一隻時可能只扣到的殘血"""
    out = set()
    for h in {round(hp), int(hp), int(hp) + 1} | set(start):
        for i in range(0, 60):
            if p[0] <= 1 and i: break
            r = h - i * p[0]
            if r <= 0: break
            for j in range(0, 60):
                q = r - j * p[1]
                if q <= 0: break
                if q < max(p): out.add(q)
                if p[1] <= 1: break
    return out


def explain(vals, p, hp, start=()):
    """回傳 {扣血: 用了幾下 p0、p1、殘血}；湊不出來的是 None"""
    rem, out = (pieces(hp, p, start) if hp else set()), {}
    for v in vals:
        best = None
        for i in range(0, (v // p[0] if p[0] > 1 else 0) + 1):
            for j in range(0, (v - i * p[0]) // p[1] + 1 if p[1] > 1 else 1):
                x = v - i * p[0] - j * p[1]
                if i + j > 12: continue
                n = 0 if x == 0 or x == 1 and i + j == 1 and v - 1 in vals else 1 if x in rem else 2 if hp and any(x - r in rem for r in rem) else 9
                if n < 9 and (best is None or i + j + 2 * n < best[0]): best = (i + j + 2 * n, i, j, n)
        out[v] = best and best[1:]
    return out


def score(ex, cnt):
    """越直接（少用殘血與疊加）的解釋分數越高"""
    return sum(cnt[v] * (1 / (1 + e[2] + .15 * (e[0] + e[1]))) for v, e in ex.items() if e)


def fit(vals, cnt, p, hp, start=()):
    small = [v for v in vals if v > 1]
    near = max((score(explain(small, (max(1, p[0] + a), max(1, p[1] + b)), hp, start), cnt), -abs(a) - abs(b), a, b) for a in (0, -1, 1) for b in (0, -1, 1))
    q = (max(1, p[0] + near[2]), max(1, p[1] + near[3])); ex = explain(small, q, hp, start)
    if hp: # 殘血每打死一隻最多一次；次數超過打死的隻數就是硬湊，從出現最多次的開始退掉（dl4 的 112 出現 14 次）
        cap = sum(v * c for v, c in cnt.items()) // hp + 1; rest = sorted((v for v, e in ex.items() if e and e[2]), key=lambda v: -cnt[v])
        while rest and sum(cnt[v] for v in rest) > cap: ex[rest.pop(0)] = None
    return q, ex, near[0]


def main(names, test=False):
    names = names or sorted(f.stem for f in S.glob("*.txt") if (B / f.name).with_suffix(".json").exists())
    sc = [C.scene((S / f"{n}.txt").read_text(encoding="utf-8")) for n in names]
    out = C.run(sc)
    if test: return [print(f"改錯 {o:+}%：{dict(judge(names, sc, out, o, True))}") for o in (0, 3, -3)]
    judge(names, sc, out)


def judge(names, sc, out, off=0, quiet=False):
    from collections import Counter
    res = Counter(); bad = []
    for n, s, t in zip(names, sc, out):
        d = json.loads((B / f"{n}.json").read_text(encoding="utf-8")); f = d["first"]
        P = [[int(x) for x in m.split()] for m in re.findall(r"^\s+[攻守] [^\n]*?((?:\s+\d+){4})\s*$", t.split("【每下傷害】")[1].split("【損血】")[0], flags=re.M)]
        P = [[round(x * (1 + off / 100)) if x > 1 else x for x in q] for q in P]
        H = [[int(x) for x in m] for m in re.findall(r"命中 兵打兵 (\d+)、兵打本體 (\d+)、英打兵 (\d+)、英打本體 (\d+)", t)]
        hp = [x["v"].get("hhp") for x in s["side"]]; away = abs((f.get("LH") or [0, 0])[1] - (hp[0] or 0) * s["side"][0]["H"] / 100) > abs((f.get("LH") or [0, 0])[1] - (hp[1] or 0) * s["side"][1]["H"] / 100)
        line = []
        for a in (0, 1):
            foe = s["side"][1 - a]; L = ("R" if a == 0 else "L") if not away else ("L" if a == 0 else "R")
            for part, ks in (("S", (0, 2)), ("H", (1, 3))):
                cnt = Counter(e[2] for e in d["ev"] if e[1] == L + part and e[2] > 0)
                if not cnt: continue
                p = [P[a][k] for k in ks]; one = (foe["v"].get("shp") or 0) / 10 if part == "S" else 0; now = (f.get(L + part) or [0, 0])[1]
                start = (round(now % one),) if one and now % one > 1 else () if one else (); vals = list(cnt)
                if not one: start = ()
                q, ex, sco = fit(vals, cnt, p, one, start) if one else fit([v for v in vals], cnt, p, 0)
                used = [sum(cnt[v] for v, e in ex.items() if e and e[i]) + (cnt[1] if p[i] <= 1 else 0) for i in (0, 1)]
                miss = [v for v, e in ex.items() if not e]; tot = sum(c for v, c in cnt.items() if v > 1)
                lost = sum(cnt[v] for v in miss)
                for i, k in enumerate(ks):
                    if H[a][k] == 0 and not used[i]: continue
                    st = "沒出現" if not used[i] else "✗" if lost > max(1, tot * .15) else "對" if used[i] > 1 else "證據弱"
                    res[st] += 1; line.append(f"  {'攻守'[a]} {K[k]} 估 {p[i]}：{st}（用到 {used[i]} 筆）")
                if lost > max(1, tot * .15): bad.append(n); line.append(f"    湊不出來 {lost}/{tot} 筆，最多的扣血：" + "、".join(f"{v}×{c}" for v, c in cnt.most_common(6)))
        if not quiet: print(f"== {n}\n" + "\n".join(line))
    if not quiet: print(f"\n合計 {dict(res)}；湊不出來的場次：{'、'.join(dict.fromkeys(bad)) or '無'}")
    return res


if __name__ == "__main__": main([a for a in sys.argv[1:] if a != "--自測"], "--自測" in sys.argv)
