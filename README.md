# Envanter Botu

Ekran görüntüsünden envanterin durumunu okur. Her **3 dakikada bir** (süreyi dakika olarak değiştirebilirsin, örn. 5):

1. Envanter kapalıysa açar (tuş ya da fare tıklaması, kaydettiğin gibi).
2. Slotların dolu/boş olduğuna bakar.
3. **Dolu değilse hiçbir şey yapmaz**, genie'ye dokunmaz, farm devam eder
   (botun açtığı envanteri kapatır).
4. **Doluysa**: genie'yi durdurur → VIP çantayı açar → dolu slotlara
   **sağ tıklar** (item VIP'e gider, adet penceresi çıkarsa 9999 yazıp onaylar)
   → çantaları kapatır → durdurmadan **en az 60 sn sonra** genie'yi tekrar başlatır.

Genie sadece temizlik gerektiğinde durdurulur, bu yüzden gereksiz yere 1 dakika
beklemek zorunda kalmazsın. Bekleme sırasında ekranda "Envanter: ACIK/kapali"
bilgisi canlı güncellenir.

## GitHub'da exe derleme

1. Repoya tüm dosyaları yükle (`.github/workflows/build.yml` dahil).
2. **Actions** > "Build EXE" çalışır (çalışmazsa "Run workflow").
3. Yeşil tik çıkınca **Artifacts** > `KnightFarmBot` zip'ini indir, içinden exe çıkar.

## Kurulum (sırayla)

1. **Kayıtlar**: her satırda **Kaydet**'e bas, oyunda butona tıkla ya da tuşa bas.
   - Genie DURDUR, Envanteri AÇ/KAPAT, VIP çantayı AÇ, VIP çantayı KAPAT, Genie BAŞLAT:
     tıkla ya da tuşa bas, hangisini yaparsan o kaydedilir.
   - Envanter ACIK kontrol noktası: envanter açıkken pencerenin düz bir yeri.
   - Sol üst ve sağ alt slot: fareyi slotun ortasına getirip tıkla ya da bir tuşa
     bas (Shift gibi, eşyaya yanlışlıkla tıklamamak için).
   - **VIP (Warehouse) penceresi açıkken** çantanın slotları **başka yerde** görünür
     (çanta o pencerenin içine taşınır). Bu yüzden VIP'i aç ve **"SOL UST / SAG ALT slot
     (VIP ACIKKEN)"** satırlarını o hâlde ayrıca kaydet. Sağ tıklamalar bu konumlara yapılır.
   - **VIP (Warehouse) ACIK kontrol noktası:** VIP açıkken pencerenin başlık çubuğunda
     ("Warehouse" yazısından uzak) düz bir yer. Envanter başlığı artık görünmediği için
     bot VIP açıkken bu noktaya bakar.
   - Adet penceresi Tamam (opsiyonel): pencere açıkken.
2. Her satırı **Dene** ile kontrol et.
3. Izgara boyutunu (sütun x satır) gir, **KALACAK slotları yeşil yap**.
4. **Kalibrasyon**: envanteri aç, kalacak slotlar dışındaki tüm slotları boşalt,
   "Bos slotlari ogren" butonuna bas. Bot her slotun boş halini ezberler.
5. **Envanteri tara (test)**: bazı slotları doldurup tara. Dolu slotların
   doğru bulunduğunu gör. (İstersen VIP açıkken de kalibrasyon yap; yaparsan bot
   temizlik sonrası VIP görünümünde tekrar bakıp kontrol eder.) Yanlışsa "Dolu algılama hassasiyeti" değerini değiştir
   (küçük sayı = daha hassas).
6. **Bos sayisi** eşiği varsayılan 0: atılacak slotların hepsi dolunca temizler.
   2 yaparsan 2 boş slot kalınca temizler.
7. **Bir Kez Calistir** ile tek tur dene, sonra **F8** ile başlat.

## Güvenlik

- Envanter kapalıyken sağ tık atılmaz (dünyaya tıklamamak için). Her sağ tıktan
  önce envanterin açık olduğu kontrol edilir.
- Envanter açılamazsa tur atlanır, hiçbir şeye dokunulmaz.
- Temizlik sonrası envanter hâlâ doluysa (VIP dolu olabilir) bu bir hata sayılır.
  Üst üste 2 hatada bot durur ve bip sesi çalar.
- Genie durdurulduysa hata olsa bile süre dolunca tekrar başlatılır.
- **F8** ile durdur. Fareyi ekranın **sol üst köşesine** götürmek de anında durdurur.

## Not

Piksel okuma, oyun tam ekran (exclusive) modundaysa çalışmayabilir. Oyunu
pencereli ya da çerçevesiz tam ekran modunda aç. Çoğu çok oyunculu oyunda
otomasyon yazılımı kullanım şartlarına aykırıdır ve hesap cezasına yol açabilir;
oyunun koruma sistemi yapay tuş/tıklamaları engelliyorsa bu yöntem çalışmaz.
Kullanım senin sorumluluğundadır.
