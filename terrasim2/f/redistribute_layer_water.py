import numpy as np

from terrasim2.k.soil_column import SoilColumn

GRAVITY = 9.81
SECONDS_PER_DAY = 86400.0


def redistribute_layer_water(water: np.ndarray, soil_column: SoilColumn, multiplier: float, gravity: bool = True) -> np.ndarray:
    """One day of Darcy flow between adjacent layers of a column, at whatever content they hold.

    Between layer ``u`` and the layer ``l`` below it, with matric
    potentials from Campbell's curve (book eq. 5.27 inverted,
    ``psi = psi_e * (theta / theta_s) ** -b``), the flux downward is
    (book eq. 6.3 between two nodes, the layers' middles)::

        flux = K * ((psi_u - psi_l) / dz + g)

    with ``K = multiplier * sqrt(K_u * K_l)``, the geometric mean of the
    layers' Campbell conductivities (eq. 6.35, as
    ``compute_campbell_conductivity``) at their contents, and
    ``dz`` the distance between their middles. A negative flux is
    capillary rise. The geometric mean lets the drier layer limit the
    exchange, so a dry layer neither soaks up nor passes on water fast.

    A day of that flux at the start's potentials, ``w_darcy = K *
    seconds_per_day * (psi_u - psi_l + g * dz) / dz``, can be more than
    it takes to level the two layers, and an explicit step would then
    overshoot and oscillate. So the exchange is bounded by the amount
    that levels them, ``w_level``, found in content rather than
    potential, where it is close to linear: with ``theta_star`` the
    content at which the upper layer's curve holds the potential the
    lower layer would balance, ``psi_l - g * dz``, ::

        w_level = (theta_u - theta_star) / (1 / (1000 * thickness_u) + r / (1000 * thickness_l))
        r = (theta_star / b_u) / (theta_l / b_l)

    (``r`` is how fast ``theta_star`` rises as the lower layer wets; 1
    for two layers of one soil, where ``w_level`` is exact). The day's
    exchange approaches it as a relaxation at the starting rate does::

        w = w_level * (1 - exp(-w_darcy / w_level))

    which is ``w_darcy`` while that is small and never passes
    ``w_level``, so no sub-steps are needed. ``w`` is then capped at what
    the giving layer holds above wilting point and at the room the
    receiving layer has below saturation. The interfaces are taken from
    the top down, each seeing the state the one above left, so a layer
    is never asked for the same water twice. Nothing crosses the surface
    or the base, so each column's total is unchanged.

    Parameters
    ----------
    water : ndarray (L, rows, cols), millimetres (mm)
        Water per layer counted from wilting point; may be negative where
        a layer has dried past it. Not changed.
    soil_column : SoilColumn
        With ``psi_e``.
    multiplier : float, dimensionless
        Times the matrix conductivity. Positive.
    gravity : bool, dimensionless
        Whether the flux includes ``K * g``. Without it only differences
        in matric potential move water.

    Returns
    -------
    ndarray (L, rows, cols), millimetres (mm)
        Water per layer after the day's exchange. Cells whose soil is
        unknown are returned as given.
    """
    if soil_column.psi_e is None:
        raise ValueError("redistribution reads matric potentials, so the column must carry psi_e")
    if not multiplier > 0:
        raise ValueError(f"multiplier must be positive, got {multiplier}")
    new = np.array(water, dtype=np.float64)
    thickness = soil_column.thickness
    depth = thickness * 1000.0
    theta_s, b, psi_e, k_sat, theta_wp = soil_column.theta_s, soil_column.b, soil_column.psi_e, soil_column.k_sat, soil_column.theta_wp
    total_capacity = soil_column.total_capacity

    def read_layer(layer: int) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
        # Content, matric potential and conductivity; the two powers of the wetness through one logarithm.
        theta = np.maximum(np.minimum(theta_wp[layer] + new[layer] / depth[layer], theta_s[layer]), 1e-9)
        log_wetness = np.log(theta / theta_s[layer])
        return theta, psi_e[layer] * np.exp(-b[layer] * log_wetness), k_sat[layer] * np.exp((2.0 * b[layer] + 3.0) * log_wetness)

    with np.errstate(divide="ignore", invalid="ignore"):
        theta_u, psi_u, k_u = read_layer(0)
        for upper in range(soil_column.n_layers - 1):
            lower = upper + 1
            theta_l, psi_l, k_l = read_layer(lower)
            dz = 0.5 * (thickness[upper] + thickness[lower])
            balance = psi_l - GRAVITY * dz if gravity else psi_l
            w_darcy = np.sqrt(k_u * k_l) * (psi_u - balance) * (multiplier * SECONDS_PER_DAY / dz)
            theta_star = theta_s[upper] * np.exp(np.minimum(np.log(psi_e[upper] / balance), 0.0) / b[upper])
            w_level = (theta_u - theta_star) / (1.0 / depth[upper] + theta_star * b[lower] / (b[upper] * theta_l * depth[lower]))
            w = w_level * -np.expm1(-w_darcy / (w_level + (w_level == 0)))
            most_down = np.maximum(np.minimum(new[upper], total_capacity[lower] - new[lower]), 0.0)
            most_up = np.maximum(np.minimum(new[lower], total_capacity[upper] - new[upper]), 0.0)
            moved = np.minimum(np.maximum(w, -most_up), most_down)
            new[upper] -= moved
            new[lower] += moved
            if lower < soil_column.n_layers - 1:
                theta_u, psi_u, k_u = read_layer(lower)
    unknown = ~np.isfinite(new)
    if unknown.any():
        new[unknown] = np.asarray(water, dtype=np.float64)[unknown]
    return new


