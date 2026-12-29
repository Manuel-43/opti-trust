import numpy as np

from optitrust import analyze
from optitrust.features import part_features, session_gains
from optitrust.synth import generate


def test_pipeline_on_synthetic_data(tmp_path):
    data = generate(tmp_path / "data")
    report = analyze.main([str(data), "--out", str(tmp_path / "results"), "--max-miss", "0.1"])
    assert report["auc"] > 0.8
    assert report["chosen_threshold"]["miss_rate"] <= 0.1
    assert len(report["unverified"]) == 20
    assert len(report["repeatability"]) == 3
    assert (tmp_path / "results" / "screening.png").is_file()


def test_threshold_respects_miss_target():
    score = np.array([0.1, 0.2, 0.3, 0.6, 0.7, 0.9, 0.95, 0.4])
    y = np.array([0, 0, 0, 0, 1, 1, 1, 1])
    t = analyze.choose_threshold(score, y, max_miss=0.0)
    assert np.mean(score[y == 1] < t) == 0.0
    assert abs(t - 0.35) < 1e-9  # halfway between the lowest tampered score (0.4) and the next score down (0.3)
    assert np.sum(score[y == 0] >= t) == 1  # the authorized part scoring 0.6 is the price of catching every tampered one


def test_calibration_cancels_lighting_drift(tmp_path):
    """The same part shot in a dim and a bright session should give similar brightness
    features once the gray card is used."""
    data = generate(tmp_path / "data")
    shots = sorted((data / "repeat" / "auth01").iterdir())
    raw = [part_features(s)["crosspol_mean"] for s in shots]
    cal = [part_features(s, session_gains(data, s))["crosspol_mean"] for s in shots]
    assert abs(cal[0] - cal[1]) < abs(raw[0] - raw[1]) / 3


def test_wilson_interval_bounds():
    lo, hi = analyze.wilson(0, 10)
    assert lo == 0.0 and 0.2 < hi < 0.35
