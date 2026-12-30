"""拆包效果解讀器：把技能（天賦、裝備、士兵特性都是技能）的 Buff 樹轉成計算器欄位。數值、對象、條件、層數一律讀欄位，不讀說明文字。

decode(技能編號) → [效果...]，效果 = {
  stat  計算器加成欄位（和 index.html applyTypedStatEffect 相同）
  val   數值 %；有 max 時是每層數值
  who   hero／sol／both／enemy
  if    條件清單（格式同 battle_fx._cond，網頁 btFxOk 可直接判斷）；["?", 說明] 表示要使用者自己勾
  when  now 這一擊就算；state 先做某件事才有（行動結束、擊殺、施放後…）
  state 狀態名稱；max／unit 可疊層數與單位；sub 互斥組（SubType）；buff 來源編號
}
代碼名稱取自遊戲資料的 BuffType、BuffConditionType 列舉。"""
import re
from collections import defaultdict

import battle_fx as BX

L = BX._list
# 子效果放在哪個參數
KIDS = {**{t: 6 for t in (7, 8, 34, 96, 101, 105, 116, 123, 143, 146, 91, 178, 212, 221, 243)}, **{t: 4 for t in (23, 27, 38, 40, 49, 52, 72, 73, 125, 202, 160, 238, 35)}}
NOW = {1, 2, 6, 7, 21, 34, 35, 40, 52, 55, 82, 89, 91, 96, 98, 101, 125, 128}  # 這一擊就會算進去的機制
WHEN = {8: "造成傷害後", 23: "觸發後", 27: "範圍技能命中後", 38: "觸發後", 49: "擊殺後", 72: "造成傷害後", 73: "死亡時", 116: "回合開始時", 123: "回合開始或行動結束時", 143: "造成傷害後",
        146: "施放技能後", 160: "死亡時", 178: "回合開始時", 202: "行動結束時", 212: "獲得效果時", 221: "受到傷害前", 238: "失去效果時", 243: "施放前"}
OWN = {"ATMul": "buffPctPhys", "MagicMul": "buffPctMag", "PsyDmgMul": "dmgPhys", "MagicDmgMul": "dmgMag", "SkillDmgMul": "dmgSkill", "BFSkillDmgMul": "dmgSkillAoe",
       "CriticalRateAdd": "critRate", "CriticalDamageAdd": "critDmg", "IgnoreDFMul": "defIgnore"}  # 遊戲只有一種無視防禦，物理、魔法共用
FOE = {"DFMul": ("defDebuff", -1), "MagicDFMul": ("mdefDebuff", -1), "PsyDmgRecvMul": ("dmgPhys", 1), "MagicDmgRecvMul": ("dmgMag", 1),
       "RecvCriticalRateAdd": ("critRate", 1), "RecvCriticalDamageAdd": ("critDmg", 1), "RecvBFSkillDmgMul": ("dmgSkillAoe", 1)}
PAIR = {frozenset(("buffPctPhys", "buffPctMag")): "buffPct", frozenset(("dmgPhys", "dmgMag")): "dmgGen", frozenset(("restrainPhys", "restrainMag")): "restrain",
        frozenset(("defDebuff", "mdefDebuff")): "bothDefDebuff"}
COUNT = {1: "自身弱化數", 2: "敵軍弱化數", 3: "敵軍強化數", 4: "自身強化數"}


