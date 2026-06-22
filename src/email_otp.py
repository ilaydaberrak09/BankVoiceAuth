"""
Email OTP System for BankVoiceAuth
Gmail SMTP ile ücretsiz OTP gönderimi
"""

import smtplib
import random
import string
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime, timedelta
from typing import Optional
import os
from dotenv import load_dotenv

load_dotenv("src/.env")

# Gmail SMTP ayarları
SMTP_SERVER = "smtp.gmail.com"
SMTP_PORT = 587
SMTP_USERNAME = os.getenv("GMAIL_USERNAME", "your-email@gmail.com")
SMTP_PASSWORD = os.getenv("GMAIL_APP_PASSWORD", "your-app-password")

def generate_otp_code(length: int = 6) -> str:
    """6 haneli OTP kodu oluştur"""
    return ''.join(random.choices(string.digits, k=length))

def send_otp_email(email: str, otp_code: str, user_name: str = "Kullanıcı") -> bool:
    """Email ile OTP kodu gönder"""
    try:
        # Email içeriği
        subject = "BankVoiceAuth - Doğrulama Kodu"
        
        html_content = f"""
        <html>
        <body style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto;">
            <div style="background-color: #f8f9fa; padding: 20px; border-radius: 10px;">
                <h2 style="color: #2c3e50; text-align: center;">BankVoiceAuth</h2>
                <h3 style="color: #34495e;">Merhaba {user_name},</h3>
                
                <p>Para transfer işleminizi tamamlamak için aşağıdaki doğrulama kodunu kullanın:</p>
                
                <div style="background-color: #3498db; color: white; padding: 20px; text-align: center; border-radius: 5px; margin: 20px 0;">
                    <h1 style="margin: 0; font-size: 32px; letter-spacing: 5px;">{otp_code}</h1>
                </div>
                
                <p><strong>Önemli:</strong></p>
                <ul>
                    <li>Bu kod 5 dakika geçerlidir</li>
                    <li>Kodu kimseyle paylaşmayın</li>
                    <li>Bu işlemi siz yapmadıysanız, lütfen dikkate almayın</li>
                </ul>
                
                <hr style="margin: 20px 0; border: none; border-top: 1px solid #ddd;">
                <p style="color: #7f8c8d; font-size: 12px; text-align: center;">
                    Bu email BankVoiceAuth sistemi tarafından otomatik olarak gönderilmiştir.
                </p>
            </div>
        </body>
        </html>
        """
        
        # Email oluştur
        msg = MIMEMultipart('alternative')
        msg['Subject'] = subject
        msg['From'] = SMTP_USERNAME
        msg['To'] = email
        
        # HTML içeriği ekle
        html_part = MIMEText(html_content, 'html', 'utf-8')
        msg.attach(html_part)
        
        # SMTP bağlantısı
        server = smtplib.SMTP(SMTP_SERVER, SMTP_PORT)
        server.starttls()
        server.login(SMTP_USERNAME, SMTP_PASSWORD)
        
        # Email gönder
        text = msg.as_string()
        server.sendmail(SMTP_USERNAME, email, text)
        server.quit()
        
        print(f"[OK] OTP email gönderildi: {email}")
        return True
        
    except Exception as e:
        print(f"[ERROR] Email gönderim hatası: {str(e)}")
        return False

def verify_otp_code(stored_code: str, input_code: str, expires_at: datetime) -> bool:
    """OTP kodunu doğrula"""
    # Süre kontrolü
    if datetime.now() > expires_at:
        return False
    
    # Kod kontrolü
    return stored_code == input_code

def create_otp_session(email: str, user_id: int) -> dict:
    """OTP oturumu oluştur"""
    otp_code = generate_otp_code()
    expires_at = datetime.now() + timedelta(minutes=5)
    
    return {
        "otp_code": otp_code,
        "email": email,
        "user_id": user_id,
        "expires_at": expires_at,
        "created_at": datetime.now()
    }

# Test fonksiyonu
def test_email_otp():
    """Email OTP test fonksiyonu"""
    test_email = "test@example.com"
    otp_code = generate_otp_code()
    
    print(f"Test OTP Kodu: {otp_code}")
    print(f"Test Email: {test_email}")
    
    # Gerçek gönderim yapmak için Gmail ayarlarını yapın
    # success = send_otp_email(test_email, otp_code, "Test Kullanıcı")
    # print(f"Email gönderim durumu: {success}")

if __name__ == "__main__":
    test_email_otp()
