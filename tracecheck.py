"""Compare two measurement exports against a separately approved reference."""
import argparse
import csv
from decimal import Context, Decimal
from itertools import zip_longest
from fractions import Fraction
import hashlib
import io
import json
from pathlib import Path
import re
import sys


def number(text):
    # Bound precision and exponent before exact rational arithmetic.
    if len(text) > 64 or not re.fullmatch(r'[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][+-]?[0-9]{1,3})?', text):
        raise ValueError('expected a finite decimal with at most 64 characters and a 3-digit exponent')
    return Fraction(Decimal(text))


def read_trace(data, seconds, side):
    try:
        yield from parse_rows(data, seconds)
    except UnicodeDecodeError as exc:
        raise ValueError(f'{side}: expected UTF-8 at byte offset {exc.start}') from exc
    except (ValueError, csv.Error) as exc:
        raise ValueError(f'{side}: {exc}') from exc


def parse_rows(data, seconds):
    rows = csv.reader(io.StringIO(data.decode('utf-8').removeprefix(chr(0xfeff)), newline=''), strict=True)
    if next(rows, None) != ['sample', 'value', 'unit', 'convention']:
        raise ValueError('expected sample,value,unit,convention')
    seen = set()
    scale = None
    for row in rows:
        if len(row) != 4 or any(not s.strip() or s != s.strip() for s in row):
            raise ValueError(f'incomplete or padded field at line {rows.line_num}')
        key, value, unit, convention = row
        if scale is not None and scale != (unit, convention):
            raise ValueError(f'mixed units or conventions at line {rows.line_num}, split into separate traces')
        scale = (unit, convention)
        if not seconds and key in seen:
            raise ValueError(f'duplicate sample at line {rows.line_num}')
        if not seconds:
            seen.add(key)
        try:
            reading = number(value)
        except ValueError as exc:
            raise ValueError(f'value at line {rows.line_num}: {exc}') from exc
        yield key, (reading, unit, convention, value)


class TimingError(ValueError):
    def __init__(self, reason, position, reference, candidate):
        super().__init__(reason)
        self.details = dict(position=position, reference_seconds=reference,
                            candidate_seconds=candidate)


def check_time(position, reference, candidate, previous):
    def error(reason):
        return TimingError(reason, position, reference, candidate)

    if reference is None or candidate is None:
        raise error('extra sample' if reference is None else 'missing sample')
    def timestamp(text, side):
        try:
            return number(text)
        except ValueError as exc:
            raise error(f'invalid decimal seconds in {side}') from exc

    expected = timestamp(reference, 'reference')
    actual = timestamp(candidate, 'candidate')

    # Earlier rows were equal, so both traces have the same predecessor.
    for side, instant in [('reference', expected), ('candidate', actual)]:
        if previous is not None and instant <= previous:
            kind = 'duplicate' if instant == previous else 'backwards'
            issue = error(f'{side} {kind} timestamp')
            break
    else:
        if expected == actual:
            return expected
        issue = error('timestamp mismatch')
    # With at most 64 digits and exponents from -999 to 999, even
    # subtracting opposite extremes needs fewer than 2200 places.
    ctx = Context(prec=2200, Emin=-2200, Emax=2200)
    delta = ctx.subtract(Decimal(candidate), Decimal(reference))
    issue.details['delta_seconds'] = format(delta, 'f')
    raise issue


def compare(reference, candidate, approved, tolerance, *, seconds=False):
    if not re.fullmatch(r'[0-9a-fA-F]{64}', approved):
        raise ValueError('--approved-sha256 requires exactly 64 hexadecimal characters')
    if hashlib.sha256(reference).hexdigest() != approved.lower():
        raise ValueError('reference differs from approved digest')
    try:
        limit = number(tolerance)
    except ValueError as exc:
        raise ValueError(f'--tolerance: {exc}') from exc
    if limit < 0:
        raise ValueError('negative tolerance')
    before = read_trace(reference, seconds, 'reference')
    after = read_trace(candidate, seconds, 'candidate')
    if not seconds:
        # Keep literal mode's duplicate diagnostics ahead of order mismatches.
        before, after = list(before), list(after)
    changes = 0
    first = previous = None
    i = 0
    for i, (left, right) in enumerate(zip_longest(before, after, fillvalue=(None, None)), 1):
        key, old = left
        other, new = right
        if seconds:
            previous = check_time(i, key, other, previous)
        elif key != other:
            raise ValueError(f'sample identifiers or order differ at position {i}')
        if old[1:3] != new[1:3]:
            field = 'unit' if old[1] != new[1] else 'convention'
            raise ValueError(f'{field} differs at position {i}')
        if abs(old[0] - new[0]) > limit:
            changes += 1
            if first is None:
                first = dict(sample=key, before=old[3], after=new[3], unit=old[1])
    if not i:
        raise ValueError('empty trace')
    return dict(status='CHANGED' if changes else 'MATCH', samples=i,
                changes=changes, first=first, tolerance=tolerance)


def main():
    parser = argparse.ArgumentParser(
        description='Myelia timestamp export check | ' + __doc__, allow_abbrev=False,
        epilog='CSV header: sample,value,unit,convention. Exit 0 MATCH, 1 CHANGED, 2 REVIEW or usage error.')
    parser.add_argument('reference', type=Path, help='approved UTF-8 CSV')
    parser.add_argument('candidate', type=Path, help='new export of the same capture')
    parser.add_argument('--approved-sha256', required=True, action='append', metavar='HEX',
                        help='trusted 64-digit SHA-256 of the reference file')
    parser.add_argument('--tolerance', action='append', metavar='N',
                        help='inclusive absolute reading tolerance (default 0), never applied to time')
    parser.add_argument('--seconds', action='store_true',
                        help='require strictly increasing, exactly matching decimal seconds in sample')
    args = parser.parse_args()
    if len(args.approved_sha256) != 1:
        parser.error('--approved-sha256 may be supplied only once')
    if args.tolerance and len(args.tolerance) != 1:
        parser.error('--tolerance may be supplied only once')
    tolerance = args.tolerance[0] if args.tolerance else '0'
    try:
        result = compare(args.reference.read_bytes(), args.candidate.read_bytes(),
                         args.approved_sha256[0], tolerance, seconds=args.seconds)
    except TimingError as exc:
        print(json.dumps(dict(status='REVIEW', reason=str(exc), **exc.details)))
        return 2
    except (ValueError, OSError, csv.Error) as exc:
        print(json.dumps(dict(status='REVIEW', reason=str(exc))))
        return 2
    print(json.dumps(result))
    return int(result['status'] == 'CHANGED')


if __name__ == '__main__':
    sys.exit(main())