class Decoder:
    def __init__(self, skills, buffs, props):
        self.sk, self.bf = skills, buffs
        self.pm = {k: re.sub(r"^PropertyModifyType_", "", str(v)) for k, v in props.items()}

    def name(self, i):
        return (self.bf.get(i) or {}).get("Name") or f"效果{i}"

    def cond(self, b, combat):
        """battle_fx 看不懂的條件，用列舉名稱補成可讀說明；純粹標示來源的直接略過"""
        out = []
        raw = [(b.get(f"Condition{n}Type"), L(b.get(f"Condition{n}Param"))) for n in ("", 2, 3)]
        for c in BX._cond(b, combat):
            m = c[0] == "?" and re.match(r"條件(\d+)\[", c[1])
            out.append(self.label(int(m[1]), next(p for t, p in raw if t == int(m[1]) and f"條件{t}{p}" == c[1])) if m else c)
        return out

    def label(self, t, p):
        a = lambda i, d=0: p[i] if len(p) > i and p[i] is not None else d
        n = lambda i: self.name(i)
        if t in (10, 12, 39, 58, 67, 79):  # BuffID：[編號, 1 有 0 沒有]
            return ["has", a(0), 1 if a(1, 1) else 0, n(a(0))]
        if t in (17, 21, 48, 55, 57):  # BuffSubType：[互斥組, 比較, 層數]
            nm = next((b.get("Name") for b in self.bf.values() if b.get("SubType") == a(0) and b.get("Name")), f"狀態{a(0)}")
            return ["layer", a(0), a(2, 1) if t == 48 else 1, nm]
        if t == 14:
            return ["pvp", a(0)]
        if t == 6:
            return ["mixed"] if a(0) == 1 else ["pure"]
        if t in (15, 37, 23):
            return ["?", {15: "強化數量", 37: "效果數量", 23: "弱化數量"}[t], *p]
        if t == 20 or t == 2:
            return ["around", a(0), a(1), a(2, 1)]
        names = {3: "地形", 35: "地形", 40: "地形", 41: "地形效果", 5: "防禦地形", 8: "指定英雄", 11: "附近有指定英雄", 13: "回合數", 16: "射程", 36: "士兵兵種", 38: "移動力", 42: "效果數量",
                 43: "陣營兵種數", 44: "陣營兵種數", 46: "場上人數", 47: "性別", 49: "場上有某狀態", 50: "非召喚物", 51: "陣亡人數", 53: "全隊效果數", 61: "敵軍血量人數", 78: "地形效果數", 63: "場上人數", 99: "同機制效果數"}
        return ["?", names.get(t, f"條件{t}"), *p]

    def decode(self, sid, active=False):
        s, rows = self.sk.get(sid) or {}, []
        for b in L(s.get("PassiveBuffs_ID")):
            self.walk(b, False, [], "now", "", rows)
        # 主動技能自己掛的效果：Self 給自己、Target／Buffs 給目標（標弱化的才算到敵軍）
        for f, foe in (("SelfBuffs_ID", False), ("Buffs_ID", None), ("TargetBuffs_ID", None)):
            for b in L(s.get(f)):
                row = self.bf.get(b) or {}
                once = f == "SelfBuffs_ID" and not row.get("Time")
                self.walk(b, bool(row.get("IsDebuff")) if foe is None else foe, [["this"]] if once else [], "now" if once else "state", "使用本技能時" if once else "施放後", rows)
        return self.merge(rows)

    def walk(self, bid, foe, cond, when, via, rows, seen=frozenset()):
        b = self.bf.get(bid)
        if not b or bid in seen or len(seen) > 7:
            return
        t, seen = b.get("BuffType"), seen | {bid}
        c = cond + [x for x in self.cond(b, t in (6, 89)) if x not in cond and x != ["?", "依層數"]]
        c = [x for x in c if not (x[0] == "layer" and any(y[0] == "layer" and y[1] == x[1] and y[2] > x[2] for y in c))]
        state = b.get("Name") or via
        self.props(b, t, foe, c, when, state, via, rows)
        q = L(b.get("BuffTypeParam4")) + [0] * 40
        if t in (71, 283, 94):  # 技能替換、音效、技能修改：參數是技能編號
            return
        ref = lambda i: [k for k in L(b.get(f"BuffTypeParam{i}")) if isinstance(k, int) and k > 10000 and k not in (15000, 20000, 25000, 30000) and k in self.bf]
        kids = [k for k in L(b.get(f"BuffTypeParam{KIDS[t]}")) if isinstance(k, int) and k > 1000 and k in self.bf] if t in KIDS else ref(6) or ref(7) or ref(4)
        if t in (28, 51, 56, 93, 150, 179, 180, 299):  # 觸發另一個技能：效果掛在那個技能上
            for i in (4, 6, 1):
                for sid in L(b.get(f"BuffTypeParam{i}")):
                    sk = self.sk.get(sid) if isinstance(sid, int) and sid > 1000 else None
                    for f, tgt in (("SelfBuffs_ID", False), ("Buffs_ID", None), ("TargetBuffs_ID", None)):
                        for k in L((sk or {}).get(f)):
                            row = self.bf.get(k) or {}
                            self.walk(k, bool(row.get("IsDebuff")) if tgt is None else tgt, c, "state", "觸發技能後", rows, seen)
        if not kids:
            return
        pick = b.get("BuffTypeParam2") or 0
        if t in (7, 8, 27, 91, 101, 52, 143) and pick < len(kids):
            return  # 從清單隨機挑幾個，不能當成固定效果
        w, v = when, via
        if t not in NOW:
            w, v = "state", WHEN.get(t, "取得狀態後")
        if t in (7, 101):
            if q[0] != 1:
                w, v = "state", "交戰後"
            if (b.get("BuffTypeParam1") or 0) < 10000:
                c = c + [["?", f"機率{(b.get('BuffTypeParam1') or 0) / 100:g}%"]]
            c = c + ([["role", q[1]]] if q[1] in (1, 2) else [])
            code = {1: ["dist", 1], 2: ["dist", 2], 12: ["dmg", "phys"], 13: ["dmg", "magic"], 7: ["cast"], 8: ["cast"], 10: ["cast"], 9: ["normal"]}
            if q[2]:
                c = c + [code.get(q[2], ["?", f"攻擊類型{q[2]}"])]
            if q[3]:
                c = c + [BX._versus(q[3])]
            if q[6]:
                c = c + [["foedeb"]]
            if q[17]:
                c = c + [["moved", q[17]]]
            if q[7]:
                c = c + [["stat>", BX.STAT[q[7]]] if q[7] in BX.STAT else ["?", f"比較屬性{q[7]}"]]
            if q[11]:
                c = c + [["foearmy", q[11]]]
            if q[4] or q[5] or any(q[8:11] + q[12:17]):
                c = c + [["?", "附加前提"]]
        elif t in (34, 96):
            if b.get("BuffTypeParam2") == 1:
                c, foe = c + [["near", b.get("BuffTypeParam1") or 1]], not foe
            elif any(q):
                c = c + [["army", *[x for x in q if x]]]
        elif t in (52, 91, 125):
            c = c + [["cast"] if t != 91 else ["?", "造成傷害前"]]
        for k in kids:
            f = foe
            if t in (7, 101):
                f = foe != (b.get("BuffTypeParam3") == 2)
            elif t not in (34, 40, 96):  # 其他機制的對象寫法不一，用弱化標記分辨
                f = foe or bool(self.bf[k].get("IsDebuff"))
            self.walk(k, f, c, w, v, rows, seen)

    def props(self, b, t, foe, c, when, state, via, rows):
        base = {"if": c, "when": when, "state": state, "via": via, "sub": b.get("SubType"), "buff": b.get("ID")}
        q = L(b.get("BuffTypeParam4")) + [0] * 8

        def put(name, v, **kw):
            m = re.match(r"(Hero|Soldier)[12]_(\w+)$", name)
            if not m or not v:
                return
            for n in (["ATMul", "MagicMul", "DFMul", "MagicDFMul"] if m[2] == "AllMul" else [m[2]]):
                if foe:
                    if n not in FOE:
                        continue
                    stat, sign = FOE[n]
                    if v * sign <= 0:
                        continue
                    rows.append({**base, "stat": stat, "val": abs(v) / 100, "who": "enemy", "part": m[1], **kw})
                elif n in OWN and v > -20000:  # -20000 以下是屬性替換
                    rows.append({**base, "stat": OWN[n], "val": v / 100, "who": "hero" if m[1] == "Hero" else "sol", **kw})
        kw = {}
        p6 = L(b.get("BuffTypeParam6")) + [0] * 8
        if t in (6, 89) and p6[6] == 1:  # 逐層疊加
            nm = next((x.get("Name") for x in self.bf.values() if x.get("SubType") == p6[4] and x.get("Name")), "層") if p6[4] else COUNT.get({(1, 2): 1, (2, 2): 2, (2, 3): 3, (1, 3): 4}.get((p6[0], p6[1])), "層")
            kw = {"max": p6[7] or None, "unit": nm, "layered": 1}
        if t == 1 and q[2] in COUNT and q[4] > 0:
            kw = {"max": q[4], "unit": COUNT[q[2]]}
        elif t == 89 or t == 6:
            pass
        for i in range(1, 6):
            put(self.pm.get(b.get(f"Property{i}_ID"), ""), b.get(f"Property{i}_Value") or 0, **kw)
        if t in (2, 55) and b.get("BuffTypeParam1"):
            v, top = b["BuffTypeParam1"], b.get("BuffTypeParam2") or 0
            put(self.pm.get(b.get("BuffTypeParam5"), ""), v, max=max(1, round(abs(top / v))) if top else 1, unit="移動格數" if t == 2 else "距離格數")
        if t in (82, 118) and b.get("BuffTypeParam1"):  # 82 依距離、118 依目標移動力
            v, top = b["BuffTypeParam1"], b.get("BuffTypeParam2") or 0
            put(self.pm.get(b.get("BuffTypeParam5"), ""), abs(v), max=max(1, round(abs(top / v))) if top else 1, unit="目標移動力" if t == 118 else "接近格數")
        if t == 37 and b.get("BuffTypeParam1"):
            v, top = b["BuffTypeParam1"], b.get("BuffTypeParam2") or 0
            put(self.pm.get(b.get("BuffTypeParam5"), ""), v, max=max(1, round(abs(top / v))) if top else 1, unit="自身強化數")
        # 克制類：[攻, 防, 智, 魔防, 傷害]。98、86 掛在目標身上時，正值是「施加者打他」的加成；95 是對特定性別
        if (t == 98 and foe) or t == 95:
            for i, st in ((0, "restrainPhys"), (2, "restrainMag"), (4, "dmgGen")):
                if q[i] > 0:
                    rows.append({**base, "stat": st, "val": q[i], "who": "both", "if": c + ([["?", "目標性別"]] if t == 95 else [])})
        if t == 98 and foe:
            n = max(-(q[1] or 0), -(q[3] or 0))
            if n > 0:
                rows.append({**base, "stat": "enemyRestrainDef", "val": n, "who": "enemy", "part": "Hero"})

    def merge(self, rows):
        """同一條件下：物理＋魔法併成一項、英雄＋士兵併成部隊；同值的階梯條件併成層數"""
        g = {}
        for r in rows:
            k = (repr(r["if"]), r["when"], r["state"], r["sub"] if r.get("max") else 0, r.get("max"), r.get("unit"), r["buff"])
            g.setdefault(k, []).append(r)
        out = []
        for rs in g.values():
            cell = defaultdict(set)
            for r in rs:
                cell[(r["who"], r["val"])].add(r["stat"])
            eff = []
            for (who, val), st in cell.items():
                for p, one in PAIR.items():
                    if p <= st:
                        st = (st - p) | {one}
                eff += [[s, val, who] for s in sorted(st)]
            for e in list(eff):  # 士兵只有攻擊、沒有智力：英雄攻智＋士兵攻擊＝整個部隊
                if e[2] != "hero" or e not in eff:
                    continue
                twin = next((x for x in eff if x[2] == "sol" and x[1] == e[1] and (x[0] == e[0] or (e[0] == "buffPct" and x[0] == "buffPctPhys"))), None)
                if twin:
                    eff.remove(twin)
                    e[2] = "both"
            b = {k: rs[0][k] for k in ("if", "when", "state", "via", "sub", "buff", "max", "unit") if rs[0].get(k) is not None}
            for s, v, w in eff:
                e = {**b, "stat": s, "val": v, "who": w}
                if e not in out:
                    out.append(e)
        return self.tiers(self.ladder(self.exclusive(out)))

    @staticmethod
    def tiers(rows):
        """血量分段（>85%、>70%、>40% 各加一點，互斥組不同所以相加）→ 一筆，val 是全部成立時的總和"""
        g = defaultdict(list)
        for i, r in enumerate(rows):
            hp = [c for c in r["if"] if c[0] == "hp"]
            if len(hp) == 1 and not r.get("max"):
                g[(r["stat"], r["who"], r["when"], hp[0][1], hp[0][2][0], repr([c for c in r["if"] if c[0] != "hp"]))].append((i, r, hp[0]))
        used, out = set(), []
        for rs in g.values():
            if len(rs) < 2 or len({x[1].get("sub") for x in rs}) < len(rs) or len({x[2][3] for x in rs}) < len(rs):
                continue
            used |= {x[0] for x in rs}
            r = rs[0][1]
            out.append({**r, "val": round(sum(x[1]["val"] for x in rs), 2), "if": [c for c in r["if"] if c[0] != "hp"], "tiers": [[*x[2][1:], x[1]["val"]] for x in rs]})
        return [r for i, r in enumerate(rows) if i not in used] + out

    @staticmethod
    def exclusive(rows):
        """同一效果因「有沒有某專屬狀態」各列一份、數值相同：去掉該條件只留一份"""
        out = []
        for r in rows:
            flip = [c for c in r["if"] if c[0] == "has"]
            for c in flip:
                rest = [x for x in r["if"] if x != c]
                other = [*c]
                other[2] = 1 - c[2]
                if any(x["stat"] == r["stat"] and x["val"] == r["val"] and x["who"] == r["who"] and other in x["if"] and [y for y in x["if"] if y != other] == rest for x in rows):
                    r = {**r, "if": rest}
            if not any(all(x.get(k) == r.get(k) for k in ("stat", "val", "who", "if", "when", "max")) for x in out):
                out.append(r)
        return out

    @staticmethod
    def ladder(rows):
        """「至少 1 名／2 名／3 名各 +5%」或「1／2／3 層分別 10／20／30%」→ 每層數值＋最高層數"""
        g, used, out = defaultdict(list), set(), []
        for i, r in enumerate(rows):
            if r.get("max"):
                continue
            for j, c in enumerate(r["if"]):
                if c[0] not in ("around", "layer", "ally", "foes", "?"):
                    continue
                for k in range(1, len(c)):
                    if isinstance(c[k], int) and 0 < c[k] < 50:
                        key = [*c]
                        key[k] = "n"
                        g[(r["stat"], r["who"], r["when"], repr(r["if"][:j] + [key] + r["if"][j + 1:]), j)].append((c[k], i, key))
        for rs in sorted(g.values(), key=len, reverse=True):
            rs = sorted({x[0]: x for x in rs if x[1] not in used}.values())
            ns, vs = [x[0] for x in rs], [rows[x[1]]["val"] for x in rs]
            if len(rs) < 2 or ns != list(range(1, len(rs) + 1)):
                continue
            if len(set(vs)) > 1 and any(abs(v - vs[0] * n) > 0.01 for v, n in zip(vs, ns)):
                continue
            first, key = rows[rs[0][1]], rs[0][2]
            used |= {x[1] for x in rs}
            out.append({**first, "max": len(rs), "unit": key[3] if key[0] == "layer" else key[1] if key[0] == "?" else "名", "count": key, "if": [x for x in first["if"] if [a for a in x if not isinstance(a, int)] != [a for a in key if not isinstance(a, int) and a != "n"]]})
        return [r for i, r in enumerate(rows) if i not in used] + out


