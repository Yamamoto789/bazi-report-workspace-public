# 歲運多流派重判

[`bazi_period_schools.py`](../bazi_period_schools.py) 把大運、流年當作實際位置加入原局，重新判斷扶抑、格局、調候、病藥，再裁決先後。原局裁決見[流派分歧裁決](arbitration.md)，既有的當期決策見[歲運動態取用](periods.md)，兩者都不改寫。

```python
from bazi_period_schools import analyze_period_schools
result = analyze_period_schools(chart, core, decade_index, annual_index)  # annual_index 可省略
result = analyze_period_schools(chart, core, 2, 1, period=analyze_period(chart, core, 2, 1))
```

索引與 `analyze_period` 相同，由 0 起算，流年取自該步大運自己的 `liu_nian`。`period` 只供重用合化核查，不讀其 `status`、`primary` 或 `remedy`，傳入與否結果相同。索引無效，或 `core`、`period` 與命盤、分段不符時拋出 `ValueError`。輸入不會被修改，輸出可直接轉成 JSON。

## 回傳介面

| 欄位 | 內容 |
| --- | --- |
| `status` | `preferred`、`conditional`、`deferred` |
| `method` | `balance`、`pattern`、`climate`、`remedy`，暫緩時為 `None` |
| `elements` | 英文五行陣列，暫緩時為空。多於一個代表未分先後 |
| `summary` | 繁體中文一句話 |
| `methods` | 固定四項，各含 `id`、`name`、`status`、`candidates`、`summary`、`evidence`、`counter`、`conditions` |
| `changes` | 第一句說明裁決如何變動，其後四句逐法比較原局與本期 |
| `counter`、`conditions` | 裁決的反證與限制、成立及翻案條件 |
| `start`、`end` | 所選分段，含首日，不含末日 |

`methods[].status` 沿用四法原有的 `candidate`、`withheld`、`neutral`，與頂層 `status` 的值不同。

增加的欄位如下。

| 欄位 | 內容 |
| --- | --- |
| `turn` | 裁決變動代碼，見下表 |
| `reason` | 狀態原因代碼 |
| `columns` | 大運與流年干支 |
| `evidence` | 歲運干支的根氣、沖、合化等事實 |
| `natal` | 原局裁決的 `status`、`method`、`elements`、`summary`，以及既有首選 `engine_primary` |
| `conflicts` | 本期兩法衝突與裁定，格式同原局裁決 |
| `methods[].natal`、`change`、`difference` | 該法原局的答案、變動代碼、說明句 |
| `methods[].grade`、`verdict` | 前提是否齊備，以及在裁決中的去留 |
| `methods[].avoid`、`considered`、`basis`、`reason` | 同[四法介面](schools.md) |

`change` 有 `same`、`opened`、`closed`、`shifted`、`restated`。最後一項指方向仍為空，但在 `withheld` 與 `neutral` 之間改變。

| `turn` | 意義 |
| --- | --- |
| `kept` | 方法與五行均同原局 |
| `adjusted` | 方法相同，五行範圍改變而仍有交集 |
| `method_changed` | 改由另一法先行，五行仍有交集 |
| `overturned` | 翻案，五行與原局沒有交集 |
| `opened` | 原局暫緩，本期才有方向 |
| `suspended` | 原局有方向，本期暫緩 |
| `both_open` | 兩者都暫緩 |

## 如何重算

共用證據先更新。

- 歲運干支與每一柱都算相接，原局各柱仍看鄰位。這與既有歲運模組一致。
- 歲運支可作天干之根，本氣為穩，藏氣為有限，逢沖則不可用。原局根逢歲運沖同樣不可用，被歲運合住則最多為有限。
- 天干重新核查受剋與合絆。剋制者因歲運失根，或原局合絆被解開時，受制者可恢復作用。
- 合化沿用[合化規則](transform.md)。只有條件齊備而牽向他行的位置才失去原來作用。
- 沒有加入歲運時，四法和裁決都必須與原局結果相同。測試逐盤核對這一點，所以差異只來自歲運。

