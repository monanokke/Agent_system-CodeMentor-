import argparse
import csv
import json
import os
from time import perf_counter

from dotenv import load_dotenv

from agents.llm_utils import connect, trace
from agents.tester import Tester
from evaluation.audit import token_counts
from evaluation.data import ROOT, cases, load, save
from evaluation.metrics import export
from main import mentor
from sandbox import SandboxError, run_python


def evaluate(sample, repeat, client, runner=run_python):
    events = []
    record = {}
    start = perf_counter()
    expected = sample.expected

    def last(stage):
        return next(
            (
                e["result"]
                for e in reversed(events)
                if e["stage"] == stage and "result" in e
            ),
            None,
        )

    token = trace.set(events)
    try:
        task, examples = sample.public()
        lesson, exercise = mentor(
            task, sample.student_code, client, runner, examples, level=sample.difficulty
        )
        record.update(exercise=exercise.model_dump(), lesson=lesson.model_dump())
        status = "success"
    except Exception as exc:  # noqa: BLE001 - isolate failures per submission
        status = (
            "environment_error" if isinstance(exc, SandboxError) else "pipeline_error"
        )
        record["error"] = (
            str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__
        )
    finally:
        trace.reset(token)
    seconds = round(perf_counter() - start, 3)
    approved = last("approved")
    before = after = None
    try:
        hidden = cases(sample.hidden_tests)

        def check(code, key):
            tests = Tester.test(code, hidden, runner)
            record[key] = tests.model_dump()
            return sum(r.passed for r in tests.test_results)

        before = check(sample.student_code, "hidden_before")
        if approved:
            after = check(approved["optimized_code"], "hidden_after")
    except Exception as exc:  # noqa: BLE001 - isolate failures per submission
        record["control_error"] = type(exc).__name__
        status = "control_error"
    analysis = last("merged_analysis") or last("AnalysisResult")
    errors = analysis["errors"] if analysis else None
    teacher = last("TeacherExplanation")
    goal = last("selected_goal") or (teacher["priorities"][0] if teacher else {})
    checks = [e["result"] for e in events if e["stage"] == "exercise_check"]
    calls = [e for e in events if "agent" in e]
    total = len(sample.hidden_tests)
    record["summary"] = {
        "test_id": sample.test_id,
        "task_id": sample.task_id,
        "repeat": repeat,
        "level": sample.difficulty,
        "status": status,
        "has_error": expected.has_error,
        "detected": bool(errors) if errors is not None else None,
        "line_correct": any(e["line"] == expected.error_line for e in errors)
        if errors is not None and expected.error_line
        else None,
        "expected_topic": expected.target_topic,
        "topic": goal.get("topic_id"),
        "topic_correct": goal["topic_id"] == expected.target_topic
        if goal and expected.target_topic
        else None,
        "mode": goal.get("mode"),
        "mode_correct": goal["mode"] == expected.expected_mode if goal else None,
        "difficulty": goal.get("difficulty"),
        "difficulty_correct": goal["difficulty"] == expected.difficulty
        if goal
        else None,
        "hidden_count": total,
        "before": before,
        "after": after,
        "fixed": after == total if after is not None and before < total else None,
        "regressed": after < total if after is not None and before == total else None,
        "examples_passed": last("exercise_tests")["overall_passed"]
        if last("exercise_tests")
        else None,
        "fix_attempts": sum(
            e["stage"] == "FixedResult" and "result" in e for e in calls
        ),
        "agents_completed": len({e["agent"] for e in calls if "result" in e}),
        "calls": len(calls),
        "tokens": sum(e["tokens"] for e in calls)
        if calls and all(e.get("tokens") is not None for e in calls)
        else None,
        "seconds": seconds,
        "exercise_candidates": len(checks),
        "student_reuse": sum(c["student_reuse"] for c in checks),
        "solution_reuse": sum(c["solution_reuse"] for c in checks),
        "repeats_rejected": sum(any(c.values()) for c in checks),
        "test_disputes": sum(
            not t["passed"] for t in (last("plan_checks") or {}).get("test_results", [])
        ),
        "invalid_responses": sum("validation_error" in e for e in calls),
        "prompt_chars": sum(e["prompt_chars"] for e in calls),
        "raw_topic": teacher["priorities"][0]["topic_id"] if teacher else None,
        "raw_mode": teacher["priorities"][0]["mode"] if teacher else None,
    }
    record["events"] = events
    return {
        "test_id": sample.test_id,
        "title": sample.title,
        "repeat": repeat,
        "status": status,
        **record,
    }


