"""Fetch the four university BagIt archives and verify the original submission SHA-256s."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
from urllib.parse import urlsplit
from urllib.request import urlopen

DATASETS = {
    'NF-UNSW-NB15-v2': ('8c6e2a00-ef9c-11ed-827d-e762de186848','0e42c11dc9799a1e0851ff0b98c2ed1b47c56331a6eb99ba14c800cfe94d03ed'),
    'NF-ToN-IoT-v2': ('a4ad7080-ef9c-11ed-a964-b70596e96ad5','69dd3b8bd59e23f0718dfc69b2757cb6ca08fe2c4c1d4fd126b8bbd204bbbad2'),
    'NF-BoT-IoT-v2': ('b97fa3c0-ef9c-11ed-8007-832d3bc76ba8','8208d46a22363368cc118e6a19bf7db235d22e6d48c38b337a86087802cb3342'),
    'NF-CSE-CIC-IDS2018-v2': ('ce5161d0-ef9c-11ed-827d-e762de186848','ad6307995d08ff8825d0193d5a1cfa61cf3dc4c6f223962ba3762a7775b5dc24'),
}


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def retrieve(name, out, alias=False):
    record, expected = DATASETS[name]
    # Public download action exposed on the four dataset pages linked from the
    # official NetFlow v2 project page. Download URLs are short-lived.
    with urlopen(f'https://api.rdm.uq.edu.au/datasets/{record}/download', timeout=30) as response:
        metadata = json.load(response)
    if not metadata.get('canDownload') or metadata.get('packagingStatus') != 0:
        raise RuntimeError(f'{name}: download permission or readiness not granted')
    parsed = urlsplit(metadata['url'])
    if parsed.scheme != 'https' or parsed.hostname != 'uq-rdm-datasets.s3.ap-southeast-2.amazonaws.com':
        raise RuntimeError(f'{name}: source destination changed; check the official record')
    file = out / Path(parsed.path).name
    if not file.exists():
        part = file.with_suffix('.zip.part')
        flags = ['--connect-to',f'{parsed.hostname}:443:uq-rdm-datasets.s3.amazonaws.com:443'] if alias else []
        # Passing the university-issued download URL in a curl config on stdin
        # keeps the expiring signature out of the command line and experiment logs.
        command = ['curl','--silent','--show-error','--fail','--proto','=https','--connect-timeout','30',
                   '--retry','2','--continue-at','-','--output',str(part),*flags,'--config','-']
        if any(c in metadata['url'] for c in '"\r\n'):
            raise ValueError('Unexpected character in download URL')
        subprocess.run(command,input=f'url = "{metadata["url"]}"\n',text=True,check=True)
        if digest(part) != expected:
            raise RuntimeError(f'Downloaded bytes differ: {part}')
        part.replace(file)
    if digest(file) != expected:
        raise RuntimeError(f'Existing archive differs: {file}')
    return dict(name=name, public_record=f'https://rdm.uq.edu.au/files/{record}',
                file=file.name,bytes=file.stat().st_size,sha256=expected)


if __name__ == '__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--dataset',action='append',choices=sorted(DATASETS))
    p.add_argument('--same-bucket-alias',action='store_true',
                   help='Resolve the same S3 bucket via the AWS global alias; preserve TLS and signed host')
    args=p.parse_args()
    args.out.mkdir(exist_ok=True,parents=True)
    for name in args.dataset or DATASETS:
        print(json.dumps(retrieve(name,args.out,args.same_bucket_alias)))
