# BankVoiceAuth - FastAPI Server
# Ses biyometrisi ve OTP doğrulama API'si

from fastapi import FastAPI, HTTPException, UploadFile, File, Form, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from typing import Optional, List
import uvicorn
import json
import os
import sys
from pathlib import Path
from datetime import datetime
import subprocess
import tempfile
import shutil

# Mevcut modülleri import et
sys.path.append(str(Path(__file__).parent))
from database import get_db, User, VoiceEnrollment as VoiceEnrollmentORM, Transaction, OTPCode, create_tables
from sqlalchemy.orm import Session
# from run_and_log import stream_run_transfer  # Şimdilik devre dışı
# from transfer_flow import run_voice_match, verify_totp, sms_demo_flow  # Şimdilik devre dışı
# from voice_match import build_enroll_template, wav_to_vector  # Şimdilik devre dışı
# from extract_mfcc import extract_mfcc_features  # Şimdilik devre dışı
# from otp_totp import enroll, verify  # Şimdilik devre dışı

# FastAPI app oluştur
app = FastAPI(
    title="BankVoiceAuth API",
    description="Ses biyometrisi ile bankacılık kimlik doğrulama sistemi",
    version="1.0.0"
)

# CORS middleware ekle
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Güvenlik için production'da spesifik domain'ler belirtin
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Startup event - Database tablolarını oluştur
@app.on_event("startup")
async def startup_event():
    create_tables()
    print("[INFO] Database tables created successfully")

# === Pydantic Modeller ===

class UserRegistration(BaseModel):
    user_id: str
    phone: str
    email: Optional[str] = None

class VoiceEnrollment(BaseModel):
    user_id: str
    duration: int = 5
    samples: int = 3

class VoiceVerification(BaseModel):
    user_id: str
    amount: float
    duration: int = 5
    otp_provider: str = "totp"

class OTPVerification(BaseModel):
    user_id: str
    code: str
    provider: str = "totp"

class TransferRequest(BaseModel):
    user_id: str
    amount: float
    recipient_account: str
    description: Optional[str] = None

# === API Endpoints ===

@app.get("/")
async def root():
    """Ana sayfa - API durumu"""
    return {
        "message": "BankVoiceAuth API çalışıyor!",
        "version": "1.0.0",
        "status": "active",
        "timestamp": datetime.now().isoformat()
    }

@app.get("/health")
async def health_check():
    """Sağlık kontrolü"""
    return {"status": "healthy", "timestamp": datetime.now().isoformat()}

