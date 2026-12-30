"""Build the standalone, game-independent observer review package."""
from pathlib import Path
import subprocess
from zipfile import ZipFile, ZIP_DEFLATED

HERE = Path(__file__).resolve().parent
OUT = HERE.parent / 'build' / 'observer'
SOURCE = ('README.md', 'observer.h', 'observer.c', 'panorama.js', 'check.c', 'build.bat')
BINARY = ('multiwatch_observer.dll', 'multiwatch_observer.lib', 'observer_check.exe')


def main():
    subprocess.run(['cmd', '/c', str(HERE / 'build.bat'), str(OUT)], check=True)
    package = OUT.parent / 'Multiwatch-Observer-Win64.zip'
    with ZipFile(package, 'w', compression=ZIP_DEFLATED) as archive:
        for folder, files in ((HERE, SOURCE), (OUT, BINARY)):
            for name in files:
                archive.write(folder / name, name)
    print(package)


if __name__ == '__main__':
    main()
