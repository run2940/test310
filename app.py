import sqlite3
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import streamlit as st

from import_xq_csv import DEFAULT_XQ_PATH, TABLE_NAME, import_xq


DB_PATH = Path("data/stock_selector.db")
LATEST_PATH = Path("output/latest_candidates.csv")


def available_dates():
    if not DB_PATH.exists():
        return []
    cutoff = (date.today() - timedelta(days=365)).isoformat()
    with sqlite3.connect(DB_PATH) as conn:
        try:
            rows = conn.execute(
                f"SELECT DISTINCT run_date FROM {TABLE_NAME} WHERE run_date >= ? ORDER BY run_date DESC",
                (cutoff,),
            ).fetchall()
        except sqlite3.OperationalError:
            return []
    return [row[0] for row in rows]


def load_date(run_date):
    with sqlite3.connect(DB_PATH) as conn:
        return pd.read_sql_query(
            f"SELECT * FROM {TABLE_NAME} WHERE run_date = ? ORDER BY sequence, code",
            conn,
            params=(run_date,),
        )


st.set_page_config(page_title="XQ 選股清單", page_icon="📈", layout="wide")
st.title("📈 XQ 選股清單")
st.caption("完全依照 XQ 匯出的結果呈現；本網頁不再套用其他選股條件。")

with st.sidebar:
    st.header("匯入 XQ CSV")
    import_date = st.date_input("交易日期", value=date.today())

    st.code(str(DEFAULT_XQ_PATH))
    if DEFAULT_XQ_PATH.exists():
        st.success("已找到固定路徑檔案")
    else:
        st.warning(r"尚未找到 C:\stock_selector\XQ\RS加權.csv")

    if st.button("匯入固定路徑檔案", type="primary", disabled=not DEFAULT_XQ_PATH.exists()):
        try:
            rows = import_xq(DEFAULT_XQ_PATH.read_bytes(), import_date.isoformat(), LATEST_PATH, DB_PATH)
            st.success(f"已保存 {len(rows)} 檔股票")
            st.rerun()
        except (ValueError, OSError, sqlite3.Error) as exc:
            st.error(str(exc))

    with st.expander("改用手動上傳"):
        uploaded = st.file_uploader("選擇其他 XQ CSV", type=["csv"])
        if st.button("匯入上傳檔案", disabled=uploaded is None):
            try:
                rows = import_xq(uploaded.getvalue(), import_date.isoformat(), LATEST_PATH, DB_PATH)
                st.success(f"已保存 {len(rows)} 檔股票")
                st.rerun()
            except (ValueError, OSError, sqlite3.Error) as exc:
                st.error(str(exc))

dates = available_dates()
if not dates:
    st.info("尚無資料。請從左側上傳 XQ CSV，或先執行 import_xq_csv.py。")
    st.stop()

selected_date = st.sidebar.selectbox("查詢一年內日期", dates)
data = load_date(selected_date)

col1, col2, col3 = st.columns(3)
col1.metric("資料日期", selected_date)
col2.metric("XQ 入選家數", len(data))
col3.metric("平均歐奈爾 RS", f"{data['rs_rating'].mean():.1f}" if data["rs_rating"].notna().any() else "—")

display = data.rename(
    columns={
        "sequence": "序號",
        "code": "代碼",
        "name": "商品",
        "close": "成交",
        "change_pct": "漲幅%",
        "today_volume": "總量",
        "rs_rating": "歐奈爾RS評分(1-99)",
        "drawdown_from_high_pct": "距最高收盤跌幅(%)",
        "industry": "產業",
        "sub_industry": "細產業",
        "all_sub_industries": "所有細產業",
        "tradingview_url": "技術線圖",
        "fubon_broker_url": "富邦分點",
    }
)
columns = [
    "序號", "代碼", "商品", "成交", "漲幅%", "總量", "歐奈爾RS評分(1-99)",
    "距最高收盤跌幅(%)", "產業", "細產業", "所有細產業", "技術線圖", "富邦分點",
]

st.subheader("選股結果")
st.caption("點選欄位標題即可排序；資料內容以 XQ 匯出值為準。")
st.dataframe(
    display[columns],
    hide_index=True,
    use_container_width=True,
    column_config={
        "代碼": st.column_config.TextColumn("代碼"),
        "成交": st.column_config.NumberColumn("成交", format="%.2f"),
        "漲幅%": st.column_config.NumberColumn("漲幅%", format="%.2f%%"),
        "總量": st.column_config.NumberColumn("總量", format="%d"),
        "歐奈爾RS評分(1-99)": st.column_config.NumberColumn("歐奈爾RS評分(1-99)", format="%d"),
        "距最高收盤跌幅(%)": st.column_config.NumberColumn("距最高收盤跌幅(%)", format="%.2f%%"),
        "技術線圖": st.column_config.LinkColumn("技術線圖", display_text="TradingView"),
        "富邦分點": st.column_config.LinkColumn("富邦分點", display_text="前15大分點"),
    },
)

csv_data = display[columns].to_csv(index=False, encoding="utf-8-sig")
st.download_button(
    "下載目前日期整理結果",
    data=csv_data,
    file_name=f"xq_candidates_{selected_date}.csv",
    mime="text/csv",
)
