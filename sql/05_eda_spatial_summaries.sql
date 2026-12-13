-- ============================================================================
-- Script: 05_eda_spatial_summaries.sql
-- Descrição: Consultas analíticas (AEDE) no SRID EPSG:31982 para estatísticas
--            descritivas por bairro e por faixa de distância (buffer) ao eixo
--            da rodovia SC-401, com oferta programada GTFS.
-- ============================================================================

-- 1. Estatísticas descritivas agregadas por bairro no recorte do corredor
CREATE OR REPLACE VIEW analytics_eda.vw_eda_by_bairro AS
SELECT
    COALESCE(NULLIF(TRIM(c.nm_bairro), ''), 'Não informado') AS nm_bairro,
    COUNT(c.cd_setor) AS qtd_setores,
    SUM(COALESCE(c.pop_total, 0)) AS pop_total_soma,
    SUM(COALESCE(c.dom_part_ocup, 0)) AS dom_ocup_soma,
    ROUND(SUM(COALESCE(c.area_km2, 0))::numeric, 4) AS area_total_km2,
    ROUND(AVG(a.dist_sc401_m)::numeric, 2) AS dist_sc401_media_m,
    PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY a.dist_sc401_m)::numeric(12, 2) AS dist_sc401_mediana_m,
    SUM(a.stops_within_500m) AS paradas_500m_soma,
    SUM(a.trips_within_500m) AS viagens_programadas_500m_soma,
    ROUND(AVG(a.pop_density_km2)::numeric, 2) AS densidade_media_hab_km2
FROM geo_core.census_tracts_2022 c
LEFT JOIN analytics_eda.tract_accessibility_summary a
    ON a.cd_setor = c.cd_setor
GROUP BY COALESCE(NULLIF(TRIM(c.nm_bairro), ''), 'Não informado');

-- 2. Estatísticas descritivas por faixa de proximidade (buffer) ao eixo SC-401
CREATE OR REPLACE VIEW analytics_eda.vw_eda_by_buffer_band AS
WITH banded AS (
    SELECT
        c.cd_setor,
        COALESCE(NULLIF(TRIM(c.nm_bairro), ''), 'Não informado') AS nm_bairro,
        c.pop_total,
        c.area_km2,
        a.dist_sc401_m,
        a.stops_within_500m,
        a.trips_within_500m,
        a.pop_density_km2,
        CASE
            WHEN a.dist_sc401_m IS NULL THEN 'Sem distância calculada'
            WHEN a.dist_sc401_m <= 500 THEN '01. Até 500 m'
            WHEN a.dist_sc401_m <= 1000 THEN '02. 501 m a 1.000 m'
            WHEN a.dist_sc401_m <= 2000 THEN '03. 1.001 m a 2.000 m'
            ELSE '04. Acima de 2.000 m'
        END AS faixa_distancia_sc401
    FROM geo_core.census_tracts_2022 c
    LEFT JOIN analytics_eda.tract_accessibility_summary a
        ON a.cd_setor = c.cd_setor
)
SELECT
    faixa_distancia_sc401,
    COUNT(cd_setor) AS qtd_setores,
    SUM(COALESCE(pop_total, 0)) AS pop_total_soma,
    ROUND(AVG(dist_sc401_m)::numeric, 2) AS dist_media_m,
    ROUND(AVG(stops_within_500m)::numeric, 2) AS paradas_500m_media,
    SUM(trips_within_500m) AS viagens_programadas_500m_soma,
    ROUND(AVG(pop_density_km2)::numeric, 2) AS densidade_media_hab_km2
FROM banded
GROUP BY faixa_distancia_sc401
ORDER BY faixa_distancia_sc401;
