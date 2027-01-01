# 夢戰傷害計算器

這是唯一的主說明文件。規則有變就改這裡，不另開說明檔，保持 100 行內。

## 範圍
- 使用者沒講清楚要改哪一頁、哪個功能或改到什麼程度，**先直接問，不要讀程式去推測**。最常要問的是：只查原因還是要改？
- 只做講定的範圍。發現別處也受影響時，在回報中提一句，不主動去改。
- PVP 頁與完整部隊交戰模擬已於 2026-12-29 暫停，完整封存在 `封存_PVP_2026-12-29/`（自成一套，可獨立執行）。不讀、不改、不同步；使用者說要續做時，先讀裡面的 `README_封存說明.md`。

## 檔案
| 要改什麼 | 改哪裡 |
|---|---|
| 傷害公式、主計算器畫面 | `index.html` |
| 裝備的條件防禦、天賦各星級數值 | `battle_fx.py`（讀拆包欄位，不要改回解析說明文字） |
| 攻擊端效果的數值、對象、條件 | `decode_fx.py`（共用拆包解讀器，以它為準） |
| 拆包沒有單一欄位的效果（文字版） | `build_mechanics.py`；單筆例外寫 `mechanics_overrides.json` |
| 拆包資料欄位 | `extract_game_data.py` |

- 產生檔不手改：`langrisser_damage_calc.html`、`langrisser_damage_calc_standalone.html`、`langrisser_calc_data.js`、`langrisser_calc_data.json`。
- **新手版已停止更新**：`simple.html`、`simple_template.html` 保留現狀，不改、不重建、不驗證。`build_simple.py` 一併保留。
- `README.md` 由使用者維護，沒有明確指示不要動。

## index.html 地圖（用函式名稱搜尋，行號會變）
- 傷害總式：`calcDamage`
- 克制：`collectBuildRestraints`（收集來源）、`computeClassCounterPct`（兵種）、`computeSkillCounterPct`（技能）
- 效果收集與開關：`collectMechanicsForBuild`、`isTriggerOn`、`isOffenseDefault`
- 天賦星級：`talentAtStar`
- 攻防面板：`getFinalStatDetail`、`computeAuxStat`、`getActiveStatConversions`
- 選英雄或裝備後套用資料：`applyGameDataToBuild`
- 士兵：`calcSoldierDamage`、`getSoldierBonus`、`getSoldierCounter`、`computeSoldierStat`
- 畫面：`renderActiveBuildEditor`（左側設定）、`renderRightSummary`（總值）、`renderSoldierDamage`（士兵試算）

## 讀取規則
每次呼叫前先想好「要回答哪一個問題」，只印能回答它的那幾行。

| 情況 | 做法 | 不要 |
|---|---|---|
| 找程式 | `rg -n 關鍵字` 加 `cut -c1-200`、`head`，再 `sed -n` 讀該函式（150 行內） | 一次讀好幾個大段；同一段重讀 |
| 用名稱查資料 | 先只印筆數與編號，確認唯一再用編號取欄位。英雄、士兵、技能都有大量同名資料 | 迴圈裡直接印每一筆同名資料 |
| 有等級或星級的資料 | 只取最高級那一筆 | 1～10 級全印 |
| 查技能、天賦的標記 | `python experiments/raw_buff.py 名稱`，加 `grep -o '^#.*\|FightTags.: \[[0-9, ]*\]'` | 整棵 Buff 樹印出來 |
| 看 JSON 或 dict | 先印 key 或筆數，再取要用的欄位 | 印整個物件；第一次就對全部資料跑沒試過的查詢 |
| 跑檢查工具 | 完整輸出存成檔案，只印傷害與損血段，要追原因才 `grep` 該條 | 用 `--全部` 直接印到畫面 |
| 重跑舊場次 | 和上次的檔案比對，相同印「同」，不同才印差異 | 每場結果都貼出來 |
| 看網頁 | `javascript_tool` 回傳要核對的數值 | 回傳整頁文字；沒改版面卻截圖 |
| `docs/battle-formula.md`、對話紀錄 | 搜關鍵字，只讀該段 | 整份讀 |

- 資料檔與產生檔有數 MB，不可整份讀。輸出量沒把握時，先接 `wc -c` 看大小，超過 4,000 字元就再篩。
- 輸出意外過長時，下一次呼叫就改掉查法，不要用同樣寫法再跑。
- 要讀超過 5 個大段才能動手時，先停下來說明原因。

## 拆包依據
公式、乘區、疊加、克制、技能分類一律以拆包欄位為準，不靠說明文字猜。
查單一技能、裝備或士兵：`python experiments/raw_buff.py 名稱`

| 要確認什麼 | 看哪個欄位 |
|---|---|
| 增減傷乘區 | `ConfigDataBuffInfo`／`ConfigDataEquipmentInfo` 的 `PropertyModifyType`（一般增傷、`SkillDmgMul`／`BFSkillDmgMul` 技能增傷、暴擊、無視防禦） |
| 互斥與疊加 | `ConfigDataBuffInfo.SubType`：相同互斥，不同可疊。要展開 `BuffPack (40)`、`AddBuff (23)`、`AddBuffSuper (38)` |
| 屬性轉換 | `PropertiesExchange (32)`：P1 來源、P2 目標、P3 比例／10000。同 Buff 的 `Hero2_ATMul`／`Hero2_MagicMul` ≤ -20000 是替換，否則是附加 |
| 多選一技能、變身 | `SkillType_SkillSelect (34)` 的 `SkillTypeParam4`；`BuffType_SkillChange (71)` 的 P1 → P2 |
| 技能類型、倍率、段數 | `ConfigDataSkillInfo` 的 `TypeText`、`Power`、`HitCountMax`。主動選單只收有傷害倍率的技能與普攻 |
| 破防 | 通用減防取最高，上限 30%；`BuffType_Restrain2` 負值是獨立的逆克制，與破防相乘 |
| SP 裝備、SP 士兵 | `ConfigDataEquipmentInfo` 欄位 39／40／42／45；`ConfigDataSPSoldierInfo.SecondStageExpandHeroList` |

- 來源路徑：`C:\Users\vj\Desktop\LangrisserPc\client`、`C:\Users\vj\AppData\LocalLow\Unity\BlackJack_夢幻模擬戰\`，程式會自動抓最新檔。
- 已實測的規則與驗證等級在 `docs/battle-formula.md`。
- 要在訓練場實測時，先讀 `docs/training-ground-guide.md`（座標、流程、紅線）。

## 改完
1. 只改頁面：`python rebuild.py`
   改了解析、例外或拆包：`python rebuild.py --data`（出現新圖示時補跑 `python extract_icons.py`）
2. 必須看到「稽核 PASS」，再用一個實際例子核對數字。
3. 和遊戲實測比對時，每下傷害差 1 以內才算對；不對就列為未解，不說「相符」。
4. 改到 `decode_fx.py` 或 `battle_fx.py` 時，跑 `python experiments/dmgcheck/full_audit.py 輸出.json` 對帳。
5. 公式規則有變才更新 `docs/battle-formula.md`。
6. 不主動 commit 或 push。

執行 Python 前設 `PYTHONUTF8=1`、`PYTHONDONTWRITEBYTECODE=1`。
