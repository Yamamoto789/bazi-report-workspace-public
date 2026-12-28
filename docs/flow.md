# 原局五行流通

`bazi_flow.py` 逐一檢查原局的相生鏈能否由實際干支接續。結果只是證據，不含用神、病藥或歲運，也不表示吉凶。

## 介面

```python
flow = analyze_flow(chart, structure)   # structure 來自 natal_structure(chart)
trace(flow, ["fire", "earth"], fixed={1: "day.stem"})
flow_lines(flow, "中文")                 # 或 "English"
```

`flow` 可直接轉為 JSON，含 `status`、`reasons`、`nodes`、`paths`。時柱未知、多盤並存或臨近時刻交界時，`status` 為 `withheld`，`paths` 為空，`trace` 回傳 `None`。

`paths` 共 20 條，為五行各作起點的 2 至 5 節開放鏈。首尾相接不加分。

| 欄位 | 含義 |
| --- | --- |
| `elements` | 五行順序 |
| `grade` | `effective`、`limited`、`blocked`、`missing`，取全鏈最弱一環 |
| `reasons` | 英文代碼，彙整各節與各段，不全是缺點 |
| `positions` | 每節位置，如 `day.stem`、`hour.branch`，缺位為 `None` |
| `steps` | 每節的 `element`、`position`、`char`、`grade`、`reasons` |
| `links` | 相鄰兩節之間的 `grade`、`reasons` |

支位的 `char` 是所取藏干。同一支可在鏈中以不同藏干出現兩次以上，標為 `same_branch`，最高為受限。

`trace` 只接受 2 至 5 節連續相生。`fixed` 的索引或位置寫法不合時拋出 `ValueError`。指定位置沒有該五行時，回傳缺位鏈，理由為 `fixed_unavailable`。

## 判斷

| 檢查 | 受限 | 中斷 |
| --- | --- | --- |
| 天干根氣 | 無根或根氣微弱 | 無根又受鄰干剋、合絆或坐支剋 |
| 地支藏氣 | 中氣、餘氣，當令司權者除外 | 藏氣所在支遇鄰沖 |
| 地支本氣 | 沖、鄰支六合、蓋頭、三合三會牽向他行 | 鄰沖且為受剋一方 |
| 距離 | 隔一柱，或鄰柱干支斜對 | 更遠 |

- 每節只取一個位置，既承上又生下。各段分開看都通，整條仍可能受限或中斷。
- 多種取位中，先取中斷最少，再取受限最少，然後取距離最近。
- 剋制源若是鏈中前兩節，中間一節已轉剋為生，記 `control_mediated`，不降級。其他在鏈中的制約源記 `constraint_in_chain`，最多降為受限。鏈外的制約照常計算。
- 相合兩支若正好前後相生，如亥寅，記 `combination_in_flow`，不作合絆。
- 日主合剋他干不算損傷。日主受剋最多降為受限。月支遇沖也最多降為受限。

## 限制

- 等級與距離門檻是本專案的工作規則，尚未以真實案例校準。
- 根氣沿用 `bazi_forces.py`。該處遇沖一律視為微弱，此處則區分鄰沖與隔沖。
- 不判合化，也不計半合、半會、刑、害、破、爭合。無沖的兩支相剋也不計。
- 短鏈中斷而長鏈可通並不矛盾，長鏈可能多了通關的一節。取用時應以實際需要的那條鏈查詢。
