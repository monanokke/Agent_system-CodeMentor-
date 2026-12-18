"""Read an in-progress experiment without calling GigaChat or changing reports."""

import argparse
import json
from collections import defaultdict
from pathlib import Path
from statistics import mean


def token_counts(record):
    calls = [e for e in record["events"] if "agent" in e]
    values = [e.get("tokens") for e in calls]
    return sum(v for v in values if v is not None), sum(v is None for v in values)


def checks(row):
    flags = {}
    if row["detected"] is not None:
        flags["diagnosis"] = row["has_error"] == row["detected"]
    for key in [
        "line_correct",
        "topic_correct",
        "mode_correct",
        "difficulty_correct",
        "examples_passed",
    ]:
        if row[key] is not None:
            flags[key] = row[key]
    if row["after"] is not None:
        flags["hidden_tests"] = row["after"] == row["hidden_count"]
    return flags


def audit(records, planned):
    errors = defaultdict(list)
    mismatches = defaultdict(list)
    complete = []
    passed = failed = unscored = known = missing = 0
    for r in records:
        row = r["summary"]
        label = f"{r['test_id']}/{r['repeat']}"
        used, gaps = token_counts(r)
        known += used + r.get("prior_tokens", 0)
        missing += gaps + r.get("prior_missing", 0)
        if not gaps and row["calls"]:
            complete.append(used)
        if row["status"] != "success":
            stage = next(
                (e["stage"] for e in reversed(r["events"]) if "agent" in e),
                "до запроса",
            )
            reason = r.get("control_error") or r.get("error") or row["status"]
            errors[f"{stage} — {reason}"].append(label)
            continue
        flags = checks(row)
        problems = [k for k, v in flags.items() if not v]
        if problems:
            failed += 1
            for key in problems:
                mismatches[key].append(label)
        elif {
            "diagnosis",
            "mode_correct",
            "difficulty_correct",
            "examples_passed",
            "hidden_tests",
        } <= flags.keys() and (not row["expected_topic"] or "topic_correct" in flags):
            passed += 1
        else:
            unscored += 1
    remaining = max(0, planned - len(records))
    estimate = (
        round(mean(complete) * remaining)
        if complete and not missing and len(complete) == len(records)
        else None
    )
    return {
        "recorded_tokens": known,
        "missing_calls": missing,
        "estimated_remaining": estimate,
        "estimated_total": known + estimate if estimate is not None else None,
        "planned": planned,
        "processed": len(records),
        "success": passed + failed + unscored,
        "passed": passed,
        "mismatch": failed,
        "unscored": unscored,
        "mismatch_rate": round(failed / (passed + failed), 4)
        if passed + failed
        else None,
        "errors": dict(errors),
        "mismatches": dict(mismatches),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=lambda s: int(s.removeprefix("run_")))
    args = parser.parse_args()
    base = Path(__file__).parent / "results"
    runs = [
        int(p.name[4:])
        for p in base.glob("run_*")
        if p.name[4:].isdigit() and (p / "config.json").exists()
    ]
    if not runs or args.run is not None and args.run not in runs:
        parser.error("Нет такого запуска")
    folder = base / f"run_{args.run or max(runs):03d}"
    records = json.loads((folder / "results.json").read_text(encoding="utf8"))
    planned = json.loads((folder / "config.json").read_text(encoding="utf8"))["planned"]
    a = audit(records, planned)
    print(folder.name, "Обработано", len(records), "из", planned)
    print("Завершено", a["success"], "Сбоев", len(records) - a["success"])
    print(
        "Все проверки пройдены",
        a["passed"],
        "Есть расхождения",
        a["mismatch"],
        "Недостаточно данных",
        a["unscored"],
    )
    if a["mismatch_rate"] is not None:
        print(f"Доля расхождений среди оценённых ответов {a['mismatch_rate']:.1%}")
    print(
        "Учтено токенов",
        a["recorded_tokens"],
        "Запросов без счётчика",
        a["missing_calls"],
    )
    if a["estimated_total"] is not None:
        print(
            "При текущем среднем на оставшиеся",
            a["estimated_remaining"],
            "на весь проход",
            a["estimated_total"],
        )
        print(
            "Без будущих повторных запусков. Состав задач и число сбоев могут изменить расход."
        )
    else:
        print("Для прогноза не хватает данных. Проверьте расход в кабинете GigaChat.")
    for field, title in [
        ("errors", "Последний этап и причина сбоя"),
        ("mismatches", "Расхождения в завершённых ответах"),
    ]:
        if a[field]:
            print(title, "(test_id/повтор)")
            for cause, ids in a[field].items():
                print(len(ids), cause, ", ".join(ids))


if __name__ == "__main__":
    main()
