import streamlit as st
from shapely.errors import GEOSException

from sc401_pipeline.use_cases.build_scale_grid import (
    DEFAULT_MAUP_NOTE,
    build_areal_scale_comparison,
)
from sc401_pipeline.use_cases.train_baseline_phase2 import train_and_evaluate_baseline


def render(tracts, _manifest, _ti, *, cell_size_m: float, n_blocks: int, **_kwargs) -> None:
    st.markdown("#### Sensibilidade de escala: setores e grade regular")
    try:
        _pairs, cells, summary = build_areal_scale_comparison(tracts, cell_size_m=cell_size_m)
        a, b, c = st.columns(3)
        a.metric("Células", summary.n_cells_generated)
        b.metric("População redistribuída", f"{summary.total_pop_allocated:,.0f}")
        c.metric("Viagens estimadas", f"{summary.total_trips_allocated:,.0f}" if summary.total_trips_allocated is not None else "Sem GTFS")
        st.info(DEFAULT_MAUP_NOTE)
        st.dataframe(cells.head(20), width="stretch", hide_index=True)
    except (GEOSException, KeyError, TypeError, ValueError) as exc:
        st.warning(f"Não foi possível calcular a grade: {type(exc).__name__}: {exc}")

    st.divider()
    st.markdown("#### Baseline exploratório de viagens programadas")
    if tracts["trips_within_500m"].isna().all():
        st.info("Baseline indisponível até o carregamento do GTFS; oferta desconhecida não é usada como zero.")
        return
    try:
        report = train_and_evaluate_baseline(tracts, n_blocks=n_blocks)
    except (ValueError, KeyError) as exc:
        st.warning(str(exc))
        return
    st.write({"Amostras": report.n_samples, "Validação": report.cv_strategy, "Preditoras": report.features_used})
    st.dataframe([report.dummy_median.__dict__, report.ridge_linear.__dict__], width="stretch", hide_index=True)
    st.caption(report.methodological_note)
