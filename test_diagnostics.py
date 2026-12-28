import hashlib
import unittest

from tracecheck import compare


class Diagnostics(unittest.TestCase):
    reference = b'sample,value,unit,convention\n0,1,V,RMS\n'
    digest = hashlib.sha256(reference).hexdigest()

    def test_bad_reference_and_candidate(self):
        with self.assertRaisesRegex(ValueError, 'reference: expected sample'):
            compare(b'', self.reference, hashlib.sha256(b'').hexdigest(), '0')
        for candidate, description in [
            (b'\xff', 'candidate: expected UTF-8 at byte offset 0'),
            (self.reference.replace(b',1,', b',NaN,'), 'candidate: value at line 2'),
            (self.reference.replace(b'RMS', b'peak'), 'convention differs at position 1'),
            (self.reference.replace(b',V,', b',mV,'), 'unit differs at position 1'),
        ]:
            with self.subTest(description=description), self.assertRaisesRegex(ValueError, description):
                compare(self.reference, candidate, self.digest, '0')

    def test_options(self):
        with self.assertRaisesRegex(ValueError, '64 hexadecimal'):
            compare(self.reference, self.reference, '123', '0')
        with self.assertRaisesRegex(ValueError, '--tolerance'):
            compare(self.reference, self.reference, self.digest, 'oops')
        result = compare(self.reference, self.reference, self.digest.upper(), '0')
        self.assertEqual(result['status'], 'MATCH')


class EdgeCases(unittest.TestCase):
    def test_duplicate_policy_arguments(self):
        import subprocess
        import sys
        from pathlib import Path

        digest = 'd160341b12b0440e2a6ac52b396ac8b698199db873176aa2104b8ce13ba7ac33'
        base = [sys.executable, '-I', 'tracecheck.py', 'examples/reference.csv',
                'examples/changed.csv', '--tolerance', '0.01', '--approved-sha256', digest]
        for duplicate in ['--tolerance=0.1', '--approved-sha256=' + digest]:
            with self.subTest(duplicate=duplicate):
                p = subprocess.run(base + [duplicate], cwd=Path(__file__).resolve().parent,
                                   capture_output=True, text=True)
                self.assertEqual(p.returncode, 2)
                self.assertEqual(p.stdout, '')
                self.assertIn('only once', p.stderr)

    def test_bom_byte_offset(self):
        bad = b'\xef\xbb\xbf' + Diagnostics.reference.replace(b'V', b'\xff')
        with self.assertRaisesRegex(ValueError, f'byte offset {bad.index(255)}$'):
            compare(Diagnostics.reference, bad, Diagnostics.digest, '0')

    def test_decimal_settings_do_not_leak(self):
        from decimal import localcontext
        from tracecheck import TimingError

        with localcontext() as ctx:
            ctx.Emax = 6
            ref = Diagnostics.reference.replace(b'0,1', b'1800000000,1')
            new = ref.replace(b'1800000000', b'1900000000')
            with self.assertRaises(TimingError) as result:
                compare(ref, new, hashlib.sha256(ref).hexdigest(), '0', seconds=True)
            self.assertEqual(result.exception.details['delta_seconds'], '100000000')
            self.assertEqual(ctx.Emax, 6)

    def test_multilingual_quoted_crlf(self):
        ref = ('sample,value,unit,convention\n'
               '-0.01,-3.50,µV,"peak, channel β"\n'
               '0,2.50,µV,"peak, channel β"\n').encode()
        new = b'\xef\xbb\xbf' + ref.replace(b'\n', b'\r\n').replace(b'-0.01', b'-1e-2')
        self.assertEqual(compare(ref, new, hashlib.sha256(ref).hexdigest(),
                                 '0', seconds=True)['status'], 'MATCH')

    def test_late_timing_error_takes_priority_over_changed_values(self):
        from tracecheck import TimingError

        ref = (b'sample,value,unit,convention\n'
               b'1800000000,0,V,RMS\n1800000000.000000000100,1,V,RMS\n')
        candidate = (b'sample,value,unit,convention\n'
                     b'1800000000,3,V,RMS\n1800000000000000000101e-12,1,V,RMS\n')
        with self.assertRaises(TimingError) as result:
            compare(ref, candidate, hashlib.sha256(ref).hexdigest(), '0', seconds=True)
        self.assertEqual(result.exception.details['position'], 2)
        self.assertEqual(result.exception.details['delta_seconds'], '0.000000000001')
