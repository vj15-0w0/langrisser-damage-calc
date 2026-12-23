# AGENT.md — 夢幻模擬戰傷害效益計算工具組開發規範

## 1. 核心鐵律：所有公式與機制必須核對拆包資料
修改或新增任何傷害公式、Buff 疊加／互斥規則、增減傷乘區、屬性轉換、克制關係或技能分類前，**必須直接查詢 PC 端拆包表驗證原始 protobuf 欄位，嚴禁憑經驗猜測或自創人工規則**：

- **資料來源**：
  - 主程式 Metadata：`C:\Users\vj\Desktop\LangrisserPc\client\Langrisser_Data\il2cpp_data\Metadata\global-metadata.dat`
  - 最新熱更設定檔：`C:\Users\vj\AppData\LocalLow\Unity\BlackJack_夢幻模擬戰\`（`extract_game_data.py` 會自動抓取最新 bundle）
- **各項機制必查拆包欄位**：
  1. **增減傷乘區**：核對 `ConfigDataBuffInfo` / `ConfigDataEquipmentInfo` 的 `PropertyModifyType`（區分一般增傷、`SkillDmgMul` / `BFSkillDmgMul` 技能增傷、暴擊／暴傷、無視防禦等），避免文字解析重複計入或分錯區。
  2. **Buff 互斥與疊加**：嚴格以 `ConfigDataBuffInfo.SubType`（並遞迴展開 `BuffType_BuffPack (40)`、`BuffType_AddBuff (23)`、`BuffType_AddBuffSuper (38)`）為準，**禁止用人工分類強綁不同 `SubType` 為互斥**（例如古巨拉 `海衛 9911732`、`鋼鐵龍衛 9713244` 與 `巨龍屏障/聖獸讚歌 10111` 屬不同 `SubType`，遊戲中可疊加）。
  3. **屬性替換／附加（防轉攻、魔防轉攻／智等）**：核對 `BuffType_PropertiesExchange (32)` 的 `BuffTypeParam1`（來源屬性）、`BuffTypeParam2`（目標屬性）、`BuffTypeParam3`（比例 `/10000`），以及同 Buff 是否帶有 `Hero2_ATMul / Hero2_MagicMul <= -20000`（有則為替換、不吃目標屬性 % Buff；無則為附加）。
  4. **多選一與變身／狀態替換技**：核對 `SkillType_SkillSelect (34)` 的 `SkillTypeParam4`（子技能 ID 清單）與 `BuffType_SkillChange (71)` 的 `BuffTypeParam1 -> BuffTypeParam2`（前置狀態解鎖關係）。
  5. **技能傷害類型、倍率與段數**：以 `ConfigDataSkillInfo.TypeText`（物理傷害／魔法傷害）、`Power`、`HitCountMax` 為主；非傷害類技能（支援、治療、超絕強化、被動、變身、召喚）不得進入主動攻擊選單。
  6. **破防與逆克制**：通用減防上限 30%（取最高）；`BuffType_Restrain2` 負值（如罪罰烙印 -20%）為獨立逆克制防禦乘區，可與通用破防疊加。
  7. **SP 裝備與 SP 士兵**：核對 `ConfigDataEquipmentInfo` 熱更欄位（`39/40/42/45`）與 `ConfigDataSPSoldierInfo.SecondStageExpandHeroList`。

## 2. 拆包、驗證與建置流程
1. 更新拆包資料：`python extract_game_data.py`（若出現新技能／裝備圖示，補跑 `python extract_icons.py`）。
2. **必跑自動化稽核閘門**：每次修改拆包腳本、公式或機制後，必須執行 `python audit_data.py` 並確認 `[PASS]`。
3. 前端 UI 編輯以 `prototypes/layout_a_workbench.html` 為基準，修改後同步建置：
   - `langrisser_damage_calc.html`
   - `index.html`
   - `langrisser_damage_calc_standalone.html`（內嵌 `langrisser_calc_data.js` 時須將 `</script>` 轉義為 `<\/script>`）
   - 建置後驗證三份 HTML 皆符合 `</script>=2`、`rel_leaks=0`、`missing_ids=[]`。
4. **檔案邊界**：除非使用者明確要求，否則**不要修改 `README.md`**。
