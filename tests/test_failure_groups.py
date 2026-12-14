import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
from contextlib import redirect_stdout, redirect_stderr

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import failure_groups  # noqa: E402


def case(classname, name, status="passed", message="", traceback_text=""):
    attrs = 'classname="%s" name="%s"' % (classname, name)
    if status == "failed":
        return ('<testcase %s><failure message="%s">%s</failure></testcase>'
                % (attrs, message, traceback_text))
    if status == "error":
        return ('<testcase %s><error message="%s">%s</error></testcase>'
                % (attrs, message, traceback_text))
    return '<testcase %s />' % attrs


def report(*cases):
    return ('<?xml version="1.0" encoding="utf-8"?><testsuites><testsuite name="pytest">%s'
            '</testsuite></testsuites>' % "".join(cases))


TRACE = textwrap.dedent('''
    def test_thing():
>       raise ValueError("boom")
E       ValueError: boom

tests/test_a.py:4: ValueError
''').strip()


class GroupCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write(self, name, text):
        path = os.path.join(self.tmp, name)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(text)
        return path

    def run_tool(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = failure_groups.main(["failure_groups.py"] + list(args))
        return code, out.getvalue(), err.getvalue()

    def groups(self, *cases):
        path = self.write("run.xml", report(*cases))
        total, failures = failure_groups.read_failures([path])
        return total, failures, failure_groups.group(failures)


class Grouping(GroupCase):
    def test_same_failure_twice_is_one_group(self):
        total, failures, groups = self.groups(
            case("tests.test_a", "test_one", "failed", "ValueError: boom", TRACE),
            case("tests.test_a", "test_two", "failed", "ValueError: boom", TRACE))
        self.assertEqual(total, 2)
        self.assertEqual(len(failures), 2)
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0]["tests"], ["tests.test_a::test_one", "tests.test_a::test_two"])

    def test_different_exceptions_are_different_groups(self):
        _, _, groups = self.groups(
            case("tests.test_a", "test_one", "failed", "ValueError: boom", TRACE),
            case("tests.test_a", "test_two", "failed", "KeyError: 'id'", TRACE))
        self.assertEqual(len(groups), 2)

    def test_numbers_in_the_message_do_not_split_a_group(self):
        _, _, groups = self.groups(
            case("tests.test_b", "test_counts[1]", "failed", "ValueError: expected 1 rows", TRACE),
            case("tests.test_b", "test_counts[2]", "failed", "ValueError: expected 2 rows", TRACE),
            case("tests.test_b", "test_counts[3]", "failed", "ValueError: expected 3 rows", TRACE))
        self.assertEqual(len(groups), 1)
        self.assertEqual(len(groups[0]["tests"]), 3)

    def test_the_same_message_raised_elsewhere_is_a_different_group(self):
        other = TRACE.replace("tests/test_a.py:4", "tests/test_b.py:9")
        _, _, groups = self.groups(
            case("tests.test_a", "test_one", "failed", "ValueError: boom", TRACE),
            case("tests.test_b", "test_two", "failed", "ValueError: boom", other))
        self.assertEqual(len(groups), 2)
        sites = sorted(entry["site"] for entry in groups)
        self.assertEqual(sites, ["tests/test_a.py:4", "tests/test_b.py:9"])

    def test_an_error_counts_like_a_failure(self):
        _, failures, groups = self.groups(
            case("tests.test_a", "test_one", "error", "ImportError: no module", TRACE))
        self.assertEqual(len(failures), 1)
        self.assertEqual(len(groups), 1)

    def test_passing_tests_are_counted_but_not_grouped(self):
        total, failures, groups = self.groups(
            case("tests.test_a", "test_one", "passed"),
            case("tests.test_a", "test_two", "failed", "ValueError: boom", TRACE))
        self.assertEqual(total, 2)
        self.assertEqual(len(failures), 1)
        self.assertEqual(len(groups), 1)

    def test_failure_without_a_traceback_still_groups(self):
        _, _, groups = self.groups(
            case("tests.test_a", "test_one", "failed", "RuntimeError: no db"))
        self.assertEqual(groups[0]["kind"], "RuntimeError")
        self.assertEqual(groups[0]["site"], "")

    def test_message_without_an_exception_name_keeps_the_whole_line(self):
        _, _, groups = self.groups(
            case("tests.test_a", "test_one", "failed", "assert (2 + 2) == 5"))
        self.assertEqual(groups[0]["kind"], "")
        self.assertEqual(groups[0]["detail"], "assert (2 + 2) == 5")

    def test_largest_group_comes_first(self):
        _, _, groups = self.groups(
            case("tests.test_a", "test_one", "failed", "ValueError: boom", TRACE),
            case("tests.test_a", "test_two", "failed", "KeyError: 'id'", TRACE),
            case("tests.test_a", "test_three", "failed", "KeyError: 'id'", TRACE))
        self.assertEqual(groups[0]["kind"], "KeyError")
        self.assertEqual(len(groups[0]["tests"]), 2)

    def test_a_test_reported_twice_is_counted_once(self):
        total, failures, _ = self.groups(
            case("tests.test_a", "test_one", "failed", "ValueError: boom", TRACE),
            case("tests.test_a", "test_one", "failed", "ValueError: boom", TRACE))
        self.assertEqual(total, 1)
        self.assertEqual(len(failures), 2)


