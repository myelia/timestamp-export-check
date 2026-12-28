import hashlib
import json
from pathlib import Path
import subprocess
import sys
import unittest

from tracecheck import compare

ROOT = Path(__file__).resolve().parent
REF = (ROOT/'examples/reference.csv').read_bytes()
PIN = 'd160341b12b0440e2a6ac52b396ac8b698199db873176aa2104b8ce13ba7ac33'


class Tests(unittest.TestCase):
    def test_cli(self):
        for filename, status, code in [('reference', 'MATCH', 0), ('changed', 'CHANGED', 1),
                                       ('ambiguous', 'REVIEW', 2)]:
            with self.subTest(filename=filename):
                p = subprocess.run([sys.executable, '-I', 'tracecheck.py', 'examples/reference.csv',
                                    f'examples/{filename}.csv', '--approved-sha256', PIN,
                                    '--tolerance', '0.01'], capture_output=True, cwd=ROOT)
                self.assertEqual(p.returncode, code)
                self.assertEqual(json.loads(p.stdout)['status'], status)

    def test_exact_boundary(self):
        for value in [b'2.01', b'1.99', b'200E-2']:
            self.assertEqual(compare(REF, REF.replace(b'2.00', value), PIN, '.01')['changes'], 0)

    def test_no_rounding(self):
        v = b'2.010000000000000000000000000000001'
        self.assertEqual(compare(REF, REF.replace(b'2.00', v), PIN, '.01')['changes'], 1)

    def test_edited_pair(self):
        altered = REF.replace(b'2.00', b'4.00')
        with self.assertRaisesRegex(ValueError, 'digest'):
            compare(altered, altered, PIN, '0')

    def test_mixed_units_even_if_equal(self):
        mixed = REF.replace(b',V,', b',mV,', 1)
        with self.assertRaisesRegex(ValueError, 'mixed'):
            compare(mixed, mixed, hashlib.sha256(mixed).hexdigest(), '.01')

    def test_review(self):
        for bad in [REF.replace(b',V,', b',mV,'), REF.replace(b'RMS', b''),
                    REF.replace(b'1,2', b'0,2'), REF.replace(b'2.00', b'NaN'),
                    REF.replace(b'2.00', b'1e9999999'), REF.splitlines()[0],
                    REF+b'\n', REF.replace(b'1,2', b'3,2')]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                compare(REF, bad, PIN, '0')

    def test_invalid_limit(self):
        for v in ['-1', 'inf', 'NaN', '1,2']:
            with self.assertRaises(ValueError):
                compare(REF, REF, PIN, v)


if __name__ == '__main__':
    unittest.main()
