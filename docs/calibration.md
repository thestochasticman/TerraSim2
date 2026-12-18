# Calibration

<!-- nav -->
← [Evaluation](evaluation.md) · [Index](README.md) · [Ingest](ingest.md) →
<!-- /nav -->

`calibration/` chooses a site's settings from a grid of configurations and reports how the choice holds on observations it was not chosen on. It replaces the out-of-repository scripts behind [Evaluation](evaluation.md): every number on this page can be regenerated with the commands below.

## What it does

1. **Target.** A `ScoringTarget` says how a site is scored: the model's root depth, which observation layers are compared, and whether they are averaged per station-day. `lookup_site_target` holds the five sites' targets, as the Evaluation page's Method table records them. `select_observations` applies one.
2. **Grid.** A `ParameterGrid` gives candidate values per `RunRequest` field. `calibrate_site`'s default is the set of values the Evaluation page lists as tried by hand, now run in full: lateral multiplier {1, 3, 10, 30} × aspect strength {0, 1, 2} × percolation fraction {0, 0.01, 0.05, 0.2, 0.5, 1} × cover strength {0, 0.5, 1, 2, 4, 6, 8}, 504 configurations.
3. **Runs.** `evaluate_grid` runs each configuration once (`run_configuration`). The inputs are prepared as the service prepares them (`app.api.f.prepare_inputs`). The start state is not the request's `initial_fullness`: every cell starts at the mean content observed on the first survey date (`compute_initial_moisture`), as the Evaluation page's runs did. Only the observed cells are kept (`run_model_at_cells`), so memory does not grow with the grid.
4. **Stored.** The folder holds the observations scored, `modelled.npy` (configuration × observation, m³/m³) and `grid.json` (target, values, configurations, the inputs' key, the repository's commit). Scoring, choosing and holding out are then repeatable without running anything (`--reuse`).
5. **Held-out test.** `cross_validate_grid` cuts the record's survey dates into consecutive periods. For each period it chooses the configuration with the best objective on the other periods and scores it on the held-out one. The held-out values pooled over the periods give one set of scores, none of it used to choose the configuration behind it. Beside it stands the in-sample result: the best configuration over the whole record, scored on the whole record.

Scores are `score_pairs`' (bias, RMSE, unbiased RMSE, r, NSE, KGE), plus the mean correlation within a survey date over dates with at least 20 pairs (the pattern in space) and within a station over stations with at least 30 pairs (timing).

## Running it

```
# from the repository root, in the borevitz_lab environment
python -m calibration.f.calibrate_site tarrawarra --workers 4
python -m calibration.f.calibrate_site mri --set aspect_strength=0,1 --set percolation_fraction=0,0.01
python -m calibration.f.calibrate_site tarrawarra --reuse --objective nse --folds 3

# on Gadi, as a job
python -m gadi.f.submit_command --name ts2-cal-esdale --ncpus 8 --mem 32 --hours 1 \
    --set TERRASIM2_CALIBRATION=<folder> -- python -m calibration.f.calibrate_site esdale --workers 8
```

Results go to `$TERRASIM2_CALIBRATION/<stub>`, or `.calibration/<stub>` in the repository (ignored by git): the grid's files, `report.json` and `report.txt`.

## Agreement with the recorded evaluation

Run with the recorded settings, the harness gives the Evaluation page's rows:

| Site | Recorded | Harness, 7 December 2026 |
|---|---|---|
| Tarrawarra (aspect 2, percolation 0.01) | bias +0.001, NSE 0.59, KGE 0.73, within-date r 0.42 | bias +0.001, NSE 0.588, KGE 0.732, within-date r 0.424 |
| Esdale (aspect 2, percolation 0.5, cover 4) | bias +0.025, NSE 0.45, KGE 0.72, within-date r 0.33 | bias +0.025, NSE 0.451, KGE 0.722, within-date r 0.328 |
| MRI (percolation 0; aspect 0 and 1 score the same) | bias −0.025, NSE 0.30, KGE 0.62, per-station r 0.74 | bias −0.025, NSE 0.30, KGE 0.62, per-station r 0.74 |

