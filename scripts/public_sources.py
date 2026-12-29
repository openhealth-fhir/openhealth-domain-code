"""Public, credential-free source adapters. Do not persist the raw Korean files."""
import csv
import datetime
import io
import json
import re
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

PORTAL = 'https://www.data.go.kr'
UCUM = 'https://raw.githubusercontent.com/ucum-org/ucum/main/'
TITLES = {
    '15067467': '건강보험심사평가원_상병마스터',
    '15051061': '건강보험심사평가원_의료행위별 의료기관종별 건강보험 진료 통계',
    '3069474': '보건복지부 국립소록도병원_의약품정보',
}


def download(url, form=None):
    request = urllib.request.Request(url, data=urllib.parse.urlencode(form).encode() if form else None)
    with urllib.request.urlopen(request, timeout=45) as reply:
        if reply.status != 200 or reply.geturl() != url:
            raise ValueError('Unexpected public source response')
        data = reply.read(64 * 1024 * 1024 + 1)
        if not data or len(data) > 64 * 1024 * 1024:
            raise ValueError('Empty or oversized public release')
        return data


def metadata(dataset, page):
    items = [json.loads(match) for match in re.findall(
        r'<script type="application/ld\+json">(.*?)</script>', page, re.S)]
    info, = [item for item in items if item.get('identifier') == dataset]
    expected = '이용허락범위 제한 없음' if dataset == '3069474' else '공공저작물 : 출처표시 (제 1유형)'
    if info['license']['name'] != expected or info['encodingFormat'].upper() != 'CSV':
        raise ValueError('Review source license or format change')
    title, stamp = info['alternateName'].rsplit('_',1)
    if title != TITLES[dataset] or not re.fullmatch('[0-9]{8}',stamp):
        raise ValueError('Unexpected dataset name')
    datetime.datetime.strptime(stamp,'%Y%m%d')
    key, = re.findall(r"fn_fileDataDown\('"+dataset+r"',\s*'(uddi:[a-f0-9-]+)'", page)
    return stamp,key


def fetch(dataset):
    if dataset == 'ucum':
        body = download(UCUM+'ucum-essence.xml')
        version = ET.fromstring(body).attrib['version']
        if not re.fullmatch(r'[0-9]+(?:\.[0-9]+){1,2}',version):
            raise ValueError('Unexpected UCUM release name')
        return version, body
    stamp, key = metadata(dataset, download(f'{PORTAL}/data/{dataset}/fileData.do').decode('utf-8'))
    info = json.loads(download(PORTAL+'/tcs/dss/selectFileDataDownload.do',dict(
        publicDataPk=dataset, publicDataDetailPk=key, atchFileId='', fileDetailSn='1', publicDataTyCode='PR0051')))
    if info.get('status') is not True:
        raise ValueError('Public attachment unavailable')
    params = urllib.parse.urlencode(dict(atchFileId=info['atchFileId'],fileDetailSn=info['fileDetailSn']))
    return stamp, download(PORTAL+'/cmm/cmm/fileDownload.do?'+params)


def records(body):
    try:
        text = body.decode('utf-8-sig')
    except UnicodeDecodeError:
        text = body.decode('cp949')
    reader = csv.DictReader(io.StringIO(text,newline=''),strict=True)
    if not reader.fieldnames or len(set(reader.fieldnames)) != len(reader.fieldnames):
        raise ValueError('Invalid CSV header')
    for row in reader:
        if None in row or None in row.values():
            raise ValueError('Ragged CSV')
        yield row


