"""完整部隊交戰用的防禦、減傷、戰前降防效果：直接由拆包 Buff 欄位產生，不解析說明文字。

輸出 payload["battle_fx"]：
  soldiers / equips / skills / res：{id: [效果...]}
  talents：{"55" 或 "55_sp": [1～6 星各一組效果]}（與前一星相同時存 null）
  talent_stars：{"55": {"4": {t 該星級說明, m 天賦機制的數值, c 攻擊轉換比例}}}，index.html 的 talentAtStar 用來換掉滿星數值；
     沒有列出的星級代表和滿星相同，或形狀不同換不了（列在 talent_odd，網頁沿用滿星）
效果 = {k, w, v, if}
  k  df／mdf 防禦、魔防 %　rp／rm 遭受物理、魔法傷害 %（負值＝減傷）　sp／sm 同上但獨立相乘
     atk／mag 攻擊、智力 %　dp／dm 造成物理、魔法傷害 %（這四項只收作用在對手的）
     rr 遭受遠程傷害 %　deb 戰前使對手帶弱化效果（v 固定 1）
     cd／cm 被 vs 兵種攻擊時防禦、魔防的克制係數 %（和一般加成分開相乘）
     cv 屬性轉換：src 的 v% 加到 dst　first 先攻　nofirst 無法先攻　nofix 免疫固定傷害　nocr 無視兵種克制
     fix 戰前固傷：src 的 v 倍（src 為 maxhp、hp 時是目標生命的 v%），對英雄與士兵各扣一次
     heal 戰前回血：回最大生命的 v%；hl 遭受治療效果增減 %
     move：v 是攻擊前每移動 1 格的數值，move 是上限
  w  h 英雄、s 士兵；f 開頭表示作用在對手（fh、fs）
  if 條件清單，全部成立才算，見 _cond 與網頁 btFxOk；看不懂的條件記成 ["?", 說明]，網頁一律當作不成立
"""
import re

KIND = {"DFMul": "df", "MagicDFMul": "mdf", "PsyDmgRecvMul": "rp", "MagicDmgRecvMul": "rm",
        "SuperPsyDmgRecvMul": "sp", "SuperMagicDmgRecvMul": "sm", "RangeDmgRecvMul": "rr"}
RECV = ("rp", "rm", "sp", "sm", "rr")
OP = {1: "<", 2: ">", 3: "=", 4: "<=", 5: ">="}
STAT = {1: "AT", 2: "DF", 5: "DEX"}  # 交戰前附加 Param4[7]：自身哪個屬性高於對手
SRC = {1: "Magic", 2: "maxhp", 3: "AT", 4: "DF", 5: "MagicDF", 6: "hp", 7: "DF+MagicDF", 8: "min", 9: "AT+Magic", 20: "max"}  # 固定傷害 Param2
CONV = {1: "AT", 2: "Magic", 3: "DF", 4: "MagicDF", 5: "DEX"}
STEP = {47: ("rp", "h"), 52: ("rm", "h"), 82: ("rp", "s"), 84: ("rm", "s")}
SOL = {79: "df", 80: "mdf", 82: "rp", 84: "rm"}  # 地形（20）、每個強化（37）的士兵屬性代碼
FOE = {"ATMul": "atk", "MagicMul": "mag", "PsyDmgMul": "dp", "MagicDmgMul": "dm"}
AURA = {"ATMul": "aat", "DFMul": "adf", "MagicDFMul": "amd"}  # 給友軍的光環，自己的士兵也吃得到（di3 實測；英雄的已在面板）
FOE_STEP = {46: ("dp", "h"), 51: ("dm", "h"), 81: ("dp", "s"), 83: ("dm", "s")}  # 對手攻擊前每移動 1 格，對手造成的傷害
TAG = {19: ("first", "h"), 44: ("nofirst", "h"), 12: ("nofix", "h")}
WHO = {1: "all", 2: "hero", 3: "sol"}


def _list(v):
    return v if isinstance(v, list) else [] if v is None else [v]


def _versus(code):
    """拆包的「和對手比較」代碼：1 對手血量比例較低、2 較高、5 相同、24 不低於自己；14 對手移動力不超過自己；19 對手血量高於 80%。"""
    return {1: ["foe<"], 2: ["foe>"], 5: ["foe="], 24: ["foe>="], 14: ["move<="], 19: ["foehp", ">", 80]}.get(code, ["?", f"比較{code}"])


