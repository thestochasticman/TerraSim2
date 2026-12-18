import argparse
import json
from pathlib import Path

from troi import Config, config as troi_config

from oznet.f.write_site_table import OZNET_SITES_CSV
from terrasim2.f.write_site_observations import write_site_observations
from troi_ingest.f.ingest_oznet_observations import OZNET_ROOT, ingest_oznet_observations
from troi_ingest.f.read_dense_sites import read_dense_sites


def ingest_oznet_site_observations(stubs: list[str] | None = None, config: Config = troi_config, root: Path = OZNET_ROOT, table: Path = OZNET_SITES_CSV) -> dict[str, Path]:
    """Prepare observations on disk for OzNet station sites.

    Usage from the shell:
        python -m troi_ingest.f.ingest_oznet_site_observations            # every site of data/oznet_sites.csv
        python -m troi_ingest.f.ingest_oznet_site_observations oznet_y2   # just these

    Each site's observations go to ``{config.out_dir}/{stub}/observations``,
    beside where ``ingest_sites --table data/oznet_sites.csv`` puts its
    model inputs, so ``{config.out_dir}`` serves as a root for
    ``find_inputs`` and ``find_observations``. Where the inputs are
    already there, the grid shapes are checked against each other.

    Parameters
    ----------
    stubs : list of str, optional
        All the table's sites when omitted.
    config : Config
        Where outputs live.
    root : Path
        The OzNet archive's folder.
    table : Path
        The OzNet site table.

    Returns
    -------
    dict of str to Path
        Stub to the folder holding that site's observations; a site that
        cannot be read is reported and left out.
    """
    if stubs is None:
        stubs = [s["stub"] for s in read_dense_sites(table)]
    folders = {}
    for stub in stubs:
        try:
            observations = ingest_oznet_observations(stub, root, table)
        except (FileNotFoundError, ValueError) as err:
            print(f"{stub}: skipped ({err})", flush=True)
            continue
        manifest = Path(config.out_dir) / stub / "model_inputs" / "manifest.json"
        if manifest.exists():
            m = json.loads(manifest.read_text())
            if (m["rows"], m["cols"]) != observations.shape:
                raise ValueError(f"{stub}: observations on {observations.shape} do not match the inputs' {(m['rows'], m['cols'])}")
        folders[stub] = write_site_observations(observations, Path(config.out_dir) / stub / "observations")
        print(f"{stub}: {observations.n_points} observations on {observations.survey_dates.size} dates -> {folders[stub]}", flush=True)
    return folders


def t():
    """One real station is written under a throwaway config and reads back; a site without a series is skipped."""
    import tempfile
    from unittest import SkipTest

    from terrasim2.f.load_site_observations import load_site_observations

    if not (OZNET_ROOT / "daily" / "y2" / "manifest.json").exists():
        raise SkipTest(f"no prepared OzNet series at {OZNET_ROOT}")
    tmp = tempfile.mkdtemp(prefix="oznet_obs_t_")
    table = Path(tmp) / "sites.csv"
    rows = OZNET_SITES_CSV.read_text().splitlines()
    table.write_text("\n".join([rows[0], next(r for r in rows if r.startswith("oznet_y2,")), next(r for r in rows if r.startswith("oznet_y1,")).replace("oznet_y1", "oznet_zz")]) + "\n")
    folders = ingest_oznet_site_observations(config=Config(out_dir=tmp, tmp_dir=troi_config.tmp_dir), table=table)
    assert list(folders) == ["oznet_y2"] and folders["oznet_y2"] == Path(tmp) / "oznet_y2" / "observations"
    back = load_site_observations(folders["oznet_y2"])
    assert back.stations == ["Y2"] and back.n_points > 10000


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Prepare observations for OzNet station sites.")
    parser.add_argument("stubs", nargs="*", help="every site of the table by default")
    args = parser.parse_args()
    ingest_oznet_site_observations(args.stubs or None)
