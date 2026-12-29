"""Rebuild reviewed inputs from OpenHealth source checkouts, FHIR R4 and the UCUM worksheet. No network."""
import collections
import csv
import hashlib
import json
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

domain, legacy, kr, r4, book, master, procedures, drugs, r5 = map(Path, sys.argv[1:])
model = domain / 'src/main/kotlin/us/myong/openhealth/domain/model'
sql = legacy / 'migrations'
out = Path('data')
systems, concepts, labels, links = {}, {}, set(), set()
names = {}
for line in (domain / 'src/test/resources/medical-terms.tsv').read_text().splitlines():
    group, system, value = line.split('\t')
    if group == 'MedicalCodeSystem':
        systems[system] = value
    else:
        names[group] = system


def add(group, system, version, code, state, source):
    key = system, version, code
    if key in concepts and concepts[key][1] != state:
        raise ValueError(key)
    concepts.setdefault(key, (group, state, source))
    return key


def label(key, lang, role, text, source):
    if text and text.strip() and text.strip() != key[2]:
        labels.add((*key, lang, role, ' '.join(text.split()), source))


def language(text):
    return 'ko' if re.search('[가-힣]', text) else 'en'


def local(group, code, source):
    return add(group, 'urn:openhealth:legacy:' + group, 'legacy', code, 'LEGACY', source)


def write(name, rows):
    with (out / (name + '.tsv')).open('w') as f:
        for row in sorted(rows):
            assert all(v and not re.search(r'[\r\n\t]', v) for v in row), row
            f.write('\t'.join(row) + '\n')


def state(d, c):
    props = {p['code']: p for p in c.get('property', [])}
    if d.get('status') == 'retired' or props.get('inactive', {}).get('valueBoolean'):
        return 'INACTIVE'
    if 'deprecated' in props or props.get('status', {}).get('valueCode') == 'deprecated':
        return 'DEPRECATED'
    return 'PUBLISHED' if d.get('status') == 'active' else 'UNVERIFIED'


for f in sorted(kr.glob('CodeSystem-*.json')):
    d = json.loads(f.read_text())
    if d.get('content') != 'complete':
        continue
    group = next(g for g,s in names.items() if systems[s] == d['url'])
    for c in d['concept']:
        k = add(group, d['url'], d['version'], c['code'], state(d,c), d['id'])
        label(k,'ko','PREFERRED',c['display'],d['id'])
        for t in c.get('designation', []):
            label(k,t['language'],'SYNONYM',t['value'],d['id'])

for group, sysname in names.items():
    if sysname.startswith('KR_'):
        continue
    text = (model / (group + '.kt')).read_text()
    for a,b in re.findall(r'^    \w+\(\s*("(?:\\.|[^"\\])*"),\s*("(?:\\.|[^"\\])*"),?\s*\),',text,re.M):
        code, title = [json.loads(x.replace('\\$', '$')) for x in (a,b)]
        k = add(group, systems[sysname], 'snapshot', code, 'UNVERIFIED' if not systems[sysname].startswith('urn:') else 'LEGACY', group)
        label(k,language(title),'PREFERRED',title,group)

def recurse(cs):
    for c in cs:
        yield c
        yield from recurse(c.get('concept', []))


for e in json.loads(r4.read_text(encoding='utf-8-sig'))['entry']:
    d = e['resource']
    if d['resourceType'] != 'CodeSystem' or d.get('content') != 'complete' or not d['url'].startswith('http://hl7.org/fhir/'):
        continue
    for c in recurse(d.get('concept', [])):
        k = add('FhirR4', d['url'], d['version'], c['code'], state(d,c), 'FHIR-R4')
        label(k,'en','PREFERRED',c.get('display'),'FHIR-R4')
        for t in c.get('designation', []):
            label(k,t.get('language','und'),'SYNONYM',t['value'],'FHIR-R4')

