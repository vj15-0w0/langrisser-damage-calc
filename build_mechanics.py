#!/usr/bin/env python3
"""
Parse Langrisser hero talents (normal + SP) and skills into structured combat mechanics:
  - passives: unconditional stat/damage bonuses (auto-applied, no checkbox)
  - conditions: conditional / compound-condition bonuses (checkboxes)
  - sliders: stack / distance / buff-count mechanics (range sliders), cross-linking
             talent-defined stack caps (e.g. 妮 [蓄能] max 10) to hero skills (e.g. 破霄衝雲擊).
"""
import json
import re
from pathlib import Path

# Words that indicate a clause is conditional rather than unconditional passive
COND_WORDS = (
    "時", "若", "如果", "當", "每", "主動", "被攻擊", "受到", "進入戰鬥",
    "生命", "血量", "格", "友軍", "敵軍", "目標", "擁有", "處於", "地形",
    "移動", "強化", "弱化", "消耗", "暴擊", "擊殺", "之後", "前", "後",
    "使用", "釋放", "狀態", "水中", "混合", "飛行", "近戰", "遠程", "反擊",
)


def extract_stat_effects(text: str, dmg_type: str = "both", per_mode: bool = False):
    """
    Extract combat-relevant numeric effects from a clause.
    Returns list of dicts: {stat, val, label}.
    """
    effs = []
    if not text:
        return effs

    # Skip ally-only buff clauses (e.g. "使自身1格範圍內的2個其他友軍造成傷害提升15%" / "使相鄰的1名友軍攻擊提升15%")
    if re.search(
        r"使[^，。；]{0,18}(?:其他友軍|相鄰的\d+[名個]友軍)[^。；]{0,24}(?:提升|提高|增加|\+)",
        text,
    ) and not re.search(r"自身[^，。；]{0,12}(?:傷害|攻擊|智力|暴擊|屬性)[^，。；]{0,8}(?:提升|提高|增加|\+)", text):
        return effs

    # Skip enemy debuffs / self defense-only / healing / fixed damage clauses
    # Note: we DO keep clauses that mention def ignore or offensive buffs!
    def_only_clause = (
        ("遭受傷害" in text or "受到傷害" in text or "遭受的所有傷害" in text)
        and "造成傷害" not in text
        and "傷害提升" not in text
        and "無視" not in text
    )
    if def_only_clause:
        return effs

    # 1. 無視比率防禦 / 魔防
    for m in re.finditer(
        r"無視(?:敵軍|敵方|目標)?(?:[「“\"'『]?[^0-9。；]{0,6})?(\d+(?:\.\d+)?)%(?:的)?[「“\"'『]?(防禦|魔防|雙防)",
        text,
    ):
        val = float(m.group(1))
        tgt = m.group(2)
        if tgt == "雙防" or ("魔防" in text and "防禦" in text):
            stat = "defIgnore"
        elif tgt == "魔防":
            stat = "defIgnoreMag"
        else:
            stat = "defIgnorePhys"
        effs.append({"stat": stat, "val": val, "label": f"無視{tgt} {val:g}%"})

    if not any(e["stat"].startswith("defIgnore") for e in effs):
        for m in re.finditer(r"無視(?:敵軍|敵方|目標)(?:的)?(防禦|魔防)(\d+(?:\.\d+)?)%", text):
            tgt, val = m.group(1), float(m.group(2))
            stat = "defIgnoreMag" if tgt == "魔防" else "defIgnorePhys"
            effs.append({"stat": stat, "val": val, "label": f"無視{tgt} {val:g}%"})

    # 2. 傷害類 (exclude 遭受/受到/固定/反彈)
    clean_dmg = re.sub(r"(?:遭受|受到|固定|反彈)[^，。；]*?傷害[^，。；]*?\d+%", "", text)
    for m in re.finditer(r"範圍(?:技能)?傷害(?:額外)?(?:提升|提高|增加)(\d+(?:\.\d+)?)%", clean_dmg):
        val = float(m.group(1))
        effs.append({"stat": "dmgSkillAoe", "val": val, "label": f"範圍技傷 +{val:g}%"})
    for m in re.finditer(r"(?<!範圍)技能傷害(?:額外)?(?:提升|提高|增加)(\d+(?:\.\d+)?)%", clean_dmg):
        val = float(m.group(1))
        effs.append({"stat": "dmgSkill", "val": val, "label": f"技能增傷 +{val:g}%"})
    for m in re.finditer(
        r"(?:部隊)?(?:造成)?(?<!技能)(?<!暴擊)(?<!固定)(?<!遭受)(?<!受到)(?<!範圍)傷害(?:額外)?(?:提升|提高|增加)(\d+(?:\.\d+)?)%",
        clean_dmg,
    ):
        val = float(m.group(1))
        effs.append({"stat": "dmgGen", "val": val, "label": f"一般增傷 +{val:g}%"})

    # 3. 攻/智/全屬性 強化% (ignore "降低X%")
    norm_text = re.sub(r'["“”「」]', "", text)
    clean_stat = re.sub(r"(?:敵軍|敵方|目標)[^，。；]*?(?:降低|減少)[^，。；]*?\d+%", "", norm_text)
    for m in re.finditer(
        r"(攻擊、智力|攻擊和智力|攻擊與智力|智力、攻擊|攻擊、防禦|攻擊和防禦|攻擊與防禦|攻擊、技巧|攻擊和技巧|智力、魔防|智力與魔防|除生命外[，,]?全屬性|全屬性|攻防屬性|攻防|攻擊|智力)(?:額外)?(?:提升|提高|增加|\+)(\d+(?:\.\d+)?)%",
        clean_stat,
    ):
        w, val = m.group(1), float(m.group(2))
        if w in ("攻擊", "攻擊、防禦", "攻擊和防禦", "攻擊與防禦", "攻擊、技巧", "攻擊和技巧"):
            stat = "buffPctPhys"
            lbl = f"攻擊 +{val:g}%"
        elif w in ("智力", "智力、魔防", "智力與魔防"):
            stat = "buffPctMag"
            lbl = f"智力 +{val:g}%"
        else:
            stat = "buffPct"
            lbl = f"攻智 +{val:g}%"
        effs.append({"stat": stat, "val": val, "label": lbl})

    # 3b. 敵方降防/降魔防 (for passive skills like 破甲/破魔/霸氣/防禦威嚇/魔防威嚇)
    if re.search(r"敵軍|敵方|目標", norm_text):
        for m in re.finditer(r"(?:敵軍|敵方|目標)[^，。；]{0,8}?防禦(?:、魔防)?降低(\d+(?:\.\d+)?)%", norm_text):
            val = float(m.group(1))
            if "防禦、魔防" in m.group(0):
                effs.append({"stat": "bothDefDebuff", "val": val, "label": f"敵雙防 -{val:g}%"})
            else:
                effs.append({"stat": "defDebuff", "val": val, "label": f"敵防禦 -{val:g}%"})
        for m in re.finditer(r"(?:敵軍|敵方|目標)[^，。；]{0,8}?魔防降低(\d+(?:\.\d+)?)%", norm_text):
            val = float(m.group(1))
            effs.append({"stat": "mdefDebuff", "val": val, "label": f"敵魔防 -{val:g}%"})

    # 4. 暴擊傷害 & 暴擊率
    for m in re.finditer(r"暴擊傷害(?:額外)?(?:提升|提高|增加|\+)(\d+(?:\.\d+)?)%", norm_text):
        val = float(m.group(1))
        effs.append({"stat": "critDmg", "val": val, "label": f"暴傷 +{val:g}%"})
    for m in re.finditer(r"暴擊率(?:額外)?(?:提升|提高|增加|\+)(\d+(?:\.\d+)?)%", norm_text):
        val = float(m.group(1))
        effs.append({"stat": "critRate", "val": val, "label": f"暴率 +{val:g}%"})

    # Deduplicate identical (stat, val) in the same clause
    seen = set()
    uniq = []
    for e in effs:
        k = (e["stat"], e["val"])
        if k not in seen:
            seen.add(k)
            uniq.append(e)
    return uniq


