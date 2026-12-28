# 八字報告工作台 · Bazi Report Workspace

供顧問在本機排盤、討論問題、編輯中英文報告與審核交付。排盤和本機初讀不需要 API 金鑰。介面和報告語言可分別選擇。

## 線上 Demo · v0.9.0

[開啟八字研判室](https://bazi-workspace-lab.circlet-skyline-8f.chatgpt.site) · 任何有連結的人都能直接試用。可自行排盤，也可直接切換合成範例。

在「自行排盤」輸入公曆出生日期（1900 年起）與出生地當時的鐘面時間，確認出生地時區和性別，按「開始排盤」。時區預設依裝置推測，若出生地不同請調整。預設於午夜換日，進階設定可選子初換日，或輸入經度以近似真太陽時排日柱和時柱。遇到時鐘回撥的重複時刻，請選擇第一次或第二次。

首次自行排盤會從本站載入約 12 MB 的引擎與時區資料。使用支援 WebAssembly 的新版瀏覽器即可在裝置上執行同一套 Python 規則。出生資料與結果不傳回伺服器，也不寫入網址或瀏覽器儲存空間。按「清除並回到範例」或切換範例可清空表單和個人命盤。

排盤後預選當前大運與流年（以 UTC+8 的日期為準）。尚未起運或超出八步大運時，頁面會提示並顯示首步或末步。點大運可查看整步，再點流年查看當期的用神取捨。下方可切換病藥取用、流通變化及干支合化。試看「庚申 癸未 辛亥 己丑」的丙戌大運，再選 2002 壬午年。當期火生土的路徑轉為有力，繼續助長偏重的印，火的原局首選因此在當期暫緩。

另有 5 組預先計算的合成命盤、40 步大運和 440 個流年分段，查看範例無需下載排盤引擎。網頁不提供客戶報告、金鑰設定或 AI 編修。完整工作台請在本機啟動。

## 在本機啟動

使用 Python 3.11 以上，建議 3.13。在 macOS 或 Linux 的專案根目錄執行以下指令。

```sh
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m streamlit run app.py --server.address 127.0.0.1
```

在瀏覽器開啟 [本機工作台](http://127.0.0.1:8501)。Windows 安裝 Python 和 py 啟動器後可執行 `run.bat`。`run.bat -Check` 只準備和檢查環境。此工作台預設只監聽本機，未提供多使用者登入或權限隔離。

### 在本機重建互動 Demo

安裝上述依賴及 Node.js 18 以上版本，啟用 Python 虛擬環境後執行以下指令。檢查會比對合成案例在 WebAssembly 與本機 Python 的完整輸出。瀏覽器需在 HTTP 或 HTTPS 下啟用背景排盤，請開啟 [本機示範頁](http://127.0.0.1:8000)，只提供建置目錄。

```sh
npm ci --prefix demo --ignore-scripts
python build_demo.py
node demo/check.mjs
node demo/check-engine.mjs
python -m http.server 8000 --bind 127.0.0.1 --directory tmp/bazi-demo/dist
```

## 第一次諮詢

1. 輸入「範例」或化名，使用示範日期。依出生地選時區，地名欄只供顯示，不會自動決定時區。
2. 選工作方式、當前大運或五行分布。命盤頁會顯示簡短初讀，產生報告時亦會帶入總覽。自行輸入的問題會保留原文，供顧問作答。此欄會進入客戶版，私人資料請使用內部備註欄。
3. 預設產生客戶版。需要查看規則編號、備註或文獻時選內部版。三版本功能會同時產生客戶版、內部限制版和內部歷史語境版。
4. 編輯、核對內容並審批後才可下載。檔名以 CLIENT 和 INTERNAL 區分對象，可能含姓名。請將報告保存於版本控制目錄之外。PDF 會嵌入 [Noto Sans SC](fonts/README.md) 字型，遇到不支援的字元可使用 HTML 或 TXT。
5. 處理下一位請點「新客戶」。直接修改姓名會清空備註和問題，但保留出生欄位。變更資料、版本設定或本文會使審批失效。可按姓名或問題搜尋版本，恢復時會一併還原當時的個案資料，需重新審批。

**版本只在本次會話中保留。** 新建客戶不會刪除歷史版本，重新整理或關閉頁面可能遺失。會話內仍可查看其他個案的內部資料，請勿將工作台交給客戶操作。

## 排盤與資料限制

- 年月柱依節氣瞬間換算至固定 UTC+8。日柱和時柱預設採出生地當地鐘面時間，子正（00:00）換日。可改為子初（23:00）換日。夏令時重複時刻需選第一次或第二次，跳過的時刻不能排盤。
- 在「排盤設定」輸入出生地經度可啟用近似真太陽時，東經為正，西經為負，留空沿用鐘面時間。程式依時區換算 UTC，再用 [NOAA 均時差近似公式](https://www.gml.noaa.gov/grad/solcalc/solareqns.PDF) 換算日柱和時柱。地名不會自動查詢經度。已包含夏令時偏移，無須手動調整。修正後落在時辰或日界前後兩分鐘會提示核實，此提示範圍不是精度保證。時辰未知時停用修正。
- 時辰未知時省略時柱，以正午示範並標出起運範圍。若當天有多種候選命盤，須先核對候選時段並確認估算限制。虛歲按立春年計，報告以產生當天的 UTC+8 日期判斷當前大運。
- 公開版不附客戶資料、書籍、轉錄或舊報告。未找到匹配的原文就標明內置規則或缺少來源。規則強度不代表科學機率，解讀僅供文化研究與個人反思。

## 用神決策和獨立覆核

命盤頁會列出首選、次選或保留原因。可展開[五行流通](docs/flow.md)與[病藥取用](docs/remedy.md)，逐步查看失衡來自哪裡、哪個干支能制化、哪一段受阻。條件性首選僅供覆核，不會觸發自動補益。另見[用神決策基礎](docs/yongshen-decision.md)與[逐星救應](docs/relief.md)。

在側欄開啟「用神独立验证」，下載[36 例離線盲表](docs/yongshen-review.html)。填好後匯入一至兩份 JSON。除首選、次選與暫緩外，還可逐層比較旺衰、格局、調候首干、合化、主要失衡、制化位置、制化效力和通關。兩人答案不同或缺標時，該層不計分。表內只有合成四柱，與客戶命盤及報告分開。另見[人工覆核流程](docs/validation.md)。執行 `python audit_yongshen.py` 可重跑合成輸入覆蓋率及模型比對。

## 八字核心引擎的判斷口徑

在命盤頁展開「旺衰、格局与用神 · 核对依据」，可逐項查看生扶與克泄耗、格局候選及其反證、各種取用方向與分歧。內部版總覽沿用同一份分析，客戶版只保留簡判及必要的覆核提醒。上述分析都能離線執行。

- 分日司令採《三命通會》卷二的一套分日表，按交節後實際經過的時間切換。月支本氣與司令分開顯示，保留同一時辰內切換司令的情況。
- 旺衰將月支與其餘六處分開。逐干核對根氣、透出、距離、沖合與受制，顯示哪些生扶或克泄耗有力。
- 格局保留月令本氣和透出的其他藏干，列出成格條件、反證與可能的救應。多格並存時比較成破、司令和透干。證據足夠才提出首選，否則保留分歧。
- 建祿、月劫、陽刃與月比另查透干及根氣。從格、專旺與化氣若仍須確認，先暫停一般取用。
- [干支合化](docs/transform.md)依位置、月令、司令、通根、爭合與沖解逐項裁決，區分合絆、合而未化、條件齊備及未決。保留原四柱。
- [歲運動態取用](docs/periods.md)按大運與流年重新檢查根氣、合沖、相生鏈和失衡制化。在命盤頁點選大運或流年即可檢視，未選時顯示當期。內部報告使用生成日期，選擇其他年份不會改變原局用神。
- 用神比對扶抑、格局輔助、寒暖燥濕與通關。十日干與十二月支各有調候查核順序。各項相容才列為候選，分案說明用、喜、忌、仇、閒。

時辰未知或近似真太陽時落入邊界提示範圍時，暫緩旺衰、格局與用神結論。詳細門檻、合成範例與限制見[核心規則說明](docs/bazi-core.md)及[特殊格局、調候與離線案例驗證](docs/bazi-p1.md)。目前已做合成案例與模型盲判比對，仍缺獨立人工標註。

大運按 UTC+8 日期交接，流年按立春劃分。同一流年可能橫跨兩步大運，各自列出涵蓋的時段。交節日可在前後兩個流月看到，各自標記生效時段，顯示到分鐘。尚未列出起運前的小運。

## 選用 AI 編修

如有需要，依 [.env.example](.env.example) 設定 OpenAI 相容服務。遠端服務需 HTTPS，本機回環位址可使用 HTTP。使用前請檢查服務商、模型、外送預覽與補充指示，確認有權傳送後再勾選並執行。

AI 只處理第 2 至 8 節的敘述和補充指示。程式不直接附上個案表單和內部備註，但無法辨識所有手寫個資。翻譯時其餘章節用原盤與原報告日期在本機重建，這些章節的手改內容請回原稿查看。程式檢查部分數字、干支和規則編號，無法驗證整段文字的意思，套用後仍須人工覆核。請勿提交任何金鑰、命例或產出的報告。

## 開發與測試

```sh
python -m pip install -r requirements-dev.txt
python -m pytest -q
python benchmark_engine.py
python audit_yongshen.py
python audit_periods.py
```

`audit_yongshen.py` 重跑 480 張合成命盤及既有模型對照。`audit_periods.py` 用 90 張合成命盤檢查 2,160 個歲運組合，確認分析不會改寫原局。以上為規則回歸，36 例專業人工盲驗仍需獨立標註。

測試使用合成資料、臨時文獻與模擬的 AI 回應。排盤在 [bazi_engine.py](bazi_engine.py)，原局分析入口在 [bazi_core.py](bazi_core.py)，報告規則在 [rule_engine.py](rule_engine.py)，範本與版本分別在 [report_builder.py](report_builder.py) 和 [report_workflow.py](report_workflow.py)。另見[知命產品研究與後續驗證建議](docs/zhiming-product-review.md)。

## English

Run the setup commands above in a local Python environment, then choose **English** in the sidebar. Select a question for a local reading or type a question for the practitioner. Client reports exclude private notes by default. Review the report and approve it before exporting. Session history is temporary and visible across client changes. Optional AI editing sends the previewed narrative and instructions to your configured provider. Check for sensitive data first.
