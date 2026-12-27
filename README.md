# 八字報告工作台 · Bazi Report Workspace

用本機 Streamlit 工作台排四柱、檢視大運和流年，並編輯中英文報告。完成審閱後可匯出 PDF、HTML 或純文字。介面與報告語言可分別選擇。

## 在本機啟動

建議使用 Python 3.13。以下指令適用於 macOS 和 Linux，請在專案根目錄執行。

```sh
python3.13 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m streamlit run app.py --server.address 127.0.0.1
```

在瀏覽器開啟 [本機工作台](http://127.0.0.1:8501)。Windows 可在安裝 Python 3.11 或以上版本後執行 `run.bat`。

## 第一次使用

1. 以「範例」作為姓名，使用預設的示範日期，選擇出生時區。出生時間不詳時可勾選時辰未知。
2. 查看排盤結果，選擇報告語言和對象後生成草稿。內部版保留規則編號，客戶版使用較平實的措辭。
3. 編輯並審批報告，下載需要的格式。請把下載的報告放在版本控制目錄之外。

排盤及基本報告由本機程式產生，不需要 API 金鑰。公開版不附古籍、書籍轉錄、命例或客戶資料。沒有本機文獻時，歷史語境區塊會顯示缺少來源，報告也不會附上古籍引文。

若選用 AI 文字輔助，請先查看 `.env.example` 和 `llm_provider.py`。使用此功能會將草稿內容送至設定的服務商，請先移除識別資料並確認已取得授權。切勿提交金鑰、個案或產出的報告。

此工具用於傳統文化研究與報告編輯。命理解讀不具科學預測效力。

## 測試

```sh
python -m pytest -q
```

測試涵蓋節氣與時區、未知時辰、中英文報告、無文獻模式、介面操作、審批與 PDF 輸出。

## English

Run the commands above in a local Python environment, then choose **English** in the sidebar. Chart calculations and draft generation run locally. The public edition ships without source books or client records. Source excerpts require local texts. Optional AI editing sends draft content to your configured provider.
