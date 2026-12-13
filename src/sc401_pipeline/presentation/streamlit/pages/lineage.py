import pandas as pd
import streamlit as st


def render(tracts, manifest: pd.DataFrame, ti: pd.DataFrame, **_kwargs) -> None:
    a, b, c = st.columns(3)
    a.metric("Lotes no manifesto", len(manifest))
    b.metric("Setores carregados", len(tracts))
    c.metric("Séries de emprego", len(ti))
    st.dataframe(manifest, width="stretch", hide_index=True)
