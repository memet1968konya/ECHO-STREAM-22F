"""Reapply installed MAIN patches after panel file replacement. No remote execution."""
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import stat
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
ROOT = Path('/home/xtreamcodes/iptv_xtream_codes')
STATE = Path('/var/lib/echo22f-sync')
PANEL = runpy.run_path(str(HERE/'panel.py'))
LB = runpy.run_path(str((HERE if (HERE/"ECHO-LB.py").exists() else HERE.parents[1])/"ECHO-LB.py"))
FILES = ('admin/table_search.php', 'admin/mags.php', 'admin/header.php',
         'admin/header_sidebar.php', 'admin/echo22f_sync.php',
         'admin/servers.php', 'admin/echo_lb_progress.php', 'pytools/balancer.py',
         'wwwdir/includes/ek_yol.php', 'nginx/conf/nginx.conf', 'admin/user.php')
EXTRA = Path('/etc/echo22f-domains/names.conf')
MENU = '''<!-- ECHO-22F-SYNC -->
<?php if (!empty($rPermissions["is_admin"]) && hasPermissions("adv","servers")) { ?>
<li class="dropdown"><a class="nav-link" href="./echo22f_sync.php">System Update · 22F / DNS<?php
$echoNotice = json_decode((string)@file_get_contents('/var/lib/echo22f-sync/notice.json'),true);
$echoBase = json_decode((string)@file_get_contents('/opt/echo22f-sync/version.json'),true);
$echoActive = json_decode((string)@file_get_contents('/var/lib/echo22f-sync/active.json'),true);
$echoRef = (($echoActive['base'] ?? '') === ($echoBase['ref'] ?? '-')) ? $echoActive['ref'] : ($echoBase['ref'] ?? '');
if (!empty($echoNotice['latest']) && $echoNotice['latest'] !== $echoRef) echo ' <strong style="color:#ffca44">Yeni sürüm</strong>';
?></a></li>
<script>
document.addEventListener("DOMContentLoaded", function () {
    document.querySelectorAll("a.dropdown-toggle, a.has-arrow, .topbar-menu a, #sidebar-menu a").forEach(function (item) {
        if (item.textContent.replace(/\\s+/g," ").trim().toLowerCase() !== "domains & dns") return;
        var list = item.parentElement.querySelector(".dropdown-menu, ul");
        if (!list || list.querySelector("a[href*='echo22f_sync.php']")) return;
        var link = document.createElement("a");
        link.href = "./echo22f_sync.php#dns";
        link.className = "dropdown-item";
        link.textContent = "Yayın alan adları";
        if (list.tagName === "UL") list.appendChild(document.createElement("li")).appendChild(link);
        else list.appendChild(link);
    });
});
</script>
<?php } ?>'''


def menu(text):
    if 'echo22f_sync.php' in text:
        if 'echoNotice' not in text and '<!-- ECHO-22F-SYNC -->' in text:
            i = text.index('<!-- ECHO-22F-SYNC -->')
            end = text.index('<?php } ?>',i)+len('<?php } ?>')
            return text[:i]+MENU+text[end:]
        return text
    m = re.search(r'<ul\b[^>]*\btopnav-menu\b[^>]*>', text, re.I)
    if m:
        return text[:m.end()] + MENU + text[m.end():]
    body = re.search(r'<body\b[^>]*>',text,re.I)
    if not body:
        raise ValueError('Unknown admin header')
    return text[:body.end()]+'<ul>'+MENU+'</ul>'+text[body.end():]


def snapshot():
    data = {}
    for name in FILES:
        path = ROOT/name
        if path.resolve() != path or path.is_symlink():
            raise ValueError('Unexpected path: '+name)
        if path.exists() and (not path.is_file() or path.stat().st_size > 8000000):
            raise ValueError('Unexpected file: '+name)
        data[name] = path.read_bytes() if path.exists() else None
    data['domains'] = EXTRA.read_bytes() if EXTRA.exists() else b''
    return data


def signature(data):
    h = hashlib.sha256()
    for name, value in data.items():
        h.update(name.encode())
        h.update(hashlib.sha256(value or b'').digest())
    return h.hexdigest()


