"""產生 PVP 戰場速判 pvp.html（獨立單檔，資料內嵌，可直接雙擊或傳到手機開）。

用法：python build_pvp.py          產生 pvp.html
      python build_pvp.py --check  只檢查 pvp.html 是否與來源同步

pvp.html 是產生出來的檔案，請勿手改：
  單方傷害公式改 index.html；交戰模擬與畫面改 pvp_template.html；遊戲資料由 extract_game_data.py 更新。
"""
from __future__ import annotations

import sys
from pathlib import Path

from build_simple import MARK, extract_core

ROOT = Path(__file__).resolve().parent
DATA = "/*__DATA__*/"
# pvp_template.html 直接用到的核心項目，其餘相依的函式與常數會自動帶入
ROOTS = [
    "state", "indexGameData", "makeBuild", "applyGameDataToBuild", "syncCountersForBuild", "resetToNormalAttackType", "switchOwnGearDmgType",
    "calcDamage", "calcSoldierDamage", "getSharedMechanics", "talentAtStar", "isTriggerOn", "getSliderVal", "getHeartMilestonesForBuild",
    "getSoldierOwnItems", "getBuildGearCfg", "getHeroMeleeFree", "SOL_MELEE_PUNISH", "SOL_HITS","solCfg", "solOpt",
    "computeSoldierStat", "computeHeroMaxWhite", "computeAuxStat", "computeEntryDex", "getFinalStat", "soldierTag", "isMixedTroop", "buildJob",
    "battleRole", "BT_PLACE_RX", "canJobUseEquip", "collabTwin", "jobDmgType", "heroMatchesSavedSearch", "escapeHtml", "fmt",
    "ICON_BASE", "GAME", "HERO_MAP", "SKILL_MAP", "EQUIP_MAP", "SOLDIER_MAP", "RES_MAP", "COV_MAP",
    "applyAccountHero", "loadAccountImport", "loadSavedBuilds", "ACCOUNT_KEY", "ACCT_BLANK",
]


def build(root: Path = ROOT) -> str:
    read = lambda n: (root / n).read_text(encoding="utf-8")
    tpl = read("pvp_template.html")
    for mark in (MARK, DATA):
        if tpl.count(mark) != 1:
            raise SystemExit(f"pvp_template.html 必須剛好有一個 {mark}")
    data = read("langrisser_calc_data.js").strip().replace("</script>", "<\\/script>")
    return tpl.replace(MARK, extract_core(read("index.html"), ROOTS).strip()).replace(DATA, data)


if __name__ == "__main__":
    out, target = build(), ROOT / "pvp.html"
    if "--check" in sys.argv:
        ok = target.exists() and target.read_text(encoding="utf-8") == out
        print("pvp.html 已同步" if ok else "pvp.html 與來源不同步，請執行 python build_pvp.py")
        sys.exit(0 if ok else 1)
    target.write_text(out, encoding="utf-8")
    print(f"pvp.html {len(out.encode()) / 1024:.0f} KB")
