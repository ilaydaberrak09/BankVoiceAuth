from __future__ import annotations
from pathlib import Path
import argparse
import subprocess
import sys
import json
import re
import time

# ============== Proje dizinleri ==============
BASE_DIR = Path(__file__).resolve().parents[1]   # .../BankVoiceAuth
DATA_DIR = BASE_DIR / "data"
ENROLL_DIR = DATA_DIR / "enroll"
VERIFY_DIR = DATA_DIR / "verify"
OTP_DIR    = DATA_DIR / "otp"

# ============== Yardımcılar ==============
def run_py(script_rel: str, args: list[str]) -> subprocess.CompletedProcess:
    """
    Alt komutu güvenli şekilde çalıştırır; UTF-8 + errors='replace' ile okur.
    """
    script_path = str(BASE_DIR / script_rel)
    cp = subprocess.run(
        [sys.executable, script_path, *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return cp

def count_wavs(p: Path) -> int:
    return len(list(p.glob("*.wav")))

def parse_voice_decision(stdout: str) -> tuple[str|None, float|None]:
    """
    voice_match.py çıktısından KARAR ve (varsa) anomali skorunu ayıklar.
    Döner: ("ONAY" | "EK_DOĞRULAMA_SMS" | "RED" | None, anomaly or None)
    """
    decision = None
    anomaly = None

    # "KARAR: ONAY" satırı
    for line in stdout.splitlines():
        if "KARAR:" in line:
            m = re.search(r"KARAR:\s*([A-ZÇĞİÖŞÜ_]+)", line)
            if m:
                decision = m.group(1).strip()
        if "Anomali" in line and ":" in line:
            m2 = re.search(r"Anomali:\s*([0-9]+(\.[0-9]+)?)", line)
            if m2:
                try:
                    anomaly = float(m2.group(1))
                except ValueError:
                    pass
    return decision, anomaly

def user_enroll_dir(user_id: str|int) -> Path:
    return ENROLL_DIR / str(user_id)

def user_verify_dir(user_id: str|int) -> Path:
    return VERIFY_DIR / str(user_id)

# --------- TOTP doğrulama ---------
def verify_totp_for_user(user_id: str|int, code: str) -> bool:
    """
    data/otp/user-<id>.json içindeki secret ile TOTP doğrular.
    Not: pyotp gerekir. (pip install pyotp)
    """
    try:
        import pyotp
    except ImportError:
        print("[ERR] TOTP için 'pyotp' gerekli. Kurulum: pip install pyotp")
        return False

    secret_path = OTP_DIR / f"user-{user_id}.json"
    if not secret_path.exists():
        print(f"[ERR] TOTP secret bulunamadı: {secret_path}")
        print("      Enroll: python -u src/otp_totp.py --enroll --user", user_id)
        return False

    try:
        data = json.loads(secret_path.read_text(encoding="utf-8"))
        secret = data.get("secret")
        if not secret:
            print("[ERR] Secret JSON'da 'secret' alanı yok.")
            return False
    except Exception as e:
        print("[ERR] Secret okunamadı:", e)
        return False

    # 30s pencere, küçük drift'e tolerans (valid_window=1 → ±30s)
    totp = pyotp.TOTP(secret)
    return bool(totp.verify(code.replace(" ", ""), valid_window=1))

# --------- OTP adımı (sms demo veya totp) ---------
def otp_flow(user_id: str|int, provider: str, show_otp: bool) -> bool:
    """
    provider: 'sms' (demo) veya 'totp'
    True dönerse OTP BAŞARILI demektir.
    """
    if provider == "sms":
        # DEMO: rastgele 6 haneli kod üret ve göster
        import secrets
        code = f"{secrets.randbelow(1_000_000):06d}"
        if show_otp:
            print(f"[DEBUG] OTP (test): {code}")
        print("[DEMO SMS] OTP gönderildi (simülasyon).")
        for left in range(3, 0, -1):
            entered = input(f"OTP kodunu giriniz ({left} hak): ").strip()
            if entered == code:
                print("[OK] SMS OTP doğrulandı.")
                return True
            print("[WARN] Kod hatalı.")
        print("[ERR] OTP doğrulanamadı.")
        return False

    elif provider == "totp":
        for left in range(3, 0, -1):
            entered = input("OTP kodunu giriniz (TOTP): ").strip()
            ok = verify_totp_for_user(user_id, entered)
            print(f"[OK] TOTP doğrulama: {'BAŞARILI' if ok else 'BAŞARISIZ'}")
            if ok:
                print("[OK] TOTP doğrulandı.")
                return True
            print(f"[WARN] Kod hatalı. Kalan hak: {left-1}")
        print("[ERR] OTP doğrulanamadı.")
        return False

    else:
        print("[ERR] Desteklenmeyen OTP sağlayıcı:", provider)
        return False

# --------- OTP sonrası otomatik ENROLL ---------
def post_otp_auto_enroll(user_id: str|int, samples: int|None, duration: int) -> None:
    """
    samples:
      - None ise: Kullanıcıda enroll yoksa otomatik 2 alınır, varsa 0.
      - 0/1/2/... verilirse: Direkt o sayı kadar alınır.
    """
    enroll_dir = user_enroll_dir(user_id)
    exists = count_wavs(enroll_dir)

    if samples is None:
        to_take = 2 if exists == 0 else 0
    else:
        to_take = max(0, int(samples))

    if to_take <= 0:
        return

    print(f"[INFO] OTP sonrası otomatik enroll başlıyor (adet={to_take}, süre={duration}s)...")
    for i in range(1, to_take + 1):
        print(f"[INFO] Enroll {i}/{to_take} alınıyor...")
        cp = run_py("src/record_audio.py", [
            "--mode", "enroll",
            "--user", str(user_id),
            "--duration", str(int(duration)),
        ])
        if cp.returncode != 0:
            print("[ERR] Enroll alınamadı.")
            if cp.stderr:
                print(cp.stderr)
            else:
                print(cp.stdout)
            break
        print(cp.stdout.strip())
        # Kullanıcıya nefes payı
        time.sleep(0.5)
    print("[OK] OTP sonrası enroll işlemi tamamlandı.")

# ============== Ana akış ==============
def main() -> int:
    p = argparse.ArgumentParser(description="Transfer akışı (ses + OTP)")
    p.add_argument("--user", required=True, help="Müşteri ID")
    p.add_argument("--amount", required=True, type=float, help="Tutar (TL)")
    p.add_argument("--amount-threshold", type=float, default=1000.0,
                   help="Bu tutar ve üzeri işlemlerde ses doğrulama istenir.")

    # Ses doğrulama parametreleri
    p.add_argument("--duration", type=int, default=5, help="verify kayıt süresi (sn)")
    p.add_argument("--threshold", type=float, default=0.82, help="cosine eşik (0-1)")
    p.add_argument("--trim-top-db", type=float, default=25.0)
    p.add_argument("--min-duration", type=float, default=1.0)

    # OTP seçenekleri
    p.add_argument("--otp-provider", choices=["sms", "totp"], default="sms",
                   help="OTP sağlayıcı: sms (demo) veya totp")
    p.add_argument("--show-otp", action="store_true",
                   help="Demo SMS için kodu konsolda göster")
    p.add_argument("--force-otp", action="store_true",
                   help="Sesi geçsen bile OTP iste")

    # Yeni: OTP sonrası otomatik ENROLL
    p.add_argument("--post-otp-samples", type=int, default=None,
                   help="OTP başarılı olursa alınacak enroll sayısı. "
                        "Varsayılan: enroll yoksa 2, varsa 0.")
    p.add_argument("--post-otp-duration", type=int, default=5,
                   help="Her bir post-OTP enroll süresi (sn).")

    args = p.parse_args()
    user_id = str(args.user)

    print(f"[INFO] Kullanıcı: {user_id} | Tutar: {args.amount:.2f} TL")
    print(f"[INFO] Ses doğrulama eşiği: {args.amount_threshold:.0f} TL ve üzeri")

    # 1) Eşik altı → direkt onay (force_otp yoksa)
    if args.amount < args.amount_threshold and not args.force_otp:
        print("[INFO] Eşik altı: ses doğrulama gerekmiyor.")
        print("=> NİHAİ KARAR: ONAY")
        return 0

    # 2) Enroll var mı?
    enroll_dir = user_enroll_dir(user_id)
    enroll_count = count_wavs(enroll_dir)

    # 3) Eğer enroll yoksa önce OTP ile kimlik doğrula → sonra enroll topla
    if enroll_count == 0:
        print("[WARN] Bu kullanıcı için enroll kayıt yok.")
        print("[INFO] OTP ile kimlik doğrulaması istenecek.")
        otp_ok = otp_flow(user_id, args.otp_provider, args.show_otp)
        if not otp_ok:
            print("=> NİHAİ KARAR: RED")
            return 1

        # OTP başarılı → otomatik enroll (varsayılan 2 adet)
        post_otp_auto_enroll(
            user_id,
            samples=args.post_otp_samples,         # None ise: yoksa 2, varsa 0
            duration=args.post_otp_duration
        )
        print("=> NİHAİ KARAR: ONAY")
        return 0

    # 4) Enroll varsa: verify kaydı al → voice_match
    print("[INFO] Verify kaydı alınıyor...")
    cp_rec = run_py("src/record_audio.py", [
        "--mode", "verify",
        "--user", user_id,
        "--duration", str(int(args.duration)),
    ])
    if cp_rec.returncode != 0:
        print("[ERR] Verify kaydı alınamadı.")
        if cp_rec.stderr:
            print(cp_rec.stderr)
        else:
            print(cp_rec.stdout)
        return 1
    print(cp_rec.stdout.strip())

    # voice_match
    print("[INFO] Ses eşleştirme çalışıyor...")
    cp_vm = run_py("src/voice_match.py", [
        "--user", user_id,
        "--threshold", str(args.threshold),
        "--trim-top-db", str(args.trim_top_db),
        "--min-duration", str(args.min_duration),
    ])
    if cp_vm.returncode != 0:
        print("[ERR] voice_match sırasında hata.")
        if cp_vm.stderr:
            print(cp_vm.stderr)
        if cp_vm.stdout:
            print(cp_vm.stdout)
        return 1

    out = cp_vm.stdout
    decision, anomaly = parse_voice_decision(out)
    if anomaly is not None and decision:
        print(f"[OK] Ses kararı: {decision} | Anomali: {anomaly:.2f}")
    elif decision:
        print(f"[OK] Ses kararı: {decision}")

    # 5) Ses onay ise ve force_otp yoksa → bitir
    if decision == "ONAY" and not args.force_otp:
        print("[OK] Ses onayı ve kalite uygun.")
        print("=> NİHAİ KARAR: ONAY")
        return 0

    # 6) Aksi halde OTP
    print("[WARN] Ses kararı onay değil veya force_otp açık; ek doğrulama gerekli.")
    otp_ok = otp_flow(user_id, args.otp_provider, args.show_otp)
    if not otp_ok:
        print("=> NİHAİ KARAR: RED")
        return 1

    # 7) OTP geçtiyse opsiyonel/en azından ilk kez enroll toplayalım
    post_otp_auto_enroll(
        user_id,
        samples=args.post_otp_samples,   # None ise: enroll yoksa 2, varsa 0
        duration=args.post_otp_duration
    )

    print("=> NİHAİ KARAR: ONAY")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