def _mark(p):
    """交戰條件第 6 參數：[1 自己 2 對手, 2 弱化 3 強化 4 特定標記, 至少幾個, _, 標記的互斥組, 1 有技能冷卻中 2 沒有, 1 逐層疊加, 最高層數]"""
    p = p + [0] * 8
    if not p[1] and not p[5]:
        return []
    if p[0] == 2 and p[1] == 2 and p[2] <= 1:  # 逐層疊加的（森羅蟒鎧）只算第一層，畫面不知道對手有幾個弱化
        return [["foedeb"]]
    return [["mark", p[0], p[1], p[2], p[4], p[5]]]


def _cond(b, combat):
    """單一 buff 自己的條件。combat：BuffType 6、89 的參數是交戰條件"""
    c = []
    op = b.get("Cond_HP_Operator")
    if op and b.get("Cond_HP_Value"):
        c.append(["hp", WHO.get(b.get("Cond_HP_Target"), "all"), "=" if op == 2 and b["Cond_HP_Value"] >= 10000 else OP.get(op, "?"), b["Cond_HP_Value"] / 100])  # 「大於 100%」指滿血（金騎士）
    for t, p in ((b.get("ConditionType"), _list(b.get("ConditionParam"))), (b.get("Condition2Type"), _list(b.get("Condition2Param"))),
                 (b.get("Condition3Type"), _list(b.get("Condition3Param")))):
        if not t:
            continue
        p0 = p[0] if p else 0
        if t in (1, 2):  # [格數, 0 友軍 1 敵軍, 至少幾名]
            side, num, more = (p[1:2] or [0])[0], (p[2:3] or [1])[0], any(p[3:])
            c.append(["?", f"條件{t}{p}"] if side > 1 or more or (t == 1 and side) else ["alone", p0] if t == 1 else [("foes" if side else "ally"), p0, num])
        elif t == 4:
            c.append(["army", *p])
        elif t == 5:
            c.append(["cover", p0 or 0])
        elif t == 6 and p in ([0], [1]):  # 1 混合部隊、0 非混合部隊
            c.append(["mixed" if p0 else "pure"])
        elif t == 7:
            c.append(["job", *p])
        elif t == 37 and len(p) == 2 and not p[0]:  # 自身至少 N 個強化
            c.append(["buffs", p[1]])
        else:
            c.append(["?", f"條件{t}{p}"])
    if combat:
        if b.get("BuffTypeParam1"):
            c.append(["role", b["BuffTypeParam1"]])
        if b.get("BuffTypeParam2"):
            c.append(["dist", b["BuffTypeParam2"]])
        if b.get("BuffTypeParam3"):
            c.append(_versus(b["BuffTypeParam3"]))
        q = _list(b.get("BuffTypeParam4"))
        if len(q) == 3 and q[0]:
            c.append(["foe>="] if q[1] == -1 else ["foehp", {1: "<", 2: ">=", 3: "=", 4: "<"}.get(q[0], "?"), (q[1] + (q[0] == 1)) / 100])  # 代碼和 Cond_HP_Operator 不同（歐米伽、方舟刺客文字）
        elif any(q):
            c.append(["?", f"交戰參數{q}"])
        c += _mark(_list(b.get("BuffTypeParam6")))
        if any(_list(b.get("BuffTypeParam7"))):
            c.append(["?", f"交戰參數7{_list(b['BuffTypeParam7'])}"])
    elif b.get("BuffType") == 1 and any(_list(b.get("BuffTypeParam4"))):
        c.append(["?", "依層數"])
    return c