# ---------------------------------------------------------------------------
# 接到計算器的 mechanics：拆包為準，修正對象、條件、常駐與否並補上漏收；拆包沒有對應欄位的才留文字版
# ---------------------------------------------------------------------------
SPLIT = {"buffPct": ("buffPctPhys", "buffPctMag"), "atkPct": ("buffPctPhys",), "magPct": ("buffPctMag",), "dmgGen": ("dmgPhys", "dmgMag"), "restrain": ("restrainPhys", "restrainMag"),
         "defIgnore": ("defIgnorePhys", "defIgnoreMag"), "bothDefDebuff": ("defDebuff", "mdefDebuff"), "enemyRestrainDef": ("enemyRestrainDef", "defDebuff", "mdefDebuff")}
NAME = {"buffPct": "攻擊、智力", "buffPctPhys": "攻擊", "buffPctMag": "智力", "dmgGen": "造成傷害", "dmgPhys": "造成物理傷害", "dmgMag": "造成魔法傷害", "dmgSkill": "技能傷害", "dmgSkillAoe": "範圍技能傷害",
        "critRate": "暴擊率", "critDmg": "暴擊傷害", "defIgnore": "無視防禦", "defDebuff": "敵防禦", "mdefDebuff": "敵魔防", "bothDefDebuff": "敵雙防", "restrain": "克制", "restrainPhys": "克制(物)", "restrainMag": "克制(魔)"}
