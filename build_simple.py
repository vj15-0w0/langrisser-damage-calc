"""由 index.html 抽出計算核心，套進 simple_template.html，產生新手用的 simple.html。

用法：python build_simple.py          產生 simple.html
      python build_simple.py --check  只檢查 simple.html 是否與主檔同步

新手版已停止更新，平常不要執行。這支檔案仍要保留：build_pvp.py 用這裡的 extract_core 抽出計算核心。
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MARK = "/*__CORE__*/"
# 簡單版畫面直接用到的核心項目，其餘相依的函式與常數會自動帶入
ROOTS = [
    "state", "indexGameData", "makeBuild", "applyGameDataToBuild", "syncCountersForBuild", "calcDamage",
    "calcSoldierDamage", "getMechanicsForBuild", "isTriggerOn", "getSliderVal", "isOffenseDefault", "canJobUseEquip", "collabTwin",
    "jobDmgType", "heroMatchesSavedSearch", "escapeHtml", "fmt", "solCfg", "solOpt", "getSoldierOwnItems", "ICON_BASE",
    "getEntryWhite", "computeAuxStat", "getActiveStatConversions", "computeEntryDex", "computeSoldierStat",
    "GAME", "HERO_MAP", "SKILL_MAP", "EQUIP_MAP", "SOLDIER_MAP", "RES_MAP",
]


def split_top_level(src: str) -> list[tuple[str, str]]:
    """把 IIFE 內縮排兩格的宣告切成 (名稱, 原始碼)。"""
    lines = src.split("\n")
    out, i = [], 0
    while i < len(lines):
        m = re.match(r"  (?:async )?(function|const|let|var) ([\w$]+)", lines[i])
        if not m:
            i += 1
            continue
        end = i
        one_line = re.search(r";\s*(?://.*)?$", lines[i]) or (m[1] == "function" and lines[i].rstrip().endswith("}"))
        if not one_line:
            end = i + 1
            while end < len(lines) and not re.match(r"  [}\])]", lines[end]):
                end += 1
        out.append((m[2], "\n".join(lines[i:end + 1])))
        i = end + 1
    return out


def extract_core(html: str, roots: list[str] = ROOTS) -> str:
    script = re.findall(r"<script>([\s\S]*?)</script>", html)[-1]
    chunks = split_top_level(script)
    by_name = {}
    for name, code in chunks:
        by_name.setdefault(name, code)
    need, todo = set(), list(roots)
    while todo:
        name = todo.pop()
        if name in need:
            continue
        if name not in by_name:
            raise SystemExit(f"index.html 找不到核心項目：{name}")
        need.add(name)
        code = re.sub(r"//.*", "", by_name[name])
        todo += [w for w in set(re.findall(r"(?<![\w$.])[A-Za-z_$][\w$]*", code)) if w in by_name and w not in need]
    return "\n".join(code for name, code in chunks if name in need and by_name[name] == code)


def build() -> str:
    read = lambda n: (ROOT / n).read_text(encoding="utf-8")
    tpl = read("simple_template.html")
    if tpl.count(MARK) != 1:
        raise SystemExit(f"simple_template.html 必須剛好有一個 {MARK}")
    return tpl.replace(MARK, extract_core(read("index.html")).strip())


if __name__ == "__main__":
    out, target = build(), ROOT / "simple.html"
    if "--check" in sys.argv:
        ok = target.exists() and target.read_text(encoding="utf-8") == out
        print("simple.html 已同步" if ok else "simple.html 與主檔不同步，請執行 python build_simple.py")
        sys.exit(0 if ok else 1)
    target.write_text(out, encoding="utf-8")
    print(f"simple.html {len(out.encode()) / 1024:.0f} KB")