def flatten(ids, buffs, props, foe=False, cond=(), depth=0, seen=frozenset()):
    out = []
    for bid in ids:
        b = buffs.get(bid)
        if not b or bid in seen or depth > 4:
            continue
        t, here = b.get("BuffType"), seen | {bid}
        c = list(cond) + _cond(b, t in (6, 89))
        for i in range(1, 6):
            m = re.match(r"PropertyModifyType_(Hero|Soldier)[12]_(\w+)$", str(props.get(b.get(f"Property{i}_ID"), "")))
            v = b.get(f"Property{i}_Value")
            names = [] if not m else ["DFMul", "MagicDFMul"] if m.group(2) == "AllMul" else [m.group(2)]
            for n in names:
                k = KIND.get(n) or (FOE.get(n) if foe else None) or ({"RecvDamageReboundMul": "bk", "HealRecvMul": "hl"}.get(n) if not foe else None)
                if v and k:
                    out.append({"k": k, "w": ("f" if foe else "") + ("h" if m.group(1) == "Hero" else "s"), "v": v / 100, "if": c})
        far = "f" if foe else ""
        for tag in _list(b.get("FightTags")):
            if tag in TAG:
                out.append({"k": TAG[tag][0], "w": far + TAG[tag][1], "v": 1, "if": c})
        q = _list(b.get("BuffTypeParam4")) + [0] * 8
        step = {**STEP, **(FOE_STEP if foe else {})}
        if t == 2 and b.get("BuffTypeParam5") in step:  # 攻擊前每移動 1 格
            k = step[b["BuffTypeParam5"]]
            out.append({"k": k[0], "w": far + k[1], "v": b.get("BuffTypeParam1", 0) / 100, "move": b.get("BuffTypeParam2", 0) / 100, "if": c})
        elif t == 121 and not foe and b.get("BuffTypeParam5") == 42:  # 被攻擊時，對手每移動 1 格的防禦（拒馬盾矛）
            out.append({"k": "df", "w": "h", "v": b["BuffTypeParam1"] / 100, "fmove": b["BuffTypeParam2"] / 100, "if": c + [["role", 2]]})
        elif t == 20 and not foe and b.get("BuffTypeParam5") in SOL:  # 站在指定地形：每種地形各一筆，內容相同
            out.append({"k": SOL[b["BuffTypeParam5"]], "w": "s", "v": b.get("BuffTypeParam2", 0) / 100, "if": c + [["place"]]})
        elif t == 37 and not foe and b.get("BuffTypeParam5") in SOL:  # 每有 1 個強化，Param2 是上限
            out.append({"k": SOL[b["BuffTypeParam5"]], "w": "s", "v": b.get("BuffTypeParam1", 0) / 100, "lay": b.get("BuffTypeParam2", 0) / 100, "if": c})
        elif t in (95, 98) and not foe and q[5] < 0:  # 對特定性別（95）、帶特定狀態的對手（98）減傷，第 6 格是受傷增減
            who = ["sex", b.get("BuffTypeParam1")] if t == 95 else ["foetag", (buffs.get(b.get("BuffTypeParam1")) or {}).get("Name") or ""]
            out += [{"k": k, "w": w, "v": q[5], "if": c + [who]} for k in ("rp", "rm")
                    for w in {1: "h", 2: "s"}.get((_list(b.get("BuffTypeParam6")) or [0])[0], "hs")]  # Param6：1 只給英雄（z1y 帕希爾實測）、2 士兵、空白整隊
        elif t == 21:  # 克制：Param1 對手兵種，Param2 空白整隊、2 士兵、3 英雄
            for i, k in ((1, "cd"), (3, "cm")):
                if q[i]:
                    out += [{"k": k, "w": far + w, "v": q[i], "vs": b.get("BuffTypeParam1"), "if": c} for w in {2: "s", 3: "h"}.get(b.get("BuffTypeParam2"), "hs")]
        elif t == 47:  # 無視兵種克制：Param2 空白整隊、1 英雄、2 士兵（和 21 的編碼不同）
            out += [{"k": "nocr", "w": far + w, "v": 1, "if": c} for w in {1: "h", 2: "s"}.get(b.get("BuffTypeParam2"), "hs")]
        elif t == 32 and b.get("BuffTypeParam2") in (3, 4) and b.get("BuffTypeParam1") in CONV:
            out.append({"k": "cv", "w": far + "h", "v": b.get("BuffTypeParam3", 0) / 100, "src": CONV[b["BuffTypeParam1"]], "dst": CONV[b["BuffTypeParam2"]], "if": c})
        elif t == 5 and not foe and not b.get("BuffTypeParam1") and b.get("BuffTypeParam2"):  # 反彈受到的傷害，整隊
            out.append({"k": "th", "w": "h", "v": b["BuffTypeParam2"] / 100, "if": c})
        elif t == 97 and foe and b.get("BuffTypeParam2") == 2 and (b.get("BuffTypeParam1") or 0) >= 10000 and _list(b.get("BuffTypeParam6")) == [1, 2]:  # 敵軍造成傷害前先挨一次固傷（芙蕾雅，dk2 實測）；代碼和 24 不同
            out.append({"k": "fix", "w": "f", "v": b.get("BuffTypeParam3", 0) / 10000, "src": "DF+MagicDF", "if": c})
        elif t == 24 and q[0] == 1 and (b.get("BuffTypeParam1") or 0) >= 10000:  # 固定傷害，Param4 同交戰前附加，第 5 格是對手血量
            to = (_list(b.get("BuffTypeParam6")) or [0])[0]
            c2 = c + ([["role", q[1]]] if q[1] else []) + ([["dist", q[2]] if q[2] in (1, 2) else ["?", f"傷害類型{q[2]}"]] if q[2] else [])
            if q[3]:
                c2.append(_versus(q[3]))
            if q[5]:
                c2.append(["foehp", "=" if q[5] == 10000 else "<", q[5] / 100])
            src = SRC.get(b.get("BuffTypeParam2"))
            if q[4] or any(q[7:]) or (q[6] and src not in ("min", "max")) or not src or to not in (1, 2, 3):
                c2.append(["?", f"固傷參數{b.get('BuffTypeParam2')}{q}{to}"])
            v = b.get("BuffTypeParam3", 0) / (100 if src in ("maxhp", "hp") else 10000)
            if to != 1:
                out.append({"k": "fix", "w": "" if foe else "f", "v": v, "src": src or "?", "if": c2})
            if to in (1, 3):
                out.append({"k": "fix", "w": "f" if foe else "", "v": v, "src": src or "?", "if": c2})
        elif t == 10 and not foe and q[0] == 1 and (b.get("BuffTypeParam1") or 0) >= 10000 and b.get("BuffTypeParam2") in (1, 7):  # 戰前回血，Param4 同固傷；Param2 的 1、7 都是最大生命 %
            p6 = _list(b.get("BuffTypeParam6"))
            c2 = c + ([["role", q[1]]] if q[1] else []) + ([["dist", q[2]] if q[2] in (1, 2) else ["?", f"傷害類型{q[2]}"]] if q[2] else []) + ([_versus(q[3])] if q[3] else [])
            if any(q[4:]) or any(p6[1:]) or p6[:1] not in ([], [0], [2]):
                c2.append(["?", f"回血參數{q}{p6}"])
            out += [{"k": "heal", "w": w, "v": b.get("BuffTypeParam3", 0) / 100, "if": c2} for w in ("s" if p6[:1] == [2] else "hs")]
        if t == 55 and b.get("BuffTypeParam5") in STEP:  # 每隔 1 格增減，相鄰不算
            k = STEP[b["BuffTypeParam5"]]
            role = [["role", x] for x in _list(b.get("BuffTypeParam4"))[:1] if x in (1, 2)]
            out.append({"k": k[0], "w": ("f" if foe else "") + k[1], "v": b.get("BuffTypeParam1", 0) / 100, "max": b.get("BuffTypeParam2", 0) / 100, "if": c + role})
        kids = [x for x in _list(b.get("BuffTypeParam6")) + (_list(b.get("BuffTypeParam4")) if t == 40 else []) if isinstance(x, int) and x > 1000]
        if t == 40:
            out += flatten(kids, buffs, props, foe, c, depth + 1, here)
        elif t == 7:  # 交戰前附加：Param1 機率、Param2 挑幾個、Param3 1 自己 2 對手、Param4 [時機, 攻守, 距離或傷害類型, 比較, …]
            q = _list(b.get("BuffTypeParam4")) + [0] * 18
            if q[0] != 1 or (b.get("BuffTypeParam1") or 0) < 10000:
                continue
            c2 = c + ([["role", q[1]]] if q[1] else [])
            if q[2]:
                c2.append(["dist", q[2]] if q[2] in (1, 2) else ["dmg", "phys" if q[2] == 12 else "magic"] if q[2] in (12, 13) else ["?", f"傷害類型{q[2]}"])
            if q[3]:
                c2.append(_versus(q[3]))
            if q[6]:
                c2.append(["foedeb"])
            if q[4] or q[5]:
                c2.append(["?", f"附加參數{q[:7]}"])
            if len(q) > 35 and q[17]:
                c2.append(["moved", q[17]])
            if q[7]:
                c2.append(["stat>", STAT[q[7]]] if q[7] in STAT else ["?", f"比較屬性{q[7]}"])
            if q[11]:
                c2.append(["foearmy", q[11]])
            if any(q[8:11] + q[12:17]):
                c2.append(["?", f"附加參數{q}"])
            to_foe = foe != (b.get("BuffTypeParam3") == 2)
            if foe:  # 光環掛在對手身上：攻守與移動格數看的是對手（利亞特：對手移動 3 格以下主動進戰）
                c2 = c + [["role", 3 - x[1]] if x[0] == "role" else ["foemoved", x[1]] if x[0] == "moved" else x for x in c2[len(c):]]
            if to_foe and any((buffs.get(k) or {}).get("IsDebuff") for k in kids):
                out.append({"k": "deb", "w": "f", "v": 1, "if": c2})
            if (b.get("BuffTypeParam2") or 0) < len(kids):  # Param2 是隨機挑幾個：挑不滿就不知道中哪個
                c2 = c2 + [["?", "隨機"]]
            out += flatten(kids, buffs, props, to_foe, c2, depth + 1, here)
        elif t == 34 and b.get("BuffTypeParam2") == 1:  # 光環只收「範圍內敵軍」；給友軍的不知道旁邊是誰
            c2 = c + [["near", b.get("BuffTypeParam1") or 1]]
            if not foe and any((buffs.get(k) or {}).get("IsDebuff") for k in kids):  # 光環算弱化（dg2 實測：會觸發法力虛空、洛基）
                out.append({"k": "deb", "w": "f", "v": 1, "if": c2})
            out += flatten(kids, buffs, props, not foe, c2, depth + 1, here)
        elif t == 34 and not foe and not b.get("BuffTypeParam2") and b.get("BuffTypeParam1") != -1:
            out += _own_aura(kids, buffs, props, c + ([["army", *[x for x in q if x]]] if any(q) else []), depth, here)
        elif t == 34 and not foe and not b.get("BuffTypeParam2") and b.get("BuffTypeParam1") == -1:  # 全場友軍指揮：自己一定吃得到，只收先攻（利昂）
            c2 = [x for x in c if not (x[0] == "?" and x[1].startswith(("條件10[", "條件12[")))]  # 有沒有帶專屬裝備各一份，內容相同
            if q[0]:
                c2.append(["army", *[x for x in q if x]])
            out += [e for e in flatten(kids, buffs, props, foe, c2, depth + 1, here) if e["k"] == "first" or e["k"] in RECV]
    return out


