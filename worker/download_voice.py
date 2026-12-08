"""Build-time only: pinned, hash-checked CC BY 4.0 voice, no runtime downloads."""
import hashlib
from pathlib import Path
import sys
from urllib.request import urlopen

REVISION = 'b9110752e0ab85cfcf6fc4606b9a08df4c5c1c25'
BASE = f'https://huggingface.co/rhasspy/piper-voices/resolve/{REVISION}/vi/vi_VN/vais1000/medium/'
NAME = 'vi_VN-vais1000-medium.onnx'
SHA256 = '0567643f67b8329a46b3f0b549befc58e1e7e21ef558677768068d23a41d8471'


def main():
    target = Path(sys.argv[1] if len(sys.argv) > 1 else '.tools/voices')
    target.mkdir(parents=True, exist_ok=True)
    for name in (NAME, NAME + '.json', 'MODEL_CARD'):
        path = target / name
        with urlopen(BASE + name, timeout=120) as response:
            data = response.read(65_000_001)
        if len(data) > 65_000_000 or (name == NAME and hashlib.sha256(data).hexdigest() != SHA256):
            raise SystemExit('Voice model checksum/size mismatch; no fallback download.')
        if name == 'MODEL_CARD' and b'https://creativecommons.org/licenses/by/4.0/' not in data:
            raise SystemExit('Voice license mismatch.')
        path.write_bytes(data)
    print('Pinned Vietnamese voice and attribution downloaded, SHA-256 verified.')


if __name__ == '__main__':
    main()
