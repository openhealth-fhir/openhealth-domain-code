"""Append new, validated public releases. Changes to historical inputs require manual review."""
import hashlib
import json
import tempfile
from pathlib import Path

from public_sources import fetch, parse

PRIMARY = {'ucum':'Ucum','15067467':'HiraDisease','15051061':'HiraProcedure','3069474':'SorokdoDrug'}


def order(value):
    return tuple(map(int,value.split('.')))


def collect(root, get=fetch):
    latest = json.loads((root/'baseline.json').read_text())
    for path in sorted(root.glob('*/release.json')):
        dataset,release = json.loads(path.read_text())
        if order(release[0]) > order(latest[dataset][0]):
            latest[dataset] = release
    staged = []
    with tempfile.TemporaryDirectory(dir=root.parent) as tmp:
        for dataset,(previous,checksum,size) in latest.items():
            version,body = get(dataset)
            digest = hashlib.sha256(body).hexdigest()
            if version == previous and digest == checksum:
                print(dataset,version,'unchanged',flush=True)
                continue
            if order(version) <= order(previous):
                raise ValueError(f'{dataset} changed without an increasing release version')
            snapshot = parse(dataset,version,body)
            count = sum(row[0]==PRIMARY[dataset] for row in snapshot.codes.values())
            if not size * 0.90 <= count <= size * 1.25:
                raise ValueError(f'{dataset} unusual record count: {count}')
            path = Path(tmp)/(dataset+'-'+version)
            snapshot.write(path)
            (path/'release.json').write_text(json.dumps([dataset,[version,digest,count]])+'\n')
            staged.append(path)
            print(dataset,version,count,'new records',flush=True)
        if any((root/path.name).exists() for path in staged):
            raise ValueError('Release already exists')
        for path in staged:
            path.rename(root/path.name)
    return len(staged)


if __name__ == '__main__':
    collect(Path('releases'))
