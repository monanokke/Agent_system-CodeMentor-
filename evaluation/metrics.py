import argparse
import csv
import json
import math
from statistics import mean, median

from evaluation.audit import audit
from evaluation.data import ROOT, save


def ratio(n, d):
    return round(n / d, 4) if d else None


def score(rows):
    observed = [r for r in rows if r["detected"] is not None]
    tp, tn, fp, fn = [
        sum((r["has_error"], r["detected"]) == pair for r in observed)
        for pair in [(True, True), (False, False), (False, True), (True, False)]
    ]
    times = sorted(r["seconds"] for r in rows)
    result = {
        "count": len(rows),
        "analyzed": len(observed),
        "tp": tp,
        "tn": tn,
        "fp": fp,
        "fn": fn,
        "accuracy": ratio(tp + tn, len(observed)),
        "diagnosis_error_rate": ratio(fp + fn, len(observed)),
        "false_positive_rate": ratio(fp, fp + tn),
        "false_negative_rate": ratio(fn, fn + tp),
        "precision": ratio(tp, tp + fp),
        "recall": ratio(tp, tp + fn),
        "f1": ratio(2 * tp, 2 * tp + fp + fn),
        "success_rate": ratio(sum(r["status"] == "success" for r in rows), len(rows)),
        "failure_rate": ratio(sum(r["status"] != "success" for r in rows), len(rows)),
        "api_calls": sum(r["calls"] for r in rows),
        "tokens": sum(r["tokens"] for r in rows)
        if all(r["tokens"] is not None for r in rows)
        else None,
    }
    candidates = sum(r.get("exercise_candidates", 0) for r in rows)
    result["exercise_candidates"] = candidates
    for name in ("student_reuse", "solution_reuse", "repeats_rejected"):
        result[name + "_rate"] = ratio(sum(r.get(name, 0) for r in rows), candidates)
    for name in ("test_disputes", "invalid_responses", "prompt_chars"):
        result[name] = (
            sum(r[name] for r in rows if name in r)
            if any(name in r for r in rows)
            else None
        )
    if times:
        result.update(
            mean_seconds=round(mean(times), 3),
            median_seconds=median(times),
            p95_seconds=times[math.ceil(0.95 * len(times)) - 1],
        )
    for key in [
        "line_correct",
        "topic_correct",
        "mode_correct",
        "difficulty_correct",
        "fixed",
        "regressed",
        "fix_attempts",
        "examples_passed",
    ]:
        values = [r[key] for r in rows if r[key] is not None]
        result[key] = ratio(sum(values), len(values))
        result[key + "_n"] = len(values)
    for key in ["before", "after"]:
        paired = [r for r in rows if r["after"] is not None]
        result[key + "_pass_rate"] = ratio(
            sum(r[key] for r in paired), sum(r["hidden_count"] for r in paired)
        )
    return result


def export(folder):
    records = json.loads((folder / "results.json").read_text(encoding="utf8"))
    rows = [r["summary"] for r in records]
    metrics = score(rows)
    config = folder / "config.json"
    if config.exists():
        metrics["planned"] = json.loads(config.read_text(encoding="utf8"))["planned"]
    metrics["audit"] = audit(records, metrics.get("planned", len(rows)))
    review = folder / "expert_review.csv"
    if review.exists():
        with review.open(encoding="utf-8-sig", newline="") as stream:
            labels = list(csv.DictReader(stream, delimiter=";"))
        completed = {
            (str(r["test_id"]), str(r["repeat"]))
            for r in rows
            if r["status"] == "success"
        }
        supported = {}
        practice = {
            (str(r["test_id"]), str(r["repeat"]))
            for r in rows
            if r["mode"] == "practice" and r["status"] == "success"
        }
        for label in labels:
            key = label.get("test_id"), label.get("repeat")
            vote = (label.get("gap_supported") or "").strip().lower()
            if key in practice and vote in {"yes", "no"}:
                supported.setdefault(key, set()).add(vote)
        agreed_gaps = sum(len(v) == 1 for v in supported.values())
        result_count = sum(v == {"yes"} for v in supported.values())
        metrics["learning_gap_precision"] = ratio(result_count, agreed_gaps)
        metrics["learning_gap_n"] = agreed_gaps
        decisions = {}
        for label in labels:
            key = label.get("test_id"), label.get("repeat")
            verdict = (label.get("verdict") or "").strip().lower()
            if key in completed and verdict in {"correct", "incorrect"}:
                decisions.setdefault(key, set()).add(verdict)
        wrong = sum(v == {"incorrect"} for v in decisions.values())
        agreed = sum(len(v) == 1 for v in decisions.values())
        metrics["human_review"] = {
            "completed": len(completed),
            "agreed": agreed,
            "incorrect": wrong,
            "disputed": len(decisions) - agreed,
            "unreviewed": len(completed) - len(decisions),
            "error_rate": ratio(wrong, agreed),
        }
        metrics["expert"] = {}
        for key in [
            "relevance",
            "clarity",
            "correctness",
            "difficulty",
            "learning_value",
            "originality",
        ]:
            votes = [
                int(r[key])
                for r in labels
                if (r.get("test_id"), r.get("repeat")) in completed
                and r.get(key) in ("1", "2", "3", "4", "5")
            ]
            metrics["expert"][key] = {
                "n": len(votes),
                "mean": ratio(sum(votes), len(votes)),
            }
    dimensions = [
        v["mean"] for v in metrics.get("expert", {}).values() if v["mean"] is not None
    ]
    metrics["educational_quality_5"] = (
        round(mean(dimensions), 3) if len(dimensions) == 6 else None
    )
    metrics["by_level"] = {
        level: score([r for r in rows if r["level"] == level])
        for level in sorted({r["level"] for r in rows})
    }
    events = [e for r in records for e in r["events"] if "agent" in e]
    metrics["mean_api_seconds"] = {
        a: round(mean(e["seconds"] for e in events if e["agent"] == a), 3)
        for a in sorted({e["agent"] for e in events})
    }
    save(folder / "metrics.json", metrics)
    if rows:
        with (folder / "summary.csv").open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(
                f,
                fieldnames=list(dict.fromkeys(k for row in rows for k in row)),
                delimiter=";",
            )
            writer.writeheader()
            writer.writerows(rows)
    return metrics


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--run", required=True, type=lambda s: int(s.removeprefix("run_"))
    )
    print(
        json.dumps(
            export(ROOT / "results" / f"run_{parser.parse_args().run:03d}"), indent=2
        )
    )
