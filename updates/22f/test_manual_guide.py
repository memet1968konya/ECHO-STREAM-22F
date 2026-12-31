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
            self.assertEqual(guide.match_logos(db),2)
        sql,params = db.execute.call_args.args
        self.assertIn("COALESCE(stream_icon,'')=''",sql)
        self.assertEqual(params,('https://example.org/a',1))

    def test_quality_aliases(self):
        for label in ('TR: ATV H265','TR | ATV FHD','ATV 4K','ATV HD+','ATV HEVC','ATV_1080P'):
            self.assertEqual(guide.plain(label)[0],'atv')
        self.assertNotEqual(guide.plain('Canal+')[0],guide.plain('Canal')[0])

    def test_source_priority(self):
        db=Mock()
        db.execute.return_value=1
        original=dict(id=16,epg_name='Turk',epg_file=guide.GUIDES['EK Turkey'][0],
                      data=json.dumps({'a':{'display_name':'TRT 1 HD'},'b':{'display_name':'TRT 1'}}))
        extra=dict(id=30,epg_name='EK Germany',data=original['data'])
        row=dict(id=1,stream_display_name='TRT 1',epg_id=None)
        db.fetchall.side_effect=[[original,extra],[row,dict(row,stream_display_name='DE: TRT 1')]]
        self.assertEqual(guide.match_guides(db),2)
        self.assertEqual(db.execute.call_args_list[-2].args[1][:2],(16,'b'))
        self.assertEqual(db.execute.call_args.args[1][:2],(30,'b'))

    def test_country_priority(self):
        db=Mock()
        db.execute.return_value=1
        db.fetchall.return_value=[dict(id=1,stream_display_name=n,epg_name=None)
                                  for n in ('Demo','AT: Demo','TR: Demo')]
        logos=[dict(channel=i,url='https://example.org/'+i) for i in ('a','b')]
        channels=[dict(id=i,name='Demo',country=c) for i,c in [('a','AT'),('b','DE')]]
        with patch.object(guide,'table',side_effect=[logos,channels]):
            self.assertEqual(guide.match_logos(db),2)
        self.assertEqual(db.execute.call_args_list[-2].args[1][0],'https://example.org/b')
        self.assertEqual(db.execute.call_args.args[1][0],'https://example.org/a')

    def test_country_and_quality(self):
        for label in ('TR  KANAL D  HD','TR_KANAL_D_HD','[TR] Kanal D FHD', '|TR| Kanal D 1080p'):
            self.assertEqual(guide.plain(label), ('kanald','TR'))
        self.assertEqual(guide.plain('DE  ARD HD'), ('ard','DE'))
        self.assertEqual(guide.plain('DE – ARD HD'), ('ard','DE'))
        self.assertNotIn('daserste', guide.candidates('ard','TR'))

    def test_catalogs(self):
        db = Mock()
        db.execute.return_value = 1
        rows = [dict(id=i, stream_display_name=n, epg_id=None) for i,n in enumerate(
            ('TR  KANAL D  HD','DE  ARD HD','TR ARD HD','DE ARD alpha HD','DE Kanal D HD'))]
        src = dict(id=10,epg_name='Mixed',data=json.dumps({
            'KanalD.tr': {'display_name':'D Türkiye'}, 'DasErste.de': {'display_name':'Das Erste HD'}}))
        db.fetchall.side_effect = [[src], rows, rows]
        self.assertEqual(guide.match_guides(db),2)
        self.assertEqual([x.args[1] for x in db.execute.call_args_list[-2:]],
                         [(10,'KanalD.tr','',0,10),(10,'DasErste.de','',1,10)])
        logos = [dict(channel=i,url='https://example.org/'+i) for i in ('KanalD.tr','DasErste.de')]
        channels = [dict(id='KanalD.tr',name='Kanal D',country='TR'),
                    dict(id='DasErste.de',name='Das Erste',country='DE')]
        with patch.object(guide,'table',side_effect=[logos,channels]):
            self.assertEqual(guide.match_logos(db),2)
        self.assertEqual([x.args[1] for x in db.execute.call_args_list[-2:]],
                         [('https://example.org/KanalD.tr',0),('https://example.org/DasErste.de',1)])