class Normalising(unittest.TestCase):
    def test_numbers_hex_and_ids_are_collapsed(self):
        self.assertEqual(failure_groups.normalise("object at 0x7f3a2b"), "object at <addr>")
        self.assertEqual(failure_groups.normalise("expected 41 rows"), "expected <n> rows")
        self.assertEqual(failure_groups.normalise("id 3f2b8c1e-1111-2222-3333-444455556666"),
                         "id <id>")

    def test_long_messages_are_truncated(self):
        self.assertTrue(failure_groups.normalise("x" * 400).endswith("..."))


class Command(GroupCase):
    def test_no_failures_exits_zero(self):
        path = self.write("clean.xml", report(case("tests.test_a", "test_one")))
        code, out, _ = self.run_tool(path)
        self.assertEqual(code, 0)
        self.assertIn("Nothing failed", out)

    def test_failures_exit_one(self):
        path = self.write("run.xml", report(
            case("tests.test_a", "test_one", "failed", "ValueError: boom", TRACE)))
        code, out, _ = self.run_tool(path)
        self.assertEqual(code, 1)
        self.assertIn("One cause", out)

    def test_two_reports_are_merged(self):
        first = self.write("a.xml", report(
            case("tests.test_a", "test_one", "failed", "ValueError: boom", TRACE)))
        second = self.write("b.xml", report(
            case("tests.test_b", "test_two", "failed", "ValueError: boom", TRACE)))
        code, _, _ = self.run_tool(first, second)
        self.assertEqual(code, 1)

    def test_json_has_the_documented_shape(self):
        path = self.write("run.xml", report(
            case("tests.test_a", "test_one", "failed", "ValueError: boom", TRACE),
            case("tests.test_a", "test_two", "failed", "ValueError: boom", TRACE),
            case("tests.test_a", "test_three")))
        code, out, _ = self.run_tool(path, "--json")
        self.assertEqual(code, 1)
        payload = json.loads(out)
        for key in ("reports", "tests", "failing", "groups"):
            self.assertIn(key, payload)
        self.assertEqual(payload["tests"], 3)
        self.assertEqual(payload["failing"], 2)
        self.assertEqual(payload["groups"][0]["count"], 2)
        self.assertEqual(payload["groups"][0]["site"], "tests/test_a.py:4")

    def test_limit_caps_the_examples(self):
        cases = [case("tests.test_a", "test_%d" % index, "failed", "ValueError: boom", TRACE)
                 for index in range(6)]
        path = self.write("run.xml", report(*cases))
        code, out, _ = self.run_tool(path, "--limit", "2")
        self.assertEqual(code, 1)
        self.assertIn("and 4 more", out)

    def test_missing_file_exits_two(self):
        code, _, err = self.run_tool(os.path.join(self.tmp, "nope.xml"))
        self.assertEqual(code, 2)
        self.assertIn("no such file", err)

    def test_malformed_xml_exits_two(self):
        path = self.write("bad.xml", "<testsuite><testcase")
        code, _, err = self.run_tool(path)
        self.assertEqual(code, 2)
        self.assertIn("not readable as XML", err)

    def test_report_without_testcases_exits_two(self):
        path = self.write("empty.xml", "<testsuite></testsuite>")
        code, _, err = self.run_tool(path)
        self.assertEqual(code, 2)
        self.assertIn("no <testcase>", err)

    def test_no_arguments_is_a_usage_error(self):
        code, _, err = self.run_tool()
        self.assertEqual(code, 2)
        self.assertIn("usage:", err)

    def test_unknown_option_exits_two(self):
        code, _, err = self.run_tool("--explain-everything")
        self.assertEqual(code, 2)
        self.assertIn("unknown option", err)

    def test_bad_limit_exits_two(self):
        code, _, err = self.run_tool("x.xml", "--limit", "lots")
        self.assertEqual(code, 2)
        self.assertIn("--limit", err)

    def test_help_exits_zero(self):
        code, out, _ = self.run_tool("--help")
        self.assertEqual(code, 0)
        self.assertIn("failure-groups", out)


