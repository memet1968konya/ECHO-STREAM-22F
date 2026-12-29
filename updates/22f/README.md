# ECHO 22F ana sunucu güncellemesi

Bu dosyalar özelleştirilmiş 22F kurulumu içindir. GitHub'a yüklemek çalışan sunucuyu değiştirmez. Komutlar depo kökünden çalıştırılır. Canlı yapılandırma, müşteri bilgileri, IP adresleri, yedekler ve kuyruk kayıtları depoda tutulmaz.

## Kurulu MAIN ve System Update

Mevcut ana sunucuda root olarak depo kökünde `python3 -I install.py --echo-update` çalıştırın. Bu seçenek panel ve pytools dizinlerini silmez, FFmpeg derlemez ve yayın servislerini yeniden başlatmaz. Yeni MAIN kurulumunda bu adım otomatik çalışır. Mevcut 22F paneli algılandığında etkileşimli UPDATE seçeneği ayrıca FFmpeg profilini uygular. LB kurulumu panel dosyalarına dokunmaz.

Kurucu paket dosyalarını sabit bir GitHub sürümünün SHA-256 değerleriyle kontrol eder. Yerel kopya uygun değilse aynı sürümden indirir. Özel depo kullanıyorsanız tam depo kopyasından çalıştırın. Uyumlu panel sürümleri için aşağıdaki elle kurulum bölümüne bakın.

- Yönetici ve sunucu yönetimi izni bulunan hesaplarda **System Update · 22F** bağlantısı açılır. Yama kontrolünü buradan sıraya alabilirsiniz. Mevcut güncelleme bağlantısı da korunur.
- `echo22f-sync.timer` yaklaşık 45 saniye arayla dosyaları kontrol eder. Panel güncelleyicisi izlenen dosyaları değiştirdiğinde içerik iki taramada aynı kalırsa kurulu yamalar yeniden uygulanır. Elle başlatılan kontrol ilk taramada çalışır. Servis ağ erişimi olmadan xtreamcodes hesabıyla çalışır.
- Özel BAGLA kurucusu ve kurulum paketi bulunmayan standart dağıtımda LB yaması atlanır. MAG listesi ve güncelleme sayfası yine kurulur. DNS bilgileri ECHO-IBO-DIRECT bloğundan alınır. Kayıt yoksa önce aşağıdaki alan adı kurulumunu yapıp kurucuyu tekrar çalıştırın. Nginx bloğu daha sonra silinirse otomatik servis durumu bildirir. Kaydedilmiş DNS bilgilerinden geri yüklemek için ana sunucuda `--echo-update` çalıştırın.
- Yedekler `/var/lib/echo22f-sync/backup-*` altındadır. Her dizindeki manifest.json ilgili dosya yollarını içerir. Geri almak için önce zamanlayıcıyı kapatın ve servis çalışmasının bitmesini bekleyin. Değişen dosyaları o dizindeki kopyalardan geri yükleyin. Önceden bulunmayan dosyalar manifestte yer alır ve yedek kopyaları yoktur.
- SQL temizliği ve müşteri ayarları kurucuya ve zamanlayıcıya dahil değildir.

```bash
systemctl is-active echo22f-sync.timer
cat /var/lib/echo22f-sync/status
journalctl -u echo22f-sync.service -n 25 --no-pager
# Otomatik kontrolü durdurmak için
systemctl disable --now echo22f-sync.timer
```

## MAG ve yayın adresi

Python 3.9 veya üzeri gerekir. Sadece MAG düzenlemesi için aşağıdaki ilk komutu çalıştırın. Alan adı düzenlemesini de eklemek için ikinci örnekte IP ve alan adlarını kendi değerlerinizle değiştirin. Önce değişecek dosyaları kontrol edin. Uygulamak için aynı komutun sonuna `--apply` ekleyin.

```bash
python3 -I updates/22f/panel.py
python3 -I updates/22f/panel.py --ip 192.0.2.1 --hosts one.example two.example
```

