#!/usr/bin/env python3
"""Install an additive ECHO report module, never reinstall the 22F core."""
import argparse, datetime, hashlib, os, re, shutil, stat, subprocess, sys, tempfile
from pathlib import Path

HERE=Path(__file__).resolve().parent
MARK='ECHO_22F_REPORTS_V1'
REQUIRED={
 'users': {'id','member_id','username','exp_date','admin_enabled','enabled','is_trial','created_at'},
 'reg_users': {'id','username','member_group_id','credits','owner_id','last_login'},
 'member_groups': {'group_id','group_name'},
 'reg_userlog': {'id','owner','username','password','date','type'},
 'credits_log': {'id','admin_id','target_id','amount','reason','date'},
 'login_logs': {'id','user_id','login_ip','date'}
}
def replace_once(s,anchor,payload,name):
    if s.count(anchor)!=1:
        raise ValueError(f'{name}: beklenen 22F kodu tekil bulunamadi')
    return s.replace(anchor,payload,1)

def patch_files(admin):
    files={}
    for name in ('dashboard.php','header.php','header_sidebar.php','user.php'):
        p=admin/name
        if not p.is_file() or p.is_symlink(): raise ValueError(f'Gecersiz dosya: {p}')
        s=p.read_text(encoding='utf-8')
        if MARK in s:
            # existing marker can only be reused if the expected reference is present
            expected={'dashboard.php':'echo_dashboard_report.php','header.php':'echo_reports.php',
                      'header_sidebar.php':'echo_reports.php','user.php':'echo_r_admin_extend'}[name]
            if expected not in s: raise ValueError(f'Eksik onceki guncelleme: {name}')
            files[name]=s
            continue
        if name=='dashboard.php':
            # First content boundary, after both layout branches.
            patterns=list(re.finditer(r'(<div class="(?:wrapper|content-page)[^"]*"[^>]*>\s*<div class="container-fluid">\s*<\?php\s*}\s*\?>)',s))
            if len(patterns)!=1:
                raise ValueError('dashboard.php: 22F icerik konumu farkli')
            ix=patterns[0].end()
            s=s[:ix]+'\n<?php /* '+MARK+' */ include __DIR__."/echo_dashboard_report.php"; ?>\n'+s[ix:]
        elif name.startswith('header'):
            # Preserve the existing nav styling. Add a link only to the full admin.
            pattern=re.compile(r'(<li>\s*<a\s+href="\./credit_logs\.php"[^>]*>[^\n]*?</a>\s*</li>)')
            matches=list(pattern.finditer(s))
            if len(matches)!=1: raise ValueError(f'{name}: kredi menu konumu farkli')
            ix=matches[0].end()
            s=s[:ix]+'''
<?php /* ECHO_22F_REPORTS_V1 */ if (!empty($rPermissions["is_admin"]) && (int)($rUserInfo["id"] ?? 0) === 1) {
  require_once __DIR__."/echo_report_lib.php";
  $echo_r_lang=echo_r_language($rUserInfo,$rAdminSettings); ?>
<li><a href="./echo_reports.php"><?=echo_r_h(echo_r_tr("title"))?></a></li>
<?php } ?>
'''+s[ix:]
        else:
            # Capture old record during admin edit, before expiry is overwritten.
            old='$rArray = getUser($_POST["edit"]);'
            s=replace_once(s,old,old+'\n        /* '+MARK+' */ $echoRenewOld = $rArray;',name)
            # Original 22F uses REPLACE, not UPDATE. Log only on confirmed DB success.
            query='$rQuery = "REPLACE INTO `users`(".$rCols.") VALUES(".$rValues.");";'
            anchor=query+'\n        if ($db->query($rQuery)) {'
            addition='''
            if (isset($echoRenewOld) && isset($_POST["edit"])) {
                require_once __DIR__."/echo_report_lib.php";
                echo_r_admin_extend($db,$echoRenewOld,$rArray,(int)$_POST["edit"],$rUserInfo);
            }'''
            s=replace_once(s,anchor,anchor+addition,name)
        files[name]=s
    for p in (HERE/'admin').glob('*.php'):
        target=admin/p.name
        if target.is_symlink(): raise ValueError(f'Sembolik baglanti: {target}')
        if target.exists() and not target.is_file(): raise ValueError(f'Gecersiz hedef: {target}')
        files[p.name]=p.read_text(encoding='utf-8')
    return files

def db_check(args):
    tool=shutil.which('mysql') or shutil.which('mariadb')
    if not tool: raise ValueError('mysql/mariadb istemcisi bulunamadi')
    if not re.fullmatch(r'[A-Za-z0-9_]+',args.db): raise ValueError('Gecersiz veritabani adi')
    sql=("SELECT TABLE_NAME,COLUMN_NAME FROM information_schema.COLUMNS "
         f"WHERE TABLE_SCHEMA='{args.db}'")
    cmd=[tool]
    if args.login_path:
        if not re.fullmatch(r'[A-Za-z0-9_-]+',args.login_path): raise ValueError('Gecersiz login-path')
        cmd+=['--login-path='+args.login_path]
    cmd+=['--batch','--skip-column-names','-e',sql]
    p=subprocess.run(cmd,capture_output=True,text=True,timeout=25)
    if p.returncode: raise ValueError('DB baglantisi kurulamadi. Root/MySQL socket veya --login-path kullanin; sifreyi sohbete girmeyin.')
    found={}
    for line in p.stdout.splitlines():
        bits=line.split('\t')
        if len(bits)==2: found.setdefault(bits[0],set()).add(bits[1])
    missing=[f'{t}.{c}' for t,cols in REQUIRED.items() for c in sorted(cols-found.get(t,set()))]
    if missing: raise ValueError('DB semasi farkli, eksik: '+', '.join(missing))