def find_stack_caps(text: str):
    """Find named stack tokens and their max caps in talent text, e.g. [蓄能] -> 10."""
    caps = {}
    if not text:
        return caps
    # Pattern: [Token] ... 可疊加N層 / 最多疊加N層 / 最多擁有N層 / 上限N層
    for m in re.finditer(r"\[([^\[\]]{1,10})\][^。；]{0,25}?(?:可疊加|最多疊加|最多擁有|最多獲得|上限為?|最多)(\d+)層", text):
        caps[m.group(1)] = int(m.group(2))
    # Also reverse: 最多N層[Token]
    for m in re.finditer(r"(?:最多|上限)(\d+)層\[([^\[\]]{1,10})\]", text):
        caps[m.group(2)] = int(m.group(1))
    return caps


def detect_slider_in_clause(cl: str, known_caps: dict):
    """
    Detect a per-stack / per-tile / per-buff / per-enemy scaling clause.
    Returns dict {name, unit, max, per_effects} or None.
    """
    if "每" not in cl and not re.search(r"(?:最高(?:可以)?累積|可疊加|最多疊加|最多累積)\s*\d+\s*層", cl):
        return None
    effs = extract_stat_effects(cl)
    if not effs:
        return None

    # Identify what is being counted
    name = None
    unit = "層"
    max_v = None

    # 1. Named stack token: 每(擁有|消耗|有)1層[XXX] or 每層[XXX]
    m_tok = re.search(r"每(?:擁有|消耗|累積|有|獲得)?(?:\d+)?層\[([^\[\]]{1,10})\]", cl)
    if m_tok:
        name = m_tok.group(1)
        unit = "層"
        max_v = known_caps.get(name)

    # 2. Movement tiles: 每移動1格
    if not name and re.search(r"每移動(?:\d+)?格", cl):
        name = "移動格數"
        unit = "格"
        m_cap = re.search(r"最多(?:提升|增加|計算)?(\d+)(%|格)", cl)
        if m_cap:
            if m_cap.group(2) == "格":
                max_v = int(m_cap.group(1))
            elif effs[0]["val"] > 0:
                max_v = max(1, int(round(int(m_cap.group(1)) / effs[0]["val"])))
        else:
            max_v = 5

    # 3. Distance tiles: 每相距1格 / 每遠離1格
    if not name and re.search(r"每(?:相距|距離|遠離|間隔)(?:\d+)?格", cl):
        name = "目標距離"
        unit = "格"
        max_v = 5

    # 4. Buff / Debuff count: 每有1個強化 / 弱化
    if not name and re.search(r"每(?:有|擁有|驅散|施加)(?:\d+)?個[^，。；]{0,6}(強化|弱化)", cl):
        m_b = re.search(r"每(?:有|擁有|驅散|施加)(?:\d+)?個[^，。；]{0,6}(強化|弱化)", cl)
        name = f"{m_b.group(1)}效果數"
        unit = "個"
        m_cap = re.search(r"最多(?:提升|增加|計算)?(\d+)(%|個)", cl)
        if m_cap:
            if m_cap.group(2) == "個":
                max_v = int(m_cap.group(1))
            elif effs[0]["val"] > 0:
                max_v = max(1, int(round(int(m_cap.group(1)) / effs[0]["val"])))
        else:
            max_v = 5

    # 5. Nearby enemies / allies: 每有1名敵軍 / 友軍
    if not name and re.search(r"每(?:有|命中|存在)(?:\d+)?(?:名|個)(敵軍|友軍|部隊)", cl):
        m_u = re.search(r"每(?:有|命中|存在)(?:\d+)?(?:名|個)(敵軍|友軍|部隊)", cl)
        name = f"{m_u.group(1)}數量"
        unit = "名"
        max_v = 5

    # 6. Generic "每層" / "每有1層" OR "最高可以累積N層" / "可疊加N層" / "最多疊加N層"
    if not name and re.search(r"(?:每(?:有|擁有|消耗)?(?:\d+)?層|(?:最高(?:可以)?累積|可疊加|最多疊加|最多累積)\s*\d+\s*層)", cl):
        m_tok2 = re.search(r"\[([^\[\]]{1,10})\]", cl)
        name = m_tok2.group(1) if m_tok2 else next(iter(known_caps.keys()), "疊加層數")
        unit = "層"
        m_max2 = re.search(r"(?:最高(?:可以)?累積|可疊加|最多疊加|最多累積|上限)\s*(\d+)\s*層", cl)
        max_v = int(m_max2.group(1)) if m_max2 else known_caps.get(name, 5)

    if not name:
        return None

    # Check explicit cap in this clause if max_v still unknown
    if max_v is None:
        m_cap = re.search(r"最多(?:提升|增加|疊加|計算|生效)?(\d+)(%|層|格|個|名)?", cl)
        if m_cap:
            n = int(m_cap.group(1))
            u = m_cap.group(2) or ""
            if u == "%" and effs[0]["val"] > 0:
                max_v = max(1, int(round(n / effs[0]["val"])))
            else:
                max_v = max(1, min(20, n))
        else:
            max_v = 5

    max_v = max(1, min(20, max_v))
    return {
        "name": name,
        "unit": unit,
        "max": max_v,
        "per_effects": [{"stat": e["stat"], "per": e["val"], "label": e["label"] + f"/{unit}"} for e in effs],
    }


