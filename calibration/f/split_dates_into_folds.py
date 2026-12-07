import numpy as np
import numpy.typing as npt


def split_dates_into_folds(dates: npt.ArrayLike, n_folds: int) -> np.ndarray:
    """Which of several consecutive periods each observation falls in.

    The distinct dates, in order, are cut into ``n_folds`` consecutive
    blocks holding as near as possible the same number of dates, so that
    each block is a stretch of the record that can be held out while
    settings are chosen on the rest (Klemeš's split-sample test, over
    several sub-periods and not one).

    Parameters
    ----------
    dates : array_like of datetime64[D], dimensionless
        One per observation, length N, in any order.
    n_folds : int, dimensionless
        At least 2 and at most the number of distinct dates.

    Returns
    -------
    ndarray (N,), int
        The fold of each observation, 0 for the earliest block.
    """
    dates = np.asarray(dates, dtype="datetime64[D]")
    unique, inverse = np.unique(dates, return_inverse=True)
    if n_folds < 2 or n_folds > unique.size:
        raise ValueError(f"n_folds must be between 2 and the {unique.size} distinct dates, got {n_folds}")
    fold_of_date = np.empty(unique.size, dtype=np.int64)
    for fold, block in enumerate(np.array_split(np.arange(unique.size), n_folds)):
        fold_of_date[block] = fold
    return fold_of_date[inverse]


def t():
    """Five dates in two folds split three and two, in time order whatever the input order; too many or too few folds are refused."""
    dates = ["2024-01-05", "2024-01-01", "2024-01-03", "2024-01-01", "2024-01-09", "2024-01-07"]
    assert split_dates_into_folds(dates, 2).tolist() == [0, 0, 0, 0, 1, 1]
    assert split_dates_into_folds(dates, 5).tolist() == [2, 0, 1, 0, 4, 3]
    for bad in (1, 6):
        try:
            split_dates_into_folds(dates, bad)
        except ValueError as err:
            assert "n_folds" in str(err)
        else:
            raise AssertionError(f"expected ValueError for {bad} folds")
