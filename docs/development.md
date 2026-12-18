# Development

<!-- nav -->
← [Visualiser](visualiser.md) · [Index](README.md) · [History](history.md) →
<!-- /nav -->

## Environment

- **Python.** The lab's `borevitz_lab` conda environment, currently Python 3.11.15. `CLAUDE.md` asks for Python 3.12 syntax; the code uses no feature beyond 3.11 and runs in this environment.
- **Ingest.** `troi_ingest` needs the lab packages `troi`, `pysilo`, `pycopdem`, `pyslga` and `pysentinel2`, plus `rasterio` and `pandas`.
- **Model.** `terrasim2` needs NumPy, and zarr for run stores.
- **Service.** `app/api` adds FastAPI, pydantic and uvicorn.
- **Viewer.** Node, run in `app/visualiser` after `npm install`. Node 22.23 is in use, with Next.js 16.4.3, React 19.3 and three.js 0.186.

`environment.yml` at the repository root specifies the environment (`conda env create -f environment.yml`, then the lab packages from their checkouts as its header says). There is no lock file for the Python dependencies. Run every command from the repository root unless stated otherwise.

## Running on Gadi

`gadi/` serves the app from an NCI Gadi compute node. One PBS job hosts the service and the viewer; a laptop reaches the viewer through an ssh tunnel via a login node.

```
# on a Gadi login node, from the repository root, in a shell where conda works
export TROI_OUTDIR=/g/data/<project>/<user>/Troi-Outputs   # where runs are kept; Troi's default is in the home directory
python -m gadi.f.start_app [--queue normal] [--hours 4] [--ncpus 2] [--mem 8]

# on the laptop, from the repository root
python -m gadi.f.open_tunnel --user <nci user>
# then open http://localhost:3000/runs
```

- `start_app` reuses a queued or running job named `ts2-app` and otherwise submits one, waits for its node and prints the job id, the log files and the ssh command. Stop the job with `qdel <job id>`. Scripts and logs go to `.gadi/`, which git ignores.
- `open_tunnel` needs only the standard library. It makes two ssh connections, one to list the jobs and one for the tunnel.
- The viewer listens on every interface of the compute node so the login node can forward to it. The service listens on the node's loopback and is reached through the viewer's `/api/*`.
- The environment is `borevitz_lab` from `environment.yml`, built on Gadi by `python -m gadi.f.build_environment` from a login node. On a login node itself the conda solve is killed at about 4 GB of memory, so that command submits a `copyq` job (1 core, 16 GB) which creates the environment, or installs the file's packages into one that exists, and then installs the lab packages from their checkouts beside the repository (`--lab-root` for elsewhere). The job's output in `.gadi/` ends with `READY borevitz_lab`. On 7 December 2026 the environment was built by a hand-written job with the same conda command, which reached conda-forge, peaked at 4.5 GB and took 46 minutes; the job `build_environment` renders had not been run by that date. A job on the `express` queue on 30 November 2026 had no outbound network.
- Next's native compiler needs a newer C library than Gadi's, so the job runs `next dev --webpack` with the WebAssembly compiler, `@next/swc-wasm-nodejs`, a development dependency of the viewer.
- On 7 December 2026 a job started this way on the `normal` queue served `/runs` and `/api/sites` to a login node and a stored run's day through the viewer. The tunnel from a laptop was not exercised that day.

## OzNet archive