def is_unconditional_clause(cl: str) -> bool:
    """True when a clause is an unconditional always-on passive (e.g. '造成傷害提升30%')."""
    if len(cl) > 36:
        return False
    for w in COND_WORDS:
        if w in cl:
            return False
    return True


def parse_text_mechanics(text: str, src_tag: str, src_id: str, known_caps: dict):
    """Parse a talent or skill description into {passives, conditions, sliders}."""
    passives = []
    conditions = []
    sliders = []
    if not text:
        return passives, conditions, sliders

    clauses = [c.strip() for c in re.split(r"[。；;\n]+", text) if c.strip()]
    for ci, cl in enumerate(clauses):
        # 1. Check slider first (per-stack / per-tile / per-buff)
        sl = detect_slider_in_clause(cl, known_caps)
        if sl:
            sliders.append({
                "id": f"{src_id}_sl_{ci}",
                "src": src_tag,
                "name": sl["name"],
                "unit": sl["unit"],
                "max": sl["max"],
                "desc": cl,
                "effects": sl["per_effects"],
            })
            continue

        effs = extract_stat_effects(cl)
        if not effs:
            continue

        # 2. Unconditional passive vs Conditional checkbox
        if is_unconditional_clause(cl):
            for e in effs:
                passives.append({
                    "src": src_tag,
                    "stat": e["stat"],
                    "val": e["val"],
                    "label": f"{src_tag}常駐：{e['label']}",
                    "desc": cl,
                })
        else:
            conditions.append({
                "id": f"{src_id}_c_{ci}",
                "src": src_tag,
                "desc": cl,
                "effects": effs,
            })

    return passives, conditions, sliders


NON_FB_EFFECT_IDS = {
    "sk_12263_c_3", "sk_13028_move", "sk_12531_c_2", "sk_12673_c_4",
    "sk_13013_vuln", "sk_13115_c_6", "sk_13125_shadow", "sk_13174_soul",
    "psk_13174_soul", "sk_13182_c_2",
}


def tag_faction_buff_effects(sid_str: str, desc: str, entry: dict):
    """Tag Faction Buff (超絕強化) special-effect conditions & sliders with fbGroup=sid_str
    so the UI enforces mutual exclusivity with the generic 超絕特效增傷 +15% buff and other FBs."""
    if not ("無法和其他的超絕強化" in desc or "無法與其他的超絕強化" in desc or "[超絕強化]" in desc):
        return
    is_pure_fb = "[超絕強化]" in desc
    buckets = [entry.get("conditions", []), entry.get("sliders", [])]
    po = entry.get("passive_only")
    if po:
        buckets.extend([po.get("conditions", []), po.get("sliders", [])])
    for lst in buckets:
        for item in lst:
            iid = item.get("id", "")
            if iid in NON_FB_EFFECT_IDS:
                continue
            idesc = item.get("desc", "") or ""
            if idesc.startswith("[物理傷害]") or idesc.startswith("[魔法傷害]"):
                continue
            # All remaining items on pure FB skills or FB-clause items on hybrid 3Cs belong to this FB
            if is_pure_fb or re.search(r"超絕|額外增傷|攻防能力大幅提升|額外提升|額外\+", idesc) or iid.endswith("_fb"):
                item["fbGroup"] = sid_str



def _drop_counter_dup(data, heroes, skills):
    """「對某兵種攻擊 +N%」拆包若是克制（restrain），選了目標兵種就會自動算；同一筆手動條件要拿掉，否則勾了會加兩次。
    另把「攻擊、智力都提升」卻只收到智力的補成雙屬性。"""
    def clean(entry, restrain):
        if not entry:
            return
        keep = []
        for c in entry.get("conditions") or []:
            text, dup = c.get("desc") or "", False
            for e in c.get("effects") or []:
                if e.get("stat") == "buffPctMag" and re.search(r"攻擊[\"”“，、和及 ]*智力[\"”“]*(?:各)?提升", text):
                    e["stat"], e["label"] = "buffPct", str(e.get("label", "")).replace("智力", "攻智")
            fx = c.get("effects") or []
            if len(fx) == 1 and fx[0].get("stat") in ("buffPct", "buffPctPhys", "buffPctMag", "dmgGen") and "指揮" not in text:
                key = ("dmg_pct",) if fx[0]["stat"] == "dmgGen" else ("atk_pct", "mag_pct")
                hit = [r for r in restrain or [] if (r.get("kind") == "relation_mod" and "剋制的部隊" in text) or (r.get("tag_name") and r["tag_name"] in text)]
                for tag in {r.get("tag") for r in hit}:
                    vals = [max(abs(r.get(k) or 0) for k in key) * 100 for r in hit if r.get("tag") == tag]
                    dup = dup or any(v and abs(v - fx[0].get("val", 0)) < 0.1 for v in vals + [sum(vals)])
            if dup:
                print("克制已自動計算，移除重複條件：", text[:50])
            else:
                keep.append(c)
        entry["conditions"] = keep
    for h in data.get("heroes", []):
        m = heroes.get(str(h["id"])) or {}
        clean(m, h.get("talent_restrain"))
        sp = next((j for j in h.get("jobs", []) if j.get("is_sp")), {})
        clean(m.get("sp"), sp.get("talent_restrain") or h.get("talent_restrain"))
    for k, m in skills.items():
        clean(m, (data.get("skills", {}).get(k) or data.get("skills", {}).get(int(k) if k.isdigit() else k) or {}).get("restrain"))


