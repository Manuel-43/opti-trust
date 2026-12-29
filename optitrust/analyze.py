"""Measure how well the optical features separate clean parts from tampered ones.

Folder layout:
    data/
      authorized/<part_id>/   parts from authorized distributors (negatives)
      tampered/<part_id>/     positive controls: authorized parts you sanded, re-coated or re-marked
      unverified/<part_id>/   marketplace parts: scored, NOT used to measure accuracy
      unknown/<part_id>/      any other parts to score
      repeat/<part_id>/<shoot>/   the same part photographed in different sessions
      sessions/<session>/     gray-card photos, one per lighting mode (see docs)
    Each part folder: brightfield.jpg raking.jpg crosspol.jpg uv.jpg [session.txt]

Accuracy is measured only on authorized vs tampered, where the truth is known.

Usage:
    python -m optitrust.analyze data/
    python -m optitrust.analyze data/ --max-miss 0.05
    python -m optitrust.analyze --demo                  # synthetic test data
"""
import argparse
import json
import math
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score, roc_curve
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from .features import part_features, session_gains

NEG, POS = "authorized", "tampered"


def collect(root: Path, group: str):
    d = root / group
    if not d.is_dir():
        return [], []
    ids, rows = [], []
    for p in sorted(x for x in d.iterdir() if x.is_dir()):
        ids.append(p.name)
        rows.append(part_features(p, session_gains(root, p)))
    return ids, rows


def wilson(k: int, n: int, z: float = 1.96):
    """95% confidence interval for a rate k/n. Honest error bars for small samples."""
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (max(0.0, c - h), min(1.0, c + h))


def choose_threshold(score, y, max_miss: float) -> float:
    """Highest threshold whose miss rate on known-tampered parts stays within max_miss.
    A higher threshold means fewer false alarms, so we take the highest one that is still safe."""
    pos = score[y == 1]
    cands = np.unique(np.concatenate([[0.0], score, [1.0]]))
    ok = [t for t in cands if np.mean(pos < t) <= max_miss + 1e-12]
    t = float(max(ok)) if ok else 0.0
    below = score[score < t]
    # Sit halfway into the gap below, so a part scoring just under the edge is still caught.
    return float((t + below.max()) / 2) if below.size else t


