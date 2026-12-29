import json
import tempfile
import unittest
from pathlib import Path

from collect import collect
from generate import generate
from public_sources import parse, metadata

DISEASE = ('상병기호,한글명,영문명,완전코드구분,주상병사용구분\n'
           'A00,검사,Sample,N,\nA00,다른 이름,Alias,N,\n').encode('cp949')


class PublicCollectionTest(unittest.TestCase):
    def setUp(self):
        base = tempfile.TemporaryDirectory()
        self.addCleanup(base.cleanup)
        self.root = Path(base.name)/'releases'
        self.root.mkdir()
        self.manifest = self.root/'baseline.json'
        self.manifest.write_text(json.dumps({'15067467':['20250101','old',1]}))

    def test_append_preserves_synonyms_and_is_idempotent(self):
        def download(_):
            return '20260101',DISEASE
        self.assertEqual(collect(self.root,download),1)
        self.assertEqual(collect(self.root,download),0)
        snapshot = self.root/'15067467-20260101'
        self.assertEqual(len((snapshot/'labels.tsv').read_text().splitlines()),4)
        self.assertEqual(len((snapshot/'hira-flags.tsv').read_text().splitlines()),1)
        generate([snapshot],self.root.parent/'generated')
        with self.assertRaises(ValueError):
            collect(self.root,lambda _: ('20260101',DISEASE+b'\n'))
        self.assertEqual(collect(self.root,download),0)

    def test_interrupted_fetch_does_not_publish_any_release(self):
        self.manifest.write_text(json.dumps({'15067467':['20250101','old',1],'ucum':['2.2','old',1]}))
        def interrupted(dataset):
            if dataset=='ucum':
                raise TimeoutError
            return '20260101',DISEASE
        with self.assertRaises(TimeoutError):
            collect(self.root,interrupted)
        self.assertEqual(list(self.root.iterdir()),[self.manifest])

    def test_reject_regressions_conflicts_and_wrong_licenses(self):
        for version,body in [('20240101',DISEASE),('20260101',DISEASE.splitlines()[0]),
                             ('20260101',DISEASE+b'A00,test,test,,N\n')]:
            with self.assertRaises(ValueError):
                collect(self.root,lambda _: (version,body))
        with self.assertRaises(ValueError):
            metadata('15067467','<script type="application/ld+json">'
                     '{"identifier":"15067467","license":{"name":"changed"}}</script>')

    def test_drug_and_procedure_import_are_distinct(self):
        csv = ('약품코드,종료약,성분명,영문명,주성분 코드,효능코드,효능분류명\n'
               '001,Y,예시,Sample,002,03,분류\n').encode()
        drugs = parse('3069474','20260101',csv)
        self.assertEqual(len(drugs.links),2)
        self.assertEqual(drugs.codes['urn:openhealth:sorokdo:drug','20260101','001'][1],'INACTIVE')
        claims = parse('15051061','20251231','진료년도,행위코드\n2025,00123\n'.encode())
        self.assertEqual(next(iter(claims.codes))[2],'00123')

    def test_ucum_prefix_and_unit_do_not_collide(self):
        xml = b'<root xmlns="http://unitsofmeasure.org/ucum-essence" version="2.4">' \
              b'<prefix Code="m"><name>milli</name></prefix><base-unit Code="m"><name>meter</name></base-unit></root>'
        self.assertEqual(len(parse('ucum','2.4',xml).codes),2)