def build_all_mechanics(data: dict, overrides: dict = None):
    overrides = overrides or {}
    hero_mech = {}
    skill_mech = {}
    skills_map = data.get("skills", {})

    # First pass: parse all hero talents (normal + SP) and collect known stack caps per hero
    hero_caps = {}
    for h in data.get("heroes", []):
        hid = str(h["id"])
        caps = find_stack_caps(h.get("talent_desc") or "")
        for j in h.get("jobs", []):
            if j.get("is_sp") and j.get("talent_desc"):
                caps.update(find_stack_caps(j["talent_desc"]))
        hero_caps[hid] = caps

        p_norm, c_norm, s_norm = parse_text_mechanics(h.get("talent_desc") or "", "天賦", f"ht_{hid}", caps)
        entry = {
            "caps": caps,
            "passives": p_norm,
            "conditions": c_norm,
            "sliders": s_norm,
            "sp": None,
        }
        for j in h.get("jobs", []):
            if j.get("is_sp") and j.get("talent_desc"):
                p_sp, c_sp, s_sp = parse_text_mechanics(j["talent_desc"], "SP天賦", f"hspt_{hid}", caps)
                entry["sp"] = {"passives": p_sp, "conditions": c_sp, "sliders": s_sp}
                break

        # Apply hero override if present
        if hid in overrides.get("heroes", {}):
            ov = overrides["heroes"][hid]
            for k in ("passives", "conditions", "sliders", "sp", "caps"):
                if k in ov:
                    entry[k] = ov[k]
        hero_mech[hid] = entry

    # Map skill_id -> union of stack caps from heroes who own that skill
    skill_owner_caps = {}
    for h in data.get("heroes", []):
        caps = hero_mech[str(h["id"])]["caps"]
        if not caps:
            continue
        for sid in h.get("skills", []):
            skill_owner_caps.setdefault(str(sid), {}).update(caps)

    # Helper: extract ONLY the [被動]/[指揮] portion of a hybrid skill description
    ACTIVE_TAG_RE = re.compile(r"\[(?:主動|物理傷害|魔法傷害|支援|治療|變身|召喚|超絕強化)\]")

    def extract_passive_clause(desc: str, is_active: bool) -> str:
        if not desc:
            return ""
        if not is_active:
            return desc
        if "[被動]" not in desc and "[指揮]" not in desc:
            return ""
        # Collect text from [被動]/[指揮] up to the first active tag
        m_act = ACTIVE_TAG_RE.search(desc)
        return desc[: m_act.start()].strip() if m_act else desc

    # Second pass: parse all skills with owner stack caps!
    for sid, s in skills_map.items():
        sid_str = str(sid)
        caps = dict(skill_owner_caps.get(sid_str, {}))
        desc = s.get("desc") or ""
        caps.update(find_stack_caps(desc))
        p_sk, c_sk, s_sk = parse_text_mechanics(desc, "技能", f"sk_{sid_str}", caps)
        entry = {"passives": p_sk, "conditions": c_sk, "sliders": s_sk}

        # Also parse passive-only clause for passive slot usage (prevents active-only bonus leaks!)
        p_desc = extract_passive_clause(desc, bool(s.get("is_active")))
        if p_desc:
            pp, pc, ps = parse_text_mechanics(p_desc, f"被動:{s.get('name','')}", f"psk_{sid_str}", caps)
            if pp or pc or ps:
                entry["passive_only"] = {"passives": pp, "conditions": pc, "sliders": ps}

        if sid_str in overrides.get("skills", {}):
            ov = overrides["skills"][sid_str]
            for k in ("passives", "conditions", "sliders", "passive_only"):
                if k in ov:
                    entry[k] = ov[k]
            # For pure passives with overrides, mirror to passive_only if not explicitly set
            if not s.get("is_active") and "passive_only" not in ov:
                entry["passive_only"] = {
                    "passives": entry["passives"],
                    "conditions": entry["conditions"],
                    "sliders": entry["sliders"],
                }
        if entry["passives"] or entry["conditions"] or entry["sliders"] or entry.get("passive_only"):
            tag_faction_buff_effects(sid_str, desc, entry)
            skill_mech[sid_str] = entry

    _drop_counter_dup(data, hero_mech, skill_mech)
    return {"heroes": hero_mech, "skills": skill_mech}


if __name__ == "__main__":
    p = Path("langrisser_calc_data.json")
    d = json.loads(p.read_text(encoding="utf-8"))
    ov_path = Path("mechanics_overrides.json")
    ov = json.loads(ov_path.read_text(encoding="utf-8")) if ov_path.exists() else {}
    m = build_all_mechanics(d, ov)
    print(f"Parsed mechanics: {len(m['heroes'])} heroes, {len(m['skills'])} skills with mechanics.")
    # Print 妮 & 紅蓮 & 破霄衝雲擊 as sanity check
    for hname in ("妮", "紅蓮", "海恩", "艾爾文"):
        h = [x for x in d["heroes"] if x["name"] == hname][0]
        hm = m["heroes"][str(h["id"])]
        print(f"\n=== {hname} ({h['id']}) caps={hm['caps']} ===")
        print("  passives:", hm["passives"])
        print("  conditions:", [(c["desc"][:45], c["effects"]) for c in hm["conditions"]])
        print("  sliders:", [(s["name"], s["max"], s["effects"]) for s in hm["sliders"]])
        if hm["sp"]:
            print("  SP passives:", hm["sp"]["passives"])
            print("  SP sliders:", [(s["name"], s["max"], s["effects"]) for s in hm["sp"]["sliders"]])
    print("\n=== 破霄衝雲擊 (13189) ===")
    print(m["skills"].get("13189"))


# ---------------------------------------------------------------------------
# 士兵適用範圍：依拆包 Hero*/Soldier* 欄位標示每項效果給誰
#   who: both 英雄與士兵 / hero 只有英雄 / sol 只有士兵 / enemy 掛在敵軍身上（雙方攻擊都受益）
#   whoSrc: data 數值與欄位相符 / kind 同類欄位一致 / text 依說明文字 / guess 無法判定，先當只有英雄
# ---------------------------------------------------------------------------
_ATTACH = {7, 8, 23, 27, 33, 34, 38, 40, 49, 52, 72, 73, 89, 91, 94, 101, 103, 116, 125, 137, 143, 144,
           145, 146, 148, 154, 160, 166, 171, 174, 178, 184, 202, 203}
_CAST = {28, 51, 93, 104, 145, 150}
_OWN = {
    "at": (("ATMul", "AllMul"), ("ATMul", "AllMul")),
    "mg": (("MagicMul", "AllMul"), ("ATMul", "AllMul")),  # 士兵沒有智力，魔法兵同樣吃攻擊
    "dmg": (("PsyDmgMul", "MagicDmgMul", "RangeDmgMul"),) * 2,
    "sk": (("BFSkillDmgMul", "SkillDmgMul", "RealSkillDmgMul"),) * 2,
    "cr": (("CriticalRateAdd",),) * 2,
    "cd": (("CriticalDamageAdd",),) * 2,
    "ig": (("IgnoreDFMul",),) * 2,
}
_RECV = {"dmg": ("PsyDmgRecvMul", "MagicDmgRecvMul"), "cr": ("RecvCriticalRateAdd",),
         "cd": ("RecvCriticalDmgAdd",), "sk": ("RecvBFSkillDmgMul",)}