def _column(k_sat=1e-4, shape=(1, 1)) -> SoilColumn:
    """Two layers of one soil, 0.1 m over 0.2 m: theta_s 0.45, psi_e -2 J/kg, b 4; field capacity (-10 J/kg) and
    wilting point (-500 J/kg) read off that curve."""
    full = lambda top, bottom: np.stack([np.full(shape, top, dtype=float), np.full(shape, bottom, dtype=float)])  # noqa: E731
    theta_fc, theta_wp = 0.45 * 5.0 ** (-1 / 4), 0.45 * 250.0 ** (-1 / 4)
    available = (theta_fc - theta_wp) * 1000.0
    return SoilColumn([0.0, 0.1, 0.3], full(0.1 * available, 0.2 * available), full(k_sat, k_sat), full(4.0, 4.0), full(0.45, 0.45), full(theta_fc, theta_fc), full(theta_wp, theta_wp), full(-2.0, -2.0))


def t1():
    """One interface, hand-computed: a top layer at field capacity over a bottom one at wilting point passes down
    the bounded day's amount; the column's total is unchanged; the input is left alone."""
    column = _column()
    water = np.array([[[column.capacity[0, 0, 0]]], [[0.0]]])
    before = water.copy()
    new = redistribute_layer_water(water, column, 1.0)
    theta_u, theta_l = column.theta_fc[0, 0, 0], column.theta_wp[1, 0, 0]
    k_u, k_l = 1e-4 * (theta_u / 0.45) ** 11, 1e-4 * (theta_l / 0.45) ** 11
    w_darcy = np.sqrt(k_u * k_l) * 86400 * (-10.0 + 500.0 + 9.81 * 0.15) / 0.15
    theta_star = 0.45 * ((500.0 + 9.81 * 0.15) / 2.0) ** (-1 / 4)
    w_level = (theta_u - theta_star) / (1 / 100.0 + (theta_star / theta_l) / 200.0)
    expected = w_level * (1 - np.exp(-w_darcy / w_level))
    assert 1.5 < w_darcy < 1.6 and 12.0 < w_level < 13.0 and 1.4 < expected < w_darcy, "the dry layer limits it: about a millimetre and a half a day"
    assert np.allclose(new[:, 0, 0], [water[0, 0, 0] - expected, expected]) and np.array_equal(water, before)
    assert abs(new.sum() - water.sum()) < 1e-12
    faster = redistribute_layer_water(water, column, 10.0)
    assert faster[1, 0, 0] > new[1, 0, 0]


