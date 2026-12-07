SHOWN = ("n", "bias", "rmse", "ubrmse", "r", "nse", "kge", "within_date_r", "per_station_r")


def render_report(report: dict) -> str:
    """A calibration report as text: the in-sample choice beside the held-out scores, then each period.

    Parameters
    ----------
    report : dict
        As ``calibrate_site`` returns.

    Returns
    -------
    str
        Several lines, ending without a newline. Unscorable values show as ``–``.
    """
    lines = [
        f"{report['stub']}: {report['n_configurations']} configurations of the {report['step']} step, root depth {report['root_depth']} m, {report['n_observations']} observations",
        f"objective {report['objective']}, {report['n_folds']} periods held out in turn",
        "",
        "                " + "".join(f"{name:>15}" for name in SHOWN),
        _render_row("in sample", report["in_sample"]["scores"]),
        _render_row("held out", report["held_out"]),
        "",
        f"chosen in sample: {_render_settings(report['in_sample']['settings'])}",
        f"periods chose {report['n_distinct_chosen']} different configuration(s):",
    ]
    for fold in report["folds"]:
        lines.append(f"  {fold['start']} to {fold['end']}  n {fold['n']:>6}  held-out {report['objective']} {_render_value(fold['held_out'][report['objective']])}  chosen without it: {_render_settings(fold['settings'])}")
    if len(report.get("by_layer", [])) > 1:
        lines += ["", "the in-sample choice by depth:"]
        for layer in report["by_layer"]:
            lines.append(_render_row(f"  {layer['depth_top']:.2f}-{layer['depth_bottom']:.2f} m", layer["scores"]))
    return "\n".join(lines)


def _render_row(label: str, scores: dict) -> str:
    return f"{label:<16}" + "".join(f"{_render_value(scores[name]):>15}" for name in SHOWN)


def _render_value(value) -> str:
    if value is None:
        return "–"
    return str(value) if isinstance(value, int) else f"{value:+.3f}"


def _render_settings(settings: dict) -> str:
    return ", ".join(f"{name} {value}" for name, value in settings.items()) or "defaults"


def t():
    """Both score rows, the chosen settings and each period appear; a missing score shows as a dash."""
    scores = {"n": 8, "bias": 0.001, "rmse": 0.06, "ubrmse": 0.06, "r": 0.77, "nse": 0.59, "kge": 0.73, "within_date_r": None, "per_station_r": 0.5}
    report = {
        "stub": "tarrawarra",
        "step": "subsurface",
        "root_depth": 0.3,
        "n_configurations": 2,
        "n_observations": 8,
        "objective": "kge",
        "n_folds": 2,
        "n_distinct_chosen": 1,
        "in_sample": {"settings": {"aspect_strength": 2}, "scores": scores},
        "held_out": {**scores, "kge": 0.61},
        "folds": [{"start": "1995-09-25", "end": "1996-02-23", "n": 4, "settings": {"aspect_strength": 2}, "held_out": scores}] * 2,
    }
    text = render_report(report)
    assert "tarrawarra: 2 configurations of the subsurface step" in text and "aspect_strength 2" in text
    assert "+0.730" in text and "+0.610" in text and "–" in text and text.count("1995-09-25 to 1996-02-23") == 2
    assert not text.endswith("\n") and "by depth" not in text
    deep = render_report({**report, "by_layer": [{"depth_top": 0.0, "depth_bottom": 0.3, "scores": scores}, {"depth_top": 0.3, "depth_bottom": 0.6, "scores": scores}]})
    assert "the in-sample choice by depth:" in deep and "0.30-0.60 m" in deep
