# PVP／完整部隊交戰：封存說明

- 封存日：2026-12-29，狀態：暫停。內容是當天工作目錄的快照，含未 commit 的修改。
- 這個資料夾自成一套，不依賴外層專案。外層的 `index.html` 已移除交戰用的分支（`battleRole`、`fitsBattleRole`、`BT_PLACE_RX`、`b.fxOff`、`b.foeMove`），不能直接拿來替換這裡的版本。

## 內容
| 項目 | 位置 |
|---|---|
| 成品頁面（可直接開） | `pvp.html` |
| 畫面與交戰模擬原始碼 | `pvp_template.html`；計算核心由這裡的 `index.html` 抽出 |
| 進度、未解問題 | `docs/battle-status.md`、`docs/handoff.md`、`docs/alloc-test-plan.md` |
| 公式與實測案例 | `docs/battle-formula.md` |
| 訓練場操作手冊 | `docs/training-ground-guide.md` |
| 測試工具、場次資料 | `experiments/` |
| 工作流 skill | `skill_battle-lab/` |
| 當時的專案說明 | `CLAUDE_封存當時.md` |

錄影不在這裡，仍在 `文件\夢戰錄影`。

## 續做
1. 先讀 `docs/handoff.md` 與 `docs/battle-status.md`。
2. 在這個資料夾內執行：`python build_pvp.py` 產生頁面，`python experiments/dmgcheck/reg.py` 跑回歸。
3. 要用 skill 時，把 `skill_battle-lab/` 複製到專案的 `.claude/skills/battle-lab/`。
4. 要併回主專案時，先把上述分支加回外層 `index.html`，再接回 `rebuild.py`、`audit_data.py`、`extract_game_data.py` 的 PVP 步驟（可和這裡的版本比對）。

封存時已驗證：`pvp.html` 與來源同步；回歸結果與封存前逐行相同。
