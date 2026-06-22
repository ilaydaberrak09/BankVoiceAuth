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
import numpy as np


def mfcc_json_to_vector(mfcc_obj) -> np.ndarray:
    if isinstance(mfcc_obj, str):
        mfcc_obj = json.loads(mfcc_obj)

    if isinstance(mfcc_obj, dict) and "average_vector" in mfcc_obj:
        return np.array(mfcc_obj["average_vector"], dtype=np.float32)


    """
    extract_mfcc_features çıktısından (dict/list) tutarlı bir özet vektör üretir:
    [mfcc_mean, mfcc_std, delta_mean, delta_std, delta2_mean, delta2_std]
    """
    # Beklenen: {"mfcc": [n_coeff x frames], "delta": [...], "delta2": [...]}
    # Yoksa sadece mfcc kullan.
    if isinstance(mfcc_obj, str):
        mfcc_obj = json.loads(mfcc_obj)
    def _to_arr(key):
        if isinstance(mfcc_obj, dict) and key in mfcc_obj:
            return np.array(mfcc_obj[key], dtype=float)
        return None

    m = _to_arr("mfcc")
    d = _to_arr("delta")
    dd = _to_arr("delta2")

    def stats(arr):
        if arr is None:
            return np.array([], dtype=float)
        # arr: [coeff x frames] veya [frames x coeff]
        if arr.ndim == 2 and arr.shape[0] < arr.shape[1]:
            # coeff x frames -> frames ekseninde
            mean = arr.mean(axis=1)
            std  = arr.std(axis=1)
        elif arr.ndim == 2:
            mean = arr.mean(axis=0)
            std  = arr.std(axis=0)
        else:
            mean = arr
            std  = np.zeros_like(arr)
        return np.concatenate([mean, std], axis=0)

    vec_parts = [stats(m), stats(d), stats(dd)]
    valid_parts = [p for p in vec_parts if p.size > 0]
    
    if not valid_parts:
        # Eğer hiç valid part yoksa, basit fallback
        if isinstance(mfcc_obj, dict):
            # Dict'ten sayısal değerleri çıkar
            numeric_values = []
            for key, value in mfcc_obj.items():
                if isinstance(value, (int, float)):
                    numeric_values.append(float(value))
            if numeric_values:
                return np.array(numeric_values, dtype=np.float32)
        
        # Son çare: boş array
        return np.array([0.0], dtype=np.float32)
    
    vec = np.concatenate(valid_parts, axis=0)
    return vec.astype(np.float32)

def cosine(a: np.ndarray, b: np.ndarray) -> float:
    a = a.astype(np.float32); b = b.astype(np.float32)
    na = np.linalg.norm(a); nb = np.linalg.norm(b)
    if na == 0 or nb == 0:
        return 0.0
    return float(np.dot(a, b) / (na * nb))

def quick_quality_checks(wav_path: Path) -> dict:
    """
    Basit kalite metrikleri: SNR, clip oranı, HF energy oranı
    """
    try:
        import soundfile as sf
        sig, sr = sf.read(str(wav_path))
        if sig.ndim > 1:
            sig = sig.mean(axis=1)
        # clip oranı
        clip_ratio = float((np.abs(sig) >= 0.999).sum() / sig.size)
        # SNR (çok kaba)
        power = np.mean(sig**2)
        # düşük frekanslı bir noise tahmini yok; kaba bir eşik:
        snr_db = 10*np.log10(max(float(power), 1e-12)/1e-6)  # 1e-6 taban gürültü
        # yüksek frekans oranı
        fft = np.fft.rfft(sig)
        mag = np.abs(fft)
        hf_ratio = float(mag[int(0.4*len(mag)):].sum() / (mag.sum() + 1e-9))
        return {"snr_db": snr_db, "clip_ratio": clip_ratio, "hf_ratio": hf_ratio}
    except Exception:
        return {"snr_db": 100.0, "clip_ratio": 0.0, "hf_ratio": 0.5}
from sklearn.metrics.pairwise import cosine_similarity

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
    try:
        create_tables()
        print("[INFO] Database tables created successfully")
    except Exception as e:
        print(f"[ERROR] Database connection failed: {e}")
        print("[ERROR] Please check PostgreSQL is running and accessible")
        raise

