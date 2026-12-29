import unittest
from panel import mag, clean_js, nginx, route, plan, ROOT

class Tests(unittest.TestCase):
    def test_edit(self):
        for href in ("""./mag.php?id='.$rRow["mag_id"].'""", """./user.php?id='.$rRow["id"].'"""):
            old = 'edit_mag\n<a href="'+href+'"><i class="mdi-pencil"></i></a>'
            new = mag(old)
            self.assertIn("""user.php?id='.intval($rRow["id"]).'&amp;mag=1""",new)
            self.assertEqual(mag(new),new)
        self.assertEqual(clean_js('a<!-- ECHO-MAG-EDIT-FINAL -->x<!-- ECHO-MAG-EDIT-FINAL-END -->b'),'ab')

    def test_domains(self):
        hosts = ['one.example','two.example']
        ip = '192.0.2.1'
        old = 'listen 80; listen 8080;\n# ECHO-PANEL-PATH\nlisten 192.0.2.1:80;\n# ECHO-IPTV-80'
        new = nginx(nginx(old,ip,hosts[:1]),ip,hosts)
        self.assertIn('server_name one.example two.example;',new)
        self.assertEqual(nginx(new, ip, hosts),new)
        with self.assertRaises(ValueError):
            nginx(new,ip,hosts[:1])
        with self.assertRaises(ValueError):
            plan(ROOT,ip,['one.example;'])

    def test_route(self):
        old = '''function ekRoute($rUser) {
    $rRelays = ekRoads()["relays"] ?? Array();
    if ((!$rRelays) || (!$rUser)) {return $rUser;}
    $rServers = &Demo::$StreamingServers;
    // ECHO-TR2023-V2
    old();
    // ECHO-TR2023-V2-END
}'''
        new = route(old,['one.example'])
        self.assertNotIn('old();',new)
        self.assertLess(new.index('ECHO-DNS-22F'),new.index('if ((!$rRelays)'))
        self.assertEqual(route(new,['one.example']),new)

if __name__ == '__main__':
    unittest.main()
