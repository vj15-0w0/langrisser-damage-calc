#!/usr/bin/env python3
"""
Automated data integrity audit for langrisser_calc_data.js.
Checks foundational invariants so structural bugs (non-damage skills in active attack menu,
missing stat-conversion buffs, unexpanded multi-choice/transform skills, phys/magic mismatches)
are caught automatically after every extraction or rule change.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA_JS = ROOT / "langrisser_calc_data.js"

# Known damage-typed utility skills that intentionally deal no direct battle/AOE damage
ALLOWED_NO_MULT_DMG_SKILLS = {
    12082,  # 聖獸讚歌: [物理傷害] teleport + grants 海衛/巨龍屏障/野獸震懾, no damage multiplier
}

# Known non-damage descriptions that happen to mention stat words (e.g. debuffs or ally buffs)
ALLOWED_NON_CONVERSION_SKILLS = {
    12224,  # 折戟: 目標為非玩家英雄時，效果替換為「攻擊、智力降低25%」
    12179,  # 禁衛任命: 護衛代替進入戰鬥
    12219,  # 聖王庇護: 失去戒律後技能替換
    13157,  # 虹輝綻放: 非競技模式中沒有生命限制並且替換為固定傷害
}


def load_data():
    raw = DATA_JS.read_text(encoding="utf-8")
    payload = raw.split("=", 1)[1].strip().rstrip(";").strip()
    return json.loads(payload)


def run_audit(verbose: bool = True) -> int:
    data = load_data()
    heroes = data.get("heroes", [])
    skills = data.get("skills", {})
    equips = data.get("equips", [])

    errors = []
    warnings = []

    # 1. Attack skill classification & multiplier sanity
    attack_skills = [s for s in skills.values() if s.get("is_attack")]
    non_dmg_attack = []
    missing_mult_attack = []
    for s in attack_skills:
        tt = s.get("type_text") or ""
        if not s.get("mult") and not s.get("segments"):
            missing_mult_attack.append((s["id"], s["name"], tt))
        if tt in ("支援", "治療", "超絕強化", "被動", "變身", "召喚"):
            non_dmg_attack.append((s["id"], s["name"], tt, s.get("mult")))

    if not attack_skills:
        errors.append("FATAL: No skills have `is_attack` flag populated yet.")
    if missing_mult_attack:
        errors.append(f"is_attack=True but missing mult/segments ({len(missing_mult_attack)}): {missing_mult_attack[:8]}")
    if non_dmg_attack:
        errors.append(f"Non-damage type_text marked is_attack=True ({len(non_dmg_attack)}): {non_dmg_attack[:8]}")

    # 2. Damage-typed skills missing is_attack or mult
    dmg_missing = []
    for s in skills.values():
        tt = s.get("type_text") or ""
        if "傷害" in tt and int(s["id"]) not in ALLOWED_NO_MULT_DMG_SKILLS:
            if not s.get("is_attack") or not s.get("mult"):
                dmg_missing.append((s["id"], s["name"], tt, s.get("mult")))
    if dmg_missing:
        errors.append(f"Damage-typed skills missing is_attack/mult ({len(dmg_missing)}): {dmg_missing[:8]}")

    # 3. Phys vs Magic classification consistency
    pm_mismatch = []
    for s in attack_skills:
        tt = s.get("type_text") or ""
        if tt == "物理傷害" and s.get("is_magic"):
            pm_mismatch.append((s["id"], s["name"], "物理傷害 but is_magic=True"))
        elif tt == "魔法傷害" and not s.get("is_magic"):
            pm_mismatch.append((s["id"], s["name"], "魔法傷害 but is_magic=False"))
    if pm_mismatch:
        errors.append(f"Phys/Magic type_text mismatch ({len(pm_mismatch)}): {pm_mismatch[:8]}")

    # 4. Stat conversion coverage (replace & add)
    conv_pat = re.compile(r"(防禦|魔防|生命|雙防).{0,12}(代替|替換).{0,6}(攻擊|智力)")
    missing_conv_skills = []
    for s in skills.values():
        sid = int(s["id"])
        if sid in ALLOWED_NON_CONVERSION_SKILLS:
            continue
        desc = s.get("desc") or ""
        if conv_pat.search(desc) and not s.get("stat_conversions"):
            missing_conv_skills.append((sid, s["name"], desc[:60]))
    if missing_conv_skills:
        errors.append(f"Stat-replace skills missing stat_conversions ({len(missing_conv_skills)}): {missing_conv_skills[:8]}")

    missing_conv_talents = []
    for h in heroes:
        desc = h.get("talent_desc") or ""
        if conv_pat.search(desc) and not h.get("stat_conversions"):
            missing_conv_talents.append((h["id"], h["name"], desc[:60]))
    if missing_conv_talents:
        errors.append(f"Stat-replace talents missing stat_conversions ({len(missing_conv_talents)}): {missing_conv_talents[:8]}")

    # 5. Transform / SkillChange gating check
    gated_skills = [s for s in skills.values() if s.get("requires_state")]
    expanded_children = [s for s in skills.values() if s.get("parent_skill_id")]
    if not expanded_children:
        errors.append("No SkillType_SkillSelect child skills expanded yet (expected >= 20).")
    if not gated_skills:
        errors.append("No BuffType_SkillChange state-gated skills extracted yet (expected >= 10, incl. 神降者 深淵的裁斷).")

    # Verify specific sentinel cases
    # 5a. Luna (26): 風神領域 (12054) must NOT be is_attack, and MUST have MDEF*1.5 -> AT replace conversion
    s_wind = skills.get("12054")
    if not s_wind:
        errors.append("Sentinel missing: 12054 風神領域")
    else:
        if s_wind.get("is_attack"):
            errors.append("Sentinel fail: 12054 風神領域 must NOT be is_attack=True")
        convs = s_wind.get("stat_conversions") or []
        if not any(c.get("src") == "MagicDF" and c.get("dst") == "AT" and abs(c.get("ratio", 0) - 1.5) < 1e-6 and c.get("replace") for c in convs):
            errors.append(f"Sentinel fail: 12054 風神領域 missing MagicDF*1.5->AT replace conversion (got {convs})")

    # 5b. 神降者 (99212): 9912585 深淵的裁斷 must exist, be is_attack=True, and have requires_state pointing to 12585
    s_abyss = skills.get("9912585")
    if not s_abyss:
        errors.append("Sentinel missing: 9912585 深淵的裁斷 (神降者變身技)")
    else:
        if not s_abyss.get("is_attack"):
            errors.append("Sentinel fail: 9912585 深淵的裁斷 must be is_attack=True")
        rs = s_abyss.get("requires_state") or {}
        if rs.get("skill_id") != 12585:
            errors.append(f"Sentinel fail: 9912585 深淵的裁斷 requires_state should point to 12585 (got {rs})")

    # 5c. 靈宗秘錄 (12440): children 9912440 (物理 1.7x) & 9812440 (魔法 1.7x)
    for csid, want_mag in [(9912440, False), (9812440, True)]:
        cs = skills.get(str(csid))
        if not cs or not cs.get("is_attack") or bool(cs.get("is_magic")) != want_mag:
            errors.append(f"Sentinel fail: 靈宗秘錄 child {csid} missing or wrong is_magic={want_mag}")

    # 5d. Mutual exclusivity check:
    # - 風神領域 (12054) & 風之纏繞 (10420) MUST share excl_groups (SubType 10111)
    # - 古巨拉 海衛 (11732, SubType 9911732) & 鋼鐵龍衛 (13181, SubType 9713244) & 巨龍屏障 (11734, SubType 10111) must NOT be mutually exclusive
    s_w1, s_w2 = skills.get("12054"), skills.get("10420")
    if s_w1 and s_w2:
        g1, g2 = set(s_w1.get("excl_groups") or []), set(s_w2.get("excl_groups") or [])
        if not (g1 & g2):
            errors.append(f"Sentinel fail: 12054 風神領域 & 10420 風之纏繞 must share excl_groups (got {g1} vs {g2})")
    s_j1, s_j2, s_j3 = skills.get("11732"), skills.get("13181"), skills.get("11734")
    if s_j1 and s_j2 and s_j3:
        gj1, gj2, gj3 = set(s_j1.get("excl_groups") or []), set(s_j2.get("excl_groups") or []), set(s_j3.get("excl_groups") or [])
        if (gj1 & gj2) or (gj1 & gj3) or (gj2 & gj3):
            errors.append(f"Sentinel fail: 古巨拉 海衛/鋼鐵龍衛/巨龍屏障 have distinct Buff SubTypes and must NOT mutually exclude each other ({gj1}, {gj2}, {gj3})")

    # 5e. Ally-only equips must NOT grant self-buff conditions/passives
    mech = data.get("mechanics") or {}
    eq_mech = mech.get("equips") or {}
    for eid_str, ename in [("195", "王者之冠"), ("462", "風襲羽冠"), ("535", "無瑕的頌贊"), ("612", "天馬之輝耀")]:
        em = eq_mech.get(eid_str)
        if em and (em.get("conditions") or em.get("passives") or em.get("sliders")):
            errors.append(f"Sentinel fail: Ally-only equip {eid_str} ({ename}) must not have self-buff mechanics: {em}")

    # 5f. Universal Buff SubType mutual exclusivity sentinels
    sk_mech = mech.get("skills") or {}
    st_sentinels = [
        ("skills", "10806", 2844, "神跡"),
        ("skills", "10603", 2844, "瞄準"),
        ("skills", "12092", 2844, "奇蹟之海"),
        ("skills", "10328", 1100, "騎士精神"),
        ("skills", "10309", 1100, "強襲"),
        ("skills", "10305", 10001, "攻擊指揮"),
        ("skills", "10832", 10832, "進擊的加護"),
        ("skills", "12370", 10832, "進擊的頌歌"),
        ("skills", "11705", 11705, "冷血"),
        ("skills", "12236", 11705, "孤影疾襲"),
        ("skills", "12331", 2888, "快速裝填"),
        ("equips", "540", 10001, "煌焰永誓"),
        ("equips", "522", 10832, "少女的希冀"),
        ("equips", "560", 1100, "浩渺之謎"),
        ("heroes", "53", 10001, "蘭芳特天賦"),
    ]
    for cat, kid, want_st, lbl in st_sentinels:
        ent = (mech.get(cat) or {}).get(kid) or {}
        found_sts = set()
        for p in ent.get("passives") or []:
            if p.get("buffSubType"):
                found_sts.add(p["buffSubType"])
        for c in ent.get("conditions") or []:
            for e in c.get("effects") or []:
                if e.get("buffSubType"):
                    found_sts.add(e["buffSubType"])
        for sl in ent.get("sliders") or []:
            for e in sl.get("effects") or []:
                if e.get("buffSubType"):
                    found_sts.add(e["buffSubType"])
        if want_st not in found_sts:
            errors.append(f"Sentinel fail: {cat}:{kid} ({lbl}) missing buffSubType {want_st} (got {found_sts})")

    # Hero 5 (克麗絲) innate 20% dmg passive must NOT be tagged with SubType 2844
    h5 = (mech.get("heroes") or {}).get("5") or {}
    if any(p.get("buffSubType") == 2844 for p in h5.get("passives") or []):
        errors.append("Sentinel fail: Hero 5 (克麗絲) innate passive must NOT be tagged with SubType 2844")

    # 6. Hero job white stats completeness
    bad_jobs = []
    for h in heroes:
        for j in h.get("jobs", []):
            mw = j.get("max_white_6star") or {}
            if not all(k in mw for k in ("HP", "AT", "Magic", "DF", "MagicDF", "DEX")):
                bad_jobs.append((h["id"], h["name"], j.get("name")))
    if bad_jobs:
        errors.append(f"Hero jobs missing 6-stat white values ({len(bad_jobs)}): {bad_jobs[:5]}")

    # 7. Hero skill references must exist in skills map
    dangling = []
    for h in heroes:
        for sid in h.get("skills", []):
            if str(sid) not in skills:
                dangling.append((h["id"], h["name"], sid))
    if dangling:
        errors.append(f"Dangling hero skill IDs ({len(dangling)}): {dangling[:8]}")

    if verbose:
        print(f"=== Langrisser Calc Data Audit ===")
        print(f"Heroes: {len(heroes)} | Skills: {len(skills)} (attack={len(attack_skills)}, select_children={len(expanded_children)}, state_gated={len(gated_skills)}) | Equips: {len(equips)}")
        conv_skill_cnt = sum(1 for s in skills.values() if s.get("stat_conversions"))
        conv_hero_cnt = sum(1 for h in heroes if h.get("stat_conversions"))
        print(f"Stat conversions: {conv_skill_cnt} skills, {conv_hero_cnt} heroes")
        if warnings:
            print(f"\n[WARNINGS] ({len(warnings)}):")
            for w in warnings:
                print(f"  - {w}")
        if errors:
            print(f"\n[ERRORS] ({len(errors)}):")
            for e in errors:
                print(f"  - {e}")
        else:
            print("\n[PASS] All foundational invariants passed!")

    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(run_audit())