_STAT_KIND = {
    "buffPctPhys": ("at",), "atkPct": ("at",), "buffPctMag": ("mg",), "magPct": ("mg",), "buffPct": ("at", "mg"),
    "dmgGen": ("dmg",), "dmgPhys": ("dmg",), "dmgMag": ("dmg",), "dmgSkill": ("sk",), "dmgSkillAoe": ("sk",),
    "critRate": ("cr",), "critDmg": ("cd",), "defIgnore": ("ig",), "defIgnorePhys": ("ig",), "defIgnoreMag": ("ig",),
}


def _ints(v):
    v = v if isinstance(v, list) else [v]
    return [x for x in v if isinstance(x, int)]


def skill_buff_ids(sk):
    return [x for f in ("PassiveBuffs_ID", "SelfBuffs_ID", "CombatBuffs_ID", "Buffs_ID", "TargetBuffs_ID")
            for x in _ints((sk or {}).get(f))]


def collect_buff_rows(bids, buffs, skills, prop_enum, seen=None, depth=0):
    """展開 buff 與其附加的 buff，回傳每個 buff 的 {屬性: 數值}。"""
    seen = set() if seen is None else seen
    out = []
    for bid in bids:
        if bid in seen or depth > 5 or bid not in buffs:
            continue
        seen.add(bid)
        b = buffs[bid]
        vals = {}
        for i in range(1, 7):
            name = str(prop_enum.get(b.get(f"Property{i}_ID"), "")).replace("PropertyModifyType_", "")
            if name:
                vals.setdefault(name, b.get(f"Property{i}_Value") or 0)
        if vals:
            out.append(vals)
        # 依格數／距離／地形成長的類型：屬性編號在 Param5，每單位數值與上限在 Param1、Param2
        grow = b.get("BuffTypeParam5")
        if isinstance(grow, int) and grow in prop_enum and b.get("BuffType") not in _ATTACH:
            name = str(prop_enum[grow]).replace("PropertyModifyType_", "")
            out += [{name: abs(x)} for x in (b.get("BuffTypeParam1"), b.get("BuffTypeParam2")) if isinstance(x, int) and x]
        refs = [x for f in ("BuffTypeParam2", "BuffTypeParam4", "BuffTypeParam5", "BuffTypeParam6")
                for x in _ints(b.get(f)) if x > 1000 and x not in (10001, 10002, 10003)]
        if b.get("BuffType") in _ATTACH:
            out += collect_buff_rows(refs, buffs, skills, prop_enum, seen, depth + 1)
        if b.get("BuffType") in _CAST:
            for sid in refs + _ints(b.get("BuffTypeParam1")):
                if sid in skills and ("s", sid) not in seen:
                    seen.add(("s", sid))
                    out += collect_buff_rows(skill_buff_ids(skills[sid]), buffs, skills, prop_enum, seen, depth + 1)
    return out


def judge_scope(stat, vals, rows, text):
    if "Debuff" in stat or stat == "enemyRestrainDef":
        return "enemy", "data"
    if stat in ("multAdd", "critOverflowToDmgGenCap"):
        return "hero", "data"
    exact, kind = set(), set()
    for v in rows:
        for k in _STAT_KIND.get(stat, ()):
            hn, sn = _OWN[k]
            h = [v[f"Hero{q}_{n}"] for q in (1, 2) for n in hn if f"Hero{q}_{n}" in v]
            s = [v[f"Soldier{q}_{n}"] for q in (1, 2) for n in sn if f"Soldier{q}_{n}" in v]
            e = [v[f"{w}2_{n}"] for w in ("Hero", "Soldier") for n in _RECV.get(k, ()) if f"{w}2_{n}" in v]
            w = "both" if h and s else "hero" if h else "sol" if s else None
            if w:
                kind.add(w)
                if any(x in vals for x in h + s):
                    exact.add(w)
                    if len(exact & {"hero", "sol"}) == 2:  # 英雄與士兵拆成兩個 buff
                        exact = (exact - {"hero", "sol"}) | {"both"}
            if any(x in vals for x in e):
                exact.add("enemy")
    own = exact - {"enemy"}
    if "both" in own:
        own = {"both"}
    if len(own) == 1 and ("enemy" not in exact or not re.search(r"敵(?:軍|方|受)|目標.{0,6}(?:遭受|受到)", text)):
        return own.pop(), "data"
    if exact == {"enemy"}:
        return "enemy", "data"
    if stat in ("dmgSkill", "dmgSkillAoe"):
        return "hero", "kind"  # 技能增傷沒有士兵欄位
    if re.search(r"(?:敵軍|敵方|目標|敵)(?:部隊)?[^，。；]{0,8}(?:遭受|受到|受)[^，。；]{0,12}(?:傷害|暴|傷)", text):
        return "enemy", "text"
    if re.search(r"(?:^|[，。、：:時則使軍])士兵[^，。；交]{0,12}(?:提升|提高|增加|\+)", text) and "英雄" not in text:
        return "sol", "text"
    if re.search(r"英雄[^，。；]{0,10}(?:提升|提高|增加|\+)", text):
        return "hero", "text"
    if re.search(r"(?:遭受|受到來自|受到[^，。；]{1,8}攻擊時遭受)[^，。；]{0,10}傷害[^，。；]{0,3}(?:增加|提升)|受暴率|雙防降低", text):
        return "enemy", "text"
    if len(kind) == 1:
        return kind.pop(), "kind"
    # 同類項目在拆包中全數為英雄與士兵同時加成（全屬性／攻智 60 餘項無例外）
    if stat == "buffPct" or "全屬性" in text or re.search(r"剋制(?:關係)?的部隊交戰時[^。；]*傷害", text):
        return "both", "rate"
    if "部隊" in text and re.search(r"部隊[^，。；]{0,10}(?:提升|提高|增加|\+)", text):
        return "both", "text"
    return "hero", "guess"


def annotate_scope(entry, rows, more=None, name=""):
    if not entry:
        return
    for key in ("passives", "conditions", "sliders"):
        for it in entry.get(key) or []:
            text = " ".join(str(it.get(k) or "") for k in ("desc", "label", "name"))
            for e in it.get("effects") or ([it] if it.get("stat") else []):
                base = float(e.get("val", e.get("per", 0)) or 0)
                vals = {round(base * 100)}
                if "per" in e:
                    vals.add(round(base * 100 * float(it.get("max") or 1)))
                full = text + " " + str(e.get("label") or "")
                if e.get("whoSrc") == "manual":  # 人工核過拆包的對象，不重算
                    continue
                e["who"], e["whoSrc"] = judge_scope(e["stat"], vals, rows, full)
                if e["whoSrc"] == "guess" and more:
                    # 超絕常由召喚物或衍生技能施放，沒有直接連結，改用同名 buff 比對
                    tokens = re.findall(r"\[([^\[\]]{2,8})\]", full) + ([name] if name and it.get("fbGroup") else [])
                    for extra in more(tokens):
                        w, src = judge_scope(e["stat"], vals, extra, full)
                        if src == "data":
                            e["who"], e["whoSrc"] = w, "family"
                            break


