#!/bin/sh
# A report with the shape a real suite produces when one fixture breaks and
# two tests have their own problems. Nothing outside a temp directory is
# touched, and pytest is not needed.
set -u

here=$(cd "$(dirname "$0")" && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

cat > "$work/run.xml" <<'XML'
<?xml version="1.0" encoding="utf-8"?><testsuites><testsuite name="pytest" tests="9">
<testcase classname="tests.test_upload" name="test_small_file" />
<testcase classname="tests.test_upload" name="test_retry_after_500" />
<testcase classname="tests.test_upload" name="test_rejects_empty" />
<testcase classname="tests.test_orders" name="test_totals"><failure message="failed on setup with &quot;ModuleNotFoundError: No module named 'pandas'&quot;">conftest.py:6: in db
    import pandas
E   ModuleNotFoundError: No module named 'pandas'
conftest.py:6: ModuleNotFoundError</failure></testcase>
<testcase classname="tests.test_orders" name="test_refunds"><failure message="failed on setup with &quot;ModuleNotFoundError: No module named 'pandas'&quot;">conftest.py:6: in db
    import pandas
E   ModuleNotFoundError: No module named 'pandas'
conftest.py:6: ModuleNotFoundError</failure></testcase>
<testcase classname="tests.test_orders" name="test_currency"><failure message="failed on setup with &quot;ModuleNotFoundError: No module named 'pandas'&quot;">conftest.py:6: in db
    import pandas
E   ModuleNotFoundError: No module named 'pandas'
conftest.py:6: ModuleNotFoundError</failure></testcase>
<testcase classname="tests.test_orders" name="test_exports"><failure message="failed on setup with &quot;ModuleNotFoundError: No module named 'pandas'&quot;">conftest.py:6: in db
    import pandas
E   ModuleNotFoundError: No module named 'pandas'
conftest.py:6: ModuleNotFoundError</failure></testcase>
<testcase classname="tests.test_pricing" name="test_discount"><failure message="assert 90 == 89">def test_discount():
&gt;       assert 90 == 89
E       assert 90 == 89
tests/test_pricing.py:12: AssertionError</failure></testcase>
<testcase classname="tests.test_pricing" name="test_vat"><failure message="ValueError: expected 3 rows, got 7">tests/test_pricing.py:20: ValueError</failure></testcase>
</testsuite></testsuites>
XML

echo "Nine tests, six failing. It looks like six problems. It is three."
echo
python3 "$here/failure_groups.py" "$work/run.xml"
status=$?
echo
echo "Exit code $status means there were failures to group. Nothing was changed;"
echo "the report is only read."
exit 0