def _own_aura(kids, buffs, props, cond, depth, seen):
    """範圍友軍光環包含自己：收士兵的攻防魔防與先攻。混合部隊那一份取代基本值，所以只加差額"""
    out, base = [], {}
    mixed = lambda c: [["mixed"] if x == ["?", "條件6[1]"] else x for x in c]
    for bid in kids:
        b = buffs.get(bid) or {}
        c = cond + mixed(_cond(b, False))
        for i in range(1, 6):
            k = AURA.get(str(props.get(b.get(f"Property{i}_ID"), "")).replace("PropertyModifyType_Soldier2_", ""))
            if k and b.get(f"Property{i}_Value"):
                v = b[f"Property{i}_Value"] / 100
                if c == cond:
                    base[k] = v
                elif c[len(cond):] == [["mixed"]]:
                    v -= base.get(k, 0)
                out.append({"k": k, "w": "s", "v": v, "if": c})
        if b.get("FightTags"):
            out += [{**e, "if": cond + mixed(e["if"])} for e in flatten([bid], buffs, props, False, (), depth + 1, seen) if e["k"] == "first"]
        # 減傷不在面板裡，英雄與士兵都收；治療加成同
        out += [{**e, "if": cond + mixed(e["if"])} for e in flatten([bid], buffs, props, False, (), depth + 1, seen) if e["k"] in RECV or e["k"] == "hl"]
    return out


