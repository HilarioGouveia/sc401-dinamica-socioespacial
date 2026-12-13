# Dinâmica socioespacial e acessibilidade no corredor da SC-401

## Resumo executivo

O projeto investiga a dinâmica socioespacial, a proximidade ao corredor da SC-401, a oferta programada de transporte coletivo e o ecossistema tecnológico de Florianópolis/SC (`CD_MUN = 4205407`). Organizado pelas especificações SDD-SC401-001 e SDD-SC401-002, integra um pipeline Python com CLI Typer, adaptadores de dados, casos de uso analíticos, persistência em PostgreSQL 17 + PostGIS 3.5 e painel Streamlit. As geometrias são analisadas em `EPSG:31982` (SIRGAS 2000 / UTM zone 22S), com schemas separados (`raw_data`, `geo_core` e `analytics_eda`).

O escopo é exploratório e descritivo: associação estatística não demonstra causalidade; GTFS descreve oferta programada, não tráfego observado ou ocupação real; as séries de emprego devem permanecer agregadas e não identificadas; e resultados de redistribuição espacial devem explicitar as hipóteses e limitações do MAUP.

## Estado atual — 13/12/2026

- PostGIS 17 / PostGIS 3.5 executa em contêiner próprio do projeto, na porta `5433`, com volume `sc401_postgis_data`.
- A malha de setores censitários do IBGE para Santa Catarina foi auditada e registrada em `raw_data.ingestion_manifest`.
- `geo_core.census_tracts_2022` contém **1.004 setores únicos** de Florianópolis, em `EPSG:31982`, com população agregada de **537.211**.
- Os agregados básicos, a tabela de características dos domicílios e o dicionário também estão preservados em `data/raw/ibge_censo2022/`. Os dois ZIPs contêm CSVs nacionais; precisam ser filtrados por `CD_MUN`/`CD_SETOR` se forem usados separadamente.
- A camada oficial **Sistema Viário Hierarquizado** do GeoPortal está em `data/raw/geoportal/sc401_sistema_viario_pmf.geojson` e foi carregada em `geo_core.sc401_corridor_zones` (6 feições, 2 códigos de trecho, EPSG:31982). São polígonos de faixa viária, não eixo/as-built da pista. A consolidação calculou distância representativa para os 1.004 setores; interprete-a como proxy de proximidade ao corredor, não como distância ao eixo.
- O GTFS e a série de emprego ainda não foram carregados. A consolidação mantém as métricas de transporte como `NULL` quando não há paradas GTFS, em vez de tratar ausência de dados como zero.
- No modo normal, o painel Streamlit consulta exclusivamente o PostGIS; se a conexão falhar, informa o erro e não substitui os dados por amostras. O modo demonstração é explícito, usa dados sintéticos e os identifica na interface.

## Fases e escopo

### Fase 1 — Auditoria, integração e AEDE

- **Auditoria e linhagem:** `audit` inspeciona arquivos e `ingest` registra metadados e SHA-256 em `raw_data.ingestion_manifest`.
- **Camada espacial:** `build-core` filtra e prepara os setores de Florianópolis e as camadas do corredor, padronizando a geometria em `EPSG:31982`.
- **Acessibilidade:** `analytics_eda.tract_accessibility_summary` contém distâncias para os 1.004 setores carregados. A camada GeoPortal disponível são polígonos da faixa viária hierarquizada; a distância de `ST_PointOnSurface` do setor a esses polígonos é uma medida de proximidade ao corredor, não ao eixo central da rodovia.
- **Transporte:** o carregador GTFS calcula uma estimativa média de viagens por dia útil usando calendário, exceções e `frequencies.txt`. O processo está implementado, mas ainda não há feed real ativo; por isso, paradas e viagens permanecem `NULL` no banco.
- **AEDE e interface:** os casos de uso calculam estatísticas descritivas, Moran Global e LISA. O Streamlit reúne cinco visões: auditoria/linhagem, mapa/acessibilidade, AEDE/Moran, ecossistema TI/demografia e escala/baseline.

### Fase 2 — MAUP e baseline