_TRAIT_RE = re.compile(
    r"((?:(?:造成)?(?:攻擊力?|防禦|魔防|攻防|暴擊率|暴擊傷害|暴擊|傷害|生命|全屬性)(?:[、，與和]|各)*)+)"
    r"(?:都|各|額外)*(?:提升|提高|增加)(\d+)%")


def parse_soldier_trait(desc):
    """把士兵特性文字拆成常駐／條件／每格三類，只留影響士兵輸出的項目。"""
    out = {"passives": [], "conditions": [], "sliders": []}
    for ci, cl in enumerate(x.strip() for x in re.split(r"[。；\n]+", desc or "") if x.strip()):
        head = ""
        for m in _TRAIT_RE.finditer(cl):
            pre = cl[:m.start()]
            tail = re.split(r"[，]", pre)[-1]
            if re.search(r"遭受[^，]{0,8}$|治療[^，]*$|科技", tail) or re.search(r"敵軍[^，]*$", tail) and "使" in tail:
                continue
            words, val = m.group(1).replace("攻擊造成", "造成"), float(m.group(2))
            effs = []
            if re.search(r"攻擊|攻防|全屬性", words):
                effs.append({"stat": "buffPct", "val": val})
            if re.search(r"暴擊率|暴擊(?=[、，與和]|$)", words):
                effs.append({"stat": "critRate", "val": val})
            if "暴擊傷害" in words:
                effs.append({"stat": "critDmg", "val": val})
            if re.search(r"(?<!暴擊)傷害", words):
                effs.append({"stat": "dmgGen", "val": val})
            if not effs:
                continue
            for e in effs:
                e["who"] = "sol"
            cond = re.sub(r"[，、]?(?:士兵|部隊|使得士兵|則士兵|此時)?$", "", pre).strip("，、 ")
            cond = re.sub(r"(?:士兵|部隊)?(?:攻擊|防禦|魔防|暴擊率|生命|遭受|造成)[^，]*?(?:提升|降低)\d+%[，、]?(?:且|並|與)?", "", cond).strip("，、 ")
            cond = cond or (head if "額外" in cl[m.start():m.end() + 2] else "")
            head = cond or head
            per = re.search(r"每(?:移動)?(?:一|1|有一|間隔1|相距1|與敵軍相距1|與敵軍每間隔1)?[格個]|每有一個|每移動一格|每相距|每與敵軍|每間隔", cond)
            if per:
                cap = re.search(r"(?:上限|最大|最多|最高)(?:提升)?(\d+)%", cl[m.end():])
                out["sliders"].append({"id": f"c{ci}_{m.start()}", "desc": cl, "unit": "個" if "強化" in cond else "格",
                                       "max": max(1, round(int(cap.group(1)) / val)) if cap else 5,
                                       "effects": [{"stat": e["stat"], "per": e["val"], "who": "sol"} for e in effs]})
            elif cond:
                out["conditions"].append({"id": f"c{ci}_{m.start()}", "cond": cond, "desc": cl, "effects": effs})
            else:
                out["passives"] += [dict(e, desc=cl) for e in effs]
        for m in re.finditer(r"(士兵|部隊)?(?:此次戰鬥)?無視敵軍(\d+)%的?(?:防禦|魔防)", cl):
            who = "both" if m.group(1) != "士兵" else "sol"
            out["conditions"].append({"id": f"c{ci}_ig", "cond": cl[:m.start()].strip("，、 "), "desc": cl,
                                      "effects": [{"stat": "defIgnore", "val": float(m.group(2)), "who": who}]})
    return out


def _p(stat, val):
    return {"stat": stat, "val": float(val), "who": "sol"}


def _c(key, cond, *effs):
    return {"id": f"x_{key}", "cond": cond, "desc": cond, "effects": [_p(a, b) for a, b in effs]}


def _s(key, name, unit, mx, *effs):
    return {"id": f"x_{key}", "desc": name, "unit": unit, "max": mx,
            "effects": [{"stat": a, "per": float(b), "who": "sol"} for a, b in effs]}


# 文字不規則（效果翻倍、血量越高、額外提升省略主詞）的特性，數值依拆包 buff 補正
TRAIT_ADD = {
    136: {"conditions": [_c("weak", "目標擁有弱化效果：攻擊再 +15%", ("buffPct", 15)),
                         _c("weak_act", "主動攻擊且目標擁有弱化效果：傷害再 +15%", ("dmgGen", 15))]},
    247: {"conditions": [_c("alone", "周圍 1 格沒有友軍：攻擊再 +20%", ("buffPct", 20))]},
    252: {"conditions": [_c("clean", "進入戰鬥時自身沒有弱化效果：傷害再 +20%", ("dmgGen", 20))]},
    515: {"conditions": [_c("water", "在水中：攻擊再 +15%", ("buffPct", 15)),
                         _c("water_ig", "在水中且主動攻擊水中的敵軍：無視防禦再 +10%", ("defIgnore", 10))]},
    818: {"sliders": [_s("dist", "與敵軍間隔格數", "格", 3, ("buffPct", 5))]},
    5130: {"sliders": [_s("hp", "士兵血量越高，攻擊與傷害越高（最大 30%）", "階", 3, ("buffPct", 10), ("dmgGen", 10))]},
    5203: {"sliders": [_s("hp", "士兵生命越高，攻擊越高（最大 45%）", "階", 3, ("buffPct", 15))]},
    5210: {"conditions": [_c("hp80", "士兵生命高於 80%：攻擊再 +20%", ("buffPct", 20))]},
    5237: {"conditions": [_c("hp", "敵軍生命百分比低於或等於本部隊：攻擊再 +15%", ("buffPct", 15))]},
    5511: {"conditions": [_c("water", "進入戰鬥前在水中：攻擊再 +15%", ("buffPct", 15))]},
    5514: {"conditions": [_c("water", "在水中：攻擊再 +20%", ("buffPct", 20))]},
    5622: {"sliders": [_s("hp", "士兵生命越高，攻擊越高（最大 45%）", "階", 3, ("buffPct", 15))]},
}
TRAIT_SLIDER_MAX = {324: 3, 812: 3, 5602: 3}