def rates(score, y, t):
    pos, neg = score[y == 1], score[y == 0]
    misses, false_alarms = int((pos < t).sum()), int((neg >= t).sum())
    return {"threshold": round(t, 4),
            "missed_tampered": misses, "n_tampered": int(len(pos)),
            "miss_rate": round(misses / len(pos), 4), "miss_rate_95ci": [round(v, 4) for v in wilson(misses, len(pos))],
            "false_alarms": false_alarms, "n_authorized": int(len(neg)),
            "false_alarm_rate": round(false_alarms / len(neg), 4),
            "false_alarm_rate_95ci": [round(v, 4) for v in wilson(false_alarms, len(neg))]}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("data", nargs="?", type=Path)
    ap.add_argument("--demo", action="store_true", help="generate synthetic parts in demo_data/ and analyse them")
    ap.add_argument("--out", type=Path, default=Path("results"))
    ap.add_argument("--max-miss", type=float, default=0.05,
                    help="largest acceptable share of tampered parts missed when choosing the threshold (default 0.05)")
    a = ap.parse_args(argv)

    if a.demo:
        from .synth import generate
        a.data = generate(Path("demo_data"))
        print("Generated SYNTHETIC demo parts in demo_data/ (not real measurements)")
    if not a.data or not a.data.is_dir():
        ap.error("give a data folder or use --demo")

    ni, nr = collect(a.data, NEG)
    pi, pr = collect(a.data, POS)
    if len(ni) < 3 or len(pi) < 3:
        sys.exit(f"Need at least 3 parts in each of {NEG}/ and {POS}/ (found {len(ni)} and {len(pi)}).\n"
                 "Make positive controls by deliberately tampering with authorized parts: see docs/imaging-protocol.md")
    ids, rows = ni + pi, nr + pr
    y = np.array([0] * len(ni) + [1] * len(pi))

    names = list(rows[0])
    X = np.array([[r[n] for n in names] for r in rows], float)
    keep = ~np.isnan(X).any(axis=0)
    dropped = [n for n, k in zip(names, keep) if not k]
    names = [n for n, k in zip(names, keep) if k]
    X = X[:, keep]
    feat = lambda rs: np.array([[r[n] for n in names] for r in rs], float)

    model = make_pipeline(StandardScaler(), LogisticRegression(C=0.5, class_weight="balanced", max_iter=2000))
    cv = StratifiedKFold(n_splits=min(5, len(ni), len(pi)), shuffle=True, random_state=0)
    score = cross_val_predict(model, X, y, cv=cv, method="predict_proba")[:, 1]
    auc = roc_auc_score(y, score)
    t = choose_threshold(score, y, a.max_miss)
    chosen, at_half = rates(score, y, t), rates(score, y, 0.5)
    failures = [{"id": i, "group": (POS if l else NEG), "suspect_score": round(float(s), 3),
                 "problem": "missed tampered part" if l else "false alarm on authorized part"}
                for i, l, s in zip(ids, y, score) if (l == 1 and s < t) or (l == 0 and s >= t)]

    model.fit(X, y)
    coef = model[-1].coef_[0]
    order = np.argsort(-np.abs(coef))

    print("\n=== OptiTrust screening results (cross-validated, authorized vs tampered) ===")
    print(f"Parts: {len(ni)} authorized, {len(pi)} tampered (positive controls)   features: {len(names)}")
    if dropped:
        print(f"Dropped (missing photos): {', '.join(dropped)}")
    print(f"Separation (ROC AUC): {auc:.2f}   (0.5 = coin flip, 1.0 = perfect)")
    print(f"Threshold chosen for at most {a.max_miss:.0%} missed tampered parts: {t:.3f}")
    print(f"  Missed tampered:  {chosen['missed_tampered']}/{chosen['n_tampered']}  "
          f"(95% CI {chosen['miss_rate_95ci'][0]:.0%}-{chosen['miss_rate_95ci'][1]:.0%})")
    print(f"  False alarms:     {chosen['false_alarms']}/{chosen['n_authorized']}  "
          f"(95% CI {chosen['false_alarm_rate_95ci'][0]:.0%}-{chosen['false_alarm_rate_95ci'][1]:.0%})")
    print(f"For comparison at 0.5: missed {at_half['missed_tampered']}, false alarms {at_half['false_alarms']}")
    print(f"Failures at the chosen threshold: {len(failures) or 'none'}")
    for f in failures:
        print(f"  {f['id']:<10} {f['suspect_score']:.2f}  {f['problem']}")
    print("Strongest signals:")
    for j in order[:5]:
        print(f"  {names[j]:<24} {'higher' if coef[j] > 0 else 'lower'} in tampered parts")
    print("Caveat: home-made tampering may be cruder than professional counterfeits; real-world accuracy may be lower.")

    report = {
        "auc": round(float(auc), 4), "max_miss_target": a.max_miss,
        "chosen_threshold": chosen, "at_threshold_0_5": at_half, "failures": failures,
        "top_features": [{"name": names[j], "weight": round(float(coef[j]), 3)} for j in order[:8]],
        "parts": [{"id": i, "group": (POS if l else NEG), "suspect_score": round(float(s), 3)}
                  for i, l, s in zip(ids, y, score)],
        "dropped_features": dropped,
    }

    for group in ("unverified", "unknown"):
        gi, gr = collect(a.data, group)
        if gi:
            s = model.predict_proba(feat(gr))[:, 1]
            report[group] = [{"id": i, "suspect_score": round(float(v), 3), "flag": bool(v >= t)} for i, v in zip(gi, s)]
            print(f"\n{group.capitalize()} parts (scored, not used for accuracy): "
                  f"{int((s >= t).sum())}/{len(gi)} flagged for lab testing")
            for i, v in zip(gi, s):
                print(f"  {i:<10} {v:.2f}  {'SUSPECT' if v >= t else 'not suspect'}")

    rep_root = a.data / "repeat"
    if rep_root.is_dir():
        rep = []
        for p in sorted(x for x in rep_root.iterdir() if x.is_dir()):
            shoots = sorted(x for x in p.iterdir() if x.is_dir())
            if len(shoots) < 2:
                continue
            s = model.predict_proba(feat([part_features(sh, session_gains(a.data, sh)) for sh in shoots]))[:, 1]
            rep.append({"id": p.name, "scores": [round(float(v), 3) for v in s],
                        "spread": round(float(s.max() - s.min()), 3), "verdict_changed": bool(len(set(s >= t)) > 1)})
        if rep:
            report["repeatability"] = rep
            worst = max(r["spread"] for r in rep)
            flips = sum(r["verdict_changed"] for r in rep)
            print(f"\nRepeatability: {len(rep)} parts re-shot. Largest score spread {worst:.2f}; verdict changed for {flips}.")

    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "report.json").write_text(json.dumps(report, indent=2))

    fig, axes = plt.subplots(1, 3, figsize=(14, 4))
    bins = np.linspace(0, 1, 21)
    axes[0].hist(score[y == 0], bins, alpha=0.75, color="#1D9E75", label="Authorized")
    axes[0].hist(score[y == 1], bins, alpha=0.75, color="#D85A30", label="Tampered (controls)")
    axes[0].axvline(t, color="#444441", ls="--", lw=1, label=f"Threshold {t:.2f}")
    axes[0].set_xlabel("Suspect score (cross-validated)")
    axes[0].set_ylabel("Parts")
    axes[0].set_title(f"Separation, AUC {auc:.2f}")
    axes[0].legend(frameon=False, fontsize=9)
    fpr, tpr, _ = roc_curve(y, score)
    axes[1].plot(fpr, tpr, color="#101418", lw=2)
    axes[1].plot([0, 1], [0, 1], color="#B4B2A9", ls=":", lw=1)
    axes[1].scatter([chosen["false_alarm_rate"]], [1 - chosen["miss_rate"]], color="#D85A30", zorder=3,
                    label="Chosen threshold")
    axes[1].set_xlabel("False-alarm rate (authorized flagged)")
    axes[1].set_ylabel("Catch rate (tampered flagged)")
    axes[1].set_title("Trade-off curve (ROC)")
    axes[1].legend(frameon=False, fontsize=9, loc="lower right")
    top = order[:6][::-1]
    axes[2].barh([names[j] for j in top], np.abs(coef[top]), color="#534AB7")
    axes[2].set_xlabel("Influence on suspect score")
    axes[2].set_title("Strongest signals")
    for ax in axes:
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
    fig.tight_layout()
    fig.savefig(a.out / "screening.png", dpi=150)
    print(f"\nSaved {a.out / 'report.json'} and {a.out / 'screening.png'}")
    return report


if __name__ == "__main__":
    main()
