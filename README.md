# Myelia timestamp export check

Did a converter update move a sample by one nanosecond? Compare two exports of the same recording offline. Decimal seconds stay exact, even for large epoch timestamps.

Use Python 3.10+ and the standard library. Open a terminal in the unzipped folder containing `tracecheck.py`. Run the local script directly. The PyPI package called `tracecheck` is unrelated. Version 0.1.0 by Myelia Ltd. [MIT licence](LICENSE) | [Contributing](CONTRIBUTING.md)

## Try it in a minute

The examples use a POSIX shell. Start with the same readings and times formatted with extra trailing zeros.

```sh
python3 -I tracecheck.py examples/epoch.csv examples/reformatted.csv --seconds --approved-sha256 d37d6a06b0164205d750067fc7265d1e7b84fbc411ca7161dcbb5a608661a212
```

Expect MATCH, three samples and zero changes. Now try a shifted export. This command deliberately exits 2.

```sh
python3 -I tracecheck.py examples/epoch.csv examples/shifted.csv --seconds --approved-sha256 d37d6a06b0164205d750067fc7265d1e7b84fbc411ca7161dcbb5a608661a212
```

Expect REVIEW at position 2. The original time was `1800000000.000000002` and the new one is `1800000000.000000003`. The JSON field `delta_seconds` is candidate minus reference, here `0.000000001`. Check the source before assuming a clock shift. A missing interior sample can produce the same first mismatch.

For a voltage change, run the following command. It deliberately exits 1. Sample ID 1 moved from 2.00 to 2.02 V, outside the 0.01 V tolerance.

```sh
python3 -I tracecheck.py examples/reference.csv examples/changed.csv --tolerance 0.01 --approved-sha256 d160341b12b0440e2a6ac52b396ac8b698199db873176aa2104b8ce13ba7ac33
```

## Prepare your own recording

Use one channel per UTF-8 CSV file, a comma delimiter and this exact header. The sample column must use the same time origin in both files.

```csv
sample,value,unit,convention
-0.000000001,0.01,V,RMS
0.000000000,0.02,V,RMS
```

- Use `--seconds` for strictly increasing decimal seconds. Preserve the original strings when exporting. Passing through floating point or replacing timestamps with row numbers can erase the evidence. Without this flag, IDs are unique literal strings in fixed order, so `1` and `1.0` differ.
- Values and seconds accept finite decimal numbers up to 64 characters with at most three exponent digits. No padded or blank fields. Use one case-sensitive unit and convention per trace. The optional absolute tolerance applies only to readings and defaults to zero.
- No native instrument files, date parsing, resampling or conversion. Both files must fit in memory. If integer tick comparisons already work for you, keep them.

Have a reviewer approve the baseline, time mode and tolerance. To print the example reference digest, run the command below. Substitute the approved file path for a real review.

```sh
python3 -I -c 'import hashlib, pathlib, sys; print(hashlib.sha256(pathlib.Path(sys.argv[1]).read_bytes()).hexdigest())' examples/epoch.csv
```

Store the resulting digest and comparison settings separately from proposed changes. Keep reference bytes intact, including line endings. If the digest differs, check which file and revision you received before accepting any replacement. The tool cannot authenticate an approver, detect shared mistakes, establish calibration or prove that unrelated behaviour is unchanged.

## Use in continuous integration

Run a trusted copy of the script as a standalone step. This POSIX example uses the demo pin and files. Replace them with protected baseline settings and the candidate path. Preserve the exit code and restrict log access because output can contain sample data or file paths.

```sh
set -eu
pin=d37d6a06b0164205d750067fc7265d1e7b84fbc411ca7161dcbb5a608661a212
python3 -I tracecheck.py examples/epoch.csv examples/reformatted.csv --seconds --approved-sha256 "$pin"
```

Only exit 0 should pass. Do not pipe the command through another program that hides its status.

| Exit | Action |
|---|---|
| 0 MATCH | Times or IDs agree and all readings are within tolerance. |
| 1 CHANGED | Inspect the count and first reading outside tolerance. |
| 2 REVIEW | Resolve incompatible inputs, timing or reference problems. Position 1 is the first data row. A missing timestamp at the end appears as null. |
| Other failure | Stop and check the runner. |

Completed comparisons print one JSON object. Command-line usage errors exit 2 with an explanation on stderr. Treat a missing result as a failed run. Use `python3 -I tracecheck.py --help` for options.

## Run the tests

```sh
python3 -B -m unittest -v
```
