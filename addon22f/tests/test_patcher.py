import importlib.util
import tempfile
import unittest
from pathlib import Path
spec=importlib.util.spec_from_file_location('installer',Path(__file__).resolve().parents[1]/'install-reports.py')
module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
class InstallerTest(unittest.TestCase):
    def make_panel(self,p):
        (p/'dashboard.php').write_text('''<?php if ($rSettings["sidebar"]) { ?>
<div class="content-page"><div class="content"><div class="container-fluid">
<?php } else { ?>
<div class="wrapper"><div class="container-fluid">
<?php } ?>''')
        for n in ('header.php','header_sidebar.php'):
            (p/n).write_text('<li><a href="./credit_logs.php"><?= $_["credit_logs"] ?></a></li>')
        (p/'user.php').write_text('''<?php
        $rArray = getUser($_POST["edit"]);
        $rQuery = "REPLACE INTO `users`(".$rCols.") VALUES(".$rValues.");";
        if ($db->query($rQuery)) {
        }''')
    def test_patch_and_repeat(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);self.make_panel(p)
            pristine={f.name:f.read_bytes() for f in p.iterdir()}
            result=module.patch_files(p)
            self.assertEqual(pristine,{f.name:f.read_bytes() for f in p.iterdir()})
            self.assertEqual(7,len(result))
            self.assertIn('echo_r_admin_extend',result['user.php'])
            self.assertIn('echo_dashboard_report.php',result['dashboard.php'])
            for n,s in result.items(): (p/n).write_text(s)
            self.assertEqual(result,module.patch_files(p))
    def test_unknown_panel_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);self.make_panel(p)
            (p/'dashboard.php').write_text('unknown version')
            with self.assertRaises(ValueError): module.patch_files(p)
    def test_duplicate_anchor_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);self.make_panel(p)
            h=p/'header.php';h.write_text(h.read_text()*2)
            with self.assertRaises(ValueError): module.patch_files(p)
if __name__=='__main__': unittest.main()
