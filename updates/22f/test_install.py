import runpy
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

SRC = Path(__file__).resolve().parents[2]/'install.py'


class Integration(unittest.TestCase):
    def test_bundle(self):
        mod = runpy.run_path(str(SRC))
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            with patch('subprocess.check_output',side_effect=AssertionError):
                mod['echo_payload'](base)
            self.assertNotIn('ua-optional.sql',mod['ECHO_FILES'])
            self.assertFalse(any(base.glob('*.sql')))
            runpy.run_path(str(base/'sync.py'))
            (base/'nginx/conf').mkdir(parents=True)
            conf = base/'nginx/conf/nginx.conf'
            conf.write_text('# ECHO-IBO-DIRECT\n listen 192.0.2.1:80;\n server_name one.example two.example;')
            dns=mod['echo_dns'](base,base/'dns.json')
            self.assertEqual(dns['hosts'],['one.example','two.example'])

    def test_entrypoints(self):
        for inputs, expected in [(['UPDATE','Y'],['patch','engine']),
                                 (['MAIN','Y'],['prepare','install','mysql','encrypt','configure','modifyNginx','update','patch','engine','start']),
                                 (['LB','localhost','dummy','2','Y'],['prepare','install','encrypt','configure','engine','start'])]:
            ns={'__name__':'__main__'}
            head,tail=SRC.read_text().split('if __name__ == "__main__":')
            exec(head,ns)
            calls=[]
            def stub(n):
                return lambda *a: calls.append(n) or True
            for n in expected+['update','start','install','prepare','mysql','configure','encrypt','modifyNginx']:
                ns[n]=stub(n)
            ns.update(install_echo_updates=stub('patch'),install_echo_engine=stub('engine'),
                      printc=lambda *a:None,getIP=lambda:'localhost')
            from unittest.mock import mock_open
            with patch('sys.argv',['install.py']), patch('os.popen') as cmd, patch('os.path.isfile',return_value=True), patch('builtins.input',side_effect=inputs),patch('builtins.open',mock_open()):
                cmd.return_value.read.return_value='24.04'
                exec('if True:'+tail,ns)
            self.assertEqual(calls,expected)