def changes(data, settings):
    new, notes = {}, []
    def transform(name, fn):
        if not data[name]:
            raise ValueError('Missing '+name)
        new[name] = fn(data[name].decode()).encode()
    transform(FILES[0], PANEL['mag'])
    transform(FILES[1], PANEL['clean_js'])
    if data['admin/user.php']:
        try:
            transform('admin/user.php', PANEL['manual_country'])
            notes.append('Ülke seçimi manuel')
        except ValueError:
            notes.append('Ülke yaması uygulanamadı: user.php sürümünü kontrol edin')
    transform(FILES[2], menu)
    if data[FILES[3]]:
        transform(FILES[3], menu)
    if data[FILES[4]] and b'ECHO-22F-SYNC' not in data[FILES[4]]:
        raise ValueError('Unrecognized update page')
    new[FILES[4]] = (HERE/'system_update.php').read_bytes()
    worker = data[FILES[7]] or b''
    if b'# ECHO-LB-V1' in worker or (b'sftp.put(KIT,' in worker and
            (ROOT.parent/'sub-kurulum.tar.gz').is_file()):
        if b'# ECHO-LB-V1' not in worker:
            transform(FILES[7], LB['patch'])
        if b'echo_lb_progress.php' not in (data[FILES[5]] or b''):
            transform(FILES[5], LB['panel'])
        if data[FILES[6]] not in (None, LB['PHP'].encode()):
            raise ValueError('Unrecognized LB progress page')
        new[FILES[6]] = LB['PHP'].encode()
        notes.append('LB etkin')
    else:
        notes.append('LB için özel balancer ve kurulum paketi gerekli')
    if settings:
        hosts = settings['hosts']
        if not hosts or any(not re.fullmatch(r'[a-z0-9][a-z0-9.-]*',h) for h in hosts):
            raise ValueError('Invalid DNS configuration')
        expected = PANEL['nginx'](data[FILES[9]].decode(), settings['ip'], hosts)
        if expected.encode() != data[FILES[9]]:
            raise ValueError('Nginx değişti. Ana makinede --echo-update çalıştırın.')
        extra = []
        if data.get('domains'):
            for line in data['domains'].decode().splitlines():
                m = re.fullmatch(r'server_name ([a-z0-9.-]+);',line)
                if not m:
                    raise ValueError('Invalid domain record')
                extra.append(m[1])
        transform(FILES[8],lambda s: PANEL['route'](s, hosts + extra))
        notes.append('DNS etkin')
    else:
        notes.append('Özel DNS tanımlı değil')
    return {k:v for k,v in new.items() if v != data[k]}, notes


def atomic(path, content, mode=0o600):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as t:
        temp = Path(t.name)
        try:
            t.write(content)
            t.flush()
            os.fchmod(t.fileno(),mode)
            os.fsync(t.fileno())
            t.close()
            os.replace(temp,path)
        finally:
            temp.unlink(missing_ok=True)


def apply(data, planned):
    if not planned:
        return
    for name, content in planned.items():
        if name.endswith('.php'):
            subprocess.run([ROOT/'php/bin/php','-n','-l'],input=content,check=True,timeout=20)
        else:
            compile(content,name,'exec')
    backup = Path(tempfile.mkdtemp(prefix='backup-',dir=STATE))
    modes = {}
    for name in planned:
        path = ROOT/name
        if data[name] is not None:
            if path.stat().st_uid != os.getuid():
                raise ValueError('File owner differs: '+name)
            modes[name] = stat.S_IMODE(path.stat().st_mode) & 0o777
            atomic(backup/path.name,data[name])
        else:
            modes[name] = 0o644
    atomic(backup/'manifest.json',json.dumps(modes).encode())
    print('Backup',backup)
    done = []
    try:
        for name in planned:
            p = ROOT/name
            if p.resolve()!=p or (p.read_bytes() if p.exists() else None)!=data[name]:
                raise RuntimeError('Concurrent update: '+name)
            atomic(p,planned[name],modes[name])
            done.append(name)
    except BaseException:
        for name in reversed(done):
            p = ROOT/name
            if data[name] is None:
                p.unlink(missing_ok=True)
            else:
                atomic(p,data[name],modes[name])
        raise


def status(msg):
    atomic(STATE/'status',(time.strftime('%Y-%m-%d %H:%M:%S ')+msg).encode())


def main(force=False):
    request = STATE/'request'
    if request.is_dir():
        request.rmdir()
        force = True
    data = snapshot()
    sig = signature(data)
    if (STATE/'domains-applied').exists() and (STATE/'domains-applied').read_bytes()!=data['domains']:
        force=True
    saved = STATE/'installed'
    candidate = STATE/'candidate'
    if not force:
        if saved.exists() and saved.read_text()==sig:
            candidate.unlink(missing_ok=True)
            return
        if not candidate.exists() or candidate.read_text()!=sig:
            atomic(candidate,sig.encode())
            return
    status('Kontrol ediliyor')
    config = HERE/'dns.json'
    if HERE.parent == STATE and HERE.name.startswith('release-'):
        config = Path('/opt/echo22f-sync/dns.json')
    planned, notes = changes(data,json.loads(config.read_text()))
    apply(data,planned)
    expected = signature({**data,**planned})
    if signature(snapshot())!=expected:
        raise RuntimeError('Files changed during verification')
    atomic(saved,expected.encode())
    atomic(STATE/'domains-applied',data['domains'])
    candidate.unlink(missing_ok=True)
    msg = f'{len(planned)} dosya güncellendi. MAG etkin. '+'. '.join(notes)
    status(msg)
    print(msg)


if __name__ == '__main__':
    with (STATE/'lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        try:
            main('--force' in sys.argv)
        except Exception as exc:
            status('Kontrol başarısız. '+str(exc)[:180])
            raise
