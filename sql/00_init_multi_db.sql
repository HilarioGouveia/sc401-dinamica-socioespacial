-- ============================================================================
-- Script: 00_init_multi_db.sql
-- Descrição: Inicialização de cluster PostgreSQL 17 + PostGIS 3.5 compartilhado
--            com isolamento de usuários, bancos de dados e schemas.
-- Executado automaticamente em /docker-entrypoint-initdb.d na criação do volume.
-- ============================================================================

-- 1. Criar usuários (roles) dedicados por aplicação
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'sc401_user') THEN
        CREATE ROLE sc401_user WITH LOGIN PASSWORD 'change_me_local_dev';
    END IF;

    IF NOT EXISTS (SELECT FROM pg_catalog.pg_roles WHERE rolname = 'app2_user') THEN
        CREATE ROLE app2_user WITH LOGIN PASSWORD 'change_me_app2_dev';
    END IF;
END
$$;

-- 2. Criar bancos de dados distintos
CREATE DATABASE sc401_geo
    OWNER sc401_user
    ENCODING 'UTF8'
    LOCALE_PROVIDER 'icu'
    ICU_LOCALE 'pt-BR'
    TEMPLATE template0;

CREATE DATABASE app2_db
    OWNER app2_user
    ENCODING 'UTF8'
    LOCALE_PROVIDER 'icu'
    ICU_LOCALE 'pt-BR'
    TEMPLATE template0;

-- 3. Restringir conexões cruzadas entre bancos
REVOKE CONNECT ON DATABASE sc401_geo FROM PUBLIC;
REVOKE CONNECT ON DATABASE app2_db FROM PUBLIC;

GRANT CONNECT ON DATABASE sc401_geo TO sc401_user;
GRANT CONNECT ON DATABASE app2_db TO app2_user;

-- 4. Configurar extensões e schemas específicos no banco espacial (sc401_geo)
\c sc401_geo

CREATE EXTENSION IF NOT EXISTS postgis;

CREATE SCHEMA IF NOT EXISTS raw_data AUTHORIZATION sc401_user;
CREATE SCHEMA IF NOT EXISTS geo_core AUTHORIZATION sc401_user;
CREATE SCHEMA IF NOT EXISTS analytics_eda AUTHORIZATION sc401_user;

ALTER ROLE sc401_user IN DATABASE sc401_geo
    SET search_path TO geo_core, analytics_eda, raw_data, public;

-- 5. Ajustar search_path padrão no banco da segunda aplicação (sem PostGIS)
\c app2_db

ALTER ROLE app2_user IN DATABASE app2_db
    SET search_path TO public;
