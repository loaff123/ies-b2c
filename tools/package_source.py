"""Deterministic allowlist archive, with exclusive destination creation."""
import argparse
import hashlib
from pathlib import Path
import zipfile

PATTERNS=('ies_b2c/*.py','tests/**/*.py','tests/**/*.json','tools/*.py','examples/*.ies','fixtures/LICENSE','fixtures/CC0-1.0.txt','.github/workflows/ci.yml','LICENSE','README.md','VALIDATION.md')

def build_archive(source_root,destination):
    root=Path(source_root).resolve()
    files=sorted({p.relative_to(root).as_posix() for pattern in PATTERNS for p in root.glob(pattern) if p.is_file()})
    for name in files:
        path=root/name
        if path.is_symlink() or not path.resolve().is_relative_to(root):raise ValueError('Refusing symlink or out-of-tree archive member')
    with open(destination,'xb') as output:
        with zipfile.ZipFile(output,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as archive:
            for name in files:
                info=zipfile.ZipInfo(name,(1980,1,1,0,0,0));info.create_system=3
                info.external_attr=0o100644<<16;info.compress_type=zipfile.ZIP_DEFLATED
                archive.writestr(info,(root/name).read_bytes(),compress_type=zipfile.ZIP_DEFLATED,compresslevel=9)
    return hashlib.sha256(Path(destination).read_bytes()).hexdigest()

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('destination',type=Path)
    args=parser.parse_args()
    print(build_archive(Path(__file__).resolve().parents[1],args.destination))
