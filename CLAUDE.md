# TerraSim2

Process-based soil moisture modelling on terrain, with a React app for visualising the simulation.

## Git

- Work goes on feature branches off `main`, with one pull request each into `main`. There is no `dev` branch.
- `soil-physics-with-python` is a long-lived branch for programming modules of the textbook *Soil Physics with Python* (Bittelli, Campbell, Tomei, 2015). Work for it goes on branches off `soil-physics-with-python`, with one pull request each into it.

## Advice

- Do not assert claims about tooling that you have not verified.

## Model inputs

- The model assumes its inputs are already prepared. `troi_ingest` prepares them from a `Troi`; `terrasim2` consumes them. The handoff is a `ModelInputs` object: a `TerrainGrid`, a `CellToTileMap` on it, and `rain` and `pet` as `TileSeries` on the same tiles and dates, plus free-form `meta` provenance.
- Soil comes from the Soil and Landscape Grid of Australia (SLGA) at 90 m, so it is held like SILO: a second `CellToTileMap` onto SLGA's pixels and, per pixel and depth layer, the prepared plant-available fraction and textural class (`SoilLayers`). A cell's capacity is that fraction summed over the layers the roots reach; `capacity.npy` holds it for the root depth recorded in the manifest, and `load_model_inputs(folder, root_depth)` recomputes it for another. A run sees the soil as one `SoilHydraulics` built from the layers at the inputs' root depth: capacity, and from the stored Campbell curve the saturated conductivity (book eq. 6.34) and the contents at field capacity and wilting point, all per cell. The layered step sees it as a `SoilColumn` (`SoilLayers.compute_column`): the same per layer, each layer keeping its own curve, for one root depth over the terrain.
- On disk, a `ModelInputs` is one folder in a versioned layout (`ModelInputs.FORMAT_VERSION`, now 4): `manifest.json`, `elevation.npy`, `capacity.npy`, `tile_index.npy`, `rain.csv`, `pet.csv`, and when the inputs carry soil layers `soil_tile_index.npy`, `soil_fraction.npy`, `soil_texture.npy`, `soil_campbell.npy` (theta_s, psi_e, b per layer and tile) with the layer bounds, the root depth and the latitude (degrees, the bbox's middle; what the sun's path over the terrain is computed from) in the manifest. Only NumPy and the standard library are needed to read it. `write_model_inputs` and `load_model_inputs` in `terrasim2/f/` define the layout; `load_model_inputs` refuses other versions.
- `troi_ingest.ingest_to_disk(troi)` writes to `{troi.out_dir}/model_inputs` and skips the work when a manifest with the same version, stub, bbox and dates is already there.
- `data/dev_sites/{stub}/model_inputs/` holds committed, prepared inputs: `example` (the lab example region, January 2024) and the six validation sites from `data/dense_sites.csv`, produced by `python -m troi_ingest.f.ingest_sites` and copied in. `terrasim2` tests that need real inputs load these; nothing in `terrasim2` ever calls `troi_ingest` or needs a store. Regenerate and re-copy when the format version or the site table changes.
- Observations are held the same way. `troi_ingest.f.ingest_observations` reads the lab's compiled file (`~/Downloads/Dense_sites/all_sites_observations.parquet`, see `data/dense_sites.md`), locates each point on the site's window and averages a station's readings per day and depth interval; `python -m troi_ingest.f.ingest_site_observations` writes every site with observations to `{out_dir}/{stub}/observations`, copied into `data/dev_sites/{stub}/observations/` (`manifest.json` and `observations.npz`, versioned by `SiteObservations.FORMAT_VERSION`). A `SiteObservations` is cells, dates, stations, a depth interval and a volumetric content per point; `pair_run_with_observations` reads a run at each one through `compute_water_content` (`theta_wp + moisture / root depth`), and `score_pairs` gives n, bias, rmse, ubrmse, r, NSE and KGE, the scores TerraSim v1 used. Nerrigundah has no observations in the compiled file.
- The OzNet stations are sites too, one per station, but not committed. `python -m oznet.f.write_site_table` writes `data/oznet_sites.csv` (stub `oznet_<code>`, a window of 0.005 degrees about the station, the span of its record); `python -m troi_ingest.f.ingest_sites --table data/oznet_sites.csv` and `python -m troi_ingest.f.ingest_oznet_site_observations` put each site's `model_inputs` and `observations` under `{troi out_dir}/{stub}/`, and `calibrate_site oznet_<code> --sites-root {troi out_dir}` reads them there. `troi_ingest` imports `oznet` for this; `oznet` still imports nothing of ours.
- Vegetation is held the same way again: `troi_ingest.f.ingest_vegetation` reads a year of Sentinel-2 NDVI from the lab's cube (`choose_reference_period`: the site's own last year when the archive has it, else 2023), takes each cell's 10th, 50th and 90th percentiles, and `classify_vegetation` calls a cell a tree where the low stays at or above `tree_low_min` and the swing is at most `tree_amplitude_max`; `python -m troi_ingest.f.ingest_site_vegetation` writes `data/dev_sites/{stub}/vegetation/` (`manifest.json`, `vegetation.npz`, versioned by `VegetationMap.FORMAT_VERSION`). A root depth may be a field: `SoilLayers.compute_hydraulics`, `SoilHydraulics`, `ModelInputs` and `load_model_inputs` take one value or a (rows, cols) array, and a `RunRequest` with `tree_root_depth` makes tree cells that deep and the rest `root_depth` (`compute_root_depth_field`). `write_model_inputs` refuses a field: inputs on disk carry the producer's one depth. Likewise `ModelInputs.demand_factor`, a positive (rows, cols) field the reference evapotranspiration is multiplied by before every step: set at run time by `compute_demand_factor` from the map's crop coefficient (`compute_crop_coefficient` on the NDVI low) divided by the grid's mean coefficient, to the request's `cover_strength`, never written; the division keeps the site's mean demand at the reference so only the pattern moves. Esdale's campaign said persistent cover dries the ground independently of aspect (partial r −0.56); Tarrawarra's pasture carries no cover signal beyond aspect, so the strength is a site setting (Esdale 4, Tarrawarra 0).
- Field capacity and wilting point are read off the Campbell curve at `SoilConventions`: −10 and −500 J/kg, not the book's −33 and −1500. At 205 surveyed APSoil profiles the book's convention put the SLGA-derived field capacity 0.09–0.10 m³/m³ below the measured drained upper limit at every depth and texture class; −10 J/kg reproduces it, and −500 corrects the estimated curve's too-steep dry end against the measured lower limit (write-up as a comment on PR #25; data and scripts under `~/Documents/Troi-Outputs/calibration/apsoil/`). The manifest's `soil.conventions` records what the stored fraction was read between, and `SoilLayers` reads its hydraulics at the same suctions. The book's soils page keeps the book's values; the soil column page uses the model's.

## Run outputs and the service

- A run's histories go to a zarr store when `run_model` is given a folder: `moisture` (T, rows, cols) and `fluxes` (T, n_fluxes, rows, cols), float64, chunked per `RunStoreParams`, written in blocks of `write_every_days`. The store's attributes carry `dates`, `days_written` (leading days safe to read while the run is going), `complete` and `flux_names` (what each index of the flux axis is, so readers need not know the step). `load_run_result` opens it read-only; `RunResult` never copies the arrays.
- `app/api` is the service the visualiser talks to. A `RunRequest` (site stub plus model and store settings, including the root depth) and the inputs' write time hash to a run id; the same request on the same inputs is the same run, and a complete store is served without rerunning. Runs execute as a separate process (`execute_run`) so the service stays responsive. Readers never go past `days_written`.
- Routes: `GET /sites`, `POST /runs`, `GET /runs/{id}`, `GET /runs/{id}/terrain`, `GET /runs/{id}/moisture/{t}` (float32 bytes), `GET /runs/{id}/series`, `GET /runs/{id}/comparison` (scores against the site's observations, overall, per survey date and per station; 404 for a site without observations), `GET /runs/{id}/pairs` (every observation with the run's value at it, six float32 columns), `GET /soils/retention` (the book's retention curves per texture), `GET /soils/texture` (the USDA triangle on a grid, classified), `GET /soils/column` (one layered column's available water; query `textures`, `root_depth`, `model`). Start it with `python -m app.api.f.serve [port]` from the repo root in the `borevitz_lab` environment.

