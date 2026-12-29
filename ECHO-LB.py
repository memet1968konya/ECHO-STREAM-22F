#!/usr/bin/env python3
RUNTIME = '# ECHO-LB-V1\nimport concurrent.futures as futures\nimport time, json, os\nimport contextlib\nimport tempfile\nimport uuid\nfrom pathlib import Path\n\ndef dispatch(directory, process, workers=3, interval=2):\n    # The caller retains the original exclusive lock until all threads finish.\n    seen, active = set(), {}\n    with futures.ThreadPoolExecutor(max_workers=workers) as pool:\n        while True:\n            for p in sorted(Path(directory).glob(\'*.json\')):\n                if len(active) >= workers:\n                    break\n                if p in seen or not p.stem.isdecimal() or p.is_symlink() or not p.is_file():\n                    continue\n                try:\n                    job = json.loads(p.read_bytes())\n                    host = str(job[\'host\']).strip().lower()\n                    if not host or str(job.get(\'id\',p.stem)) != p.stem:\n                        raise ValueError()\n                except (OSError,ValueError,TypeError,KeyError):\n                    note(p.name, \'invalid job, skipped\')\n                    seen.add(p)\n                    continue\n                if host in active.values():\n                    continue\n                seen.add(p)\n                active[pool.submit(process,p.name)] = host\n            if not active:\n                return\n            done, _ = futures.wait(active,timeout=interval,return_when=futures.FIRST_COMPLETED)\n            for future in done:\n                del active[future]\n                try:\n                    future.result()\n                except Exception as exc:\n                    note(\'LB worker\',type(exc).__name__)\n\ndef progress(path, value):\n    p = Path(path).with_suffix(\'.progress\')\n    if not p.stem.isdecimal():\n        raise ValueError(\'invalid server id\')\n    if value is None:\n        p.unlink(missing_ok=True)\n        return\n    with tempfile.NamedTemporaryFile(mode=\'w\', dir=p.parent, delete=False) as t:\n        t.write(str(int(value)))\n    try:\n        os.replace(t.name, p)\n    finally:\n        Path(t.name).unlink(missing_ok=True)\n\ndef upload(sftp, local, remote, path, idle=90):\n    """Publish only a complete file. Progress is SFTP write progress."""\n    channel = sftp.get_channel()\n    previous = channel.gettimeout()\n    channel.settimeout(idle)\n    tmp = remote + \'.\' + uuid.uuid4().hex + \'.part\'\n    last = -1\n    tick = 0\n    def report(sent, total):\n        nonlocal last, tick\n        pct = min(99, sent * 100 // max(total, 1))\n        if pct != last or time.monotonic() - tick > 30:\n            tick = time.monotonic()\n            progress(path, pct)\n            last = pct\n    try:\n        report(0, 1)\n        sftp.put(str(local), tmp, callback=report, confirm=True)\n        sftp.posix_rename(tmp, remote)\n        progress(path, 100)\n    except Exception:\n        with contextlib.suppress(Exception):\n            channel.settimeout(5)\n            sftp.remove(tmp)\n        progress(path, None)\n        raise\n    finally:\n        channel.settimeout(previous)\n\n@contextlib.contextmanager\ndef connection_kit(source):\n    """For confirmed BAGLA-only paths that do not unpack sub.tar.gz."""\n    import tarfile\n    with tempfile.TemporaryDirectory() as d:\n        target = Path(d) / \'connect.tar.gz\'\n        skipped = 0\n        with tarfile.open(source, \'r:gz\') as src, tarfile.open(target, \'w:gz\') as dst:\n            for entry in src:\n                name = Path(entry.name)\n                if name.is_absolute() or \'..\' in name.parts:\n                    raise ValueError(\'unsafe package path\')\n                if name == Path(\'sub.tar.gz\') and entry.isfile():\n                    skipped += 1\n                    continue\n                if entry.isdir():\n                    dst.addfile(entry)\n                elif entry.isfile():\n                    with src.extractfile(entry) as stream:\n                        dst.addfile(entry, stream)\n                else:\n                    raise ValueError(\'unsupported package member\')\n        if skipped != 1 or target.stat().st_size >= Path(source).stat().st_size:\n            raise ValueError(\'unexpected package layout\')\n        yield target\n\ndef echo_send(c, way, path):\n    short = way == \'BAGLA\'\n    remote = \'/root/echo-bagla.tar.gz\' if short else \'/root/sub-kurulum.tar.gz\'\n    context = connection_kit(KIT) if short else contextlib.nullcontext(KIT)\n    with context as source:\n        note(\'LB\', Path(path).stem, way, os.path.getsize(source), \'bytes\')\n        with contextlib.closing(c.open_sftp()) as sftp:\n            upload(sftp, source, remote, path)\n    return remote\n\ndef echo_detect(c, job):\n    code, text = run(c, \'if [ -e \'+BASE+\'config ]; then echo EXISTING; elif [ -d \'+BASE+\' ]; then echo PARTIAL; else echo NEW; fi\')\n    state = text.strip().splitlines()[-1:] \n    if code or not state or state[0] not in (\'EXISTING\',\'PARTIAL\',\'NEW\'):\n        raise Refused(\'Cannot determine LB state\')\n    if job.get(\'repair\') and state[0] != \'NEW\':\n        return \'ONAR\'\n    if state[0] == \'PARTIAL\':\n        raise Refused(\'Existing directory without config. Check before Repair.\')\n    return \'BAGLA\' if state[0] == \'EXISTING\' else \'LB\'\n'
PHP = "<?php\nrequire_once __DIR__ . '/session.php';\nrequire_once __DIR__ . '/functions.php';\nif (empty($rPermissions['is_admin']) || !hasPermissions('adv', 'servers')) {\n    http_response_code(403);\n    exit;\n}\nsession_write_close();\nheader('Content-Type: application/json');\nheader('Cache-Control: no-store');\n$result = array();\nforeach (glob(dirname(__DIR__) . '/adtools/balancer/*.progress') ?: array() as $path) {\n    $id = basename($path, '.progress');\n    if (!ctype_digit($id) || is_link($path) || !is_file($path) ||\n        !is_file(dirname($path) . '/' . $id . '.json') || time() - @filemtime($path) > 180) continue;\n    $value = @file_get_contents($path, false, null, 0, 4);\n    if ($value !== false && ctype_digit($value) && (int)$value <= 100) $result[$id] = (int)$value;\n}\necho json_encode((object)$result);\n"
JS = '(() => {\n  async function poll() {\n    try {\n      if (document.hidden) return;\n      const r = await fetch(\'./echo_lb_progress.php\', {cache:\'no-store\', credentials:\'same-origin\'});\n      if (!r.ok) return;\n      const data = await r.json();\n      document.querySelectorAll(\'#datatable tbody tr, tr[id^="server-"]\').forEach(row => {\n        if (!row.cells.length) return;\n        const id = (row.id || "").match(/^server-(\\d+)$/)?.[1] || row.cells[0].textContent.trim();\n        if (!/^\\d+$/.test(id)) return;\n        const cell = row.cells[2];\n        if (!cell) return;\n        const old = cell.querySelector(\'.echo-lb-pct\');\n        const pct = data[id];\n        if (!Number.isInteger(pct) || pct < 0 || pct > 100) {\n          if (old) old.remove();\n          return;\n        }\n        const label = old || document.createElement(\'div\');\n        label.className = \'echo-lb-pct\';\n        label.textContent = pct === 100 ? \'Aktarım tamamlandı. Sonuç bekleniyor.\' : \'Aktarım %\' + pct;\n        if (!old) cell.appendChild(label);\n      });\n    } catch (_) {\n      // Preserve the panel\'s own status if the session has expired.\n    } finally { setTimeout(poll, 5000); }\n  }\n  poll();\n})();\n'
from pathlib import Path
import textwrap
def one(s, fragment):
    if s.count(fragment)!=1:
        raise ValueError('Beklenmeyen sürüm: '+fragment[:40])
    return s.index(fragment)

