from __future__ import annotations

import argparse
import json
import locale
import os
import re
import sys
import time
from pathlib import Path
from subprocess import run, CalledProcessError, CompletedProcess

# === Yol sabitleri ===
BASE_DIR = Path(__file__).resolve().parents[1]   # .../BankVoiceAuth
DATA_DIR = BASE_DIR / "data"
OTP_DIR  = DATA_DIR / "otp"

# === Varsayılanlar ===
AMOUNT_THRESHOLD_DEFAULT = 1500.0
VERIFY_DURATION_DEFAULT  = 10               # saniye (int gönderiyoruz)
VOICE_THRESHOLD_DEFAULT  = 0.30
TRIM_TOP_DB_DEFAULT      = 25.0
MIN_DURATION_DEFAULT     = 1.0

# --- Ortam/yerel ayar ---
PREFERRED_ENCODING = locale.getpreferredencoding(False) or "utf-8"


def eprint(*args, **kwargs):
    """stderr'e güvenli yaz."""
    print(*args, file=sys.stderr, **kwargs)


def safe_print(text: str, end: str = "\n"):
    """
    Konsola güvenli yazım. Çocuğu (subprocess) UTF-8 çözüyoruz, burada direkt basıyoruz.
    Windows'ta cp1254 genelde Türkçe'yi destekliyor; emoji vs. kullanmıyoruz.
    """
    try:
        sys.stdout.write(text + end)
    except Exception:
        # En kötü ihtimal replace ile
        sys.stdout.write(text.encode("utf-8", "replace").decode(PREFERRED_ENCODING, "replace") + end)
    sys.stdout.flush()


def run_py(args: list[str], cwd: Path | None = None) -> CompletedProcess:
    """
    Python alt süreci UTF-8 ile çalıştır.
    - text=True + encoding='utf-8' ile güvenli çöz.
    - Çocuğa PYTHONIOENCODING=utf-8 geç (uyum).
    """
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"

    cp = run(
        [sys.executable, *map(str, args)],
        cwd=str(cwd or BASE_DIR),
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
        check=False,
        env=env,
    )
    return cp


# === Yardımcılar ===

def record_verify_audio(user_id: str, duration_sec: int) -> bool:
    """verify kaydı alır (src/record_audio.py)."""
    args = [
        Path(__file__).parent / "record_audio.py",
        "--mode", "verify",
        "--user", str(user_id),
        "--duration", str(int(duration_sec)),
    ]
    cp = run_py(args)
    if cp.returncode != 0:
        safe_print("[ERR] Ses doğrulama kaydı alınamadı.")
        if cp.stderr:
            eprint(cp.stderr)
        return False
    # Kullanıcıya görünen çıktıyı göster (bilgilendirme)
    if cp.stdout:
        safe_print(cp.stdout.strip())
    return True


def run_voice_match(user_id: str, voice_threshold: float, trim_top_db: float, min_duration: float) -> tuple[str | None, float | None, str]:
    """
    src/voice_match.py çalıştır; kararı ve anomaliyi stdout'tan ayıkla.
    Dönüş: (decision, anomaly, raw_stdout)
    decision -> "ONAY" | "EK_DOĞRULAMA_SMS" | "RED" | None
    anomaly  -> float | None
    """
    args = [
        Path(__file__).parent / "voice_match.py",
        "--user", str(user_id),
        "--threshold", str(float(voice_threshold)),
        "--trim-top-db", str(float(trim_top_db)),
        "--min-duration", str(float(min_duration)),
    ]
    cp = run_py(args)

    raw = (cp.stdout or "") + ("\n" + cp.stderr if cp.stderr else "")
    raw = raw.strip()

    if cp.returncode != 0:
        safe_print("[ERR] Ses eşleştirme sırasında hata oluştu.")
        if raw:
            eprint(raw)
        return None, None, raw

    if raw:
        safe_print(raw)

    # Kararı ayıkla
    decision = None
    # hem "KARAR: ONAY" hem de ascii varyantlarını yakalayalım
    m = re.search(r"KARAR:\s*([A-Z_ĞÖÜİŞÇ]+)", raw, flags=re.IGNORECASE)
    if m:
        val = m.group(1).upper()
        if "ONAY" in val:
            decision = "ONAY"
        elif "EK" in val:  # EK_DOĞRULAMA_SMS / EK_DOGRULAMA_SMS / benzeri
            decision = "EK_DOGRULAMA_EMAIL"
        elif "RED" in val:
            decision = "RED"

    # Anomaliyi ayıkla
    anomaly = None
    am = re.search(r"Anomali skoru:\s*([0-9]+(?:\.[0-9]+)?)", raw, flags=re.IGNORECASE)
    if am:
        try:
            anomaly = float(am.group(1))
        except Exception:
            anomaly = None

    return decision, anomaly, raw


