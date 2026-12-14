
## v1.0.1 - 2026-12-13

No change to the tool. The first screen now has a test that runs it.

Added:

- A test that writes forty parametrised tests which all fail from one missing module, runs pytest on them, and checks the report is one group of forty at the line that raised. The README opens with exactly this situation and the only real-pytest test used four failures, so the case the tool exists for had never been run at the size it is sold at. Checked that it has teeth by adding the test name to the grouping key: the report splits into forty groups and the test fails.

- CI now installs pytest. The real-report tests skip themselves without it, which meant they never ran on the machine everyone looks at.

- 26 tests, up from 25.

## v1.0.2 - 2026-12-14

The number of tests on the tests line is now checked.

Added:

- A test that reads the count out of README.md and compares it with the number of tests the suite actually runs. Writing the number down and never checking it is how a page ends up claiming a count the suite has left behind; adding a test now fails until the README says the new number. Teeth checked by adding a throwaway test and watching it fail.

- 27 tests, up from 26.
