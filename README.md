# failure-groups

![tests](https://github.com/coldstartkits/failure-groups/actions/workflows/tests.yml/badge.svg)

Nine tests are red. Is that nine bugs, or one?

For anyone looking at a wall of failures in CI and needing to know how many distinct problems are actually there. One missing module in a fixture turns forty tests red, and the forty lines of output make it look like forty things to fix.

```
pytest --junitxml=run.xml
python3 failure_groups.py run.xml
```

That output is an illustration of the shape of the report, not a run of a file you can reproduce. The tests build real pytest reports and check the grouping itself.

```
failure-groups: 9 tests, 6 failing, in 3 groups

GROUP 1  4 tests (67% of the failures)
  failed on setup with "ModuleNotFoundError: No module named 'pandas'"
  raised at conftest.py:6
  e.g. tests.test_orders::test_currency, tests.test_orders::test_exports, tests.test_orders::test_refunds
  ... and 1 more; raise --limit to see them

GROUP 2  1 test (17% of the failures)
  assert 90 == 89
  raised at tests/test_pricing.py:12
  e.g. tests.test_pricing::test_discount

GROUP 3  1 test (17% of the failures)
  ValueError: expected 3 rows, got 7
  raised at tests/test_pricing.py:20
  e.g. tests.test_pricing::test_vat
```

Exit codes: `0` nothing failed, `1` failures found and grouped, `2` the report could not be read. `--json` for machines, `--limit N` for the examples per group, and several reports can be given at once if you are looking at a whole CI run.

Run `./demo.sh` for the report above, written by hand, with no pytest needed.

Two limits, on the first screen: it groups failures, it does not explain or fix them, and the grouping is a heuristic that can merge two different bugs or split one bug that shows up at two call sites. Read the group, not just its count.

## How it decides two failures are the same

Three things have to match: the exception (`ValueError`, `AssertionError`, or the whole line when there is no exception name), the message, and the file and line that raised it.

The message is compared after collapsing numbers, hex addresses and UUIDs, because a parameterised test that fails at one line with `expected 1 rows`, `expected 2 rows` and `expected 3 rows` is one bug, and printing it three times is noise. Everything else is left alone: two different messages at the same line stay separate.

The raising line is the last frame in the traceback, which is where the exception was actually thrown, not where the test called it. Same message from two different places is usually two different problems, so those stay apart.

## What it does not do

- **It does not tell you what to do about a group.** It tells you how many there are and which tests are in each. The fix is still yours.
- **The normalisation can merge things that are genuinely different.** Two `ValueError`s raised at the same line whose messages differ only in a number will be shown as one group. That is the trade for not printing forty near-identical lines, and it is why the message is shown in full in the group heading.
- **One bug at two call sites becomes two groups.** If a shared helper raises from two different places, you will see it twice. Merging those would need to know your code.
- **It reads JUnit XML only.** `pytest --junitxml`, or anything else that writes the same format. Not the terminal output, which has no stable test identity to group on.
- **It does not look at timing, order, or whether a failure is flaky.** For "is this failure new since the last run", that is a different report and a different tool.

## Free, and no product behind it

This is the whole tool, not a sample of one. There is nothing to buy, no account and no email. It is what we run before reading a red CI run line by line, published under the MIT licence because "how many problems is this really?" is a question every red build asks.

## Tests

```
python3 -m unittest discover -s tests
```

29 tests. Most of them build JUnit reports in a temp directory and cover the decisions that matter: identical failures collapsing into one group, the same message from two sites staying apart, numbers in the message not splitting a group, `<error>` counting like `<failure>`, a failure with no traceback at all, a test reported twice being counted once, and every exit code. Two run pytest for real: one groups the report it writes, the other runs forty parametrised tests that all fail from one missing module and checks the report collapses them to a single group, which is the first screen of this page. Both skip themselves when pytest is not installed, so CI installs it and they always run there.

Requires Python 3.8 or newer. No dependencies, no build step.

## Licence

MIT, see `LICENSE`.