# ===  MAIL OTP ===

def load_totp_secret(user_id: str) -> str | None:
    """data/otp/user-<id>.json içinden 'secret' oku."""
    json_path = OTP_DIR / f"user-{user_id}.json"
    if not json_path.exists():
        return None
    try:
        data = json.loads(json_path.read_text(encoding="utf-8"))
        return data.get("secret")
    except Exception:
        return None


def verify_totp(user_id: str, code: str) -> bool:
    """pyotp ile TOTP doğrula."""
    try:
        import pyotp
    except Exception:
        safe_print("[ERR] pyotp kütüphanesi yüklü değil. TOTP doğrulaması yapılamaz.")
        return False

    secret = load_totp_secret(user_id)
    if not secret:
        safe_print("[ERR] Bu müşteri için TOTP secret bulunamadı. Önce QR ile kayıt yapın.")
        return False

    code = code.strip().replace(" ", "")
    if not code.isdigit():
        return False

    totp = pyotp.TOTP(secret)
    # 30s +/- 1 pencere toleransı
    return bool(totp.verify(code, valid_window=1))


def ask_totp(user_id: str, max_tries: int = 3) -> bool:
    """Konsoldan TOTP kodu iste (anında prompt + flush)."""
    for left in range(max_tries, 0, -1):
        safe_print("OTP kodunu giriniz (TOTP): ", end="")
        sys.stdout.flush()
        try:
            code = input().strip()
        except EOFError:
            return False
        ok = verify_totp(user_id, code)
        safe_print("[OK] TOTP dogrulama: " + ("SUCCESS" if ok else "FAILED"))
        if ok:
            return True
        if left - 1 > 0:
            safe_print(f"[WARN] Kod hatali. Kalan hak: {left-1}")
    return False


def sms_demo_flow(show_otp: bool = False, max_tries: int = 3) -> bool:
    """Gerçek SMS değil; 6 haneli kod üretir, kullanıcıdan ister."""
    import random
    otp = f"{random.randint(0, 999999):06d}"
    if show_otp:
        safe_print(f"[DEMO SMS] OTP: {otp}")

    for left in range(max_tries, 0, -1):
        safe_print("OTP kodunu giriniz (SMS): ", end="")
        sys.stdout.flush()
        try:
            code = input().strip()
        except EOFError:
            return False
        if code.replace(" ", "") == otp:
            safe_print("[OK] SMS OTP dogrulandi.")
            return True
        if left - 1 > 0:
            safe_print(f"[WARN] Kod hatali. Kalan hak: {left-1}")
    return False


def ask_email_otp(user_id: str, max_tries: int = 3) -> bool:
    """Email ile OTP gönderir ve kullanıcıdan kod ister."""
    try:
        from database import SessionLocal, User
        from email_otp import generate_otp_code, send_otp_email
    except Exception as e:
        safe_print(f"[ERR] Email OTP modulu yuklenemedi: {e}")
        return False

    db = SessionLocal()
    user = db.query(User).filter(User.id == int(user_id)).first()
    db.close()

    if not user:
        safe_print("[ERR] Kullanici bulunamadi.")
        return False

    user_email = str(user.email)
    user_name = str(user.name)

    otp_code = generate_otp_code()

    safe_print(f"[INFO] Email OTP gonderiliyor: {user_email}")

    if not send_otp_email(user_email, otp_code, user_name):
        safe_print("[ERR] Email gonderilemedi.")
        return False

    safe_print("[OK] Email gonderildi.")

    for left in range(max_tries, 0, -1):
        safe_print("OTP kodunu giriniz (Email): ")
        sys.stdout.flush()

        try:
            code = input().strip().replace(" ", "")
        except EOFError:
            return False

        if code == otp_code:
            safe_print("[OK] Email OTP dogrulandi.")
            return True

        if left - 1 > 0:
            safe_print(f"[WARN] Kod hatali. Kalan hak: {left-1}")

    return False


