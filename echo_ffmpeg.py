#!/usr/bin/python3 -I
"""ECHO 22F MAIN / LB | kur, durum, geri. Python 3.9+."""
import os, sys, re, shutil, tempfile, subprocess as sp, socket, hashlib, fcntl, time, stat
from pathlib import Path
R=Path('/home/xtreamcodes/iptv_xtream_codes')
F=R/'bin/ffmpeg'
A=Path('/opt/echo-ffmpeg-7.1.6')
B=Path('/var/backups/echo-22f-ffmpeg7')
FILES=['bin/ffmpeg','bin/ffprobe']
def check(ok,msg):
    if not ok: raise SystemExit('DURDU: '+msg)
def sha(f):
    h=hashlib.sha256()
    with open(f,'rb') as src:
        for chunk in iter(lambda: src.read(1048576), b''): h.update(chunk)
    return h.hexdigest()
def run(cmd,**kw): return sp.run(cmd,check=True,**kw)
def verify():
    for k in FILES:
        check(sha(B/k)==(B/(k+'.sha')).read_text(),'Yedek doğrulanamadı '+k)
def backup():
    if not B.exists():
        B.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=B.parent) as tmp:
            t=Path(tmp)
            for k in FILES:
                src=R/k
                check(src.is_file() and src.resolve()==src,'Eksik veya bağlantı: '+k)
                (t/k).parent.mkdir(parents=True,exist_ok=True)
                run(['cp','-a','--',src,t/k])
                check(sha(t/k)==sha(src),'Kopya doğrulanamadı')
                (t/(k+'.sha')).write_text(sha(src))
            os.rename(t,B)
    check(B.resolve()==B and B.stat().st_uid==0 and B.stat().st_mode & 0o077==0,'Yedek dizini izinleri')
    verify()
    print('Yedek doğrulandı:',B,flush=True)
BUILD=r'''
set -euo pipefail
export LC_ALL=C TMPDIR="$PWD" HOME="$PWD" GNUPGHOME="$PWD/keys"
mkdir -m700 keys
a=ffmpeg-7.1.6.tar.xz
for p in ffmpeg-devel.asc releases/$a releases/$a.asc; do
  curl -fsS --proto '=https' --retry 2 --max-time 240 -O "https://ffmpeg.org/$p"
done
gpg --batch --import ffmpeg-devel.asc
gpg --batch --status-fd 1 --verify "$a.asc" "$a" | grep '^\[GNUPG:\] VALIDSIG FCF986EA15E6E293A5644F10B4322F04D67658D8 '
tar xf "$a"
cd ffmpeg-7.1.6
./configure --disable-autodetect --enable-openssl --enable-zlib --enable-version3 --disable-doc --disable-debug --disable-ffplay --disable-encoders --enable-encoder=mpeg2video,aac --disable-devices --enable-indev=lavfi >../configure.log 2>&1 || { tail -30 ../configure.log; exit 1; }
nice -n 15 make -j2 ffmpeg ffprobe >../make.log 2>&1 || { tail -30 ../make.log; exit 1; }
'''
def workspace(minimum, user, candidates=None):
    if candidates is None:
        custom=os.environ.get('ECHO_BUILD_DIR')
        candidates=[custom] if custom else ['/var/tmp','/opt','/home','/data','/mnt','/srv','/tmp']
    details=[]
    for name in candidates:
        path=Path(name)
        try:
            if not path.is_absolute() or not path.is_dir() or path.resolve()!=path: continue
            st=path.stat()
            if st.st_uid!=0 or (st.st_mode & 0o022 and not st.st_mode & stat.S_ISVTX): continue
            fs=os.statvfs(path)
            free=fs.f_bavail*fs.f_frsize
            kind=sp.check_output(['stat','-f','-c','%T',str(path)],text=True).strip()
            details.append(f'{path} {kind} {free/1024**3:.2f} GiB')
            if kind not in ('ext2/ext3','xfs','btrfs','zfs','overlayfs','f2fs'): continue
            if free<=minimum or fs.f_flag & (os.ST_RDONLY|os.ST_NOEXEC): continue
            if sp.run(['runuser','-u',user,'--','test','-x',str(path)]).returncode: continue
            print(f'Geçici dizin: {details[-1]}',flush=True)
            return str(path)
        except (OSError,sp.SubprocessError): continue
    raise SystemExit('DURDU: uygun çalışma alanı yok. Gereken boş alan > %.2f GiB. '%(minimum/1024**3)+' | '.join(details))

