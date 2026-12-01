#!/usr/bin/env python3
"""Summarise a Portal JUnit run (Surefire + JaCoCo) and check it against the reported defects.

Run the Portal suite first (from the repository folder):
    cd portal ; .\\mvnw.cmd test "-Dmaven.test.failure.ignore=true" ; cd ..     (macOS/Linux: ./mvnw ...)
Then:
    python tests/portal_results.py            # print the summary
    python tests/portal_results.py --save     # also write docs/results/portal.txt (dated, with your name)
    python tests/portal_results.py --ci       # exit 1 unless the failing tests are exactly tests/known-defects.txt

Our qa/ tests assert the behaviour the Requirements demand, so on the vendor build they fail: each failure is the
evidence for one GitHub issue (listed in tests/known-defects.txt). The check passes while the failing tests are
exactly that list. It fails when any other test fails (a regression or a broken test) and when a listed test
starts to pass (the vendor fixed that defect: re-test it, close the issue and remove the line).
Standard library only.
"""
import csv
import datetime
import glob
import os
import platform
import subprocess
import sys
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
REPORTS = os.path.join(ROOT, "portal", "target", "surefire-reports")
JACOCO = os.path.join(ROOT, "portal", "target", "site", "jacoco", "jacoco.csv")
KNOWN = os.path.join(HERE, "known-defects.txt")
RESULTS = os.path.join(ROOT, "docs", "results", "portal.txt")


def who():
    try:
        return subprocess.run(["git", "config", "user.name"], cwd=ROOT, capture_output=True,
                              text=True).stdout.strip() or "unknown"
    except OSError:
        return "unknown"


def load_known():
    known = {}
    with open(KNOWN, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#"):
                test, code, issue, req = line.split()[:4]
                known[test] = (code, issue, req)
    return known


def load_runs():
    files = sorted(glob.glob(os.path.join(REPORTS, "TEST-*.xml")))
    if not files:
        sys.exit("No Surefire reports in portal/target/surefire-reports: run the Portal tests first "
                 "(cd portal ; ./mvnw test -Dmaven.test.failure.ignore=true).")
    cases = []
    for path in files:
        for tc in ET.parse(path).getroot().iter("testcase"):
            if tc.find("skipped") is not None:
                status = "skipped"
            elif tc.find("failure") is not None or tc.find("error") is not None:
                status = "failed"
            else:
                status = "passed"
            cases.append((tc.get("classname"), tc.get("name"), status))
    return cases


def coverage():
    if not os.path.exists(JACOCO):
        return None
    rows = list(csv.DictReader(open(JACOCO, encoding="utf-8")))

    def pct(sel, kind):
        missed = sum(int(r[kind + "_MISSED"]) for r in sel)
        covered = sum(int(r[kind + "_COVERED"]) for r in sel)
        return 100.0 * covered / (missed + covered) if missed + covered else 0.0
    service = [r for r in rows if r["PACKAGE"].endswith(".service")]
    return {"portal_lines": pct(rows, "LINE"), "portal_branches": pct(rows, "BRANCH"),
            "service_lines": pct(service, "LINE"), "service_branches": pct(service, "BRANCH")}


def main(argv):
    ci, save = "--ci" in argv, "--save" in argv
    known = load_known()
    cases = load_runs()
    failing = {f"{c}#{n}" for c, n, s in cases if s == "failed"}
    vendor = [x for x in cases if ".qa." not in x[0]]
    ours = [x for x in cases if ".qa." in x[0]]

    def count(group, status):
        return sum(1 for x in group if x[2] == status)

    unexpected = sorted(failing - set(known))
    fixed = sorted(t for t in known if t not in failing and any(f"{c}#{n}" == t for c, n, _ in cases))
    missing = sorted(t for t in known if not any(f"{c}#{n}" == t for c, n, _ in cases))
    gate_ok = not unexpected and not fixed and not missing

    out = [f"Portal JUnit run: {len(cases)} tests, {count(cases, 'passed')} passed, {count(cases, 'failed')} failed, "
           f"{count(cases, 'skipped')} skipped",
           f"  vendor's own tests : {len(vendor)} tests, {count(vendor, 'passed')} passed, {count(vendor, 'failed')} failed",
           f"  our qa/ tests      : {len(ours)} tests, {count(ours, 'passed')} passed, {count(ours, 'failed')} failed",
           "", "Failing tests and the defect each one reproduces:"]
    for t in sorted(failing):
        code, issue, req = known.get(t, ("?", "?", "?"))
        out.append(f"  {issue:>4} {code:4} {req:7} {t.replace('com.halcyon.uniplace.', '')}")
    cov = coverage()
    if cov:
        out += ["", "Coverage (JaCoCo, all Portal tests): "
                f"service layer {cov['service_lines']:.1f}% of lines and {cov['service_branches']:.1f}% of branches; "
                f"whole Portal {cov['portal_lines']:.1f}% of lines and {cov['portal_branches']:.1f}% of branches"]
    out += ["", "Check against tests/known-defects.txt: " + ("PASS - the failing tests are exactly the "
            f"{len(known)} reported defect tests" if gate_ok else "FAIL")]
    out += [f"  unexpected failure (not a reported defect): {t}" for t in unexpected]
    out += [f"  now passes (defect fixed? re-test, close the issue, remove the line): {t}" for t in fixed]
    out += [f"  listed but not run: {t}" for t in missing]
    text = "\n".join(out)
    print(text)

    if save:
        header = ["Suite: portal  (cd portal; mvnw test -Dmaven.test.failure.ignore=true; "
                  "python tests/portal_results.py --save)",
                  f"Run by: {who()}  on {datetime.datetime.now():%d/%m/%Y %H:%M}",
                  f"Machine: {platform.system()} {platform.release()}, Python {platform.python_version()}",
                  "Result: FAIL (defects found): " + ("the failing tests are exactly the reported defect tests"
                                                       if gate_ok else "see the check below"),
                  "-" * 72]
        os.makedirs(os.path.dirname(RESULTS), exist_ok=True)
        with open(RESULTS, "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(header) + "\n" + text + "\n")
        print(f"\n(saved to {os.path.relpath(RESULTS, ROOT)})")

    summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if ci and summary:
        md = ["### Portal tests checked against the reported defects", "",
              f"**{'PASS' if gate_ok else 'FAIL'}** - {len(cases)} tests: vendor suite {count(vendor, 'passed')}"
              f"/{len(vendor)} passed; our qa/ suite {count(ours, 'failed')}/{len(ours)} failing as reported.", "",
              "| Issue | Defect | Requirement | Failing test |", "|---|---|---|---|"]
        for t in sorted(failing):
            code, issue, req = known.get(t, ("not reported", "-", "-"))
            md.append(f"| {issue} | {code} | {req} | `{t.replace('com.halcyon.uniplace.', '')}` |")
        if cov:
            md += ["", f"Coverage: service layer {cov['service_lines']:.1f}% lines / {cov['service_branches']:.1f}% "
                   f"branches; whole Portal {cov['portal_lines']:.1f}% lines."]
        md += [f"- unexpected failure: `{t}`" for t in unexpected]
        md += [f"- now passes (defect fixed?): `{t}`" for t in fixed]
        md += [f"- listed but not run: `{t}`" for t in missing]
        with open(summary, "a", encoding="utf-8") as f:
            f.write("\n".join(md) + "\n")
    return 0 if (gate_ok or not ci) else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
