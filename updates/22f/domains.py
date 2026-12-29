"""Manage only extra server_name entries in a root-owned include."""
from pathlib import Path
import fcntl, hashlib, http.client, ipaddress, json, os, re, signal, stat, tempfile, time

BASE = Path('/opt/echo22f-sync')
DATA = Path('/etc/echo22f-domains')
QUEUE = Path('/var/lib/echo22f-sync/domain-request')
CONF = Path('/home/xtreamcodes/iptv_xtream_codes/nginx/conf/nginx.conf')
INCLUDE = 'include /etc/echo22f-domains/names.conf;'
BINARY = CONF.parents[1]/'sbin/nginx'


def validate(host):
    if len(host)>200 or not re.fullmatch(r'(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}',host):
        raise ValueError('Alan adı geçersiz')
    return host


def write(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as t:
        temp=Path(t.name)
        try:
            t.write(data)
            t.flush()
            os.fchmod(t.fileno(),0o644)
            os.fsync(t.fileno())
            t.close()
            os.replace(temp,path)
        finally:
            temp.unlink(missing_ok=True)


def attach(text):
    if INCLUDE in text:
        return text
    start=text.index('# ECHO-IBO-DIRECT')
    pos=text.index(';',text.index('server_name ',start))+1
    return text[:pos]+'\n        '+INCLUDE+text[pos:]


def setup(text):
    DATA.mkdir(mode=0o755,exist_ok=True)
    if DATA.resolve()!=DATA or DATA.stat().st_uid or DATA.stat().st_mode & 0o022:
        raise ValueError('DNS directory permissions')
    DATA.chmod(0o755)
    if not (DATA/'names.conf').exists():
        write(DATA/'names.conf',b'')
    return attach(text)


def names(raw):
    return [validate(line.split()[1].rstrip(';')) for line in raw.decode().splitlines() if line]


def change(raw, command, fixed):
    action,host=command.split()
    validate(host)
    extra=names(raw)
    if host in fixed:
        raise ValueError('Ana kurulum kaydı korunuyor')
    if action=='add':
        if host not in extra:
            extra.append(host)
    elif action=='del':
        extra.remove(host)
    else:
        raise ValueError('Geçersiz işlem')
    if len(extra)>100:
        raise ValueError('En fazla 100 ek adres')
    return ''.join('server_name '+h+';\n' for h in extra).encode()


def reload_master():
    matches=[]
    for p in Path('/proc').glob('[0-9]*'):
        try:
            if p.stat().st_uid==0 and (p/'exe').readlink()==BINARY and (p/'cmdline').read_bytes().startswith(b'nginx: master process'):
                matches.append(int(p.name))
        except OSError:
            continue
    if len(matches)!=1:
        raise RuntimeError('Nginx ana işlemi bulunamadı')
    pid=os.pidfd_open(matches[0])
    try:
        signal.pidfd_send_signal(pid,signal.SIGHUP)
    finally:
        os.close(pid)


def check(ip,host,action):
    for _ in range(10):
        time.sleep(0.5)
        conn=http.client.HTTPConnection(ip,80,timeout=2)
        try:
            conn.request('GET','/player_api.php',headers={'Host':host})
            if conn.getresponse().status==(200 if action=='add' else 307):
                if action=='del':
                    return
                second=http.client.HTTPConnection(ip,8080,timeout=2)
                try:
                    second.request('GET','/player_api.php',headers={'Host':host+':8080'})
                    if second.getresponse().status==200:
                        return
                finally:
                    second.close()
        except (OSError,http.client.HTTPException):
            pass
        finally:
            conn.close()
    raise RuntimeError('Port kontrolü başarısız')


def apply(command):
    settings=json.loads((BASE/'dns.json').read_text())
    ip=str(ipaddress.IPv4Address(settings['ip']))
    if not ipaddress.ip_address(ip).is_global:
        raise ValueError('Ana IP geçersiz')
    if hashlib.sha256(CONF.read_bytes()).hexdigest()!=(DATA/'approved').read_text():
        raise ValueError('Nginx değişti, ana ayarları yeniden doğrulayın')
    path=DATA/'names.conf'
    raw=path.read_bytes()
    new=change(raw,command,settings['hosts'])
    action,host=command.split()
    if raw!=new:
        write(DATA/'previous.conf',raw)
        write(path,new)
        try:
            reload_master()
            check(ip,host,action)
        except BaseException:
            write(path,raw)
            reload_master()
            raise
    return host+' '+('eklendi' if action=='add' else 'kaldırıldı')


def main():
    if not QUEUE.exists() or not (DATA/'approved').is_file():
        return
    with open(DATA/'lock','a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        try:
            fd=os.open(QUEUE,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
            with os.fdopen(fd,'rb') as f:
                st=os.fstat(f.fileno())
                if not stat.S_ISREG(st.st_mode) or st.st_size>250 or st.st_nlink not in (1,2):
                    raise ValueError('Geçersiz istek')
                command=f.read(251).decode('ascii')
            result=apply(command)
        except Exception as e:
            result='Hata: '+str(e)[:140] if isinstance(e,(ValueError,RuntimeError)) else 'İşlem başarısız. Nginx durumunu kontrol edin.'
        write(DATA/'status',(time.strftime('%F %T ')+result).encode())
        QUEUE.unlink(missing_ok=True)


if __name__=='__main__':
    main()