ucum = systems['UCUM']
root = ET.parse('sources/ucum-essence.xml').getroot()
for u in root:
    prefix = u.tag.endswith('}prefix')
    k = add('UcumPrefix' if prefix else 'Ucum', 'urn:openhealth:ucum-prefix' if prefix else ucum,
            root.get('version'), u.get('Code'), 'PUBLISHED', 'UCUM-Essence')
    for i, n in enumerate(u.findall('{*}name')):
        label(k,'en','SYNONYM' if i else 'PREFERRED',''.join(n.itertext()),'UCUM-Essence')

z = zipfile.ZipFile(book)
strings = [''.join(i.itertext()) for i in ET.fromstring(z.read('xl/sharedStrings.xml'))]


def rows(n):
    for row in ET.fromstring(z.read('xl/worksheets/sheet%d.xml'%n)).findall('.//{*}row'):
        yield {c.get('r')[0]:strings[int(c.findtext('{*}v'))] for c in row if c.get('t')=='s'}


def unit(code):
    for version in (root.get('version'), 'examples-2020', 'snapshot'):
        key = ucum,version,code
        if key in concepts:
            return key
    return None


for r in list(rows(1))[2:]:
    code = r['B']
    k = unit(code) or add('Ucum',ucum,'examples-2020',code,'EXAMPLE','UCUM-Examples')
    label(k,'en','SYNONYM',r['C'],'UCUM-Examples')
for r in list(rows(3))[1:]:
    old = r.get('I')
    target = unit(r.get('B'))
    if old and old != 'N/A' and target and old != target[2]:
        k = local('OldUnit',old,'UCUM-Corrections')
        links.add((*k,'CORRECTION_CANDIDATE',*target,'UCUM-Corrections'))
for code in re.findall(r'^    \w+\("([^"]+)"\),',(model/'ClinicalUnit.kt').read_text(),re.M):
    if not unit(code):
        add('Ucum',ucum,'snapshot',code,'UNVERIFIED','ClinicalUnit')


def lab(code):
    for s in ('LOINC','LEGACY_LAB'):
        k = systems[s], 'snapshot', code
        if k in concepts:
            return k
    return local('LabLiteral',code,'legacy-literal')


for f in sorted(sql.glob('*loinc*.sql')):
    text = f.read_text()
    for fragment in text.split('INSERT INTO loinc_code (')[1:]:
        if not re.match(r'code,\s*name_ko,\s*name_en',fragment):
            continue
        for code, ko, en in re.findall(r"\(\s*'(\d+-\d)'\s*,\s*'([^']+)'\s*,\s*'([^']+)'",fragment.split('ON CONFLICT')[0]):
            label(lab(code),'ko','SYNONYM',ko,f.name)
            label(lab(code),'en','SYNONYM',en,f.name)
    for code, title in re.findall(r"\('(\d+-\d)',\s*'ja',\s*'([^']+)'",text):
        label(lab(code),'ja','PREFERRED',title,f.name)

for f in sorted(sql.glob('13[234]_server*.sql')):
    for table, fragment in re.findall(r'INSERT INTO (\w+)_i18n (.*?);',f.read_text(),re.S):
        for code,lang,title in re.findall(r"\(\s*'([^']+)',\s*'(ko|en|ja)',\s*'((?:''|[^'])+)'",fragment):
            system = {'checkup_procedure':'CHECKUP_PROCEDURE','exercise_item':'EXERCISE'}.get(table)
            k = (systems.get(system), 'snapshot', code)
            if k not in concepts:
                k = local('Legacy' + table.title().replace('_',''),code,f.name)
            label(k,lang,'SYNONYM',title.replace("''","'"),f.name)

for f in sorted(sql.glob('11*.sql')):
    for code,title in re.findall(r"\('([^']+)',\s*'([^']+)',\s*'(?:name_variant|abbreviation|english|korean|alias)'",f.read_text()):
        k = systems['CHECKUP_PROCEDURE'],'snapshot',code
        if k not in concepts:
            k = local('LegacyCheckupProcedure',code,f.name)
        label(k,language(title),'RELATED',title,f.name)
    for title,code in re.findall(r"\('ssoccare',\s*'([^']+)',\s*(?:NULL|'[^']*'),\s*'([^']+)'",f.read_text()):
        k = systems['CHECKUP_PROCEDURE'],'snapshot',code
        if k not in concepts:
            k = local('LegacyCheckupProcedure',code,f.name)
        label(k,language(title),'RELATED',title,f.name)

