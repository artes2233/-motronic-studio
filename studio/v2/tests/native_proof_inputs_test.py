"""Synthetic miniature ZIP only; no private inputs needed."""
import hashlib
from pathlib import Path
import tempfile
import unittest
import zipfile
from native_proof_inputs import verify_package, stage

class Inputs(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.file = self.root/'donor.zip'
        self.member = 'alpha/runtime-win/example.dat'
        self.pin = {'example.dat': (3, hashlib.sha256(b'abc').hexdigest())}

    def zip(self, *items):
        with zipfile.ZipFile(self.file, 'w') as z:
            for name, data in items:
                z.writestr(name, data)
        return hashlib.sha256(self.file.read_bytes()).hexdigest()

    def test_allowlist_only_and_stage_no_overwrite(self):
        sha = self.zip((self.member, b'abc'), ('alpha/old.exe', b'old'))
        passed = verify_package(self.file, sha, self.pin)
        self.assertEqual(passed, {'example.dat': b'abc'})
        dest = self.root/'runtime-win'
        stage(dest, passed)
        with self.assertRaises(FileExistsError):
            stage(dest, passed)
        self.assertEqual(['example.dat'], [p.name for p in dest.iterdir()])

    def test_archive_pin(self):
        self.zip((self.member, b'abc'))
        with self.assertRaisesRegex(ValueError, 'ARCHIVE_SHA_MISMATCH'):
            verify_package(self.file, '0'*64, self.pin)

    def test_modified_member_size_or_digest(self):
        for data, reason in [(b'ab', 'SIZE'), (b'bbc','SHA')]:
            sha = self.zip((self.member, data))
            with self.assertRaisesRegex(ValueError, 'MEMBER_'+reason+'_MISMATCH'):
                verify_package(self.file, sha, self.pin)

    def test_duplicate_expected_name_fails(self):
        sha = self.zip((self.member,b'abc'), ('another/runtime-win/example.dat',b'abc'))
        with self.assertRaisesRegex(ValueError, 'DUPLICATE_MEMBER'):
            verify_package(self.file, sha, self.pin)

    def test_missing_or_untrusted_member_fails(self):
        sha = self.zip(('other/example.dat',b'abc'))
        with self.assertRaisesRegex(ValueError, 'INCOMPLETE_RUNTIME'):
            verify_package(self.file, sha, self.pin)
        sha = self.zip(('../runtime-win/example.dat',b'abc'))
        with self.assertRaisesRegex(ValueError, 'UNSAFE_MEMBER'):
            verify_package(self.file, sha, self.pin)

if __name__ == '__main__':
    unittest.main()
