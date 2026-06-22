#!/usr/bin/env python3
"""
BankVoiceAuth CLI Client
Interaktif OTP doğrulama ve para transferi için CLI client
"""

import requests
import json
import sys
from typing import Dict, Any

BASE_URL = "http://localhost:8000"

class BankVoiceAuthClient:
    def __init__(self, base_url: str = BASE_URL):
        self.base_url = base_url
        self.session = requests.Session()
    
    def register_user(self, name: str, phone: str, email: str) -> Dict[str, Any]:
        """Kullanıcı kaydı"""
        data = {
            "name": name,
            "phone": phone,
            "email": email,
            "phrase": "Merhaba ben (adınızı söyleyin)",
            "duration": 10
        }
        
        response = self.session.post(f"{self.base_url}/users/register", data=data)
        response.raise_for_status()
        return response.json()
    
    def send_otp(self, user_id: int, email: str) -> Dict[str, Any]:
        """OTP kodu gönder"""
        data = {
            "user_id": user_id,
            "email": email
        }
        
        response = self.session.post(f"{self.base_url}/otp/send", data=data)
        response.raise_for_status()
        return response.json()
    
    def verify_otp_interactive(self, user_id: int, code: str) -> Dict[str, Any]:
        """Interaktif OTP doğrulama"""
        data = {
            "user_id": str(user_id),
            "code": code
        }
        
        response = self.session.post(f"{self.base_url}/otp/verify-interactive", json=data)
        response.raise_for_status()
        return response.json()
    
    def transfer_money(self, user_id: int, amount: float, recipient_account: str, phrase: str = "Merhaba ben [ADINIZ]") -> Dict[str, Any]:
        """Para transferi"""
        data = {
            "user_id": user_id,
            "amount": amount,
            "recipient_account": recipient_account,
            "phrase": phrase
        }
        
        response = self.session.post(f"{self.base_url}/voice/verify", data=data)
        response.raise_for_status()
        return response.json()

def interactive_otp_verification(client: BankVoiceAuthClient, user_id: int, email: str):
    """Interaktif OTP doğrulama süreci"""
    print(f"\n📧 OTP kodu {email} adresine gönderiliyor...")
    
    # OTP gönder
    try:
        otp_response = client.send_otp(user_id, email)
        print(f"✅ {otp_response['message']}")
    except requests.exceptions.RequestException as e:
        print(f"❌ OTP gönderim hatası: {e}")
        return False
    
    # Interaktif doğrulama
    max_attempts = 3
    attempt = 0
    
    while attempt < max_attempts:
        try:
            # Kullanıcıdan OTP kodu al
            if attempt == 0:
                print(f"\n🔐 OTP kodunu giriniz:")
            else:
                remaining = max_attempts - attempt
                print(f"\n🔐 OTP kodunu giriniz (Kalan hak: {remaining}):")
            
            otp_code = input("> ").strip()
            
            if not otp_code:
                print("❌ OTP kodu boş olamaz!")
                attempt += 1
                continue
            
            # OTP doğrula
            verify_response = client.verify_otp_interactive(user_id, otp_code)
            
            if verify_response["status"] == "success":
                print(f"✅ {verify_response['message']}")
                return True
            elif verify_response["status"] == "retry":
                print(f"❌ {verify_response['message']}")
                attempt += 1
            elif verify_response["status"] == "error":
                print(f"❌ {verify_response['message']}")
                return False
                
        except requests.exceptions.RequestException as e:
            print(f"❌ Doğrulama hatası: {e}")
            attempt += 1
        except KeyboardInterrupt:
            print("\n\n⏹️  İşlem iptal edildi.")
            return False
    
    print(f"\n❌ Maksimum deneme hakkı ({max_attempts}) aşıldı. İşlem iptal edildi.")
    return False

def enroll_with_voice(client, user_id, phrase="Merhaba ben (adınızı söyleyin)", duration=10):
    """Ses kaydı ile kullanıcı kaydı"""
    print(f"\n🎤 Lütfen şu cümleyi söyleyin: '{phrase}'")
    print(f"⏱️  {duration} saniye kayıt başlıyor...")
    print("🔴 KAYIT BAŞLADI - Konuşun!")
    
    try:
        response = client.session.post(f"{client.base_url}/voice/enroll", data={
            "user_id": user_id,
            "duration": duration,
            "phrase": phrase,
            "samples": 1
        })
        response.raise_for_status()
        result = response.json()
        print("✅ 10 saniyelik ses kaydı tamamlandı ve kaydedildi.")
        return result
    except requests.exceptions.RequestException as e:
        print(f"❌ Ses kaydı hatası: {e}")
        return None

