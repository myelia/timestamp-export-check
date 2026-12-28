# Contributing to Myelia timestamp export check

This project uses the [MIT licence](LICENSE). Include a reproducible test with your pull request.

## Reproduce a problem

1. Use Python 3.10 or later. No installation is needed. Run `python3 -B -m unittest -v` in the directory containing this file. On Windows with the Python launcher, use `py -3 -B -m unittest -v`.
2. Make the smallest **synthetic** pair of CSV files that demonstrates the issue. Include the header and the first affected position. Preserve the time origin, significant digits, units and convention. Never attach a customer recording, identifying path or credential.
3. State the Python version, operating system, arguments, expected exit code and observed JSON. Review the output for sensitive values. Explain which decision a wrong result could change.

## Test the change

Add a failing test before editing the comparison. Put time and ordering cases in `test_seconds.py`, measurement cases in `test_tracecheck.py` and command-line or parsing issues in `test_diagnostics.py`. Derive expected results independently, for example by counting integer ticks.

Keep the implementation offline and standard-library only. Preserve exact decimal comparisons and the distinction between a changed reading and an export that cannot be compared. Avoid silently aligning samples or changing units. A new tolerance must never weaken the time check.

Run the full suite and the three examples in [README.md](README.md). Expect exits 0, 2 and 1 in that order. Explain any deliberate output changes. If you change a reference, document why and have another reviewer verify the expected bytes before updating its digest. The example CSVs use LF line endings.