ARMY = {1: "步兵", 2: "槍兵", 3: "騎兵", 4: "飛兵", 5: "水兵", 6: "弓兵", 7: "法師", 8: "僧侶", 9: "刺客", 10: "魔物"}
WORD = {"cast": "使用技能時", "normal": "普通攻擊時", "mixed": "自身為混合部隊", "pure": "自身不是混合部隊", "foedeb": "敵軍有弱化效果", "foe<": "生命百分比高於敵軍", "foe>": "生命百分比低於敵軍",
        "foe=": "生命百分比與敵軍相同", "foe>=": "敵軍生命百分比不低於自身", "move<=": "敵軍移動力不超過自身"}


def parts(stat):
    return SPLIT.get(stat, (stat,))


def say(c, army=ARMY):
    k, a = c[0], c[1:]
    if k in WORD:
        return WORD[k]
    if k == "hp":
        return {"hero": "英雄", "sol": "士兵"}.get(a[0], "") + f"生命{ {'<': '低於', '>': '高於', '=': '等於', '<=': '不高於', '>=': '不低於'}.get(a[1], a[1])}{a[2]:g}%"
    if k == "foehp":
        return f"敵軍生命{ {'<': '低於', '>': '高於', '=': '等於', '>=': '不低於'}.get(a[0], a[0])}{a[1]:g}%"
    if k == "role":
        return "主動進入戰鬥" if a[0] == 1 else "被攻擊進入戰鬥"
    if k == "dist":
        return {1: "近戰攻擊", 2: "遠程攻擊"}.get(a[0], f"攻擊類型{a[0]}")
    if k == "army":
        return "自身為" + "、".join(army.get(x, str(x)) for x in a)
    if k in ("near", "foes"):
        return f"敵軍在{a[0]}格內"
    if k in ("ally", "around"):
        return f"{a[0]}格內有友軍" if k == "ally" or not a[1] else f"{a[0]}格內有敵軍"
    if k == "alone":
        return f"{a[0]}格內沒有友軍"
    if k in ("has", "layer"):
        return f"沒有[{a[2]}]" if k == "has" and not a[1] else f"有[{a[2]}]" + (f"{a[1]}層" if k == "layer" and isinstance(a[1], int) and a[1] > 1 else "")
    if k == "mark":
        return ("自身" if a[0] == 1 else "敵軍") + {2: "有弱化效果", 3: "有強化效果", 4: "有特定標記"}.get(a[1], "技能冷卻符合")
    if k == "moved":
        return f"移動{a[0]}格以上" if a[0] > 0 else f"移動不到{-a[0]}格"
    if k == "stat>":
        return {"AT": "攻擊", "DF": "防禦", "DEX": "技巧"}.get(a[0], str(a[0])) + "高於敵軍"
    if k == "cover":
        return "處於防禦地形" if a[0] else "不處於防禦地形"
    if k == "job":
        return "指定職業"
    if k == "buffs":
        return f"自身有{a[0]}個以上強化"
    if k == "dmg":
        return "物理傷害" if a[0] == "phys" else "魔法傷害"
    return str(a[0]) if a else k