def fix_soldier_trait(sid, trait):
    for key, items in TRAIT_ADD.get(sid, {}).items():
        trait[key] += items
    if sid in TRAIT_SLIDER_MAX:
        for sl in trait["sliders"]:
            sl["max"] = TRAIT_SLIDER_MAX[sid]
    if sid == 135:  # 每點移動力無視 10%，最多 30%
        trait["conditions"] = [x for x in trait["conditions"] if not x["id"].endswith("_ig")]
        trait["sliders"].append(_s("move", "士兵移動力", "點", 3, ("defIgnore", 10)))
    if sid == 5311:  # 「抵擋…傷害，防禦提升」是護盾，不是增傷
        trait["conditions"] = [x for x in trait["conditions"] if "骸骨鍍層" not in x["cond"]]
    if sid == 507:  # 海怪：拆包限主動方，說明沒寫
        for x in trait["conditions"]:
            x["cond"] = x["cond"].replace("攻擊50%", "主動攻擊50%")
    if sid == 1104:
        for x in trait["conditions"]:
            x["cond"] = x["cond"].split("，")[-1]
    return trait


def melee_free(desc):
    """不受近戰傷害減免：True 為固定生效，字串為生效條件。"""
    for cl in re.split(r"[。；\n]+", desc or ""):
        m = re.search(r"(?:不受|無視)近戰傷害減免", cl)
        if m:
            if "水中" in cl[:m.start()]:
                return "在水中時"
            if "被攻擊" in cl[:m.start()]:
                return "被攻擊時"
            terrain = re.match(r"在「樹林」.*?時", cl)
            if terrain:
                return terrain.group(0)
            return True
    return False


def trait_data_values(rows):
    """拆包中只加士兵的輸出數值，用來反查文字解析有沒有漏。"""
    got = set()
    for v in rows:
        for stat, names in (("buffPct", ("ATMul", "AllMul")), ("dmgGen", ("PsyDmgMul", "MagicDmgMul")),
                            ("critRate", ("CriticalRateAdd",)), ("critDmg", ("CriticalDamageAdd",)), ("defIgnore", ("IgnoreDFMul",))):
            for n in names:
                for q in (1, 2):
                    x = v.get(f"Soldier{q}_{n}")
                    if x and x > 0:
                        got.add((stat, x / 100))
    return got


def scope_list(rows):
    """[種類, 數值%, 對象]，供網頁比對由說明文字即時解析出的效果。"""
    got = {}
    for v in rows:
        for k, (hn, sn) in _OWN.items():
            for w, pre, names in (("hero", "Hero", hn), ("sol", "Soldier", sn), ("enemy", "Hero", _RECV.get(k, ()))):
                for n in names:
                    for q in (1, 2):
                        x = v.get(f"{pre}{q}_{n}")
                        if x and x > 0:
                            got.setdefault((k, x / 100), set()).add(w)
    out = []
    for (k, x), who in sorted(got.items()):
        if k == "mg" and "hero" not in who:
            continue  # 士兵攻擊已列在 at
        out += [[k, x, "both"]] if {"hero", "sol"} <= who else [[k, x, w] for w in sorted(who - {"enemy"})]
        if "enemy" in who:
            out.append([k, x, "enemy"])
    return out


def recv_list(rows):
    """減傷的作用對象：[phys/magic, 數值%, hero/sol/both]，部隊互打頁用。"""
    got = {}
    for v in rows:
        for kind, name in (("phys", "PsyDmgRecvMul"), ("magic", "MagicDmgRecvMul")):
            for w, pre in (("hero", "Hero"), ("sol", "Soldier")):
                for q in (1, 2):
                    x = v.get(f"{pre}{q}_{name}")
                    if x and x < 0:
                        got.setdefault((kind, -x / 100), set()).add(w)
    return [[k, x, "both" if len(who) == 2 else next(iter(who))] for (k, x), who in sorted(got.items())]


def soldier_def_list(rows):
    """會作用於士兵的防禦、魔防百分比：[DF/MagicDF, 數值%（可為負）]，部隊互打頁用。"""
    got = set()
    for v in rows:
        for kind, names in (("DF", ("DFMul", "AllMul")), ("MagicDF", ("MagicDFMul", "AllMul"))):
            for n in names:
                for q in (1, 2):
                    x = v.get(f"Soldier{q}_{n}")
                    if x:
                        got.add((kind, x / 100))
    return [list(x) for x in sorted(got)]


# 寫成「攻擊提升」、拆包卻是克制類的效果（BuffType 98 對有特定標記的敵人；21 沒有指定兵種）：進克制係數，不進攻擊加成。
# (類別, 編號, 項目 id, 拆包 buff)。數值與攻／智欄位都和拆包核對，對不上就保留原樣並警告
RESTRAIN_ITEMS = [
    ("skills", "12997", "stiff", 13008),       # 霞 櫻花亂舞：對硬直
    ("skills", "12651", "c_0", 12895),         # 尤彌爾 燃血審判：對有弱化的敵軍
    ("skills", "12535", "c_0", 12645),         # 薩格尼 極冬之裁
    ("skills", "12666", "c_0", 12912),         # 聖雷獨角獸 聖雷裁決
    ("skills", "12988", "c_4", 9312995),       # 斷翼鳥 獵魂絕殺：對注視、識破
    ("skills", "13068", "butterfly", 13105),   # 蝴姆巴巴 山罡禍流
    ("skills", "13149", "debuff", 9413208),    # 雅希 噬魂永墮
    ("skills", "13193", "bomb", 9413257),     # 秘法全知者 元素創滅：對有元素爆彈
    ("skills", "13163", "hp", 13224),          # 狺 審判之眼
    ("heroes", "99265", "wound", 978867),      # 黎加 隱傷
    ("heroes", "99280", "c_2", 8964),          # 沙律 破綻感知
    ("heroes", "99286", "feather", 999019),    # 迦樓羅王力加 迦樓羅王之羽
    ("equips", "603", "1", 9952027),           # 絕末之視：對咒縛
]
_RESTRAIN_ANY_VALUE = {13224}  # 拆包分三檔（10＋5＋5），計算器用拉桿近似


