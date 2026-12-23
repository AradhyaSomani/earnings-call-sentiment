import numpy as np
import pandas as pd

from ecs.events.out_of_sample import errors, gain
from ecs.events.regress import CONTROLS


def panel(seed: int, slope: float, n: int = 400) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    out = pd.DataFrame(rng.normal(size=(n, len(CONTROLS))), columns=CONTROLS)
    out["tone"] = rng.normal(size=n)
    out["lender"] = rng.random(n) < 0.2
    out["fiscal_year"], out["fiscal_quarter"] = 2023, np.arange(n) % 4 + 1
    out["car"] = slope * out.tone + 0.5 * out.profit_yoy + rng.normal(size=n)
    out["car"] += out.fiscal_quarter  # a level per quarter that must not count
    return out


def test_a_real_signal_explains_new_calls():
    found = gain(errors(panel(1, 0.5), panel(2, 0.5), "car", "tone"))
    assert 0.12 < found["r2_signal"] < 0.28  # 0.25 / 1.25 in theory
    assert 0.08 < found["r2_controls"] < 0.25


def test_a_signal_that_reverses_does_worse_than_none():
    assert gain(errors(panel(1, 0.5), panel(2, -0.5), "car", "tone"))["r2_signal"] < 0


def test_the_test_returns_do_not_change_the_fit():
    train, test = panel(1, 0.5), panel(2, 0.5)
    doubled = test.assign(car=2 * test.car)
    one, two = (errors(train, t, "car", "tone") for t in (test, doubled))
    predicted = one.total - one.signal
    assert np.allclose(predicted, two.total - two.signal)