## Calibration

- `calibration/` chooses a site's settings from a grid and reports how the choice holds on observations it was not chosen on. `python -m calibration.f.calibrate_site <stub>` runs every configuration once (`evaluate_grid`, each a `run_configuration` keeping only the observed cells), stores what each says at every observation, then `cross_validate_grid` holds out each consecutive period of the record in turn. Results go to `$TERRASIM2_CALIBRATION/<stub>` or `.calibration/<stub>` (ignored by git); `--reuse` scores a stored grid again without running.
- A configuration is a `RunRequest`, prepared exactly as the service prepares it, except the start state: every cell starts at the mean content observed on the first survey date (`compute_initial_moisture`), which is what `docs/evaluation.md` did. `run_configuration`'s test reproduces the recorded Tarrawarra row.
- How each site is scored (root depth, which layers, averaged or not) is a `ScoringTarget` in `lookup_site_target`. The objective decides the choice: at Tarrawarra KGE prefers no aspect and NSE or the within-date correlation prefer aspect 2.
- `--step layered` calibrates `step_layered_bucket_model` against every probe depth within a 1 m root zone, each observation read over its own interval, with `root_scale` in the grid (a large finite value for even roots, never infinity). Results go to `<stub>_layered`. Run stores, the service and the visualiser do not carry layers yet.
- `--fit-offsets` concedes each sensor's level (one constant per station and depth, at least 30 pairs) before choosing, fitted on the training periods only. The offsets average 0.08 to 0.11 m³/m³ in size at MRI, Llara and SASMAS Stanley: the level is the larger part of the error there. KGE and NSE with offsets are not comparable with those without; read unbiased RMSE and per-station r.
- `redistribution_multiplier` (layered step, default 0) lets water move between layers below field capacity, up as well as down. Calibrated at the OzNet stations at 1, it is chosen at 24 of 37, raises the surface probes' r at every station and makes 0.60–0.90 m too dry; it does not help at Yanco. `docs/calibration.md` has the tables.
- On Gadi a grid runs as a job: `python -m gadi.f.submit_command --name ts2-cal-<site> --ncpus 8 --mem 32 --hours 1 --set TERRASIM2_CALIBRATION=<folder> -- python -m calibration.f.calibrate_site <stub> --workers 8`.

## Gadi

- `gadi/` runs the app on NCI Gadi. One PBS job on a compute node hosts the service and the viewer together; the laptop reaches the viewer through an ssh tunnel via a login node. `python -m gadi.f.start_app` on a login node submits the job (or reuses the live one named `ts2-app`) and prints the tunnel command; `python -m gadi.f.open_tunnel --user <nci user>` on the laptop finds the job and opens the tunnel.
- The job script is rendered from `PbsResources` and `AppEnvironment`, never hand-written; scripts and logs go to `.gadi/` (ignored by git) unless `TERRASIM2_GADI_JOBS` says otherwise.
- The environment is conda, `borevitz_lab` from `environment.yml`, not a venv. A login node kills the conda solve at about 4 GB, so `python -m gadi.f.build_environment` builds it in a `copyq` job, whose nodes reach the internet (an `express` job did not): `conda create` from the file's packages, or `conda install` into an environment that already exists, then the lab packages from their checkouts beside the repository.
- `gadi` imports nothing from `terrasim2`, `troi_ingest` or `app`, and nothing imports it; it starts the app by its commands.

## Python structure

- Python 3.12 or later. Use modern syntax directly (`X | None`, `tuple[int, int]`). No `from __future__ import annotations`.
- The Python package is `terrasim2/` at the repo root.
- All classes live in `terrasim2/k/`. All functions live in `terrasim2/f/`.
- One file is exactly one function or one class. The file name is the function name (`terrasim2/f/bucket_step.py` defines `bucket_step`) or the class name in snake case (`terrasim2/k/grid.py` defines `Grid`).
- Write as many small functions as needed. There is no `utils.py` or any file that bundles several functions together.
- A function may take class objects or other functions as inputs.
- Every physical quantity states its unit in the docstring entry for each parameter and attribute. No unit comments in code lines.
- Every function name is a verb, whether it is a free function in `f/` or a method on a class. `_field` is wrong; `_create_field` is right. `cell()` is wrong; `get_cell()` is right. The only exceptions are properties, which are nouns, and the test functions `t`, `t1`, `t2` and so on.

### Current tree