def patch(s):
    if '# ECHO-LB-V1' in s:
        raise ValueError('Güncelleme zaten kurulu')
    one(s,'    sftp.put(KIT, "/root/sub-kurulum.tar.gz")')
    one(s,'    way = "ONAR" if job.get("repair") and old else "BAGLA" if exists else "LB"')
    a=one(s,'    sftp = c.open_sftp()')
    b=s.index('    db = decrypt()',a)
    d=s.index('    exists = ',b)
    e=s.index('    code, text = run(c, unpack',d)
    f=s.index('    c.close()',e)
    g=s.index('    if code:',f)
    body=('    way = echo_detect(c, job)\n    remote = echo_send(c, way, path)\n'
          +s[b:d]+'    unpack = unpack.replace("/root/sub-kurulum.tar.gz", remote)\n'+s[e:f])
    if 'tar xzf /root/sub-kurulum.tar.gz' not in body or 'json.dumps(info)' not in body:
        raise ValueError('Kurulum komutu farklı')
    s=s[:a]+'    try:\n'+textwrap.indent(body,'    ')+'    finally:\n        c.close()\n        with contextlib.suppress(OSError):\n            progress(path,None)\n'+s[g:]
    a=one(s,'    for name in sorted(os.listdir(JOBS)):')
    b=s.index('        path = JOBS + name',a)
    e=one(s,'if __name__ == "__main__":')
    tail=textwrap.indent(textwrap.dedent(s[b:e]),'    ').replace('            continue\n','            return\n')
    if 'give_up(path, job' not in tail or 'install(job, path)' not in tail:
        raise ValueError('Kuyruk sürümü farklı')
    s=s[:a]+'    dispatch(JOBS, echo_one)\n\ndef echo_one(name):\n'+tail+'\n'+RUNTIME+'\n'+s[e:]
    compile(s,'balancer.py','exec')
    return s

def panel(s):
    if 'echo_lb_progress.php' in s or 'datatable' not in s or 'servers' not in s:
        raise ValueError('Panel sürümü farklı veya zaten güncel')
    pos=s.lower().rfind('</body>')
    if pos<0:
        pos=s.rfind('</script>')
        if pos<0: raise ValueError('Panel HTML bulunamadı')
        pos+=9
    return s[:pos]+'\n<script>\n'+JS+'\n</script>\n'+s[pos:]