@app.post("/users/register")
async def register_user(user: UserRegistration, db: Session = Depends(get_db)):
    """Yeni kullanıcı kaydı"""
    try:
        # Kullanıcı zaten var mı kontrol et
        existing_user = db.query(User).filter(User.phone == user.phone).first()
        if existing_user:
            raise HTTPException(status_code=400, detail="Bu telefon numarası zaten kayıtlı")
        
        # Yeni kullanıcı oluştur
        db_user = User(
            name=user.user_id,  # user_id'yi name olarak kullan
            phone=user.phone,
            email=user.email
        )
        
        db.add(db_user)
        db.commit()
        db.refresh(db_user)
        
        # Kullanıcı dizinlerini oluştur
        user_dirs = [
            f"data/enroll/{db_user.id}",
            f"data/verify/{db_user.id}",
            f"data/otp/{db_user.id}",
            f"data/results/{db_user.id}"
        ]
        
        for dir_path in user_dirs:
            Path(dir_path).mkdir(parents=True, exist_ok=True)
        
        return {
            "message": "Kullanıcı başarıyla kaydedildi",
            "user_id": db_user.id,
            "phone": db_user.phone,
            "status": "success"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Kullanıcı kaydı hatası: {str(e)}")

@app.post("/voice/enroll")
async def enroll_voice(
    user_id: int = Form(...),
    duration: int = Form(5),
    samples: int = Form(3),
    db: Session = Depends(get_db)
):
    """Ses kaydı ile kullanıcı kaydı"""
    try:
        # Kullanıcı var mı kontrol et
        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            raise HTTPException(status_code=404, detail="Kullanıcı bulunamadı")
        
        # Ses kaydı alma işlemi (record_audio.py kullanarak)
        enroll_dir = Path(f"data/enroll/{user_id}")
        enroll_dir.mkdir(parents=True, exist_ok=True)
        
        # Burada ses kaydı alınacak (şimdilik demo)
        # Gerçek implementasyonda record_audio.py çağrılacak
        
        # Demo ses kaydı bilgilerini database'e kaydet
        audio_file_path = f"data/enroll/{user_id}/enroll_{datetime.now().strftime('%Y%m%d_%H%M%S')}.wav"
        
        # VoiceEnrollment kaydı oluştur (ORM sınıfını kullan!)
        voice_enrollment = VoiceEnrollmentORM(
            user_id=user_id,
            audio_file_path=audio_file_path,
            mfcc_features='{"demo": "mfcc_features_will_be_here"}',  # Demo MFCC features
            quality_score=0.85  # Demo quality score
        )
        
        db.add(voice_enrollment)
        db.commit()
        db.refresh(voice_enrollment)
        
        return {
            "message": f"{samples} adet ses kaydı alındı ve database'e kaydedildi",
            "user_id": user_id,
            "enrollment_id": voice_enrollment.id,
            "samples": samples,
            "duration": duration,
            "audio_path": audio_file_path,
            "quality_score": 0.85,
            "status": "success"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Ses kaydı hatası: {str(e)}")

@app.post("/voice/verify")
async def verify_voice(
    user_id: str = Form(...),
    amount: float = Form(...),
    duration: int = Form(5),
    otp_provider: str = Form("totp")
):
    """Ses doğrulama"""
    try:
        # Ses doğrulama işlemi (şimdilik demo)
        verify_dir = Path(f"data/verify/{user_id}")
        verify_dir.mkdir(parents=True, exist_ok=True)
        
        if amount < 1000:
            return {
                "message": "Eşik altı tutar - ses doğrulama gerekmiyor",
                "user_id": user_id,
                "amount": amount,
                "voice_required": False,
                "decision": "ONAY",
                "status": "success"
            }
        else:
            return {
                "message": "Ses doğrulama gerekli",
                "user_id": user_id,
                "amount": amount,
                "voice_required": True,
                "decision": "PENDING_VOICE",
                "status": "pending"
            }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Ses doğrulama hatası: {str(e)}")

@app.post("/otp/verify")
async def verify_otp(otp_data: OTPVerification):
    """OTP doğrulama"""
    try:
        # Şimdilik demo response
        if otp_data.provider == "totp":
            success = True  # Demo: her zaman başarılı
        else:  # sms
            success = True  # Demo: her zaman başarılı
        
        return {
            "message": "OTP doğrulama tamamlandı",
            "user_id": otp_data.user_id,
            "provider": otp_data.provider,
            "success": success,
            "status": "success" if success else "failed"
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"OTP doğrulama hatası: {str(e)}")

@app.post("/transfer/request")
async def request_transfer(transfer: TransferRequest):
    """Para transfer isteği"""
    try:
        # Ses doğrulama + OTP kontrolü
        # Bu endpoint'te tam transfer akışı çalışacak
        
        return {
            "message": "Transfer isteği alındı",
            "user_id": transfer.user_id,
            "amount": transfer.amount,
            "recipient": transfer.recipient_account,
            "status": "pending_verification"
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Transfer hatası: {str(e)}")

@app.get("/users/{user_id}/status")
async def get_user_status(user_id: str):
    """Kullanıcı durumu"""
    try:
        user_file = Path(f"data/users/{user_id}.json")
        if not user_file.exists():
            raise HTTPException(status_code=404, detail="Kullanıcı bulunamadı")
        
        with open(user_file, "r", encoding="utf-8") as f:
            user_info = json.load(f)
        
        # Ses kayıt durumu
        enroll_dir = Path(f"data/enroll/{user_id}")
        voice_samples = len(list(enroll_dir.glob("*.wav"))) if enroll_dir.exists() else 0
        
        return {
            "user_id": user_id,
            "voice_enrolled": voice_samples > 0,
            "voice_samples": voice_samples,
            "status": user_info.get("status", "unknown"),
            "created_at": user_info.get("created_at")
        }
        
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Kullanıcı durumu hatası: {str(e)}")

# === Yardımcı Fonksiyonlar ===
# Şimdilik boş - gerekli fonksiyonlar endpoint'lerde tanımlandı

# === Server Başlatma ===

if __name__ == "__main__":
    uvicorn.run(
        app,
        host="127.0.0.1",
        port=8000,
        reload=False,
        log_level="info"
    )
