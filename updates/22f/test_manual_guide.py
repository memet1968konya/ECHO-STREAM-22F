import json
import unittest
from unittest.mock import Mock, patch
import guide
from panel import manual_country

class Checks(unittest.TestCase):
    def test_form(self):
        src = '''if (isset($_POST["submit_user"])) {
        $rArray = getUser($_POST["edit"]);
        $defaults = array("forced_country" => "");
        $rArray[$rKey] = $rValue;
        }
        <select name="forced_country" id="forced_country"></select>'''
        new = manual_country(src)
        self.assertEqual(new, manual_country(new))
        self.assertLess(new.index('unset($_POST["forced_country"])'), new.index('$rArray[$rKey]'))
        self.assertIn('id="forced_country" disabled', new)
        self.assertIn('value="ALL"', new)
        with self.assertRaises(ValueError):
            manual_country(src+src)

    def test_guide(self):
        db = Mock()
        db.execute.return_value = 1
        src = dict(id=1, epg_name='EK Turkey', data=json.dumps({'a':{'display_name':'TRT 1','langs':['tr']}}))
        row = dict(id=10, stream_display_name='TR: TRT 1 FHD', epg_id=None)
        db.fetchall.side_effect = [[src], [row,dict(row,epg_id=2),dict(row,stream_display_name='DE: TRT 1')]]
        self.assertEqual(guide.match_guides(db),1)
        sql, params = db.execute.call_args.args
        self.assertIn("COALESCE(channel_id,'')=''",sql)
        self.assertEqual(params,(1,'a','tr',10,1))
        db.fetchall.side_effect = [[src,dict(src,id=2)], [row]]
        self.assertEqual(guide.match_guides(db),0)

    def test_logos(self):
        db = Mock()
        db.execute.return_value = 1
        db.fetchall.return_value = [dict(id=1,stream_display_name=n,epg_name=None)
                                    for n in ('TR: Kanal D HD','Kanal D','DE: Kanal D')]
        logos = [dict(channel=i,url='https://example.org/'+i,feed='main') for i in ('a','b')]
        channels = [dict(id=i,name='Kanal D',country=c) for i,c in [('a','TR'),('b','AT')]]
        with patch.object(guide,'table',side_effect=[logos,channels]):
            self.assertEqual(guide.match_logos(db),1)
        sql,params = db.execute.call_args.args
        self.assertIn("COALESCE(stream_icon,'')=''",sql)
        self.assertEqual(params,('https://example.org/a',1))
