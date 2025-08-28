# src/transfer_flow.py
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import random
from pathlib import Path
from subprocess import run, CompletedProcess

# -----------------------
# Proje yolları / sabitler
# -----------------------
BASE_DIR = Path(__file__).resolve().parents[1]   # .../BankVoiceAuth
DATA_DIR = BASE_DIR / "data"
RESULTS_DIR = DATA_DIR / "results"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)

DEFAULT_AMOUNT_THRESHOLD = 1000.0  # TL
DEFAULT_VERIFY_DURATION = 5        # saniye
DEFAULT_COSINE_THRESHOLD = 0.82
DEFAULT_TRIM_TOP_DB = 25.0
DEFAULT_MIN_DURATION = 1.0         # saniye (trim sonrası)

ANOMALY_RISK_THRESHOLD = 0.70      # 0-1 arası (>= riskli -> ek doğrulama)
OTP_ATTEMPTS = 3                   # OTP deneme hakkı (demo)
OTP_DIGITS = 6                     # OTP uzunluğu

# -----------------------
# Yardımcı: güvenli subprocess
# -----------------------
def run_py(cmd: list[str]) -> CompletedProcess:
    """
    Aynı sanal ortamın Python'ı ile komut çalıştırır.
    stdout/stderr UTF-8 olarak okunur; hatalı karakterlerde 'replace' kullanılır.
    """
    return run(
        [sys.executable, *cmd],
        cwd=BASE_DIR,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        env=dict(os.environ, PYTHONIOENCODING="utf-8"),
    )

# -----------------------
# Verify kaydı alma
# -----------------------
def take_verify_record(user_id: str, duration_sec: int = DEFAULT_VERIFY_DURATION) -> bool:
    print("[INFO] Verify kaydı alınıyor...")
    cp = run_py([
        "src/record_audio.py",
        "--mode", "verify",
        "--user", user_id,
        "--duration", str(int(duration_sec)),
    ])
    if cp.returncode == 0:
        last = (cp.stdout or "").strip().splitlines()[-1:] or [""]
        print("[OK] " + last[0])
        return True
    else:
        print("[ERR] Verify kaydı alınamadı.")
        if cp.stdout:
            print(cp.stdout.strip())
        if cp.stderr:
            print(cp.stderr.strip())
        return False

# -----------------------
# voice_match çalıştır ve çıktıyı çözümle
# -----------------------
REPORT_PATH_RE = re.compile(r"Rapor:\s+(.+\.json)\s*$")

def run_voice_match(user_id: str,
                    cosine_threshold: float = DEFAULT_COSINE_THRESHOLD,
                    trim_top_db: float = DEFAULT_TRIM_TOP_DB,
                    min_duration: float = DEFAULT_MIN_DURATION) -> tuple[str | None, float | None, str | None]:
    """
    voice_match.py çağrılır. Konsol çıktısından rapor path'i ayıklanır,
    JSON rapordan decision ve anomaly.score okunur.

    Dönüş: (decision, anomaly_score, report_path)
    """
    print("[INFO] Ses eşleştirme çalışıyor...")
    cp = run_py([
        "src/voice_match.py",
        "--user", user_id,
        "--threshold", str(cosine_threshold),
        "--trim-top-db", str(trim_top_db),
        "--min-duration", str(min_duration),
    ])

    if cp.returncode != 0:
        print("[ERR] voice_match sırasında hata.")
        if cp.stdout:
            print(cp.stdout.strip())
        if cp.stderr:
            print(cp.stderr.strip())
        return None, None, None

    stdout = (cp.stdout or "")
    report_path = None
    for line in stdout.splitlines():
        m = REPORT_PATH_RE.search(line.strip())
        if m:
            report_path = m.group(1)
            break

    decision = None
    anomaly = None

    if report_path:
        try:
            p = Path(report_path)
            if not p.is_absolute():
                p = BASE_DIR / p
            with open(p, "r", encoding="utf-8", errors="replace") as f:
                data = json.load(f)
            decision = data.get("decision")
            anomaly = (data.get("anomaly") or {}).get("score")
        except Exception as e:
            print(f"[WARN] Rapor okunamadı: {report_path} -> {e}")

    if decision:
        if anomaly is not None:
            print(f"[OK] Ses kararı: {decision} | Anomali: {anomaly:.2f}")
        else:
            print(f"[OK] Ses kararı: {decision}")
    else:
        print("[WARN] Karar bilgisi bulunamadı.")

    return decision, anomaly, report_path