```
TerraSim2/
├── CLAUDE.md
├── environment.yml        # the borevitz_lab conda environment: Python 3.11, the model's, service's and ingest's packages, Node; lab packages installed from sibling checkouts
├── tests.py               # terrasim2 runner; --all, <file>, --watch (a: all, q: quit)
├── .tests_cache.json      # written by tests.py; per-file hash of last passing version
├── terrasim2/
│   ├── __init__.py
│   ├── k/
│   │   ├── __init__.py
│   │   ├── terrain_grid.py          # elevation, capacity, moisture arrays on 10 m cells
│   │   ├── cell_to_tile_map.py      # which tile (column of a coarse source) each cell reads; one per source lattice
│   │   ├── tile_series.py           # one variable's daily values, one column per tile; source-agnostic
│   │   ├── bucket_model_params.py   # frozen dataclass of the bucket step's tunables (stress_exponent)
│   │   ├── subsurface_bucket_params.py # frozen dataclass: stress_exponent, percolation_fraction (0 = impermeable base), rain_hours (sets the day's infiltration limit), lateral_multiplier (anisotropy of the downslope drainage; 1 = matrix), aspect_strength (demand follows solar_ratio to this power; 0 = off)
│   │   ├── layered_bucket_params.py # frozen dataclass: the subsurface step's five tunables plus root_scale (m, e-folding depth of root density; infinity = even), evaporation_depth (m, how deep the soil dries past wilting point; 0 = off) and redistribution_multiplier (times the matrix conductivity for Darcy flow between layers at any content; 0 = off)
│   │   ├── bucket_flux.py           # IntEnum: INFILTRATION=0, RUNOFF=1, EVAPORATION=2; axis-0 index of the bucket step's flux array
│   │   ├── routed_bucket_flux.py    # IntEnum: INFILTRATION=0, INFLOW=1, SURFACE_FLOW=2, RUNOFF=3, EVAPORATION=4; the routed step's flux axis
│   │   ├── subsurface_bucket_flux.py # IntEnum: INFILTRATION, INFLOW, SURFACE_FLOW, SUBSURFACE_LATERAL_FLOW, PERCOLATION, RUNOFF, EVAPORATION; the subsurface step's flux axis
│   │   ├── step_function.py         # Protocol: (moisture, soil_hydraulics, rain, pet, terrain_derivatives, params) -> (moisture (rows, cols), fluxes (n_fluxes, rows, cols))
│   │   ├── run_result.py            # dates, moisture_history (T, rows, cols), flux_history (T, n_fluxes, rows, cols) or None; arrays may be zarr, never copied
│   │   ├── run_store_params.py      # chunk_days, chunk_rows, chunk_cols, write_every_days, record_fluxes
│   │   ├── model_inputs.py          # grid + cell_map + rain + pet + meta + optional soil and root_depth, checked for consistency; FORMAT_VERSION
│   │   ├── soil_texture.py          # StrEnum of the 12 USDA textural classes, coarsest first; values as the book's tables spell them
│   │   ├── soil_conventions.py      # frozen dataclass: the suctions field capacity (-10 J/kg) and wilting point (-500 J/kg) are read at, calibrated against APSoil's measured limits; the book's -33/-1500 on request
│   │   ├── campbell_params.py       # frozen dataclass of Campbell's retention curve: theta_s, psi_e, b (book eq. 5.27); floats, or arrays for one curve per cell
│   │   ├── van_genuchten_params.py  # frozen dataclass of van Genuchten's curve: theta_s, theta_r, alpha, n; m = 1 - 1/n (book eq. 5.29)
│   │   ├── soil_layers.py           # a layered soil per tile of a coarse soil source: CellToTileMap, layer bounds, available fraction, texture and Campbell curve per layer, and the SoilConventions the fraction was read at; compute_capacity(root depth) -> mm per cell, compute_hydraulics(root depth) -> SoilHydraulics, compute_column(root depth) -> SoilColumn
│   │   ├── soil_hydraulics.py       # each cell's soil over the root depth as arrays: capacity always; k_sat, b, theta_s, theta_fc, theta_wp when a curve is known; require_conductivity(); free_capacity = (theta_s - theta_fc) x root depth, mm
│   │   ├── soil_column.py           # each cell's soil as the stack of layers the roots reach: bounds, and per layer capacity, k_sat, b, theta_s, theta_fc, theta_wp (L, rows, cols) and optionally psi_e; thickness, free_capacity, total_capacity; from_hydraulics() -> the one-layer column of a SoilHydraulics
│   │   ├── vegetation_thresholds.py # frozen dataclass: tree_low_min, tree_amplitude_max, the NDVI rule that tells trees from grass
│   │   ├── vegetation_map.py        # what grows on each cell: class_index (0 grass, 1 tree, -1 unknown) and the NDVI low, median, high it came from; FORMAT_VERSION; compute_fraction(class), compute_root_depth(depth per class, unknown depth) -> field, compute_crop_coefficient() -> Kc per cell from the low
│   │   ├── site_observations.py     # point measurements of volumetric water content on a grid's cells: dates, row, col, station, depth interval, vwc, n; FORMAT_VERSION; select_day, select_layer
│   │   └── terrain_derivatives.py   # what follows from a terrain's shape, each a cached property computed on first use: filled, downstream (-1 at outlets), slope, order, upslope_cells, flow_levels (the cells grouped so each group can be stepped at once), surface_slope and aspect (the ground's own tilt), solar_ratio (direct sun over a year relative to flat; needs the latitude given at construction)
│   └── f/
│       ├── __init__.py
│       ├── get_values_on_cells.py   # (map, series, day) -> (rows, cols) field; tiles as flat patches
│       ├── step_bucket_model.py     # one day of closed per-cell buckets: infiltrate, overflow, evaporate; no lateral flow
│       ├── step_routed_bucket_model.py # one day of buckets whose overflow cascades downhill within the day (cascade_downhill), recorded as SURFACE_FLOW; only outlets shed runoff
│       ├── step_subsurface_bucket_model.py # buckets with a free store between field capacity and saturation that drains downslope by Darcy at the Campbell conductivity of its content and percolates down by percolation_fraction; rain infiltrates up to K_s g rain_hours; surface excess and subsurface flow cascade downhill (cascade_downhill); what a cell passes on over the surface is recorded as SURFACE_FLOW
│       ├── step_layered_bucket_model.py # the subsurface step with the root zone as a stack of layers, state (L, rows, cols): rain fills from the top, each layer's free store drains downslope by its thickness and down into the layer below at K(theta) g, the bottom percolates by percolation_fraction, inflow is shared by room, evaporation by root share; with a redistribution_multiplier, redistribute_layer_water then moves water between layers below field capacity too; one layer is step_subsurface_bucket_model exactly; fluxes are column totals on SubsurfaceBucketFlux
│       ├── run_model.py             # (step, ModelInputs, params, folder=None, store_params) -> RunResult; one SoilHydraulics and one TerrainDerivatives per run; in memory, or blocks into a zarr store with flux_names in its attrs
│       ├── run_model_at_cells.py    # (step, ModelInputs, params, row, col) -> moisture (T, K) at chosen cells only; the same run as run_model, memory independent of the grid
│       ├── run_layered_model_at_cells.py # (ModelInputs, SoilColumn, moisture (L, rows, cols), LayeredBucketParams, row, col) -> moisture (T, L, K); how a layered run is read until the stores carry layers
│       ├── compute_layer_water_content.py # (moisture (.., L, rows, cols) mm, SoilColumn) -> theta m3/m3 per layer: theta_wp + moisture / thickness
│       ├── redistribute_layer_water.py  # (water (L, rows, cols) mm, SoilColumn with psi_e, multiplier) -> the water after a day of Darcy flow between adjacent layers on matric potential and gravity, geometric-mean conductivity, bounded by the amount that levels each pair; drainage below field capacity and capillary rise; column totals unchanged
│       ├── compute_root_fractions.py    # (bounds, root_scale) -> the share of the roots in each layer, exponential with depth; even when the scale is infinite
│       ├── create_run_store.py      # empty zarr group: moisture (T, rows, cols), fluxes (T, n, rows, cols), attrs dates/complete/flux_names/meta
│       ├── write_run_block.py       # write n consecutive days into the store
│       ├── load_run_result.py       # open a store read-only as a RunResult; refuses incomplete runs unless asked
│       ├── write_model_inputs.py    # ModelInputs -> folder (manifest.json, .npy arrays, .csv series, soil_*.npy when soil is present, soil_campbell.npy when it carries a curve, root_depth in the manifest)
│       ├── load_model_inputs.py     # (folder, root_depth=None) -> ModelInputs; refuses other FORMAT_VERSIONs; a root depth recomputes capacity from the soil layers and is recorded, else the manifest's
│       ├── lookup_campbell_params.py          # SoilTexture -> CampbellParams from the book's table 5.3
│       ├── compute_campbell_water_content.py  # (psi J/kg, CampbellParams) -> theta m3/m3; saturated at and above air entry
│       ├── lookup_van_genuchten_params.py     # SoilTexture -> VanGenuchtenParams from the book's table 5.4
│       ├── compute_van_genuchten_water_content.py  # (psi J/kg, VanGenuchtenParams) -> theta m3/m3; saturated at and above zero
│       ├── compute_available_water.py         # (curve, params, root depth m) -> mm: the available fraction times the depth
│       ├── compute_available_fraction.py      # (curve, params) -> theta at field capacity -33 minus theta at wilting point -1500 J/kg, m3/m3; arrays per cell
│       ├── compute_layer_thickness_in_depth.py # (layer bounds m, depth m or field) -> how much of each layer lies above the depth, (L,) or (L, rows, cols)
│       ├── compute_capacity_map.py            # (available fraction (L, rows, cols), layer bounds, root depth) -> mm per cell; the layered sum behind TerrainGrid.capacity
│       ├── classify_soil_texture.py           # (sand, silt, clay fractions) -> index into list(SoilTexture) by the USDA triangle rules; partitions the triangle
│       ├── compute_geometric_mean_diameter.py # (sand, silt, clay fractions) -> d_g in micrometres, book eq. 2.36
│       ├── estimate_campbell_params.py        # (d_g, theta_s) -> CampbellParams by the book's regressions, eqs. 5.36 and 5.37; array-valued per cell
│       ├── lookup_typical_fractions.py        # SoilTexture -> typical (sand, silt, clay) fractions from the book's table 2.4
│       ├── prepare_soil_layer.py              # (sand, silt, clay, bulk density kg/m3, SoilConventions) -> (available fraction, texture index, Campbell theta_s/psi_e/b) by the book's continuous route, the fraction read at the conventions; NaN-safe
│       ├── estimate_saturated_conductivity.py # (theta_s, psi_e, b) -> K_s kg s m-3 by book eq. 6.34
│       ├── lookup_saturated_conductivity.py   # SoilTexture -> K_s kg s m-3 from the book's table 6.1 (silt filled by eq. 6.34)
│       ├── compute_campbell_conductivity.py   # (theta, theta_s, b, K_s) -> K kg s m-3 by book eq. 6.35: K_s (theta/theta_s)^(2b+3)
│       ├── fill_pits.py                       # elevation -> elevation with depressions raised to their spill level plus a faint slope (priority flood)
│       ├── compute_flow_direction.py          # (elevation, cell size) -> (downstream flat index or -1, slope) by steepest descent to one of eight neighbours
│       ├── compute_flow_order.py              # (elevation, downstream) -> flat indices upstream before downstream; refuses non-descending directions
│       ├── compute_upslope_cells.py           # (downstream, order) -> cells draining through each cell, itself included
│       ├── compute_flow_levels.py             # (downstream, order) -> (cells, bounds): cells grouped by the longest flow path ending in each, so everything draining into a cell is in an earlier group
│       ├── cascade_downhill.py                # (excess, lateral, room, limit, downstream, cells, bounds) -> inflow, surface flow, runoff: the within-day cascade a level at a time, the same arithmetic as visiting cells in flow order
│       ├── compute_slope_aspect.py            # (elevation, cell size) -> the ground's tilt (radians) and the direction it faces (downslope, clockwise from north), by central differences
│       ├── compute_solar_ratio.py             # (slope, aspect, latitude, days, hours) -> direct clear-sky sun on the tilted ground over a year relative to flat, per cell; 1 on flat ground
│       ├── write_site_observations.py         # SiteObservations -> folder (manifest.json, observations.npz)
│       ├── load_site_observations.py          # folder -> SiteObservations; refuses other FORMAT_VERSIONs
│       ├── compute_water_content.py           # (moisture mm, SoilHydraulics) -> theta m3/m3 over the root depth: theta_wp + moisture / depth
│       ├── pair_run_with_observations.py      # (RunResult, SiteObservations, SoilHydraulics, days_available) -> modelled theta per observation, read in blocks of days; NaN outside the run
│       ├── score_pairs.py                     # (observed, modelled) -> n, means, bias, rmse, ubrmse, r, nse, kge; non-finite pairs dropped
│       ├── compute_crop_coefficient.py        # (NDVI, bare/full greenness, Kc at each) -> FAO-56 crop coefficient per cell, linear between bare ground (0.3) and a closed canopy (1.1); NaN through
│       ├── classify_vegetation.py             # (NDVI low, high, VegetationThresholds) -> int8 class per cell: tree where the low stays high and the swing is small, else grass, -1 unseen; VEGETATION_CLASSES
│       ├── write_vegetation_map.py            # VegetationMap -> folder (manifest.json, vegetation.npz)
│       ├── load_vegetation_map.py             # folder -> VegetationMap; refuses other FORMAT_VERSIONs or other classes
│       └── score_pairs_by_key.py              # the same per group of a key (date, station), keys sorted
├── data/
│   ├── dense_sites.csv    # one row per validation site: stub, bbox (WSEN), start, end; source of truth for site Trois
│   ├── dense_sites.md     # the same table with caveats and provenance
│   ├── oznet_sites.csv    # one row per OzNet station, the same columns; written by oznet.f.write_site_table; its inputs and observations are not committed
│   └── dev_sites/         # committed prepared inputs and observations, ~17 MB in all
│       ├── example/model_inputs/        # lab example region, January 2024
│       ├── esdale/model_inputs/         # one folder per site in data/dense_sites.csv ...
│       ├── esdale/vegetation/           # ... its vegetation map from a year of Sentinel-2 NDVI (every site) ...
│       ├── esdale/observations/         # ... and its observations where the compiled file has them (all but nerrigundah)
│       ├── llara/model_inputs/
│       ├── mri/model_inputs/
│       ├── sasmas_stanley/model_inputs/
│       ├── tarrawarra/model_inputs/
│       └── nerrigundah/model_inputs/
├── troi_ingest/           # Troi -> TerrainGrid on the Sentinel-2 grid; own k/, f/, tests.py; imports terrasim2 and the lab packages
│   ├── __init__.py
│   ├── tests.py           # own runner; PASS / SKIP / FAIL; --watch reruns a file on save (a: all, q: quit); cache in troi_ingest/.tests_cache.json
│   ├── k/__init__.py
│   └── f/
│       ├── compute_window.py    # bbox -> (row0, row1, col0, col1) on the 10 m EPSG:6933 lattice, fitted to the bbox
│       ├── load_elevation.py    # Troi -> elevation array on that window, from the Copernicus DEM store at troi.config
│       ├── compute_silo_tiles.py # bbox -> (tile_index, SILO points): cell centres snapped to SILO's 0.05 degree lattice
│       ├── compute_slga_tiles.py # (bbox, lat axis, lon axis) -> (tile_index, pixels): cell centres matched to the nearest SLGA 90 m pixel
│       ├── load_silo_series.py  # (Troi, grid, variable, name, units) -> (CellToTileMap, TileSeries) from the SILO store at troi.config
│       ├── load_rain.py         # load_silo_series with daily_rain, named "rain", mm
│       ├── load_pet.py          # load_silo_series with et_short_crop, named "pet", mm
│       ├── load_soil_layers.py  # (Troi, grid) -> SoilLayers from the SLGA store: clay, sand, silt, bulk density at six depths through prepare_soil_layer
│       ├── make_test_troi.py    # Troi for the example region with a throwaway registry; used by tests only
│       ├── ingest.py            # Troi -> ModelInputs in memory with soil layers; capacity at ROOT_DEPTH (0.3 m); provenance in meta
│       ├── ingest_to_disk.py    # Troi -> folder via write_model_inputs; skips when the manifest is current
│       ├── read_dense_sites.py  # data/dense_sites.csv -> list of site dicts (stub, bbox, start, end)
│       ├── make_site_troi.py    # stub -> Troi from the site table, under a given Config; another table with the same columns on request
│       ├── ingest_sites.py      # stubs -> {stub: folder}; `python -m troi_ingest.f.ingest_sites [stubs]` runs every site; `--table data/oznet_sites.csv` for another table's sites
│       ├── locate_points_on_window.py   # (lon, lat, bbox) -> (row, col, inside) on the bbox's Sentinel-2 window
│       ├── read_dense_observations.py   # (parquet sites, path) -> DataFrame of the compiled observation file's rows
│       ├── ingest_observations.py       # stub -> SiteObservations on the site's window: points located, dropped outside and counted, a station's readings averaged per day and depth; SITE_SOURCES maps stubs to the file's sites
│       ├── choose_reference_period.py   # (site start, end) -> the year of imagery a vegetation map is made from: the site's own last year within Sentinel-2's archive, else REFERENCE_YEAR (2023)
│       ├── load_ndvi_features.py        # (Troi, grid, start, end) -> NDVI low (p10), median, high (p90) and n_clear per cell from the Sentinel-2 cube, NaN under min_clear looks
│       ├── ingest_vegetation.py         # (stub, thresholds) -> VegetationMap: the reference period's features classified, provenance in meta
│       ├── ingest_site_vegetation.py    # stubs -> {stub: folder}; `python -m troi_ingest.f.ingest_site_vegetation [stubs]`; checks the shape against the committed inputs
│       ├── ingest_site_observations.py  # stubs -> {stub: folder}; `python -m troi_ingest.f.ingest_site_observations [stubs]`; checks the shape against the committed inputs
│       ├── ingest_oznet_observations.py # oznet_<code> -> SiteObservations: the station at its window's middle, one observation per calibrated soil moisture sensor and day, percent as a fraction
│       └── ingest_oznet_site_observations.py # stubs -> {stub: folder}; `python -m troi_ingest.f.ingest_oznet_site_observations [stubs]` writes {out_dir}/{stub}/observations
├── gadi/                  # run the app on NCI Gadi through PBS and reach it over an ssh tunnel; own k/, f/, tests.py (PASS/SKIP/FAIL, SKIP without PBS); standard library only, imports nothing of ours
│   ├── tests.py
│   ├── k/
│   │   ├── pbs_resources.py     # frozen dataclass: project, storage, name, queue, ncpus, mem_gb, jobfs_gb, walltime_hours; render_directives() -> the #PBS lines
│   │   ├── app_environment.py   # frozen dataclass: repo, conda_exe, jobs_dir, conda_env, troi_out_dir, troi_tmp_dir, api_port, viewer_port; list_paths()
│   │   ├── job_status.py        # job_id, state (queued | running | finished | unknown), host (the compute node), name
│   │   └── environment_spec.py  # frozen dataclass: a conda environment file's name, channels and package specifications
│   └── f/
│       ├── compute_storage_directive.py # paths -> "gdata/xe2+scratch/xe2": the mounts a job needs to see them
│       ├── render_app_script.py # (PbsResources, AppEnvironment) -> the job script: activate conda, service on loopback, viewer on every interface, end when either stops
│       ├── find_pbs_command.py  # qsub | qstat | qdel -> its path, on the path or in /opt/pbs/default/bin
│       ├── parse_job_statuses.py # `qstat -f -F json` output -> list of JobStatus
│       ├── read_job_status.py   # job id -> JobStatus through qstat -x; unknown when the scheduler has no such job
│       ├── find_job.py          # job name -> the user's running (else queued) job of that name, or None; takes qstat output fetched elsewhere
│       ├── submit_job.py        # (script, folder, name) -> job id; writes {folder}/{name}.pbs and runs qsub there
│       ├── stop_job.py          # job id -> qdel; False when there is nothing to stop
│       ├── wait_for_job_host.py # job id -> the node once running; raises if it finishes first or stays queued past the timeout
│       ├── build_tunnel_command.py # (node, ports, user, login host) -> ssh -N -L port:node:port user@gadi.nci.org.au
│       ├── read_app_environment.py # environment variables -> AppEnvironment (CONDA_EXE, TERRASIM2_CONDA_ENV, TERRASIM2_GADI_JOBS, TROI_OUTDIR, TROI_TMPDIR, ports)
│       ├── start_app.py         # `python -m gadi.f.start_app` on a login node: reuse or submit the app job, wait for its node, print the tunnel command
│       ├── open_tunnel.py       # `python -m gadi.f.open_tunnel --user <nci user>` on the laptop: find the running job over ssh and forward the viewer's port
│       ├── parse_environment_spec.py # environment.yml text -> EnvironmentSpec, without a YAML library; refuses a pip block
│       ├── read_conda_dirs.py   # conda executable -> the folders it keeps environments and packages in, which a build job must mount
│       ├── render_environment_script.py # (PbsResources, AppEnvironment, EnvironmentSpec, lab checkouts) -> the build job: conda create, or install into an existing environment, libmamba and the spec's channels only, then the lab packages editable; READY at the end
│       ├── build_environment.py # `python -m gadi.f.build_environment` on a login node: submit that job on copyq (1 core, 16 GB) unless one is live; LAB_REPOS names the checkouts
│       ├── render_command_script.py # (PbsResources, AppEnvironment, command, variables) -> a job that activates conda, exports the variables and runs the command from the repo
│       └── submit_command.py    # `python -m gadi.f.submit_command --name <job> --queue copyq --hours 10 --set NAME=VALUE -- <command>`: run any repo command as a job unless one of that name is live
├── oznet/                 # the OzNet (Murrumbidgee soil moisture network) archive: list it, download it, resumably, locate its stations and read their workbooks into daily series; own k/, f/, tests.py (SKIP when the server or the archive is not there); download needs the standard library only, reading needs xlrd and NumPy
│   ├── tests.py
│   ├── k/
│   │   ├── oznet_file.py        # frozen dataclass: site, station, year, period, url; is_core (the 38 stations with published coordinates), is_tower (the JAXA flux tower), select("core" | "tower" | "all"); get_local_path(root) mirrors the archive below webData
│   │   ├── station.py           # frozen dataclass: code, latitude, longitude (degrees), elevation (m), description; site (the catchment, from the code's letter)
│   │   ├── sensor.py            # frozen dataclass: variable (soil_moisture | suction | temperature | rainfall), depth_top, depth_bottom (m), units; is_calibrated (False for raw probe periods); to_dict, from_dict
│   │   └── station_series.py    # one station's daily means: code, dates, sensors, values (S, D), counts (readings behind each mean); FORMAT_VERSION; select_sensors(variable)
│   └── f/
│       ├── parse_manifest.py    # the server's jsonData.json -> list of OznetFile, the URL pulled from each entry's HTML anchor
│       ├── fetch_url.py         # url -> bytes by urllib, the URL percent-encoded first (the tower's folders have spaces); HTTPError carries the status
│       ├── fetch_manifest.py    # (stations selection) -> the files the server lists now
│       ├── download_file.py     # (OznetFile, root) -> fetched or already held; written to .part then renamed, so a cut-off download never looks complete
│       ├── download_files.py    # many files, WORKERS (12) connections at once since the server limits each to about 10 kB/s; failures reported, not fatal
│       ├── download_documents.py # the archive's five reports and the tower's variable table -> {root}/documentation/
│       ├── download_archive.py  # `python -m oznet.f.download_archive [--root | $OZNET_DIR] [--stations core|tower|all]`: download the selection's missing files and the documents, write {root}/manifest.json listing every file the server has and whether it is held; safe to rerun
│       ├── parse_station_page.py # a station's page on the OzNet site -> Station (position, elevation, description)
│       ├── download_stations.py # `python -m oznet.f.download_stations [--root | $OZNET_DIR]`: the 38 CORE_STATIONS' pages -> {root}/stations.json
│       ├── parse_column_header.py # a workbook column's name and units -> Sensor or None; depths from the name ("0-30cm", a point depth as a POINT_LENGTH interval about it)
│       ├── read_workbook.py     # one .xls -> (times, sensors, values (S, N)) from its "<n>min Data" sheet; the archive's missing codes (-99 and below) become NaN
│       ├── compute_daily_means.py # (times, values) -> (dates, means, counts) per calendar day, NaN ignored; a reading at midnight closes the day before
│       ├── read_station_series.py # (root, code) -> StationSeries of soil moisture and suction from every workbook the station has; unreadable workbooks skipped, moisture outside 0-100 % dropped
│       ├── write_station_series.py # StationSeries -> folder (manifest.json, series.npz)
│       ├── load_station_series.py # folder -> StationSeries; refuses other FORMAT_VERSIONs
│       ├── prepare_daily_series.py # `python -m oznet.f.prepare_daily_series [--root | $OZNET_DIR] [stations]`: every station's workbooks -> {root}/daily/<code>/
│       └── write_site_table.py  # `python -m oznet.f.write_site_table [--root | $OZNET_DIR]`: a model site per station (stub oznet_<code>, a window of 0.005 degrees about it, the span of its calibrated soil moisture) -> data/oznet_sites.csv, in dense_sites.csv's columns
├── calibration/           # choose a site's settings reproducibly and say how the choice holds on data it did not see; own k/, f/, tests.py; imports terrasim2 and app.api (RunRequest, prepare_inputs)
│   ├── tests.py
│   ├── k/
│   │   ├── scoring_target.py    # frozen dataclass: stub, root_depth, the observation layers scored, average_layers (one mean per station-day, complete days only); to_dict, from_dict
│   │   └── parameter_grid.py    # candidate values per RunRequest field; list_configurations() -> every combination as a dict; LAYERED_FIELDS (root_scale, evaporation_depth, redistribution_multiplier) may be gridded too, split_configuration separates them from the request's
│   └── f/
│       ├── lookup_site_target.py       # stub -> ScoringTarget; SITE_TARGETS records how docs/evaluation.md scored the five sites; with layered=True, LAYERED_SITE_TARGETS: a 1 m root zone and every probe depth in it, each on its own (mri, llara, sasmas_stanley); any oznet_<code> has both: 0-0.3 m for one store, the probes to 0.9 m for the layered step
│       ├── select_observations.py      # (SiteObservations, ScoringTarget) -> the observations scored, layers averaged per station-day when asked
│       ├── compute_initial_moisture.py # (observations, SoilHydraulics) -> start state mm: every cell at the first survey date's mean content, between empty and saturated
│       ├── run_configuration.py        # (RunRequest, observations, model_inputs folder) -> modelled content per observation, via run_model_at_cells
│       ├── run_layered_configuration.py # (RunRequest, observations, model_inputs folder, root_scale, evaporation_depth, redistribution_multiplier) -> the layered step's content per observation over the observation's own depth interval
│       ├── score_by_layer.py           # (observations, modelled) -> score_configuration's scores per depth interval, shallowest first
│       ├── score_configuration.py      # (observations, modelled) -> score_pairs' scores plus within_date_r (pattern in space) and per_station_r (timing), means over groups with enough pairs
│       ├── compute_objective_value.py  # (scores, objective) -> one number, larger better; OBJECTIVES; NaN ranks last
│       ├── split_dates_into_folds.py   # (dates, n_folds) -> the consecutive period each observation falls in
│       ├── cross_validate_grid.py      # (observations, modelled (C, N), n_folds, objective) -> the in-sample choice and scores beside the scores pooled from periods each held out of its own choice; fit_offsets moves each configuration onto every sensor's level first, fitted only on the observations chosen on
│       ├── fit_sensor_offsets.py       # (observations, modelled, fit indices, min_pairs) -> each observation's sensor's offset (mean observed minus modelled; a sensor is a station at a depth interval) and the table of sensors
│       ├── read_git_commit.py          # folder -> the checkout's commit, "+changes" when tracked files differ
│       ├── evaluate_grid.py            # (ScoringTarget, ParameterGrid, folder, step, workers) -> folder with observations/, modelled.npy (C, N) and grid.json; FORMAT_VERSION; step "layered" runs run_layered_configuration
│       ├── read_grid_results.py        # folder -> record, target, configurations, observations, modelled
│       ├── render_report.py            # report dict -> text: in-sample and held-out rows, the chosen settings, each period
│       ├── calibrate_site.py           # `python -m calibration.f.calibrate_site <stub> [--set name=v1,v2] [--objective kge] [--folds 4] [--workers N] [--reuse]`: evaluate_grid then cross_validate_grid; writes report.json and report.txt; DEFAULT_VALUES is the 504-configuration grid; `--step layered` uses the layered target, writes to <stub>_layered and reports by depth; `--fit-offsets` chooses and scores with sensor offsets and keeps the unadjusted scores beside them; `--sites-root <folder>` reads <stub>/model_inputs and <stub>/observations from there
│       └── calibrate_sites.py          # `python -m calibration.f.calibrate_sites [stubs | --table <site table>] --out <folder> ...`: calibrate_site per site into {folder}/{stub}, a site that cannot be calibrated skipped; summary.json and summary.txt, one row per site
└── app/                   # the visualiser and the service it talks to
    ├── api/               # Python service: own k/, f/, tests.py (PASS/SKIP/FAIL, --watch); imports terrasim2
    │   ├── k/run_request.py        # pydantic RunRequest: stub, step (bucket | routed | subsurface), stress_exponent, initial_fullness, root_depth, percolation_fraction, rain_hours, lateral_multiplier, aspect_strength, cover_strength, tree_root_depth (optional), write_every_days, chunk_days, record_fluxes
    │   └── f/
    │       ├── compute_run_id.py   # (RunRequest, inputs key) -> "{stub}-{12 hex}"; same request on the same inputs, same id
    │       ├── read_inputs_key.py  # model_inputs folder -> "v{version}@{written_at}", so a store from older inputs is never served
    │       ├── find_inputs.py      # stub -> model_inputs folder, searching roots in order (data/dev_sites by default)
    │       ├── prepare_inputs.py   # (RunRequest, model_inputs folder) -> ModelInputs ready to run: the request's root depth (or field), demand factor and start fullness
    │       ├── build_step_params.py # RunRequest -> the parameter object its step takes
    │       ├── execute_run.py      # the worker: prepare_inputs + build_step_params -> run_model with the requested step into a store; STEPS maps a step name to its function and flux enum; also `python -m app.api.f.execute_run`
    │       ├── launch_run.py       # start execute_run as a subprocess; writes request.json and worker.log beside the store
    │       ├── read_run_status.py  # store -> missing | running | complete, days_written, shape, dates
    │       ├── read_moisture_day.py # store, t -> float32 bytes; refuses days not yet written
    │       ├── read_terrain.py     # (model_inputs, root_depth or field, vegetation folder) -> elevation, capacity and free capacity at that root depth, upslope cell counts (via TerrainDerivatives) and the vegetation classes when a map is given, in the visualiser's JSON shape
    │       ├── read_series.py      # grid-mean daily rain, pet, moisture and the fluxes named in the store for the days written
    │       ├── find_observations.py # stub -> observations folder, searching the same roots as find_inputs
    │       ├── read_comparison.py  # (model_inputs, observations, store, root_depth) -> scores overall, by date (with the run's day index) and by station, layers, stations; NaN as null
    │       ├── find_vegetation.py  # stub -> vegetation folder or None, searching the same roots as find_inputs
    │       ├── compute_root_depth_field.py # (RunRequest, roots) -> one depth, or a field by vegetation class when the request names a tree depth and the site has a map
    │       ├── compute_demand_factor.py    # (RunRequest, roots) -> None, or (the map's crop coefficient / its grid mean) ** cover_strength per cell (1 where unseen) when the request gives a strength and the site has a map
    │       ├── read_pairs.py       # the same pairing as float32 bytes: t, row, col, station, observed, modelled columns
    │       ├── compute_retention_curves.py # both book curves for the 12 textures over a log suction grid, with theta at FC and WP and mm per m
    │       ├── compute_texture_triangle.py # the triangle on a 1 percent grid: class, d_g, estimated psi_e and b per point, plus table 2.4's typical soils
    │       ├── compute_soil_column.py      # (6 textures, root depth, model) -> per-layer fraction, thickness in roots and mm on SLGA's depth intervals, plus the total, read at the model's SoilConventions (served too)
    │       ├── create_app.py       # FastAPI routes over the above; takes runs_root and inputs_roots
    │       └── serve.py            # `python -m app.api.f.serve [port]`: runs under {troi out_dir}/terrasim2_runs
    └── visualiser/        # Next.js + TypeScript; see App structure
        ├── package.json   # scripts: dev, dev:all (service + next together), build, lint, test, test:changed
        ├── next.config.ts # rewrites /api/* to the service (TERRASIM2_API_URL, default http://127.0.0.1:8000)
        ├── scripts/dev.mjs # starts `python -m app.api.f.serve` and `next dev`; stops both together
        ├── vitest.config.mts
        ├── public/terrain/sample.json         # synthetic 40x40 hill; replaced by Python output later
        └── src/
            ├── api/                           # the only place fetch is called; one wrapper per route, tests in api.test.ts
            │   ├── fetchSites.ts, startRun.ts, fetchRunStatus.ts, fetchTerrain.ts, fetchMoistureDay.ts, fetchRunSeries.ts, fetchRunComparison.ts, fetchRunPairs.ts (null on 404), fetchRetentionCurves.ts, fetchTextureTriangle.ts, fetchSoilColumn.ts
            ├── app/
            │   ├── layout.tsx                 # root html, fonts, metadata
            │   ├── page.tsx                   # renders <TerrainViewer url="/terrain/sample.json" />
            │   ├── runs/page.tsx              # renders <RunViewer />
            │   ├── soils/page.tsx             # renders <RetentionViewer />, <TextureTriangleViewer />, <SoilColumnViewer />
            │   └── globals.css
            ├── c/                             # every .tsx has a .test.tsx beside it
            │   ├── TerrainViewer.tsx          # fetches via useTerrainGrid, shows status/error, loads scene client-only
            │   ├── TerrainViewer.module.css
            │   ├── TerrainScene.tsx           # Canvas, camera frame, lights, OrbitControls, TerrainSurface; optional moisture, colourBy, observation markers and bucket columns, the surface translucent over the columns
            │   ├── ObservationMarkers.tsx     # one instanced mesh of spheres above the surface from a MarkerSet; must sit inside a Canvas
            │   ├── BucketColumns.tsx          # the soil columns under the surface from a BucketSet, three instanced boxes: a translucent shell, the plant store's water, the free store's water; must sit inside a Canvas
            │   ├── TerrainSurface.tsx         # the mesh; must sit inside a Canvas; vertex colours always on: moisture when given (absolute, or stretched over the day with colourBy="relative"), capacity, drainage or vegetation with colourBy="capacity", "upslope" or "vegetation", over fullCapacity when given; else an earth tone (switching the material mode after it has drawn leaves it white); an opacity below 1 draws it translucent
            │   ├── RunViewer.tsx              # site picker, model select, root depth, tree root depth and cover fields, percolation, rain-hours, lateral-multiplier and aspect fields for the subsurface model, run button, status, colour-by select (moisture, moisture stretched over the day, capacity, drainage, and vegetation when the site has a map) with a legend; follows the newest day while running, scrubs when complete; for a site with observations, an observations select (hidden, observed content, model minus observed, sensors in red) that puts the day's markers on the terrain, and the ComparisonView below the chart; a buckets select (hidden, each cell, 5 × 5, 10 × 10 cells) that hangs the soil columns under the surface, filled by the shown day, and for a subsurface run a store select (both, plant store, free store)
            │   ├── RunViewer.module.css
            │   ├── ComparisonView.tsx         # what was paired and how the run is read, the whole-run scores, then ComparisonTable beside ScatterChart
            │   ├── ComparisonView.module.css
            │   ├── ComparisonTable.tsx        # the whole run then a row per survey date: n, observed and modelled means, bias, rmse, r; the shown day's row highlighted, click to seek
            │   ├── ComparisonTable.module.css
            │   ├── ScatterChart.tsx           # visx: modelled against observed with the 1:1 line; the shown day in full, the rest faded; thinned past MAX_POINTS; hover reads a point
            │   ├── ScatterChart.module.css
            │   ├── DayScrubber.tsx            # play/pause, day slider, date; a locked progress bar until the run completes
            │   ├── DayScrubber.module.css
            │   ├── SeriesChart.tsx            # two visx panels: stored mm as a line; fluxes mm/day as bars from zero (rain with inflow stacked up, evaporation + runoff + subsurface lateral flow + percolation stacked down, demand and surface flow outlined); marker, hover legend, click to seek, drag to zoom, double click to reset
            │   ├── SeriesChart.module.css
            │   ├── SeriesPanel.tsx            # one panel: y axis (|values|), grid rows, bar groups up/down from zero with optional outline, lines, marker; parent owns the SVG
            │   ├── RetentionViewer.tsx        # fetches the book's curves via useRetentionCurves, caption, status/error, then RetentionChart
            │   ├── RetentionViewer.module.css
            │   ├── RetentionChart.tsx         # one line per texture over a log suction axis with FC and WP marked; bars of mm per m per model; radio picks the model; hover highlights a texture in lines, bars and table
            │   ├── RetentionChart.module.css
            │   ├── TextureTriangleViewer.tsx  # fetches the classified triangle via useTextureTriangle, caption, status/error, then TextureTriangle
            │   ├── TextureTriangleViewer.module.css
            │   ├── TextureTriangle.tsx        # the USDA triangle as a dot per grid composition coloured by class, class names at centroids, table 2.4 soils ringed; pointer reads the nearest composition; hovering a class dims the rest
            │   ├── TextureTriangle.module.css
            │   ├── SoilColumnViewer.tsx       # a texture picker per SLGA layer, a root depth slider and a model radio; fetches via useSoilColumn, then SoilColumnChart
            │   ├── SoilColumnViewer.module.css
            │   ├── SoilColumnChart.tsx        # depth down the page, a bar per layer as wide as its available fraction, solid within the roots and faded below; total mm as the headline, a table of layers
            │   └── SoilColumnChart.module.css
            ├── f/                             # every .ts has a .test.ts beside it
            │   ├── buildTerrainMesh.ts        # TerrainGrid -> vertex positions and triangle indices
            │   ├── createTerrainGeometry.ts   # TerrainGrid -> Three.js BufferGeometry with normals
            │   ├── frameTerrainCamera.ts      # TerrainGrid -> camera target, position, near, far
            │   ├── parseTerrainGrid.ts        # JSON -> TerrainGrid (elevation, optional capacity, upslope_cells, and vegetation with its classes)
            │   ├── parseRunStatus.ts          # service status JSON -> RunStatus
            │   ├── parseRunSeries.ts          # service series JSON -> RunSeries
            │   ├── decodeMoistureDay.ts       # float32 bytes -> Float32Array for one day
            │   ├── mapMoistureToColour.ts     # fullness 0..1 -> sequential blue, light (dry) to dark (wet); NaN -> grey
            │   ├── computeVertexColours.ts    # moisture + capacity -> RGB per vertex
            │   ├── computeVegetationColours.ts # vegetation class per cell -> RGB per vertex: grass yellow, tree green, unknown grey; VEGETATION_COLOURS for legends
            │   ├── computeChartExtent.ts      # RunSeries -> y-axis tops for the moisture and flux panels
            │   ├── computeCapacityColours.ts  # capacity per cell -> RGB per vertex on the ramp, scaled by the largest finite capacity; NaN -> grey
            │   ├── computeRelativeMoistureColours.ts # one day's moisture stretched over its own range -> RGB per vertex, so a small spatial spread still shows
            │   ├── computeUpslopeColours.ts   # upslope cell counts -> RGB per vertex on the ramp over log(count); ridges light, channels dark
            │   ├── computeFiniteRange.ts      # {min, max} of the finite values, or null
            │   ├── createUniformColours.ts    # one RGB repeated per vertex, the colour attribute's layout
            │   ├── pickDay.ts                 # x pixel within a plot -> nearest day index, within an optional visible range
            │   ├── clampDayRange.ts           # requested span -> valid visible range inside the run, at least a week wide
            │   ├── parseRetentionCurves.ts    # service retention JSON -> RetentionCurves; both models must list the same textures in order
            │   ├── mapTextureToColour.ts      # (index, count, scheme) -> css rgb on the blue ramp; sand to clay runs light to dark on a light surface, mid to lightest on a dark one
            │   ├── parseTextureTriangle.ts    # service texture JSON -> TextureTriangle; columns must line up and classes must index the texture list
            │   ├── projectTernary.ts          # (sand, silt, clay) -> {x, y} in a unit triangle: sand at (0, 0), silt at (1, 0), clay at the apex
            │   ├── invertTernary.ts           # {x, y} -> fractions; negative outside the triangle
            │   ├── parseSoilColumn.ts         # service column JSON -> SoilColumn; one layer per bound interval
            │   ├── parseScores.ts             # snake_case score fields -> Scores, finite numbers or null
            │   ├── parseRunComparison.ts      # service comparison JSON -> RunComparison
            │   ├── decodeRunPairs.ts          # float32 bytes, six columns -> RunPairs
            │   ├── mapErrorToColour.ts        # modelled minus observed over ±scale -> RGB on the diverging ramp: red dry, grey zero, blue wet; NaN -> grey
            │   ├── selectPairsOnDay.ts        # (pairs, t) -> indices observed on that day
            │   ├── computeComparisonRanges.ts # pairs -> the observed {min, max} and the largest |error|, the marker colour scales fixed over the run
            │   ├── buildObservationMarkers.ts # (grid, pairs, t, mode, ranges) -> MarkerSet: a sphere per observation of the day at its cell, lifted above the surface, coloured by mode
            │   ├── buildBucketColumns.ts      # (grid, day's moisture, block, withFreeStore) -> BucketSet: one column per block of cells, as deep as the block's total capacity on a shared scale, the plant and free stores filled by the day's water
            │   ├── selectBucketStore.ts       # (BucketSet, store) -> the set with only the plant store or only the free store drawn, depths on the same scale
            │   └── readPositiveInteger.ts
            ├── h/
            │   ├── useTerrainGrid.ts          # fetch + parse a terrain JSON by url
            │   ├── useRun.ts                  # start a run, poll while it writes, cache days, expose the newest day
            │   ├── usePlayback.ts             # the scrubber's day (null = follow newest) and play timer
            │   ├── useRunSeries.ts            # the run's grid-mean series, refetched as days are written
            │   ├── useRetentionCurves.ts      # fetch the book's curves once on mount
            │   ├── useColourScheme.ts         # "light" | "dark" from prefers-color-scheme, following changes; light on the server
            │   ├── useTextureTriangle.ts      # fetch the classified triangle once on mount
            │   ├── useSoilColumn.ts           # refetch a column as its textures, root depth or model change; keeps the last column on a failure
            │   └── useRunComparison.ts        # the run's comparison and pairs, refetched as days are written; both null for a site without observations
            └── t/
                ├── TerrainGrid.ts             # rows, cols, cellSize, elevation, capacity?, freeCapacity?, upslopeCells?, vegetation? with vegetationClasses?
                ├── TerrainMesh.ts
                ├── RunRequest.ts              # mirrors app/api RunRequest, camelCase, with rootDepth, treeRootDepth (null for the same depth everywhere), percolationFraction, rainHours, lateralMultiplier, aspectStrength, coverStrength
                ├── RunStatus.ts
                ├── RunSeries.ts               # dates, rain, pet, moisture; optional infiltration, runoff, evaporation, inflow, surfaceFlow, subsurfaceLateralFlow, percolation
                ├── CurveModel.ts              # "campbell" | "van_genuchten", and CURVE_MODELS in that order
                ├── TextureCurve.ts            # texture, theta per suction, thetaFc, thetaPwp, availableWater mm per m
                ├── RetentionCurves.ts         # suction, fieldCapacity, wiltingPoint, models: per-model TextureCurve lists
                ├── ColourScheme.ts            # "light" | "dark"
                ├── ColourBy.ts                # "moisture" | "relative" | "capacity" | "upslope" | "vegetation" | "earth": what the terrain surface's colour encodes; earth is the plain tone, for when the buckets carry the water
                ├── TextureTriangle.ts         # textures, step, point columns (sand, silt, clay %, texture index, diameter, psiE, b), typical soils
                ├── SoilColumn.ts              # textures, layerBounds, rootDepth, model, layers (top, bottom, texture, fraction, thicknessInRoots, mm), total
                ├── Scores.ts                  # n, observedMean, modelledMean, bias, rmse, ubrmse, r, nse, kge; null where unscorable
                ├── RunComparison.ts           # daysWritten, nPoints, nPaired, rootDepth, layers, stations, overall, byDate (date, t), byStation
                ├── RunPairs.ts                # parallel Float32Array columns: t, row, col, station, observed, modelled
                ├── MarkerSet.ts               # count, positions (3 per marker, m), colours (RGB per marker), radius (m)
                ├── BucketSet.ts               # count, block, size (m), tops (3 per column, m), plantDepth and freeDepth (m), plantFill and freeFill (0..1)
                ├── BucketStore.ts             # "both" | "plant" | "free": which store the bucket columns draw
                └── MarkerMode.ts              # "none" | "observed" | "error" | "sensors": what the observation markers encode; sensors is the day's points in one plain red
```

