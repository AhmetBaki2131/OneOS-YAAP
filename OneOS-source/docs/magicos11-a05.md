# MagicOS 11 on Galaxy A05 — Experimental

6 Aralık 2026 itibarıyla donör arşivi bekleniyor. Galaxy A05 üzerinde
başlatma, donanım, performans ve host'a geri dönüş henüz ölçülmedi.

## Donör ve araçlar

- HONOR geliştirici tablosu X80i, Luna ve LNA-AN00 eşlemesini doğruluyor.
  [HONOR model tablosu](https://developer.honor.com/cn/docs/game_center/guides/jieruzhinan/jixing)
- HONOR Club cihaz raporunda 11.0.0.112(SP3C00E1R106P1) görünüyor.
  Arşiv, üretici imzası, Android SDK seviyesi ve Full OTA niteliği henüz
  doğrulanamadı. [HONOR Club cihaz raporu](https://club.honor.com/cn/thread-30543060-1-1.html)
- MysticGSI `3d606329d0bca71f206b332001b36858e9a8efee` kaynak
  kodunda protobuf REPLACE_ZSTD (14) ve `zstandard` ile açma desteği var.
  Extractor kaynak imaj gerektiren işlemleri ayrıca kontrol ediyor.
  [Extractor](https://github.com/MysticGSI/mysticgsi/blob/3d606329d0bca71f206b332001b36858e9a8efee/tools/extractor/formats/payload.py)

Güvenilir kaynaktan alınan arşiv özetiyle yerel ön kontrolü çalıştır.
Ön kontrol Android A/B ZIP düzenini bekler. Üretici imzası, C00 varyantı ve
manifestteki işlemlerin kaynak imaj gerektirmemesi ayrıca doğrulanmalı.
Paket farklı bir HONOR düzeni kullanıyorsa önce o düzeni incele.

```sh
python3 OneOS-source/scripts/check-honor-x80i-ota.py firmware.zip --sha256 "${ota_sha256:?}"
```

Aşağıdaki sözdizimi inceleme için yerel bir MysticGSI imajı üretir. MysticGSI
`--format` verilmediğinde EXT4 kullanıyor. `--no-debloat` uygulamaları korur.
Arşiv ve çıktı yerelde tutulmalı.

```sh
python3 cli.py build magicos11-a05 /absolute/path/firmware.zip --type magicos --no-debloat
```

MagicOS 37 yapılandırması `use_stock_init` ve `add_vendor_stuff` içeriyor.
`rw-system-add.sh` vendor APEX ve kütüphane bind mount'ları ile FRP düğümünün
sahiplik ve izin değişikliklerini içeriyor. OneOS oturumu için bu betiği çalıştırma.
Donörün `product_h` içeriğini ve GSI'ye kopyalanan vendor dosyalarını incele.
Samsung kernel, bootloader, modem, vendor ve ilgili donanım daemon'ları host'a ait.
[MysticGSI MagicOS 37](https://github.com/MysticGSI/mysticgsi/tree/3d606329d0bca71f206b332001b36858e9a8efee/patches/37/magicos)

## OneOS entegrasyonu

Hedef başlangıç revizyonu `b8eb8cc`, upstream revizyonu `3b3b7ee`.
ColorOS/OxygenOS örneklerinde Oplus framework uyarlamaları ortak. HyperOS
ek SystemServer JAR'larında depolama ve Binder güvenlik kontrolleri uyguluyor.
OriginOS, MediaTek uzantılarının Binder descriptor ve işlem numaralarını
karşılaştırıyor ve ROM başına native uyumluluğu değerlendiriyor. MagicOS için
aynı denetimler HONOR kodunun gerçek çağrı noktalarına göre yapılmalı.

1. `system`, `system_ext`, `product`, `product_h` ve diğer sistem
   girdilerinden classpath ve APEX listesini çıkar. Zygote, ART, framework,
   SystemServer ve SurfaceFlinger'ın yüklediği dosyaları belirle.
2. A05'te kernel HWCAP/HWCAP2 değerlerini ölç. ARM64 ELF bağımlılık zincirini,
   linker namespace'leri, açılışta çağrılan SVE/SVE2/SME/BF16/I8MM yollarını
   ve varsa çalışma zamanı özellik kontrollerini incele. SIGILL için PC'yi
   tam ELF ve talimata eşleştir. Uyumsuz zorunlu kod için temel ARM64 hedefli
   derleme veya ABI uyumlu bileşen gerekir. Samsung GPU kullanıcı alanı
   sürücülerini host HAL'larıyla birlikte doğrula.
3. `make-overlays.sh` guard'larını ve `check-dex.py` denetimini çalıştır.
   HONOR JAR'larının doğrudan vold, installd, weaver, gatekeeper, FRP, netd
   ve APEX çağrılarını da incele. Guest-host Binder descriptor, transaction
   ve parcel ABI'sini karşılaştır. Eşleşme hatasında hash'i güncellemeden veya
   guard değişikliğinden önce kaynak çağrıyı ve arayüz sürümünü doğrula.
4. `guest_prepare.sh`, `guest_start.sh`, `guest_props.sh` ve geri dönüş
   betiğinde guest veri izolasyonunu, mount sahipliğini, hata kurtarmayı ve
   host servislerini kontrol et. Mevcut `oneos_switch.sh` oturumda
   `setenforce 0` çalıştırıyor. A05 Enforcing testi için gerekli servis
   etiketleri ve host politikası, programın geçici Permissive yolundan
   bağımsız olarak çözülmeli.
5. Gerçek EXT4 imajı ve guard seti doğrulanınca `Images.kt`,
   `PackageSets.kt`, cihaz profilleri, `AndroidHostMatrix`, `SET_*` ve
   hazırlama akışını birlikte güncelle. İndirme girdisi byte sayısı ve
   SHA-256 tam olarak saklanacak dosyadan alınmalı.

## Cihaz doğrulaması

- Başlatma ve kurtarma sırasında `logcat`, `dmesg`, SELinux durumu ve
  mount listesini kaydet. Zygote, SystemServer, SurfaceFlinger, SystemUI,
  gerçek HONOR Launcher ve tekrar host'a dönüşü ayrı ayrı gözle.
- VINTF/HAL karşılaştırmasından sonra ekran/dokunma, GPU, kamera, ses,
  aramalar/SMS/veri/çift SIM, Wi-Fi, Bluetooth, GPS, sensörler, parlaklık,
  fener, şarj ve termal yönetimi dene. Parmak izi ve IMS için önce host
  yeteneğini kaydet. SM-A055F ve SM-A055M sonuçlarını ayrı takip et.
- Magic Capsule, Magic Portal, Liquid Glass, AOD ve diğer MagicOS özellikleri
  için önce donör bileşen ve özellik bayraklarını incele. RAM/ZRAM, kare
  süreleri, CPU/GPU ve sıcaklık ölçümlerini aynı host koşullarında karşılaştır.

## Alternatif donör incelemesi

XMS v2.0 yayını HONOR Magic9 Pro Max, Android 17 ve MysticGSI tabanı
bildiriyor. Yayıncı POCO F5 kamera ve parmak izi uyarlamaları ile cihaz
yoğunluğu ayarlarını ayrıca belgeliyor. Google Drive 206 yanıtında dosya
adı `MAGICOS11-v.2.0-marble-17-GustyxPower.zip`, toplam boyut
4.884.589.000 bayt. Tam indirme isteği kota sayfası döndürüyor.
[Yayıncı bilgileri](https://xms-port.gustiadityamuzaky08.workers.dev/api/roms/magic-os-11-pocof5)
[Drive dosyası](https://drive.google.com/file/d/1tRUNWv8P77oS3-wETzcSs7EmnqwHEEA1/view)

ZIP64 dizini ve `images/super.img` başlangıcı byte-range ile okundu.
9.663.676.416 baytlık ham super imajının geçerli LP başlık ve tablo
özetleri, 1.048.576 ofsetinde 7.025.459.200 baytlık tek EXT4
`system_a` extent'i gösteriyor. LP tablosunda ayrıca `vendor_a`,
`vendor_dlkm_a` ve `odm_a` var. `product` ve `system_ext`
dosya ağacında bulunuyor. Okunan başlangıç bölgesinde bir `adb_keys`
dizin girdisi var. İmajın ADB yetkilendirmesi, init betikleri, cihaz
shim'leri ve classpath'i tam imaj üzerinde ayrı ayrı denetlenmeli.

Arşive erişildiğinde aşağıdaki çıkarıcı yalnızca `system_a` extent'ini
yazar. Arşiv ve çıkarılan imaj için SHA-256 hesaplar. MysticGSI'nin LP
başlık ve tablo doğrulamasını kullanır, EXT4 imzasını ve ZIP üyesinin
CRC'sini denetler. Kaynak özeti varsa `--sha256` ile karşılaştırılır.
Üretilen çıktı çevrimdışı analiz girdisidir. EXT4 dosya sisteminin
tam denetimi ile HONOR bileşenlerinin ABI ve güvenlik denetimleri sonraki
aşamadır.

```sh
python3 OneOS-source/scripts/extract-marble-magicos-system.py \
  --mysticgsi /absolute/path/MysticGSI \
  MAGICOS11-v.2.0-marble-17-GustyxPower.zip marble-system-a.ext4
```

Redmi Note 8 yayın sayfası ana ROM için bir GoFile klasörü, APatch
modülleri için ayrı bağlantılar veriyor. GoFile web sayfası erişilebilir
durumda, ancak API isteği arşiv listelemesi için token istiyor. ROM
arşivi ve SHA-256 değeri doğrulanamadı.
[Redmi Note 8 yayın sayfası](https://willowy-dieffenbachia-9633c9.netlify.app/)

### POCO F5 v1.0

Yayıncının v1.0 bağlantısı ayrı bir arşive gidiyor. HTTP 206 yanıtında
`MAGICOS11-marble-17-GustyxPower.zip` adı ve 5.219.106.912 baytlık
toplam boyut görüldü. Tam indirme, standart Drive onayından sonra
kota sayfası döndürdü. ZIP64 dizini ve `super.img` başlangıcı ayrı
isteklerle okunabildi. v1.0 LP başlık ve tablo özetleri doğrulandı.
`system_a`, 1.048.576 ofsetinde 7.025.459.200 baytlık tek EXT4
extent'i içeriyor. Xiaomi `vendor_a`, `vendor_dlkm_a` ve `odm_a`
bölümleri ayrı. Bu düzen mevcut sistem çıkarıcısı ile uyumlu.
Tam ZIP CRC ve SHA-256 değerleri ile imaj içindeki Android/SDK ve ELF
mimarisi henüz doğrulanmadı. Galaxy A05 açılış testi yapılmadı.
[v1.0 Drive dosyası](https://drive.google.com/file/d/1dqsPRsTsQBXdrWyOoAFjNnGyz8Cpb7gt/view)

## Alternatif donörler ve çevrimdışı A05 denetimi

| Aday | 6 Aralık 2026 durumu |
| --- | --- |
| HONOR Power2, SER-AN00 | HONOR, Dimensity 8500 Elite yongasını doğruluyor. Belirtilen SP9 paketi Gsmfixzone'da 9,78 GB olarak listeleniyor ve indirme oturum açmaya yönlendiriyor. İkinci katalog ücretli. [HONOR](https://www.honor.com/cn/phones/honor-power2/) · [Dosya kaydı](https://gsmfixzone.com/index.php?a=downloads&b=file&id=51827) · [İkinci katalog](https://www.full-repair-firmware.com/2026/02/firmware-ser-an00.html) |
| HONOR X80i, LNA-AN00 | SP3 sürümü cihaz raporunda var. Herkese açık Full OTA doğrulanamadı. [HONOR Club](https://club.honor.com/cn/thread-30543060-1-1.html) |
| Redmi Note 8/8T | Yayın nethunterdev ile user2168'i belirtiyor. GoFile'da `MagicOS11_v2.zip` kaydı görüldü. Bu ortamda tarayıcı indirmeyi URL protokolü nedeniyle engelledi. Açık ikinci ayna doğrulanamadı. [Proje sayfası](https://willowy-dieffenbachia-9633c9.netlify.app/) · [GoFile](https://gofile.io/d/2ARGBCyy) · [FiimeROM](https://mi.fiime.cn/FindROM/1016160.html) |
| HONOR Magic9, MLY-AN00 | HONOR, bu model için Android 17 tabanlı MagicOS 11'i doğruluyor. Açık Full OTA bulunamadı. [HONOR ürün sayfası](https://www.honor.com/cn/shop/product/10086099402227.html) |
| HONOR Magic9 Pro Max, WKL-AN10 | MysticGSI'nin SourceForge HONOR klasöründe bu Android 17 imajı bulunamadı. [SourceForge](https://sourceforge.net/projects/mystic-gsi-updates/files/Honor/) |

`scripts/a05-port-audit.py` ile aday imajı çevrimdışı incele. `--guest`
dizini, aynı imajdan çıkarılmış ve ayrı gerçek dizinlere ayrılmış `system`,
`system_ext` ve `product` içeriklerini alır. `--host` dizini A05 host'una
ait `vendor` ve varsa `odm` içeriklerini alır. Bu kaynak ağaçları
bağımsız girdilerdir. Operatör, aday ağaçların aynı imajdan geldiğini ve
host kopyasının hedef telefondaki ROM'u temsil ettiğini doğrulamalı.

```sh
python3 OneOS-source/scripts/a05-port-audit.py \
  --image candidate.ext4 --guest /work/guest --host /work/a05-host \
  --mysticgsi /work/MysticGSI --report /work/a05-audit.json \
  --available-bytes "$host_free_bytes" --data-bytes "$guest_data_bytes" \
  --overlay-bytes "$overlay_bytes" --allocation-block-size "$host_alloc_bytes" \
  --kernel "6.6.163:/work/a05-host-kernel.config"
```

- Kapasite hesabı ham imajı, veri bütçesini ve overlay bütçesini host
  dosya sistemi tahsis birimine ayrı ayrı yuvarlar. 4096 baytlık tahsis
  biriminde 7.025.459.200 baytlık marble imajının tek başına alt sınırı
  7.025.459.200 bayttır. Geçici dosyalar ve dosya sistemi ek yükü için
  gereken alan verilen bütçelere eklenmeli.
- HAL bildirimi ve iç içe arayüz kayıtları raporlanır. Gerçek AOSP
  `checkvintf` sağlandığında guest sistem yollarını A05'in vendor/odm
  yollarıyla karşılaştırır. SKU ve ilk API seviyesi gibi host özellikleri
  gerekiyorsa gerçek değerleri ayrı `--property NAME=VALUE` seçenekleriyle
  aktar. VINTF sonucu Binder çağrı davranışı veya SELinux policy testi değildir.
- ARM64 ELF raporu, MysticGSI'nin talimat taramasını ve ELF `DT_NEEDED`
  bağımlılıklarını kullanır. Eşleşmeler çalışma zamanı erişilebilirliğini
  göstermez. APEX arşivleri ayrıca listelenir. Namespace çözümlemesi ve
  APEX içindeki kütüphaneler için tam imaj analizi gerekir.
- `--build-overlays /work/new-overlays` açıkça verilirse ve temel denetimler
  geçerse mevcut `make-overlays.sh` yeni bir çıktı dizininde çalışır.
  Yama kalıpları veya DEX kontrolleri hata verirse işlem durur. Bu işlem
  OneOS profili yayınlamaz, telefon kullanmaz ve SELinux durumunu değiştirmez.

## HONOR Magic8 Pro BKQ-N49 geliştirici Beta 3

HONOR'un `W00059655` bağlantısı `oembeta3_Magic8 Pro_oversea.zip`
adında 8.111.248.927 baytlık bir arşiv sunuyor. ZIP64 dizininde
`Software/BKQ-N49 10.0.0.99(SP64C636E4R106P1).rar` ve HONOR'un kurulum
kılavuzu var. RAR içindeki `update_full_base.zip` A/B payload'ının
`system` bölümünde eski bölüm girdisi yok. 1.460 tam değiştirme işlemi
diske yazıldı ve bölüm SHA-256 değeri payload manifestiyle eşleşti.

- Çıktı: `bkq-n49-beta3-system.img`, ham EROFS, 3.061.841.920 bayt.
- Bölüm SHA-256:
  `5f2063fe3eab591ebde8544041d299684d56ed5ef13ac0953f87d4cb90099e35`.
- Çıkarılan `/system/build.prop` Android 17, SDK 37, `arm64-v8a`,
  yapı kimliği `CP21.260306.002` ve `System 11.0.0(049J)` bildiriyor.
  İç OTA metadata'sındaki `generic_a15` ve SDK 26 değerleri bununla
  çelişiyor. Sürüm tespiti için bölüm imajındaki özellikler kullanıldı.
- İmajda `HnLauncher6.apk`, HonorShare ve `com.hihonor.hnextservices.apex`
  bulundu. Bunlar HONOR'un sistem bileşenleri. Dış paket sürümü ve resmi
  geliştirici önizleme tanımı nedeniyle tam bir tüketici MagicOS 11
  dağıtımı doğrulanmış sayılmadı. `product_h`, `product`, `system_ext`,
  CUST ve preload bu taramanın kapsamına alınmadı.
- A05 denetim aracının bölümleri kullanılarak `app_process64`,
  `surfaceflinger`, `vold` ve `libandroid_runtime.so` AArch64 olarak
  doğrulandı. Dört örnekte taranan ISA örüntüleri görülmedi. İmajın tamamı
  ve APEX içeriği için Helio G85 uyumu bundan çıkarılamaz.
- Sistem VINTF ağacında 830 HAL bildirim girdisi, 355 benzersiz HAL adı
  var. Örneğin HONOR kamera ve fabrika servisleri ayrı manifest girdileri.
  A05 vendor/odm ile iki taraflı VINTF denetimi ve Enforcing cihaz testi
  henüz yapılmadı.
- HiView ve HiViewTunnel tanılama APK'ları toplam 5.225.103 bayt.
  Bunlar boyut analizi adayları. Sıkıştırılmış imajda tasarruf farklı
  olur ve bağımlılık denetimi gerektirir. İmajdan dosya çıkarılmadı.
  EROFS imajı yeniden paketlenmedi veya OneOS profiline eklenmedi.

[Resmi Beta 3 kılavuzu](https://developer.honor.com/en/docs/adaptation_guide/guides/android_17_beta_guide)
[HONOR duyurusu](https://www.honor.com/global/news/honor-magic8-pro-android17-beta3/)

### Çevrimdışı Beta 3 profili ve A05 girdileri

`images/honor-android17-beta3-a05.json` doğrulanmış EROFS imajını
boyut ve SHA-256 ile sabitler. Denetim aracı farklı bir imajı reddeder.
Bu profil çevrimdışı kullanım içindir ve başlatma yoluna kayıtlı değildir.
OneOS'un mevcut oturum değiştiricisi geçici olarak Permissive moda
geçtiği için bu yol Beta 3 ile Enforcing açılışına uygun değildir.

```sh
python3 OneOS-source/scripts/collect-a05-vintf.py /work/a05-host
python3 OneOS-source/scripts/a05-port-audit.py \
  --image /work/bkq-n49-beta3-system.img --guest /work/guest \
  --host /work/a05-host --host-facts /work/a05-host/host-facts.json \
  --mysticgsi /work/MysticGSI --report /work/a05-audit.json \
  --profile OneOS-source/docs/images/honor-android17-beta3-a05.json \
  --available-bytes "$host_free_bytes" --data-bytes "$guest_data_bytes" \
  --overlay-bytes "$overlay_bytes" --allocation-block-size "$host_alloc_bytes"
```

Toplayıcı, önceden yetkilendirilmiş ADB cihazından seçili sistem
özelliklerini, VINTF XML'lerini, okunabiliyorsa servis listelerini ve
kernel yapılandırmasını alır. Rapor host kütüphanelerini içermez.
Elf bağımlılıklarını host dosyalarıyla karşılaştırmak için aynı ROM'un
`vendor/lib64`, `vendor/lib` ve varsa ODM eşlerini ayrıca denetim
ağacına yerleştir. VINTF komutu için AOSP `checkvintf` gerekir.

### Donör tarafında görülen donanım bağımlılıkları

| Alan | Donör verisi ve A05 doğrulaması |
| --- | --- |
| Kamera | Android camera provider ile HONOR kamera ve JPEG uzantıları görünüyor. `libandroid_runtime.so` HONOR JPEG HAL'ına bağlı. A05 provider ABI'si ve HONOR çağrılarının geri dönüş davranışı karşılaştırılmalı. |
| Sensörler | Android, HONOR motion/sensors ve QTI kalibrasyon bildirimleri var. Android sensör HAL'ıyla olay biçimi ve çağrı yolları doğrulanmalı. |
| RIL | Standart AIDL radyo arayüzleri ve HONOR radyo uzantıları bildiriliyor. A05'te modem, SIM, veri, ses ve mesaj arayüzleri ayrı karşılaştırılmalı. |
| IMS | QTI/Qualcomm IMS bildirimleri var. Host bildirimi ve operatör testi olmadan IMS desteği açık sayılmaz. |
| Ses | Android audio core/effect ve HONOR uzak ses arayüzleri var. A05 audio policy ve servis örnekleri karşılaştırılmalı. |
| Wi-Fi | Android supplicant/hostapd yanında HONOR ve QTI uzantıları bildiriliyor. A05'in gerçekten sunduğu örnekler ile karşılaştırılmalı. |
| Bluetooth | Android Bluetooth ve ses servislerinin yanı sıra QTI/HONOR uzantıları bildiriliyor. Host sesi ve kontrolcü ayrı doğrulanmalı. |
| Parmak izi | Android, HONOR ve QTI bildirimleri var. A05 üzerinde sensör ve servis kanıtı bekleniyor. |
| GPU | SurfaceFlinger standart HIDL/AIDL composer yanında HONOR hwdisplay, hwcinterface ve Pixelworks kitaplıklarını yüklüyor. Host Mali-G52 kullanıcı alanı ve composer ile ABI uyumu incelenmeli. |

Sistem EROFS süperbloğu 2.681.135.104 baytlık dosya sistemi bildiriyor.
Ham bölüm 3.061.841.920 bayt. Arada 380.706.816 bayt bulunuyor ve bölüm
sonunda AVB footer mevcut. Bölüm doğrulaması bu tam girdiyi kapsıyor.
OneOS için bağımsız bir imaj üretildiğinde boyut yeniden ölçülmeli.

### Beta 3 tamamlanan ek sistem bölümleri

| Bölüm | Boyut (bayt) | OTA manifestiyle eşleşen SHA-256 |
| --- | ---: | --- |
| `system_ext` | 134.217.728 | `beb491eac13d74c3056b1570369c75d571379dbe387f361d46e7cfe61ea2041c` |
| `product` | 33.554.432 | `6e035d01dc4fea4c8ca53562eed0fe3929b50330eff1bfc8c8be69257372ae37` |

Bu iki bölüm de ham EROFS. `product_h` (2.340.421.632 bayt), `preas`
(1.807.745.024 bayt) ve `cust` (92.274.688 bayt) manifestte listelendi.
İçerikleri çıkarılmadı. Başlatma için hangilerinin gerekli olduğu
framework ve bölgesel paket bağımlılıklarıyla doğrulanmalı.

- `SystemUIOversea.apk` sistem bölümünde, 60.012.907 bayt ve dört DEX.
  Taranan paket listesinde yerleşik JNI kütüphanesi görülmedi.
- Boot classpath içinde `framework-magic.jar`, `hnTelephony-common.jar`,
  `hnIms-common.jar` ve diğer HONOR girdileri bulunuyor. SystemServer
  classpath `services.jar`, `services-magic.jar`, `hncustservices.jar`,
  `hnWifiEnhance.jar` ve konum sağlayıcısını listeliyor.
- `system_ext` içinde QtiTelephonyService, qccsyshal, Sigma Miracast
  servisleri ve init tanımları var. `product` içinde QTI qvirt
  manifesti var. Bu paket, servis ve izin girdileri A05 host ABI'sine
  göre denetlenmeli. Salt metin eşleşmesiyle servis devre dışı
  bırakılmamalı ve eşdeğer olmayan Binder arayüzü koyulmamalı.
- İki Qualcomm SystemUI shader önbelleği toplam 8.294.252 bayt.
  Mali için ayrıştırılabilecek adaylar. Kaldırılmaları, SystemUI'nin
  önbellek yokken davranışı ve uyumlu grafik yolu doğrulandıktan
  sonra denenebilir.

### A05 için ilk sistem değişikliği

`scripts/build-honor-beta3-system-ext.py` OTA SHA-256 ile sabitlenen
`system_ext` imajından yalnızca iki Qualcomm SystemUI shader önbelleğini
çıkarır ve geri kalan dosya ağacını EROFS olarak yeniden derler. Araç
yeniden çıkarılan imajda kalan dosyaların içeriğini, symlink hedeflerini,
görünen sahiplik/izin ve SELinux etiketlerini karşılaştırır. Diğer
Qualcomm servisleri ve kütüphaneleri gerçek A05 ABI karşılaştırmasını
bekler. Çıktı OneOS misafir analizi içindir. Orijinal AVB imzalı OTA
bölümünün yerine fiziksel cihaza yazılmamalı.

Yerel çıktı 69.595.136 bayt. Aynı araçlarla önbellekler korunarak yeniden
paketlenen kontrol imajı 70.819.840 bayt. Önbellek değişikliğinin net
kazancı 1.224.704 bayt. İki bağımsız derleme bayt düzeyinde eşleşti.

`ONEOS_REQUIRE_ENFORCING=1` isteyen oturumlar, mevcut geçici Permissive
başlatma ve geri dönüş yoluna girmeden reddedilir. Gerçek A05 politika
ve vendor/ODM kanıtı olmadan Beta 3 başlatma kaydı açılmaz.

### HONOR SurfaceFlinger composer uyarlaması

Beta 3 SurfaceFlinger içinde standart AIDL Composer3 arayüzü alındıktan
sonra Qualcomm'a özel `IQtiComposer3Client` uzantısı sorgulanıyor.
`make-overlays.sh` bu HONOR ikilisini tam SHA-256 ile tanır ve
`0x513850` konumundaki koşullu dalı, mevcut uzantı-yok yoluna koşulsuz
dal olarak değiştirir. Standart Composer3 arayüzü için kod korunur.
Yamanın yalnızca dört baytı değiştirdiği ve başka bir imajı reddettiği
çevrimdışı doğrulandı. Bu değişiklik A05 composer servisinin mevcut
olduğunu veya SurfaceFlinger'ın cihazda çalıştığını kanıtlamaz.

### A05 açık vendor referansı ve birleşik çıktı

Açık A05 cihaz ağacının `ed3cdae6` ve vendor ağacının `17615a02`
revizyonları incelendi. Vendor, AIDL Composer3 `IComposer/default`
sürüm 3, MediaTek AIDL Audio Core `IModule/default` ve Bluetooth Audio
`IBluetoothAudioProviderFactory/default` bildiriyor. HONOR ikilisi
Composer3 V5 istemci kitaplığını kullanıyor. Standart servis adı ortak,
ancak yöntem sürümü, Binder çağrıları ve gerçek YAAP çalışma zamanı
ayrıca doğrulanmalı. Bunlar Lineage 24 kaynak referanslarıdır.
[Cihaz ağacı](https://github.com/samsung-a05m/android_device_samsung_a05m/tree/ed3cdae6f77bbc0b13834cd8fce208a74a2e768f)
[Vendor composer bildirimi](https://github.com/samsung-a05m/android_vendor_samsung_a05m/blob/17615a0221f0291d7f7ffad908f34df5c9021040/proprietary/vendor/etc/vintf/manifest/manifest_hwcomposer.xml)

`scripts/build-honor-beta3-combined.py`, sabitlenmiş üç imajı ve yamalı
SurfaceFlinger'ı tek EROFS içinde hazırlar. Donör vendor/ODM içeriğini almaz.
Başarı halinde tekrar çıkarılan SurfaceFlinger'ın özetini, üç bölümün
yollarını ve hariç tutulan dosyaları kontrol eder. Çıktı dizini çalışma
ağacını ve imajı aynı anda barındıracak boş alana sahip olmalıdır.
Bu ortamda akışlı EROFS derlemesi 4,9 GiB geçici alanı doldurdu.

Birleşik EROFS derlemesi, çalışma ağacı ile çıktı dizini ayrı hacimlere
alınınca tamamlandı. `system`, `system_ext` ve `product` yolları ve
yeniden çıkarılan yamalı SurfaceFlinger doğrulandı. Boyut 2.756.206.592
bayt. SHA-256:
`829516647698a2f1fd5ce1e80950278f3c0fb1f694a22e23e0400faf9c6becd8`.

A05 Android 17'de Ayarlar > Experimental altında HONOR profil durumu
görünüyor. GitHub Actions koşusu 47782835485 Full/Probe APK derlemesi ve
imza doğrulamasını tamamladı. İmaj APK içine gömülmedi. Mevcut
başlatıcının Enforcing ön koşulu hâlâ oturumu durdurur. İmaj cihazda
başlatılmadı.

### Composer3 V3 ve V5

Android 17 AIDL tanımlarında `IComposer` servis arayüzü aynı. V3–V5
arasında `IComposerClient` için `getMaxLayerPictureProfiles`,
`startHdcpNegotiation`, `getLuts` ve `getDisplayKnownVsyncSample`
eklenmiş. HDCP callback'i ile komut ve sonuç parcel alanları da değişiyor.
AOSP, modeset komutunu V5 ve ilgili capability ile sınırlar ve V5 altı
bilinen vsync örneğini UNSUPPORTED döndürür. Bu kaynak davranışının
kapalı HONOR ikilisinde bire bir bulunduğu doğrulanmadı.
[AOSP Android 17 HAL](https://android.googlesource.com/platform/hardware/interfaces/+/refs/heads/android17-release/graphics/composer/aidl/)
[AOSP Android 17 SurfaceFlinger](https://android.googlesource.com/platform/frameworks/native/+/refs/heads/android17-release/services/surfaceflinger/DisplayHardware/AidlComposerHal.cpp)

Çevrimdışı denetim raporu artık vendor/ODM içindeki standart
`IComposer/default` bildirimlerini ayrı kaydediyor. Çalışma zamanı
Binder arayüz sürümü, capability yanıtları ve SELinux erişimi A05'te
doğrulanmalı. Mevcut Qualcomm uzantısı fallback'i dışında ikiliye yeni
Composer3 değişikliği uygulanmadı.

### Composer3 V3 imajı ve uygulama doğrulaması

`scripts/patch-honor-beta3-composer-v3.py`, yukarıda doğrulanan birleşik
imajı girdi olarak kullanır. Girdi EROFS ve SurfaceFlinger özetleri eşleşirse
yalnızca iki LZ4 kümesini yeniden oluşturur. V3'te yer almayan dört yöntemin
girişinde HAL çağrısı yapmadan `EX_UNSUPPORTED` döndürür. Temel Composer3
işlevleri, Qualcomm uzantısı fallback'i, EROFS metadata'sı ve SELinux
etiketleri korunur. Bu sabit V3 hedefi için donör V5 ikilisinin uyarlamasıdır.
Fiziksel cihaz üzerinde Binder çağrıları ve Mali-G52 çizimi doğrulanmadı.

Çıktı 2.756.206.592 bayt ve SHA-256 özeti
`3bd751b920fb49b2c7be790c5ec25fef1a0d4d948c2177b73de46eb79aa19182`.
`fsck.erofs --extract` tüm dosyaları doğruladı. EROFS içinden yeniden
okunan SurfaceFlinger özeti
`cb00610262cace6a7c0ec95a899d08472b9562a79c224790f3e0497a021a266f`.

Full APK, aynı profil JSON'unu içerir. Android 17 Galaxy A05'te deneysel
HONOR satırı, yerel bir EROFS'u dosya seçiciyle açıp boyut ve SHA-256 kontrolü
yapar. Bu işlem imajı kopyalamaz veya bağlamaz. Enforcing başlatma ve geri
dönüş için cihaz üzerinde politika ve servis doğrulaması gerektiğinden
başlatma kapalıdır.
