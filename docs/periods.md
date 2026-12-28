# 歲運動態取用 · 0.9.1

## 在工作台查看

在命盤頁選大運，可看整步大運的假設。點流年再看該年。流月與流日可查曆法資料，尚未納入動態取用。未選大運時看 UTC+8 當日。內部報告固定按生成日期查當期，客戶版不顯示內部推理。

```python
import datetime as dt
from bazi_core import analyze_core
from bazi_engine import calculate_bazi
from bazi_period import analyze_period, period_on, period_lines

chart = calculate_bazi(dt.date(1980, 4, 19), dt.time(1, 32), "Asia/Shanghai", "Female")
core = analyze_core(chart)
decade = analyze_period(chart, core, 2)
early = analyze_period(chart, core, 2, 10)
late = analyze_period(chart, core, 3, 0)
print(period_lines(period_on(chart, core, dt.date.fromisoformat(late["start"])), "中文"))
```

索引從 0 開始，流年索引取自選定大運自己的 `liu_nian`。在本例中，甲午年分別落在丁丑運末段與丙子運初段。前段火可列為有條件的制化方向，後段仍有分歧。採 UTC+8 日期，包含首日、不含末日，分段沿用排盤模組立春日與交運日的切點，不提供交節當日逐分鐘取用。

## 綜合結論

工作台、問答、報告與本機示範頁用同一組索引呼叫 [period_assessment](../bazi_conclusion.py)。程式依據既有歲運判斷和[歲運四法](period-schools.md)，逐段輸出綜合結論。原局取用與本期取用分開記錄。

```python
from bazi_conclusion import period_assessment
period, methods, final = period_assessment(chart, core, (2, 10))
print(final["status"], final["summary"])
```

## 既有歲運判斷流程

- 保留出生四柱、原局月令、旺衰、格局和調候。大運及流年各加入一干一支，本氣計入可見位置，其他藏干只參與通根及流通。
- 重新裁決[合化及作用次序](transform.md)。爭合與符合化成條件但原氣方向不同的位置降低流通上限，沖解會解除相應的合絆限制。程序不替換日主，不把化神作為額外一票。
- 檢查歲運加入後的根與沖。只重判新增根位或受新沖影響的根力，保留本氣或藏氣區別。歲運柱可接觸各柱，同層距離一級，斜跨干支兩級。重算二十條生路，在 `changes` 保留等級改變的路徑及實際位置。
- 依原局強弱方向重查當期主要失衡、制化位置與反向助勢。原局已有的兩強通關另驗全鏈。當期不能單憑另見一字就把未解的格局判成已救。格局逐星救應與調候條件仍引用原局。
- 當原方向實際反助過重印勢、原有制化失效、橋接受阻或全部可用位置受牽制時，暫停原方向。新方向須有新接通的有力路徑，並通過扶抑、已定格局輔助、調候及受限相輔等檢查。禄刃專項、制殺、極端調候及多項並重時不新增取法。

| 狀態 | 解讀 |
|---|---|
| retained | 沿用原局首選，保留原有條件 |
| withdrawn | 原方向受阻且沒有唯一替代方向 |
| restored | 原局未定，當期新接通一路 |
| changed | 原方向失效，另有唯一合條件的方向 |
| unresolved | 仍未能區分取法 |
| withheld | 時刻、根力、外格等前提未定，或指定日期超出所列大運 |

所有歲運結果只供當期覆核，不改寫原局、不觸發喜忌分案或補益建議。理論背景可參考[《子平真詮》論十干合而不合](https://www.donglishuzhai.net/chapter/3718.html)與[《滴天髓》歲運](https://zh.wikisource.org/wiki/滴天髓/09)。演算法、優先次序及門檻為專案設定。

## 覆蓋範圍

`python audit_periods.py` 使用 90 張合成命盤，逐一核查第三、第四步大運及所含全部流年分段。2,160 次計算中，既有歲運判斷有 272 次沿用、40 次暫停、3 次新接通、981 次仍未決、864 次暫緩。這批樣本沒有直接改選的案例。該批次中的合化事件可重疊，不能用事件總數當作命盤數或判斷準確率。

其中 1,980 個流年分段有 68 段兩邊都有方向但無交集，全部保留分歧。[固定回歸測試](../test_conclusion.py)保留修正前 85 個互斥分段的索引，其餘 17 段在修正熱濕並見的取法後，只剩四法提出木，均列為條件性候選。
