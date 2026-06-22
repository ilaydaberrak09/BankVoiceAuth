# BankVoiceAuth - Bank Voice Authentication System

Modern bankacılık için ses biyometrik doğrulama sistemi. FastAPI, PostgreSQL ve Docker ile geliştirilmiştir.

## 🚀 Özellikler

- **Ses Biyometrik Doğrulama**: MFCC özellik çıkarımı ve cosine similarity ile ses doğrulama
- **OTP Fallback**: Ses doğrulama başarısız olursa email ile OTP gönderimi
- **Para Transferi**: 1000 TL altı direkt onay, 1000 TL üzeri ses doğrulama
- **Interactive CLI**: Kullanıcı dostu komut satırı arayüzü
- **Docker Support**: Kolay kurulum ve dağıtım

## 📋 Sistem Gereksinimleri

- Python 3.8+
- Docker & Docker Compose
- PostgreSQL
- Mikrofon erişimi

## 🛠️ Kurulum

### 1. Projeyi klonlayın
```bash
git clone <repository-url>
cd BankVoiceAuth
```

### 2. Sanal ortam oluşturun
```bash
python -m venv venv
source venv/Scripts/activate  # Windows
# veya
source venv/bin/activate      # Linux/Mac
```

### 3. Bağımlılıkları yükleyin
```bash
pip install -r requirements.txt
```

### 4. Gmail SMTP ayarları
```bash
export GMAIL_USERNAME="your-email@gmail.com"
export GMAIL_APP_PASSWORD="your-app-password"
```

## 🚀 Kullanım

### 1. Sunucuyu başlatın
```bash
cd src
python api_server.py
```

### 2. CLI Client'ı çalıştırın
```bash
cd ~/Desktop/BankVoiceAuth
python cli_client.py
```

## 📱 Test Senaryoları

### Senaryo 1: Yeni Kullanıcı Kaydı
1. **Ad Soyad**: İsim girin
2. **Telefon**: Telefon numarası girin
3. **Email**: Email adresi girin
4. **Ses Kaydı**: "Merhaba ben (adınızı söyleyin)" cümlesini söyleyin (10 saniye)

### Senaryo 2: Para Transferi (1000 TL Altı)
- **Tutar**: 500 TL
- **Sonuç**: Direkt onay, ses doğrulama gerekmez

### Senaryo 3: Para Transferi (1000 TL Üzeri)
- **Tutar**: 1500 TL
- **Ses Doğrulama**: "Merhaba ben (adınızı söyleyin)" cümlesini söyleyin
- **Başarılı**: İşlem onaylanır
- **Başarısız**: OTP kodu email ile gönderilir

### Senaryo 4: OTP Doğrulama
- **OTP Kodu**: Email'den gelen 6 haneli kodu girin
- **3 Hak**: Yanlış girerseniz 3 kez deneme hakkınız var
- **Başarılı**: İşlem onaylanır
- **Başarısız**: İşlem iptal edilir

## 🔧 API Endpoints

### Kullanıcı İşlemleri
- `POST /users/register` - Yeni kullanıcı kaydı
- `GET /users` - Tüm kullanıcıları listele
- `PUT /users/{user_id}` - Kullanıcı güncelle
- `DELETE /users/{user_id}` - Kullanıcı sil

### Ses İşlemleri
- `POST /voice/enroll` - Ses kaydı al
- `POST /voice/verify` - Ses doğrulama

### OTP İşlemleri
- `POST /otp/send` - OTP kodu gönder
- `POST /otp/verify-interactive` - OTP doğrulama (3 hak)

## 📁 Proje Yapısı

```
BankVoiceAuth/
├── src/
│   ├── api_server.py          # FastAPI ana sunucu
│   ├── database.py            # SQLAlchemy modelleri
│   ├── email_otp.py           # Email OTP sistemi
│   ├── extract_mfcc.py        # MFCC özellik çıkarımı
│   ├── record_audio.py        # Ses kaydı
│   └── voice_match.py         # Ses eşleştirme
├── cli_client.py              # CLI client
├── docker-compose.yml         # Docker yapılandırması
├── requirements.txt           # Python bağımlılıkları
└── README.md                  # Bu dosya
```

## 🐳 Docker ile Çalıştırma

```bash
# Tüm servisleri başlat
docker-compose up -d

# Logları görüntüle
docker-compose logs -f

# Servisleri durdur
docker-compose down
```

## 🔍 Ses Doğrulama Teknik Detayları

- **MFCC Özellik Çıkarımı**: 13 katsayı, 25ms pencere, 10ms örtüşme
- **Cosine Similarity**: En yüksek benzerlik skoru alınır
- **Threshold**: 0.999999 (çok sıkı kontrol)
- **Kalite Kontrolü**: SNR, clipping oranı kontrolü

## 📧 Email OTP Sistemi

- **Gmail SMTP**: smtp.gmail.com:587
- **6 Haneli Kod**: Rastgele sayısal kod
- **3 Deneme Hakkı**: Yanlış girilirse 3 kez deneme
- **30 Dakika Geçerlilik**: Kod 30 dakika sonra geçersiz olur

## 🚨 Hata Yönetimi

- **Database Bağlantı Hataları**: Otomatik yeniden bağlanma
- **Ses Kayıt Hataları**: Mikrofon erişim kontrolü
- **Email Gönderim Hataları**: SMTP ayar kontrolü
- **OTP Doğrulama Hataları**: Deneme sayısı takibi

## 📝 Geliştirme Notları

- **Threshold Ayarı**: `src/api_server.py` dosyasında `threshold` değerini değiştirin
- **Email Ayarları**: `docker-compose.yml` dosyasında Gmail bilgilerini güncelleyin
- **Database**: PostgreSQL kullanılıyor, veriler kalıcı olarak saklanıyor

## 🤝 Katkıda Bulunma

1. Fork yapın
2. Feature branch oluşturun (`git checkout -b feature/amazing-feature`)
3. Commit yapın (`git commit -m 'Add amazing feature'`)
4. Push yapın (`git push origin feature/amazing-feature`)
5. Pull Request oluşturun

## 📄 Lisans

Bu proje MIT lisansı altında lisanslanmıştır.

## 🆘 Destek

Sorunlar için GitHub Issues kullanın veya email gönderin.

---

**BankVoiceAuth** - Modern bankacılık için güvenli ses doğrulama sistemi 🏦🎤