- **Sensibilidade de escala:** `build-scale` gera uma grade regular e redistribui população e viagens por fração de área de sobreposição. A alocação populacional assume uniformidade dentro de cada setor e deve ser interpretada como aproximação sujeita ao MAUP.
- **Baseline de alvo único:** `train-baseline` compara o preditor ingênuo `dummy_median` com uma regressão Ridge para `trips_within_500m`, registrando MAE, RMSE e R². A validação agrupa observações por bairro; quando essa informação não está disponível, usa faixas de distância como grupos. Isso reduz partições aleatórias de setores relacionados, mas não substitui uma validação espacial por blocos geométricos.
- **Disponibilidade:** enquanto não houver GTFS real ativo, o alvo de viagens é desconhecido e o baseline real não pode ser avaliado. No modo demo, os gráficos usam exclusivamente valores sintéticos, identificados na interface.

### Próximos passos

| Frente | Estado e próximo passo |
| --- | --- |
| Censo 2022 — malha | Carregada: 1.004 setores únicos; revisar e integrar separadamente os ZIPs nacionais de agregados domiciliares, se necessários às análises. |
| GeoPortal PMF | Concluído para os 6 polígonos de faixa viária associados à SC-401; obter um eixo físico verificado caso a pesquisa exija distância ao centro da pista. |
| GTFS Consórcio Fênix | Pendente de acesso ao feed real; depois de carregado, validar a vigência e recalcular os indicadores por setor. |
| RAIS / Novo CAGED | Pendente de obtenção, auditoria e carga da série agregada de CNAE 62. |
| Fase 2 com dados reais | Executar e revisar MAUP e baseline somente após existir um alvo GTFS ativo e validado. |

## Arquitetura

O pipeline e o painel compartilham os casos de uso: a CLI orquestra ingestão e análise em lote; o Streamlit apresenta os dados e chama os mesmos cálculos de AEDE, MAUP e baseline. Os adaptadores cuidam da leitura das fontes e da persistência no PostGIS.

```mermaid
flowchart LR
    U[Pessoa usuária] --> UI[app.py<br/>Ponto de entrada]
    UI --> BOOT[presentation/streamlit/app.py<br/>Inicialização e navegação]
    BOOT --> SD[presentation/streamlit/data.py<br/>Consultas PostGIS]
    BOOT --> PG[presentation/streamlit/pages/<br/>Linhagem, mapa, AEDE,<br/>demografia e Fase 2]
    PG --> UC[use_cases/<br/>AEDE, MAUP e baseline]

    CLI[cli.py<br/>audit, ingest e build-core] --> UC2[use_cases/<br/>auditoria, ingestão e cargas]
    UC2 --> AD[adapters/<br/>IBGE, GeoPortal, GTFS,<br/>MTE e PostGIS]
    UC --> AD
    RAW[(data/raw/<br/>Fontes originais)] --> AD
    UC2 --> AUD[(data/audit/<br/>Auditorias e resultados)]
    SQL[sql/<br/>Schemas, tabelas, migrações<br/>e consolidação] --> DB[(PostgreSQL 17<br/>+ PostGIS)]
    SD --> DB
    AD --> DB
    UC2 --> SQL
```

## Visões do painel

O painel aplica filtros territoriais de distância e bairro às análises. As opções de variável do Moran, tamanho da grade, número de blocos espaciais e subclasses CNAE ajustam as visões correspondentes.

1. **Auditoria & Linhagem** — mostra os lotes registrados no manifesto, a quantidade de setores carregados e as séries de emprego disponíveis.
2. **Mapa & Acessibilidade** — apresenta setores filtrados, distância média ao corredor, densidade e cobertura por paradas GTFS. A distância atual é até o polígono da faixa viária municipal, não até o eixo central da rodovia. Sem GTFS ativo, a oferta aparece como desconhecida.
3. **AEDE & Moran** — calcula o Moran Global e os quadrantes LISA para a variável selecionada. É uma análise exploratória de associação espacial, sem inferência causal; variáveis sem observações suficientes não são calculadas.
4. **Ecossistema TI & Demografia** — combina indicadores demográficos dos setores com vínculos ativos e saldo líquido por período e subclasse CNAE, quando a série MTE estiver carregada.
5. **Escala (MAUP) & Baseline** — compara a distribuição por setores com uma grade regular usando redistribuição por fração de área e mostra as métricas do baseline com validação em blocos espaciais. A oferta e o baseline de viagens dependem de um feed GTFS ativo.

## Estrutura do repositório

