#!/usr/bin/env python3
"""ECHO 22F main server only. Run as root on 163.172.82.63."""
import os, re, secrets, shutil, socket, subprocess, sys, tempfile, time
from pathlib import Path
root=Path('/home/xtreamcodes/iptv_xtream_codes')
admin=root/'admin/user.php'
ng=root/'nginx/sbin/nginx'
cfg=root/'nginx/conf/nginx.conf'
php=root/'php/bin/php'
base=Path('/etc/echo-pair22')
web=Path('/var/lib/echo-pair22')
ip='163.172.82.63'
cert=base/'le/live/echo22'
timer='echo-pair22-renew'
unit=Path('/etc/systemd/system')
lib=r'''<?php
function echo22_code($row) {
    $secret = @file_get_contents('/etc/echo-pair22/key');
    if (!is_string($secret) || strlen($secret)!==32 || empty($row['id']) ||
        empty($row['username']) || !isset($row['password']) || $row['password']==='') return '';
    $id = (string)intval($row['id']);
    $msg = serialize(array($id,(string)$row['username'],(string)$row['password']));
    return $id.'-'.strtoupper(substr(hash_hmac('sha256',$msg,$secret),0,20));
}
'''
api=r'''<?php
ini_set('display_errors','0');
header('Cache-Control: no-store');
header('Content-Type: application/json');
function echo22_deny() { http_response_code(403); exit('{"error":"invalid_code"}'); }
if ($_SERVER['REQUEST_METHOD']!=='POST' || empty($_SERVER['ECHO22_TLS'])) echo22_deny();
$token = isset($_POST['code']) ? $_POST['code'] : '';
if (!is_string($token) || !preg_match('/^([1-9][0-9]{0,9})-[A-F0-9]{20}$/D',$token,$match)) echo22_deny();
$_POST=$_GET=$_REQUEST=$_COOKIE=array();
chdir('/home/xtreamcodes/iptv_xtream_codes/admin');
ob_start();
require_once '/etc/echo-pair22/code.php';
require_once '/home/xtreamcodes/iptv_xtream_codes/admin/functions.php';
ob_end_clean();
header_remove('Set-Cookie');
header('Cache-Control: no-store');
header('Content-Type: application/json');
$res=$db->query('SELECT id,username,password,enabled,admin_enabled,exp_date,is_mag,is_e2 FROM users WHERE id='.intval($match[1]).' LIMIT 1');
if (!$res) {http_response_code(503);exit('{}');}
$row=$res->fetch_assoc();
if (!$row || !$row['enabled'] || !$row['admin_enabled'] || $row['is_mag'] || $row['is_e2'] ||
   (!empty($row['exp_date']) && intval($row['exp_date'])<=time()) ||
   !hash_equals(echo22_code($row),$token)) echo22_deny();
echo json_encode(array('id'=>(string)$row['id'],'username'=>$row['username'],'password'=>$row['password']));
'''
challenge='''
        # ECHO22-ACME
        if ($uri ~ "^/[.]well-known/acme-challenge/[A-Za-z0-9_-]+$") { break; }
        location ^~ /.well-known/acme-challenge/ { root /var/lib/echo-pair22; default_type text/plain; }
'''
tls='''
        # ECHO22-HTTPS
        listen 8443 ssl;
        ssl_certificate /etc/echo-pair22/live/fullchain.pem;
        ssl_certificate_key /etc/echo-pair22/live/privkey.pem;
        ssl_protocols TLSv1.2;
        location = /echo-pair {
            if ($server_port != 8443) { return 404; }
            limit_req zone=echo22pair burst=5 nodelay;
            client_max_body_size 512;
            access_log off;
            include fastcgi_params;
            fastcgi_param SCRIPT_FILENAME /etc/echo-pair22/pair.php;
            fastcgi_param ECHO22_TLS 1;
            fastcgi_pass php;
        }
'''
def server_end(s,start):
    depth=1
    for m in re.finditer(r'''#[^\n]*|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\\.|[{}]''',s[start:]):
        if m[0]=='{':depth+=1
        if m[0]=='}':depth-=1
        if depth==0:return start+m.start()
    raise RuntimeError('Nginx server bloğu kapanmadı')

