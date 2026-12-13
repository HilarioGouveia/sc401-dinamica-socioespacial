import streamlit as st

from sc401_pipeline.use_cases.run_spatial_eda import (
    compute_global_moran,
    compute_local_moran_lisa,
)


def render(tracts, _manifest, _ti, *, variable: str, **_kwargs) -> None:
    valid = tracts.dropna(subset=[variable]).copy()
    if len(valid) < 3:
        st.info(f"Amostra insuficiente para {variable}; os valores ausentes não são convertidos em zero.")
        return
    try:
        result = compute_global_moran(valid, variable)
        lisa = compute_local_moran_lisa(valid, variable)
    except ValueError as exc:
        st.warning(str(exc))
        return
    a, b, c, d = st.columns(4)
    a.metric("Moran I", result.moran_i)
    b.metric("z-score aproximado", result.z_score)
    c.metric("p-valor aproximado", result.p_value_approx)
    d.metric("Setores avaliados", result.n_observations)
    st.info(f"{result.interpretation}. Associação exploratória, sem inferência causal.")
    st.bar_chart(lisa["lisa_quadrant"].value_counts())