def quote(text, val, tiers=False, stat=""):
    """說明原文中講到這個數值的那一句，給畫面看；不參與計算"""
    for cl in re.split(r"[。\n；]", text):
        kw = "防" if "Debuff" in stat else "攻|智|屬性" if stat.startswith("buffPct") else "暴擊" if stat.startswith("crit") else "無視" if stat == "defIgnore" else "傷害"
        if re.search(rf"(?:{kw})[^。]{{0,16}}(?<![\d.]){val:g}%", cl) and not re.search(rf"遭受[^，。]{{0,8}}傷害(?:降低|減少){val:g}%$", cl) and (not tiers or re.search("越[高低多少]", cl)):
            return re.sub(r"^\[(?:被動|主動|物理傷害|魔法傷害)\]", "", cl.strip())[:90]
    return ""


def readable(c):
    """網頁自己能判斷的條件"""
    return c[0] not in ("?", "has", "layer", "around", "mark", "cast", "normal", "pvp", "pure", "this")


def fix_entry(entry, rows, src, key, log, active_part=None, text="", fill=True):
    """entry：passives／conditions／sliders。回傳修正筆數"""
    if not entry:
        return
    idx = defaultdict(list)
    for r in rows:
        for s in parts(r["stat"]):
            if r not in idx[(s, round(r["val"], 2))]:
                idx[(s, round(r["val"], 2))].append(r)
    # 「血量越高／越低」：人工折算的層數換成拆包的實際門檻
    for r in [r for r in rows if r.get("tiers") and r["when"] == "now"]:
        for kind in ("sliders", "conditions"):
            for x in list(entry.get(kind) or []):
                e = x["effects"][0]
                total = (e.get("val") or 0) if kind == "conditions" else (e.get("per") or 0) * (x.get("max") or 0)
                if x.get("tiers") or x.get("fbGroup") or len({tuple(parts(q["stat"])) for q in x["effects"]}) > 1 or not set(parts(e["stat"])) & set(parts(r["stat"])) or abs(total - r["val"]) > 0.05 or not re.search("血量|生命", str(x.get("desc")) + str(x.get("name"))):
                    continue
                entry[kind].remove(x)
                cond = [c for c in r["if"] if c[0] != "this"]
                who = {"stat": r["stat"], "val": r["val"], "label": f"{NAME.get(r['stat'], r['stat'])} +{r['val']:g}%", "who": r["who"], "whoSrc": "data"}
                text = "、".join(say(["hp", *q[:3]]) + f" +{q[3]:g}%" for q in r["tiers"])
                entry["conditions"].append({"id": x["id"], "src": x.get("src") or src, "desc": f"{NAME.get(r['stat'], r['stat'])}依血量提升，最高 {r['val']:g}%（{text}，可相加）", "if": cond, "tiers": r["tiers"], "effects": [who]})
                log["血量分段改用拆包"].append(f"{key} {r['stat']} {r['val']:g}")
    loose, hit, seen_stat = set(), [], set()

    def match(e):
        v, got = round(float(e.get("val", e.get("per")) or 0), 2), []
        for s in parts(e["stat"]):
            seen_stat.add(s)
            got += [r for r in idx.get((s, v), []) if r not in got]
        if got:
            hit.extend(got)
        else:
            loose.update(parts(e["stat"]))
        return got

    def refine(e, got):
        who = {r["who"] for r in got}
        if len(who) == 1 and e.get("whoSrc") != "manual":
            w = who.pop()
            if e.get("who") != w:
                log["對象"].append(f"{key} {e['stat']}{e.get('val', e.get('per'))} {e.get('who')}→{w}")
                e["who"], e["whoSrc"] = w, "data"
        cover = {s for r in got for s in parts(r["stat"])}
        have = parts(e["stat"])
        if len(have) == 2 and len(cover & set(have)) == 1:  # 文字只寫「傷害」，拆包只有物理或魔法
            log["屬性"].append(f"{key} {e['stat']}→{(cover & set(have))}")
            e["stat"] = (cover & set(have)).pop()

    keepp = []
    for p in entry.get("passives") or []:
        got = match(p)
        if got:
            refine(p, got)
        need = [r for r in got if r["when"] == "now" and [c for c in r["if"] if c[0] != "this"]]
        if got and len(need) == len(got) and len({repr(r["if"]) for r in need}) == 1:
            r = need[0]
            cond = [c for c in r["if"] if c[0] != "this"]
            log["常駐改有條件"].append(f"{key} {p['stat']}{p['val']} {'、'.join(map(say, cond))}")
            entry.setdefault("conditions", []).append({"id": f"{key}_d{len(entry['conditions'])}", "src": p.get("src") or src, "desc": f"{p.get('desc') or p.get('label')}（{'、'.join(map(say, cond))}）",
                                                       "if": cond, "effects": [{k: v for k, v in p.items() if k in ("stat", "val", "label", "who", "whoSrc", "buffSubType")}]})
        else:
            keepp.append(p)
    keepc = []
    for c in entry.get("conditions") or []:
        if c.get("fbGroup") or c.get("if"):
            [match(e) for e in c["effects"]]
            keepc.append(c)
            continue
        gots = [match(e) for e in c["effects"]]
        for e, g in zip(c["effects"], gots):
            if g:
                refine(e, g)
        full = [g for g in gots if g]
        ifs = {repr([x for x in r["if"] if x[0] != "this"]) for g in full for r in g if r["when"] == "now"}
        if full and len(full) == len(gots) and len(ifs) == 1 and all(r["when"] == "now" for g in full for r in g):
            r = full[0][0]
            cond = [x for x in r["if"] if x[0] != "this"]
            if r.get("tiers"):
                c["tiers"] = r["tiers"]
            if not cond and not r.get("tiers") and not r.get("max") and not c.get("altId"):
                log["一定成立改預設開"].append(f"{key} {c['desc'][:40]}")
                c["always"] = 1  # 不改成常駐：「進入戰鬥時」的加成不在遊戲面板裡，交戰頁校正面板時要分得出來（dg3 實測）
            c["if"] = cond
        keepc.append(c)
    for s in entry.get("sliders") or []:
        for e in s["effects"]:
            g = match(e)
            if g:
                refine(e, g)
    # 補漏：這一擊就會算、舊資料同屬性也沒有以別種形式（合計、折算）收過
    groups = {}
    for r in rows:
        ps = set(parts(r["stat"]))
        if r in hit or r["when"] != "now" or r["val"] <= 0 or ps & loose or (active_part is not None and (["this"] in r["if"]) != active_part):
            continue
        if any(c[0] in ("?", "mark", "layer") or (c[0] == "dist" and c[1] not in (1, 2)) for c in r["if"]):
            log["條件讀不懂未補"].append(f"{key} {'、'.join(map(say, r['if']))} {r['stat']}{r['val']:g}")
            continue
        if any(set(parts(h["stat"])) & ps and h["if"] == r["if"] and h["who"] == r["who"] for h in hit):
            continue
        if not fill or (not r["if"] and not re.search(rf"(?<![\d.]){r['val']:g}%", text)):
            log["文字沒提到未補"].append(f"{key} {r['stat']}{r['val']:g}")
            continue
        base = [h for h in hit if h.get("sub") == r.get("sub") and set(parts(h["stat"])) & ps and h["who"] == r["who"]]
        if base:  # 同互斥組：條件更嚴的版本取代基本值，只補差額
            low = max(h["val"] for h in base)
            if r["val"] <= low or not all(c in r["if"] for h in base for c in h["if"]):
                continue
            r = {**r, "val": round(r["val"] - low, 2), "state": r["state"] + "差額"}
        groups.setdefault((repr(r["if"]), r["state"], r.get("max"), repr(r.get("tiers"))), []).append(r)
    ladder = defaultdict(int)
    for rs in groups.values():
        for r in rs:
            ladder[(r["stat"], r["who"])] += 1
    for rs in groups.values():
        rs = [r for r in rs if ladder[(r["stat"], r["who"])] == 1]  # 同屬性好幾個分段的留給人看，不自動加
        if not rs:
            continue
        r = rs[0]
        cond = [c for c in r["if"] if c[0] != "this"]
        eff = [{"stat": x["stat"], "val": x["val"], "label": f"{NAME.get(x['stat'], x['stat'])} {'-' if 'Debuff' in x['stat'] else '+'}{x['val']:g}%", "who": x["who"], "whoSrc": "data"} for x in rs]
        words, orig = "、".join(map(say, cond)), quote(text, rs[0]["val"], bool(rs[0].get("tiers")), rs[0]["stat"])
        desc = orig + (f"（{words}）" if words and orig.startswith("反之") else "") if orig else (words + "：" if words else "") + "、".join(e["label"] for e in eff)
        log["補漏"].append(f"{key} {desc}" + (f" ×{r['max']}{r.get('unit')}" if r.get("max") else "") + (" 分段" if r.get("tiers") else ""))
        if r.get("max"):
            entry.setdefault("sliders", []).append({"id": f"{key}_n{len(entry['sliders'])}", "src": src, "name": f"{r['state'] or key}（{r.get('unit')}）", "unit": "層" if len(str(r.get("unit"))) > 3 else r.get("unit"), "max": r["max"],
                                                    "desc": f"每{r.get('unit')}：{desc}", "if": cond, "effects": [{**{k: v for k, v in e.items() if k != "val"}, "per": e["val"]} for e in eff]})
        elif cond or r.get("tiers"):
            keepc.append({"id": f"{key}_n{len(keepc)}", "src": src, "desc": desc + ("（依血量分段，此為最高）" if r.get("tiers") else ""), "if": cond, "effects": eff, **({"tiers": r["tiers"]} if r.get("tiers") else {})})
        else:
            keepp += [{"src": src, **e, "desc": desc} for e in eff]
    entry["passives"], entry["conditions"] = keepp, keepc
    for s in sorted(loose):
        log["保留文字版"].append(f"{key} {s}")


