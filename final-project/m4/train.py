"""Train only on training windows and freeze both cutoffs on calibration windows."""

from __future__ import annotations

import warnings
from collections import Counter
from dataclasses import dataclass

import numpy as np
from sklearn.exceptions import ConvergenceWarning
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from features import FEATURES, METHODS, ML, PILOT_FEATURES, vector
from m3_core import MAX_CALIBRATION_FALSE_POSITIVE_PERCENT, METHOD, calibrate

DIGITS = 8


@dataclass(frozen=True)
class Detector:
    model: Pipeline
    calibration: dict

    def thresholds(self):
        return {m: self.calibration[m]["selected_threshold"] for m in METHODS}

    def stricter_thresholds(self):
        return {m: stricter_cut(self.calibration[m]) for m in METHODS}

    def parameters(self):
        scale = self.model.named_steps["scale"]
        logreg = self.model.named_steps["logreg"]
        parameters = {
            "feature_order": list(FEATURES[: self.model.n_features_in_]),
            "score_decimals": DIGITS,
            "positive_label": "suspicious",
            "mean": scale.mean_.tolist(),
            "scale": scale.scale_.tolist(),
            "coefficients": logreg.coef_[0].tolist(),
            "intercept": logreg.intercept_[0].item(),
            "iterations": int(logreg.n_iter_[0]),
            "solver": logreg.solver,
            "C": logreg.C,
            "max_iter": logreg.max_iter,
            "tolerance": logreg.tol,
            "thresholds": self.thresholds(),
        }
        if self.model.n_features_in_ == len(FEATURES):
            parameters["diagnostic_4pct_thresholds"] = self.stricter_thresholds()
        return parameters


def stricter_cut(record):
    eligible = [
        p for p in record["operating_points"] if p["false_positives"] * 100 <= 4 * record["benign_windows"]
    ]
    return max(eligible, key=lambda p: (p["true_positives"], -p["false_positives"]))["threshold"]


def matrix(windows):
    return np.asarray([vector(w) for w in windows], dtype=float)


def fit(training, labels, *, pilot=False):
    x = matrix(training)
    if pilot:
        x = x[:, : len(PILOT_FEATURES)]
    y = np.array([int(labels[w.key].label == "suspicious") for w in training])
    if len(set(y)) != 2:
        raise ValueError("training requires both classes")
    model = Pipeline(
        [
            ("scale", StandardScaler()),
            ("logreg", LogisticRegression(C=1.0, solver="lbfgs", max_iter=2000, tol=1e-8)),
        ]
    )
    with warnings.catch_warnings():
        warnings.simplefilter("error", ConvergenceWarning)
        return model.fit(x, y)


def scores(model, windows):
    probability = model.predict_proba(matrix(windows)[:, : model.n_features_in_])[:, 1]
    if not np.isfinite(probability).all():
        raise ValueError("non-finite model score")
    return {METHOD: [w.failure_count for w in windows], ML: [round(float(p), DIGITS) for p in probability]}


def choose_probability_cutoff(probabilities, outcomes):
    """Sweep scores as whole tie groups, including a zero-alert operating point."""
    counts = Counter(zip(probabilities, outcomes, strict=True))
    totals = Counter(outcomes)
    pos, neg = totals["suspicious"], totals["benign"]
    if not pos or not neg or pos + neg != len(outcomes):
        raise ValueError("calibration requires both classes and valid labels")
    if not all(0.0 <= value <= 1.0 for value in probabilities):
        raise ValueError("invalid probability")
    # Above the largest representable score, including an exact 1.0.
    points = [{"threshold": 1.00000001, "true_positives": 0, "false_positives": 0}]
    tp = fp = 0
    for value in sorted(set(probabilities), reverse=True):
        tp += counts[value, "suspicious"]
        fp += counts[value, "benign"]
        points.append({"threshold": value, "true_positives": tp, "false_positives": fp})
    eligible = [
        p for p in points if p["false_positives"] * 100 <= MAX_CALIBRATION_FALSE_POSITIVE_PERCENT * neg
    ]
    best = max(eligible, key=lambda p: (p["true_positives"], -p["false_positives"], p["threshold"]))
    return {
        "selected_threshold": best["threshold"],
        "benign_windows": neg,
        "suspicious_windows": pos,
        "selected_recall": best["true_positives"] / pos,
        "selected_false_positive_rate": best["false_positives"] / neg,
        "target_false_positive_rate": MAX_CALIBRATION_FALSE_POSITIVE_PERCENT / 100,
        "zero_alerts": not (best["true_positives"] or best["false_positives"]),
        "operating_points": points,
    }


def fit_and_calibrate(training, train_refs, calibration, cal_refs, *, pilot=False):
    if {w.run_id for w in training} & {w.run_id for w in calibration}:
        raise ValueError("training and calibration overlap")
    model = fit(training, train_refs, pilot=pilot)
    labels = {w.key: cal_refs[w.key].label for w in calibration}
    values = scores(model, calibration)
    return Detector(
        model,
        {
            METHOD: calibrate(calibration, labels),
            ML: choose_probability_cutoff(values[ML], [labels[w.key] for w in calibration]),
        },
    ), values
