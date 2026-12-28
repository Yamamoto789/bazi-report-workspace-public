## 離線城市索引

城市名稱、別名、行政區、經度和時區取自 [GeoNames](https://www.geonames.org/)，依 [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) 授權使用。資料按原樣提供，未涵蓋所有城市及舊地名。城市經度只供近似換算。

公開快照包含 34,318 個地點。已篩選欄位、合併行政區、四捨五入經度、整理及補充中英文別名，並以 OpenCC 產生繁簡搜尋字詞。新疆地點分列兩種鐘面時間供確認。資料依人口排序，搜尋優先完整匹配，再比對前綴與部分字詞，最多列 20 筆。

開發者如需更新，可從 [GeoNames 資料庫](https://download.geonames.org/export/dump/) 下載 cities15000.zip 和 admin1CodesASCII.txt 到 tmp/geo，執行 `python build_cities.py tmp/geo` 並重建 Demo。上游資料每日變動。現有版本輸入檔 SHA-256 如下。

- cities15000.zip `6c43e3d549b3a91ade2b244a915c6c5d8bd86dff05a5479811ec40e480b7544e`
- admin1CodesASCII.txt `f8f097f17c62ce2d751a235be3cae5ca5d099c5794d8eab3afb0385f08f05813`
