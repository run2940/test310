import argparse
import csv
import re
import sqlite3
from datetime import date, datetime
from io import StringIO
from pathlib import Path


TABLE_NAME = "xq_daily_candidates"
DEFAULT_XQ_PATH = Path("XQ/RS加權.csv")
ALIASES = {
    "sequence": ("序號",),
    "code": ("代碼", "股票代號", "代號", "商品代號", "證券代號", "code", "symbol"),
    "name": ("商品", "股票名稱", "名稱", "商品名稱", "證券名稱", "name"),
    "close": ("成交", "收盤價", "收盤", "成交價", "close", "price"),
    "change_pct": ("漲幅%", "漲幅(%)", "漲跌幅%", "漲跌幅(%)", "change_pct"),
    "today_volume": ("總量", "成交量", "今日成交量", "成交張數", "volume"),
    "rs_rating": ("歐奈爾RS評分(1-99)", "RS Rating", "RS評分", "相對強度評分", "rs_rating"),
    "drawdown_from_high_pct": (
        "距最高收盤跌幅(%)",
        "距最高收盤跌幅%",
        "距最高收盤跌幅",
        "distance_from_high_pct",
    ),
    "industry": ("產業", "產業別", "大產業", "industry"),
    "sub_industry": ("細產業", "細部產業", "次產業", "子產業", "sub_industry"),
    "all_sub_industries": ("所有細產業", "all_sub_industries"),
    "run_date": ("日期", "資料日期", "交易日期", "選股日期", "date", "run_date"),
}