class RealPytest(unittest.TestCase):
    """One check against a report pytest actually wrote, when pytest is here."""

    def test_real_report_is_grouped(self):
        try:
            import pytest  # noqa: F401
        except ImportError:
            self.skipTest("pytest is not installed")

        tmp = tempfile.mkdtemp()
        try:
            with open(os.path.join(tmp, "test_sample.py"), "w", encoding="utf-8") as handle:
                handle.write(textwrap.dedent('''
                    import pytest


                    @pytest.mark.parametrize("n", [1, 2, 3])
                    def test_counts(n):
                        raise ValueError("expected %d rows" % n)


                    def test_other():
                        assert 2 + 2 == 5
                ''').lstrip())
            path = os.path.join(tmp, "run.xml")
            subprocess.run([sys.executable, "-m", "pytest", "-q", "--junitxml=" + path],
                           cwd=tmp, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            total, failures = failure_groups.read_failures([path])
            groups = failure_groups.group(failures)
            self.assertEqual(total, 4)
            self.assertEqual(len(failures), 4)
            self.assertEqual(len(groups), 2)
            self.assertEqual(len(groups[0]["tests"]), 3)
            self.assertTrue(groups[0]["site"].endswith("test_sample.py:6"))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class FortyRedOneCause(unittest.TestCase):
    """The first screen: forty tests red from one missing thing.

    The README opens with one missing module turning forty tests red, and the
    point of the tool is that this reads as one problem rather than forty. That
    had never been run: the only real-pytest test used four failures. This
    builds forty parametrised tests that all fail the same way and checks the
    report collapses them to a single group.
    """

    def setUp(self):
        try:
            import pytest  # noqa: F401
        except ImportError:
            self.skipTest("pytest is not installed")
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_forty_failures_from_one_cause_are_one_group(self):
        with open(os.path.join(self.tmp, "test_forty.py"), "w", encoding="utf-8") as handle:
            handle.write(textwrap.dedent("""
                import pytest


                @pytest.mark.parametrize("row", range(40))
                def test_each_row(row):
                    raise ImportError("no module named settings")
            """).lstrip())

        path = os.path.join(self.tmp, "run.xml")
        subprocess.run([sys.executable, "-m", "pytest", "-q", "--junitxml=" + path],
                       cwd=self.tmp, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

        total, failures = failure_groups.read_failures([path])
        groups = failure_groups.group(failures)
        self.assertEqual(total, 40)
        self.assertEqual(len(failures), 40)
        self.assertEqual(len(groups), 1)
        self.assertEqual(len(groups[0]["tests"]), 40)
        self.assertTrue(groups[0]["site"].endswith("test_forty.py:6"), groups[0]["site"])


def count_tests(suite):
    total = 0
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            total += count_tests(item)
        else:
            total += 1
    return total


class TheReadmeCount(unittest.TestCase):
    """The number of tests in the README has to be the number this suite runs.

    It is the first number a stranger reads on the tests line. Writing it down
    and never checking it is how a page ends up claiming a count the suite has
    left behind; adding a test now fails until the README says the new number.
    """

    def test_the_readme_states_the_number_of_tests_this_suite_runs(self):
        here = os.path.dirname(os.path.abspath(__file__))
        readme = open(os.path.join(here, "..", "README.md"), encoding="utf-8").read()
        claimed = int(re.search(r"(\d+) tests\.", readme).group(1))
        self.assertEqual(count_tests(unittest.defaultTestLoader.discover(here)), claimed)


class TheDependencies(unittest.TestCase):
    """The README says "No dependencies". This checks the sentence.

    A third-party import would only show up when someone ran the tool on a
    machine without that package, which is the worst possible time to find out.
    """

    def test_it_is_one_file(self):
        root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
        modules = sorted(name for name in os.listdir(root) if name.endswith(".py"))
        self.assertEqual(modules, ["failure_groups.py"])

    def test_it_imports_only_the_standard_library(self):
        import ast
        import sys
        if not hasattr(sys, "stdlib_module_names"):
            self.skipTest("sys.stdlib_module_names arrived in Python 3.10")
        root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
        tree = ast.parse(open(os.path.join(root, "failure_groups.py"), encoding="utf-8").read())
        names = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                names.add(node.module.split(".")[0])
        outside = sorted(name for name in names if name not in sys.stdlib_module_names)
        self.assertEqual(outside, [])


if __name__ == "__main__":
    unittest.main()