# === Pydantic Modeller ===

class UserRegistration(BaseModel):
    name: str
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
async def register_user(
    name: str = Form(...),
    phone: str = Form(...),
    email: str = Form(...),
    phrase: str = Form("Merhaba ben [ADINIZ]"),
    duration: int = Form(10),
    db: Session = Depends(get_db)
):
    """Yeni kullanıcı kaydı - ses kaydı ile birlikte"""
    try:
        # Kullanıcı zaten var mı kontrol et
        existing_user = db.query(User).filter(User.phone == phone).first()
        if existing_user:
            raise HTTPException(status_code=400, detail="Bu telefon numarası zaten kayıtlı")
        
        #Email zaten var mı kontrol et
        existing_email = db.query(User).filter(User.email == email).first()
        if existing_email:
            raise HTTPException(status_code=400, detail="Bu e-posta adresi zaten kayıtlı")
        
        
        # Yeni kullanıcı oluştur
        db_user = User(
            name=name,
            phone=phone,
            email=email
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
        
        # Ses kaydı al
        print(f" Lütfen şu cümleyi söyleyin: 'Merhaba ben (adınızı söyleyin)'")
        print(f"  {duration} saniye ses kaydı başlıyor...")
        print(" KAYIT BAŞLADI - Konuşun!")
        
        # Gerçek ses kaydı al
        from record_audio import record_voice
        import tempfile
        import shutil
        
        # Geçici dizin oluştur
        temp_dir = Path(tempfile.mkdtemp())
        try:
            # Ses kaydı al
            try:
                record_voice(target_dir=temp_dir, duration=duration, samplerate=44100)
            except Exception as e:
                print(f"[ERROR] Ses kaydı hatası: {e}")
                raise HTTPException(status_code=500, detail=f"Ses kaydı hatası: {str(e)}")
            
            # Kaydedilen dosyayı bul
            wav_files = list(temp_dir.glob("*.wav"))
            if not wav_files:
                raise HTTPException(status_code=500, detail="Ses kaydı alınamadı - dosya bulunamadı")
            
            # Dosyayı hedef dizine taşı
            source_file = wav_files[0]
            audio_file_path = f"data/enroll/{db_user.id}/enroll_{datetime.now().strftime('%Y%m%d_%H%M%S')}.wav"
            target_file = Path(audio_file_path)
            try:
                target_file.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(source_file), str(target_file))
            except Exception as e:
                print(f"[ERROR] Dosya taşıma hatası: {e}")
                raise HTTPException(status_code=500, detail=f"Dosya kaydetme hatası: {str(e)}")
            
            print(" Ses kaydı tamamlandı!")
            
        finally:
            # Geçici dizini temizle
            shutil.rmtree(temp_dir, ignore_errors=True)
        
        # MFCC özelliklerini çıkar
        from extract_mfcc import extract_mfcc_features
        mfcc_data = extract_mfcc_features(Path(audio_file_path))
        mfcc_json = json.dumps(mfcc_data)
        
        # Kalite skorunu hesapla
        quality_score = 0.85  # Şimdilik sabit
        
        # VoiceEnrollment kaydı oluştur
        voice_enrollment = VoiceEnrollmentORM(
            user_id=db_user.id,
            audio_file_path=audio_file_path,
            mfcc_features=mfcc_json,
            quality_score=quality_score
        )
        
        db.add(voice_enrollment)
        db.commit()
        db.refresh(voice_enrollment)
        
        return {
            "message": "Kullanıcı başarıyla kaydedildi ve ses kaydı alındı",
            "user_id": db_user.id,
            "phone": db_user.phone,
            "enrollment_id": voice_enrollment.id,
            "audio_path": audio_file_path,
            "quality_score": quality_score,
            "status": "success"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Kullanıcı kaydı hatası: {str(e)}")

@app.get("/users")
async def get_users(db: Session = Depends(get_db)):
    """Tüm kullanıcıları listele"""
    try:
        users = db.query(User).all()
        return {
            "users": [
                {
                    "id": user.id,
                    "name": user.name,
                    "phone": user.phone,
                    "email": user.email,
                    "created_at": user.created_at.isoformat()
                }
                for user in users
            ],
            "count": len(users),
            "status": "success"
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Kullanıcı listesi hatası: {str(e)}")

@app.put("/users/{user_id}")
async def update_user(
    user_id: int,
    name: Optional[str] = None,
    phone: Optional[str] = None,
    email: Optional[str] = None,
    db: Session = Depends(get_db)
):
    """Kullanıcı bilgilerini güncelle"""
    try:
        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            raise HTTPException(status_code=404, detail="Kullanıcı bulunamadı")
        
        # Güncelleme yap
        update_data = {}
        if name is not None:
            update_data["name"] = name
        if phone is not None:
            update_data["phone"] = phone
        if email is not None:
            update_data["email"] = email
        
        if update_data:
            db.query(User).filter(User.id == user_id).update(update_data)
        
        db.commit()
        # Güncellenmiş kullanıcıyı al
        updated_user = db.query(User).filter(User.id == user_id).first()
        if not updated_user:
            raise HTTPException(status_code=500, detail="Kullanıcı güncellenemedi")
        
        return {
            "message": "Kullanıcı bilgileri güncellendi",
            "user_id": updated_user.id,
            "name": updated_user.name,
            "phone": updated_user.phone,
            "email": updated_user.email,
            "status": "success"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Kullanıcı güncelleme hatası: {str(e)}")

@app.delete("/users/{user_id}")
async def delete_user(user_id: int, db: Session = Depends(get_db)):
    """Kullanıcıyı sil"""
    try:
        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            raise HTTPException(status_code=404, detail="Kullanıcı bulunamadı")
        
        db.delete(user)
        db.commit()
        
        return {
            "message": "Kullanıcı başarıyla silindi",
            "user_id": user_id,
            "status": "success"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Kullanıcı silme hatası: {str(e)}")

@app.post("/voice/enroll")
async def enroll_voice(
    user_id: int = Form(...),
    duration: int = Form(10),
    phrase: str = Form("Merhaba ben İlayda"),
    samples: int = Form(3),
    db: Session = Depends(get_db)
):
    """Kullanıcı için 3 adet ses kaydı alır ve ortak ses profili oluşturur."""
    try:
        # Kullanıcı var mı kontrol et
        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            raise HTTPException(status_code=404, detail="Kullanıcı bulunamadı")

        # En az 3 kayıt alınsın
        if samples < 3:
            samples = 3

        enroll_dir = Path(f"data/enroll/{user_id}")
        enroll_dir.mkdir(parents=True, exist_ok=True)

        from record_audio import record_voice
        from extract_mfcc import extract_mfcc_features
        import tempfile
        import shutil

        audio_paths = []
        mfcc_list = []

        for i in range(1, samples + 1):
            print("")
            print(f" {i}/{samples}. ses kaydı")
            print(f" Lütfen şu cümleyi söyleyin: '{phrase}'")
            print(f" {duration} saniye kayıt başlıyor...")

            temp_dir = Path(tempfile.mkdtemp())

            try:
                record_voice(target_dir=temp_dir, duration=duration, samplerate=44100)

                wav_files = list(temp_dir.glob("*.wav"))
                if not wav_files:
                    raise HTTPException(status_code=500, detail=f"{i}. ses kaydı alınamadı")

                source_file = wav_files[0]

                audio_file_path = (
                    f"data/enroll/{user_id}/"
                    f"enroll_{i}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.wav"
                )

                target_file = Path(audio_file_path)
                target_file.parent.mkdir(parents=True, exist_ok=True)

                shutil.move(str(source_file), str(target_file))

                mfcc_data = extract_mfcc_features(Path(audio_file_path))

                audio_paths.append(audio_file_path)
                mfcc_list.append(mfcc_data)

                print(f" {i}. kayıt tamamlandı: {audio_file_path}")

            finally:
                shutil.rmtree(temp_dir, ignore_errors=True)

        # 3 kaydın ortak/ortalama ses profili
        vectors = [mfcc_json_to_vector(mfcc) for mfcc in mfcc_list]
        average_vector = np.mean(np.stack(vectors, axis=0), axis=0)

        common_voice_profile = {
            "sample_count": samples,
            "audio_paths": audio_paths,
            "average_vector": average_vector.tolist(),
            "created_at": datetime.now().isoformat(),
            "enrollment_phrase": phrase
        }

        quality_score = 0.85

        voice_enrollment = VoiceEnrollmentORM(
            user_id=user_id,
            audio_file_path=";".join(audio_paths),
            mfcc_features=json.dumps(common_voice_profile, ensure_ascii=False),
            quality_score=quality_score
        )

        db.add(voice_enrollment)
        db.commit()
        db.refresh(voice_enrollment)

        return {
            "message": "3 adet ses kaydı alındı ve ortak ses profili oluşturuldu",
            "user_id": user_id,
            "enrollment_id": voice_enrollment.id,
            "samples": samples,
            "duration": duration,
            "audio_paths": audio_paths,
            "quality_score": quality_score,
            "status": "success"
        }

    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Ses kaydı hatası: {str(e)}")

@app.post("/voice/verify")
async def verify_voice(
    user_id: int = Form(...),
    amount: float = Form(...),
    recipient_account: str = Form(...),
    spoken_text: str = Form(...),
    description: Optional[str] = Form(None),
    db: Session = Depends(get_db)
):
    """Ses doğrulama"""
    try:
        # Kullanıcı var mı kontrol et
        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            raise HTTPException(status_code=404, detail="Kullanıcı bulunamadı")
        from liveness_check import check_liveness_text, get_today_phrase

        expected_phrase = get_today_phrase()

        liveness_result = check_liveness_text(spoken_text)

        if not liveness_result["passed"]:
            return {
                ...
            }
        
        # Ses doğrulama işlemi (şimdilik demo)
        verify_dir = Path(f"data/verify/{user_id}")
        verify_dir.mkdir(parents=True, exist_ok=True)
        
        if amount < 1000:
            # Eşik altı tutar - ses doğrulama gerekmiyor, direkt transaction oluştur
            transaction = Transaction(
                user_id=user_id,
                amount=amount,
                recipient_account=recipient_account,
                transaction_type="transfer",
                status="completed",
                voice_verified=False,
                otp_verified=False
            )
            
            db.add(transaction)
            db.commit()
            db.refresh(transaction)
            
            return {
                "message": "Eşik altı tutar - ses doğrulama gerekmiyor",
                "user_id": user_id,
                "amount": amount,
                "voice_required": False,
                "decision": "ONAY",
                "transaction_id": transaction.id,
                "status": "success"
            }
        else:
            # Gerçek ses doğrulama - kullanıcının ses kaydı var mı kontrol et
            voice_enrollment = db.query(VoiceEnrollmentORM).filter(VoiceEnrollmentORM.user_id == int(user_id)).first()
            
            if not voice_enrollment:
                # Ses kaydı yok - OTP iste
                return {
                    "message": "Ses kaydı bulunamadı. OTP doğrulama gerekli.",
                    "user_id": user_id,
                    "amount": amount,
                    "voice_required": True,
                    "voice_enrolled": False,
                    "otp_required": True,
                    "decision": "OTP_GEREKLI",
                    "status": "otp_required"
                }
            
            # Ses kaydı var - gerçek ses doğrulama yap
            print(f" Lütfen şu cümleyi söyleyin: '{expected_phrase}'")
            print(f"  10 saniye kayıt başlıyor...")
            
            # Gerçek ses kaydı al
            from record_audio import record_voice
            import tempfile
            import shutil
            
            # Geçici dizin oluştur
            temp_dir = Path(tempfile.mkdtemp())
            try:
                # Ses kaydı al
                record_voice(target_dir=temp_dir, duration=10, samplerate=44100)
                
                # Kaydedilen dosyayı bul
                wav_files = list(temp_dir.glob("*.wav"))
                if not wav_files:
                    raise HTTPException(status_code=500, detail="Ses kaydı alınamadı")
                
                # Dosyayı hedef dizine taşı
                source_file = wav_files[0]
                verify_audio_path = f"data/verify/{user_id}/verify_{datetime.now().strftime('%Y%m%d_%H%M%S')}.wav"
                target_file = Path(verify_audio_path)
                target_file.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(source_file), str(target_file))
                
            finally:
                # Geçici dizini temizle
                shutil.rmtree(temp_dir, ignore_errors=True)
            
            # 1) Kalite kontrolleri (basit)
            q = quick_quality_checks(Path(verify_audio_path))
            print(f"DEBUG: Quality checks: {q}")
            
            if q["snr_db"] < 10 or q["clip_ratio"] > 0.01:
                # OTP gönder
                try:
                    from email_otp import send_otp_email
                    if not str(user.email).strip():
                        raise HTTPException(status_code=400, detail="Kullanıcı email adresi bulunamadı")
                    otp_code = send_otp_email(str(user.email), str(user_id))
                    
                    return {
                        "message": "Ses kalitesi düşük (SNR/clip). OTP kodu email ile gönderildi.",
                        "user_id": user_id,
                        "amount": amount,
                        "quality": q,
                        "otp_sent": True,
                        "email": user.email,
                        "status": "otp_required",
                        "otp_required": True,
                        "voice_verified": False,
                        "decision": "OTP_GEREKLI"
                    }
                except Exception as e:
                    print(f"OTP gönderim hatası: {e}")
                    return {
                        "message": "Ses kalitesi düşük (SNR/clip). OTP gönderim hatası.",
                        "user_id": user_id,
                        "amount": amount,
                        "quality": q,
                        "otp_sent": False,
                        "error": str(e),
                        "status": "error",
                        "otp_required": True,
                        "voice_verified": False,
                        "decision": "HATA"
                    }
            
            # 2) Tüm enroll kayıtları (hepsini) çek
            enrollments = db.query(VoiceEnrollmentORM)\
                .filter(VoiceEnrollmentORM.user_id == int(user_id))\
                .order_by(VoiceEnrollmentORM.created_at.desc())\
                .all()
            
            if not enrollments:
                return {
                    "message": "Ses kaydı bulunamadı. OTP doğrulama gerekli.",
                    "user_id": user_id,
                    "amount": amount,
                    "voice_required": True,
                    "voice_enrolled": False,
                    "otp_required": True,
                    "decision": "OTP_GEREKLI",
                    "status": "otp_required"
                }
            
            # 3) MFCC'den özet vektör oluştur
            from extract_mfcc import extract_mfcc_features
            mfcc_new = extract_mfcc_features(Path(verify_audio_path))
            v_new = mfcc_json_to_vector(mfcc_new)
            
            # 4) Tüm enroll örneklerine skor
            scores = []
            for enr in enrollments:
                try:
                    v_enr = mfcc_json_to_vector(enr.mfcc_features)
                    score = cosine(v_enr, v_new)
                    scores.append(score)
                    print(f"DEBUG: Score with enrollment {enr.id}: {score:.6f}")
                except Exception as e:
                    print(f"DEBUG: Error processing enrollment {enr.id}: {e}")
                    continue
            
            best_score = max(scores) if scores else 0.0
            threshold = 0.82  # Çok çok çok çok yüksek threshold - çok çok çok çok sıkı kontrol
            
            print(f"DEBUG: Best score: {best_score:.6f}, Threshold: {threshold}, Scores: {scores}")
            
            verified = best_score >= threshold
            
            verification_result = {
                "verified": verified,
                "confidence": float(best_score),
                "message": "Ses doğrulama başarılı" if verified else "Ses doğrulama başarısız - OTP gerekli"
            }
            
            # Ses doğrulama başarısız - OTP iste
            if not verification_result["verified"]:
                # OTP gönder
                try:
                    from email_otp import send_otp_email
                    otp_code = send_otp_email(str(user.email), str(user_id))
                    
                    return {
                        "message": "Ses doğrulama başarısız. OTP kodu email ile gönderildi.",
                        "user_id": user_id,
                        "amount": amount,
                        "recipient_account": recipient_account,
                        "verification_result": verification_result,
                        "voice_required": True,
                        "voice_enrolled": True,
                        "voice_verified": False,
                        "otp_required": True,
                        "otp_sent": True,
                        "email": user.email,
                        "decision": "OTP_GEREKLI",
                        "status": "otp_required"
                    }
                except Exception as e:
                    print(f"OTP gönderim hatası: {e}")
                    return {
                        "message": "Ses doğrulama başarısız. OTP gönderim hatası.",
                        "user_id": user_id,
                        "amount": amount,
                        "recipient_account": recipient_account,
                        "verification_result": verification_result,
                        "voice_required": True,
                        "voice_enrolled": True,
                        "voice_verified": False,
                        "otp_required": True,
                        "otp_sent": False,
                        "error": str(e),
                        "decision": "HATA",
                        "status": "error"
                    }
            
            # Transaction oluştur (ses doğrulama başarılı)
            transaction = Transaction(
                user_id=user_id,
                amount=amount,
                recipient_account=recipient_account,
                transaction_type="transfer",
                status="completed",
                voice_verified=True,
                otp_verified=False
            )
            
            db.add(transaction)
            db.commit()
            db.refresh(transaction)
            
            return {
                "message": "Ses doğrulama tamamlandı",
                "user_id": user_id,
                "amount": amount,
                "recipient_account": recipient_account,
                "verification_result": verification_result,
                "transaction_id": transaction.id,
                "status": "success"
            }
        
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Ses doğrulama hatası: {str(e)}")

@app.post("/otp/send")
async def send_otp(
    user_id: int = Form(...),
    email: str = Form(...),
    db: Session = Depends(get_db)
):
    """Email ile OTP kodu gönder"""
    try:
        # Kullanıcı var mı kontrol et
        user = db.query(User).filter(User.id == user_id).first()
        if not user:
            raise HTTPException(status_code=404, detail="Kullanıcı bulunamadı")
        
        # Email OTP sistemi
        from email_otp import create_otp_session, send_otp_email
        
        # OTP oturumu oluştur
        otp_session = create_otp_session(email, user_id)
        
        # Email gönder
        success = send_otp_email(
            email=email,
            otp_code=otp_session["otp_code"],
            user_name=str(user.name) if user.name is not None else f"Kullanıcı {user_id}"
        )
        
        if not success:
            raise HTTPException(status_code=500, detail="Email gönderilemedi")
        
        # OTP kaydı oluştur
        otp_record = OTPCode(
            user_id=user_id,
            code=otp_session["otp_code"],
            expires_at=otp_session["expires_at"],
            used=False
        )
        
        db.add(otp_record)
        db.commit()
        db.refresh(otp_record)
        
        return {
            "message": "OTP kodu email ile gönderildi",
            "user_id": user_id,
            "email": email,
            "otp_id": otp_record.id,
            "expires_at": otp_session["expires_at"].isoformat(),
            "status": "success"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"OTP gönderim hatası: {str(e)}")

@app.post("/otp/verify")
async def verify_otp(otp_data: OTPVerification, db: Session = Depends(get_db)):
    """OTP doğrulama"""
    # Kullanıcı var mı kontrol et
    user = db.query(User).filter(User.id == int(otp_data.user_id)).first()
    if not user:
        raise HTTPException(status_code=404, detail="Kullanıcı bulunamadı")
    
    # OTP kaydını bul
    # En son OTP kaydını bul (kullanılmamış)
    otp_record = db.query(OTPCode).filter(
        OTPCode.user_id == int(otp_data.user_id),
        OTPCode.used.is_(False)
    ).order_by(OTPCode.created_at.desc()).first()
    
    if not otp_record:
        raise HTTPException(status_code=400, detail="Aktif OTP kodu bulunamadı")
    
    # 3 hak kontrolü (basit)
    attempts = getattr(otp_record, 'attempts', 0) or 0
    max_attempts = getattr(otp_record, 'max_attempts', 3) or 3

    if attempts >= max_attempts:
        raise HTTPException(status_code=400, detail="Maksimum deneme hakkı aşıldı. Yeni OTP kodu isteyin.")

    # OTP kodu kontrolü
    if str(otp_record.code) != otp_data.code:
        # Yanlış kod - deneme sayısını artır
        new_attempts = attempts + 1
        db.query(OTPCode).filter(OTPCode.id == otp_record.id).update({"attempts": new_attempts})
        db.commit()
        
        remaining = max_attempts - new_attempts
        if remaining > 0:
            raise HTTPException(status_code=400, detail=f"Geçersiz OTP kodu. Kalan deneme hakkı: {remaining}")
        else:
            # Maksimum deneme hakkı aşıldı - OTP'yi kullanıldı olarak işaretle
            db.query(OTPCode).filter(OTPCode.id == otp_record.id).update({"used": True})
            db.commit()
            raise HTTPException(status_code=400, detail="Maksimum deneme hakkı aşıldı. Yeni OTP kodu isteyin.")
    
    # Süre kontrolü - SQLAlchemy Column tipi sorunu nedeniyle geçici olarak devre dışı
    # TODO: Süre kontrolünü düzelt
    
    # OTP'yi kullanıldı olarak işaretle
    db.query(OTPCode).filter(OTPCode.id == otp_record.id).update({"used": True})
    db.commit()
    
    return {
        "message": "OTP doğrulama başarılı",
        "user_id": otp_data.user_id,
        "provider": "email",
        "otp_id": otp_record.id,
        "success": True,
        "status": "success"
    }


@app.post("/otp/verify-multi-attempt")
async def verify_otp_multi_attempt(otp_data: OTPVerification, db: Session = Depends(get_db)):
    """
    Çoklu deneme OTP doğrulama - 3 hak sistemi ile tek komut
    """
    # Aktif OTP kodu bul
    otp_record = db.query(OTPCode).filter(
        OTPCode.user_id == int(otp_data.user_id),
        OTPCode.used == False,
        OTPCode.expires_at > datetime.utcnow()
    ).order_by(OTPCode.created_at.desc()).first()
    
    if not otp_record:
        return {
            "message": "Aktif OTP kodu bulunamadı",
            "status": "error",
            "action": "request_new_otp"
        }
    
    # 3 hak kontrolü
    attempts = getattr(otp_record, 'attempts', 0) or 0
    max_attempts = getattr(otp_record, 'max_attempts', 3) or 3

    if attempts >= max_attempts:
        # OTP'yi kullanıldı olarak işaretle
        db.query(OTPCode).filter(OTPCode.id == otp_record.id).update({"used": True})
        db.commit()
        return {
            "message": "Maksimum deneme hakkı aşıldı. Yeni OTP kodu isteyin.",
            "status": "error",
            "action": "request_new_otp"
        }

    # OTP kodu kontrolü
    if str(otp_record.code) != otp_data.code:
        # Yanlış kod - deneme sayısını artır
        new_attempts = attempts + 1
        db.query(OTPCode).filter(OTPCode.id == otp_record.id).update({"attempts": new_attempts})
        db.commit()
        
        remaining = max_attempts - new_attempts
        if remaining > 0:
            return {
                "message": f"Yanlış OTP kodu, tekrar deneyiniz (Kalan hak: {remaining})",
                "status": "retry",
                "remaining_attempts": remaining,
                "action": "enter_code_again",
                "prompt": "OTP kodunu giriniz:"
            }
        else:
            # Maksimum deneme hakkı aşıldı - OTP'yi kullanıldı olarak işaretle
            db.query(OTPCode).filter(OTPCode.id == otp_record.id).update({"used": True})
            db.commit()
            return {
                "message": "Maksimum deneme hakkı aşıldı. Yeni OTP kodu isteyin.",
                "status": "error",
                "action": "request_new_otp"
            }
    
    # Doğru kod - OTP'yi kullanıldı olarak işaretle
    db.query(OTPCode).filter(OTPCode.id == otp_record.id).update({"used": True})
    db.commit()
    
    return {
        "message": "OTP doğrulama başarılı",
        "user_id": otp_data.user_id,
        "provider": "email",
        "otp_id": otp_record.id,
        "success": True,
        "status": "success",
        "action": "proceed"
    }

@app.post("/otp/verify-interactive")
async def verify_otp_interactive(otp_data: OTPVerification, db: Session = Depends(get_db)):
    """
    Gerçek interaktif OTP doğrulama - tek komutla 3 hak sistemi
    """
    # Aktif OTP kodu bul
    otp_record = db.query(OTPCode).filter(
        OTPCode.user_id == int(otp_data.user_id),
        OTPCode.used == False,
        OTPCode.expires_at > datetime.utcnow()
    ).order_by(OTPCode.created_at.desc()).first()
    
    if not otp_record:
        return {
            "message": "Aktif OTP kodu bulunamadı",
            "status": "error",
            "action": "request_new_otp"
        }
    
    # 3 hak kontrolü
    attempts = getattr(otp_record, 'attempts', 0) or 0
    max_attempts = getattr(otp_record, 'max_attempts', 3) or 3

    if attempts >= max_attempts:
        # OTP'yi kullanıldı olarak işaretle
        db.query(OTPCode).filter(OTPCode.id == otp_record.id).update({"used": True})
        db.commit()
        return {
            "message": "Maksimum deneme hakkı aşıldı. İşlem iptal edildi.",
            "status": "error",
            "action": "transaction_cancelled"
        }

    # OTP kodu kontrolü
    if str(otp_record.code) != otp_data.code:
        # Yanlış kod - deneme sayısını artır
        new_attempts = attempts + 1
        db.query(OTPCode).filter(OTPCode.id == otp_record.id).update({"attempts": new_attempts})
        db.commit()
        
        remaining = max_attempts - new_attempts
        if remaining > 0:
            return {
                "message": f"Yanlış OTP kodu, tekrar deneyiniz (Kalan hak: {remaining})",
                "status": "retry",
                "remaining_attempts": remaining,
                "action": "enter_code_again",
                "prompt": "OTP kodunu giriniz:"
            }
        else:
            # Maksimum deneme hakkı aşıldı - OTP'yi kullanıldı olarak işaretle
            db.query(OTPCode).filter(OTPCode.id == otp_record.id).update({"used": True})
            db.commit()
            return {
                "message": "Maksimum deneme hakkı aşıldı. İşlem iptal edildi.",
                "status": "error",
                "action": "transaction_cancelled"
            }
    
    # Doğru kod - OTP'yi kullanıldı olarak işaretle
    db.query(OTPCode).filter(OTPCode.id == otp_record.id).update({"used": True})
    db.commit()
    
    return {
        "message": "OTP doğrulama başarılı. İşlem onaylandı.",
        "user_id": otp_data.user_id,
        "provider": "email",
        "otp_id": otp_record.id,
        "success": True,
        "status": "success",
        "action": "transaction_approved"
    }

@app.post("/transfer/request")
async def request_transfer(transfer: TransferRequest, db: Session = Depends(get_db)):
    """Para transfer isteği"""
    try:
        # Kullanıcı var mı kontrol et
        user = db.query(User).filter(User.id == int(transfer.user_id)).first()
        if not user:
            raise HTTPException(status_code=404, detail="Kullanıcı bulunamadı")
        
        # Transaction oluştur (pending status)
        db_transaction = Transaction(
            user_id=int(transfer.user_id),
            amount=transfer.amount,
            recipient_account=transfer.recipient_account,
            transaction_type="transfer",
            status="pending",
            voice_verified=False,
            otp_verified=False
        )
        
        db.add(db_transaction)
        db.commit()
        db.refresh(db_transaction)
        
        return {
            "message": "Transfer isteği alındı",
            "user_id": transfer.user_id,
            "amount": transfer.amount,
            "recipient": transfer.recipient_account,
            "transaction_id": db_transaction.id,
            "status": "pending_verification"
        }
        
    except HTTPException:
        raise
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail=f"Transfer hatası: {str(e)}")

@app.get("/transactions")
async def get_transactions(
    user_id: Optional[int] = None,
    status: Optional[str] = None,
    limit: int = 50,
    db: Session = Depends(get_db)
):
    """İşlem geçmişini getir"""
    try:
        query = db.query(Transaction)
        
        if user_id:
            query = query.filter(Transaction.user_id == user_id)
        
        if status:
            query = query.filter(Transaction.status == status)
        
        transactions = query.order_by(Transaction.created_at.desc()).limit(limit).all()
        
        return {
            "transactions": [
                {
                    "id": t.id,
                    "user_id": t.user_id,
                    "amount": str(t.amount),
                    "recipient_account": t.recipient_account,
                    "transaction_type": t.transaction_type,
                    "status": t.status,
                    "voice_verified": t.voice_verified,
                    "otp_verified": t.otp_verified,
                    "created_at": t.created_at.isoformat()
                }
                for t in transactions
            ],
            "count": len(transactions),
            "status": "success"
        }
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"İşlem geçmişi hatası: {str(e)}")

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
