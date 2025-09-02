# src/run_and_log.py
from __future__ import annotations
import argparse, subprocess, sys, re, csv
from pathlib import Path
from datetime import datetime

BASE_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = BASE_DIR / "data"
LOG_DIR = DATA_DIR / "logs"
LOG_FILE = LOG_DIR / "transactions.csv"

FIELDS = ["ts","user","amount","voice_decision","anomaly","otp_provider","otp_result","final_decision"]

def parse_output(text: str, otp_provider_cli: str|None) -> dict:
    user = None
    amount = None
    voice_decision = None
    anomaly = None
    otp_result = "SKIPPED"
    final_decision = None
    otp_provider = otp_provider_cli or "none"

    # Kullanıcı ve tutar (örn: "[INFO] Kullanıcı: 1001 | Tutar: 1500.00 TL")
    m = re.search(r"Kullanıcı:\s*(\d+)\s*\|\s*Tutar:\s*([\d\.]+)", text)
    if m:
        user = m.group(1)
        try:
            amount = float(m.group(2))
        except ValueError:
            amount = None

    # Ses kararı (son görüleni al)
    for line in text.splitlines():
        if "Ses kararı:" in line:
            m2 = re.search(r"Ses kararı:\s*([A-ZÇĞİÖŞÜ_]+)", line)
            if m2:
                voice_decision = m2.group(1)
            m3 = re.search(r"Anomali:\s*([0-9]+(?:\.[0-9]+)?)", line)
            if m3:
                try:
                    anomaly = float(m3.group(1))
                except ValueError:
                    anomaly = None

    # OTP sonucu
    if "OTP doğrulanamadı" in text:
        otp_result = "FAIL"
    elif "TOTP doğrulandı" in text or "SMS OTP doğrulandı" in text:
        otp_result = "SUCCESS"

    # Nihai karar
    m = re.search(r"=>\s*NİHAİ KARAR:\s*(\S+)", text)
    if m:
        final_decision = m.group(1)

    return {
        "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "user": user or "",
        "amount": amount if amount is not None else "",
        "voice_decision": voice_decision or "",
        "anomaly": anomaly if anomaly is not None else "",
        "otp_provider": otp_provider,
        "otp_result": otp_result,
        "final_decision": final_decision or "",
    }

def write_csv(row: dict):
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    new_file = not LOG_FILE.exists()
    with LOG_FILE.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        if new_file:
            w.writeheader()
        w.writerow(row)

def main():
    parser = argparse.ArgumentParser(description="Run transfer_flow.py and log summary to CSV")
    # Transfer_flow ile aynı argümanları geçiyoruz:
    parser.add_argument("--user", required=True)
    parser.add_argument("--amount", type=float, required=True)
    parser.add_argument("--amount-threshold", type=float, default=None)
    parser.add_argument("--duration", type=int, default=None)
    parser.add_argument("--threshold", type=float, default=None)
    parser.add_argument("--trim-top-db", type=float, default=None)
    parser.add_argument("--min-duration", type=float, default=None)
    parser.add_argument("--otp-provider", choices=["sms","totp"], default=None)
    parser.add_argument("--show-otp", action="store_true")
    parser.add_argument("--force-otp", action="store_true")

    args = parser.parse_args()

    # transfer_flow komutunu aynen inşa et
    cmd = [sys.executable, "src/transfer_flow.py",
           "--user", str(args.user),
           "--amount", str(args.amount)]
    if args.amount_threshold is not None:
        cmd += ["--amount-threshold", str(args.amount_threshold)]
    if args.duration is not None:
        cmd += ["--duration", str(args.duration)]
    if args.threshold is not None:
        cmd += ["--threshold", str(args.threshold)]
    if args.trim_top_db is not None:
        cmd += ["--trim-top-db", str(args.trim_top_db)]
    if args.min_duration is not None:
        cmd += ["--min-duration", str(args.min_duration)]
    if args.otp_provider:
        cmd += ["--otp-provider", args.otp_provider]
    if args.show_otp:
        cmd += ["--show-otp"]
    if args.force_otp:
        cmd += ["--force-otp"]

    # Çalıştır ve çıktıyı canlı göster + biriktir
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, encoding="utf-8", errors="replace")
    buf = []
    for line in proc.stdout:
        sys.stdout.write(line)
        buf.append(line)
    proc.wait()
    full = "".join(buf)

    # Parse & yaz
    row = parse_output(full, args.otp_provider)
    write_csv(row)
    print(f"[LOG] Yazıldı: {LOG_FILE}")

    return proc.returncode

if __name__ == "__main__":
    raise SystemExit(main())

       