def _uniq(fx):
    out = []
    for e in fx:
        if e not in out:
            out.append(e)
    return out


def _numbers(entry):
    """天賦機制的說明與數值，供依星級替換；形狀不同就回傳 None"""
    return {k: [[x.get("desc", ""), x.get("max"), [e.get("val", e.get("per")) for e in x["effects"]] if "effects" in x else [x.get("val")]] for x in entry.get(k) or []]
            for k in ("passives", "conditions", "sliders")}


def _same(a, b):
    return all(len(a[k]) == len(b[k]) and all(len(x[2]) == len(y[2]) for x, y in zip(a[k], b[k])) for k in a)


def _by_text(top, full, low):
    """機制是人工校正過的（形狀和解析結果不同）：用滿星與該星級說明中同一位置的數字對應。對不出唯一答案就回傳 None"""
    num = lambda t: [(float(m.group(1)), bool(m.group(2))) for m in re.finditer(r"(\d+(?:\.\d+)?)(%?)", t)]
    a, b = num(full), num(low)
    if len(a) != len(b):
        return None

    def swap(v, desc):
        if v is None:
            return v
        hit = {b[i][0] for i, x in enumerate(a) if x[1] and x[0] == abs(v)} or {b[i][0] for i, x in enumerate(a) if x[0] == abs(v)}
        if len(hit) > 1:  # 同一數字出現多次且變化不同：只看這條說明所在的位置
            at = full.find(desc[:12]) if desc else -1
            if at >= 0:
                n0 = len(num(full[:at]))
                hit = {b[i][0] for i in range(n0, min(len(a), n0 + len(num(desc)))) if a[i][0] == abs(v)}
        if len(hit) != 1:
            raise LookupError
        return hit.pop() * (1 if v >= 0 else -1)

    def reword(desc):
        at = full.find(desc) if desc else -1
        if at < 0:
            return desc
        rest = iter(b[len(num(full[:at])):])
        return re.sub(r"\d+(?:\.\d+)?", lambda m: f"{next(rest)[0]:g}", desc)
    out = _numbers(top)
    try:
        for rows in out.values():
            for x in rows:
                x[2] = [swap(v, x[0]) for v in x[2]]
                x[0] = reword(x[0])
    except LookupError:
        return None
    return out


