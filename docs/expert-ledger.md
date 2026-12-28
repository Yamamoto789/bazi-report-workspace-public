# 專業命例驗證與糾錯閉環

把兩份獨立盲表變成可追溯的糾錯紀錄。引擎更新後重跑，查看哪些差異已修復、未解或回歸。全程在本機執行，不改寫引擎，也不呼叫模型。

目前沒有任何專業覆核結果。測試用的標籤是任意填入的合成資料，不是命理判斷。

## 工作台操作

1. 在側欄開啟「用神独立验证」，下載 36 例盲表。兩位覆核者各用一份，選不同編號，分開填寫後匯出 JSON。
2. 一次匯入兩份 JSON，再開啟「纠错纪录与重跑」，按「用两份盲表建立纠错纪录」。引擎會跑一次，作為初次結果。
3. 查看逐層結果。缺標與雙方分歧列在「已隔離」，不計分，也不能登記糾錯。
4. 在「登记纠错」選差異項目與原因，填登記者編號。登記後的狀態是「待人工確認」。
5. 在「人工确认」填確認者編號，勾選親自核對的聲明後確認原因。
6. 按「导出纠错纪录」存檔。頁面關閉後不保留內容。
7. 更新引擎後重新啟動工作台，匯入紀錄並按「载入纪录」，再按「用目前引擎重跑」。
8. 已登記的項目修復後，再做一次人工確認，然後匯出新檔。

紀錄與客戶資料、報告草稿分開存放，不會進入客戶報告。

## 命令列

```sh
mkdir -p tmp
.venv/bin/python expert_ledger.py new tmp/pro-01.json tmp/pro-02.json -o tmp/ledger-1.json
.venv/bin/python expert_ledger.py report tmp/ledger-1.json
.venv/bin/python expert_ledger.py open tmp/ledger-1.json --pillars "己酉 丁丑 己丑 丙寅" --field strength --reason threshold --by pro-01 -o tmp/ledger-2.json
.venv/bin/python expert_ledger.py confirm tmp/ledger-2.json --id c-001 --stage reason --by pro-02 -o tmp/ledger-3.json
# 更新引擎後
.venv/bin/python expert_ledger.py rerun tmp/ledger-3.json -o tmp/ledger-4.json
.venv/bin/python expert_ledger.py report tmp/ledger-4.json --check
.venv/bin/python expert_ledger.py confirm tmp/ledger-4.json --id c-001 --stage fix --by pro-02 -o tmp/ledger-5.json
```

`open` 只接受目前仍有差異的項目，`fix` 只接受已與共識相符的項目。上例的四柱與欄位請換成 `report` 列出的項目。

不加 `-o` 會印到標準輸出。`-o` 不覆寫既有檔案，每一步都留下舊檔。`report --check` 遇到回歸或無法重跑的項目時，結束碼為 1。

在 Python 內可直接使用 `create`、`rerun`、`open_correction`、`confirm`、`summarize`、`loads` 和 `dumps`。更新紀錄的函式都回傳新物件，不改動傳入的紀錄。

## 狀態

| 狀態 | 意思 |
| --- | --- |
| `regression` 回歸 | 曾與共識相符，目前不同 |
| `not_evaluated` 無法重跑 | 引擎出錯，或沒有給出可用的值 |
| `unresolved` 未解 | 一直與共識不同，包括換成另一個不同的值 |
| `fixed` 已修復 | 曾經不同，目前相符 |
| `waived` 保留差異 | 已由人工確認保留。引擎值再變動時會重新列為差異 |
| `stable` 一直相符 | 每次可用的結果都與共識相符 |

狀態依全部重跑紀錄推算。沒有登記糾錯的項目也會檢查，所以能發現原本相符項目的回歸。「已修復」只表示引擎輸出與共識相符，是否接受修復由人工確認另行記錄。

首選採嚴格比對。只對上次選仍算不同，這點與比對報告的 `alternative_match` 分開計算。引擎沒有首選時記為 `defer`。

## 原因代碼

| 代碼 | 意思 | 預期引擎修改 |
| --- | --- | --- |
| `calculation` | 計算錯誤 | 是 |
| `threshold` | 門檻不當 | 是 |
| `priority` | 取法次序 | 是 |
| `mapping` | 輸出對應錯誤 | 是 |
| `school` | 流派差異 | 否 |
| `label_error` | 標註誤植 | 否 |
| `insufficient` | 資料不足 | 否 |

不收自由文字。原因判斷有誤時，在仍有差異時另登記一筆。舊紀錄保留，以最後一筆已確認的原因為準。

## 紀錄內容

檔案格式為 `expert-ledger-v1`，包含兩份原始盲表、每次重跑的日期與結果，以及糾錯紀錄。每筆糾錯記下修正前的引擎值、共識目標、所屬重跑次序、登記者與人工確認。

每次重跑同時記錄 `engine_version` 和引擎原始碼的指紋，所以沒有改版本號的修改也能分辨。引擎與結果都沒變時不會新增紀錄。

匯入時會從原始盲表重新推算共識，逐項核對紀錄。內容與摘要碼不符、欄位多出或數值矛盾都會拒絕。摘要碼用來發現檔案損壞或意外改動，不是電子簽章，不能防止有意偽造。

## 資料與身分限制

- 只接受專案收錄的 120 組合成四柱，包含 48 例校準組、36 例保留組和原有的 12 與 24 例。[校準盲表](calibration.md)新增的優先取法也能登記糾錯。其他四柱可能屬於真實個案，一律拒絕。原有的比對工具仍接受自訂四柱，請勿輸入客戶資料。
- 人員只用匿名編號。`pro-01` 是自報專業人士，`maint-01` 是專案維護者。模型與規則可以標註或登記，但其編號不能做人工確認。
- 兩份來源都是 `professional_self_reported` 時，`self_reported_professionals` 才為 `true`。其他來源會標示僅供測試。
- 程式無法查證資歷、兩人是否獨立，或確認者是否真人。`credentials_verified` 和 `independence_verified` 固定為 `false`。
- 雙方有分歧時，工具不代為裁決。覆核者重新判讀後，請用新盲表另建紀錄，並保留原檔。
- 依這 36 例修改引擎後，它們就成為回歸樣本。評估準確度須另備未看過的案例。