```text
.
├── app.py                         # ponto de entrada para Streamlit Cloud
├── docker-compose.yml             # PostGIS isolado do projeto
├── pyproject.toml                 # dependências e configuração Python
├── uv.lock                        # versões resolvidas
├── .env.example                   # configuração local de referência
├── .streamlit/                    # configuração visual/local do Streamlit
├── data/
│   ├── raw/                       # fontes originais
│   └── audit/                     # auditorias e artefatos analíticos
├── docs/
│   ├── SDD-SC401-001.md           # arquitetura e requisitos da Fase 1
│   ├── SDD-SC401-002.md           # MAUP e baseline da Fase 2
│   ├── decisoes_metodologicas.md
│   ├── inventario_fontes.md
│   └── ...                        # notas e registros de dados
├── sql/
│   ├── 00_init_multi_db.sql       # alternativa para banco compartilhado
│   ├── 01_init_schemas.sql
│   ├── 02_create_tables.sql
│   ├── 03_spatial_indexes.sql
│   ├── 04_build_accessibility_summary.sql
│   └── 05–08_*.sql                # views, Fase 2 e migrações
├── src/
│   └── sc401_pipeline/
│       ├── adapters/              # leitores de fontes e repositório PostGIS
│       ├── domain/                # esquemas e tipos do domínio
│       ├── presentation/
│       │   └── streamlit/
│       │       ├── app.py         # configuração, st.navigation e filtros
│       │       ├── data.py        # consultas para o painel
│       │       └── pages/         # renderizadores das cinco visões
│       ├── use_cases/             # auditoria, carga e análises
│       ├── cli.py                 # comandos do pipeline
│       └── config.py              # configuração compartilhada
└── tests/                         # testes automatizados
```

O SRID de análise é `EPSG:31982` (SIRGAS 2000 / UTM zone 22S). O PostGIS local é isolado dos outros projetos: a porta do host é `5433` e o volume é `sc401_postgis_data`.

## Preparar o ambiente

```powershell
Copy-Item .env.example .env
```

Defina uma senha local em `.env`, sincronize as dependências e suba o banco:

```powershell
uv sync --extra dev
docker compose up -d
```

Em um volume novo, o Compose executa `01`, `02`, `03`, a migração `08`, as estruturas `06` e `07`, e por último as views `05` (nessa ordem para ajustar tipos antes de criar as views). O script `04_build_accessibility_summary.sql` é executado pelo comando `build-core` depois que os dados estão carregados. O script `00_init_multi_db.sql` é uma alternativa para instalação compartilhada e não é montado pelo Compose isolado.

Volumes já existentes não executam novamente os scripts de inicialização. Aplique uma vez as novas estruturas/migrações na ordem abaixo antes de atualizar setores ou carregar GTFS:

```powershell
Get-Content sql/06_scale_and_baseline_tables.sql -Raw | docker compose exec -T sc401_postgis psql -U sc401_user -d sc401_geo -f -
Get-Content sql/07_geoportal_corridor.sql -Raw | docker compose exec -T sc401_postgis psql -U sc401_user -d sc401_geo -f -
Get-Content sql/08_gtfs_feed_version.sql -Raw | docker compose exec -T sc401_postgis psql -U sc401_user -d sc401_geo -f -
Get-Content sql/05_eda_spatial_summaries.sql -Raw | docker compose exec -T sc401_postgis psql -U sc401_user -d sc401_geo -f -
```

## Dados do Censo 2022

Os arquivos originais estão organizados assim:

```text
data/raw/ibge_censo2022/
├── malha/SC_setores_CD2022.gpkg
├── agregados/Agregados_por_setores_basico_BR_20260520.zip
├── agregados/Agregados_por_setores_caracteristicas_domicilio1_BR_20261021.zip
└── docs/dicionario_de_dados_agregados_por_setores_censitarios_20261113.xlsx
```

A malha contém atributos censitários `v0001`–`v0007`; a preparação atual mapeia `v0001` para população e `v0002` para domicílios particulares ocupados. A carga agrupa feições repetidas pelo código `CD_SETOR`, mantendo uma linha e geometria dissolvida por setor.

## Comandos do pipeline

Auditar e registrar um arquivo bruto:

```powershell
uv run python -m sc401_pipeline.cli audit ibge_malha_2022 data/raw/ibge_censo2022/malha/SC_setores_CD2022.gpkg
uv run python -m sc401_pipeline.cli ingest ibge_malha_2022 Censo_2022 data/raw/ibge_censo2022/malha/SC_setores_CD2022.gpkg --notes "Malha SC Censo 2022"
uv run python -m sc401_pipeline.cli ingest geoportal_sc401_corredor 2026-12-13 data/raw/geoportal/sc401_sistema_viario_pmf.geojson --record-count 6 --notes "GeoPortal PMF; polígonos do Sistema Viário Hierarquizado; WFS Geoportal:gvw_vias; EPSG:31982"
```

