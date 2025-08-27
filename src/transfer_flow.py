# src/transfer_flow.py
from __future__ import annotations
import argparse
import json
import sys
import subprocess
from pathlib import Path
from glob import glob
from time import sleep

BASE_DIR = Path(__file__).resolve().parents[1]
RESULTS_DIR = BASE_DIR / "data" / "results"

VOICE_REQUIRED_MIN = 1000.0   # <<< 1000 TL ve ÜZERİ için ses doğrulama

def run_cmd(args: list[str]) -> int:
    """Alt komutu çalıştır, çıktıyı ekrana geçir."""
    print("$ " + " ".join(args))
    proc = subprocess.run(args, cwd=BASE_DIR)
    return proc.returncode

def latest_decision_json(user: str) -> Path | None:
    patt = str(RESULTS_DIR / f"decision_user-{user}_*.json")
    files = sorted(glob(patt))
    if not files:
        return None
    return Path(files[-1])

def main():
    p = argparse.ArgumentParser(description="Para transferi karar akışı (demo)")
    p.add_argument("--user", required=True, help="Müşteri ID (örn: 1001)")
    p.add_argument("--amount", required=True, type=float, help="Tutar (TL)")
    p.add_argument("--duration", type=float, default=5.0, help="Verify kayıt süresi (sn)")
    p.add_argument("--threshold", type=float, default=0.82, help="Cosine eşik (0–1)")
    p.add_argument("--trim-top-db", type=float, default=25.0, help="Sessizlik kırpma dB")
    p.add_argument("--min-duration", type=float, default=1.0, help="Konuşma min. süre (sn)")
    args = p.parse_args()

    user = str(args.user)
    amount = float(args.amount)

    print(f"📌 Kullanıcı: {user} | Tutar: {amount:.2f} TL")
    print(f"ℹ️  Ses doğrulama eşiği: {VOICE_REQUIRED_MIN:.0f} TL ve üzeri")

    # 1) Düşük meblağ kuralı
    if amount < VOICE_REQUIRED_MIN:
        print(f"💡 {VOICE_REQUIRED_MIN:.0f} TL altı: ses doğrulama gerekmiyor.")
        print("➡️  NİHAİ KARAR: ONAY")
        return 0

    # 2) Verify kaydı al
    print("🎙️ Verify kaydı alınıyor...")
    rc = run_cmd([sys.executable, "src/record_audio.py",
                  "--mode", "verify", "--user", user,
                  "--duration", str(int(round(args.duration)))])
    if rc != 0:
        print("❌ Verify kaydı alınamadı.")
        return 2

    # 3) Ses eşleştirme
    print("🔎 Ses eşleştirme çalışıyor...")
    rc = run_cmd([sys.executable, "src/voice_match.py",
                  "--user", user,
                  "--threshold", str(args.threshold),
                  "--trim-top-db", str(args.trim_top_db),
                  "--min-duration", str(args.min_duration)])
    if rc != 0:
        print("❌ Ses eşleştirme başarısız.")
        return 3

    # Küçük bekleme (dosya yazımı için nadiren gerekebilir)
    sleep(0.2)

    # 4) Son kararı JSON'dan oku
    jpath = latest_decision_json(user)
    if not jpath or not jpath.exists():
        print("❌ Karar dosyası bulunamadı.")
        return 4

    data = json.loads(jpath.read_text(encoding="utf-8"))
    decision = data.get("decision", "EK_DOĞRULAMA_SMS")
    anomaly = (data.get("anomaly") or {}).get("score", 1.0)

    print(f"🧮 Ses kararı: {decision} | Anomali: {anomaly:.2f}")

    # 5) İş kuralı: ONAY + düşük anomaliyse direkt onay, aksi halde SMS
    if decision == "ONAY" and anomaly < 0.70:
        print("✅ Ses onayı ve kalite uygun.")
        print("➡️  NİHAİ KARAR: ONAY")
        return 0

    print("📨 Ek doğrulama (SMS) gerekli.")
    try:
        code = input("SMS kodu (demo için 123456): ").strip()
    except EOFError:
        code = ""
    if code == "123456":
        print("✅ SMS doğrulandı.")
        print("➡️  NİHAİ KARAR: ONAY")
        return 0
    else:
        print("❌ SMS doğrulama başarısız.")
        print("➡️  NİHAİ KARAR: RED")
        return 5

if __name__ == "__main__":
    raise SystemExit(main())