def patch(s,html):
    if 'ECHO22-' in s:raise RuntimeError('Kurulum işaretleri mevcut. Yeniden kurulum yapılmadı.')
    if 'echo22code' not in html:raise RuntimeError('Önce 1.14.29 veya üstünü yükleyin')
    panels=list(re.finditer(r'# ECHO-PANEL-PATH\s+server\s*\{\s*listen\s+'+re.escape(ip)+r':80\s*;',s))
    if len(panels)!=1:raise RuntimeError('ECHO-PANEL-PATH 80 bulunamadı')
    i=panels[0].end()
    panel=s[i:server_end(s,i)]
    backends=set(re.findall(r'(?m)^[ \t]*fastcgi_pass\s+([A-Za-z0-9_./:\[\]-]+)\s*;',panel))
    if len(backends)!=1:raise RuntimeError('Panelin fastcgi_pass hedefi tekil değil')
    backend=backends.pop()
    streams=[]
    for m in re.finditer(r'(?m)^[ \t]*server\s*\{',s):
        body=s[m.end():server_end(s,m.end())]
        if re.search(r'(?m)^\s*root\s+\S*/wwwdir/?\s*;',body) and re.search(r'(?m)(?:^|;)\s*listen\s+(?:(?:0\.0\.0\.0|'+re.escape(ip)+r'):)?8080(?:\s+[^;]*)?;',body):
            streams.append(body)
    if len(streams)!=1:raise RuntimeError('8080 wwwdir bloğu eşleşmedi')
    # Preserve the old HTTP/HTTPS listeners, their certificates and client IP handling.
    body=streams[0]
    body=re.sub(r'(?m)(?:^|(?<=;))[ \t]*(?:listen|ssl|ssl_certificate|ssl_certificate_key|ssl_protocols|ssl_trusted_certificate)\s+[^;{}]+;', '',body)
    if re.search(r'(?m)(?:^|;)\s*(?:listen|ssl_certificate|ssl_certificate_key)\s+',body):
        raise RuntimeError('Beklenmeyen SSL ayarları')
    acme=s[:i]+challenge+s[i:]
    secure=tls.split('        location =')[0].replace('listen 8443 ssl;', 'listen '+ip+':8444 ssl;').replace('# ECHO22-HTTPS','# ECHO22-ADMIN')
    public=tls.replace('listen 8443 ssl;', 'listen '+ip+':8443 ssl;').replace('fastcgi_pass php;', 'fastcgi_pass '+backend+';')
    final=s[:i]+challenge+secure+s[i:]
    # Place the additional vhost before the panel marker, outside other server blocks.
    pos=final.index('# ECHO-PANEL-PATH')
    final=final[:pos]+'server {'+public+body+'}\n    '+final[pos:]
    final,n=re.subn(r'(?m)^(\s*http\s*\{)',r'\1\n    limit_req_zone $binary_remote_addr zone=echo22pair:1m rate=10r/m;',final,count=1)
    if n!=1: raise RuntimeError('http bloğu yok')
    return acme,final
def run(*a,**kw):subprocess.run(list(map(str,a)),check=True,**kw)
def put(f,data,mode=0o644,gid=0,uid=0):
    fd,tmp=tempfile.mkstemp(dir=f.parent)
    try:
        with os.fdopen(fd,'wb') as fp:fp.write(data.encode() if isinstance(data,str) else data)
        os.chown(tmp,uid,gid);os.chmod(tmp,mode);os.replace(tmp,f)
    finally:Path(tmp).unlink(missing_ok=True)
def replace(f,data):
    st=f.stat()
    put(f,data,st.st_mode&0o777,st.st_gid,st.st_uid)
def reload_ng():
    run(ng,'-t','-c',cfg)
    run(ng,'-c',cfg,'-s','reload')
    time.sleep(2)
def deploy():
    import grp
    os.umask(0o022)
    gid=grp.getgrnam('xtreamcodes').gr_gid
    (base/'live').mkdir(exist_ok=True)
    for name in ['fullchain.pem','privkey.pem']:put(base/'live'/name,(cert/name).read_bytes(),0o640,gid)
    reload_ng()