class Snapshot:
    def __init__(self,dataset,version):
        self.source = ('MOHW-' if dataset=='3069474' else 'HIRA-')+dataset if dataset!='ucum' else 'UCUM-Essence'
        self.version = version
        self.codes = {}
        self.labels = set()
        self.links = set()
        self.flags = {}

    def add(self,uri,code,group,status='PUBLISHED'):
        if not code.strip():
            raise ValueError('Empty code')
        key = uri,self.version,code
        value = group,status,self.source
        if self.codes.setdefault(key,value) != value:
            raise ValueError('Conflicting code')
        return key

    def label(self,key,language,title,role='PREFERRED'):
        if title.strip():
            self.labels.add((*key,language,role,' '.join(title.split()),self.source))

    def write(self,folder):
        folder.mkdir()
        tables = {'codes':[(*k,*v) for k,v in self.codes.items()], 'labels':self.labels,
                  'links':self.links, 'hira-flags':self.flags.values(), 'systems':[]}
        for name,rows in tables.items():
            with (folder/(name+'.tsv')).open('w',encoding='utf-8',newline='') as out:
                for row in sorted(rows):
                    if any(not v.strip() or len(v.encode())>16000 or re.search(r'[\x00-\x1f\u0085\u2028\u2029]',v) for v in row):
                        raise ValueError('Invalid TSV field')
                    out.write('\t'.join(row)+'\n')


def parse(dataset, version, body):
    data = Snapshot(dataset,version)
    if dataset == 'ucum':
        root = ET.fromstring(body)
        if root.attrib['version'] != version or root.tag != '{http://unitsofmeasure.org/ucum-essence}root':
            raise ValueError('UCUM metadata mismatch')
        for element in root:
            tag = element.tag.split('}')[-1]
            if tag not in ('prefix','unit','base-unit'):
                raise ValueError('Review new UCUM definition type')
            prefix = tag == 'prefix'
            key = data.add('urn:openhealth:ucum-prefix' if prefix else 'http://unitsofmeasure.org',
                           element.attrib['Code'],'UcumPrefix' if prefix else 'Ucum')
            for i,name in enumerate(element.findall('{*}name')):
                data.label(key,'en',''.join(name.itertext()),'SYNONYM' if i else 'PREFERRED')
        return data
    for row in records(body):
        if dataset == '15067467':
            key = data.add('urn:openhealth:hira:disease-master',row['상병기호'],'HiraDisease')
            flags = row['완전코드구분'] or '-',row['주상병사용구분'] or '-'
            if not set(flags) <= {'N','-'} or data.flags.setdefault(key,(*key,*flags)) != (*key,*flags):
                raise ValueError('Conflicting claim restrictions')
            for lang,column in [('ko','한글명'),('en','영문명')]:
                if not row[column].strip():
                    raise ValueError('Missing disease name')
                data.label(key,lang,row[column],'SYNONYM')
        elif dataset == '15051061':
            if row['진료년도'] != version[:4]:
                raise ValueError('Unexpected claim year')
            if re.fullmatch('[A-Z0-9]{5}',row['행위코드']):
                data.add('http://www.hl7korea.or.kr/CodeSystem/hira-edi-procedure',
                         row['행위코드'],'HiraProcedure','UNVERIFIED')
        elif dataset == '3069474':
            if row['종료약'] not in ('Y','N') or not row['성분명'].strip():
                raise ValueError('Missing drug name or status')
            uri = 'urn:openhealth:sorokdo:'
            key = data.add(uri+'drug',row['약품코드'],'SorokdoDrug',
                           'INACTIVE' if row['종료약']=='Y' else 'PUBLISHED')
            data.label(key,'ko',row['성분명'])
            data.label(key,'en',row['영문명'])
            if row['주성분 코드'].strip():
                to = data.add(uri+'ingredient',row['주성분 코드'],'SorokdoIngredient')
                data.links.add((*key,'INGREDIENT',*to,data.source))
            if row['효능코드'].strip():
                to = data.add(uri+'class',row['효능코드'],'SorokdoClass')
                data.label(to,'ko',row['효능분류명'])
                data.links.add((*key,'CLASSIFICATION',*to,data.source))
        else:
            raise ValueError('Unexpected dataset')
    return data
