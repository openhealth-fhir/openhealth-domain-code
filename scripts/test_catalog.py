import tempfile
import unittest
from pathlib import Path

from generate import generate
from import_loinc import convert, URI


class TestCatalog(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.csv = self.root/'input.csv'
        self.csv.write_text('LOINC_NUM,STATUS,LONG_COMMON_NAME,SHORTNAME,RELATEDNAMES2\n'
                            'X,DEPRECATED,"Old, name",AA,aa;bb\nY,ACTIVE,New,BB,\n')

    def test_translations_retired_code_and_replacement(self):
        ko = self.root/'ko.csv'
        ko.write_text('LOINC_NUM,LONG_COMMON_NAME\nX,이전 이름\n')
        links = self.root/'map.csv'
        links.write_text('LOINC,MAP_TO\nX,Y\n')
        path = convert(self.csv,'1.0',self.root,[('ko-KR',ko)],links)
        generate([path],self.root/'generated')
        self.assertIn('DEPRECATED',(path/'codes.tsv').read_text())
        self.assertIn('ko-kr',(self.root/'generated/resources/openhealth/domain/code/labels.tsv').read_text())
        self.assertIn('REPLACEMENT_CANDIDATE',(path/'links.tsv').read_text())
        with self.assertRaises(FileExistsError):
            convert(self.csv,'1.0',self.root)

    def test_cross_release_label_and_flag_rejected(self):
        a,b = [convert(self.csv,v,self.root) for v in ['1.0','2.0']]
        original = (b/'labels.tsv').read_text()
        (b/'labels.tsv').write_text((a/'labels.tsv').read_text())
        with self.assertRaises(ValueError):
            generate([a,b],self.root/'generated')
        (b/'labels.tsv').write_text(original)
        (b/'hira-flags.tsv').write_text(URI+'\t1.0\tX\tN\t-\n')
        with self.assertRaises(ValueError):
            generate([a,b],self.root/'generated')

    def test_history_and_cross_release_preservation(self):
        current = convert(self.csv,'2.0',self.root)
        self.csv.write_text('LOINC_NUM,STATUS,LONG_COMMON_NAME\nZ,DEPRECATED,Old\n')
        history = self.root/'history.csv'
        history.write_text('LOINC_NUM,LANGUAGE,LABEL\nZ,ko,옛 이름\n')
        links = self.root/'links.csv'
        links.write_text('LOINC,MAP_TO\nZ,Y\n')
        old = convert(self.csv,'1.0',self.root,[],links,'2.0',history)
        destination = self.root/'generated'
        generate([old,current],destination)
        output = destination/'resources/openhealth/domain/code/labels.tsv'
        self.assertIn('HISTORICAL',output.read_text())
        (old/'hira-flags.tsv').write_text(URI+'\t1.0\tZ\tINVALID\t-\n')
        with self.assertRaises(ValueError):
            generate([old,current],destination)
        self.assertIn('HISTORICAL',output.read_text())

    def test_no_partial_import(self):
        self.csv.write_text(self.csv.read_text()+'X,ACTIVE,Repeated,,\n')
        with self.assertRaises(ValueError):
            convert(self.csv,'1.0',self.root)
        self.assertFalse((self.root/'loinc-1.0').exists())


if __name__ == '__main__':
    unittest.main()
