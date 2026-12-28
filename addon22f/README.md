# ECHO STREAM 22F — Bayi ve abonelik raporları (V1)

Bu modül çalışan 22F admin paneline eklenmek üzere tasarlandı. ECHO STREAM'in kendi tasarımını ve özgün panel menülerini kullanır; motor, yayın çıkışı, kullanıcı şifreleri ve kurulum konumları değişmez.

## İlk adım: salt okunur kontrol

Mevcut 22F sunucusunda, bu klasörde:

```bash
python3 install-reports.py
```

Varsayılan admin dizini: `/home/xtreamcodes/iptv_xtream_codes/admin`; veritabanı: `xtream_iptvpro`. Gerekirse `--admin`, `--db`, `--php` seçenekleriyle doğrulanmış konumları belirtin. MySQL root socket erişimi veya güvenli MySQL login-path gereklidir; şifreyi komut satırına, depoya veya sohbet mesajına yazmayın. Örnek: `python3 install-reports.py --login-path localadmin`.

Kontrol; dosya ekleme konumlarını, bütün PHP dosyalarının sözdizimini ve mevcut DB sütunlarını doğrular. Bir hata olursa dosya değiştirmez. Bu sürüm 22F tabanlı ECHO-STREAM GitHub kaynakları üzerinde yama uygulanabilirliği bakımından test edildi, canlı 22F sunucusunda ve PHP/MySQL çalışma zamanında henüz test edilmedi.

## Kurulum ve geri alma

Kontrol başarılı olduktan sonra, güncelleme için:
```bash
sudo python3 install-reports.py --apply
```
Mevcut dört PHP dosyası özel root yedek klasörüne alınır ve yeni dosyalar atomik olarak yerleştirilir. PHP veya şema kontrolü başarısız olursa uygulama yapılmaz. Otomatik geri alma komutu kurulum sonunda yazdırılır; sonradan değiştirilmiş dosyaları ezmez. DB tabloları oluşturulmaz, silinmez, değiştirilmez; servisler yeniden başlatılmaz. Normal kullanıcıya bu raporlar gösterilmez; tam yönetici (id=1) kullanılmalıdır.

## İçerik

- Dashboard: bu takvim ayındaki kayıtlı uzatmalar, benzersiz abone adları, yeni normal hatlar, 7 gün içinde bitecek aktif normal abonelikler.
- Aylık uzatma ayrıntıları, önceki ay seçimi.
- Bayi istatistikleri, aktif/pasif/deneme/süresiz/süresi dolmuş/yönetici engelli hatlar, kredi ve son giriş.
- Admin kredi hareketleri; bayi kredi kullanımı (mevcut standart 22F işlem kaydı bakiyelerinden hesaplanır), günlük grafikler.
- Bayi işlem ve panel giriş kayıtları (şifreler ve ham giriş yükü gösterilmez), aylık ve üye filtreleri, arama ve CSV.
- Mevcut bayi ekleme, düzenleme, grup ve paket sayfalarına bağlantılar.
- TR/DE/EN etiketleri, paneldeki dil ve saat dilimi kullanılır.
- Normal admin tekil kullanıcı düzenleme ekranında son kullanım tarihinin gerçekten ileriye alınması halinde şifresiz bir uzatma kaydı oluşturulur. Bayi paket uzatmaları mevcut 22F kayıtlarından okunur. Bir uzatma işlemi ödeme kanıtı değildir.

## Sınırlar

Eski kayıtsız uzatmalar, silinmiş loglar ve toplu düzenleme/API üzerinden yapılan doğrudan uzatma işlemleri bu sürümde geriye dönük veya otomatik olarak yakalanmaz. Bayi paket logunda deneme/ücret ayrımı güvenilir olmadığından kayıtlı uzatmalar ödeme olarak sayılmaz. Raporlar 2000 satıra kadar listelenir ve CSV'ye aktarılır; ay/üye/arama filtreleri daraltılabilir; dashboard sayaçları ise bütün ayı kapsar. İstatistik durumları birbirini dışlamaz. Yeni bayi DNS, markalama, toplu bayi düzenleme, gelişmiş izin kuralları ve daha önce istenen VOD/disk araçları henüz bu modüle dahil değildir. Mevcut kontrollerin yerine başka bir panel kurulmaz.
