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
    def test_workspace(self):
        from types import SimpleNamespace as NS
        def fs(path):
            return NS(f_bavail=1 if str(path)=='/var/tmp' else 6,
                      f_frsize=1024**3,f_flag=os.ST_NOEXEC if str(path)=='/home' else 0)
        with patch.object(Path,'stat',return_value=NS(st_uid=0,st_mode=0o40755)),patch.object(Path,'resolve',lambda p:p),patch.object(e.os,'statvfs',side_effect=fs),patch.object(e.sp,'check_output',side_effect=['ext2/ext3','tmpfs','xfs','xfs','ext2/ext3']),patch.object(e.sp,'run',return_value=NS(returncode=0)):
            self.assertEqual(e.workspace(3*1024**3,'nobody',['/var/tmp','/tmp','/home','/opt']),'/opt')
            with self.assertRaises(SystemExit): e.workspace(3*1024**3,'nobody',['/var/tmp'])
