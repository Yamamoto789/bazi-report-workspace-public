# 用神盲驗

用獨立標註檢查引擎的用神判定。輸入只限合成四柱，不收出生日期、姓名、聯絡方式或自由文字。全程離線，不寫入檔案，結果印到標準輸出。

## 專業覆核流程

1. 在工作台側欄開啟「用神独立验证」，下載[繁體中文離線表](yongshen-review.html)。兩位覆核者使用各自的空白副本，各選一個不同的匿名編號。36 例與先前的 12 例和 24 例均不重複，涵蓋十日干、十二節月與十二時支。這些四柱不提供分日司令，請勿自行假定具體出生時刻。
2. 各自在本機開啟 HTML，獨立填寫首選、可選的次選與理由。證據不足時可明確暫緩。未填欄位不計分。關閉前匯出 JSON，表單不會自動保存。若要存檔請放在版本控制以外的位置。
3. 標註完成後，在側欄一次選取兩份 JSON。先看缺漏和衝突，再看首選相符數與棄判數，下載逐例報告。工具不會將覆核資料送往 AI 提供者或寫入客戶報告。
4. 保留原始獨立標註。遇到不同首選或一方暫緩，另行覆核前提，不能把其中一份直接改成引擎答案。若依這批結果修改規則，須另留新樣本作後續驗證。

## 命令列流程

1. 產生空白盲表。這一步只抄四柱，不執行引擎，也不帶入來源檔的既有標註。

   ```sh
   mkdir -p tmp
   .venv/bin/python validate_cases.py --yongshen-form > tmp/sheet-a.json
   ```

   預設使用 `docs/validation-form.json` 的 24 組四柱，已有模型答案，只供開發比對。要換案例，在選項後加上檔案路徑，格式為 `[{"pillars": "甲寅 丁卯 甲辰 乙亥"}]`。

2. 兩位覆核者各填一份。填完前不看引擎結果，也不看對方的表。

3. 比對。一份或兩份都可以。

   ```sh
   .venv/bin/python validate_cases.py --yongshen tmp/sheet-a.json
   .venv/bin/python validate_cases.py --yongshen tmp/sheet-a.json tmp/sheet-b.json
   ```

## 盲表格式

下例只示範格式，不是該四柱的答案。

```json
{
  "schema": "yongshen-blind-v1",
  "reviewer": {"id": "model-a", "kind": "model"},
  "cases": [
    {"pillars": "甲寅 丁卯 甲辰 乙亥", "decision": "select", "primary": "fire", "alternatives": ["earth"], "reasons": ["climate"]},
    {"pillars": "庚申 辛酉 丁酉 庚申", "decision": "defer", "primary": null, "alternatives": [], "reasons": ["conflict"]}
  ]
}
```

| `kind` | 意思 | `id` 格式 |
| --- | --- | --- |
| `professional_self_reported` | 自報為專業人士，未經查證 | `pro-01`，只用編號 |
| `model` | 語言模型 | `model-` 加小寫英數、點或連字號 |
| `rule` | 規則程式 | `rule-` 加小寫英數、點或連字號 |

| `decision` | 意思 | 其他欄位 |
| --- | --- | --- |
| `select` | 選出首選 | `primary` 必填，`alternatives` 可列次選 |
| `defer` | 看過後明確暫緩 | `primary` 為 `null`，`alternatives` 為空 |
| `null` | 尚未標註 | 其餘保持空白 |

五行只用 `wood`、`fire`、`earth`、`metal`、`water`。`reasons` 可留空，只收這些代碼：

- `strength` 旺衰
- `climate` 調候
- `pattern` 格局
- `mediation` 通關
- `exceptional` 從化專旺等特殊格局
- `conflict` 各法衝突
- `insufficient` 依據不足

多出的欄位、重複的 JSON 欄位、重複四柱、全空的表，以及兩份表使用同一個 `id`，都會直接報錯。

## 比對規則

- 兩份表按四柱對齊，順序不影響結果。
- 兩人都選同一首選，或都暫緩，才算共同判定。其餘列為缺標註或衝突，不執行引擎，也不計分。
- 共同次選只取兩人都列出的五行。
- 只給一份時，以該份已標註的列為準，`reference` 會標為 `single_reviewer`，不能當成共識。