def setup():
    check((R/'streams').is_dir() and F.is_file() and F.resolve()==F and os.access(F,os.X_OK),'22F motoru bulunamadı')
    if not B.exists():
        with F.open('rb') as binary:
            check(binary.read(4)==b'\x7fELF','Bilinmeyen FFmpeg sarmalayıcısı')
    backup()
    if (A/'ok').is_file(): return
    check(sha(F)==sha(B/'bin/ffmpeg'),'Mevcut motor ilk yedekten farklı')
    check(shutil.disk_usage(A).free>256*1024**2,'/opt altında 256 MiB boş alan gerekli')
    build=workspace(3*1024**3,'nobody')
    pkgs='build-essential nasm pkg-config libssl-dev zlib1g-dev ca-certificates curl gnupg xz-utils'.split()
    if any(sp.run(['dpkg','-s',p],stdout=sp.DEVNULL,stderr=sp.DEVNULL).returncode for p in pkgs):
        run(['apt-get','update'])
        run(['apt-get','install','-y','--no-remove','--no-install-recommends']+pkgs,env=dict(os.environ,DEBIAN_FRONTEND='noninteractive',NEEDRESTART_MODE='l'))
    print('İmzalı kaynak indiriliyor ve iki iş parçacığıyla derleniyor...',flush=True)
    check(shutil.disk_usage(build).free>3*1024**3,'Paket kurulumundan sonra derleme alanı yetersiz')
    with tempfile.TemporaryDirectory(dir=build) as tmp:
        shutil.chown(tmp,'nobody','nogroup')
        run(['runuser','-u','nobody','--','bash','-c',BUILD],cwd=tmp)
        for f in ('ffmpeg','ffprobe'):
            src=Path(tmp)/'ffmpeg-7.1.6'/f
            check(src.resolve()==src and src.is_file(),'Derleme çıktısı bulunamadı')
            write(A/f,src.read_bytes(),0o755)
    (A/'old').mkdir(exist_ok=True,mode=0o755)
    write(A/'old/ffmpeg',(B/'bin/ffmpeg').read_bytes(),0o755)
    write(A/'ok',sha(A/'ffmpeg').encode())

TRIAL='857dc5cc56724fabae369f22deabcfe6ff761a19d4d25a6dbf4e8107c5b0507a'
WRAP=r'''#!/usr/bin/python3 -I
import os,sys,re,resource
base='/opt/echo-ffmpeg-7.1.6/'
root='/home/xtreamcodes/iptv_xtream_codes/streams/'
def adapt(a,mode):
    if mode not in ('segment44','segment_all') or a.count('-i')!=1 or a.count('-segment_list')!=1: return
    i=a.index('-i')
    if i+2>=len(a) or not a[i+1].startswith(('http://','https://')): return
    m=re.fullmatch(re.escape(root)+r'([0-9]+)_%d\.ts',a[-1])
    if not m or (mode=='segment44' and m[1]!='44'): return
    key=m[1]
    if a[-3:-1]!=['-segment_list',root+key+'_.m3u8']: return
    if a.count('-f')!=1: return
    j=a.index('-f')
    if j<i+2 or a[j:j+4]!=['-f','segment','-segment_format','mpegts']: return
    enc=a[i+2:j]
    if len(enc)%2: return
    pairs=list(zip(enc[::2],enc[1::2]))
    if ('-vcodec','copy') not in pairs or ('-acodec','copy') not in pairs: return
    if any(p not in [('-vcodec','copy'),('-acodec','copy'),('-scodec','copy'),('-individual_header_trailer','0')] for p in pairs): return
    tail=a[j:-1]
    if len(tail)%2 or any(x not in ('-f','-segment_format','-segment_time','-segment_list_size','-segment_format_options','-segment_list_type','-segment_list_flags','-segment_list','-segment_start_number') for x in tail[::2]): return
    opts=[]; k=0
    while k<i:
        x=a[k]; k+=1
        if x=='-re': continue
        if x in ('-y','-nostdin','-hide_banner','-nostats'): opts.append(x); continue
        if k>=i or x not in ('-loglevel','-err_detect','-user-agent','-user_agent','-fflags','-async','-probesize','-analyzeduration','-progress','-headers','-cookies','-http_proxy','-rw_timeout','-referer'): return
        val=a[k]; k+=1
        if x!='-async': opts.extend(['-user_agent' if x=='-user-agent' else x,val])
    return opts+['-re','-i',a[i+1],'-vcodec','copy','-acodec','copy','-scodec','copy','-individual_header_trailer','0','-f','segment','-segment_format','mpegts','-segment_time','4','-segment_list_size','12','-segment_format_options','mpegts_flags=+initial_discontinuity:mpegts_copyts=1:flush_packets=1','-segment_list_type','m3u8','-segment_list_flags','+live','-segment_list',a[-2],a[-1]]
def clean(d,seen,key):
    from pathlib import Path
    d=Path(d)
    s=(d/f'{key}_.m3u8').read_text()
    ids=[int(x) for x in re.findall(rf'^{key}_(\d+)\.ts$',s,re.M)]
    if not ids or len(ids)>12 or ids!=list(range(ids[0],ids[-1]+1)): return
    for n in ids: seen.add(n)
    for n in sorted(seen):
        if n>=ids[0]-12: break
        f=d/f'{key}_{n}.ts'
        if not f.is_symlink(): f.unlink(missing_ok=True)
        seen.discard(n)
def watch(pid,key):
    import time
    seen=set()
    while os.getppid()==pid:
        time.sleep(2)
        try:
            if os.getppid()!=pid or os.readlink('/proc/%d/exe'%pid)!=base+'ffmpeg': break
            clean(root,seen,key)
        except (OSError,ValueError): continue
if __name__=='__main__':
    args=sys.argv[1:]
    try: new=adapt(args,open(base+'mode').read().strip())
    except Exception: new=None
    if new:
        soft,hard=resource.getrlimit(resource.RLIMIT_FSIZE)
        limit=min([v for v in (soft,hard,256*1024**2) if v>=0])
        resource.setrlimit(resource.RLIMIT_FSIZE,(limit,hard))
        pid=os.getpid()
        try: child=os.fork()
        except OSError: os.execv(base+'old/ffmpeg',[sys.argv[0]]+args)
        if child==0:
            os.setsid()
            fd=os.open('/dev/null',os.O_RDWR)
            for i in range(3): os.dup2(fd,i)
            os.closerange(3,1048576)
            watch(pid,os.path.basename(new[-1]).split("_")[0])
            os._exit(0)
        os.execv(base+'ffmpeg',[sys.argv[0]]+new)
    os.execv(base+'old/ffmpeg',[sys.argv[0]]+args)
'''
def write(path,data,perm=0o644):
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as t:
        t.write(data); os.fchmod(t.fileno(),perm); t.flush(); os.fsync(t.fileno())
    os.replace(t.name,path)
