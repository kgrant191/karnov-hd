"""Rebuild the Level 4 pack from the recorded layouts and editable art."""
import argparse
import hashlib
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / 'level4'
BASE_COMMIT = 'ecf2ecff2fecedc9124df410447c2251eee56b51'
ROM_SHA1 = 'ce5da31ff7e5783d4e64b8ca015602778c22c49b'

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('rom', type=Path)
    parser.add_argument('--base-zip', type=Path, help='Use the v0.3.2 review pack in a shallow checkout')
    parser.add_argument('--output', type=Path, default=ROOT / 'pack')
    args = parser.parse_args()
    rom = args.rom.resolve()
    if hashlib.sha1(rom.read_bytes()).hexdigest() != ROM_SHA1:
        parser.error('This build requires the Karnov (USA) revision used in the recordings.')
    with tempfile.TemporaryDirectory(prefix='karnov-level4-') as td:
        temp = Path(td)
        work = temp / 'work'
        work.mkdir()
        base = work / 'base'
        base.mkdir()
        if args.base_zip:
            with ZipFile(args.base_zip) as archive:
                for name in archive.namelist():
                    if Path(name).name == name:
                        (base / name).write_bytes(archive.read(name))
        else:
            archive = temp / 'base.zip'
            subprocess.run(['git','-C',str(ROOT),'archive','--format=zip','-o',str(archive),BASE_COMMIT,'pack'],check=True)
            with ZipFile(archive) as source:
                for name in source.namelist():
                    if not name.endswith('/'):
                        (base / Path(name).name).write_bytes(source.read(name))
        if 'v0.3.2' not in (base / 'README.txt').read_text().splitlines()[0]:
            parser.error('The base pack must be v0.3.2.')
        (work / 'project').symlink_to(ROOT, target_is_directory=True)
        romdir = work / 'rom'
        romdir.mkdir()
        (romdir / 'Karnov (USA).nes').symlink_to(rom)
        for file in [*SOURCE.glob('*.json'), *(SOURCE / 'art').glob('*.png')]:
            (work / file.name).symlink_to(file)
        subprocess.run([sys.executable,str(SOURCE / 'build4.py')],cwd=temp,check=True)
        shutil.copy2(SOURCE / 'pack-readme.txt',work / 'review' / 'README.txt')
        shutil.copytree(work / 'review',args.output.resolve(),dirs_exist_ok=True)
        # These generated overlay files belonged to v0.4.0. Direct NES tiles
        # replace their function in v0.4.1, including after an in-place rebuild.
        for page in range(10):
            (args.output / f'alpine-{page}.png').unlink(missing_ok=True)


if __name__ == '__main__':
    main()
