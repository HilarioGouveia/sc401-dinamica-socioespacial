import streamlit as st


def render(tracts, _manifest, ti, **_kwargs) -> None:
    period = ti["ref_period"].max() if not ti.empty else None
    latest = ti[ti["ref_period"] == period] if period else ti
    a, b, c, d = st.columns(4)
    a.metric("Último período MTE", period or "Sem dado")
    b.metric("Vínculos ativos CNAE 62", f"{latest['active_links'].sum():,.0f}" if not latest.empty else "Sem dado")
    c.metric("Saldo líquido", f"{latest['saldo_liquido'].sum():+,.0f}" if not latest.empty else "Sem dado")
    d.metric("População dos setores", f"{tracts['pop_total'].sum():,.0f}" if tracts["pop_total"].notna().any() else "Sem dado")
    if not ti.empty:
        st.line_chart(ti.pivot_table(index="ref_period", columns="cnae_subclasse", values="active_links", aggfunc="sum"))
