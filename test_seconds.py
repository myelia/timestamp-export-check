"""Regression tests for independent timestamp and measurement comparisons."""
from decimal import Decimal
from fractions import Fraction
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import unittest

from tracecheck import compare, TimingError

ROOT = Path(__file__).resolve().parent
PIN = 'd37d6a06b0164205d750067fc7265d1e7b84fbc411ca7161dcbb5a608661a212'


def trace(times):
    rows = ''.join(f'{t},1,V,RMS\n' for t in times)
    return ('sample,value,unit,convention\n' + rows).encode()


def check(old, new, tolerance='0', seconds=True):
    ref = trace(old)
    return compare(ref, trace(new), hashlib.sha256(ref).hexdigest(), tolerance,
                   seconds=seconds)


class Seconds(unittest.TestCase):
    def test_cli_examples(self):
        for name, code, status in [('reformatted', 0, 'MATCH'), ('shifted', 2, 'REVIEW')]:
            proc = subprocess.run([sys.executable, '-I', 'tracecheck.py', 'examples/epoch.csv',
                                   f'examples/{name}.csv', '--seconds', '--approved-sha256', PIN],
                                  capture_output=True, cwd=ROOT)
            self.assertEqual(proc.returncode, code, proc.stderr)
            data = json.loads(proc.stdout)
            self.assertEqual(data['status'], status)
            if code:
                self.assertEqual(data['position'], 2)
                self.assertEqual(data['reference_seconds'], '1800000000.000000002')
                self.assertEqual(data['candidate_seconds'], '1800000000.000000003')
                self.assertEqual(data['delta_seconds'], '0.000000001')

    def test_literal_default(self):
        with self.assertRaisesRegex(ValueError, 'identifiers'):
            check(['1'], ['1.0'], seconds=False)
        self.assertEqual(check(['1', '1.0'], ['1', '1.0'], seconds=False)['status'], 'MATCH')

    def test_default_duplicate_precedes_order_error(self):
        with self.assertRaisesRegex(ValueError, 'duplicate sample at line 3'):
            check(['1','2'], ['0','0'], seconds=False)

    def test_pretrigger_and_exponents(self):
        self.assertEqual(check(['-0.01', '0', '1.00'], ['-1e-2', '-0', '1'])['status'], 'MATCH')

    def test_order_and_collision(self):
        for t, reason in [('1', 'duplicate'), ('1.0', 'duplicate'), ('0', 'backwards')]:
            for bad_ref in [True, False]:
                old, new = ['1', '2'], ['1', t]
                if bad_ref:
                    old, new = new, old
                with self.assertRaisesRegex(TimingError, ('reference' if bad_ref else 'candidate')
                                            + ' ' + reason) as exc:
                    check(old, new)
                self.assertEqual(exc.exception.details['position'], 2)

    def test_sample_count(self):
        for old, new, reason in [(['1'], [], 'missing'), ([], ['1'], 'extra'),
                                 (['1','2'], ['1'], 'missing'), (['1'], ['1','2'], 'extra')]:
            with self.assertRaisesRegex(TimingError, reason) as exc:
                check(old, new)
            self.assertEqual(exc.exception.details['position'], min(len(old), len(new))+1)
        with self.assertRaisesRegex(ValueError, 'empty'):
            check([], [])

    def test_interior_gap_no_realign(self):
        with self.assertRaises(TimingError) as exc:
            check(['1','2','3'], ['1','3'])
        self.assertEqual(exc.exception.details['position'], 2)
        self.assertEqual(exc.exception.details['delta_seconds'], '1')

    def test_invalid_seconds(self):
        for invalid in ['NaN', 'inf', '0x10', '1e1000', '12ms', '1:00']:
            with self.assertRaisesRegex(TimingError, 'invalid'):
                check([invalid], [invalid])

    def test_delta_exact_even_for_extreme_exponents(self):
        for a, b in [('1e999','-1e-999'), ('1.00000000000000000000000000000001','1')]:
            with self.assertRaises(TimingError) as exc:
                check([a], [b], tolerance='1e999')
            self.assertEqual(Fraction(exc.exception.details['delta_seconds']),
                             Fraction(Decimal(b)) - Fraction(Decimal(a)))

    def test_value_tolerance_still_applies(self):
        ref = trace(['1'])
        changed = trace(['1.0']).replace(b',1,V', b',1.1,V')
        for tol, expected in [('0.1','MATCH'), ('0.09','CHANGED')]:
            result = compare(ref, changed, hashlib.sha256(ref).hexdigest(), tol, seconds=True)
            self.assertEqual(result['status'], expected)
        with self.assertRaisesRegex(ValueError, 'digest'):
            compare(changed, changed, hashlib.sha256(ref).hexdigest(), '0', seconds=True)