def transfer_voice_first_then_otp(client, user_id, amount, recipient, email, phrase="Merhaba ben (adınızı söyleyin)"):
    """Ses doğrulama önce, başarısızsa OTP"""
    if amount < 1000:
        # Eşik altı tutar - ses doğrulama gerekmez
        try:
            response = client.session.post(f"{client.base_url}/voice/verify", data={
                "user_id": user_id,
                "amount": amount,
                "recipient_account": recipient,
                "phrase": phrase
            })
            response.raise_for_status()
            result = response.json()
            print(f"✅ {result['message']}")
            print(f"💳 İşlem ID: {result['transaction_id']}")
            return True
        except requests.exceptions.RequestException as e:
            print(f"❌ Transfer hatası: {e}")
            return False

    # 1) Ses doğrulama denemesi
    print(f"\n🎤 Lütfen şu cümleyi söyleyin: '{phrase}'")
    print("⏱️  10 saniye kayıt başlıyor...")
    print("🔴 KAYIT BAŞLADI - Konuşun!")
    
    try:
        vr = client.session.post(f"{client.base_url}/voice/verify", data={
            "user_id": user_id,
            "amount": amount,
            "recipient_account": recipient,
            "phrase": phrase
        })
        vr.raise_for_status()
        v = vr.json()
        
        if v.get("status") == "success":
            print("✅ Ses doğrulama başarılı. İşlem onaylandı.")
            print(f"💳 İşlem ID: {v.get('transaction_id', 'N/A')}")
            return True
        
        print("❌ Ses doğrulama başarısız. OTP gerekli.")
        
        # 2) OTP akışı
        print(f"\n📧 OTP kodu {email} adresine gönderiliyor...")
        client.session.post(f"{client.base_url}/otp/send", data={"user_id": user_id, "email": email}).raise_for_status()
        print("✅ OTP kodu email ile gönderildi")
        
        for left in [3, 2, 1]:
            code = input(f"🔐 OTP kodunu giriniz (Kalan hak: {left}): ").strip()
            resp = client.session.post(f"{client.base_url}/otp/verify-interactive", json={"user_id": str(user_id), "code": code}).json()
            if resp.get("status") == "success":
                print("✅ OTP doğrulama başarılı. İşlem onaylandı.")
                return True
            elif resp.get("status") == "retry":
                print(resp.get("message"))
            else:
                print(resp.get("message"))
                return False
        
        print("❌ Maksimum deneme hakkı aşıldı. İşlem iptal edildi.")
        return False
        
    except requests.exceptions.RequestException as e:
        print(f"❌ Transfer hatası: {e}")
        return False

def main():
    """Ana program"""
    print("🏦 BankVoiceAuth CLI Client")
    print("=" * 40)
    
    client = BankVoiceAuthClient()
    
    try:
        # Mevcut kullanıcı ile para transferi
        print("\n💰 Mevcut kullanıcı ile para transferi:")
        user_id = int(input("Kullanıcı ID (örn: 8): ").strip())
        amount = float(input("Tutar (TL): "))
        recipient = input("Alıcı hesap: ").strip()
        email = input("Email: ").strip()
        
        if not all([user_id, amount, recipient, email]):
            print("❌ Tüm alanlar doldurulmalıdır!")
            return
        
        # Transfer işlemi (ses doğrulama önce, başarısızsa OTP)
        success = transfer_voice_first_then_otp(client, user_id, amount, recipient, email)
        
        if success:
            print("✅ Para transferi başarıyla tamamlandı!")
        else:
            print("❌ Para transferi iptal edildi.")
    
    except KeyboardInterrupt:
        print("\n\n⏹️  Program sonlandırıldı.")
    except Exception as e:
        print(f"❌ Beklenmeyen hata: {e}")

if __name__ == "__main__":
    main()
