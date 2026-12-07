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
- **Grid.** `root_scale` joins the grid as a value that is not a `RunRequest` field. Use a large finite value such as 100 for even roots; infinity cannot be written to `report.json`. The report adds the in-sample choice's scores per depth (`score_by_layer`). Results go to `<stub>_layered`.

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

## Limitations

- **The start state uses the first survey.** Every configuration starts from the first date's mean content, so the first period's observations are not independent of its runs. There is no spin-up.
- **Periods are few and unequal.** The periods hold equal numbers of survey dates, not of observations. At Tarrawarra and Esdale one period is a handful of surveys, and KGE or NSE within such a period is dominated by its mean.
- **One objective.** A configuration is chosen by one score. Level, pattern and timing are reported, but not combined.
- **Offsets are one parameter per sensor.** They are not known where there is no sensor, so scores with offsets describe the model at instrumented points only.
- **Grid, not search.** The values are those tried by hand. There is no sensitivity or uncertainty analysis beyond the ranking in `report.json`.
- **MRI.** One configuration takes about 6 minutes of processor time there, so the full grid was not run. The grid was lateral {1, 10} × aspect {0, 1} × percolation {0, 0.01, 0.05, 0.2} × cover {0, 1, 4}, 48 configurations, 21 minutes on 16 cores. Three of the four periods chose the in-sample configuration and the fourth differed only in aspect, which scores the same here, so the held-out scores equal the in-sample ones. The recorded setting (lateral 1) gives KGE 0.618; lateral 10 gives 0.634.
- **Depth matching.** The one-store tables select or average layers as the Evaluation page describes. Only the layered step is scored per probe depth.
