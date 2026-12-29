import json
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import domains
import sync


class DomainTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        d=Path(tmp.name)
        for k,v in dict(BASE=d,DATA=d,QUEUE=d/'request',CONF=d/'nginx.conf').items():
            m=patch.object(domains,k,v)
            m.start()
            self.addCleanup(m.stop)
        self.names=d/'names.conf'
        self.names.write_bytes(b'')
        domains.CONF.write_text(domains.attach('# ECHO-IBO-DIRECT\nlisten 8.8.8.8:80;\nserver_name a.example;'))
        (d/'approved').write_text(hashlib.sha256(domains.CONF.read_bytes()).hexdigest())
        (d/'dns.json').write_text(json.dumps({'ip':'8.8.8.8','hosts':['a.example']}))

    def test_domain_validation(self):
        for name in ['a.example;','*.example','bad&host.example','127.0.0.1','-bad.example','abc','test.example\n']:
            with self.assertRaises(ValueError):
                domains.validate(name)
        with self.assertRaises(ValueError):
            domains.change(b'','del a.example',['a.example'])

    @patch('domains.reload_master')
    @patch('domains.check')
    def test_add_and_remove(self,check,reload):
        for op in ('add','add','del'):
            domains.QUEUE.write_text(op+' b.example')
            domains.main()
            self.assertFalse(domains.QUEUE.exists())
            self.assertEqual(self.names.read_text(),'server_name b.example;\n' if op=='add' else '')
        self.assertEqual(reload.call_count,2)
        self.assertEqual(check.call_count,2)

    @patch('domains.reload_master')
    @patch('domains.check',side_effect=RuntimeError('test failed'))
    def test_rollback(self,check,reload):
        with self.assertRaises(RuntimeError):
            domains.apply('add b.example')
        self.assertEqual(self.names.read_bytes(),b'')
        self.assertEqual(reload.call_count,2)

    @patch('domains.reload_master')
    def test_changed_nginx(self,reload):
        domains.CONF.write_text('other config')
        with self.assertRaises(ValueError):
            domains.apply('add b.example')
        reload.assert_not_called()

    def test_attach_once(self):
        text = domains.CONF.read_text()
        self.assertEqual(domains.attach(text),text)
