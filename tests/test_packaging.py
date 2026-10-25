import hashlib
from pathlib import Path
import tempfile
import unittest
import zipfile
try:
    from tools.package_source import build_archive
except ImportError:build_archive=None

class PackagingTests(unittest.TestCase):
    def setUp(self):self.assertIsNotNone(build_archive,'offline archive builder missing')
    def test_archive_is_deterministic_and_allowlisted(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)/'source';root.mkdir()
            for f in ('ies_b2c/__init__.py','tests/test_sample.py','examples/original.ies','fixtures/LICENSE','LICENSE','README.md','VALIDATION.md','tools/package_source.py'):
                p=root/f;p.parent.mkdir(parents=True,exist_ok=True);p.write_text('original\n')
            (root/'private-notes.txt').write_text('not for distribution')
            (root/'ies_b2c/secret.txt').write_text('not source')
            a,b=Path(temp)/'a.zip',Path(temp)/'b.zip'
            digest=build_archive(root,a);build_archive(root,b)
            self.assertEqual(a.read_bytes(),b.read_bytes());self.assertEqual(digest,hashlib.sha256(a.read_bytes()).hexdigest())
            with zipfile.ZipFile(a) as z:
                self.assertEqual(z.namelist(),sorted(z.namelist()))
                self.assertNotIn('private-notes.txt',z.namelist());self.assertNotIn('ies_b2c/secret.txt',z.namelist())
                self.assertIn('examples/original.ies',z.namelist())
            with self.assertRaises(FileExistsError):build_archive(root,a)

    def test_archive_includes_release_validation_and_license(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)/'source';root.mkdir()
            expected={'.github/workflows/ci.yml':b'name: CI\n',
                      'fixtures/CC0-1.0.txt':b'CC0 legal text fixture\n'}
            for name,content in expected.items():
                path=root/name;path.parent.mkdir(parents=True,exist_ok=True)
                path.write_bytes(content)
            (root/'.github/private.txt').write_text('private')
            (root/'.github/workflows/unapproved.yml').write_text('not approved')
            (root/'private-notes.txt').write_text('private')
            a,b=Path(temp)/'a.zip',Path(temp)/'b.zip'
            build_archive(root,a);build_archive(root,b)
            with zipfile.ZipFile(a) as archive:
                self.assertEqual(set(archive.namelist()),set(expected))
                for name,content in expected.items():
                    self.assertEqual(archive.read(name),content)
            self.assertEqual(a.read_bytes(),b.read_bytes())
            before=a.read_bytes()
            with self.assertRaises(FileExistsError):build_archive(root,a)
            self.assertEqual(a.read_bytes(),before)