| 方法 | 本期重判 |
| --- | --- |
| 扶抑 | 以原局旺衰為底。可用的生扶位置加半處，可用的剋洩耗位置減半處，原局位置因歲運得力或失力也作相應增減。跨過原有門檻才改判，再按本期偏重之處取方向 |
| 格局 | 月令與月令藏干不換。逐一重核原局之破、救應、格神和相輔，並加入歲運帶來的忌神、救應、沖月令和會局。原局未定之格，只有一格因歲運而獨成時才開通。祿刃月用本期所有透干重走專項核查 |
| 調候 | 寒熱仍由原局月令決定，水火處數與燥濕各支加入歲運。所需五行重新核查是否得力、受制或有源 |
| 病藥 | 扣除被歲運牽動的位置，加入可用的歲運位置。新成之病每加一柱，門檻提高一處。藥神重新核查根氣、牽制和能否到病處 |

裁決沿用原局的先後理由和衝突處理，不計票，但依據換成本期的旺衰、急迫程度和前提。

## 翻案與暫緩

- 翻案時，新方向須有可用位置，而且該法除了只限本期的前提外沒有其他缺口，或屬急迫調候。不符即以 `thin_turn` 暫緩。
- `opened` 與 `overturned` 最多為 `conditional`。過了該段即回到原局裁決。
- `preferred` 要求主導方法前提齊備、五行唯一、沒有未解限制，並與原局方向相交。
- 暫緩只限本期，不撤銷原局裁決。

## 防護

- 時辰未知、多個候選盤、時刻為約數、真太陽時接近邊界、距交節十五分鐘以內，四法全部暫緩。兩小時以內列為限制。
- 外格候選成立時裁決暫緩。此時調候仍可能列出 `candidates`，但不採用。外格待核時扶抑暫緩，其餘最多為有條件採用。
- 原局旺衰待核、唯一根逢沖或節氣分段未明，歲運不能代為定案。
- 日主根氣因歲運全失、強弱直接翻轉，或根氣與改判方向相反時，扶抑暫緩。
- 歲運沖月令時保留月令，並列為限制。
- 被交運切開的流年分成兩段，各用自己的大運。交接當日不逐時判斷。

## 假設與限制

- 半處計量、病勢門檻、歲運與各柱相接及翻案條件都是專案規則，不是古籍定論，也未經專家校準。
- 月令藏干透於歲運時，只提示變格之說，不另立新格。
- 歲運只引動原局既有的外格提示，不會自行判定因運成外格。
- 只有大運時代表整步大運。加上流年時，兩柱一併判斷，不分前五年與後五年，也不涉流月、流日。
- 四法共用根氣與旺衰，上游有誤時會一起受影響。結果只供覆核，不授權補益建議。

## 執行與覆蓋

除標準庫外，只匯入專案既有規則模組，不需檔案、網路或模型，因此可在 Pyodide 執行。公開示範的模組清單由 `build_demo.py` 管理。

批量查詢時重用同一份 `core`。960 個分段在開發機每段約 0.44 毫秒，傳入 `period` 約 0.33 毫秒，不含 `analyze_period` 本身的時間。為了加速而另外計算 `period` 並不划算，已有結果時才傳入。以上為本機 CPython 計時，未量測瀏覽器速度。

執行 `python audit_periods.py` 可重跑 90 張合成命盤的第三、第四步大運及其全部流年，共 2,160 段。

| 結果 | 段數 |
| --- | --- |
| 優先、有條件、暫緩 | 20、955、1,185 |
| `kept`、`adjusted`、`method_changed` | 508、51、84 |
| `opened`、`overturned` | 308、24 |
| `suspended`、`both_open` | 413、772 |

這些數字只反映規則覆蓋範圍。評估準確性仍需獨立資料。

### 在工作台重現交運前後的差異

用合成範例「庚申 庚辰 壬戌 辛丑」問「2014 年哪一法優先？」。甲午流年在 2015 年 1 月 8 日交運，前段走丁丑大運，後段走丙子大運。前段有條件採病藥，後段有條件採扶抑。兩段都指向火，但支持理由和限制不同。另問「回到原局四法」可取消沿用流年。

```sh
.venv/bin/python -m pytest -q test_bazi_period_schools.py
```