def test():
    env={'__name__':'trial'}
    exec(WRAP,env)
    a='-y -nostdin -hide_banner -loglevel error -async 1 -re -i https://example.invalid/in -vcodec copy -acodec copy -scodec copy -individual_header_trailer 0 -f segment -segment_format mpegts -segment_time 4 -segment_list_size 12 -segment_list'.split()+[env['root']+'44_.m3u8',env['root']+'44_%d.ts']
    args=env['adapt'](a,'segment44')
    check(args and args.count('-re')==1 and not env['adapt']([x.replace('/44_', '/34_') for x in a],'segment44'),'Kanal seçimi')
    other=[x.replace('/44_', '/34_') for x in a]
    check(env['adapt'](other,'segment_all')[-1]==other[-1] and not env['adapt'](['-version'],'segment_all'),'Genel profil')
    check(not env['adapt']([x if x!='copy' else 'libx264' for x in a],'segment_all'),'Transcode kontrolü')
    testdir=workspace(64*1024**2,'xtreamcodes') if os.getuid()==0 else None
    with tempfile.TemporaryDirectory(dir=testdir) as tmp:
        d=Path(tmp)
        pre=['runuser','-u','xtreamcodes','--'] if os.getuid()==0 else []
        if pre: shutil.chown(tmp,'xtreamcodes','xtreamcodes')
        run(pre+[A/'ffmpeg']+'-v error -f lavfi -i testsrc2=size=160x90:rate=25 -f lavfi -i sine -t 128 -g 50 -c:v mpeg2video -c:a aac -f mpegts input.ts'.split(),cwd=d,timeout=60)
        args.remove('-re')
        args[args.index('-i')+1]='input.ts'
        args[-2:]=['44_.m3u8','44_%d.ts']
        run(pre+[A/'ffmpeg']+args,cwd=d,timeout=60)
        names=re.findall(r'^44_(\d+)\.ts$',(d/'44_.m3u8').read_text(),re.M)
        check(len(names)==12 and int(names[0])>=18,'Liste testi')
        seen=set(range(int(names[0])))
        (d/'34_0.ts').touch()
        env['clean'](d,seen,'44')
        check((d/'34_0.ts').exists(),'Kanal izolasyonu')
        check(len(list(d.glob('44_*.ts')))==24 and all((d/('44_'+x+'.ts')).stat().st_size>0 for x in names),'Temizlik testi')
        print('Segment 4/12 ve temizlik testi geçti.')
def exchange(x,y):
    import ctypes
    f=ctypes.CDLL(None,use_errno=True).renameat2
    if f(-100,os.fsencode(x),-100,os.fsencode(y),2):
        n=ctypes.get_errno()
        raise OSError(n,os.strerror(n))
