# 干支合化裁決

`bazi_transform.py` 逐一裁決原局干支的合，並可疊入大運、流年。相合不等於合化，`transformed` 只表示符合本專案的嚴格規則，不表示吉凶，也不改動命盤五行。

## 介面

```python
result = analyze_transform(chart, structure)            # structure 來自 natal_structure(chart)
result = analyze_transform(chart, structure, extra={
    "decade": derive_column("丙申", day_stem),
    "annual": derive_column("丁未", day_stem),
})
transform_lines(result, "中文")                          # 或 "English"
```

結果可直接轉為 JSON，含 `status`、`method`、`reasons`、`columns`、`events`。時柱未知、多盤並存或臨近時刻交界時，`status` 為 `withheld`，`events` 為空。`extra` 只收 `decade`、`annual`，值為 `None` 視同未給，其他鍵或無效干支拋出 `ValueError`。

| 事件欄位 | 含義 |
| --- | --- |
| `kind` | `stem_combination`、`directional_frame`、`trine`、`six_combination`、`half_trine` |
| `positions`、`chars` | 逐一對應的位置與干支，如 `year.stem`、`decade.branch` |
| `element` | 合所指向的五行。未化時只是方向，不可當作已得之氣 |
| `state` | 見下表 |
| `reasons` | 英文代碼，含有利與不利兩類，不全是缺點 |
| `evidence` | 每個代碼的 `positions` 與 `chars`。司令代碼的 `chars` 是司令之干 |
| `scope` | 含大運或流年為 `dynamic`，否則為 `natal` |

三合、三會若有重複的支，全部列入同一事件。半合則逐對列出，同一中支可見於兩個同五行的半合，計數時勿重複。

| `state` | 含義 |
| --- | --- |
| `transformed` | 全部條件通過 |
| `pending` | 只差司令未明，其餘通過 |
| `bound` | 天干合絆，或六合未化 |
| `combined` | 日主參與的合、三合、三會、半合，未化 |
| `contested` | 鄰位爭合，或沖剋者自身也被合住 |
| `released` | 被鄰位沖剋解開 |
| `blocked` | 隔位不接，或讓位於更高次序的會合 |

## 次序

1. 位置：原局須相鄰，三合三會須連成一片。大運、流年與各柱皆相接。
2. 地支次序：三會、三合、六合、半合。共用同一支時，低者讓位。已解開或不成立的高者不佔先。高者未定，低者也未定。
3. 爭合：天干合與六合若有鄰位另爭，雙方皆未定。
4. 解合：天干遇有根鄰干同性相剋（含四沖），地支遇鄰沖。三合三會只在中間一支全被沖時解開，沖及旁支只阻止合化。
5. 沖剋者若另在一個相接的合中，不判解開，記為未定。
6. 合化條件，見下節。

## 合化條件

- 月支本氣即化神，且司令之干不剋化神。司令未明時逐一核對該月可能的司令。
- 月支未遇鄰沖，也未被三合三會牽向他行。
- 合外的干、支本氣皆不剋化神。
- 天干合另須：合干無可用之根（本屬化神者除外）、無隔位重複、無有根鄰干剋制、合外有化神呼應。
- 地支合另須：化神透干，且該干未被合向他行；無任何沖。
- 半合不論化。

## 接入須知

- 疊入歲運會重判全部事件，原局的合可能轉為未定或解開。要看變化，應分別以有無 `extra` 各算一次，按 `kind` 與 `positions` 對照。三合三會可能因歲運增加位置，對照時須留意。
- 月令始終取原局，歲運不代替月令。
- 只有 `transformed` 可視為化成。`pending`、`contested` 應保留待核，不可擇一代入。
- 天干合化與地支合各自裁決，不迭代重算。化成後的新五行不會回頭影響其他事件。

## 限制

- 門檻為本專案工作規則，尚未以真實案例校準，且偏嚴。例如丁壬在寅月，寅中丙火仍算丁火之根，故不判化。
- 根氣沿用 `bazi_forces.py`，歲運支另補為根，但不會削去原局之根。
- 午未合取土。暗合、拱合、半會、刑、害、破不計。
- 與 `bazi_exceptional.py` 的化氣格各自獨立，條件相近但不相同。該處只看日主與格局，結論可能不一致，兩者並見時須覆核。
