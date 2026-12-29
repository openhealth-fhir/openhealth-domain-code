"""Compile normalized data to bounded JVM enums. Never download data during a build."""
import collections
import hashlib
import json
import re
import tempfile
import sys
from pathlib import Path


def quote(value):
    return json.dumps(value, ensure_ascii=False).replace('$', '\\$')


def rows(file, count):
    for n, line in enumerate(file.read_text().splitlines(), 1):
        fields = tuple(line.split('\t'))
        if len(fields) != count or not all(v.strip() and len(v.encode('utf-8')) <= 16000 for v in fields) or any('\x00' in v for v in fields):
            raise ValueError(f'{file.name}:{n} invalid row')
        yield fields


def compile_inputs(inputs, root):
    groups = collections.defaultdict(list)
    codes = set()
    owners = {}
    systems = {}
    for folder in inputs:
        for symbol, uri in rows(folder/'systems.tsv',2):
            if not re.fullmatch('[A-Z][A-Z_0-9]*', symbol) or systems.setdefault(symbol,uri)!=uri:
                raise ValueError('conflicting system name')
        for row in rows(folder/'codes.tsv',6):
            system,version,code,group,status,source = row
            if not re.fullmatch('[A-Z][A-Za-z0-9]*',group) or row[:3] in codes:
                raise ValueError('invalid group or duplicate system/version/code')
            if status not in {'PUBLISHED','LEGACY','EXAMPLE','UNVERIFIED','ACTIVE','DEPRECATED','DISCOURAGED','TRIAL','INACTIVE'}:
                raise ValueError('invalid status')
            codes.add(row[:3])
            owners[row[:3]] = folder
            groups[group].append(row)
    labels, links = set(), set()
    for folder in inputs:
        for row in rows(folder/'labels.tsv',7):
            if owners.get(row[:3]) != folder or row[4] not in {'PREFERRED','SYNONYM','HISTORICAL','RELATED','ABBREVIATION'}:
                raise ValueError('invalid designation')
            if not re.fullmatch('[a-z]{2,8}(-[a-z0-9]{1,8})*',row[3].lower()):
                raise ValueError('invalid language')
            labels.add((*row[:3],row[3].lower(),*row[4:]))
        for row in rows(folder/'links.tsv',8):
            if owners.get(row[:3]) != folder or row[4:7] not in codes or row[:3]==row[4:7]:
                raise ValueError('invalid mapping endpoint')
            if row[3] not in {'INGREDIENT','CLASSIFICATION','LEGACY_CANDIDATE','CORRECTION_CANDIDATE','REPLACEMENT_CANDIDATE'}:
                raise ValueError('invalid mapping relation')
            links.add(row)
    package = 'us.myong.openhealth.domain.code.model'
    target = root/'kotlin'/package.replace('.','/')
    target.mkdir(parents=True)
    resources = root/'resources/openhealth/domain/code'
    resources.mkdir(parents=True)
    for name, records in [('labels',labels),('links',links)]:
        (resources/(name+'.tsv')).write_text(''.join('\t'.join(r)+'\n' for r in sorted(records)))
    def emit(name, body):
        path = target/(name+'.kt')
        if path.exists():
            raise ValueError('conflicting enum name')
        path.write_text('package '+package+'\n\n'+body+'\n')
    emit('CodeSystem', 'public enum class CodeSystem(public val uri: String) {\n'+
         ''.join(f'    {s}({quote(u)}),\n' for s,u in sorted(systems.items()))+'}')
    java = root/'java'/package.replace('.','/')
    java.mkdir(parents=True)
    registry = []
    for group, entries in sorted(groups.items()):
        entries.sort()
        for start in range(0,len(entries),200):
            name = group + (str(start//200+1).zfill(3) if len(entries)>200 else '')
            body = ['package '+package+';', f'public enum {name} implements MedicalCode {{']
            for system,version,code,_,status,source in entries[start:start+200]:
                digest = hashlib.sha256('\t'.join([system,version,code]).encode()).hexdigest()[:12].upper()
                stem = re.sub('[^A-Za-z0-9]+','_',code).strip('_').upper()[:45]
                symbol = 'C_'+(stem+'_' if stem else '')+digest
                args = ','.join(json.dumps(v,ensure_ascii=False) for v in [system,version,code,source])
                body.append(f'    {symbol}({args},CodeStatus.{status}),')
            body.extend(['    ;', '    private final CodeKey key;', '    private final CodeStatus status;',
                '    private final String source;',
                f'    {name}(String system, String version, String code, String source, CodeStatus status) {{',
                '        key = new CodeKey(system, version, code); this.source = source; this.status = status;',
                '    }', '    public CodeKey getKey() { return key; }',
                '    public CodeStatus getStatus() { return status; }',
                '    public String getSource() { return source; }', '}'])
            path = java/(name+'.java')
            if path.exists() or name in {'MedicalCode','CodeKey','CodeSystem','CodeStatus','GeneratedCatalog'}:
                raise ValueError('conflicting group name')
            path.write_text('\n'.join(body)+'\n')
            registry.append('        java.util.Collections.addAll(result, '+name+'.values());')
    (java/'GeneratedCatalog.java').write_text('package '+package+';\npublic final class GeneratedCatalog {\n'
        '    public static java.util.List<MedicalCode> entries() {\n'
        '        var result = new java.util.ArrayList<MedicalCode>();\n'+'\n'.join(registry)+
        '\n        return java.util.List.copyOf(result);\n    }\n}\n')
    flags = {}
    for folder in inputs:
        if (folder/'hira-flags.tsv').exists():
            for row in rows(folder/'hira-flags.tsv',5):
                if owners.get(row[:3]) != folder or row[:3] in flags or not set(row[3:]) <= {'N','-'}:
                    raise ValueError('invalid HIRA flag')
                flags[row[:3]] = row
    (resources/'hira-flags.tsv').write_text(''.join('\t'.join(r)+'\n' for r in sorted(flags.values())))
    print(f'{len(codes)} codes, {len(labels)} labels, {len(links)} links, {len(registry)} enum shards')


def generate(inputs, root):
    root.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root.parent) as tmp:
        stage = Path(tmp)/'next'
        previous = Path(tmp)/'previous'
        compile_inputs(inputs,stage)
        if root.exists():
            root.rename(previous)
        try:
            stage.rename(root)
        except BaseException:
            if previous.exists():
                previous.rename(root)
            raise


if __name__ == '__main__':
    folders = [Path('data')] + sorted(p.parent for p in Path('releases').glob('*/release.json'))
    for version in sys.argv[1:]:
        if not re.fullmatch(r'[0-9]+[.][0-9]+(?:[.][0-9]+)?',version):
            raise ValueError('invalid release version')
        folders.append(Path('local-releases')/('loinc-'+version))
    generate(folders, Path('build/generated/catalog'))