The Tarrawarra row is asserted in `run_configuration`'s test. The Llara and SASMAS Stanley rows were not recorded with one setting and were not compared.

## Results on 7 December 2026

Full default grid except at MRI, objective KGE, four periods. Run on Gadi from the working tree at commits `24d11de` (Tarrawarra) and `09a69d3` (the others; the calibration code is the same at both).

| Site | Observations | In sample: KGE, NSE, bias | Held out: KGE, NSE, bias | Configurations chosen by the four periods |
|---|---|---|---|---|
| Tarrawarra | 8,644 | 0.819, 0.573, +0.031 | 0.489, 0.130, −0.024 | 4 different |
| Esdale | 560 | 0.722, 0.451, +0.025 | 0.717, 0.413, +0.025 | 4 different |
| Llara | 27,448 | 0.303, 0.052, +0.018 | 0.299, 0.061, +0.016 | 3 different |
| SASMAS Stanley | 2,766 | 0.418, −0.726, +0.056 | 0.414, −0.822, +0.059 | 3 different |
| MRI (48 configurations) | 5,420 | 0.634, 0.319, −0.024 | 0.634, 0.319, −0.024 | 2 different |

Chosen in sample:

- **Tarrawarra:** lateral 1, aspect 1, percolation 0, cover 0.
- **Esdale:** lateral 1, aspect 2, percolation 0.5, cover 4, the setting recorded on the Evaluation page.
- **Llara:** lateral 1, aspect 0, percolation 0, cover 8.
- **SASMAS Stanley:** lateral 30, aspect 2, percolation 0.01, cover 6.
- **MRI:** lateral 10, aspect 1, percolation 0, cover 0, on a reduced grid; see the note under Limitations.

What the results say:

- **Tarrawarra's in-sample scores do not hold.** Held out, KGE falls from 0.82 to 0.49 and NSE from 0.57 to 0.13. Each period chose a different configuration, and the sign of the bias changes. The record is 19 survey dates over 14 months, so a held-out period is a season the others do not cover.
- **The objective decides the choice at Tarrawarra.** KGE prefers percolation 0 with aspect 1 (bias +0.031, within-date r 0.36). The recorded setting, aspect 2 with percolation 0.01, has a smaller bias (+0.001), a higher NSE (0.588) and a higher within-date r (0.42), and a lower KGE (0.732).
- **Esdale, Llara and SASMAS Stanley change little when held out,** though the periods still chose different configurations. Their top-ranked configurations score within 0.001 KGE of each other, so the differences among the chosen settings (lateral 1, 3 or 10 at Esdale; cover 6 or 8 at Llara) are not resolved by the data.
- **Llara and SASMAS Stanley stay poor under every configuration.** The best of 504 gives NSE 0.05 at Llara and −0.73 at SASMAS Stanley, where the bias is +0.056. This agrees with the Evaluation page's reading that the soil input or the sensors limit these sites, not the settings.
- **Settings at the edge of the grid.** Llara chose the largest cover strength tried (8) and SASMAS Stanley the largest lateral multiplier (30). The grid does not bound them.

## Layered step

