import streamlit as st


def render(tracts, _manifest, _ti, **_kwargs) -> None:
    known_distance = tracts["dist_sc401_m"].dropna()
    known_stops = tracts["stops_within_500m"].dropna()
    a, b, c, d = st.columns(4)
    a.metric("Setores no filtro", len(tracts))
    b.metric("Distância média ao corredor", f"{known_distance.mean():.0f} m" if not known_distance.empty else "Sem dado")
    c.metric("Paradas GTFS somadas", f"{known_stops.sum():.0f}" if not known_stops.empty else "GTFS não carregado")
    d.metric("Densidade média", f"{tracts['pop_density_km2'].mean():.0f} hab/km²" if tracts["pop_density_km2"].notna().any() else "Sem dado")
    if tracts["stops_within_500m"].notna().any():
        st.map(tracts.dropna(subset=["lat", "lon"])[["lat", "lon", "stops_within_500m"]].rename(columns={"stops_within_500m": "size"}), size="size", color="#38BDF8")
    else:
        st.info("A oferta de transporte é desconhecida até que um GTFS válido seja carregado; ausência de feed não significa zero paradas.")
    st.caption("A distância disponível mede proximidade ao polígono municipal da faixa viária, não ao eixo central da pista.")
