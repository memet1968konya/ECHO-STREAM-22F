# ECHO 22F ana sunucu güncellemesi

Bu dosyalar özelleştirilmiş 22F kurulumu içindir. GitHub'a yüklemek çalışan sunucuyu değiştirmez. Komutlar depo kökünden çalıştırılır. Canlı yapılandırma, müşteri bilgileri, IP adresleri, yedekler ve kuyruk kayıtları depoda tutulmaz.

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
