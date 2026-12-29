from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import panel


class NginxStage(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        self.conf = self.root/'nginx/conf/nginx.conf'
        self.conf.parent.mkdir(parents=True)
        self.mime = self.conf.parent/'mime.types'
        self.mime.write_text('types {}')
        self.original = b'include mime.types;\n# ECHO-PANEL-PATH\nlisten 192.0.2.1:80 default_server;\n# ECHO-IPTV-80\n# ECHO-IBO-DIRECT\nlisten 192.0.2.1:80;\nserver_name a.example b.example;'
        self.conf.write_bytes(self.original)
        self.php = self.root/'wwwdir/includes/ek_yol.php'
        self.php.parent.mkdir(parents=True)
        self.php.write_text('''function ekRoute($rUser) {
    $rRelays = ekRoads()["relays"] ?? Array();
    if ((!$rRelays) || (!$rUser)) {return $rUser;}
    $rServers = &Demo::$StreamingServers;
}''')
        self.hosts = ['a.example','b.example','c.example']
        self.backup = self.root/'backup'
        self.backup.mkdir()

    def run_patch(self):
        changes = panel.plan(self.root,'192.0.2.1',self.hosts,dns_only=True)
        def run(cmd, **kw):
            if '-t' in cmd:
                stage = cmd[-1]
                self.assertNotEqual(stage,self.conf)
                self.assertEqual(self.conf.read_bytes(), self.original)
                (stage.parent/'mime.types').read_bytes()
                self.assertIn('c.example',stage.read_text())
            elif 'reload' in cmd:
                self.assertEqual(cmd[-1],self.conf)
        with patch.object(panel,'ROOT',self.root), patch('panel.tempfile.mkdtemp',return_value=str(self.backup)), patch('panel.subprocess.run',side_effect=run):
            panel.install(changes)

    def test_relative_include_and_repeat(self):
        self.run_patch()
        self.assertIn('a.example b.example c.example',self.conf.read_text())
        self.assertIn('c.example',self.php.read_text())
        self.assertFalse(panel.plan(self.root,'192.0.2.1',self.hosts,dns_only=True))

    def test_invalid_configuration_preserves_files(self):
        self.mime.unlink()
        old = self.php.read_bytes()
        with self.assertRaises(FileNotFoundError):
            self.run_patch()
        self.assertEqual(self.php.read_bytes(),old)
        self.assertEqual(self.conf.read_bytes(),self.original)
        self.assertEqual(list(self.conf.parent.iterdir()),[self.conf])
