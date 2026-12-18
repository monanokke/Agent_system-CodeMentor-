"""Re-run saved reference programs and reuse checks locally, without changing the original run."""

import argparse
import json
from pathlib import Path

from evaluation.data import ROOT, save
from sandbox import run_python


def recheck(records, students):
    checks = []
    for item in records:
        code = students[item["test_id"]]
        previous = None
        for event in item["events"]:
            data = event.get("result")
            if event["stage"] == "ExerciseReview":
                previous = data
            if event["stage"] != "exercise_tests" or not previous or not data:
                continue
            tests = data["test_results"]
            results = []
            for t in tests:
                case = t["test_case"]
                current = []
                for program in (previous["reference_code"], code):
                    out, error = run_python(program, case["input_data"])
                    current.append(
                        error is None
                        and out.rstrip() == case["expected_output"].rstrip()
                    )
                results.append(current)
            checks.append(
                {
                    "test_id": item["test_id"],
                    "repeat": item["repeat"],
                    "previously_passed": data["overall_passed"],
                    "examples": len(tests),
                    "reference_passed": sum(v[0] for v in results),
                    "student_passed": sum(v[1] for v in results),
                }
            )
            previous = None
    return checks


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--run", required=True, type=lambda s: int(s.removeprefix("run_"))
    )
    folder = ROOT / "results" / f"run_{parser.parse_args().run:03d}"

    def read(path: Path):
        return json.loads(path.read_text(encoding="utf8"))

    students = {s["test_id"]: s["student_code"] for s in read(folder / "dataset.json")}
    results = recheck(read(folder / "results.json"), students)
    save(folder / "recheck.json", results)
    print(
        "Проверено вариантов",
        len(results),
        "Из них ранее не проходили, а теперь проходят",
        sum(
            not r["previously_passed"] and r["reference_passed"] == r["examples"]
            for r in results
        ),
    )
    print(folder / "recheck.json")