d = (legacy/'medical-dictionary.ts').read_text()
for name in ('MEDICAL_DIAGNOSES','ANATOMICAL_TERMS','PROCEDURE_TERMS','THORACIC_RADIOLOGY_TERMS'):
    section = d.split('export const '+name+' =')[1].split(']);')[0]
    for word in re.findall(r'^\s*"([^"]+)"',section,re.M):
        k = local('Dictionary'+name.title().replace('_',''),word,name)
        labels.add((*k,language(word),'PREFERRED',word,name))
for en, ko in re.findall(r'\["([^"]+)", "([^"]+)"\]',d.split('export const MEDICAL_TERM_MAP =')[1].split(']);')[0]):
    k = local('Bilingual',en,'MEDICAL_TERM_MAP')
    labels.update([(*k,'en','PREFERRED',en,'MEDICAL_TERM_MAP'),(*k,'ko','PREFERRED',ko,'MEDICAL_TERM_MAP')])
for group in re.findall(r'^\s*\[("[^\]]+")\]',d.split('export const SYNONYM_GROUPS:')[1].split('];')[0],re.M):
    words = json.loads('['+group+']')
    k = local('RelatedGroup',words[0],'SYNONYM_GROUPS')
    for word in words:
        labels.add((*k,language(word),'RELATED',word,'SYNONYM_GROUPS'))

for esi,code,display in re.findall(r'(ESI\d+):\s*\{\s*code: "([^"]+)",\s*display: "([^"]+)"',(legacy/'medical-codes.ts').read_text()):
    k = local('Esi',esi,'ESI_TO_LOINC')
    label(k,'ko','PREFERRED',display,'ESI_TO_LOINC')
    links.add((*k,'LEGACY_CANDIDATE',*lab(code),'ESI_TO_LOINC'))

medical = (legacy/'medical-codes.ts').read_text()
for code,ko,en in re.findall(r'code:\s*"([^"]+)",\s*nameKor:\s*"([^"]+)",\s*nameEng:\s*"([^"]+)"',medical):
    k = systems['LEGACY_KCD'],'snapshot',code
    if k not in concepts:
        k = local('DiagnosisLiteral',code,'kcdMapping')
    label(k,'ko','SYNONYM',ko,'kcdMapping')
    label(k,'en','SYNONYM',en,'kcdMapping')
for code,ko in re.findall(r'code:\s*"([^"]+)",\s*name:\s*"([^"]+)"',medical.split('const labTestMapping:')[1].split('};')[0]):
    k = local('Esi' if code.startswith('ESI') else 'LabName',code,'labTestMapping')
    label(k,'ko','PREFERRED',ko,'labTestMapping')
    labels.add((*k,'en','ABBREVIATION',code,'labTestMapping'))
section = d.split('export const DISEASE_LAB_KEYWORDS =')[1].split(']);')[0]
for disease,terms in re.findall(r'\[\s*"([^"]+)",\s*\[([^\]]*)\]',section):
    k = local('DiseaseSearch',disease,'DISEASE_LAB_KEYWORDS')
    for word in [disease]+re.findall(r'"([^"]+)"',terms):
        labels.add((*k,language(word),'RELATED',word,'DISEASE_LAB_KEYWORDS'))
for f in sorted(sql.glob('13[34]_server*.sql')):
    for lang,title,code in re.findall(r"SELECT id, '(en|ja)', '([^']+)',[^;]+?english_code = '([^']+)'",f.read_text()):
        k = systems['VACCINATION'],'snapshot',code
        if k not in concepts:
            k = local('LegacyVaccine',code,f.name)
        label(k,lang,'SYNONYM',title,f.name)

audit = set()
for f in sorted(legacy.rglob('*')):
    if f.suffix not in ('.ts','.sql') or f.is_symlink():
        continue
    text = f.read_text()
    for n,line in enumerate(text.splitlines(),1):
        for code in re.findall(r"""['"]([0-9]{1,7}-[0-9])['"]""",line):
            k = lab(code) if len(code.split('-')[0]) >= 2 else local('RangeLiteral',code,'legacy-literal')
            audit.add((str(f.relative_to(legacy)),str(n),code,concepts[k][0]))
