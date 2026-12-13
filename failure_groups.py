#!/usr/bin/env python3
"""failure-groups: 47 failures, or one cause repeated 47 times?

Reads a pytest JUnit XML report, groups the failing tests by what actually
went wrong (exception, message, and the line that raised it), and shows the
largest groups first. Read-only, standard library only.

    pytest --junitxml=run.xml
    python3 failure_groups.py run.xml
    python3 failure_groups.py run.xml --json --limit 3

Exit codes: 0 nothing failed, 1 failures found and grouped, 2 the report
could not be read.
"""

import json
import re
import sys
import xml.etree.ElementTree as ET

CLEAN, FAILURES, ERROR = 0, 1, 2

HEX = re.compile(r"0x[0-9a-fA-F]+")
UUID = re.compile(r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b")
NUMBER = re.compile(r"\d+")
FRAME = re.compile(r"^([\w./\\-]+\.py):(\d+):\s*(\w+)", re.MULTILINE)


class ReportProblem(Exception):
    """A report is missing, unreadable, or not JUnit XML."""


def test_id(case):
    classname = case.get("classname") or ""
    name = case.get("name") or "(unnamed)"
    return "%s::%s" % (classname, name) if classname else name


def read_failures(paths):
    """Return (test count, [failure dicts]) across every report given."""
    total = 0
    failures = []
    seen = {}
    for path in paths:
        try:
            tree = ET.parse(path)
        except FileNotFoundError:
            raise ReportProblem("%s: no such file" % path)
        except OSError as err:
            raise ReportProblem("%s: %s" % (path, err))
        except ET.ParseError as err:
            raise ReportProblem("%s: not readable as XML (%s)" % (path, err))

        cases = list(tree.getroot().iter("testcase"))
        if not cases:
            raise ReportProblem("%s: no <testcase> elements; is this a JUnit XML report?" % path)
        for case in cases:
            name = test_id(case)
            seen[name] = True
            for child in case:
                if child.tag in ("failure", "error"):
                    failures.append(describe(name, child))
                    break
    return len(seen), failures


def describe(name, node):
    """Pull the exception, the message and the raising line out of one failure."""
    text = node.text or ""
    message = node.get("message") or ""
    if not message:
        for line in text.splitlines():
            if line.strip().startswith("E "):
                message = line.strip()[2:].strip()
                break

    kind, _, detail = message.partition(": ")
    if not detail:
        kind, detail = "", message

    site = ""
    found = FRAME.findall(text)
    if found:
        path, line, _ = found[-1]
        site = "%s:%s" % (path, line)

    return {"test": name, "kind": kind.strip(), "detail": detail.strip(),
            "site": site, "message": message.strip()}


def normalise(text, limit=120):
    text = UUID.sub("<id>", text)
    text = HEX.sub("<addr>", text)
    text = NUMBER.sub("<n>", text)
    text = " ".join(text.split())
    return text if len(text) <= limit else text[:limit - 3] + "..."


def group(failures):
    groups = {}
    for failure in failures:
        key = (failure["kind"], normalise(failure["detail"]), failure["site"])
        entry = groups.setdefault(key, {"kind": failure["kind"], "detail": failure["detail"],
                                        "site": failure["site"], "tests": []})
        entry["tests"].append(failure["test"])
    ordered = sorted(groups.values(), key=lambda item: (-len(item["tests"]), item["tests"][0]))
    for entry in ordered:
        entry["tests"].sort()
    return ordered


def render(total, failures, groups, limit):
    out = ["failure-groups: %d %s, %d failing, in %d %s"
           % (total, "test" if total == 1 else "tests", len(failures), len(groups),
              "group" if len(groups) == 1 else "groups")]
    if not failures:
        out.append("")
        out.append("Nothing failed.")
        return "\n".join(out)
    if len(groups) == 1:
        out.append("")
        out.append("One cause. Every failing test is the same failure:")
    for number, entry in enumerate(groups, 1):
        share = 100.0 * len(entry["tests"]) / len(failures)
        out.append("")
        out.append("GROUP %d  %d %s (%.0f%% of the failures)"
                   % (number, len(entry["tests"]),
                      "test" if len(entry["tests"]) == 1 else "tests", share))
        headline = entry["kind"] or entry["detail"] or "(no message)"
        if entry["kind"] and entry["detail"]:
            headline = "%s: %s" % (entry["kind"], entry["detail"])
        out.append("  %s" % headline[:150])
        if entry["site"]:
            out.append("  raised at %s" % entry["site"])
        shown = entry["tests"][:limit]
        out.append("  e.g. %s" % ", ".join(shown))
        if len(entry["tests"]) > len(shown):
            out.append("  ... and %d more; raise --limit to see them"
                       % (len(entry["tests"]) - len(shown)))
    return "\n".join(out)


def main(argv):
    paths, as_json, limit = [], False, 3
    args = argv[1:]
    i = 0
    while i < len(args):
        arg = args[i]
        if arg == "--json":
            as_json = True
            i += 1
        elif arg in ("-h", "--help"):
            print(__doc__.strip())
            return CLEAN
        elif arg == "--limit" and i + 1 < len(args):
            if not args[i + 1].isdigit() or int(args[i + 1]) < 1:
                print("--limit needs a whole number of at least 1, got %r" % args[i + 1],
                      file=sys.stderr)
                return ERROR
            limit = int(args[i + 1])
            i += 2
        elif arg.startswith("-"):
            print("unknown option: %s" % arg, file=sys.stderr)
            return ERROR
        else:
            paths.append(arg)
            i += 1

    if not paths:
        print("usage: python3 failure_groups.py REPORT.xml [REPORT.xml ...]"
              " [--json] [--limit N]", file=sys.stderr)
        return ERROR

    try:
        total, failures = read_failures(paths)
    except ReportProblem as err:
        print("failure-groups: %s" % err, file=sys.stderr)
        return ERROR

    groups = group(failures)
    if as_json:
        print(json.dumps({"reports": paths, "tests": total, "failing": len(failures),
                          "groups": [{"kind": entry["kind"], "detail": entry["detail"],
                                      "site": entry["site"], "count": len(entry["tests"]),
                                      "tests": entry["tests"]} for entry in groups]}, indent=2))
    else:
        print(render(total, failures, groups, limit))
    return FAILURES if failures else CLEAN


if __name__ == "__main__":
    sys.exit(main(sys.argv))