### Tests

- Every function file and every class file defines a `t()` function that tests the unit in that file.
- `t()` may be split into `t1()`, `t2()`, `t3()` and so on for tooling. `t()` calls them in order. Each raises `AssertionError` on failure. `t()` returns nothing on success.
- `tests.py` at the repo root is the test runner. It finds files in `terrasim2/k/` and `terrasim2/f/` that were edited since they last passed, imports each one, and calls its `t()`. It reports pass or fail per file.
- `tests.py` tracks edits with a cache of per-file content hashes. A file's hash is recorded only when its `t()` passes. `tests.py --all` runs every file regardless. `tests.py <file>` runs just that file.
- `tests.py --watch` keeps running: it reruns a file's `t()` in a fresh subprocess whenever that file is saved, `a` runs every file, `q` quits.

## App structure

- `app/` holds two programs: `app/visualiser/`, the Next.js + TypeScript viewer, and `app/api/`, the Python service it talks to. The terrain renders as a 3D mesh with orbit controls via Three.js.
- `app/visualiser/src/c/` holds components, one per file, file named after the component.
- `app/visualiser/src/f/` holds pure functions, one per file, same rules as the Python `f/`. No React, no browser APIs.
- `app/visualiser/src/h/` holds hooks, one per file, each named `useSomething`.
- `app/visualiser/src/t/` holds types shared by more than one file, one type per file, file named after the type. A type used by a single file stays in that file.
- `app/visualiser/src/app/` is the Next.js routing folder. Pages compose components and hold no logic.
- Function names are verbs here too. Components and hooks are the exceptions: a component is a noun, a hook is `use` plus a noun.
- Charts are built with visx: scales, axes and marks as React components in SVG, so every chart is ordinary components styled with the app's CSS and tested like any other component. Scale and data-shaping logic lives in `f/` as pure functions. No canvas charting library.
- The visualiser talks only to `app/api`, through `/api/*` on its own origin, which Next.js rewrites to the service's port. `src/api/` is the only place `fetch` is called.

### Tests

- Every file in `c/`, `f/` and `h/` has a test file beside it with the same name and a `.test.ts` or `.test.tsx` suffix. This is the app's equivalent of `t()`; tests stay out of the source file so they stay out of the browser bundle.
- Pure functions are tested against hand-computed outputs. Components are rendered in a test DOM and asserted on. The 3D scene is asserted on its scene graph, not on pixels.
- Vitest is the runner. `vitest --changed` runs only tests for files edited since the last commit, the counterpart of `tests.py`.