def batch(folder, rows, repeat, client, runner=run_python):
    path = folder / "results.json"
    records = json.loads(path.read_text(encoding="utf8"))
    done = {
        (r["test_id"], r["repeat"])
        for r in records
        if r["summary"]["status"] == "success"
    }
    for i in range(1, repeat + 1):
        for row in rows:
            key = (row.test_id, i)
            if key in done:
                continue
            print(
                f"{folder.name} • тест {row.test_id} • повтор {i}/{repeat}", flush=True
            )
            record = evaluate(row, i, client, runner)
            for previous in records:
                if (previous["test_id"], previous["repeat"]) == key:
                    tokens, gaps = token_counts(previous)
                    record["prior_tokens"] = tokens + previous.get("prior_tokens", 0)
                    record["prior_missing"] = gaps + previous.get("prior_missing", 0)
            records = [r for r in records if (r["test_id"], r["repeat"]) != key] + [
                record
            ]
            records.sort(key=lambda r: (r["test_id"], r["repeat"]))
            save(path, records)
            export(folder)
            print(record["summary"]["status"], record.get("error", ""), flush=True)
            if record.get("error") in {
                "AuthenticationError",
                "ForbiddenError",
                "RateLimitError",
                "NotFoundError",
            }:
                raise SystemExit(
                    "Проверьте доступ и лимиты GigaChat, затем продолжите с --resume "
                    + folder.name
                )
    print("Отчёт", folder)
    metrics = export(folder)
    print(
        "Обработано",
        metrics["count"],
        "Успешная доля",
        metrics["success_rate"],
        "F1",
        metrics["f1"],
    )


def positive(s):
    value = int(s)
    if value < 1:
        raise argparse.ArgumentTypeError("Нужно положительное число")
    return value


def main():
    load_dotenv()
    p = argparse.ArgumentParser()
    group = p.add_mutually_exclusive_group()
    group.add_argument("--id", type=positive)
    group.add_argument(
        "--ids",
        nargs="+",
        type=positive,
        help="Номера тестов через пробел, каждый один раз",
    )
    group.add_argument("--limit", type=positive)
    group.add_argument("--resume", type=lambda s: positive(s.removeprefix("run_")))
    p.add_argument("--repeat", type=positive)
    p.add_argument("--level", choices=["beginner", "intermediate", "advanced"])
    args = p.parse_args()
    base = ROOT / "results"
    model = os.getenv("GIGACHAT_MODEL", "GigaChat-3-Ultra")
    if args.resume:
        if args.level or args.repeat:
            p.error("При продолжении используются сохранённые параметры")
        folder = base / f"run_{args.resume:03d}"
        if not (folder / "config.json").exists():
            p.error("Нет такого запуска")
        config = json.loads((folder / "config.json").read_text(encoding="utf8"))
        if config["model"] != model:
            p.error("Выберите исходную модель " + config["model"])
        rows = load(folder / "dataset.json")
        repeat = config["repeat"]
    else:
        rows = [
            s
            for s in load(ROOT / "dataset.json")
            if (not args.id or s.test_id == args.id)
            and (not args.level or s.difficulty == args.level)
        ][: args.limit]
        if args.ids:
            indexed = {s.test_id: s for s in rows}
            missing = sorted(set(args.ids) - indexed.keys())
            if missing:
                p.error(f"Нет тестов в выбранном наборе: {missing}")
            rows = [indexed[i] for i in dict.fromkeys(args.ids)]
        if not rows:
            p.error("Нет подходящих примеров")
        repeat = args.repeat or 1
    key = os.getenv("GIGACHAT_CREDENTIALS")
    if not key:
        p.error("Укажите GIGACHAT_CREDENTIALS в .env")
    if not args.resume:
        base.mkdir(exist_ok=True)
        n = (
            max(
                (int(f.name[4:]) for f in base.glob("run_*") if f.name[4:].isdigit()),
                default=0,
            )
            + 1
        )
        folder = base / f"run_{n:03d}"
        folder.mkdir()
        save(folder / "dataset.json", [s.model_dump() for s in rows])
        save(folder / "results.json", [])
        save(
            folder / "config.json",
            {"model": model, "repeat": repeat, "planned": len(rows) * repeat},
        )
        with (folder / "expert_review.csv").open(
            "w", encoding="utf-8-sig", newline=""
        ) as f:
            writer = csv.writer(f, delimiter=";")
            writer.writerow(
                [
                    "test_id",
                    "repeat",
                    "reviewer",
                    "relevance",
                    "clarity",
                    "correctness",
                    "difficulty",
                    "learning_value",
                    "originality",
                    "verdict",
                    "gap_supported",
                ]
            )
            for i in range(1, repeat + 1):
                writer.writerows([[s.test_id, i] + [""] * 9 for s in rows])
    with connect(key) as client:
        batch(folder, rows, repeat, client)


if __name__ == "__main__":
    main()