def _ratios(conv, full, low):
    """屬性轉換比例：同樣用說明中同一位置的數字對應"""
    if not conv:
        return []
    a, b = (re.findall(r"\d+(?:\.\d+)?", t) for t in (full, low))
    if len(a) != len(b):
        return None
    out = []
    for c in conv:
        hit = {float(y) for x, y in zip(a, b) if float(x) == float(c["ratio"])}
        if len(hit) != 1:
            return None
        out.append(hit.pop())
    return out


def annotate(payload, skills, buffs, props, talent_ids, soldier_skill, equip_skill, set_skill, strip, parse):
    """talent_ids：{"55": [1～6 星技能編號], "55_sp": [...]}；parse：build_mechanics.parse_text_mechanics"""
    def fx(sid):
        s = skills.get(sid) or {}
        return _uniq(flatten(_list(s.get("PassiveBuffs_ID")), buffs, props))

    def table(ids):
        return {str(k): v for k, v in ((k, fx(s)) for k, s in ids if s) if v}
    out = {"soldiers": table((s["id"], soldier_skill.get(s["id"])) for s in payload["soldiers"]),
           "equips": table((e["id"], equip_skill.get(e["id"])) for e in payload["equips"]),
           "skills": table((int(k), int(k)) for k, v in payload["skills"].items() if str(k).isdigit()),  # 主動技能附帶的 [被動] 也在 PassiveBuffs，帶著就有
           "res": table((r["id"], set_skill.get(r["id"])) for r in payload["resonances"]), "talents": {}, "talent_stars": {}}
    mech, odd = payload["mechanics"]["heroes"], []
    heroes = {str(h["id"]): h for h in payload["heroes"]}
    for key, ids in talent_ids.items():
        hid, sp = key.split("_")[0], key.endswith("_sp")
        ids = ([ids[0]] * (6 - len(ids)) + list(ids))[-6:]
        rows = [fx(i) for i in ids]
        if any(rows):
            out["talents"][key] = [r if not i or r != rows[i - 1] else None for i, r in enumerate(rows)]
        entry = mech.get(hid) or {}
        top = (entry.get("sp") if sp else entry) or {}
        texts = [strip((skills.get(i) or {}).get("Desc", "")) for i in ids]
        job = next((j for j in heroes[hid]["jobs"] if j.get("is_sp")), {}) if sp else {}
        conv = (job.get("talent_conversions") if sp else heroes[hid].get("stat_conversions")) or []
        full, stars = _numbers(top), {}
        for star in range(3, 6):  # 英雄最低 3 星起跳的比較對象才有意義
            text = texts[star - 1]
            if text == texts[5]:
                continue
            p, c, s = parse(text, "", f"{'hspt' if sp else 'ht'}_{hid}", entry.get("caps") or {})
            low = _numbers({"passives": p, "conditions": c, "sliders": s})
            if not _same(full, low):
                low = _by_text(top, texts[5], text)
            ratios = _ratios(conv, texts[5], text)
            if low is None or ratios is None:
                odd.append(f"{key}★{star}")
                continue
            row = {"t": text}
            if low != full:
                row["m"] = low
            if conv:
                row["c"] = ratios
            stars[str(star)] = row
        if stars:
            out["talent_stars"][key] = stars
    out["talent_odd"] = odd
    payload["battle_fx"] = out
    return out
