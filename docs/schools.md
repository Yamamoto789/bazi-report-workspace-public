# 多流派獨立推理

[`bazi_schools.py`](../bazi_schools.py) 讓扶抑、格局、調候、病藥讀同一張原局，各自提出方向、禁忌、反證和成立條件，最後才比較。它不投票，也不改寫[用神決策](yongshen-decision.md)。

```python
from bazi_schools import analyze_schools
result = analyze_schools(chart, core)  # core 可省略
```

傳入 `core` 可省去重算，兩種呼叫的結果相同。函式只讀 `structure`、`strength`、`pattern`、`climate`、`exceptional`、`flow`，不讀 `yongshen` 與 `roles`。`core` 缺少階段或四柱與 `chart` 不符時拋出 `ValueError`。輸入不會被修改，輸出可直接轉成 JSON，只用標準庫與專案既有模組。

## 回傳介面

| 欄位 | 內容 |
| --- | --- |
| `methods` | 固定四項，次序為 `balance`、`pattern`、`climate`、`remedy` |
| `status` | `agreement`、`partial`、`divergent`、`insufficient` |
| `common` | 所有提出方向的方法都取，且沒有任何一法列忌的五行 |
| `summary` | 繁體中文一句話 |
| `conflicts` | 兩兩衝突，含 `left`、`right`、`reason` |

每個方法含 `id`、`name`、`status`、`candidates`、`avoid`、`summary`、`evidence`、`counter`、`conditions`。五行代碼依木火土金水排列，次序不代表優先。

增加的欄位如下。

| 欄位 | 內容 |
| --- | --- |
| `methods[].reason` | 狀態原因代碼，供程式分支 |
| `methods[].basis` | 取向理由短語，未提出方向時為空字串 |
| `methods[].considered` | 查過但未採用的五行。不可顯示為候選 |
| `conflicts[].kind` | `opposed` 為一方所取正是另一方所忌，`disjoint` 為沒有共同方向 |
| `overlaps` | 兩兩交集，含 `left`、`right`、`elements` |
| `compared` | 實際參與比較的方法 |

`candidate` 才有 `candidates`，也只有它會列 `avoid`。`withheld` 表示證據不足或有阻礙，原因見 `counter`。`neutral` 表示該法已查核，但沒有方向可指定。

## 四法各問什麼

| 方法 | 問題與取向 | 主要暫緩條件 |
| --- | --- | --- |
| 扶抑 | 日主強弱偏在哪一側。身強比劫重取食傷、官殺，印重取財。身弱官殺或食傷重取印，財重取比劫。並重時保留整側 | 旺衰待核、唯一根逢沖、外格未排除 |
| 格局 | 月令之格由誰相輔。只取原局有可用位置的相神，按格列忌。祿刃月另查透干，不看日主強弱 | 格未定、破未解、相神缺位或受損、流派兩說 |
| 調候 | 月令與地支偏寒熱燥濕時取火或水。只缺調候表所列天干，不構成取用理由 | 節氣分段未明、寒熱與燥濕所需相反、與月令表相反、所需五行受制或無源 |
| 病藥 | 哪一行集中成病，由剋它的一行為藥。不看日主強弱。病為七處中至少四處，或含月支本氣的三處 | 病處並列、藥缺位或無力、外格候選 |

病藥的禁忌為病本身和生病的一行。這裡只處理五行集中，與[既有病藥模組](remedy.md)按日主強弱選擇制化的做法不同，兩者結果可以不同。傳統命名不含醫療意思。

調候表達需求，因此原局未見所需五行時仍可列候選，並在 `counter` 說明尚無作用。格局與病藥依靠實際相輔或制約，未見可用位置時暫緩。

## 如何比較

1. 只比較 `candidate`。不足兩法即為 `insufficient`。
2. 有共同五行且沒有衝突為 `agreement`。它只涵蓋 `compared` 所列方法，可能只有兩法。
3. 任何兩法有交集，但仍有衝突或沒有全體共同方向，為 `partial`。此時 `common` 可以是空陣列，交集見 `overlaps`。
4. 沒有任何兩法相交為 `divergent`。

一致不等於準確，也不能授權補益。不得以 `common` 覆蓋原引擎的首選。

## 限制

- 時辰未知、多個候選盤、出生時刻為約數、真太陽時接近時辰或換日邊界時，四法全部暫緩。
- 外格待核時，扶抑暫緩，其餘保留為有條件方向。外格候選成立時，格局與病藥也暫緩，調候仍列出但附反證。
- 乙日酉月與癸日辰月在節氣分段未明時，只有調候暫緩。
- 四法共用位置、根氣、旺衰計數和取格證據。上游判斷有誤，相關方法也會受影響，所以一致不能視為四份獨立驗證。
- 五行代碼分不出正官與七殺、食神與傷官，同一行內的差別只寫在說明文字中。
- 只看原局，不涉大運流年。門檻是專案規則，並非古籍定論，未經專家校準。

```sh
.venv/bin/python -m pytest -q test_bazi_schools.py
```