def move_to_restrain(payload, buffs):
    mech, bad = payload.get("mechanics", {}), []
    for cat, key, tail, bid in RESTRAIN_ITEMS:
        b, entry = buffs.get(bid) or {}, (mech.get(cat) or {}).get(key) or {}
        p = _ints(b.get("BuffTypeParam4")) + [0] * 4
        at, mg = p[0], p[2]
        stat = "restrain" if at and mg else "restrainPhys" if at else "restrainMag"
        done = 0
        if b.get("BuffType") in (21, 98) and max(at, mg) > 0:
            for part in (entry, entry.get("passive_only") or {}):
                for it in (part.get("conditions") or []) + (part.get("sliders") or []):
                    if not str(it.get("id")).endswith("_" + tail):
                        continue
                    for e in it["effects"]:
                        v = e.get("val", e.get("per"))
                        if not str(e["stat"]).startswith("buffPct") or (v != max(at, mg) and bid not in _RESTRAIN_ANY_VALUE):
                            continue
                        e["stat"], e["label"] = stat, re.sub(r"^\S+", "克制", e["label"])
                        e["who"], e["whoSrc"] = "both", "data"  # Param2 空白＝整個部隊
                        done += 1
        if not done:
            bad.append(f"{cat}:{key}_{tail}")
    if bad:
        print("      [warn] 克制類效果對不上拆包，仍算在攻擊加成：", "、".join(bad))
    return bad


def annotate_soldier_scope(payload, skills, buffs, prop_enum, equip_skill, talent_skill, soldier_skill, heart_unlock, set_skill):
    def rows_of(sid):
        return collect_buff_rows(skill_buff_ids(skills.get(sid)), buffs, skills, prop_enum) if sid else []

    # 由標記或狀態觸發的 buff 沒有直接連結：同一技能的 buff 編號為「前綴 + 技能編號」，或以狀態名稱尋找
    by_name = {}
    for bid, b in buffs.items():
        by_name.setdefault(re.sub(r"<.*?>|[\[\]\s]", "", str(b.get("Name") or "")), []).append(bid)
    ids_text = [(str(bid), bid) for bid in buffs]

    def more_of(sid):
        fam = []

        def find(tokens):
            if not fam and sid:
                roots = {str(sid)} | {str(x) for x in skill_buff_ids(skills.get(sid)) if 1000 < x < 100000}
                pat = re.compile(r"^(?:[5-9]\d{1,2})?(?:" + "|".join(sorted(roots)) + r")$")
                fam.append(collect_buff_rows([b for t, b in ids_text if pat.match(t)], buffs, skills, prop_enum))
            yield from fam
            for t in tokens:
                yield collect_buff_rows(by_name.get(re.sub(r"\s", "", t), []), buffs, skills, prop_enum)
        return find

    for sid, k in payload.get("skills", {}).items():
        if not k.get("is_active") and str(sid).isdigit():
            got = soldier_def_list(rows_of(int(sid)))
            if got:
                k["sol_def"] = got
    mech = payload.get("mechanics", {})
    names = {str(k): v.get("name", "") for k, v in payload.get("skills", {}).items()}
    for sid, e in mech.get("skills", {}).items():
        rows = rows_of(int(sid)) if sid.isdigit() else []
        more = more_of(int(sid)) if sid.isdigit() else None
        name = names.get(sid, "")
        annotate_scope(e, rows, more, name)
        annotate_scope(e.get("passive_only"), rows, more, name)
    for eid, e in mech.get("equips", {}).items():
        annotate_scope(e, rows_of(equip_skill.get(int(eid))), more_of(equip_skill.get(int(eid))))
    for hid, e in mech.get("heroes", {}).items():
        annotate_scope(e, rows_of(talent_skill.get(hid)), more_of(talent_skill.get(hid)))
        annotate_scope(e.get("sp"), rows_of(talent_skill.get(f"{hid}_sp")), more_of(talent_skill.get(f"{hid}_sp")))
    for sid, e in mech.get("soldiers", {}).items():
        annotate_scope(e, rows_of(soldier_skill.get(int(sid))) if sid.isdigit() else [])
    for s in payload.get("soldiers", []):
        d = s.get("skill_desc") or ""
        s["trait"] = fix_soldier_trait(s["id"], parse_soldier_trait(d))
        s["melee_free"] = melee_free(d)
        more = re.search(r"額外生效水兵科技[：:]((?:\[[^\]]+\])+)", d)
        if more:
            s["extra_tech"] = {"army": 5, "names": re.findall(r"\[([^\]]+)\]", more.group(1))}
        s["magic"] = bool(re.search(r"普通攻擊造成的.?物理傷害.?[，,]?全部視為.?魔法傷害", d))
        s["trait_data"] = sorted([list(x) for x in trait_data_values(rows_of(soldier_skill.get(s["id"])))])
    for eq in payload.get("equips", []):
        rows = [r for sid in eq.pop("_scope_skills", []) for r in rows_of(sid)]
        eq["scope"] = scope_list(rows)
        if recv_list(rows):
            eq["recv"] = recv_list(rows)
    for r in payload.get("resonances", []):
        r["scope4"] = scope_list(rows_of(set_skill.get(r["id"])))
        if recv_list(rows_of(set_skill.get(r["id"]))):
            r["recv"] = recv_list(rows_of(set_skill.get(r["id"])))
    for cov in payload.get("covenants", []):
        for cb in cov.get("center_buffs", []):
            cb["scope"] = scope_list(collect_buff_rows([cb.pop("_buff", None)], buffs, skills, prop_enum))
    for h in payload.get("heroes", []):
        for key, tid in (("recv", h["id"]), ("sp_recv", f"{h['id']}_sp")):
            got = recv_list(rows_of(talent_skill.get(str(tid)) or talent_skill.get(tid)))
            if got:
                h[key] = got
            got = soldier_def_list(rows_of(talent_skill.get(str(tid)) or talent_skill.get(tid)))
            if got:
                h[key.replace("recv", "sol_def")] = got
        cast = h.get("casting")
        if cast and "_skill" in cast:
            rows = rows_of(cast.pop("_skill"))
            cast["scope"] = scope_list(rows)
            if recv_list(rows):
                cast["recv"] = recv_list(rows)
            if soldier_def_list(rows):
                cast["sol_def"] = soldier_def_list(rows)
        for m in (h.get("heart_fetter") or {}).get("milestones", []):
            effs = trait_data_values(rows_of(heart_unlock.get((h["id"], m.get("lv"), m.get("desc")))))
            got = recv_list(rows_of(heart_unlock.get((h["id"], m.get("lv"), m.get("desc")))))
            if got:
                m["recv"] = got
            hero_vals = [v for r in rows_of(heart_unlock.get((h["id"], m.get("lv"), m.get("desc")))) for v in r if v.startswith("Hero")]
            if effs:
                m["sol_effects"] = [{"stat": a, "val": b} for a, b in sorted(effs)]
                m["sol_only"] = not any(re.search(r"(?:DmgMul|ATMul|CriticalRateAdd|CriticalDamageAdd|IgnoreDFMul)$", v) for v in hero_vals)
