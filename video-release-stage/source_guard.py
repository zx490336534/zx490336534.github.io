"""Allow editable archives alongside the exact batch media, without extracting them."""
from pathlib import PurePosixPath
import gzip, io, tarfile

MAX_GZIP = 12 * 1024**2
MAX_INFLATED = 48 * 1024**2
MAX_ENTRIES = 500
DISALLOWED_SUFFIXES = {'.pem', '.p12', '.pfx', '.key', '.kdb', '.kdbx', '.gguf', '.safetensors'}
DISALLOWED_NAMES = {'.env', '.npmrc', '.gitconfig', 'credentials', 'id_rsa', 'id_ed25519', '.ds_store'}

def validate_source(path):
    if path.is_symlink() or not path.is_file() or not 0 < path.stat().st_size <= MAX_GZIP:
        raise ValueError('source absent or unsafe size/type')
    count = total = 0
    names = set()
    readme = False
    with gzip.open(path, 'rb') as f:
        inflated = f.read(MAX_INFLATED + 1)
    if len(inflated) > MAX_INFLATED:
        raise ValueError('expanded archive exceeds size limit')
    with tarfile.open(fileobj=io.BytesIO(inflated), mode='r:') as tar:
        for obj in tar:
            name = obj.name
            rel = PurePosixPath(name)
            parts = rel.parts
            if (not parts or rel.is_absolute() or any(x in ('.', '..') for x in name.split('/'))
                or any(x.lower() in DISALLOWED_NAMES or x.lower().startswith('.env.') for x in parts)
                or rel.suffix.lower() in DISALLOWED_SUFFIXES or any(ord(c)<32 for c in name)
                or not (obj.isfile() or obj.isdir()) or name in names
                or obj.issparse()):
                raise ValueError('unsafe archive member')
            if name == 'README.md' and obj.isfile() and obj.size > 0:
                readme = True
            names.add(name); count += 1; total += obj.size
            if count > MAX_ENTRIES or total > MAX_INFLATED:
                raise ValueError('source size limit exceeded')
    if not readme:
        raise ValueError('rebuild instructions absent')