`--step layered` calibrates `step_layered_bucket_model` ([Process steps](process-steps.md#layered-step-step_layered_bucket_model)). Three things differ:

- **Target.** `lookup_site_target(stub, layered=True)` gives a 1.0 m root depth and every probe depth within it, not averaged: MRI 0.05–0.15, 0.25–0.35, 0.45–0.55 and 0.75–0.85 m; Llara nine probes from 0.05–0.15 to 0.85–0.95 m; SASMAS Stanley 0–0.3, 0–0.6 and 0–0.9 m. Tarrawarra and Esdale have no layered target.
- **Reading.** `run_layered_configuration` reads the run at each observation over the observation's own depth interval (`compute_interval_water_content`). Every layer starts at the first survey date's mean content.
- **Grid.** `root_scale` joins the grid as a value that is not a `RunRequest` field (so may `evaporation_depth` and `redistribution_multiplier`). Use a large finite value such as 100 for even roots; infinity cannot be written to `report.json`. The report adds the in-sample choice's scores per depth (`score_by_layer`). Results go to `<stub>_layered`.

```
python -m calibration.f.calibrate_site llara --step layered --set percolation_fraction=0,0.01,0.05,0.2,1 \
    --set cover_strength=0,4 --set root_scale=0.1,0.3,100 --workers 16
```

Results on 7 December 2026, objective KGE, four periods, lateral 1 and aspect 0 throughout. Llara and SASMAS Stanley: percolation {0, 0.01, 0.05, 0.2, 1} × cover {0, 4} × root scale {0.1, 0.3, 100}, 30 configurations. MRI: percolation {0, 0.05, 1} × root scale {0.1, 0.3, 100}, 9 configurations.

| Site | Observations | In sample: KGE, NSE, bias | Held out: KGE, NSE, bias | Chosen in sample |
|---|---|---|---|---|
| MRI | 110,844 | 0.482, 0.232, +0.002 | 0.482, 0.232, +0.002 | percolation 0, root scale 0.3 |
| Llara | 251,001 | 0.161, −0.009, +0.043 | 0.148, −0.111, +0.030 | percolation 0.01, cover 4, root scale 0.1 |
| SASMAS Stanley | 8,936 | 0.131, −0.328, +0.056 | 0.105, −0.198, +0.049 | percolation 0.2, cover 4, root scale 0.1 |

The in-sample choice by depth (bias, NSE, per-station r):

| Site | Shallowest | Deepest |
|---|---|---|
| MRI | 0.05–0.15 m: −0.024, 0.36, 0.67 | 0.75–0.85 m: +0.045, −0.09, 0.65 |
| Llara | 0.05–0.15 m: −0.006, 0.19, 0.66 | 0.85–0.95 m: +0.057, −0.09, 0.16 |
| SASMAS Stanley | 0–0.3 m: +0.057, −0.62, 0.63 | 0–0.9 m: +0.108, −2.66, 0.30 |

What the results say:

- **MRI is the one site where the layered step holds up.** All four periods chose the same configuration. Timing holds to 0.85 m (per-station r 0.65 to 0.74 at every depth) while NSE falls from 0.36 at the surface to −0.09 at 0.75–0.85 m, where the model is 0.045 too wet.
- **Llara loses its timing with depth.** Per-station r falls from 0.66 at 0.05–0.15 m to 0.16 at 0.85–0.95 m, and the bias grows from −0.006 to between +0.03 and +0.09 below 0.35 m.
- **Deep layers are too wet at all three sites.** A deep layer loses water only to the roots' share there and, when above field capacity, to drainage; nothing draws water back up.
- **The root scale sits at the grid's edge at Llara and SASMAS Stanley** (0.1 m, the smallest tried), so it is not bounded.
- **The numbers are not comparable with the one-store table above.** These score every probe separately to 1 m; those score one average over 0.3 m.

## Sensor offsets

`--fit-offsets` gives every sensor (one station at one depth interval) one constant, the mean of observed minus modelled, before configurations are compared (`fit_sensor_offsets`). A probe's level carries its own calibration and the soil around it, while the model's soil comes from a 90 m map, so a constant difference between them says little about how the water moves.

- The offsets are fitted only on the observations a choice is made on: the other periods for a held-out period, the whole record in sample. A held-out period is scored with offsets it had no part in.
- A sensor needs 30 pairs to be given one. Tarrawarra's and Esdale's survey points have fewer, so the option changes nothing there.
- The report keeps the chosen configuration's scores without offsets ("no offsets"), the table of offsets, and the by-depth scores unadjusted, so the level error stays in view.

```
python -m calibration.f.calibrate_site llara --step layered --reuse --fit-offsets --out <another folder>
```

Results on 7 December 2026, the grids above scored again (KGE, four periods). Each cell is KGE, NSE, unbiased RMSE.

| Site and step | Sensors | Mean size of offset | No offsets, held out | Offsets, in sample | Offsets, held out |
|---|---|---|---|---|---|
| MRI, one store | 4 | 0.097 | 0.634, 0.319, 0.104 | 0.857, 0.712, 0.069 | 0.822, 0.644, 0.077 |
| Llara, one store | 32 | 0.079 | 0.299, 0.061, 0.135 | 0.680, 0.604, 0.088 | 0.644, 0.514, 0.098 |
| SASMAS Stanley, one store | 2 | 0.089 | 0.414, −0.822, 0.052 | 0.608, 0.235, 0.051 | 0.602, 0.216, 0.051 |
| MRI, layered | 66 | 0.080 | 0.482, 0.232, 0.115 | 0.849, 0.733, 0.068 | 0.818, 0.665, 0.076 |
| Llara, layered | 288 | 0.109 | 0.148, −0.111, 0.169 | 0.678, 0.567, 0.107 | 0.615, 0.422, 0.124 |
| SASMAS Stanley, layered | 7 | 0.081 | 0.105, −0.198, 0.097 | 0.721, 0.599, 0.063 | 0.696, 0.537, 0.068 |

How to read it:

- **The level is the larger part of the error.** A sensor's offset is 0.08 to 0.11 m³/m³ in size on average, and reaches −0.33 at MRI and +0.41 at Llara. It is as large as, or larger than, the unbiased RMSE left after it (0.05 to 0.12). The model's absolute content at a point is not reliable at these sites.
- **Once the level is conceded, the remaining error holds up held out.** Unbiased RMSE held out is 0.05 to 0.12 m³/m³, and the offsets fitted on three periods carry to the fourth.
- **KGE and NSE with offsets are not comparable with those without.** Pooled over sensors, they count the spread between sensors as explained, and the offsets explain it by construction. Unbiased RMSE and the per-station correlation are the fairer measures of the dynamics.
- **The choice changes.** With offsets the layered step chooses percolation 0 at all three sites, and at MRI a root scale of 0.1 m, not 0.3.
- **At depth the layered step is still poor without offsets.** For the configuration chosen with offsets, the by-depth NSE at MRI runs from 0.50 at 0.05–0.15 m to −0.77 at 0.75–0.85 m, with a bias of +0.07 to +0.10 below 0.25 m.

## OzNet stations

Results on 17 December 2026. Each of the 38 OzNet stations is a site of its own (`data/oznet_sites.csv`), calibrated with the layered step against every calibrated soil moisture probe to 0.9 m, with sensor offsets, KGE and four periods held out.

```bash
python -m calibration.f.calibrate_sites --table data/oznet_sites.csv --out <folder> --sites-root <troi out_dir> \
    --step layered --fit-offsets --workers 16 \
    --set percolation_fraction=0,0.01,0.05,0.2,1 --set root_scale=0.1,0.3,1,100 --set lateral_multiplier=1,10
```

That is 40 configurations per station, 1 h 37 min on 16 cores (52 service units). 37 stations were scored on 632,051 station-days of probe readings. `summary.txt` in the output folder has one row per station.

Medians over the stations of each catchment. "No offsets" is the configuration chosen with offsets, scored without them.

| Catchment | Stations | Mean size of offset | Held out, offsets: KGE, unbiased RMSE | No offsets: KGE, bias, unbiased RMSE |
|---|---|---|---|---|
| Adelong (A) | 5 | 0.043 | 0.868, 0.044 | 0.652, +0.027, 0.067 |
| Kyeamba (K) | 12 | 0.049 | 0.755, 0.060 | 0.568, +0.019, 0.064 |
| Murrumbidgee (M) | 7 | 0.070 | 0.813, 0.038 | 0.118, +0.023, 0.074 |
| Yanco (Y) | 13 | 0.071 | 0.720, 0.078 | 0.393, +0.016, 0.093 |
| All | 37 | 0.058 | 0.765, 0.061 | 0.443, +0.017, 0.074 |

By depth, for each station's chosen configuration without offsets (medians over the stations with that probe):

| Probe | Stations | Bias | Share of stations too wet | Unbiased RMSE | r |
|---|---|---|---|---|---|
| 0–0.05 m | 20 | +0.070 | 0.95 | 0.061 | 0.72 |
| 0–0.07 m | 15 | +0.061 | 0.87 | 0.038 | 0.79 |
| 0–0.08 m | 17 | +0.069 | 0.88 | 0.040 | 0.75 |
| 0–0.30 m | 37 | +0.007 | 0.57 | 0.046 | 0.73 |
| 0.30–0.60 m | 37 | −0.043 | 0.35 | 0.050 | 0.57 |
| 0.60–0.90 m | 37 | −0.004 | 0.43 | 0.048 | 0.50 |

How to read it:

- **With each sensor's level conceded, the choice holds held out.** KGE held out is 0.41 to 0.92 over the stations, median 0.77, against 0.81 in sample. Unbiased RMSE held out is 0.036 to 0.139 m³/m³, median 0.061.
- **Without offsets the model is not reliable in level.** KGE is −0.23 to 0.82, median 0.44, and NSE is negative at 15 of 37 stations. The mean offset is 0.016 to 0.135 m³/m³ in size, median 0.058.
- **The top few centimetres are too wet.** The surface probes read 0.06 to 0.07 m³/m³ below the model at about nine stations in ten. Over 0–0.30 m the bias is near zero, and at 0.30–0.60 m the model is 0.04 too dry at the median.
- **Timing weakens with depth.** Within one probe, r is 0.72 to 0.79 near the surface and 0.50 at 0.60–0.90 m. The by-depth r is the cleanest measure of timing here: with one station per site, the pooled scores mix depths, and offsets explain the differences between depths by construction.
- **The settings are not stable across stations.** Root scale 0.1 m is chosen at 27 of 37 stations. Percolation is chosen at every value tried, 1 at 14 stations and 0 at 9, and lateral multiplier 10 at 26. Only 8 stations chose the same configuration in every period.
- **K5 was not scored.** Its rain and reference evapotranspiration are missing on the first day of its record (13 November 2001), and every run from that day is undefined.

## Redistribution between layers

Results on 18 December 2026. The same 38 stations with `redistribution_multiplier` in the grid, so each station can choose its other settings again with redistribution on:

```bash
python -m calibration.f.calibrate_sites --table data/oznet_sites.csv --out <folder> --sites-root <troi out_dir> \
    --step layered --fit-offsets --workers 16 \
    --set percolation_fraction=0,0.01,0.2,1 --set root_scale=0.1,0.3,100 --set lateral_multiplier=1,10 \
    --set redistribution_multiplier=0,1
```

That is 48 configurations per station, 1 h 55 min on 16 cores (61 service units). Each half of the grid (redistribution off, on) was then chosen from and cross-validated on its own, so the two columns differ only in redistribution. Medians over the stations of each catchment:

| Catchment | Stations | Held out, offsets, off: KGE, unbiased RMSE | The same, on | No offsets, off: KGE, unbiased RMSE | The same, on | Held-out KGE better with it on | Chosen from the whole grid |
|---|---|---|---|---|---|---|---|
| Adelong (A) | 5 | 0.868, 0.044 | 0.902, 0.041 | 0.652, 0.067 | 0.661, 0.061 | 5 | 5 |
| Kyeamba (K) | 12 | 0.765, 0.057 | 0.828, 0.052 | 0.568, 0.064 | 0.661, 0.057 | 11 | 12 |
| Murrumbidgee (M) | 7 | 0.813, 0.039 | 0.852, 0.033 | 0.118, 0.074 | 0.507, 0.053 | 5 | 6 |
| Yanco (Y) | 13 | 0.720, 0.078 | 0.712, 0.073 | 0.393, 0.093 | 0.118, 0.101 | 5 | 1 |
| All | 37 | 0.765, 0.062 | 0.814, 0.057 | 0.433, 0.074 | 0.472, 0.063 | 26 | 24 |

By depth, for each half's chosen configuration without offsets (medians over the stations with that probe; bias, unbiased RMSE, r):

| Probe | Stations | Off | On | Stations with r higher on |
|---|---|---|---|---|
| 0–0.05 m | 20 | +0.070, 0.061, 0.73 | +0.067, 0.052, 0.81 | 20 |
| 0–0.07 m | 15 | +0.061, 0.038, 0.79 | +0.049, 0.030, 0.89 | 15 |
| 0–0.08 m | 17 | +0.069, 0.040, 0.75 | +0.053, 0.034, 0.84 | 17 |
| 0–0.30 m | 37 | +0.007, 0.046, 0.73 | +0.011, 0.045, 0.75 | 18 |
| 0.30–0.60 m | 37 | −0.041, 0.054, 0.57 | −0.043, 0.045, 0.66 | 24 |
| 0.60–0.90 m | 37 | −0.004, 0.049, 0.50 | −0.031, 0.047, 0.45 | 17 |

How to read it:

- **Redistribution helps outside Yanco.** Held-out KGE rises at 21 of the 24 Adelong, Kyeamba and Murrumbidgee stations, and 23 of them choose it. The largest gains are M7 (0.45 to 0.73), K2 (0.66 to 0.87) and M5 (0.67 to 0.85).
- **At Yanco it does not.** Held-out KGE rises at 5 of 13 stations and one station chooses it. The largest losses are Y2 (0.69 to 0.57) and Y13 (0.63 to 0.54). Yanco is also where implausible probe readings cluster, and this run did not screen them.
- **The surface probes follow the record more closely at every station.** Their r rises by 0.08 to 0.10 at the median. The wet bias there barely moves, so it is not a matter of dynamics.
- **0.30–0.60 m improves in timing and error**, and stays about 0.04 too dry.
- **0.60–0.90 m gets worse.** It becomes 0.03 too dry and its r falls. Capillary rise takes more from the deepest layer than the record supports, and nothing rises into it from below the root zone.
- **The deep layers' loss is Yanco's.** Outside Yanco the 0.60–0.90 m probes improve too (bias −0.007 to −0.013, r 0.51 to 0.64, higher at 16 of 24 stations). At Yanco they go from +0.017 to −0.077 in bias and from 0.50 to 0.28 in r: the modelled layer dries and does not refill, and the probes stay wet.
- **A weaker multiplier does not repair Yanco.** The 13 Yanco stations were run again with 0.01 and 0.1 (33 service units). Medians for a multiplier of 0, 0.01, 0.1 and 1: held-out KGE 0.720, 0.723, 0.728, 0.712; r at 0.60–0.90 m without offsets 0.50, 0.43, 0.30, 0.28; r at 0–0.05 m 0.73, 0.73, 0.77, 0.80. Any exchange with the deepest layer costs timing there, and the surface gains only at the larger values. Chosen from all four, seven stations keep 0.
- **Treat it as an optional setting.** The default stays 0. Outside Yanco only 0 and 1 were tried.
- **K5 was not scored**, as above.

## Limitations

- **The start state uses the first survey.** Every configuration starts from the first date's mean content, so the first period's observations are not independent of its runs. There is no spin-up.
- **Periods are few and unequal.** The periods hold equal numbers of survey dates, not of observations. At Tarrawarra and Esdale one period is a handful of surveys, and KGE or NSE within such a period is dominated by its mean.
- **One objective.** A configuration is chosen by one score. Level, pattern and timing are reported, but not combined.
- **Offsets are one parameter per sensor.** They are not known where there is no sensor, so scores with offsets describe the model at instrumented points only.
- **Grid, not search.** The values are those tried by hand. There is no sensitivity or uncertainty analysis beyond the ranking in `report.json`.
- **MRI.** One configuration takes about 6 minutes of processor time there, so the full grid was not run. The grid was lateral {1, 10} × aspect {0, 1} × percolation {0, 0.01, 0.05, 0.2} × cover {0, 1, 4}, 48 configurations, 21 minutes on 16 cores. Three of the four periods chose the in-sample configuration and the fourth differed only in aspect, which scores the same here, so the held-out scores equal the in-sample ones. The recorded setting (lateral 1) gives KGE 0.618; lateral 10 gives 0.634.
- **Depth matching.** The one-store tables select or average layers as the Evaluation page describes. Only the layered step is scored per probe depth.
