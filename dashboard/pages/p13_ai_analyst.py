"""Page 13: Zippto AI Analyst — Ask the Data Assistant with SQL & Methodology Citations."""

from __future__ import annotations

import streamlit as st

from dashboard.components.widgets import note_panel, section_heading
from src.ai_analyst import answer_question
from src.metrics import GlobalFilter

EXAMPLES = [
    "Which city loses the most money at night?",
    "Why is night contribution margin negative?",
    "Which night hours perform best?",
    "Is free delivery improving order frequency?",
    "Do night customers also order during the day?",
    "What should management change?",
]


def render(bundle: dict, gf: GlobalFilter, t: dict[str, str]) -> None:
    section_heading("Ask the Data — Zippto AI Analyst")
    note_panel(
        "Grounded Retrieval & Zero-Fabrication Policy",
        "Every answer is computed from verified DuckDB outputs, cites its source query/module, and admits insufficiency when asked about data outside the schema.",
        tone="accent",
    )

    if "ai_messages" not in st.session_state:
        st.session_state.ai_messages = [
            {
                "role": "assistant",
                "content": "Ask a question about Zippto Night Owl's profitability, night hours, customer retention, cross-window ordering, or experiment outcomes.",
                "meta": "Deterministic Grounded Engine",
                "sql": "",
            }
        ]

    cols = st.columns(3)
    for i, prompt in enumerate(EXAMPLES):
        with cols[i % 3]:
            if st.button(prompt, key=f"ai_btn_{i}", width="stretch"):
                st.session_state.ai_messages.append({"role": "user", "content": prompt})
                res = answer_question(prompt, bundle)
                st.session_state.ai_messages.append({
                    "role": "assistant",
                    "content": res["answer"],
                    "meta": f"{res['mode']} | References: {', '.join(res['citations'])}",
                    "sql": res.get("sql", ""),
                })
                st.rerun()

    for m in st.session_state.ai_messages:
        with st.chat_message(m["role"]):
            st.markdown(m["content"])
            if m.get("sql"):
                st.code(m["sql"], language="sql")
            if m.get("meta"):
                st.caption(m["meta"])

    q = st.chat_input("Ask a question grounded in the Zippto dataset...")
    if q:
        st.session_state.ai_messages.append({"role": "user", "content": q})
        res = answer_question(q, bundle)
        st.session_state.ai_messages.append({
            "role": "assistant",
            "content": res["answer"],
            "meta": f"{res['mode']} | References: {', '.join(res['citations'])}",
            "sql": res.get("sql", ""),
        })
        st.rerun()