def BX_text(skills, sid):
    return re.sub(r"<[^>]+>", "", (skills.get(sid) or {}).get("Desc") or "")


def apply(payload, skills, buffs, props, talent_ids, equip_skill, soldier_skill):
    d, mech, log = Decoder(skills, buffs, props), payload["mechanics"], defaultdict(list)
    heroes, flat = {str(h["id"]): h for h in payload["heroes"]}, lambda s: re.sub(r"\s|<[^>]+>", "", s or "")
    for hid, m in mech["heroes"].items():
        for part, tid in ((m, talent_ids.get(hid)), (m.get("sp"), talent_ids.get(f"{hid}_sp"))):
            h = heroes.get(hid) or {}
            shown = (next((j.get("talent_desc") for j in h.get("jobs") or [] if j.get("is_sp") and j.get("talent_desc")), "") if part is not m else h.get("talent_desc")) or ""
            if part and tid and flat(shown) != flat(BX_text(skills, tid)):  # 天賦改版過：編號指到舊版就換成文字相同的那一個
                tid = next((i for i, s in skills.items() if s.get("Desc") and flat(BX_text(skills, i)) == flat(shown)), None) if shown else None
                log["天賦編號換版"].append(f"{h.get('name')} → {tid}")
            if part and tid:
                fix_entry(part, d.decode(tid), "天賦", f"t_{tid}", log, text=BX_text(skills, tid))
    info = {str(k): v for k, v in payload["skills"].items()} if isinstance(payload["skills"], dict) else {str(s["id"]): s for s in payload["skills"]}
    for sid, m in mech["skills"].items():
        rows, act = d.decode(int(sid)), bool((info.get(sid) or {}).get("is_active"))
        nm = (info.get(sid) or {}).get("name", "")
        same = bool(m.get("passive_only")) and m["passive_only"].get("conditions") is m.get("conditions")
        if m.get("passive_only") and not same:
            fix_entry(m["passive_only"], [r for r in rows if ["this"] not in r["if"]], f"被動:{nm}", f"psk_{sid}", log, False if act else None, BX_text(skills, int(sid)))
        fix_entry(m, rows, "技能", f"sk_{sid}", log, text=BX_text(skills, int(sid)))
        if same:
            m["passive_only"] = {k: m[k] for k in ("passives", "conditions", "sliders")}
    for cat, ids, src in (("equips", equip_skill, "裝備"), ("soldiers", soldier_skill, "士兵")):
        for eid, m in mech[cat].items():
            if ids.get(int(eid)):
                rows = [r for r in d.decode(ids[int(eid)]) if r["if"] or r["when"] != "now" or r.get("max")]  # 無條件屬性已由 skill_props 收
                fix_entry(m, rows, src, f"{cat[0]}_{eid}", log, text=BX_text(skills, ids[int(eid)]), fill=cat == "equips")  # 士兵自己的攻擊特性由 soldiers[].trait 計算
    names = {str(e["id"]): e["name"] for e in payload["equips"]}
    for eid, sid in equip_skill.items():  # 無條件的負面效果（低階武器「造成傷害 -10%」）
        bad = [r for r in d.decode(sid) if sid and r["when"] == "now" and not r["if"] and not r.get("max") and r["stat"].startswith("dmg") and r["val"] < 0]
        if bad and str(eid) in names:
            m = mech["equips"].setdefault(str(eid), {"name": names[str(eid)], "passives": [], "conditions": [], "sliders": []})
            m["passives"] += [{"stat": r["stat"], "val": r["val"], "label": f"{NAME[r['stat']]} {r['val']:g}%", "who": r["who"], "whoSrc": "data"} for r in bad]
            log["負面效果"].append(f"{names[str(eid)]} {bad[0]['stat']}{bad[0]['val']:g}")
    return log