`oznet/` lists and downloads the OzNet archive (the Murrumbidgee soil moisture monitoring network, https://www.oznet.org.au; cite Smith et al. 2012, doi:10.1029/2012WR011976). The download needs only the standard library and the internet.

```
python -m oznet.f.download_archive [--root <folder> | $OZNET_DIR] [--stations core|tower|all]

# on Gadi, as a job on the queue whose nodes reach the internet
python -m gadi.f.submit_command --name ts2-oznet --queue copyq --hours 10 --set OZNET_DIR=<folder> -- python -m oznet.f.download_archive
```

- `core` is the 38 stations whose coordinates are published; `tower` is the JAXA flux tower at Yanco; `all` adds the Yanco focus grid, which has no published coordinates.
- Files already held are skipped, so the command resumes after an interruption and picks up new seasons later. `{root}/manifest.json` lists every file the server has and whether it is held. The archive's five reports and the tower's variable table go to `{root}/documentation/`.
- On 7 December 2026 the core stations (2,202 files) and the tower (80 files) were downloaded to `/g/data/xe2/ya6227/data/oznet` on Gadi, 5.9 GB in all, in under an hour from a `copyq` node. Nine Yanco files of autumn 2021 are listed with a capital letter the server does not have; the downloader asks again in lower case.

The stations and their records are read by two further commands, which need `xlrd` and NumPy (both in `environment.yml`):

```
python -m oznet.f.download_stations [--root <folder> | $OZNET_DIR]              # {root}/stations.json: position and elevation of the 38 core stations
python -m oznet.f.prepare_daily_series [--root <folder> | $OZNET_DIR] [stations] # {root}/daily/<code>/: manifest.json and series.npz
```

- A workbook's `<n>min Data` sheet has the column names in its second row and the units in its third. `parse_column_header` turns each soil moisture, suction, temperature or rainfall column into a `Sensor` with a depth interval in metres; a probe named by one depth is given 0.05 m about it. Values at or below −90 are the archive's missing codes and are read as NaN.
- `read_station_series` pools every workbook of a station, keeps soil moisture and suction, and averages each sensor per calendar day (`compute_daily_means`); `counts` keeps how many readings each mean rests on. Soil moisture outside 0 to 100 % is dropped. Temperature and rainfall columns are parsed but not yet kept.
- A soil moisture `Sensor` whose units are not a volumetric content (`mSec`, the raw period of a probe) has `is_calibrated` false. K5 and Y3 each carry four such sensors.
- `load_station_series` reads a station's folder back with NumPy and the standard library only.
- On 7 December 2026 all 38 stations were prepared on Gadi in about four minutes, 4.1 MB in `{root}/daily`. Every station has 0–0.3, 0.3–0.6 and 0.6–0.9 m, and most a surface probe as well (0–0.05, 0–0.07 or 0–0.08 m); the Adelong, Kyeamba and Murrumbidgee stations and Y3 also have suction. Two workbooks could not be opened and were skipped: `murrumbidgee/m3/m3_03_wi_sm.xls` and `yanco/y10/y10_19_sp_sm.xls`.
- On the OzNet site the descriptions of M5 and M7 read as if exchanged. `stations.json` holds them as published.
Each station is a model site of its own, since the stations are kilometres apart and the model runs on 10 m cells:

```
python -m oznet.f.write_site_table [--root <folder> | $OZNET_DIR]              # data/oznet_sites.csv, one row per station
python -m troi_ingest.f.ingest_sites --table data/oznet_sites.csv [stubs]      # {troi out_dir}/oznet_<code>/model_inputs
python -m troi_ingest.f.ingest_oznet_site_observations [stubs]                 # {troi out_dir}/oznet_<code>/observations
python -m calibration.f.calibrate_site oznet_y2 --step layered --sites-root <troi out_dir> ...
```

- A site is a window of 0.005 degrees about the station (about 1.1 km by 0.9 km), from the first to the last day with a calibrated soil moisture reading. The table has `data/dense_sites.csv`'s columns and is committed; the inputs and observations are not.
- The observations are one per calibrated sensor and day, the percent as a fraction over the sensor's depth interval, at the cell in the window's middle.
- The ingest needs the SILO email and the TERN key in `~/.config/Troi.json` (`email`, `tern_api_key`).
- `lookup_site_target` scores an OzNet station on its 0–0.3 m probe for the one-store steps, and for the layered step on its surface probe and the 0–0.3, 0.3–0.6 and 0.6–0.9 m probes, over a 1 m column.

## Tests

Every Python unit file defines `t()`, which raises `AssertionError` on failure.

```
python tests.py --all              # terrasim2: every file
python tests.py <file> [...]       # given files
python tests.py                    # files changed since they last passed (hash cache in .tests_cache.json)
python tests.py --watch            # re-run a file in a subprocess when it is saved; a: all, q: quit
python troi_ingest/tests.py --all  # PASS / SKIP / FAIL; SKIP where a store is unreachable
python app/api/tests.py --all      # PASS / SKIP / FAIL
cd app/visualiser && npm test      # vitest
```

A file's hash is recorded only when its `t()` passes. On 24 November 2026, at `b8eebfc`, all 66 `terrasim2` files, all 21 `app/api` files and all 258 viewer tests in 63 files passed.

No continuous integration runs these tests. Tests confirm each unit's behaviour on small hand-computed or random cases. Physical correctness rests on the cited equations and on the evaluation in [evaluation.md](evaluation.md).

## Branches and pull requests

- Work goes on feature branches, one pull request each.
- `main` received pull requests 1 to 13 and 31.
- `soil-physics-with-python` is a long-lived branch for work following *Soil Physics with Python*. It received pull requests 14 to 28, 30, 33 and 34. Work for it branches from it and returns to it by pull request.
- There is no `dev` branch and there are no release tags.

## Conventions

The conventions in [overview.md](overview.md) are enforced by review only. `CLAUDE.md` states them and lists the file tree. Update the tree when adding a file.

## Regenerating the committed data

`data/dev_sites/` holds 27 MB of inputs, observations and vegetation maps. Regenerate them when a format version, `data/dense_sites.csv` or the compiled observation file changes. This needs the lab's stores.

```
python -m troi_ingest.f.ingest_sites                 # inputs      → {out_dir}/{stub}/model_inputs
python -m troi_ingest.f.ingest_site_observations     # observations → {out_dir}/{stub}/observations
python -m troi_ingest.f.ingest_site_vegetation       # vegetation  → {out_dir}/{stub}/vegetation
```

Then copy the folders into `data/dev_sites/{stub}/` by hand. When a layout changes, increase the relevant `FORMAT_VERSION`; the loaders refuse other versions.

## Evaluation scripts

The scripts that produced [evaluation.md](evaluation.md) and the figures in `docs/figures/` are not in the repository. The service's comparison route is the only scoring path in the repository, and it differs from the evaluation as described in [service.md](service.md).
