# ECHO STREAM 22F

[Mevcut 22F kurulumu için LB, MAG düzenleme ve çoklu DNS güncellemeleri](updates/22f/README.md)

## System Update · 22F

Mevcut MAIN üzerinde depo kökünde `python3 -I install.py --echo-update` komutuyla bir kez etkinleştirin. Sonraki panel güncellemelerinde yerel servis uyumlu MAG, LB ve API yamalarını kontrol eder. Yeni MAIN kurulumunda bu adım otomatiktir. [Kapsam ve geri alma](updates/22f/README.md).

## Yeni MAIN ve LB kurulumu

Ubuntu 24.04 üzerinde güncel install.py ile MAIN veya LB seçin. Kurucu, servisler başlamadan önce yerel echo_ffmpeg.py dosyasını doğrular. Dosya eksikse veya sürümü farklıysa GitHub üzerinden indirir ve SHA-256 değerini kontrol eder. UPDATE da aynı profili uygular. Bir hata olursa kurulumun tamamlandığını varsaymayın.

## Kurulu ana sunucu ve load balancer

Her sunucuda root olarak ayrı ayrı çalıştırın. Mevcut panel için install.py çalıştırmanız gerekmez.

```bash
curl -fsSL https://raw.githubusercontent.com/memet1968konya/ECHO-STREAM-22F/main/echo_ffmpeg.py -o /root/echo_ffmpeg.py &&
python3 -I /root/echo_ffmpeg.py kur &&
python3 -I /root/echo_ffmpeg.py durum
```

Derleme için internet, derleme araçları, Python 3.9+ ve yerel diskte 3 GiB üzerinde boş alan gerekir. Kurucu /var/tmp, /opt, /home, /data, /mnt, /srv ve /tmp dizinlerini sırayla kontrol eder. RAM diskleri ve noexec alanlarını atlar. Başka bir yerel disk için ECHO_BUILD_DIR=/disk2 python3 -I /root/echo_ffmpeg.py kur kullanabilirsiniz. Eksik paketler apt ile kurulur. FFmpeg 7.1.6 kaynak imzası doğrulanır ve iki iş parçacığıyla derlenir. Mevcut doğrulanmış motor yeniden kullanılır. Yedekler her makinede /var/backups/echo-22f-ffmpeg7 altında tutulur. Panel veritabanı değişmez.

Profil yalnızca tanınan HTTP/HTTPS MPEG-TS canlı kopyalama komutlarını yeni motora yönlendirir. Diğer komutlar eski motoru kullanır. Hedef 4 saniye ve 12 liste girdisidir. Temizleyici, listede gördüğü parçaların önceki 12 tanesini de saklar. 256 MiB tek dosya sınırı aşılırsa süreç durabilir. Bu sınır toplam RAM kullanımını sınırlamaz.

Aktif işlemler otomatik kesilmez. Her LB üzerinde önce bir kanalı yeniden başlatın. Durumda 7.1 satırını, oynatıcı bağlantısını ve RAM disk kullanımını izleyin. Sonra kalan kanalları sırayla yeniden başlatın. Ana sunucu komutu diğer makinelere bağlanmaz.

## Geri dönüş

```bash
python3 -I /root/echo_ffmpeg.py geri
python3 -I /root/echo_ffmpeg.py durum
```

Yalnız o sunucudaki yeni motor kullanan kanalları yeniden başlatın. Derlenmiş motor ve eski sürüm yedeği korunur. Yeniden kur veya panel UPDATE işlemi profili tekrar etkinleştirir.