- MAG listesindeki yönetici bağlantısı kullanıcı kimliğiyle tam düzenleme formunu açar. Cihaz eşleştirme sayfası ayrı kalır. Önceki ECHO-MAG-EDIT-FINAL tıklama betiği kaldırılır.
- Alan adları için Nginx 80 ve 8080 yayın adreslerini aynı sunucu bloğuna bağlar. IP ile açılan yönetim paneli varsayılan kalır. Listeye mevcut bütün yayın alan adlarını dahil edin. Bu alan adlarında 80 portu yayın servisine ayrılır.
- Ana sunucuda vekil tanımlı değilken player_api.php isteği izin verilen alan adını ve gelen HTTP portunu döndürür. HTTPS ve diğer portlar değiştirilmez.
- Yama tanıdığı dosyalara uygulanır. Değişen dosyalar /root/echo22f-* altında yedeklenir. PHP ve Nginx sözdizimi denetlenir. Nginx dosyası değiştiyse yeniden yüklenir. PHP önbelleğinin yenilenmesini bekleyin.
- Kontrol için MAG listesinde iki farklı kaydı açın. Her alan adında 80 ve 8080 için /player_api.php yanıtında 307 olmadığını, test hesabında server_info.url ve port değerlerini ve TV'de listeyi ayrıca doğrulayın. HTTP 200 tek başına yeterli değildir.
- Geri almak için ekrana yazılan yedek dizininden yalnız değişen dosyaları aynı isimlerle admin/ (mags.php ve table_search.php), wwwdir/includes/ (ek_yol.php) ve nginx/conf/ (nginx.conf) altına içerik olarak geri kopyalayın. Nginx değiştiyse kendi ikilisiyle -t kontrolünden sonra -s reload çalıştırın.

## LB

```bash
python3 -I ECHO-LB.py --check
python3 -I ECHO-LB.py
```

Daha önce V1 uygulanmışsa tekrar çalıştırmayın. İlk kurulumda ana sunucunun pytools/balancer.py, admin/servers.php ve /home/xtreamcodes/sub-kurulum.tar.gz düzeni denetlenir. Sonraki işlemde en çok üç farklı hedef eş zamanlı çalışır. Mevcut config bulunan BAGLA hedeflerine iç sub.tar.gz çıkarılmış bağlantı paketi gider. LB ve ONAR tam paketi kullanır. SFTP kanalının zaman aşımı 90 saniyedir. Yüzde aktarımı gösterir. Kurulum sonucunu logdan ve panelden kontrol edin. Geri alma komutu `python3 -I ECHO-LB.py --undo`.

## İsteğe bağlı User-Agent temizliği

`ua-optional.sql` yalnızca yönetici bütün hesapların User-Agent kısıtlamalarını ve genel engel listesini kaldırmak isterse ayrıca uygulanır. Otomatik kilit ve katı User-Agent kontrolünü kapatır. Erişim kısıtlamalarını azaltır. Önce users tablosundaki id ve allowed_ua alanlarıyla blocked_user_agents ve echo_app_policy tablolarını özel bir konuma yedekleyin. SQL dosyası hiçbir kurulum komutu tarafından otomatik çalıştırılmaz.

## Yerel test

```bash
python3 -m unittest discover -s updates/22f -v
```

## Ek yayın alan adı

İlk alan adları yapılandırılmış MAIN üzerinde, DNS kaydının doğru sunucuyu kullandığını kontrol ettikten sonra örnekteki adı değiştirin.

```bash
python3 -I install.py --echo-update --add-domain tv.example.org
```

Bu seçenek mevcut adları koruyarak yayın adresini Nginx, API ve yerel güncelleme ayarlarına ekler. DNS sağlayıcısının kayıtlarını değiştirmez. Proxy kullanılıyorsa kaynak sunucuyu sağlayıcının panelinden doğrulayın. Nginx testi, göreli include yolları için geçici dosyayı nginx.conf ile aynı dizine yazar. Test başarısız olursa iki canlı dosya da korunur.

## Panelden yayın alan adı yönetimi

Kurulu MAIN'de bu sürümün kurucusunu bir kez `--echo-update` ile çalıştırın. İlk yayın IP'si ve kayıtları ECHO-IBO-DIRECT bloğundan okunur. Yönetici yetkisi ve sunucu yönetimi izni olan kullanıcılar **System Update · 22F / DNS** sayfasındaki **Yayın alan adları** formunu kullanabilir. Uyumlu Domains & DNS açılır menüsüne de kısayol eklenir.

