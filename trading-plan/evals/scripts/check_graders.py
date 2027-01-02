#!/usr/bin/env python3
"""Check the regex graders of a skill's cases against answers whose verdict is known.

    evals/grader-samples/<skill>/<case>/good-*.txt   every regex grader of the case must pass
    evals/grader-samples/<skill>/<case>/bad-*.txt    at least one must fail
    evals/grader-samples/position-journal-tool/...   the same for evals-tool/, where a sample is the
                                                     journal file a run leaves behind

Every regex grader must also be failed by some bad sample: a grader nothing can fail says nothing.
No model calls. The runner evaluates patterns as JavaScript; the ones here keep to the syntax that
Python reads the same way.
"""
import re
import sys
from pathlib import Path

EVALS = Path(__file__).resolve().parent.parent


TOOL = "position-journal-tool"


def cases_dir(skill):
    return EVALS.parent / "evals-tool" if skill == TOOL else EVALS / "test-cases" / skill


def grader(path):
    front = path.read_text(encoding="utf-8").split("---\n")[1]
    fields = dict(line.split(": ", 1) for line in front.splitlines() if ": " in line)
    for key, value in fields.items():
        if value.startswith("'"):
            fields[key] = value[1:-1].replace("''", "'")
    return fields


def passes(fields, answer):
    found = len(re.findall(fields["pattern"], answer))
    match = fields.get("match", "contains")
    if match == "not_contains":
        return found == 0
    if match.startswith("count:"):
        return found == int(match.split(":")[1])
    return found > 0


def main():
    problems, checked = [], 0
    for samples in sorted((EVALS / "grader-samples").glob("*/*")):
        skill, case = samples.parent.name, samples.name
        graders = [grader(p) for p in sorted((cases_dir(skill) / case / "graders").glob("*.md"))]
        graders = [g for g in graders if g["type"] == "regex"]
        if skill == TOOL:                   # a sample is the journal file, not the answer
            graders = [g for g in graders if "target" in g]
        failed_by_some = set()
        files = sorted(samples.glob("*.txt"))
        for kind in ("good", "bad"):
            if not any(f.name.startswith(kind) for f in files):
                problems.append(f"{case}: no {kind} sample")
        for f in files:
            failed = [g["name"] for g in graders if not passes(g, f.read_text(encoding="utf-8"))]
            checked += 1
            if f.name.startswith("good") and failed:
                problems.append(f"{case}/{f.name}: good answer failed {failed}")
            if f.name.startswith("bad"):
                failed_by_some.update(failed)
                if not failed:
                    problems.append(f"{case}/{f.name}: bad answer passed every grader")
        for g in graders:
            if g["name"] not in failed_by_some:
                problems.append(f"{case}: no bad sample fails {g['name']}")
    for skill in ("position-journal", TOOL):
        cases = {p.parent.name for p in cases_dir(skill).glob("*/case.yaml")}
        for case in sorted(cases - {p.name for p in (EVALS / "grader-samples" / skill).glob("*")}):
            problems.append(f"{skill}/{case}: no samples")
    print("\n".join(problems) or f"ok: {checked} samples")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