# === Otomatik enroll (OTP sonrası) ===

def auto_enroll_after_otp(user_id: str, samples: int, each_duration: int) -> None:
    """OTP sonrası kullanıcıdan N adet enroll kaydı al."""
    if samples <= 0 or each_duration <= 0:
        return
    safe_print(f"[INFO] OTP sonrasi otomatik enroll basliyor (adet={samples}, sure={each_duration}s)...")
    for i in range(1, samples + 1):
        safe_print(f"[INFO] Enroll {i}/{samples} aliniyor...")
        args = [
            Path(__file__).parent / "record_audio.py",
            "--mode", "enroll",
            "--user", str(user_id),
            "--duration", str(int(each_duration)),
        ]
        cp = run_py(args)
        if cp.stdout:
            safe_print(cp.stdout.strip())
        if cp.returncode != 0:
            safe_print("[WARN] Enroll kaydi alinamadi, atlaniyor.")
            if cp.stderr:
                eprint(cp.stderr)
    safe_print("[OK] OTP sonrasi enroll islemi tamamlandi.")


def register_customer_flow() -> int:
    safe_print("")
    safe_print("=== YENI MUSTERI OLUSTURMA ===")

    name = input("Ad Soyad: ").strip()
    phone = input("Telefon: ").strip()
    email = input("Email: ").strip()

    try:
        from database import SessionLocal, User, VoiceEnrollment as VoiceEnrollmentORM, Transaction
        from record_audio import record_voice
        from extract_mfcc import extract_mfcc_features
        import tempfile
        import shutil
        import numpy as np
        from datetime import datetime

        db = SessionLocal()

        existing_phone = db.query(User).filter(User.phone == phone).first()
        if existing_phone:
            safe_print(f"[ERR] Bu telefon numarasi zaten kayitli. Kullanici ID: {existing_phone.id}")
            db.close()
            return 0

        existing_email = db.query(User).filter(User.email == email).first()
        if existing_email:
            safe_print(f"[ERR] Bu e-posta adresi zaten kayitli. Kullanici ID: {existing_email.id}")
            db.close()
            return 0

        user = User(name=name, phone=phone, email=email)
        db.add(user)
        db.commit()
        db.refresh(user)

        user_id = int(getattr(user, "id"))

        enroll_dir = DATA_DIR / "enroll" / str(user_id)
        enroll_dir.mkdir(parents=True, exist_ok=True)

        safe_print("")
        safe_print(f"[OK] Musteri olusturuldu. Kullanici ID: {user_id}")
        safe_print("[INFO] 3 adet ses kaydi alinacak.")
        safe_print('[INFO] Her kayitta su cumleyi soyleyin: "Merhaba ben [ADINIZ]"')

        audio_paths = []
        mfcc_list = []

        for i in range(1, 4):
            safe_print("")
            safe_print(f"[INFO] {i}/3. ses kaydi basliyor...")

            temp_dir = Path(tempfile.mkdtemp())

            try:
                record_voice(target_dir=temp_dir, duration=5, samplerate=44100)

                wav_files = list(temp_dir.glob("*.wav"))
                if not wav_files:
                    safe_print(f"[ERR] {i}. ses kaydi alinamadi.")
                    continue

                source_file = wav_files[0]
                audio_path = enroll_dir / f"enroll_{i}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.wav"

                shutil.move(str(source_file), str(audio_path))

                mfcc_data = extract_mfcc_features(audio_path)
                audio_paths.append(str(audio_path))
                mfcc_list.append(mfcc_data)

                safe_print(f"[OK] {i}. kayit tamamlandi.")

            finally:
                shutil.rmtree(temp_dir, ignore_errors=True)

        if len(mfcc_list) < 3:
            safe_print("[ERR] 3 ses kaydi tamamlanamadi.")
            db.close()
            return 0

        def mfcc_dict_to_vector(mfcc_obj):
            values = []
            for key, value in mfcc_obj.items():
                if isinstance(value, (int, float)):
                    values.append(float(value))
            return np.array(values, dtype=np.float32)

        vectors = [mfcc_dict_to_vector(mfcc) for mfcc in mfcc_list]
        average_vector = np.mean(np.stack(vectors, axis=0), axis=0)

        common_voice_profile = {
            "sample_count": 3,
            "audio_paths": audio_paths,
            "average_vector": average_vector.tolist(),
            "created_at": datetime.now().isoformat(),
            "enrollment_phrase": "Merhaba ben ADINIZ"
        }

        voice_enrollment = VoiceEnrollmentORM(
            user_id=user_id,
            audio_file_path=";".join(audio_paths),
            mfcc_features=json.dumps(common_voice_profile, ensure_ascii=False),
            quality_score=0.85
        )

        db.add(voice_enrollment)
        db.commit()
        db.refresh(voice_enrollment)
        db.close()

        safe_print("")
        safe_print("[OK] 3 ses kaydindan ortak ses profili olusturuldu.")
        safe_print(f"[OK] Kullanici ID: {user_id}")
        return int(user_id)

    except Exception as e:
        safe_print(f"[ERR] Musteri olusturma hatasi: {e}")
        return 0