| `outcome` | 意思 |
| --- | --- |
| `primary_match` | 首選相同 |
| `alternative_match` | 首選不同，但一方的首選在另一方的次選內 |
| `different` | 首選不同，次選也對不上 |
| `engine_abstained` | 標註有首選，引擎的 `primary` 為 `null` |
| `both_deferred` | 雙方都暫緩 |
| `engine_decided_on_deferred` | 標註暫緩，引擎仍給首選 |

## 看報告

- `coverage`：案例總數、標註齊全、缺標註、已比對與兩種衝突的數量。
- `summary`：`primary_matched` 是首選相符數，`matched_with_alternatives` 再加上次選相符數。兩者的分母用 `reference_selected`。只看引擎有作答的部分時，分母用 `engine_answered_selected`。
- `by_engine_tier`：依引擎的 `supported`、`provisional`、`contested`、`withheld` 分開計數。
- `source_kind`：來源類別。兩份來源不同時標為 `mixed:`，不要併入純人工結果。
- `attention`：需要查看的案例，包括缺標註、衝突、次選相符、不同與引擎棄判。每列保留雙方標註，已比對的另附引擎判定與理由。
- `matched`：首選相同或雙方都暫緩的案例。

逐例比對檔內的 `engine.reassessment` 記錄旺衰複判，`engine.helper_check` 記錄格局輔助的可用程度，`engine.thermal` 記錄極端調候的生源與制約。未觸發時可能為空。

## 限制

- `credentials_verified` 與 `independence_verified` 固定為 `false`。程式只能擋下相同的 `id`，無法查證資歷，也無法發現同一人換代號。
- `identical_labels` 為 `true` 表示兩份標註完全相同，應確認是否抄用。
- 模型與規則的標註只能用來找差異，不代表專業認可。
- 相符數只說明這批合成案例上的一致程度，不代表命理判斷正確。

原有用法不變：不帶參數會印出舊盲表，`validate_cases.py labels.json` 仍比對舊格式。


## 覆核流通與病藥

0.8.0 的比較結果在每例 `engine.remedy` 保留失衡位置、實際路徑、反向助勢及分格救應。先完成盲判，再檢視這些欄位。可分別記錄對旺衰、壓力來源、救應位置、可達性及最終取捨的異議。表格的首選相符數只評比較結果，沒有逐項驗證推理。判讀方法及合成案例見[病藥取用](remedy.md)。

## 0.9.0 分層分歧定位

盲表沿用原有 36 組合成四柱。選定首選或暫緩後，展開「分層覆核」填入可獨立判斷的項目。原本的 v1 JSON 仍可匯入。每例可選填 `layers` 物件，僅接受 [review_layers.py](../review_layers.py) 的封閉選項。

| 欄位 | 比較內容 |
|---|---|
| strength | 旺衰，包含待核 |
| pattern | 選定普通格、祿刃專項、受阻、未定或外格 |
| climate | 調候首干，無從判別可選待核 |
| transformation | 至少一組符合化成條件，或沒有、待核 |
| pressure | 主要失衡類別、並重、無或待核 |
| actor | 具體制化位置，日干不兼作自己的救應 |
| reach | 該路徑有力、受限、受阻、缺位、不適用或待核 |
| bridge | 原局兩強通關的等級 |
| school | 優先取法，扶抑、格局、調候、病藥或暫緩定法 |

每層分開取共識。兩人同選一個用神時，過程仍可能不同。即使首選有分歧，已取得共識的其他層仍可比較。有人漏填時該層記為 `incomplete`，意見不一記為 `reviewer_conflict`，兩人皆未填則跳過。查看 `layer_summary` 的可比數，再到逐例的 `layers` 查看原標註、引擎判斷及比對狀態。`differences` 列出已有一致標註但引擎結果不同的層。這只能定位分歧，不能直接判定是程式、門檻或流派造成的錯誤。

[專業評測與校準](calibration.md)使用另外 48 例估計相符率，原有 36 例留作驗證。優先取法與首選五行分開計分。

## 糾錯紀錄與重跑

兩份盲表匯入後，開啟「纠错纪录与重跑」可登記差異原因、人工確認，並在引擎更新後重跑，查看已修復、未解及回歸項目。操作步驟、命令列與檔案格式見[糾錯閉環](expert-ledger.md)。原有盲表與比對報告格式不變，沒有 `layers` 的舊盲表也可建立紀錄。

目前沒有經核實的專業覆核結果。合成標籤只用於測試匯入、缺漏、共識及分歧處理，不列入專業評分。
