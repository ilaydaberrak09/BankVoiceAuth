# src/transfer_flow.py
from __future__ import annotations
import argparse
import subprocess
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = BASE_DIR / "data"
RESULTS_DIR = DATA_DIR / "results"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)

def _run_py(args: list[str]):
    proc = subprocess.Popen(
        args,
        cwd=str(BASE_DIR),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    out, err = proc.communicate()
    return proc.returncode, out, err

def _parse_voice_match_stdout(stdout: str) -> dict:
    decision = None
    anomaly = None
    for line in stdout.splitlines():
        if "KARAR:" in line:
            decision = line.split("KARAR:")[-1].strip()
        if "Anomali skoru:" in line:
            try:
                part = line.split("Anomali skoru:")[1].split("(")[0].strip()
                anomaly = float(part.replace(",", "."))
            except Exception:
                pass
    return {"decision": decision, "anomaly": anomaly}

def _gen_otp(n: int = 6) -> str:
    import random, string
    return "".join(random.choice(string.digits) for _ in range(n))

def main():
    parser = argparse.ArgumentParser(description="Para transferi + Ses biyometrisi + SMS OTP")
    parser.add_argument("--user", required=True, help="Müşteri ID")
    parser.add_argument("--amount", type=float, required=True, help="Tutar (TL)")
    parser.add_argument("--amount-threshold", type=float, default=1000.0, help="Ses doğrulama eşiği (>=)")
    parser.add_argument("--duration", type=int, default=5, help="Verify kaydı süresi (sn)")

    parser.add_argument("--threshold", type=float, default=0.82)
    parser.add_argument("--trim-top-db", type=float, default=25.0)
    parser.add_argument("--min-duration", type=float, default=1.0)

    parser.add_argument("--sms-provider", choices=["demo", "twilio"], default="demo")
    parser.add_argument("--sms-to", type=str, help="Alıcı telefon (örn: +90XXXXXXXXXX)")
    parser.add_argument("--show-otp", action="store_true")

    args = parser.parse_args()

    user_id = str(args.user)
    amount = float(args.amount)

    print(f"[INFO] Kullanıcı: {user_id} | Tutar: {amount:.2f} TL")
    print(f"[INFO] Ses doğrulama eşiği: {args.amount_threshold:.0f} TL ve üzeri")

    if amount < args.amount_threshold:
        print("[INFO] Eşik altı: ses doğrulama gerekmiyor.")
        print("=> NİHAİ KARAR: ONAY")
        return 0

    # 1) Verify kaydı
    print("[INFO] Verify kaydı alınıyor...")
    rc, out, err = _run_py([
        sys.executable, "src/record_audio.py",
        "--mode", "verify", "--user", user_id,
        "--duration", str(int(args.duration)),
    ])
    if rc != 0:
        print("[ERR ] Verify kaydı alınamadı.")
        if err.strip(): print(err.strip())
        return 2
    for line in out.splitlines():
        if "Ses kaydedildi:" in line:
            print("[OK] " + line.strip())

    # 2) Ses eşleştirme
    print("[INFO] Ses eşleştirme çalışıyor...")
    rc, out, err = _run_py([
        sys.executable, "src/voice_match.py",
        "--user", user_id,
        "--threshold", str(args.threshold),
        "--trim-top-db", str(args.trim_top_db),
        "--min-duration", str(args.min_duration),
    ])
    if rc != 0:
        print("[ERR ] voice_match sırasında hata.")
        if err.strip(): print(err.strip())
        return 3

    parsed = _parse_voice_match_stdout(out)
    decision = parsed.get("decision")
    anomaly = parsed.get("anomaly")
    if decision:
        print(f"[OK] Ses kararı: {decision} | Anomali: {anomaly if anomaly is not None else '-'}")
    else:
        print("[WARN] Ses kararı tespit edilemedi; temkinli davranılacak.")
        decision = "EK_DOĞRULAMA_SMS"

    # 3) SMS OTP gerekiyorsa
    if decision != "ONAY":
        print("[WARN] Ses kararı onay değil; ek doğrulama gerekli.")
        print("[INFO] EK DOĞRULAMA: SMS OTP gerekiyor.")
        from sms_sender import get_sms_client
        sms_client = get_sms_client(args.sms_provider)

        otp = _gen_otp(6)
        if args.show_otp:
            print(f"[DEBUG] OTP (test): {otp}")

        sms_text = f"BankVoiceAuth OTP Kodunuz: {otp}"

        if args.sms_provider == "twilio":
            if not args.sms_to:
                print("[ERR ] Twilio için --sms-to zorunlu (örn: +90XXXXXXXXXX)")
                return 4
            res = sms_client.send(args.sms_to, sms_text)
            if not res.ok:
                print(f"[ERR ] SMS gönderilemedi: {res.error}")
                return 5
            print("[OK] SMS gönderildi.")
        else:
            sms_client.send(args.sms_to or "+900000000000", sms_text)
            print("[DEMO] SMS gönderildi (simülasyon).")

        for _ in range(3):
            entered = input("OTP kodunu giriniz (3 hak): ").strip()
            if entered == otp:
                print("[OK] SMS OTP doğrulandı.")
                print("=> NİHAİ KARAR: ONAY")
                return 0
            else:
                print("[WARN] OTP hatalı.")
        print("=> NİHAİ KARAR: RED")
        return 6

    print("=> NİHAİ KARAR: ONAY")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
