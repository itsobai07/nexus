"""Restore just the official Windows x64 whisper.cpp runtime from an existing ZIP."""
from pathlib import Path
import hashlib
import sys
import zipfile

EXPECTED = 'ecca07b277d943e9b9f4712856a144b857271a6b333104e511e1988e80db582b'


def restore(archive, folder):
    with archive.open('rb') as src:
        if hashlib.sha256(src.read()).hexdigest() != EXPECTED:
            raise ValueError('Wrong archive. Expected official whisper-bin-x64.zip from build b5907.')
        src.seek(0)
        with zipfile.ZipFile(src) as z:
            files = {Path(name).name: z.read(name) for name in z.namelist()
                     if name in ('Release/whisper-cli.exe', 'Release/whisper.dll')
                     or (name.startswith('Release/ggml') and name.endswith('.dll'))}
    folder.mkdir(exist_ok=True)
    for name, data in files.items():
        target = folder / name
        if target.exists() and target.read_bytes() != data:
            raise ValueError('Keeping existing file. Resolve the conflict in tools before retrying.')
    for name, data in files.items():
        if not (folder / name).exists():
            with (folder / name).open('xb') as dst:
                dst.write(data)
    print('Verified whisper.cpp 1.9.6 x64.', len(files), 'runtime files in tools.')


if __name__ == '__main__':
    archive = Path(sys.argv[1]) if len(sys.argv)>1 else Path.home() / 'Downloads/whisper-bin-x64.zip'
    try:
        restore(archive, Path(__file__).resolve().parent/'tools')
    except (OSError, ValueError, zipfile.BadZipFile) as exc:
        raise SystemExit(str(exc)) from None
