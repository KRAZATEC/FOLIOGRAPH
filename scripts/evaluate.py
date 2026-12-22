"""Run the same seeded probes for every baseline in a temporary vault."""

import json
from pathlib import Path

from foliograph.research import run


def score(pairs):
    known = [
        (truth, flag) for truth, flag in pairs if truth is not None and flag is not None
    ]
    tp = sum(truth and flag for truth, flag in known)
    fp = sum(not truth and flag for truth, flag in known)
    fn = sum(truth and not flag for truth, flag in known)
    return {
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": len(known) - tp - fp - fn,
        "precision": tp / (tp + fp) if tp + fp else None,
        "recall": tp / (tp + fn) if tp + fn else None,
        "abstentions": len(pairs) - len(known),
    }


report = run()
for trial in report["runs"]:
    cases = trial["cases"]
    metrics = {}
    for method in ("B0_name_time_flag", "B1_hash_flag", "B2_signed_bytes"):
        pairs = []
        for case in cases:
            predicted = case[method]
            if method == "B2_signed_bytes":
                predicted = {"MATCH": False, "MISMATCH": True}.get(predicted)
            pairs.append((case["changed_bytes"], predicted))
        metrics[method] = score(pairs)
    # Metadata-only edits intentionally leave the decoded raster intact.
    metrics["B3_pixel_localization"] = score(
        [
            (
                case["case"] == "pixel",
                "pixels" in case["B3_changed_fields"]
                if case["B3_changed_fields"] is not None
                else None,
            )
            for case in cases
        ]
    )
    trial["metrics"] = metrics
    trial["missing_cases"] = sum(case["changed_bytes"] is None for case in cases)
    trial["declared_step_coverage"] = trial["captured_steps"] / trial["scripted_steps"]
report["limits"].append(
    "Integrity uses the file as the unit. Component localization scores only the decoded pixel field. Null precision means no predicted positives."
)
path = Path(__file__).resolve().parents[1] / "docs" / "rc2-raster.json"
path.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf8")
for trial in report["runs"]:
    print(trial["seed"], trial["metrics"]["B3_pixel_localization"])