def t2():
    """Capillary rise: a wet layer under a dry one sends water up against gravity; two layers at one potential
    exchange only gravity's part, and nothing without gravity."""
    column = _column()
    water = np.array([[[0.2 * column.capacity[0, 0, 0]]], [[column.capacity[1, 0, 0]]]])
    new = redistribute_layer_water(water, column, 1.0)
    assert new[0, 0, 0] > water[0, 0, 0] and abs(new.sum() - water.sum()) < 1e-12
    level = 0.6 * column.capacity
    assert np.array_equal(redistribute_layer_water(level, column, 1.0, gravity=False), level)
    settled = redistribute_layer_water(level, column, 1.0)
    assert 0.0 < settled[1, 0, 0] - level[1, 0, 0] < 0.5


def t3():
    """However conductive the soil, a day cannot overshoot: the wetter layer stays the wetter one, the exchange
    goes on in the same direction the next day, and the potentials close."""
    column = _column(k_sat=1.0)
    water = np.array([[[column.capacity[0, 0, 0]]], [[0.1 * column.capacity[1, 0, 0]]]])
    content = lambda state: column.theta_wp[:, 0, 0] + state[:, 0, 0] / (column.thickness * 1000.0)  # noqa: E731
    state = water
    gaps = [content(state)[0] - content(state)[1]]
    for _ in range(30):
        state = redistribute_layer_water(state, column, 1.0, gravity=False)
        gaps.append(content(state)[0] - content(state)[1])
    assert all(gap > -1e-12 for gap in gaps), "the layers never swap order"
    assert all(later <= earlier + 1e-12 for earlier, later in zip(gaps, gaps[1:])) and gaps[-1] < 0.01 * gaps[0]
    assert abs(state.sum() - water.sum()) < 1e-9


def t4():
    """The caps: a layer dried past wilting point gives nothing, a saturated one takes nothing; cells of unknown
    soil come back as given; a column without psi_e, or a multiplier of zero, is refused."""
    column = _column(k_sat=1.0, shape=(1, 2))
    full = column.total_capacity[:, 0, 0]
    water = np.array([[[-2.0, full[0]]], [[-1.0, full[1]]]])
    assert np.array_equal(redistribute_layer_water(water, column, 1.0), water)
    column.k_sat[:, 0, 1] = np.nan
    column.theta_s[:, 0, 1] = np.nan
    mixed = np.array([[[column.capacity[0, 0, 0], 5.0]], [[0.0, 1.0]]])
    new = redistribute_layer_water(mixed, column, 1.0)
    assert np.array_equal(new[:, 0, 1], [5.0, 1.0]) and new[1, 0, 0] > 0.0 and np.isfinite(new).all()
    bare = SoilColumn(column.bounds, column.capacity, column.k_sat, column.b, column.theta_s, column.theta_fc, column.theta_wp)
    for attempt in (lambda: redistribute_layer_water(water, bare, 1.0), lambda: redistribute_layer_water(water, column, 0.0)):
        try:
            attempt()
        except ValueError:
            pass
        else:
            raise AssertionError("expected ValueError")


def t5():
    """Three layers: a wet middle feeds both neighbours, more to the drier-potential side than gravity alone
    would; the column's total holds."""
    full = lambda *v: np.array(v, dtype=float).reshape(3, 1, 1)  # noqa: E731
    theta_fc, theta_wp = 0.45 * 5.0 ** (-1 / 4), 0.45 * 250.0 ** (-1 / 4)
    available = (theta_fc - theta_wp) * 1000.0
    column = SoilColumn([0.0, 0.1, 0.2, 0.3], full(0.1, 0.1, 0.1) * available, full(1e-3, 1e-3, 1e-3), full(4, 4, 4), full(0.45, 0.45, 0.45), full(theta_fc, theta_fc, theta_fc), full(theta_wp, theta_wp, theta_wp), full(-2, -2, -2))
    water = full(0.2, 1.0, 0.2) * column.capacity
    new = redistribute_layer_water(water, column, 1.0)
    assert new[0, 0, 0] > water[0, 0, 0] and new[2, 0, 0] > water[2, 0, 0] and new[1, 0, 0] < water[1, 0, 0]
    assert abs(new.sum() - water.sum()) < 1e-12


def t():
    t1()
    t2()
    t3()
    t4()
    t5()
