# 格局救應與有效力量

`bazi_pattern.py` 在每個候選格的 `ruling` 中，逐一說明哪些十神確能相輔或救應。結果供用神決策覆核，不是定論，也不含日主強弱與歲運。

## 介面

| 欄位 | 型別 | 含義 |
| --- | --- | --- |
| `effective_helpers` | `list[str]` | 有力且合本格取法的十神，簡體名 |
| `limited_helpers` | `list[str]` | 受限而值得覆核的十神，不可作強證 |
| `helper_audit` | `list[dict]` | 每個星位的依據，包括未取者 |

兩份名單互不重複。同一十神有多個星位時，以最好的一位為準。特殊月令（祿刃、月劫、月比）三欄皆為空。舊結果沒有這些欄位時，`pattern_lines` 仍可輸出。

`helper_audit` 每項含 `god`、`role`、`layer`、`char`、`grade`、`limits`、`uses`。`uses` 列出該星用於相輔還是救應、對應哪一項破格、所對之星，以及該用途的等級與限制。`grade` 為 `effective`、`limited` 或 `open`，`open` 即不取。

```python
ruling["effective_helpers"]  # ["正印"]
ruling["helper_audit"][0]
# {"god": "正印", "role": "hour", "layer": "stem", "char": "癸",
#  "grade": "effective", "limits": [],
#  "uses": [{"kind": "remedy", "break": "damage",
#            "target": {"role": "month", "layer": "stem", "char": "丁"},
#            "grade": "effective", "limits": []}]}
```

## 判斷

| 檢查 | 受限 | 不取 |
| --- | --- | --- |
| 根力 | 根氣有限 `root_limited` | 無根或根弱 `root_weak` |
| 距離 | 年時遙隔 `remote` | |
| 合絆與受制 | 遙受或虛受 `strained` | 被合 `bound`、受制 `checked` |
| 救應真假 | 救先破後 `precedes`、藏而未透 `latent` | 反受所忌克制 `attacked`、藏支逢沖 `seat_clashed` |
| 多用 | 一神兼救兩處 `shared_duty` | |
| 本格取法 | 本格之破未解 `pattern_open` | 食傷格見七殺而用財 `feeds_killings` |

- 只有不帶任何限制的透干之星才算有力。
- 承擔救應的星只按救應表現評級，用於多處時取最差一級。其餘的星按相輔評級，並查與格神的距離。
- 十神逐一比對，不以同五行替代。食神能救之處，傷官不自動算數。
- 僅因天干相合而牽制所忌的星不入名單，仍留在 `ruling["breaks"]`。
- 破格未解時 `effective_helpers` 必為空。

## 對既有判斷的影響

唯一改動既有等級的是 `seat_clashed`。所藏之支逢沖時，藏干救應由受限改為未解，因此部分候選由 `limited` 變為 `open`，取捨可能由 `unresolved` 變為 `blocked`。以 20,000 組隨機合成四柱（固定種子）比對新舊版，26,201 個候選中有 463 個因此收緊，沒有候選放寬，取捨所選之神也沒有改變。這些組合不全是真實曆法可出現的四柱，數字只反映改動方向，不代表準確率。

## 限制

- 距離只區分年時遙隔與其他位置。
- 未透的星只取月支以外的本氣，最多列為受限。
- 受制之星若另有他星制其剋者，仍按受制處理，不推論連鎖解救。
- 所忌之星若同時與救應相合，救應仍可算有力，合而不化。
- 使用名單前應先看 `verdict`。

## English summary

Each ordinary candidate's `ruling` now lists `effective_helpers` and `limited_helpers` by exact ten-god name, with `helper_audit` tracing each star's uses, targets, grade and limits. Only a visible star with no limit on root, distance, binding, control, order or shared duty is effective. Limited helpers are for review and are not strong evidence. Unrooted or broken stars appear only in the audit. An unrelieved pattern never has effective helpers. The one stricter grade is hidden relief in a clashed branch, which no longer counts.

## 驗證

```sh
.venv/bin/python -m pytest -q test_pattern.py test_pattern_priority.py test_relief.py
```

測試只用合成四柱。
