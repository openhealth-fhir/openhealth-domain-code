"""Import a downloaded Loinc.csv release as an ignored local overlay. No HTTP or credentials."""
import argparse
import csv
from pathlib import Path
import re
import tempfile

URI = "http://loinc.org"


def load(file):
    with file.open(encoding='utf-8-sig', newline='') as f:
        for raw in csv.DictReader(f):
            yield {field.upper(): value for field,value in raw.items()}


def convert(source, version, directory, translations=(), mapping=None, target_version=None, history=None):
    if not re.fullmatch(r'[0-9]+\.[0-9]+(?:\.[0-9]+)?',version):
        raise ValueError('expected release number')
    codes,labels,links = {},set(),set()
    def designation(code,lang,role,text,origin):
        if text and text.strip():
            labels.add((URI,version,code,lang,role,' '.join(text.split()),origin))
    for row in load(source):
        code = row['LOINC_NUM']
        if not (row['LONG_COMMON_NAME'] or '').strip() or not code.strip() or code in codes or row['STATUS'] not in ('ACTIVE','DISCOURAGED','DEPRECATED','TRIAL'):
            raise ValueError('duplicate identifier or unexpected status')
        codes[code] = (URI,version,code,'LoincRelease',row['STATUS'],'Loinc.csv')
        designation(code,'en','PREFERRED',row['LONG_COMMON_NAME'],'Loinc.csv')
        designation(code,'en','ABBREVIATION',row.get('SHORTNAME'),'Loinc.csv')
        for term in (row.get('RELATEDNAMES2') or '').split(';'):
            designation(code,'en','RELATED',term,'Loinc.csv')
    if not codes:
        raise ValueError('empty release')
    for lang,file in translations:
        if not re.fullmatch(r'[a-zA-Z]{2,8}(?:-[a-zA-Z0-9]{1,8})*',lang):
            raise ValueError('invalid language tag')
        for row in load(file):
            code = row['LOINC_NUM']
            if code not in codes:
                raise ValueError('unknown translation code')
            designation(code,lang,'PREFERRED',row['LONG_COMMON_NAME'],'translation-'+lang)
    if history:
        for row in load(history):
            if row['LOINC_NUM'] not in codes or not re.fullmatch(r'[a-zA-Z]{2,8}(?:-[a-zA-Z0-9]{1,8})*',row['LANGUAGE']):
                raise ValueError('unresolved historical name')
            designation(row['LOINC_NUM'],row['LANGUAGE'],'HISTORICAL',row['LABEL'],'historical-labels')
    target_codes = codes
    if target_version:
        if not mapping or not re.fullmatch(r'[0-9]+[.][0-9]+(?:[.][0-9]+)?',target_version):
            raise ValueError('expected map and target release')
        target_file = directory/('loinc-'+target_version)/'codes.tsv'
        target_codes = {line.split('\t')[2] for line in target_file.read_text().splitlines()}
    if mapping:
        for row in load(mapping):
            old,new = row['LOINC'],row['MAP_TO']
            if old not in codes or new not in target_codes or (old==new and not target_version):
                raise ValueError('unresolved map')
            links.add((URI,version,old,'REPLACEMENT_CANDIDATE',URI,target_version or version,new,'MapTo.csv'))
    directory.mkdir(parents=True,exist_ok=True)
    dest = directory/('loinc-'+version)
    if dest.exists():
        raise FileExistsError(dest)
    with tempfile.TemporaryDirectory(dir=directory) as tmp:
        for name,rows in [('systems',[('LOINC',URI)]),('codes',codes.values()),('labels',labels),('links',links)]:
            with (Path(tmp)/(name+'.tsv')).open('w',encoding='utf-8') as f:
                for row in sorted(rows):
                    if any(not v.strip() or len(v.encode('utf-8')) > 16000 or re.search(r'[\t\r\n\0]',v) for v in row):
                        raise ValueError('invalid field')
                    f.write('\t'.join(row)+'\n')
        Path(tmp).rename(dest)
    return dest


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('file',type=Path)
    cli.add_argument('version')
    cli.add_argument('--translation', nargs=2, action='append',default=[])
    cli.add_argument('--map',type=Path)
    cli.add_argument('--map-target-version')
    cli.add_argument('--history',type=Path)
    args = cli.parse_args()
    print(convert(args.file,args.version,Path('local-releases'),[(l,Path(f)) for l,f in args.translation],args.map,args.map_target_version,args.history))
