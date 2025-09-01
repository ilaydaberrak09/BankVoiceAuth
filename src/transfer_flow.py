# src/transfer_flow.py
from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path
from typing import Tuple, Optional
from datetime import datetime

# --- Proje yolları
BASE_DIR = Path(__file__).resolve().parents[1]
SRC_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
VERIFY_DIR = DATA_DIR / "verify"
RESULTS_DIR = DATA_DIR / "results"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)

# src içinden otp_totp modülünü görebilmek için
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))
from otp_totp import verify as totp_verify, secret_path as totp_secret_path  # type: ignore


# ---------- yardımcılar ----------
def run_py(args: list[str]) -> Tuple[int, str, str]:
    """Alt süreç (python) çalıştır, UTF-8/replace ile güvenli oku."""
    p = subprocess.run(
        [sys.executable, *args],
        cwd=str(BASE_DIR),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return p.returncode, p.stdout, p.stderr


def run_record(user_id: str, duration: int) -> Optional[Path]:
    """verify kaydı al ve yolunu döndür; hata varsa None."""
    out = VERIFY_DIR / user_id
    out.mkdir(parents=True, exist_ok=True)
    code, so, se = run_py(["src/record_audio.py", "--mode", "verify", "--user", user_id, "--duration", str(int(duration))])
    if code != 0:
        print("[ERR] record_audio başarısız.")
        if se.strip():
            print(se.strip())
        return None
    # record_audio stdout'undan son oluşturulan dosyayı yakala
    m = re.search(r"Ses kaydedildi:\s*(.+\.wav)", so)
    if not m:
        print("[ERR] verify dosyası yakalanamadı.")
        return None
    path = Path(m.group(1).strip())
    print("[OK]", f"Ses kaydedildi: {path}")
    return path


def run_voice_match(user_id: str, threshold: float, trim_db: float, min_dur: float) -> Tuple[str, Optional[float]]:
    """voice_match.py çalıştır, KARAR ve (varsa) anomali skorunu döndür."""
    code, so, se = run_py([
        "src/voice_match.py",
        "--user", user_id,
        "--threshold", str(threshold),
        "--trim-top-db", str(trim_db),
        "--min-duration", str(min_dur),
    ])
    if code != 0:
        print("[ERR] voice_match sırasında hata.")
        if se.strip():
            print(se.strip())
        return "HATA", None

    # KARAR: ONAY / EK_DOĞRULAMA_SMS
    dec = "BILINMIYOR"
    m = re.search(r"KARAR:\s*([A-Z_]+)", so)
    if m:
        dec = m.group(1).strip()

    anom = None
    m2 = re.search(r"Anomali(?:\s*skoru)?:\s*([0-9.]+)", so)
    if m2:
        try:
            anom = float(m2.group(1))
        except ValueError:
            anom = None

    print("[OK]", f"Ses kararı: {dec}" + (f" | Anomali: {anom:.2f}" if anom is not None else ""))
    return dec, anom


# ---------- ana akış ----------
def main() -> int:
    ap = argparse.ArgumentParser(description="Para transferi + ses doğrulama + OTP")
    ap.add_argument("--user", required=True, help="Kullanıcı ID")
    ap.add_argument("--amount", required=True, type=float, help="Tutar (TL)")
    ap.add_argument("--amount-threshold", type=float, default=1000.0,
                    help="Bu tutar ve üzeri için ses doğrulama zorunlu (varsayılan: 1000)")
    ap.add_argument("--duration", type=int, default=5, help="Verify kayıt süresi (sn)")
    ap.add_argument("--threshold", type=float, default=0.82, help="Ses eşleşme eşiği (cosine)")
    ap.add_argument("--trim-top-db", type=float, default=25.0, help="Sessizlik kırpma dB")
    ap.add_argument("--min-duration", type=float, default=1.0, help="Konuşma min. süre (sn)")

    # OTP seçenekleri
    ap.add_argument("--otp-provider", choices=["sms", "totp", "none"], default="sms",
                    help="EK_DOĞRULAMA gerektiğinde hangi OTP yolu kullanılacak")
    ap.add_argument("--sms-provider", choices=["demo"], default="demo",
                    help="SMS için sağlayıcı (demo kalır)")
    ap.add_argument("--sms-to", default="+900000000000", help="SMS gidecek numara (demo)")
    ap.add_argument("--show-otp", action="store_true", help="Demo OTP'yi ekranda göster")
    ap.add_argument("--force-otp", action="store_true", help="Ses onaylasa bile OTP iste")
    ap.add_argument("--show-totp", action="store_true", help="TOTP akışında test için o anki kodu göster")

    args = ap.parse_args()

    user = str(args.user)
    amt = float(args.amount)
    print("[INFO]", f"Kullanıcı: {user} | Tutar: {amt:.2f} TL")
    print("[INFO]", f"Ses doğrulama eşiği: {args.amount_threshold:.0f} TL ve üzeri")

    # 1) Eşik kontrolü
    if amt < args.amount_threshold and not args.force_otp:
        print("[INFO] Eşik altı: ses doğrulama gerekmiyor.")
        print("=> NİHAİ KARAR: ONAY")
        return 0

    # 2) Verify kaydı
    print("[INFO] Verify kaydı alınıyor...")
    wav = run_record(user, args.duration)
    if not wav:
        print("=> NİHAİ KARAR: RED")
        return 2

    # 3) Ses eşleştirme
    print("[INFO] Ses eşleştirme çalışıyor...")
    decision, anom = run_voice_match(user, args.threshold, args.trim_top_db, args.min_duration)

    require_otp = args.force_otp or (decision != "ONAY")
    if not require_otp:
        print("[OK] Ses onayı ve kalite uygun.")
        print("=> NİHAİ KARAR: ONAY")
        return 0

    print("[WARN] Ses kararı onay değil; ek doğrulama gerekli.")

    # 4) OTP yolu
    if args.otp_provider == "none":
        print("[ERR] OTP kapalı iken ek doğrulama gerekiyor. İşlem reddedildi.")
        print("=> NİHAİ KARAR: RED")
        return 3

    if args.otp_provider == "totp":
        # secret var mı?
        if not totp_secret_path(user).exists():
            print("[ERR] Bu kullanıcı için TOTP secret yok. Önce şu komutla enroll edin:")
            print(f"     python -u src/otp_totp.py --enroll --user {user} --issuer BankVoiceAuth --label {user}")
            print("=> NİHAİ KARAR: RED")
            return 4

        if args.show_totp:
            # Test amaçlı: anlık kodu göstermek (gerçek hayatta gösterilmez)
            try:
                import json
                import pyotp  # type: ignore
                with totp_secret_path(user).open("r", encoding="utf-8") as f:
                    sec = json.load(f)["secret"]
                print("[DEBUG] TOTP (test):", pyotp.TOTP(sec).now())
            except Exception:
                pass

        # 3 hak ver
        for attempt in range(3):
            try:
                code = input("OTP kodunu giriniz (TOTP): ").strip()
            except KeyboardInterrupt:
                print("\n[ERR] Kullanıcı iptal etti.")
                print("=> NİHAİ KARAR: RED")
                return 5
            if totp_verify(user, code):
                print("[OK] TOTP doğrulandı.")
                print("=> NİHAİ KARAR: ONAY")
                return 0
            else:
                print("[WARN] Kod hatalı. Kalan hak:", 2 - attempt)
        print("[ERR] OTP doğrulanamadı.")
        print("=> NİHAİ KARAR: RED")
        return 6

    # sms (demo)
    if args.otp_provider == "sms":
        from random import randint
        otp = f"{randint(0, 999999):06d}"
        if args.show_otp:
            print("[DEBUG] OTP (test):", otp)
        print(f"[DEMO SMS] to={args.sms_to} body=BankVoiceAuth OTP Kodunuz: {otp}")
        print("[DEMO] SMS gönderildi (simülasyon).")
        for attempt in range(3):
            try:
                code = input("OTP kodunu giriniz (SMS): ").strip()
            except KeyboardInterrupt:
                print("\n[ERR] Kullanıcı iptal etti.")
                print("=> NİHAİ KARAR: RED")
                return 7
            if code == otp:
                print("[OK] SMS OTP doğrulandı.")
                print("=> NİHAİ KARAR: ONAY")
                return 0
            else:
                print("[WARN] Kod hatalı. Kalan hak:", 2 - attempt)
        print("[ERR] OTP doğrulanamadı.")
        print("=> NİHAİ KARAR: RED")
        return 8

    print("[ERR] Desteklenmeyen otp-provider:", args.otp_provider)
    print("=> NİHAİ KARAR: RED")
    return 9


if __name__ == "__main__":
    raise SystemExit(main())
