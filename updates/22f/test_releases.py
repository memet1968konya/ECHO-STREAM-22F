from pathlib import Path
import hashlib
import json
import tempfile
import unittest
from unittest.mock import patch
import releases as r
import sync


class Releases(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        for key in ('BASE','STATE'):
            p = Path(tmp.name)/key
            p.mkdir()
            change=patch.object(r,key,p)
            change.start()
            self.addCleanup(change.stop)
        self.old = 'a'*40
        self.new = 'b'*40
        self.body=b'payload'
        self.hashes={k:hashlib.sha256(self.body).hexdigest() for k in r.FILES}
        self.hashes['system']='c'*64
        r.write(r.BASE/'version.json',dict(ref=self.old, hashes=self.hashes))
        self.request=r.STATE/'install-request'

    def fetch(self,name):
        if name=='main/install.py':
            return ('ECHO_FILES = '+json.dumps(self.hashes)+'\nECHO_REF = "'+self.new+'"\n').encode()
        self.assertIn(name,[self.new+'/'+n for n in r.FILES])
        return self.body

    def test_check_does_not_install(self):
        (r.STATE/'check-request').touch()
        with patch.object(r,'fetch',side_effect=self.fetch) as get:
            r.poll()
            get.assert_called_once_with('main/install.py')
        self.assertEqual(r.read(r.STATE/'notice.json')['latest'],self.new)
        self.assertFalse((r.STATE/'ready.json').exists())
        self.assertFalse((r.STATE/'check-request').exists())
        self.assertEqual(r.current()['ref'],self.old)

    def test_reject_stale_or_system(self):
        for ref in ('d'*40,self.new):
            if ref==self.new:
                self.hashes['system']='0'*64
            self.request.write_text(ref)
            with patch.object(r,'fetch',side_effect=self.fetch) as get:
                r.poll()
                self.assertEqual(get.call_count,1)
            self.assertFalse((r.STATE/'ready.json').exists())

    def stage(self):
        self.request.write_text(self.new)
        with patch.object(r,'fetch',side_effect=self.fetch):
            r.poll()

    def test_corruption(self):
        self.body=b'wrong'
        with self.assertRaises(ValueError):
            self.stage()
        self.assertFalse((r.STATE/'ready.json').exists())
        self.assertFalse((r.STATE/'downloading').exists())

    def test_manual(self):
        self.stage()
        self.assertEqual(r.current()['ref'],self.old)
        with patch.object(r.subprocess,'run') as cmd:
            r.launch(['sync.py'])
            self.assertIn('--force',cmd.call_args.args[0])
        self.assertEqual(r.current()['ref'],self.new)
        self.assertTrue((r.folder(r.current())/'guide.py').is_file())

    def test_restore(self):
        self.stage()
        with patch.object(r.subprocess,'run',side_effect=[RuntimeError(),None]) as cmd:
            with self.assertRaises(RuntimeError):
                r.launch(['sync.py'])
            self.assertIn(str(r.BASE/'sync.py'),cmd.call_args.args[0])
        self.assertEqual(r.current()['ref'],self.old)

    def test_upgrade_menu(self):
        old='<!-- ECHO-22F-SYNC -->\n<?php if (true) { ?><a href="echo22f_sync.php">Yayın alan adları</a><?php } ?>'
        new=sync.menu(old)
        self.assertIn('Yeni sürüm',new)
        self.assertEqual(new,sync.menu(new))

    def test_installer_manifest(self):
        parsed=r.manifest((Path(__file__).resolve().parents[2]/'install.py').read_bytes())
        self.assertTrue(set(r.FILES).issubset(parsed['hashes']))
