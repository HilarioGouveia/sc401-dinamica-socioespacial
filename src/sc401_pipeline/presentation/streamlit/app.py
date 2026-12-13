from __future__ import annotations

import streamlit as st
from sqlalchemy.exc import SQLAlchemyError

from sc401_pipeline.config import settings
from sc401_pipeline.presentation.streamlit.data import load_dashboard_data
from sc401_pipeline.presentation.streamlit.demo_data import load_demo_datasets
from sc401_pipeline.presentation.streamlit.pages import (
    accessibility,
    demographics,
    lineage,
    scale_baseline,
    spatial_eda,
)


@st.cache_data(ttl=60)
def _load_postgis_data(database_url: str):
    return load_dashboard_data(database_url)


def _demo_mode_enabled() -> bool:
    """Read the demo flag from the environment or Streamlit Cloud secrets."""
    if settings.demo_mode:
        return True

    # Streamlit Cloud secrets are exposed through ``st.secrets`` and are not
    # automatically copied into the process environment used by pydantic-settings.
    try:
        value = st.secrets.get("SC401_DEMO_MODE", False)
    except Exception:
        return False

    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def run() -> None:
    st.set_page_config(
        page_title="SC-401 | Dinâmica Socioespacial & Acessibilidade",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    st.markdown(
        """<style>.block-container{padding-top:1.2rem;padding-bottom:1.5rem}
        div[data-testid="stMetric"]{background-color:#161B22;border:1px solid #30363D;
        border-radius:8px;padding:.75rem 1rem}</style>""",
        unsafe_allow_html=True,
    )

    st.markdown("### Corredor SC-401 — Dinâmica Socioespacial & Acessibilidade")
    st.caption("Florianópolis/SC • CD_MUN 4205407 • SRID EPSG:31982")

    demo_mode = _demo_mode_enabled()
    if demo_mode:
        tracts, manifest, ti = load_demo_datasets()
        db_status = "MODO DEMONSTRAÇÃO — conjunto inteiramente sintético"
    else:
        try:
            tracts, manifest, ti = _load_postgis_data(settings.database_url)
            db_status = "PostgreSQL/PostGIS conectado"
        except SQLAlchemyError as exc:
            st.error(f"Falha ao consultar PostGIS ({type(exc).__name__}). Verifique a configuração do banco e as migrações SQL.")
            st.stop()

    st.caption(db_status)
    if demo_mode:
        st.warning(
            "Demonstração: setores, população, paradas GTFS, viagens e empregos são dados artificiais. "
            "Não use os números ou mapas como informação observada de Florianópolis."
        )
    if tracts.empty:
        st.warning("PostGIS conectado, mas não há setores carregados.")
    if manifest.empty:
        st.info("Manifesto de ingestão vazio.")

    page = st.navigation(
        [
            st.Page(
                lambda: lineage.render(filtered, manifest, ti_filtered),
                title="Auditoria & Linhagem",
                url_path="auditoria-linhagem",
                icon=":material/fact_check:",
            ),
            st.Page(
                lambda: accessibility.render(filtered, manifest, ti_filtered),
                title="Mapa & Acessibilidade",
                url_path="mapa-acessibilidade",
                icon=":material/map:",
            ),
            st.Page(
                lambda: spatial_eda.render(filtered, manifest, ti_filtered, variable=variable),
                title="AEDE & Moran",
                url_path="aede-moran",
                icon=":material/analytics:",
            ),
            st.Page(
                lambda: demographics.render(filtered, manifest, ti_filtered),
                title="Ecossistema TI & Demografia",
                url_path="ti-demografia",
                icon=":material/groups:",
            ),
            st.Page(
                lambda: scale_baseline.render(
                    filtered,
                    manifest,
                    ti_filtered,
                    cell_size_m=cell_size,
                    n_blocks=blocks,
                ),
                title="Escala (MAUP) & Baseline",
                url_path="escala-baseline",
                icon=":material/grid_on:",
            ),
        ],
        position="sidebar",
    )

    distances = tracts["dist_sc401_m"].dropna()
    neighborhoods = sorted(tracts["nm_bairro"].dropna().astype(str).unique().tolist())
    variables = [
        name
        for name in ("pop_density_km2", "dist_sc401_m", "stops_within_500m", "trips_within_500m")
        if name in tracts
    ]
    cnaes = sorted(ti["cnae_subclasse"].dropna().astype(str).unique().tolist())

    with st.sidebar:
        st.divider()
        st.markdown("#### Filtros territoriais e analíticos")
        max_distance = st.slider(
            "Distância máxima ao corredor (m)",
            200,
            3000,
            min(3000, max(200, int(distances.max()) if not distances.empty else 1500)),
            100,
        )
        selected_neighborhoods = st.multiselect("Bairros", neighborhoods, default=neighborhoods)
        variable = st.selectbox("Variável Moran/LISA", variables or ["pop_density_km2"])
        cell_size = st.selectbox("Tamanho da grade MAUP (m)", [500.0, 1000.0])
        blocks = st.slider("Blocos espaciais para validação", 2, 6, 4)
        selected_cnaes = st.multiselect("Subclasses CNAE", cnaes, default=cnaes)

    filtered = tracts[
        tracts["nm_bairro"].isin(selected_neighborhoods)
        & (tracts["dist_sc401_m"].isna() | (tracts["dist_sc401_m"] <= max_distance))
    ].copy()
    ti_filtered = ti[ti["cnae_subclasse"].astype(str).isin(selected_cnaes)].copy()
    page.run()
