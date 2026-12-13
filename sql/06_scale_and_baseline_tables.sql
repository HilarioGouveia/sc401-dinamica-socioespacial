-- ============================================================================
-- Script: 06_scale_and_baseline_tables.sql
-- Descrição: Estruturas analíticas da Fase 2 para sensibilidade de escala
--            (MAUP — setores censitários vs. malha regular em EPSG:31982) e
--            registro de execuções do modelo baseline de alvo único.
-- ============================================================================

CREATE TABLE IF NOT EXISTS analytics_eda.scale_comparison_grid (
    cd_setor TEXT NOT NULL,
    cell_id TEXT NOT NULL,
    cell_size_m NUMERIC(10, 2) NOT NULL,
    overlap_area_km2 NUMERIC(14, 6) NOT NULL,
    area_weight NUMERIC(10, 6) NOT NULL,
    allocated_pop NUMERIC(14, 4),
    allocated_trips_500m NUMERIC(14, 4),
    maup_note TEXT NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    PRIMARY KEY (cd_setor, cell_id, cell_size_m)
);

CREATE TABLE IF NOT EXISTS analytics_eda.model_baseline_runs (
    run_id SERIAL PRIMARY KEY,
    target_variable TEXT NOT NULL,
    model_name TEXT NOT NULL,
    cv_strategy TEXT NOT NULL,
    n_samples INTEGER NOT NULL,
    mae NUMERIC(14, 4),
    rmse NUMERIC(14, 4),
    r2 NUMERIC(10, 4),
    notes TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
