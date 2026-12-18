"""Check the student submissions against all cases without GigaChat."""

from agents.tester import Tester
from evaluation.data import ROOT, cases, load
from sandbox import check_docker


def main():
    check_docker()
    failed = []
    for sample in load(ROOT / "dataset.json"):
        report = Tester.test(
            sample.student_code, cases(sample.examples + sample.hidden_tests)
        )
        hidden = report.test_results[len(sample.examples) :]
        ok = any(not r.passed for r in hidden) == sample.expected.has_error and (
            sample.expected.has_error or report.overall_passed
        )
        print(
            sample.test_id,
            "OK" if ok else "Проверьте разметку",
            sum(r.passed for r in hidden),
            "/",
            len(hidden),
            flush=True,
        )
        if not ok:
            failed.append(sample.test_id)
    if failed:
        raise SystemExit(f"Проверьте {failed}")


if __name__ == "__main__":
    try:
        main()
    except RuntimeError as exc:
        raise SystemExit(str(exc)) from None
