# 🏦 BankVoiceAuth - C# Bankacılık Uygulaması

Bu C# uygulaması, Python FastAPI server ile iletişim kurarak ses biyometrisi tabanlı bankacılık işlemlerini gerçekleştirir.

## 🚀 Özellikler

- 👤 **Müşteri Kaydı**: Yeni müşteri kaydı
- 🎤 **Ses Biyometrisi**: Ses biyometrisi enrollment
- 🔍 **Ses Doğrulama**: Transfer öncesi ses kontrolü
- 🔐 **Güvenlik Kodu**: TOTP ve SMS doğrulama
- 💰 **Para Transferi**: Transfer istekleri
- 📊 **Müşteri Durumu**: Müşteri bilgileri ve ses kayıt durumu
- 🏥 **Sistem Kontrolü**: Server durumu kontrolü

## 📋 Gereksinimler

- .NET 8.0 SDK
- Python FastAPI server çalışıyor olmalı (port 8000)
- Internet bağlantısı (NuGet paketleri için)

## 🛠️ Kurulum

1. **Proje dizinine gidin:**
   ```bash
   cd BankingApp
   ```

2. **Bağımlılıkları yükleyin:**
   ```bash
   dotnet restore
   ```

3. **Uygulamayı çalıştırın:**
   ```bash
   dotnet run
   ```

## 🔧 Kullanım

### Ana Menü Seçenekleri:

1. **👤 Yeni Kullanıcı Kaydı**
   - Kullanıcı ID, telefon ve e-posta bilgileri
   - API'ye POST request gönderir

2. **🎤 Ses Kaydı (Enrollment)**
   - Kullanıcı ID, kayıt süresi ve örnek sayısı
   - Ses kayıt dizinleri oluşturur

3. **🔍 Ses Doğrulama**
   - Kullanıcı ID, tutar ve OTP sağlayıcı
   - 1000 TL üzeri işlemlerde ses doğrulama gerekli

4. **🔐 OTP Doğrulama**
   - Kullanıcı ID, OTP kodu ve sağlayıcı
   - TOTP veya SMS doğrulama

5. **💰 Para Transfer İsteği**
   - Kullanıcı ID, tutar, alıcı hesap
   - Transfer isteği gönderir

6. **📊 Kullanıcı Durumu**
   - Kullanıcı ID ile durum sorgulama
   - Ses kayıt durumu ve bilgileri

7. **🏥 API Sağlık Kontrolü**
   - FastAPI server durumu kontrolü
   - Bağlantı testi

## 🌐 API Endpoints

Uygulama şu API endpoint'leri ile iletişim kurar:

- `POST /users/register` - Kullanıcı kaydı
- `POST /voice/enroll` - Ses kaydı
- `POST /voice/verify` - Ses doğrulama
- `POST /otp/verify` - OTP doğrulama
- `POST /transfer/request` - Transfer isteği
- `GET /users/{user_id}/status` - Kullanıcı durumu
- `GET /health` - API sağlık kontrolü

## 🔗 Bağlantı

- **API Base URL**: `http://127.0.0.1:8000`
- **Swagger UI**: `http://127.0.0.1:8000/docs`
- **Health Check**: `http://127.0.0.1:8000/health`

## 📁 Proje Yapısı

```
BankingApp/
├── Program.cs          # Ana program dosyası
├── BankingApp.csproj   # C# proje dosyası
└── README.md           # Bu dosya
```

## 🚨 Hata Ayıklama

- **API Bağlantı Hatası**: Python server'ın çalıştığından emin olun
- **Port 8000**: Server'ın 8000 portunda çalıştığını kontrol edin
- **Firewall**: Windows Firewall'da port 8000'i açın

## 🔮 Gelecek Özellikler

- [ ] Windows Forms GUI
- [ ] WPF Desktop Uygulaması
- [ ] Blazor Web Uygulaması
- [ ] Azure Functions entegrasyonu
- [ ] Gerçek bankacılık API entegrasyonu

## 📞 Destek

Herhangi bir sorun yaşarsanız:
1. API server'ın çalıştığını kontrol edin
2. Port 8000'in açık olduğunu kontrol edin
3. Console hata mesajlarını okuyun

---

**BankVoiceAuth Team** 🚀
