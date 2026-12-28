"""Run with python3 -m unittest test_engine. No live panel required."""
from pathlib import Path
import tempfile, unittest, os, sys, shutil, hashlib, subprocess
from unittest.mock import patch
import echo_ffmpeg as e

class Engine(unittest.TestCase):
    def test_installer(self):
        src=Path('install.py').read_text()
        compile(src,'install.py','exec')
        self.assertIn(e.sha(Path('echo_ffmpeg.py')),src)
        self.assertEqual(src.count('                install_echo_engine()\n                start()'),2)
        subprocess.run(['bash','-n'],input=e.BUILD,text=True,check=True)
    def test_segments(self):
        with patch.object(e,'A',Path('/usr/bin')),patch.object(e.os,'getuid',return_value=1000):
            e.test()
    def test_lb(self):
        with tempfile.TemporaryDirectory() as td:
            d=Path(td)
            panel=d/'panel'
            f=panel/'bin/ffmpeg'
            a=d/'engine'
            a.mkdir()
            f.parent.mkdir(parents=True)
            (panel/'streams').mkdir()
            for name in e.FILES: shutil.copy2('/bin/true',panel/name)
            original=e.sha(f)
            stat=Path.stat
            def pretend(path,*args,**kw):
                result=stat(path,*args,**kw)
                if path in (a,d/'backup'):
                    fields=list(result)
                    fields[4]=0
                    return os.stat_result(fields)
                return result
            with patch.multiple(e,A=a,B=d/'backup',F=f,R=panel,WRAP=e.WRAP.replace('/opt/echo-ffmpeg-7.1.6',str(a))),patch.object(e.os,'geteuid',return_value=0),patch.object(Path,'stat',pretend),patch.object(e,'test'):
                e.backup()
                (a/'old').mkdir()
                shutil.copy2(f,a/'old/ffmpeg')
                shutil.copy2(f,a/'ffmpeg')
                (a/'ok').write_text(original)
                for mode in ('kur','kur','segment44','hepsi','geri','kur','geri'):
                    with patch.object(sys,'argv',['test',mode]): e.main()
                    self.assertEqual(e.sha(f),original if mode=='geri' else hashlib.sha256(e.WRAP.encode()).hexdigest())
                    subprocess.run([f,'-version'],check=True)
                f.write_text('unknown version')
                with patch.object(sys,'argv',['test','kur']),self.assertRaises(SystemExit): e.main()
                self.assertEqual(f.read_text(),'unknown version')