Yalnız alan adını girin. Önce DNS sağlayıcısında doğru kaynak sunucuya yönlendirin. Bu form sağlayıcı kayıtlarını değiştirmez. Kuruluma ait adresler korunur. Panelde eklenen adresler aynı sayfadan kaldırılabilir. Ekleme ve kaldırma birer işlem olarak sıraya alınır. Kaldırılan adres için ana panelin varsayılan 307 davranışı geri gelir. Bu işlem DNS kaydını silmez veya erişimi engellemez.

İstek bir sonraki zamanlayıcı döngüsünde işlenir. Ayrı servis yalnız doğrulanmış alan adlarını /etc/echo22f-domains/names.conf dosyasına yazar. Nginx ana yapılandırması kurulumdan sonra değişmişse ekleme durur. Değişikliği inceleyip kurucuyu tekrar çalıştırın. Servis Nginx ana sürecine yeniden yükleme sinyali gönderir. Eklerken 80 ve 8080 üzerinden yerel API yanıtlarını denetler. Kontrol başarısızsa önceki listeyi geri yüklemeyi dener. API ayarları ardından yerel eşitleme servisiyle güncellenir. Bu test dış DNS, Cloudflare veya TV girişini doğrulamaz. Sorun halinde `journalctl -u echo22f-domains.service -u echo22f-sync.service -n 40` komutuyla iki işlemi kontrol edin.

## Ülke seçimi ve kanal bilgileri

Yönetici kullanıcı formunda ülke seçimi için önce “Ülkeyi değiştir” kutusunu işaretleyin. Yeni hesapta varsayılan Off, mevcut hesapta kayıtlı değer korunur. Bu koruma yalnızca admin/user.php formunu kapsar. Toplu düzenleme, başka yazılımlar ve veritabanı tetikleyicileri değişmez.

Özel MAIN kurulumunda pytools/config.py mevcutsa echo22f-guide.timer beş dakikada bir çalışır. İlk taramada eksik EK Turkey ve EK Germany kaynakları eklenir. crons/epg.php yayın rehberini içe aktarır. Logo kataloğu iptv-org/database üzerinden günlük yenilenir. Yalnızca eksik canlı kanal alanları doldurulur. Birden fazla eşleşme, eksik katalog ve kaynaksız kanal durumunda sonuç boş kalabilir. Önceden atanmış ancak çalışmayan adresler değiştirilmez.

Takip için `journalctl -u echo22f-guide.service -n 25 --no-pager` kullanın. Taramayı durdurmak için `systemctl disable --now echo22f-guide.timer` ve devam eden işlem için `systemctl stop echo22f-guide.service` çalıştırın. Bu komutlar eklenen kayıtları geri almaz.

## GitHub bildirimi ve elle kurulum

Ana sunucuda bir kez güncel kurucuyu `--echo-update` ile çalıştırın. echo22f-check.timer beş dakikada bir main dalındaki install.py dosyasının sürüm ve sağlama toplamı alanlarını okur. Uzak kurucuyu çalıştırmaz. Üst menüdeki Yeni sürüm bildirimi sayfa yenilenince görünür. System Update · 22F / DNS sayfasında sunucu yönetimi yetkili yönetici Şimdi kontrol et veya Güncellemeyi kur seçebilir. Kurulu yamaları yeniden uygula yalnızca yerel sürümü kullanır.

Onay, gösterilen ECHO_REF paket kimliği içindir. Onaydan sonra kimlik değişirse tekrar onay gerekir. SHA-256 doğrulanan panel dosyaları xtreamcodes kullanıcısıyla hazırlanır. Sonraki sync görevinde uygulama denenir ve başarılı olursa active.json değiştirilir. Eski paket ve yedekler /var/lib/echo22f-sync içinde tutulur. Servis, DNS yöneticisi veya güncelleme altyapısı değişirse yöneticiye ana sunucuda doğrulanmış kurucuyu çalıştırması bildirilir. Bu dosyaları web panelinden değiştirmek mümkün değildir. GitHub deposuna yazma yetkisi olanlara güvenilir. Sürüm yayımlarken yeni paket commit kimliğini ECHO_REF olarak ve dosyaların SHA-256 değerlerini ECHO_FILES içinde güncelleyin.
