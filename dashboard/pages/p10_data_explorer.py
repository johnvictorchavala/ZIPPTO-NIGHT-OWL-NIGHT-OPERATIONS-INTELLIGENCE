"""Page 10: Interactive Data Explorer with PII Masking, Search, Sort & Pagination."""

from __future__ import annotations

import math
import streamlit as st

from dashboard.components.widgets import note_panel, section_heading
from src.metrics import GlobalFilter, get_masked_orders_page


def render(bundle: dict, gf: GlobalFilter, t: dict[str, str]) -> None:
    section_heading("Interactive Order Explorer (PII-Masked Cleaned Records)")
    note_panel(
        "Privacy & Governance Guard",
        "Customer and rider identifiers are masked (e.g., <code>C0****33</code>, <code>RBEN***</code>). Filter, search, sort, select columns, and export sanitized slices.",
        tone="accent",
    )

    c1, c2, c3, c4 = st.columns([2.2, 1.3, 1, 1])
    with c1:
        search = st.text_input("Search (order_id, store_id, city, promo_code)", value="", key="de_search")
    with c2:
        sort_col = st.selectbox("Sort By", ["created_at_ist", "gmv", "net_gmv", "discount", "delivered_minutes", "city"], key="de_sort")
    with c3:
        sort_desc = st.checkbox("Descending", value=True, key="de_desc")
    with c4:
        since_only = st.checkbox("Since Launch Only", value=True, key="de_launch")

    page_size = st.selectbox("Rows per Page", [25, 50, 100, 250], index=1, key="de_psize")
    page_num = int(st.number_input("Page", min_value=1, value=1, step=1, key="de_page"))

    df, total_rows = get_masked_orders_page(
        gf, search_term=search, sort_col=sort_col, sort_desc=sort_desc,
        page=page_num, page_size=page_size, since_launch_only=since_only,
    )

    if df.empty:
        st.info("No matching orders found for the current filters and search term.")
        return

    all_cols = df.columns.tolist()
    sel_cols = st.multiselect("Selectable Columns", options=all_cols, default=all_cols, key="de_cols")
    if not sel_cols:
        st.warning("Select at least one column to display.")
        return

    total_pages = max(1, math.ceil(total_rows / page_size))
    st.caption(f"Showing page {min(page_num, total_pages)} of {total_pages:,} ({total_rows:,} matching cleaned delivered orders)")
    view_df = df[sel_cols]
    st.dataframe(view_df, width="stretch", hide_index=True)

    st.download_button(
        "Export Current Page (CSV)",
        view_df.to_csv(index=False).encode("utf-8"),
        f"zippto_orders_page_{page_num}.csv",
        "text/csv",
    )