def decode_csv(data):
    if isinstance(data, str):
        return data
    for encoding in ("utf-8-sig", "utf-8", "cp950", "big5"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError("無法辨識 CSV 編碼，請由 XQ 另存為 UTF-8 或 Big5/CP950")


def read_csv(path):
    return read_csv_bytes(path.read_bytes())


def read_csv_bytes(data):
    return list(csv.DictReader(StringIO(decode_csv(data))))


def normalized_header(value):
    return re.sub(r"[\s_\-（）()]+", "", str(value)).lower()


def column_map(headers):
    normalized = {normalized_header(header): header for header in headers if header is not None}
    result = {}
    for standard, aliases in ALIASES.items():
        for alias in aliases:
            match = normalized.get(normalized_header(alias))
            if match is not None:
                result[standard] = match
                break
    return result


def parse_code(value):
    matches = re.findall(r"(?<!\d)(\d{4})(?!\d)", str(value or "").strip())
    if not matches:
        raise ValueError(f"無法辨識股票代碼：{value!r}")
    return matches[0]


def parse_number(value, field, integer=False):
    text = str(value or "").strip().replace(",", "").replace("％", "").replace("%", "")
    if not text or text in {"--", "-", "N/A", "nan"}:
        return None
    try:
        number = float(text)
        return int(number) if integer else number
    except ValueError as exc:
        raise ValueError(f"{field} 不是有效數字：{value!r}") from exc


def normalize_rows(rows, import_date):
    if not rows:
        return []
    mapping = column_map(rows[0].keys())
    required = ("code", "name")
    missing = [field for field in required if field not in mapping]
    if missing:
        raise ValueError("CSV 必須包含「代碼」與「商品」欄位")

    output = []
    for index, raw in enumerate(rows, start=1):
        code = parse_code(raw.get(mapping["code"]))
        run_date = str(raw.get(mapping.get("run_date", ""), "")).strip() or import_date
        item = {
            "run_date": run_date,
            "sequence": parse_number(raw.get(mapping.get("sequence", ""), index), "序號", integer=True) or index,
            "code": code,
            "name": str(raw.get(mapping["name"], "")).strip(),
            "close": parse_number(raw.get(mapping.get("close", "")), "成交"),
            "change_pct": parse_number(raw.get(mapping.get("change_pct", "")), "漲幅%"),
            "today_volume": parse_number(raw.get(mapping.get("today_volume", "")), "總量", integer=True),
            "rs_rating": parse_number(raw.get(mapping.get("rs_rating", "")), "歐奈爾RS評分", integer=True),
            "drawdown_from_high_pct": parse_number(
                raw.get(mapping.get("drawdown_from_high_pct", "")), "距最高收盤跌幅(%)"
            ),
            "industry": str(raw.get(mapping.get("industry", ""), "")).strip(),
            "sub_industry": str(raw.get(mapping.get("sub_industry", ""), "")).strip(),
            "all_sub_industries": str(raw.get(mapping.get("all_sub_industries", ""), "")).strip(),
            "tradingview_url": f"https://tw.tradingview.com/chart/?symbol=TWSE%3A{code}",
            "fubon_broker_url": f"https://fubon-ebrokerdj.fbs.com.tw/z/zc/zco/zco_{code}.djhtm",
        }
        if item["rs_rating"] is not None and not 1 <= item["rs_rating"] <= 99:
            raise ValueError(f"{code} 的歐奈爾 RS 評分必須介於 1～99")
        output.append(item)
    return output


def save_latest(rows, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def initialize_database(conn):
    conn.execute(
        f"""CREATE TABLE IF NOT EXISTS {TABLE_NAME} (
            run_date TEXT NOT NULL,
            sequence INTEGER NOT NULL,
            code TEXT NOT NULL,
            name TEXT NOT NULL,
            close REAL,
            change_pct REAL,
            today_volume INTEGER,
            rs_rating INTEGER,
            drawdown_from_high_pct REAL,
            industry TEXT,
            sub_industry TEXT,
            all_sub_industries TEXT,
            tradingview_url TEXT NOT NULL,
            fubon_broker_url TEXT NOT NULL,
            imported_at TEXT NOT NULL,
            PRIMARY KEY (run_date, code)
        )"""
    )
    conn.execute(f"CREATE INDEX IF NOT EXISTS idx_{TABLE_NAME}_date ON {TABLE_NAME}(run_date DESC)")


def save_history(rows, db_path):
    db_path.parent.mkdir(parents=True, exist_ok=True)
    imported_at = datetime.now().isoformat(timespec="seconds")
    columns = list(rows[0])
    dates = sorted({row["run_date"] for row in rows})
    with sqlite3.connect(db_path) as conn:
        initialize_database(conn)
        conn.executemany(f"DELETE FROM {TABLE_NAME} WHERE run_date = ?", [(value,) for value in dates])
        placeholders = ", ".join("?" for _ in columns) + ", ?"
        conn.executemany(
            f"INSERT INTO {TABLE_NAME} ({', '.join(columns)}, imported_at) VALUES ({placeholders})",
            [tuple(row[column] for column in columns) + (imported_at,) for row in rows],
        )


def import_xq(data, import_date, output_path, db_path):
    rows = normalize_rows(read_csv_bytes(data), import_date)
    if not rows:
        raise ValueError("CSV 沒有股票資料")
    save_latest(rows, output_path)
    save_history(rows, db_path)
    return rows


def main():
    parser = argparse.ArgumentParser(description="匯入 XQ 選股 CSV 並保存每日網頁資料")
    parser.add_argument(
        "csv_path",
        nargs="?",
        type=Path,
        default=DEFAULT_XQ_PATH,
        help=f"XQ CSV 路徑（預設：{DEFAULT_XQ_PATH}）",
    )
    parser.add_argument("--date", default=date.today().isoformat(), help="CSV 沒有日期欄時使用的交易日")
    parser.add_argument("--output", type=Path, default=Path("output/latest_candidates.csv"))
    parser.add_argument("--db", type=Path, default=Path("data/stock_selector.db"))
    args = parser.parse_args()

    if not args.csv_path.exists():
        parser.error(f"找不到 XQ CSV：{args.csv_path}")

    rows = import_xq(args.csv_path.read_bytes(), args.date, args.output, args.db)
    print(f"匯入完成：{len(rows)} 筆（{', '.join(sorted({row['run_date'] for row in rows}))}）")
    print(f"最新清單：{args.output}")
    print(f"歷史資料庫：{args.db}")


if __name__ == "__main__":
    main()
