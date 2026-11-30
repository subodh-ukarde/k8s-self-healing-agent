"""Streamlit dashboard: `streamlit run dashboard.py`. Reads data/events.jsonl."""
import datetime as dt

import pandas as pd
import streamlit as st

from healer.state import read_events

st.set_page_config(page_title="K8s Self-Healing Agent", layout="wide")
st.title("K8s Self-Healing Agent")
st.button("Refresh")

events = read_events()
incidents = [e for e in events if e["kind"] == "incident"]
recovered = [e for e in events if e["kind"] == "recovered"]

c1, c2, c3 = st.columns(3)
c1.metric("Incidents", len(incidents))
c2.metric("Auto-heal actions", sum(1 for e in incidents if e["action"]["status"] == "done"))
c3.metric("Recoveries", len(recovered))

if not incidents:
    st.info("No incidents recorded yet.")
else:
    rows = [{"time": dt.datetime.fromtimestamp(e["ts"]), "namespace": e["failure"]["namespace"],
             "pod": e["failure"]["pod"], "reason": e["failure"]["reason"],
             "category": e["analysis"]["category"], "root cause": e["analysis"]["root_cause"],
             "action": f'{e["action"]["status"]}: {e["action"]["detail"]}',
             "analysis": e["analysis"].get("source", "")} for e in reversed(incidents)]
    df = pd.DataFrame(rows)
    st.subheader("By category")
    st.bar_chart(df["category"].value_counts())
    cat = st.multiselect("Filter category", sorted(df["category"].unique()))
    st.dataframe(df[df["category"].isin(cat)] if cat else df, use_container_width=True)
    st.subheader("Fix steps (latest 5)")
    for e in list(reversed(incidents))[:5]:
        with st.expander(f'{e["failure"]["namespace"]}/{e["failure"]["pod"]} — {e["analysis"]["category"]}'):
            st.write(e["analysis"]["root_cause"])
            for s in e["analysis"].get("fix_steps", []):
                st.code(s, language="bash")
