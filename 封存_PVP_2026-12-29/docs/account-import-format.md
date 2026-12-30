# 遊戲配置匯入格式（account_export.json）

網頁「附魔與配置數值」頁的「🎒 遊戲配置匯入」接受這個格式的 UTF-8 JSON。資料可以手動填寫，也可以由其他工具產生。匯入後只存在瀏覽器的 localStorage，不會上傳。

> **請勿**在檔案內放入帳號、密碼、登入憑證或其他個人資訊；也不要把含有這類資訊的檔案傳給別人。

## 範例

```json
{
  "format": "langrisser-account",
  "version": 1,
  "exportedAt": "2026-01-01 12:00",
  "heroes": [
    {
      "heroId": 6,
      "star": 6,
      "power": 9500,
      "jobConnId": 66,
      "soldierId": 336,
      "resonanceId": 5,
      "equips": {
        "w": { "id": 282, "enchant": { "AT_pct": 14, "AT_flat": 12, "HP_pct": 3 } },
        "a": { "id": 416, "enchant": { "AT_pct": 5, "DF_pct": 4, "MagicDF_pct": 8 } },
        "h": { "id": 407, "enchant": { "AT_pct": 5, "AT_flat": 7 } },
        "o": { "id": 261, "enchant": { "AT_pct": 10, "crit": 7 } }
      },
      "notMaxed": [],
      "unsupported": 0
    }
  ],
  "covenants": [
    {
      "id": 2,
      "lit": 79,
      "total": 79,
      "dawn": { "AT": 8, "Magic": 7, "DF": 7, "MagicDF": 7 },
      "buff": { "slot": 1, "val": 7 }
    }
  ],
  "inventory": [
    { "id": 282, "level": 50, "star": 6, "resonance": 5, "enchant": { "AT_pct": 14, "AT_flat": 12, "HP_pct": 3 }, "heroId": 6 },
    { "id": 261, "level": 1, "star": 3, "resonance": 0, "enchant": {} }
  ],
  "warnings": []
}
```

## 最外層

| 欄位 | 必填 | 說明 |
|---|---|---|
| `format` | ✅ | 固定為 `"langrisser-account"` |
| `version` | 建議 | 目前為 `1` |
| `heroes` | ✅ | 英雄陣列，可為空 |
| `covenants` | | 神契陣列；省略或空陣列時不變更神契 |
| `inventory` | | 全部裝備，供「個人裝備庫」使用；省略時只列出 `heroes` 穿戴的裝備 |
| `exportedAt` | | 顯示用的資料時間 |
| `warnings` | | 要在匯入視窗顯示的文字陣列 |

## `heroes[]`

| 欄位 | 必填 | 說明 |
|---|---|---|
| `heroId` | ✅ | 英雄 ID；查不到的英雄不會顯示 |
| `star` | 建議 | 星級 1–6，預設 6 |
| `power` | | 戰力，用於清單由高到低排序 |
| `jobConnId` | 建議 | 職業 ID；查不到時改用該英雄的預設最終職業 |
| `soldierId` | | 士兵 ID；查不到時不帶士兵 |
| `resonanceId` | | 4 件附魔共鳴 ID；沒有湊滿填 `0`。2+2 雙紅填 `9001`、雙藍填 `9002` |
| `equips` | ✅ | `w` 武器、`a` 防具、`h` 頭飾、`o` 飾品；沒穿的部位省略 |
| `notMaxed` | | 未滿級裝備的名稱陣列，只用於提醒（工具一律以滿級計算） |
| `unsupported` | | 工具未收錄而沒帶入的裝備件數，只用於提醒 |

### `equips.*.enchant`

數值直接填遊戲畫面上的數字，`14%` 就填 `14`。沒有的詞條省略。

| 欄位 | 說明 |
|---|---|
| `AT_pct`、`Magic_pct`、`DF_pct`、`MagicDF_pct` | 攻擊、智力、防禦、魔防的百分比 |
| `AT_flat`、`Magic_flat`、`DF_flat`、`MagicDF_flat` | 攻擊、智力、防禦、魔防的固定值 |
| `crit` | 暴擊率百分比，只採計飾品，上限 15 |
| `HP_pct`、`HP_flat` | 可填，目前不參與計算 |

物理英雄採計 `AT_*`，魔法英雄採計 `Magic_*`，工具會依職業自動判斷。

## `covenants[]`

| 欄位 | 必填 | 說明 |
|---|---|---|
| `id` | ✅ | 1 菲依雅、2 索爾、3 海姆達爾、4 巴德爾、5 奧丁、6 弗麗嘉、7 提爾、8 洛基、9 維達 |
| `dawn` | ✅ | 該神契「晨曦之祝」外圍屬性的實得值（`AT`、`Magic`、`DF`、`MagicDF`） |
| `buff` | | 晨曦中間詞條：`slot` 為第幾條（1–3）、`val` 為百分比；沒有則填 `null` |
| `lit`、`total` | | 已點亮／全部石板數，只用於提醒 |

晨曦外圍屬性由全部神契共用，工具會把陣列內所有 `dawn` **加總後取代**原本的設定，所以請一次填齊全部神契。

## `inventory[]`

| 欄位 | 必填 | 說明 |
|---|---|---|
| `id` | ✅ | 裝備 ID |
| `level`、`star` | | 等級與星級 |
| `resonance` | | 這件裝備的附魔套裝 ID，沒有填 `0` |
| `enchant` | | 欄位同 `equips.*.enchant` |
| `heroId` | | 穿戴的英雄 ID；沒人穿就省略 |
| `name`、`slot` | | 工具未收錄的裝備才需要，用來顯示名稱與部位 |

## ID 對照

所有 ID 都在 [`langrisser_calc_data.json`](../langrisser_calc_data.json)：

| 要找的 ID | 位置 |
|---|---|
| `heroId` | `heroes[].id`（名稱在 `name`） |
| `jobConnId` | `heroes[].jobs[].conn_id` |
| `soldierId` | `soldiers[].id` |
| `equips.*.id` | `equips[].id`（`slot`：0 武器、1 防具、2 頭飾、3 飾品） |
| `resonanceId` | `resonances[].id` |
| `buff.slot` | `covenants[].center_buffs[].slot` |

## 不在匯入範圍

鑄紋、精通、聖鏡，以及目前配戴哪個神契，請在網頁上自行設定。

網頁只檢查基本格式，不會驗證數值是否正確；匯入後請挑幾位英雄和遊戲畫面核對。