identities = {(k[0],k[2]) for k in concepts}
for row in (domain/'src/test/resources/medical-terms.tsv').read_text().splitlines():
    group, system, code = row.split('\t')
    if group != 'MedicalCodeSystem' and (systems[system],code) not in identities:
        raise ValueError('missing source entry: ' + row)
for f in sql.glob('185_facility*.sql'):
    for lang,section in re.findall(r"SELECT ft.id, '(ko|en|ja)', t.name_\w+\s+FROM \(VALUES (.*?)\) AS", f.read_text(), re.S):
        for code,title in re.findall(r"\('([^']+)', '([^']+)'\)",section):
            label(local('Facility',code,f.name),lang,'PREFERRED',title,f.name)
for f in sql.glob('184_allergen*.sql'):
    for title,ja in re.findall(r"\('([^']+)', '([^']+)'\)",f.read_text()):
        for key in concepts:
            if key[0] == systems['ALLERGEN'] and key[2].endswith('/'+title):
                label(key,'ja','PREFERRED',ja,f.name)
if hashlib.sha256(master.read_bytes()).hexdigest() != '9d3d5618153ca0c79f7b4ff99a5da575e4bf5371a477d63d6187cef0e94a0072':
    raise ValueError('unexpected HIRA release')
systems['HIRA_KCD9'] = 'urn:openhealth:hira:disease-master'
flags = set()
with master.open(encoding='cp949',newline='') as f:
    for row in csv.DictReader(f):
        code = row['상병기호']
        k = add('HiraDisease',systems['HIRA_KCD9'],'20260331',code,'PUBLISHED','HIRA-15067467')
        for lang,field in [('ko','한글명'),('en','영문명')]:
            label(k,lang,'SYNONYM',row[field],'HIRA-15067467')
        flags.add((*k,row['완전코드구분'] or '-',row['주상병사용구분'] or '-'))
for key in list(concepts):
    if key[0] == systems['LEGACY_KCD']:
        target = systems['HIRA_KCD9'],'20260331',key[2].replace('.','')
        if target in concepts:
            links.add((*key,'LEGACY_CANDIDATE',*target,'legacy-spelling'))
for system,version,code,lang,role,title in [line.split('\t') for line in Path('sources/aliases.tsv').read_text().splitlines()]:
    key = systems[system],version,code
    if key not in concepts:
        raise ValueError(key)
    label(key,lang,role,title,'OpenHealth')
if hashlib.sha256(procedures.read_bytes()).hexdigest() != '0317ce012bdbafcf68ff18d17a0b005b9760d491fa2d9434684a487e01ade1e8':
    raise ValueError('unexpected procedure release')
with procedures.open(encoding='cp949',newline='') as f:
    for row in csv.DictReader(f):
        code = row['행위코드']
        if re.fullmatch('[A-Z0-9]{5}',code):
            add('HiraProcedure', systems['KR_HIRA_EDI_PROCEDURE'],'claims-2025',code,'UNVERIFIED','HIRA-15051061')
if hashlib.sha256(drugs.read_bytes()).hexdigest() != 'c15226e952930f3d9afcc28e764ac80d1f147e314ffd292480a5858222802d30':
    raise ValueError('unexpected medication release')
