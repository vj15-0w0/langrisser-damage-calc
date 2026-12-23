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
            if is_pure_fb or re.search(r"超絕|攻防能力大幅提升|額外提升|額外\+", idesc) or iid.endswith("_fb"):
                item["fbGroup"] = sid_str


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
