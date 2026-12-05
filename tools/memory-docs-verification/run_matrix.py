#!/usr/bin/env python3
"""Compile and exercise actual docs examples against both published releases.

A failed Maven invocation is accepted for a mutation only when all selected tests
ran and exactly the expected methods failed with the missing-context NPE.
Dependency, compiler, timeout, or unrelated failures never count as reproduction.
"""

import argparse
import datetime
import json
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from extract_doc_examples import FRAMEWORK_VERSIONS, extract


ROOT = Path(__file__).resolve().parent
TESTS = {
    "readMemoryUsesTheConfiguredStoreAndReturnsSeededData",
    "readMemoryReturnsNotFoundForAnAbsentKey",
    "writeMemoryChangesTheConfiguredStore",
    "differentThreadsReadTheSameStoreWithoutReusingConversationHistory",
    "tutorialReadsUserIdFromFrameworkInjectedMetadata",
    "statefulToolReceivesTheActualStateConfigAndStore",
    "modifyingToolReturnsItsStateUpdateToTheGraph",
}
EXPECTED_FAILURES = {
    "fixed": set(),
    "legacy-key": TESTS - {"modifyingToolReturnsItsStateUpdateToTheGraph"},
    "legacy-state-keys": {"statefulToolReceivesTheActualStateConfigAndStore",
                          "modifyingToolReturnsItsStateUpdateToTheGraph"},
}


def parse_reports(directory: Path) -> list[dict]:
    results = []
    for path in sorted(directory.glob("TEST-*.xml")):
        tree = ET.parse(path)
        for case in tree.getroot().findall("testcase"):
            problem = case.find("failure")
            if problem is None:
                problem = case.find("error")
            results.append({"class": case.get("classname"), "name": case.get("name"),
                            "seconds": float(case.get("time", "0")),
                            "status": "skipped" if case.find("skipped") is not None else
                                      "failed" if problem is not None else "passed",
                            "problem_type": problem.get("type") if problem is not None else None,
                            "problem": (problem.text or "") if problem is not None else ""})
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--maven", default="mvn")
    parser.add_argument("--version", choices=["all", *FRAMEWORK_VERSIONS], default="all")
    parser.add_argument("--output", type=Path, default=ROOT / "results")
    args = parser.parse_args()
    versions = list(FRAMEWORK_VERSIONS) if args.version == "all" else [args.version]
    args.output = args.output.resolve()
    args.output.mkdir(parents=True, exist_ok=True)
    summary = {"started_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
               "website_base": subprocess.check_output(
                   ["git", "rev-parse", "HEAD"], cwd=args.repo, text=True).strip(),
               "test_scope": "Actual documentation classes in three release lines; real framework and Store; scripted ChatModel only",
               "cases": []}
    summary_path = args.output / "summary.json"
    try:
        for version in versions:
            for mode in EXPECTED_FAILURES:
                framework = FRAMEWORK_VERSIONS[version]
                case_dir = args.output / framework / mode
                case_dir.mkdir(parents=True, exist_ok=True)
                manifest = extract(args.repo.resolve(), version, ROOT / "src/main/java",
                                   mode == "legacy-key", mode == "legacy-state-keys")
                (case_dir / "extraction.json").write_text(
                    json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                command = [sys.executable, str(ROOT / "maven_with_env.py"), args.maven,
                           "-B", "-ntp", "-U", f"-Dframework.version={framework}", "clean", "test"]
                current = version == "2.1.x"
                selected_tests = EXPECTED_FAILURES["legacy-state-keys"] if current else TESTS
                if current:
                    command.append("-Pcurrent-context")
                print(f"Running {framework} {mode}", flush=True)
                with (case_dir / "maven.log").open("w", encoding="utf-8") as log:
                    completed = subprocess.run(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
                                               timeout=600)
                reports = ROOT / "target/surefire-reports"
                tests = parse_reports(reports)
                if reports.exists():
                    archived_reports = case_dir / "surefire-reports"
                    if archived_reports.exists():
                        shutil.rmtree(archived_reports)
                    shutil.copytree(reports, archived_reports)
                actual_failures = {test["name"] for test in tests if test["status"] == "failed"}
                expected_failures = EXPECTED_FAILURES[mode] & selected_tests
                problems = []
                if len(tests) != len(selected_tests) or {test["name"] for test in tests} != selected_tests:
                    problems.append(f"Expected the exact {len(selected_tests)} selected runtime tests to execute")
                if any(test["status"] == "skipped" for test in tests):
                    problems.append("A runtime test was skipped")
                if actual_failures != expected_failures:
                    problems.append(f"Unexpected failing tests: {sorted(actual_failures)}")
                if (completed.returncode == 0) != (mode == "fixed"):
                    problems.append(f"Unexpected Maven exit code {completed.returncode}")
                for test in tests:
                    if test["status"] != "failed":
                        continue
                    # ReactAgent's default processor can turn the NPE into a
                    # tool error message. Require its precise null dereference
                    # as observed by the unchanged positive assertion.
                    evidence = test["problem"]
                    context_type = "RunnableConfig." if mode == "legacy-key" else (
                        "OverAllState.value(" if test["name"].startswith("stateful") else "Map.put(")
                    if not all(marker in evidence for marker in ("Cannot invoke", context_type, "is null")):
                        problems.append(f"Failure lacks precise missing-context evidence: {test['name']}")
                result = {"docs_version": version, "framework_version": framework, "mode": mode,
                          "maven_exit_code": completed.returncode, "tests_run": len(tests),
                          "passed": sum(test["status"] == "passed" for test in tests),
                          "failed": len(actual_failures), "expected_failures": sorted(expected_failures),
                          "expectations_met": not problems, "problems": problems, "tests": tests,
                          "log": str((case_dir / "maven.log").relative_to(args.output))}
                summary["cases"].append(result)
                summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                print(f"{framework} {mode}: {result['passed']} passed, {result['failed']} failed; "
                      f"expectations_met={result['expectations_met']}", flush=True)
                if problems:
                    for problem in problems:
                        print(problem, flush=True)
                    return 1
        summary["completed_at"] = datetime.datetime.now(datetime.timezone.utc).isoformat()
        summary["all_expectations_met"] = True
        summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return 0
    finally:
        # Leave the workspace with the documented fixed code, even after a failure.
        extract(args.repo.resolve(), "1.x", ROOT / "src/main/java")


if __name__ == "__main__":
    raise SystemExit(main())