Preparar e carregar os setores de Florianópolis sem executar consolidação:

```powershell
uv run python -m sc401_pipeline.cli build-core --tracts-path data/raw/ibge_censo2022/malha/SC_setores_CD2022.gpkg --skip-consolidation
```

Quando a camada do corredor estiver carregada, o SQL oficial calcula a distância ao polígono municipal e deixa as medidas de transporte como `NULL` até que haja um GTFS:

```powershell
uv run python -m sc401_pipeline.cli build-core --tracts-path data/raw/ibge_censo2022/malha/SC_setores_CD2022.gpkg
```

Para carregar ou atualizar a camada municipal da SC-401, aplique a migração em bancos criados antes desta versão e informe o GeoJSON:

```powershell
Get-Content sql/07_geoportal_corridor.sql -Raw | docker compose exec -T sc401_postgis psql -U sc401_user -d sc401_geo -f -
uv run python -m sc401_pipeline.cli build-core --corridor-path data/raw/geoportal/sc401_sistema_viario_pmf.geojson
```

O comando consolida `dist_sc401_m` como distância, em metros, entre `ST_PointOnSurface` do setor censitário e o polígono dissolvido da faixa viária municipal. Setores representados por pontos sobre/intersectando a faixa recebem distância zero. Isso é uma medida de proximidade ao corredor cartográfico, não ao eixo central da pista nem uma distância pela rede. Sem GTFS, `stops_within_500m` e `trips_within_500m` permanecem `NULL`.

Para carregar um feed GTFS extraído em uma pasta (com `stops.txt`, `trips.txt`, `stop_times.txt` e `calendar.txt` ou `calendar_dates.txt`), audite e carregue com uma identificação de vigência:

```powershell
uv run python -m sc401_pipeline.cli audit consorcio_fenix_gtfs data/raw/gtfs/feed.zip
uv run python -m sc401_pipeline.cli ingest consorcio_fenix_gtfs 2026-09 data/raw/gtfs/feed.zip --notes "Feed GTFS conforme recebido"
uv run python -m sc401_pipeline.cli build-core --gtfs-dir data/raw/gtfs/feed_extraido --feed-version 2026-09
```

O carregador estima viagens em dia útil por parada como a média diária no período de validade do feed, ponderando calendário, exceções e partidas definidas por `frequencies.txt`. O valor é armazenado com duas casas decimais. A auditoria e o manifesto registram o ZIP original separadamente. Várias vigências podem permanecer armazenadas, mas somente a marcada ativa entra no cálculo de acessibilidade; uma nova carga passa a ser a ativa.

Outros comandos disponíveis:

```powershell
uv run python -m sc401_pipeline.cli run-eda
uv run python -m sc401_pipeline.cli build-scale
uv run python -m sc401_pipeline.cli train-baseline
uv run streamlit run app.py
uv run pytest
```

`run-eda`, `build-scale` e `train-baseline` dependem de indicadores analíticos válidos. Em particular, o baseline de acessibilidade requer `trips_within_500m` calculado a partir de um feed GTFS identificado por vigência.

## Deploy de demonstração no Streamlit Community Cloud

O app pode rodar em modo de demonstração sem PostGIS. Nesse modo ele usa um conjunto pequeno, determinístico e inteiramente sintético, com aviso visível no painel. A configuração não altera o modo local normal, que continua consultando o banco.

1. Publique o código em um repositório GitHub ao qual sua conta tenha acesso administrativo. O repositório já inclui `uv.lock`, reconhecido pelo Community Cloud para instalar dependências; selecione `app.py` como arquivo de entrada.
2. Nas configurações avançadas do app, escolha Python 3.11 para coincidir com o ambiente local.
3. No campo **Secrets**, configure:

   ```toml
   SC401_DEMO_MODE = true
   ```

4. Faça o deploy. Nesse modo não são necessárias credenciais do PostGIS nem configuração de `DATABASE_URL`.

O app e o link gerado pelo Community Cloud podem ser compartilhados com outras pessoas; deixe explícito que os resultados são fictícios. Antes de enviar o projeto ao GitHub, inclua apenas os arquivos necessários: os dados brutos locais em `data/raw/` somam cerca de 161 MB neste checkout e não são necessários para a demonstração.

Consulte a documentação oficial de [dependências e arquivos de configuração](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/app-dependencies) e de [deploy do app](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy).