import os, sys, tempfile, hashlib, json, stat, fcntl, shutil, subprocess, pwd
from datetime import datetime
ROOT=Path('/home/xtreamcodes/iptv_xtream_codes')
BACKUP=Path('/root/echo-lb-v1-backup')
TARGETS=['admin/echo_lb_progress.php','admin/servers.php','pytools/balancer.py']
def digest(b): return hashlib.sha256(b).hexdigest() if b is not None else None
def read(p):
    if p.is_symlink() or p.resolve()!=p.absolute():
        raise ValueError('Beklenmeyen bağlantı: '+str(p))
    return p.read_bytes() if p.exists() else None
def write(p,b,meta):
    if b is None:
        p.unlink(missing_ok=True)
        return
    with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as t:
        temp=Path(t.name)
        try:
            t.write(b)
            t.flush()
            os.fchown(t.fileno(),meta[0],meta[1])
            os.fchmod(t.fileno(),meta[2])
            os.fsync(t.fileno())
            t.close()
            os.replace(temp,p)
        finally:
            temp.unlink(missing_ok=True)
def lint(data):
    php=str(ROOT/"php/bin/php") if (ROOT/"php/bin/php").is_file() else (shutil.which("php") or "")
    for name in TARGETS[:2]:
        if not Path(php).is_file():
            raise ValueError('PHP bulunamadı')
        subprocess.run([php,'-n','-l'],input=data[name],check=True,
                       user='xtreamcodes',group=pwd.getpwnam('xtreamcodes').pw_gid,
                       extra_groups=[],cwd='/',env={'PATH':'/usr/bin:/bin'})
def apply(undo=False,check=False):
    old={n:read(ROOT/n) for n in TARGETS}
    if undo:
        manifest=json.loads((BACKUP/'manifest.json').read_text())
        data={}
        for n in TARGETS:
            entry=manifest[n]
            data[n]=read(BACKUP/Path(n).name)
            if digest(data[n])!=entry['old'] or digest(old[n]) not in (entry['new'],entry['old']):
                raise ValueError('Dosya değişmiş: '+n)
        meta={n:manifest[n]['meta'] for n in TARGETS}
    else:
        if BACKUP.exists() or old[TARGETS[0]] is not None:
            raise ValueError('Mevcut yedek veya kurulum var. Üzerine yazılmadı.')
        data={TARGETS[0]:PHP.encode(),TARGETS[1]:panel(old[TARGETS[1]].decode()).encode(),
              TARGETS[2]:patch(old[TARGETS[2]].decode()).encode()}
        meta={}
        for n in TARGETS:
            st=(ROOT/(n if old[n] is not None else TARGETS[1])).stat()
            meta[n]=[st.st_uid,st.st_gid,stat.S_IMODE(st.st_mode)]
        lint(data)
        import tarfile
        kit=ROOT.parent/'sub-kurulum.tar.gz'
        with tarfile.open(kit,'r:gz') as archive:
            script=archive.extractfile('./kur.sh').read()
            segment=script.split(b'if [ "$MODE" = BAGLA ]; then',1)[1].split(b'if [ "$MODE" = ONAR ]; then',1)[0]
            if b'sub.tar.gz' in segment or b'yama/config.py' not in segment:
                raise ValueError('BAGLA sürümü değişmiş')
        ctx={}
        exec('import os,json,time\n'+RUNTIME,ctx)
        with ctx['connection_kit'](kit) as small:
            print('BAGLA:',small.stat().st_size,'bayt | LB/ONAR:',kit.stat().st_size,'bayt')
        if check: return
        BACKUP.mkdir(mode=0o700)
        for n,b in old.items():
            if b is not None: (BACKUP/Path(n).name).write_bytes(b)
        (BACKUP/'manifest.json').write_text(json.dumps({n:dict(old=digest(old[n]),new=digest(data[n]),meta=meta[n]) for n in TARGETS}))
    changed=[]
    try:
        for n in (TARGETS[::-1] if undo else TARGETS):
            if read(ROOT/n)!=old[n]: raise ValueError('Dosya değişti: '+n)
            write(ROOT/n,data[n],meta[n])
            changed.append(n)
            if read(ROOT/n)!=data[n]: raise ValueError('Kontrol hatası: '+n)
    except BaseException:
        for n in reversed(changed): write(ROOT/n,old[n],meta[n])
        raise
    if undo: BACKUP.rename(str(BACKUP)+datetime.now().strftime('-%Y%m%d%H%M%S'))
    print('GERİ ALINDI' if undo else 'KURULDU. Sonraki balancer çalışmasında etkin. Yedek: '+str(BACKUP))
if __name__=='__main__':
    if os.geteuid()!=0 or sys.argv[1:] not in ([],['--check'],['--undo']):
        sys.exit('root: python3 -I ECHO-LB.py [--check | --undo]')
    os.umask(0o077)
    with open('/root/.echo-lb-update.lock','a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        apply('--undo' in sys.argv,'--check' in sys.argv)