def main():
    mode=sys.argv[1] if len(sys.argv)==2 else 'durum'
    check(os.geteuid()==0 and sys.version_info>=(3,9),'Root ve Python 3.9+ gerekli')
    check(mode in ('kur','durum','geri','segment44','hepsi'),'kur | durum | geri | segment44')
    check(R.resolve()==R and F.is_file(),'Yerel 22F kurulumu bulunamadı')
    os.umask(0o022)
    A.mkdir(exist_ok=True,mode=0o755)
    check(A.resolve()==A and A.stat().st_uid==0 and not A.stat().st_mode&0o022,'Dizin izinleri')
    with open(A/'lock','a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        operate(mode)

def operate(mode):
    if mode=='durum':
        print('Sunucu:',socket.gethostname(),'Yönlendirici:',sha(F)==hashlib.sha256(WRAP.encode()).hexdigest())
        print('Profil:',(A/'mode').read_text() if (A/'mode').exists() else 'orijinal')
        for p in Path('/proc').glob('[0-9]*/exe'):
            try:
                exe=p.resolve()
                if exe.name.removesuffix(' (deleted)')!='ffmpeg': continue
                args=(p.parent/'cmdline').read_bytes().split(b'\0')
                for arg in args:
                    m=re.search(rb'/([0-9]+)_\.m3u8$',arg)
                    if m: print('Kanal',m[1].decode(),'PID',p.parent.name,'7.1' if exe==A/'ffmpeg' else 'eski')
            except OSError: pass
        run(['df','-h',R/'streams']);return

    if mode=='kur':
        setup()
        mode='hepsi'
    check(B.is_dir(),'Önce kur çalıştırın')
    verify()
    original=sha(B/'bin/ffmpeg')
    wrapper=hashlib.sha256(WRAP.encode()).hexdigest()
    check(F.resolve()==F and sha(F) in (original,wrapper,TRIAL),'Panel motoru değişmiş, üzerine yazılmadı.')
    parked=F.parent/'.echo44-original'/'ffmpeg'
    if mode=='geri':
        write(A/'mode',b'kapali')
        if sha(F) in (wrapper,TRIAL):
            if parked.is_file() and parked.resolve()==parked and sha(parked)==original:
                exchange(F,parked)
                parked.unlink()
            else:
                with tempfile.TemporaryDirectory(dir=F.parent) as td:
                    copy=Path(td)/'ffmpeg'
                    run(['cp','-a',B/'bin/ffmpeg',copy])
                    check(sha(copy)==original,'Geri yükleme doğrulanamadı')
                    os.replace(copy,F)
        check(sha(F)==original,'Geri dönüş doğrulanamadı')
        print('Orijinal FFmpeg doğrulandı. Yeni motorla çalışan kanalları panelden yeniden başlatın.'); return
    check((A/'ok').is_file() and sha(A/'ffmpeg')==(A/'ok').read_text() and sha(A/'old/ffmpeg')==original,'Kurulum eksik')
    check(mode in ('hepsi','segment44') ,'hepsi | segment44 | geri | durum')
    if mode=='segment44' and sha(F) in (wrapper,TRIAL):
        write(A/'mode',b'segment44')
        print('Yeni başlangıçlarda sadece 44 yeni motoru kullanacak.');return
    if mode=='hepsi': mode='segment_all'
    compile(WRAP,'ffmpeg','exec')
    check(shutil.disk_usage(R/'streams').free>1024**3,'RAM diskte yeterli alan yok')
    test()
    if sha(F) in (TRIAL,wrapper):
        check(parked.resolve()==parked and parked.is_file() and sha(parked)==original,'Orijinal FFmpeg doğrulanamadı')
        if sha(F)==TRIAL:
            write(B/'segment44.wrapper',F.read_bytes(),0o700)
            check(sha(B/'segment44.wrapper')==TRIAL and sha(F)==TRIAL,'Deneme dosyası değişti')
            write(F,WRAP.encode(),0o755)
        write(A/'mode',mode.encode())
        print('Profil:',mode,'Etkin kanallar kesilmedi. Yeni başlangıçlarda geçerli.');return
    if parked.exists() and parked.resolve()==parked and sha(parked)==original:
        # Panel güncellemesi orijinal dosyayı geri koydu.
        check(sha(F)==original,'Motor değişmiş')
        write(F,WRAP.encode(),0o755)
        write(A/'mode',mode.encode())
        return
    parked.parent.mkdir(exist_ok=True,mode=0o700)
    check(parked.parent.resolve()==parked.parent and not parked.exists(),'Önceki kurulum dosyalarını kontrol edin')
    write(parked,WRAP.encode(),0o755)
    try:
        check(sha(F)==original,'Panel değişti')
        exchange(F,parked)
    except Exception:
        parked.unlink()
        raise
    write(A/'mode',mode.encode())
    print('Profil:',mode,'Yeni başlayan uyumlu süreçler için etkin. Mevcut süreçler değişmedi.')
if __name__=='__main__': main()