systems['SOROKDO_DRUG'] = 'urn:openhealth:sorokdo:drug'
systems['SOROKDO_INGREDIENT'] = 'urn:openhealth:sorokdo:ingredient'
systems['SOROKDO_CLASS'] = 'urn:openhealth:sorokdo:class'
with drugs.open(encoding='cp949',newline='') as f:
    for row in csv.DictReader(f):
        def drug(group, tag, field, state='PUBLISHED'):
            return add(group,systems['SOROKDO_'+tag],'20240829',row[field],state,'MOHW-3069474')
        k = drug('SorokdoDrug','DRUG','약품코드','INACTIVE' if row['종료약']=='Y' else 'PUBLISHED')
        label(k,'ko','PREFERRED',row['성분명'],'MOHW-3069474')
        label(k,'en','PREFERRED',row['영문명'],'MOHW-3069474')
        if row['주성분 코드'].strip():
            target = drug('SorokdoIngredient','INGREDIENT','주성분 코드')
            links.add((*k,'INGREDIENT',*target,'MOHW-3069474'))
        if row['효능코드'].strip():
            target = drug('SorokdoClass','CLASS','효능코드')
            label(target,'ko','PREFERRED',row['효능분류명'],'MOHW-3069474')
            links.add((*k,'CLASSIFICATION',*target,'MOHW-3069474'))
for version,path in [('4.0.1',r4), ('5.0.0',r5)]:
    for item in json.loads(path.read_text(encoding='utf-8-sig'))['entry']:
        d = item['resource']
        if (version=='5.0.0' and d['resourceType']=='CodeSystem' and d.get('content')=='complete'
                and d['url'].startswith('http://hl7.org/fhir/')):
            for c in recurse(d.get('concept',[])):
                k = add('FhirR5',d['url'],version,c['code'],state(d,c),'FHIR-R5')
                label(k,'en','PREFERRED',c.get('display'),'FHIR-R5')
        for block in d.get('compose',{}).get('include',[]):
            system = block.get('system')
            if system not in (systems['LOINC'],ucum,systems['DICOM']):
                continue
            for c in block.get('concept',[]):
                if not c.get('code') or not c['code'].strip():
                    continue
                group = {systems['LOINC']:'LoincReference',ucum:'UcumReference',systems['DICOM']:'DicomReference'}[system]
                src = 'FHIR-'+version+'-'+d['id']
                k = add(group,system,'fhir-'+version,c['code'],'UNVERIFIED',src)
                label(k,'en','SYNONYM',c.get('display'),src)
write('hira-flags',flags)
for f in sorted(legacy.rglob('*')):
    if f.suffix not in ('.ts','.sql') or f.is_symlink():
        continue
    for n,line in enumerate(f.read_text().splitlines(),1):
        patterns = [('ESI',r"""['"\s](ESI[0-9]{4})['":]"""),
                    ('DiagnosisLike',r"""['"]([A-Z][0-9]{2}(?:\.[0-9A-Z]{1,4})?)['"]"""),
                    ('UnitLiteral',r"""\bunit:\s*["']([^"'\t]{1,35})["']""")]
        for family,pattern in patterns:
            for code in re.findall(pattern,line):
                if family=='UnitLiteral' and code.strip() and re.fullmatch(r'[A-Za-z0-9%./_µμ°²³^{}\[\]*()+\-가-힣 ]+',code):
                    k = unit(code)
                    category = 'UnitSeen' if k else 'UnitUnverified'
                    if k is None:
                        old = local('LegacyUnit',code,'legacy-literal')
                        equivalent = {'mmHg':'mm[Hg]', 'mcg':'ug', 'hr':'h', 'days':'d', 'seconds':'s',
                                      'degC':'Cel','10^3/uL':'10*3/uL','10^6/uL':'10*6/uL'}.get(code)
                        if equivalent and unit(equivalent):
                            links.add((*old,'LEGACY_CANDIDATE',*unit(equivalent),'legacy-unit-spelling'))
                elif family=='DiagnosisLike':
                    category = 'KcdCandidate' if (systems['LEGACY_KCD'],code) in identities else 'DiagnosisLike'
                elif family=='ESI':
                    category = 'Esi' if ('urn:openhealth:legacy:Esi',code) in identities else 'EsiUnknown'
                else:
                    continue
                audit.add((str(f.relative_to(legacy)),str(n),code,category))
write('legacy-audit',audit)
write('systems',systems.items())
write('codes',[(*k,*v) for k,v in concepts.items()])
write('labels',labels)
write('links',links)
print(len(concepts),len(labels),len(links),len(audit),collections.Counter(x[0] for x in concepts.values()))
print(collections.Counter(l[3] for l in labels))
