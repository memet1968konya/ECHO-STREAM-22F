import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import sync


class SyncTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        base = Path(tmp.name)
        for key in ['ROOT','HERE','STATE']:
            p = base/key
            p.mkdir()
            change = patch.object(sync,key,p)
            change.start()
            self.addCleanup(change.stop)
        (sync.HERE/'system_update.php').write_bytes(b'<?php // ECHO-22F-SYNC')
        (sync.HERE/'dns.json').write_text('{}')
        for n, data in zip(sync.FILES, [
                '''edit_mag
<a href="./user.php?id='.$rRow["id"].'"><i class="mdi-pencil"></i></a>''',
                '<body>MAG</body>', '<ul class="topnav-menu">', '<body>sidebar',
                '', '<table id="datatable">servers</table></body>', '', '# ECHO-LB-V1']):
            if data:
                p = sync.ROOT/n
                p.parent.mkdir(parents=True,exist_ok=True)
                p.write_text(data)

    @patch('sync.subprocess.run')
    def test_patch_after_update(self, run):
        p = sync.ROOT/sync.FILES[0]
        old = p.read_bytes()
        sync.main(True)
        self.assertIn(b'mag=1',p.read_bytes())
        self.assertIn('echo22f_sync.php',(sync.ROOT/sync.FILES[2]).read_text())
        self.assertIn('echo_lb_progress.php',(sync.ROOT/sync.FILES[5]).read_text())
        self.assertFalse(sync.changes(sync.snapshot(),{})[0])
        p.write_bytes(old)
        sync.main()
        self.assertEqual(p.read_bytes(),old)
        sync.main()
        self.assertIn(b'mag=1',p.read_bytes())
        (sync.STATE/'request').mkdir()
        sync.main()
        self.assertFalse((sync.STATE/'request').exists())

    @patch('sync.subprocess.run',side_effect=RuntimeError('lint'))
    def test_failure_leaves_files_untouched(self, run):
        before = sync.snapshot()
        with self.assertRaises(RuntimeError):
            sync.main(True)
        self.assertEqual(before,sync.snapshot())

    def test_partial_lb_update(self):
        p = sync.ROOT/sync.FILES[7]
        p.write_text('unknown worker')
        diff, notes = sync.changes(sync.snapshot(),{})
        self.assertNotIn(sync.FILES[7],diff)
        self.assertNotIn(sync.FILES[6],diff)
        self.assertTrue(any('LB için' in n for n in notes))

    def test_reject_symlink(self):
        p = sync.ROOT/sync.FILES[4]
        p.symlink_to(sync.ROOT/sync.FILES[2])
        with self.assertRaises(ValueError):
            sync.snapshot()


if __name__ == '__main__':
    unittest.main()
