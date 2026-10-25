import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from ies_b2c import model as m
from tests.support.fixtures import ies_bytes
try:
    from ies_b2c import cli
except ImportError:cli=None

class CLITests(unittest.TestCase):
    def setUp(self):
        self.assertIsNotNone(cli,'safe CLI missing')
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.input=self.root/'input.ies';self.input.write_bytes(ies_bytes())
    def run_cli(self,*args):
        return subprocess.run([sys.executable,'-m','ies_b2c',*map(str,args)],text=True,capture_output=True,timeout=30)
    def test_check_and_convert(self):
        before=hashlib.sha256(self.input.read_bytes()).digest()
        r=self.run_cli('check',self.input);self.assertEqual(r.returncode,0,r.stderr)
        self.assertEqual(list(self.root.iterdir()),[self.input])
        out=self.root/'result';r=self.run_cli('convert',self.input,'--out',out,'--step','90')
        self.assertEqual(r.returncode,0,r.stderr)
        self.assertEqual(sorted(x.name for x in out.iterdir()),['conversion.json','converted.ies'])
        j=json.loads((out/'conversion.json').read_text())
        self.assertEqual(j['output_sha256'],hashlib.sha256((out/'converted.ies').read_bytes()).hexdigest())
        self.assertEqual(hashlib.sha256(self.input.read_bytes()).digest(),before)
    def test_output_collision_variants(self):
        for kind in ('directory','file','link','dangling'):
            target=self.root/kind
            if kind=='directory':target.mkdir()
            elif kind=='file':target.write_text('untouched')
            else:target.symlink_to(self.input if kind=='link' else self.root/'missing')
            r=self.run_cli('convert',self.input,'--out',target,'--step','90')
            self.assertEqual(r.returncode,5,r.stderr);self.assertIn('OUTPUT_EXISTS',r.stderr)
            if kind=='file':self.assertEqual(target.read_text(),'untouched')
            if kind in ('link','dangling'):self.assertTrue(target.is_symlink())
    def test_interrupted_write_no_manifest(self):
        real=cli._write_temp
        for phase in (1,2):
            count=0;out=self.root/f'write{phase}'
            def fail_at(path,data):
                nonlocal count
                count+=1
                if count==phase:raise OSError('injected disk failure')
                return real(path,data)
            with patch.object(cli,'_write_temp',side_effect=fail_at),self.assertRaises(OSError):cli.write_result_directory(out,b'ies',b'{}')
            self.assertFalse((out/'conversion.json').exists())
        out=self.root/'commit';real_link=os.link;count=0
        def fail_commit(src,dst):
            nonlocal count
            count+=1
            if count==2:raise OSError('injected final commit failure')
            real_link(src,dst)
        with patch.object(cli.os,'link',side_effect=fail_commit),self.assertRaises(OSError):cli.write_result_directory(out,b'ies',b'{}')
        self.assertFalse((out/'conversion.json').exists())
    def test_does_not_delete_unknown_files(self):
        out=self.root/'unknown';real=cli._write_temp
        def fail(path,data):
            (path/'foreign.txt').write_text('keep')
            raise OSError('write blocked')
        with patch.object(cli,'_write_temp',side_effect=fail),self.assertRaises(OSError):cli.write_result_directory(out,b'ies',b'{}')
        self.assertEqual((out/'foreign.txt').read_text(),'keep')
    def test_read_input_caps_and_regular_files(self):
        data=self.input.read_bytes()
        self.assertEqual(cli.read_input(self.input,m.Limits(max_input_bytes=len(data))),data)
        with self.assertRaises(m.PhotometricError):cli.read_input(self.input,m.Limits(max_input_bytes=len(data)-1))
        with self.assertRaises(m.PhotometricError):cli.read_input(self.root,m.Limits())
        fifo=self.root/'fifo';os.mkfifo(fifo)
        r=self.run_cli('check',fifo);self.assertEqual(r.returncode,5,r.stderr)
        link=self.root/'source-link';link.symlink_to(self.input)
        self.assertEqual(cli.read_input(link,m.Limits()),data)
    def test_geometry_cli_requires_opt_in(self):
        self.input.write_bytes(ies_bytes(fields={7:-1}))
        self.assertEqual(self.run_cli('check',self.input).returncode,3)
        self.assertEqual(self.run_cli('check',self.input,'--geometry','point').returncode,0)
        out=self.root/'point'
        r=self.run_cli('convert',self.input,'--out',out,'--geometry','point','--step','90')
        self.assertEqual(r.returncode,0,r.stderr)
        self.assertTrue(json.loads((out/'conversion.json').read_text())['geometry']['discarded'])
    def test_threshold_failure_creates_no_output(self):
        self.input.write_bytes(ies_bytes(values=[1.000000000000004]*9,fields={2:1}))
        out=self.root/'failed'
        r=self.run_cli('convert',self.input,'--out',out,'--step','90','--max-sampled-error','1e-15')
        self.assertEqual(r.returncode,4,r.stderr);self.assertFalse(out.exists())
    def test_exit_codes(self):
        self.assertEqual(self.run_cli('convert',self.input).returncode,2)
        self.assertEqual(self.run_cli('check',self.root/'absent').returncode,5)
        self.input.write_bytes(ies_bytes(v=(0,45,90)))
        r=self.run_cli('check',self.input);self.assertEqual(r.returncode,3);self.assertNotIn('Traceback',r.stderr)
        self.input.write_bytes(ies_bytes(values=[-1]*9))
        self.assertEqual(self.run_cli('check',self.input).returncode,2)
        with patch.object(cli,'read_input',side_effect=RuntimeError('bug')),contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(cli.main(['check',str(self.input)]),70)
    def test_keyboard_interrupt(self):
        with patch.object(cli,'read_input',side_effect=KeyboardInterrupt),contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(cli.main(['check',str(self.input)]),130)
    def test_deterministic_across_input_names_and_output_directories(self):
        copy=self.root/'other.ies';copy.write_bytes(self.input.read_bytes())
        for inp,name in ((self.input,'a'),(copy,'b')):
            r=self.run_cli('convert',inp,'--out',self.root/name,'--step','90');self.assertEqual(r.returncode,0,r.stderr)
        for name in ('converted.ies','conversion.json'):
            self.assertEqual((self.root/'a'/name).read_bytes(),(self.root/'b'/name).read_bytes())