def php_bin(args,admin):
    candidates=[args.php, str(admin.parent/'php/bin/php'), shutil.which('php')]
    for item in candidates:
        if item and Path(item).is_file() and os.access(item,os.X_OK): return item
    raise ValueError('PHP CLI bulunamadi, --php /tam/yol/php belirtin')

def lint(files,php):
    with tempfile.TemporaryDirectory(prefix='echo22f-report-check-') as d:
        for name,content in files.items():
            dest=Path(d)/name;dest.write_text(content,encoding='utf-8')
            p=subprocess.run([php,'-l',str(dest)],capture_output=True,text=True)
            if p.returncode: raise ValueError(f'PHP lint basarisiz: {name}: {p.stdout} {p.stderr}')
            print('PHP OK:',name)

def atomic_write(target,data,mode,uid,gid):
    fd,tmp=tempfile.mkstemp(prefix='.echo22f-',dir=target.parent)
    try:
        with os.fdopen(fd,'wb') as f: f.write(data); f.flush(); os.fsync(f.fileno())
        os.chmod(tmp,mode);os.chown(tmp,uid,gid)
        os.replace(tmp,target)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def apply(admin,files):
    if os.geteuid()!=0: raise ValueError('--apply root gerektirir')
    root=Path('/root/echo-22f-report-backups')
    root.mkdir(exist_ok=True,mode=0o700);root.chmod(0o700)
    backup=Path(tempfile.mkdtemp(prefix=datetime.datetime.now().strftime('%Y%m%d-%H%M%S-'),dir=root))
    before={}; admin_stat=(admin/'dashboard.php').stat()
    for name in files:
        p=admin/name
        if p.exists():
            info=p.stat();before[name]=(p.read_bytes(),stat.S_IMODE(info.st_mode),info.st_uid,info.st_gid)
            shutil.copy2(p,backup/name)
            os.chown(backup/name,info.st_uid,info.st_gid)
        else: before[name]=None
    import json
    manifest={'admin':str(admin),'files':{n:(None if v is None else list(v[1:])) for n,v in before.items()}, 'installed_sha256':{n:hashlib.sha256(v.encode('utf-8')).hexdigest() for n,v in files.items()}}
    (backup/'manifest.json').write_text(json.dumps(manifest),encoding='utf-8')
    done=[]
    try:
        for name in sorted(files,key=lambda n: not n.startswith('echo_')):
            content=files[name];old=before[name]; meta=old[1:] if old else (0o644,admin_stat.st_uid,admin_stat.st_gid)
            atomic_write(admin/name,content.encode('utf-8'),*meta);done.append(name)
    except BaseException:
        for name in reversed(done):
            old=before[name]
            if old is None: (admin/name).unlink(missing_ok=True)
            else: atomic_write(admin/name,old[0],*old[1:])
        raise
    print('GUNCELLEME TAMAMLANDI. Yedek:',backup)
    print('Geri almak icin: python3',Path(__file__).resolve(),'--rollback',backup)

def rollback(backup):
    if os.geteuid()!=0: raise ValueError('--rollback root gerektirir')
    import json
    root=Path('/root/echo-22f-report-backups').resolve()
    backup=Path(backup).resolve()
    if backup.parent!=root: raise ValueError('Yedek dizini gecersiz')
    data=json.loads((backup/'manifest.json').read_text())
    admin=Path(data['admin'])
    valid={'dashboard.php','header.php','header_sidebar.php','user.php','echo_report_lib.php','echo_dashboard_report.php','echo_reports.php'}
    if set(data['files'])!=valid: raise ValueError('Yedek manifesti gecersiz')
    for name,meta in data['files'].items():
        if meta is not None and not (backup/name).is_file(): raise ValueError('Eksik yedek: '+name)
        current=admin/name
        if not current.is_file() or current.is_symlink() or hashlib.sha256(current.read_bytes()).hexdigest()!=data['installed_sha256'].get(name):
            raise ValueError('Dosya sonradan degismis; otomatik geri alma durduruldu: '+name)
    # Restore modified original files first, then remove newly introduced files.
    for name,meta in data['files'].items():
        if meta is not None: atomic_write(admin/name,(backup/name).read_bytes(),*meta)
    for name,meta in data['files'].items():
        if meta is None: (admin/name).unlink(missing_ok=True)
    print('GERI ALINDI:',admin)

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--admin',default='/home/xtreamcodes/iptv_xtream_codes/admin')
    parser.add_argument('--db',default='xtream_iptvpro')
    parser.add_argument('--php')
    parser.add_argument('--login-path')
    choice=parser.add_mutually_exclusive_group()
    choice.add_argument('--apply',action='store_true')
    choice.add_argument('--rollback')
    args=parser.parse_args()
    if args.rollback: rollback(args.rollback);return
    admin=Path(args.admin).resolve()
    if not all((admin/f).is_file() for f in ('session.php','functions.php','dashboard.php','header.php','header_sidebar.php','user.php')):
        raise ValueError('Mevcut 22F admin bulunamadi: '+str(admin))
    files=patch_files(admin)
    print('22F dosya konumlari OK')
    php=php_bin(args,admin);lint(files,php)
    db_check(args)
    print('DB semasi OK')
    if args.apply: apply(admin,files)
    else: print('KONTROL TAMAMLANDI. Hicbir dosya veya DB degistirilmedi. Uygulamak icin --apply kullanin.')
if __name__=='__main__':
    try: main()
    except Exception as e: print('DURDURULDU:',e,file=sys.stderr);sys.exit(1)
