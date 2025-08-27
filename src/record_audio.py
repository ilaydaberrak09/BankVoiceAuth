from pathlib import Path
from datetime import datetime
import argparse
import sounddevice as sd
import soundfile as sf

# Proje kökü ve data yolu
BASE_DIR = Path(__file__).resolve().parents[1]   # .../BankVoiceAuth
DATA_DIR  = BASE_DIR / "data"

SAMPLE_RATE = 44100  # Hz
DEFAULT_DURATION = 10  # saniye
CHANNELS = 1  # mono

def record_voice(target_dir: Path, duration: int = DEFAULT_DURATION, samplerate: int = SAMPLE_RATE):
    """target_dir içine WAV kaydı alır."""
    target_dir.mkdir(parents=True, exist_ok=True)
    filename = datetime.now().strftime("%Y%m%d_%H%M%S") + ".wav"
    filepath = target_dir / filename

    print(f"{duration} saniye ses kaydı başlıyor...")
    audio = sd.rec(int(duration * samplerate),
                   samplerate=samplerate,
                   channels=CHANNELS,
                   dtype="float32")
    sd.wait()
    sf.write(str(filepath), audio, samplerate)
    print(f"[OK] Ses kaydedildi: {filepath}")

def main():
    parser = argparse.ArgumentParser(
        description="BankVoiceAuth - Ses kaydı (enroll/verify/raw)"
    )
    parser.add_argument("--mode", choices=["enroll", "verify", "raw"], default="raw",
                        help="Kayıt modu: enroll (ilk kayıt), verify (işlem sırası), raw (genel). Varsayılan: raw")
    parser.add_argument("--user", "--musteri", dest="user", type=str,
                        help="Müşteri ID/numarası (enroll/verify için zorunlu)")
    parser.add_argument("--duration", "-d", type=int, default=DEFAULT_DURATION,
                        help=f"Kayıt süresi (sn). Varsayılan: {DEFAULT_DURATION}")
    args = parser.parse_args()

    # Hedef klasörü belirle
    if args.mode in {"enroll", "verify"}:
        if not args.user:
            print("❌ Bu mod için --user (veya --musteri) zorunlu. Örnek: --mode enroll --user 12345")
            return 1
        target = DATA_DIR / args.mode / str(args.user)
    else:
        target = DATA_DIR / "raw"

    # Kaydı al
    record_voice(target_dir=target, duration=args.duration, samplerate=SAMPLE_RATE)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