# -----------------------
# DEMO: SMS OTP akışı (simülasyon)
# -----------------------
def demo_sms_otp(user_id: str, attempts: int = OTP_ATTEMPTS, digits: int = OTP_DIGITS) -> bool:
    """
    Gerçek SMS entegrasyonu yerine DEMO için OTP üretir, "gönderildi" der ve kullanıcıdan girmesini ister.
    Doğru girilirse True, aksi halde False döner.
    """
    code = f"{random.randint(0, 10**digits - 1):0{digits}d}"
    print("[INFO] EK DOĞRULAMA: SMS OTP gerekiyor.")
    print("[DEMO] SMS gönderildi (simülasyon).")
    print(f"[DEMO] OTP (gösterim amaçlı): {code}")  # Gerçekte KESİNLİKLE YAZILMAZ!

    try:
        for left in range(attempts, 0, -1):
            entered = input(f"OTP kodunu giriniz ({left} hak): ").strip()
            if entered == code:
                print("[OK] SMS OTP doğrulandı.")
                return True
            else:
                print("[WARN] Hatalı kod.")
    except KeyboardInterrupt:
        print("\n[WARN] Kullanıcı OTP girişini iptal etti.")

    print("[ERR] SMS OTP doğrulanamadı.")
    return False

# -----------------------
# Ana akış
# -----------------------
def main() -> int:
    ap = argparse.ArgumentParser(description="Para transferi akışı (ses doğrulama + SMS OTP fallback)")
    ap.add_argument("--user", required=True, help="Müşteri ID")
    ap.add_argument("--amount", required=True, type=float, help="Transfer tutarı (TL)")
    ap.add_argument("--amount-threshold", type=float, default=DEFAULT_AMOUNT_THRESHOLD,
                    help=f"Ses doğrulama limit tutarı (TL). Varsayılan: {DEFAULT_AMOUNT_THRESHOLD}")
    ap.add_argument("--duration", type=int, default=DEFAULT_VERIFY_DURATION,
                    help=f"Verify kayıt süresi (sn). Varsayılan: {DEFAULT_VERIFY_DURATION}")
    ap.add_argument("--threshold", type=float, default=DEFAULT_COSINE_THRESHOLD,
                    help=f"Cosine eşik (0-1). Varsayılan: {DEFAULT_COSINE_THRESHOLD}")
    ap.add_argument("--trim-top-db", type=float, default=DEFAULT_TRIM_TOP_DB,
                    help=f"Sessizlik kırpma dB. Varsayılan: {DEFAULT_TRIM_TOP_DB}")
    ap.add_argument("--min-duration", type=float, default=DEFAULT_MIN_DURATION,
                    help=f"Trim sonrası min konuşma süresi (sn). Varsayılan: {DEFAULT_MIN_DURATION}")
    ap.add_argument("--sms-demo", action="store_true",
                    help="EK_DOĞRULAMA_SMS durumunda demo SMS OTP akışını çalıştır.")

    args = ap.parse_args()

    user_id = str(args.user)
    amount = float(args.amount)

    print(f"[INFO] Kullanıcı: {user_id} | Tutar: {amount:.2f} TL")
    print(f"[INFO] Ses doğrulama eşiği: {args.amount_threshold:.0f} TL ve üzeri")

    # Limit altı: direkt onay
    if amount < args.amount_threshold:
        print("[INFO] Limit altı: ses doğrulama gerekmiyor.")
        print("=> NİHAİ KARAR: ONAY")
        return 0

    # Limit ve üzeri: verify kaydı al ve eşleştirme yap
    if not take_verify_record(user_id=user_id, duration_sec=int(args.duration)):
        print("=> NİHAİ KARAR: EK_DOĞRULAMA_SMS (kayıt alınamadı)")
        return 0

    decision, anomaly, _ = run_voice_match(
        user_id=user_id,
        cosine_threshold=args.threshold,
        trim_top_db=args.trim_top_db,
        min_duration=args.min_duration,
    )

    # Varsayılan final karar
    final = "EK_DOĞRULAMA_SMS"

    # Ses kararını yorumla
    if decision == "ONAY":
        if (anomaly is None) or (anomaly < ANOMALY_RISK_THRESHOLD):
            print("[OK] Ses onayı ve kalite uygun.")
            final = "ONAY"
        else:
            print("[WARN] Anomali yüksek; ek doğrulama önerilir.")
            final = "EK_DOĞRULAMA_SMS"
    else:
        print("[WARN] Ses kararı onay değil; ek doğrulama gerekli.")
        final = "EK_DOĞRULAMA_SMS"

    # SMS DEMO (opsiyon)
    if final == "EK_DOĞRULAMA_SMS" and args.sms_demo:
        if demo_sms_otp(user_id):
            final = "ONAY"
        else:
            final = "RED"

    print(f"=> NİHAİ KARAR: {final}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
