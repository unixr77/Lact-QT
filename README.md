# LACT QT

LACT QT: LACT'ın GTK4/libadwaita arayüzü yerine Qt6 (PySide6) arayüzü. Donanıma dokunan `lactd`
daemon'u, LACT'ın kaynak kodundan GUI'siz derlenip pakete eklenir; resmi `lact` paketi gerekmez.

## Ekran Görüntüleri

| | |
| :---: | :---: |
| ![Ekran Görüntüsü 1](preview/1.png) | ![Ekran Görüntüsü 2](preview/2.png) |
| ![Ekran Görüntüsü 3](preview/3.png) | ![Ekran Görüntüsü 4](preview/4.png) |
| ![Ekran Görüntüsü 5](preview/5.png) | ![Ekran Görüntüsü 6](preview/6.png) |

## Kurulum (Arch / CachyOS)
    bash install.sh

Resmi `lact` kuruluysa pacman kaldırmayı sorar. `/etc/lact/config.yaml` korunur, eski
ayarların aynen devam eder.

## veya kurulum yapmadan çalıştır
    sudo pacman -S pyside6
    python lact_qt.py

## Ayarlar nasıl hatırlanır?
"Değişiklikleri koru" dediğin ayarlar `/etc/lact/config.yaml` dosyasına yazılır. `lactd.service`
açılışta bu dosyayı okuyup ayarları uygular. Servisi açılışta etkinleştirmek için:

    sudo systemctl enable --now lactd.service

(lact-qt'yi açtığında servis çalışmıyorsa aynısını yapmayı öneren bir diyalog çıkar.)

## Profiller
Profiller sekmesinden profil dışa/içe aktarılır (JSON). İçe aktarma, daemon'da içerik yazan bir komut
olmadığı için profili oluşturup etkinleştirir, ayarı olağan onay penceresiyle uygular ve önceki profile
dönmeyi sorar.

## Otomatik profil kuralları
Profiller sekmesinde bir profil seçip kural belirleyebilirsin; "Kurallara göre otomatik profil
değiştir" açıkken kural eşleşince o profil kendiliğinden etkinleşir. Ayarlar, o sırada etkin olan
profile kaydedilir. Varsayılan profilin kuralı olmaz.

Kural türleri:
- **Listedeki süreçlerden biri çalışırken:** her satıra bir süreç (argüman yoksa virgülle de olur).
  Birden çok satır "veya" kuralı olur. Ad tam eşleşir; joker karakter/regex yok.
- **GameMode etkinken:** Steam başlatma seçeneği `gamemoderun %command%`.
- **CachyOS game-performance ile başlatılan oyun:** Steam başlatma seçeneği
  `game-performance %command%`. Betik `systemd-inhibit` sürecine dönüştüğü için kural o süreci ve
  sabit metnini arar; çalışması LACT'ın argümanları içerik olarak eşleştirmesine bağlıdır
  (belgelenmemiş). Oyunu açıp "Kuralı dene" ile doğrula.

"Çalışan süreçten ekle…" düğmesi, GPU kullanan süreçlerin adını ve argümanlarını daemon'un gördüğü
gibi kurala ekler.

### Argümanlar
Bir sürecin başlatıldığı komut satırı parametreleridir (programın kendisi hariç); Süreçler
sekmesindeki "Argümanlar" sütunundaki metindir. Kuralda kullanacağın argümanı sen seçmezsin, sürecin
zaten sahip olduğu metni yazarsın. Ne zaman gerekir:
- **Proton/Wine oyunları:** süreç adı hep `wine64-preloader` olur; oyunu argümandaki .exe yolu ayırt eder
  (ör. `wine64-preloader | Cyberpunk2077.exe`).
- **Aynı adlı süreçleri ayırmak:** ör. aynı oyunu `-vulkan` ve `-dx11` ile açıp ayrı profil vermek.
Native oyunlarda (ör. `cs2`) çoğunlukla yalnızca ad yeter.

Steam'de seçenekleri `%command%` sonrasına yazarsın (`%command% -vulkan`); oyun süreci bu
argümanlarla başlar. Sık görülen örnekler (geçerli olanlar oyuna/motora göre değişir):
`-vulkan`, `-dx11`, `-dx12` (grafik API) · `-windowed`, `-fullscreen`, `-noborder` (pencere) ·
`-novid`, `-console`, `-high`, `-nojoy` (Source oyunları) · `-nosplash` (Unreal) · `-force-vulkan` (Unity).
LACT'ın argümanları tam mı içerik olarak mı eşlediği belgelenmemiştir; emin değilsen metni birebir
yapıştır ve "Kuralı dene" ile sına.

## Dil / Language
Arayüz Türkçe (varsayılan) ve İngilizce destekler. Sağ üstteki ☰ menüsünde **Dil / Language** altından
seçilir; uygulama seçimi kaydedip kendini yeniden başlatır. Geçici olarak `LACT_QT_LANG=en lact-qt`
ile de başlatılabilir. Yeni dil eklemek için `lang_en.py` biçiminde bir sözlük yazıp `i18n.py` içindeki
`LANGUAGES` listesine eklemek yeterli.

The interface supports Turkish (default) and English. Pick **Dil / Language** in the ☰ menu at the top
right; the app saves the choice and restarts itself. You can also start it with `LACT_QT_LANG=en lact-qt`.

## Kaldırma
    sudo pacman -Rns lact-qt

## Uzak daemon
    lact-qt --tcp-address 192.168.1.10:12853

(daemon tarafında `/etc/lact/config.yaml` içinde `tcp_listen_address` ayarlanmalı.)
```[cite: 2]
