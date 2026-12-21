# Maintainer guide

## Triage a reported difference

1. Request a small synthetic panel or seed, the command, Python and NumPy
   versions and the first date the results differ. Redirect sensitive reports
   to the [security procedure](../SECURITY.md).
2. Compare the input fingerprint and configuration first. If they agree, check
   the prior close, the signal date, signed trades, fees and remaining cash in
   that order. The [ledger equations](methodology.md) define the expected values.
3. Reproduce the failure in a test. For duplicate reports, link the original
   issue and explain how the two examples match.

## Review a change

Read the test failure on the previous implementation, then verify the fix.
For strategy changes, check ties, insufficient history and the all-cash case.
For changes to execution timing, change future prices and check that earlier
records remain identical. For a report change, compare the CSV, JSON and HTML
outputs. Document any change to a default or a result used in the README.

An assistant can help reduce a bug to a synthetic fixture or review a diff
against these invariants. A human maintainer should reproduce the result,
check any privacy implications and decide whether to merge.

## Check a release candidate

In a fresh virtual environment, run the following from the repository root.

```bash
python -m pip install .
python -m unittest discover -v
python -I tools/check_release.py
```

The final command runs the installed package from a temporary directory.
It reconstructs both account histories from the exported trades and prices,
checks timing, compares the result with the summary and removes the temporary
files. It does not publish anything.

Before tagging a version, review the test matrix, confirm the version in
`pyproject.toml`, update the [change log](../CHANGELOG.md), and check that the
source archive contains no research inputs or credentials. Record any breaking
changes and reproduction instructions in the release notes.