def save_transaction_result(
    user_id,
    amount,
    status,
    voice_verified,
    otp_verified,
    decision,
    anomaly,
    raw
):
    try:
        from database import SessionLocal, Transaction

        cosine_score = None
        l2_distance = None

        cos_match = re.search(r"Cosine:\s*([0-9.]+)", raw or "")
        l2_match = re.search(r"L2:\s*([0-9.]+)", raw or "")

        if cos_match:
            cosine_score = float(cos_match.group(1))

        if l2_match:
            l2_distance = float(l2_match.group(1))

        db = SessionLocal()

        transaction = Transaction(
            user_id=int(user_id),
            amount=float(amount),
            status=status,
            voice_verified=voice_verified,
            otp_verified=otp_verified,
            cosine_score=cosine_score,
            l2_distance=l2_distance,
            anomaly_score=float(anomaly) if anomaly is not None else None,
            decision=decision
        )

        db.add(transaction)
        db.commit()
        db.close()

        safe_print("[OK] Islem veritabanina kaydedildi.")

    except Exception as e:
        safe_print(f"[ERR] Veritabani kaydi basarisiz: {e}")


# === Ana iş akışı ===

def main() -> int:
    ap = argparse.ArgumentParser(description="Para transfer akışı (ses + OTP)")
    ap.add_argument("--user",  help="Kullanici ID")
    ap.add_argument("--amount", type=float, help="Tutar (TL)")

    ap.add_argument("--amount-threshold", type=float, default=AMOUNT_THRESHOLD_DEFAULT,
                    help=f"Ses dogrulama esigi (TL). Varsayilan: {AMOUNT_THRESHOLD_DEFAULT:.0f}")

    ap.add_argument("--duration", type=int, default=VERIFY_DURATION_DEFAULT,
                    help=f"Verify kayit suresi (sn). Varsayilan: {VERIFY_DURATION_DEFAULT}")

    ap.add_argument("--threshold", type=float, default=VOICE_THRESHOLD_DEFAULT,
                    help=f"Ses esigi (cosine) Varsayilan: {VOICE_THRESHOLD_DEFAULT}")

    ap.add_argument("--trim-top-db", type=float, default=TRIM_TOP_DB_DEFAULT,
                    help=f"Ses sessizlik kirpma (dB). Varsayilan: {TRIM_TOP_DB_DEFAULT}")

    ap.add_argument("--min-duration", type=float, default=MIN_DURATION_DEFAULT,
                    help=f"Minimum konusma suresi (sn). Varsayilan: {MIN_DURATION_DEFAULT}")

    ap.add_argument("--otp-provider", choices=["email", "sms"], default="email",
                    help="OTP saglayicisi: email | sms(demo)")

    ap.add_argument("--show-otp", action="store_true",
                    help="SMS DEMO icin OTP'yi konsolda goster")

    ap.add_argument("--force-otp", action="store_true",
                    help="Ses onayi olsa bile OTP zorla")

    ap.add_argument("--post-otp-samples", type=int, default=0,
                    help="OTP sonrasi otomatik enroll adet (0=kapali)")

    ap.add_argument("--post-otp-duration", type=int, default=4,
                    help="OTP sonrasi her enroll kaydi suresi (sn)")

    args = ap.parse_args()
    safe_print("")
    safe_print("===================================")
    safe_print("        BANKVOICEAUTH")
    safe_print("===================================")
    safe_print("1 - Yeni musteri olustur")
    safe_print("2 - Mevcut musteri ile para transferi yap")
    safe_print("3 - Cikis")
    safe_print("")

    secim = input("Seciminiz: ").strip()

    if secim == "1":
        safe_print("[INFO] Yeni musteri olusturma akisi baslatiliyor.")
        register_customer_flow()
        return 0

    elif secim == "2":
        safe_print("[INFO] Para transferi akisi baslatiliyor.")

    elif secim == "3":
        safe_print("Cikis yapildi.")
        return 0

    else:
        safe_print("[ERR] Gecersiz secim.")
        return 1

    #kullanıcı bilgilerini terminalden iste
    if args.user is None:
        user_id = input("kullanici ID: ").strip()
    else:
        user_id = str(args.user)

    if args.amount is None:
        amount = float(input("Transfer tutari (TL): "))
    else:
        amount = float(args.amount)

    safe_print(f"[INFO] Müşteri: {user_id} | Tutar: {amount:.2f} TL")
    safe_print(f"[INFO] Ses dogrulama esigi: {args.amount_threshold:.0f} TL ve uzeri")

    # 1) Eşik altı: direkt onay
    if amount < args.amount_threshold:
        safe_print("[INFO] Esik alti: ses dogrulama gerekmiyor.")
        safe_print("=> NIHAI KARAR: ONAY")

        save_transaction_result(
            user_id=user_id,
            amount=amount,
            status="approved",
            voice_verified=False,
            otp_verified=False,
            decision="ONAY_LIMIT_ALTI",
            anomaly=None,
            raw=""
        )

        return 0

    try:
        from liveness_check import get_today_phrase, check_liveness_text
    except Exception as e:
        safe_print(f"[ERR] Liveness modlulu yuklenemedi: {e}")
        return 1

    expected_phrase = get_today_phrase()

    safe_print("")
    safe_print("[INFO] Lutfen asagidaki cumleyi söyleyin:")
    safe_print(f'"{expected_phrase}"')
    safe_print("")

    # spoken_text = input("Soylediginiz cumleyi yazin: ").strip()

    # liveness_result = check_liveness_text(spoken_text)

    # if not liveness_result["passed"]:
    #   safe_print("[ERR] Tarih dogrulamasi basarisiz.")
    #    safe_print(f"[INFO] Beklenen cumle: {expected_phrase}")
    #   safe_print("=> NIHAI KARAR: RED")
    #   return 1

    # safe_print("[OK] Tarih dogrulamasi basarili.")

    # 2) Ses doğrulaması gerekli
    # Önce verify kaydı
    safe_print("[INFO] Verify kaydi aliniyor...")
    if not record_verify_audio(user_id, duration_sec=args.duration):
        safe_print("=> NIHAI KARAR: RED")

        save_transaction_result(
            user_id=user_id,
            amount=amount,
            status="rejected",
            voice_verified=False,
            otp_verified=False,
            decision="RED_KAYIT_HATASI",
            anomaly=None,
            raw=""
        )

        return 1

    verify_dir = DATA_DIR / "verify" / str(user_id)
    verify_files = sorted(verify_dir.glob("*.wav"))

    if not verify_files:
        safe_print("[ERR] Verify ses dosyasi bulunamadi.")
        safe_print("=> NIHAI KARAR: RED")

        save_transaction_result(
            user_id=user_id,
            amount=amount,
            status="rejected",
            voice_verified=False,
            otp_verified=False,
            decision="RED_VERIFY_YOK",
            anomaly=None,
            raw=""
        )

        return 1

    verify_audio_path = verify_files[-1]

    from speech_to_text import speech_to_text

    spoken_text = speech_to_text(str(verify_audio_path))
    safe_print(f"[INFO] Sesten algilanan metin: {spoken_text}")

    liveness_result = check_liveness_text(spoken_text)

    if not liveness_result["passed"]:
        safe_print("[ERR] Tarih dogrulamasi basarisiz.")
        safe_print(f"[INFO] Beklenen cumle: {expected_phrase}")
        safe_print("=> NIHAI KARAR: RED")

        save_transaction_result(
            user_id=user_id,
            amount=amount,
            status="rejected",
            voice_verified=False,
            otp_verified=False,
            decision="RED_LIVENESS",
            anomaly=None,
            raw=""
        )

        return 1

    safe_print("[OK] Tarih dogrulamasi basarili.")

    # voice_match
    safe_print("[INFO] Ses eslestirme calisiyor...")
    decision, anomaly, raw = run_voice_match(
        user_id=user_id,
        voice_threshold=args.threshold,
        trim_top_db=args.trim_top_db,
        min_duration=args.min_duration,
    )

    # Enroll yoksa (voice_match hata verdi) -> OTP-first + opsiyonel auto-enroll
    if decision is None and ("Enroll WAV bulunamad" in raw or "bulunamad" in raw):
        safe_print("[WARN] Bu müşteri icin enroll kayit yok.")
        safe_print("[INFO] OTP ile kimlik dogrulamasi istenecek.")
        otp_ok = False
        if args.otp_provider == "email":
            otp_ok = ask_email_otp(user_id)
        else:
            otp_ok = sms_demo_flow(show_otp=args.show_otp)

        if not otp_ok:
            safe_print("[ERR] OTP dogrulanamadi.")
            safe_print("=> NIHAI KARAR: RED")

            save_transaction_result(
                user_id=user_id,
                amount=amount,
                status="rejected",
                voice_verified=False,
                otp_verified=False,
                decision="RED_OTP",
                anomaly=anomaly,
                raw=raw
            )

            return 1

        safe_print("[OK] OTP dogrulandi.")
        # Otomatik enroll
        auto_enroll_after_otp(user_id, args.post_otp_samples, args.post_otp_duration)
        safe_print("=> NIHAI KARAR: ONAY")

        save_transaction_result(
            user_id=user_id,
            amount=amount,
            status="approved",
            voice_verified=False,
            otp_verified=True,
            decision="ONAY_OTP",
            anomaly=anomaly,
            raw=raw
        )

        return 0

    # Ses karari ciktiysa:
    if decision == "ONAY" and not args.force_otp:
        safe_print("[OK] Ses onayi ve kalite uygun.")
        safe_print("=> NIHAI KARAR: ONAY")

        save_transaction_result(
            user_id=user_id,
            amount=amount,
            status="approved",
            voice_verified=True,
            otp_verified=False,
            decision=decision,
            anomaly=anomaly,
            raw=raw,
        )

        return 0

    # Ses onay degilse veya force_otp aciksa -> OTP
    safe_print("[WARN] Ses karari onay degil veya force_otp acik; ek dogrulama gerekli.")
    otp_ok = False
    if args.otp_provider == "email":
        otp_ok = ask_email_otp(user_id)
    else:
        otp_ok = sms_demo_flow(show_otp=args.show_otp)

    if not otp_ok:
        safe_print("[ERR] OTP dogrulanamadi.")
        safe_print("=> NIHAI KARAR: RED")

        save_transaction_result(
            user_id=user_id,
            amount=amount,
            status="rejected",
            voice_verified=False,
            otp_verified=False,
            decision=decision or "RED_OTP",
            anomaly=anomaly,
            raw=raw
        )

        return 1

    safe_print("[OK] OTP dogrulandi.")
    safe_print("=> NIHAI KARAR: ONAY")

    save_transaction_result(
        user_id=user_id,
        amount=amount,
        status="approved",
        voice_verified=False,
        otp_verified=True,
        decision="ONAY_OTP",
        anomaly=anomaly,
        raw=raw
    )

    return 0


if __name__ == "__main__":
    sys.exit(main())