def install():
    import grp
    os.umask(0o022)
    gid=grp.getgrnam('xtreamcodes').gr_gid
    if not any(ip in line.split('/')[0].split() for line in subprocess.check_output(['ip','-4','-o','addr'],text=True).splitlines()):raise RuntimeError('Yalnız ana sunucu 163.172.82.63')
    if any(f.is_symlink() or not f.is_file() for f in (cfg,admin,php,ng)):raise RuntimeError('22F yolları doğrulanamadı')
    old=cfg.read_bytes();orig=admin.read_bytes()
    acme,final=patch(old.decode(),orig.decode())
    for port in (8443,8444):
        with socket.socket() as sock:sock.bind((ip,port))
    if '--with-http_ssl_module' not in subprocess.getoutput(str(ng)+' -V'):raise RuntimeError('Nginx SSL modülü eksik')
    run(ng,'-t','-c',cfg)
    print('22F panel ve yayın bloğu doğrulandı.',flush=True)
    base.mkdir(exist_ok=True,mode=0o755)
    if base.is_symlink() or base.stat().st_uid or base.stat().st_mode&0o022:raise RuntimeError('Güvensiz dizin')
    if not (base/'key').exists():put(base/'key',secrets.token_bytes(32),0o640,gid)
    put(base/'code.php',lib);put(base/'pair.php',api)
    for f in ['code.php','pair.php']:run(php,'-l',base/f)
    run(php,'-l',admin)
    run('runuser','-u','xtreamcodes','--',php,'-r', '''require "/etc/echo-pair22/code.php";
    $a=array("id"=>44,"username"=>"fixture","password"=>"sample");
    $b=$a;$b["id"]=45;$c=$a;$c["password"]="changed";
    $k=echo22_code($a);
    if (!preg_match("/^44-[0-9A-F]{20}$/D",$k) || $k!==echo22_code($a) ||
        $k===echo22_code($b) || $k===echo22_code($c)) exit(2);
    echo "Sabit kod kontrolü geçti.\\n";''')
    save=Path(tempfile.mkdtemp(prefix='echo22-',dir='/var/backups'))
    print('Yedek',save,flush=True)
    for f in (cfg,admin):shutil.copy2(f,save/f.name)
    web.mkdir(mode=0o755,exist_ok=True)
    cb=base/'venv/bin/certbot'
    if not cb.exists():
        if not Path('/usr/lib/python3.12/ensurepip').exists():
            run('apt-get','update');run('apt-get','install','-y','python3-venv')
        run('python3','-m','venv',base/'venv')
        run(base/'venv/bin/pip','install','certbot>=5.4,<7')
    args=['--config-dir',base/'le','--work-dir',base/'work','--logs-dir',base/'logs']
    put(base/'install.py',Path(__file__).read_bytes(),0o700)
    try:
        if cfg.read_bytes()!=old:raise RuntimeError('Nginx ayarları değişti')
        replace(cfg,acme);reload_ng()
        token=secrets.token_hex(16)
        probe_file=web/'.well-known/acme-challenge'/token
        probe_file.parent.mkdir(parents=True,exist_ok=True)
        put(probe_file,token)
        try:
            if subprocess.check_output(['curl','-q','--noproxy','*','-fsS','--max-time','8','http://'+ip+'/.well-known/acme-challenge/'+token],text=True)!=token:
                raise RuntimeError('80 doğrulama adresi yanıtı farklı')
        finally:probe_file.unlink(missing_ok=True)
        run(cb,'certonly',*args,'--non-interactive','--agree-tos','--register-unsafely-without-email','--cert-name','echo22','--preferred-profile','shortlived','--webroot','-w',web,'--ip-address',ip)
        if cfg.read_bytes()!=acme.encode():raise RuntimeError('Nginx yapılandırması değişti')
        replace(cfg,final);deploy()
        route=subprocess.check_output(['curl','-q','--noproxy','*','-sS','--max-time','10','-o','/dev/null','-w','%{http_code}','https://'+ip+':8444/'],text=True)
        if route!='200':raise RuntimeError('8444 panel TLS testi başarısız '+route)
        probe=subprocess.check_output(['curl','-q','--noproxy','*','--max-time','12','-sS','-w','%{http_code}','-d','code=9999999999-00000000000000000000','https://'+ip+':8443/echo-pair'],text=True)
        if probe.strip()!='{"error":"invalid_code"}403':raise RuntimeError('HTTPS/API kontrolü başarısız, HTTP '+probe[-3:])
        if admin.read_bytes()!=orig:raise RuntimeError('user.php kurulum sırasında değişti')
        put(unit/(timer+'.service'),'[Service]\nType=oneshot\nExecStart='+str(cb)+' renew '+' '.join(map(str,args))+' --deploy-hook "/usr/bin/python3 /etc/echo-pair22/install.py deploy"\n')
        put(unit/(timer+'.timer'),'[Timer]\nOnCalendar=*-*-* 00,06,12,18:15:00\nRandomizedDelaySec=300\nPersistent=true\n[Install]\nWantedBy=timers.target\n')
        run('systemctl','daemon-reload');run('systemctl','enable','--now',timer+'.timer')

    except BaseException:
        if cfg.read_bytes() in (acme.encode(),final.encode()):replace(cfg,old);reload_ng()
        raise
    print('HTTPS hazır. Panelin aynı yönetim yolunu https://163.172.82.63:8444 üzerinden açın.')
if __name__=='__main__':
    if os.getuid()!=0:sys.exit('root gerekli')
    if sys.argv[1:]==['deploy']:deploy()
    elif len(sys.argv)==1:
        try:install()
        except (RuntimeError,subprocess.CalledProcessError,OSError) as exc:
            print('DURDU:',exc,file=sys.stderr)
            sys.exit(1)
    else:sys.exit('Geçersiz komut')
