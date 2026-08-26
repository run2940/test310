# XQ 選股清單網頁

本專案完全以 **XQ 匯出的選股 CSV** 為資料來源，不再下載全市場 K 線，也不再套用其他選股條件。

## XQ CSV 欄位

程式直接整理並顯示以下欄位：

| 代碼 | 商品 | 成交 | 漲幅% | 總量 | 歐奈爾RS評分(1-99) | 距最高收盤跌幅(%) | 產業 | 細產業 | 所有細產業 |
|---|---|---:|---:|---:|---:|---:|---|---|---|

`序號` 可以有也可以沒有；沒有時程式會依 CSV 順序自動編號。CSV 可以是 UTF-8、Big5 或 CP950。

## 安裝與啟動

請把每天從 XQ 匯出的檔案固定存成：

```text
C:\stock_selector\XQ\RS加權.csv
```

每個交易日可以直接覆蓋這個檔案；資料庫會依照網頁上選擇的交易日期保存歷史，不會因 CSV 被覆蓋而遺失先前資料。

```powershell
cd C:\stock_selector
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

開啟網頁後，在左側：

1. 選擇 CSV 所屬的交易日期。
2. 確認網頁顯示「已找到固定路徑檔案」。
3. 按下「匯入固定路徑檔案」。
4. 從「查詢一年內日期」切換歷史清單。

如果臨時需要匯入其他檔案，也可以展開「改用手動上傳」。

表格欄名都可點選排序，並額外提供 TradingView 技術線圖與富邦前 15 大券商分點連結。

## 命令列匯入

也可以不透過網頁操作。因為預設路徑已經設定好，所以直接執行：

```powershell
python import_xq_csv.py --date 2026-08-26
```

若要臨時指定不同 CSV，仍可把路徑放在第一個參數：

```powershell
python import_xq_csv.py "C:\其他資料夾\其他選股.csv" --date 2026-08-26
```

整理後的最新資料會寫入 `output/latest_candidates.csv`；每日歷史資料會存入
`data/stock_selector.db` 的 `xq_daily_candidates` 資料表。同一天重新匯入時，會以最新整份 CSV 取代當天舊資料，不會產生重複股票。
