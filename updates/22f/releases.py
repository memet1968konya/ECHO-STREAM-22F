"""Check release metadata unattended. Download code only after an exact admin request."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import time
import urllib.request

BASE = Path('/opt/echo22f-sync')
STATE = Path('/var/lib/echo22f-sync')
RAW = 'https://raw.githubusercontent.com/memet1968konya/ECHO-STREAM-22F/'
FILES = ('ECHO-LB.py', 'updates/22f/panel.py', 'updates/22f/sync.py',
         'updates/22f/system_update.php', 'updates/22f/guide.py')


def write(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        f.write(json.dumps(data, ensure_ascii=False).encode())
    os.replace(f.name, path)


def read(path):
    return json.loads(path.read_bytes()) if path.exists() else {}


def fetch(path):
    with urllib.request.urlopen(RAW + path, timeout=15) as response:
        body = response.read(2000001)
    if not body or len(body)>2000000:
        raise ValueError('Bad download')
    return body


def manifest(body):
    # Parse only the two literal metadata fields. Never run the remote installer.
    text = body.decode('utf-8')
    match = re.search(r'^ECHO_FILES = (\{[^}]+\})\s+ECHO_REF = "([a-f0-9]{40})"$', text, re.M)
    if not match:
        raise ValueError('Unknown format')
    hashes = json.loads(match[1])
    if not set(FILES).issubset(hashes) or not all(re.fullmatch('[a-f0-9]{64}', h) for h in hashes.values()):
        raise ValueError('Incomplete release')
    return dict(ref=match[2], hashes=hashes)


def current():
    base = read(BASE/'version.json')
    active = read(STATE/'active.json')
    if active and active.get('base') == base['ref']:
        return active
    return base


def compatible(release, base):
    return {k:v for k,v in release['hashes'].items() if k not in FILES} == {
        k:v for k,v in base['hashes'].items() if k not in FILES}


def checked(data, expected):
    if hashlib.sha256(data).hexdigest()!=expected:
        raise ValueError('Checksum mismatch')
    return data


def poll():
    (STATE/'check-request').unlink(missing_ok=True)
    request = STATE/'install-request'
    wanted = None
    busy = STATE/'downloading'
    if request.exists():
        write(busy,int(time.time()))
        wanted = request.read_text().strip()
        request.unlink()
    notice = STATE/'notice.json'
    try:
        version = current()
        release = manifest(fetch('main/install.py'))
        allowed = compatible(release, version)
        info = dict(latest=release['ref'], checked=int(time.time()), allowed=allowed)
        write(notice,info)
        if wanted is None:
            return
        if not allowed or wanted != release['ref'] or wanted == version['ref']:
            write(STATE/'result.json', 'Sürüm değişti veya sistem kurulumu gerekli. Sayfayı yenileyin.')
            return
        write(STATE/'result.json', 'Onaylanan paket indiriliyor.')
        stage = Path(tempfile.mkdtemp(prefix='release-',dir=STATE))
        for name in FILES:
            data = checked(fetch(wanted+'/'+name), release['hashes'][name])
            (stage/Path(name).name).write_bytes(data)
        release.update(base=read(BASE/'version.json')['ref'], previous=version['ref'], folder=stage.name)
        write(STATE/'ready.json',release)
    except Exception:
        write(notice, dict(error=True, checked=int(time.time())))
        if wanted is not None:
            write(STATE/'result.json', 'İndirme veya doğrulama başarısız. Kurulum yapılmadı.')
        raise
    finally:
        busy.unlink(missing_ok=True)


def folder(version):
    if 'folder' not in version:
        return BASE
    if not re.fullmatch('release-[a-zA-Z0-9_-]+', version['folder']):
        raise ValueError('Invalid staging path')
    path = STATE/version['folder']
    for name in FILES:
        checked((path/Path(name).name).read_bytes(),version['hashes'][name])
    return path


def run(version, args):
    script = folder(version)/args[0]
    subprocess.run(['/usr/bin/python3','-I','-u',str(script),*args[1:]],check=True)


def launch(args):
    old = current()
    pending = STATE/'ready.json'
    if args[0]!='sync.py' or not pending.exists():
        return run(old,args)
    try:
        release = read(pending)
        if release['base']!=read(BASE/'version.json')['ref'] or release['previous']!=old['ref']:
            raise ValueError('Stale request')
        run(release,['sync.py','--force'])
        release['installed'] = int(time.time())
        write(STATE/'active.json',release)
    except Exception:
        write(STATE/'result.json','Kurulum başarısız. Önceki sürüm yeniden uygulanıyor.')
        run(old,['sync.py','--force'])
        raise
    else:
        write(STATE/'result.json','Güncelleme kuruldu.')
    finally:
        pending.unlink(missing_ok=True)


if __name__ == '__main__':
    if os.getuid()==0:
        sys.exit('Run as xtreamcodes only')
    if sys.argv[1:] == ['check']:
        poll()
    elif sys.argv[1:2] in (['sync.py'],['guide.py']):
        launch(sys.argv[1:])
    else:
        sys.exit(2)
