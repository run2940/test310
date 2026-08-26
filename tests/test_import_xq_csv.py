import sqlite3
import tempfile
import unittest
from pathlib import Path

from import_xq_csv import DEFAULT_XQ_PATH, TABLE_NAME, import_xq, normalize_rows, read_csv_bytes


class ImportXqCsvTests(unittest.TestCase):
    def test_default_xq_path_matches_windows_project_layout(self):
        self.assertEqual(DEFAULT_XQ_PATH, Path("XQ/RS加權.csv"))

    def test_normalizes_exact_xq_columns(self):
        # CSV 中有千分位時必須以引號包覆；這裡直接測正規化資料。
        raw = [{
            "序號": "1", "代碼": "2408", "商品": "南亞科", "成交": "51.5",
            "漲幅%": "3.2%", "總量": "12,345", "歐奈爾RS評分(1-99)": "96",
            "距最高收盤跌幅(%)": "-4.5%", "產業": "半導體", "細產業": "DRAM",
            "所有細產業": "記憶體;DRAM",
        }]
        row = normalize_rows(raw, "2026-08-26")[0]
        self.assertEqual(row["code"], "2408")
        self.assertEqual(row["today_volume"], 12345)
        self.assertEqual(row["rs_rating"], 96)
        self.assertEqual(row["drawdown_from_high_pct"], -4.5)
        self.assertEqual(row["all_sub_industries"], "記憶體;DRAM")

    def test_reads_cp950(self):
        data = "代碼,商品\n6488,環球晶\n".encode("cp950")
        row = normalize_rows(read_csv_bytes(data), "2026-08-26")[0]
        self.assertEqual(row["name"], "環球晶")

    def test_import_replaces_whole_day_and_keeps_other_dates(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            output = root / "latest.csv"
            db = root / "history.db"
            first = "代碼,商品,成交\n2408,南亞科,50\n2330,台積電,1000\n".encode("utf-8")
            replacement = "代碼,商品,成交\n2408,南亞科,51\n".encode("utf-8")
            another_day = "代碼,商品,成交\n6488,環球晶,400\n".encode("utf-8")
            import_xq(first, "2026-08-26", output, db)
            import_xq(replacement, "2026-08-26", output, db)
            import_xq(another_day, "2026-08-27", output, db)
            with sqlite3.connect(db) as conn:
                counts = dict(conn.execute(f"SELECT run_date, COUNT(*) FROM {TABLE_NAME} GROUP BY run_date"))
                close = conn.execute(
                    f"SELECT close FROM {TABLE_NAME} WHERE run_date='2026-08-26' AND code='2408'"
                ).fetchone()[0]
            self.assertEqual(counts, {"2026-08-26": 1, "2026-08-27": 1})
            self.assertEqual(close, 51)

    def test_rejects_invalid_rs_rating(self):
        with self.assertRaisesRegex(ValueError, "1～99"):
            normalize_rows([{"代碼": "2408", "商品": "南亞科", "歐奈爾RS評分(1-99)": "100"}], "2026-08-26")


if __name__ == "__main__":
    unittest.main()
