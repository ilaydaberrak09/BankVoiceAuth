# DEV ONLY / GELİŞTİRME İÇİN:
# Bu dosya sadece yerel geliştirme ve hızlı test içindir. Üretimde/CI'da çalıştırmayın.

from pathlib import Path
from datetime import datetime
import traceback

print("BAŞLANGIÇ", flush=True)

try:
    import sounddevice as sd
    import soundfile as sf
    print("İçe aktarımlar tamam", flush=True)

    # Proje kökü: .../scripts/dev/ -> parents[2] => proje root
    BASE_DIR = Path(__file__).resolve().parents[2]
    RAW_DIR = BASE_DIR / "data" / "raw"

    SAMPLE_RATE = 44100
    DURATION = 5  # saniye

    print("Kayıtlar bu klasöre yazılacak:", str(RAW_DIR), flush=True)
    RAW_DIR.mkdir(parents=True, exist_ok=True)

    fname = datetime.now().strftime("%Y%m%d_%H%M%S") + ".wav"
    fpath = RAW_DIR / fname

    print("Kayıt başlıyor...", flush=True)
    audio = sd.rec(int(DURATION * SAMPLE_RATE),
                   samplerate=SAMPLE_RATE,
                   channels=1,
                   dtype="float32")
    sd.wait()

    print("Dosyaya yazılıyor:", str(fpath), flush=True)
    sf.write(str(fpath), audio, SAMPLE_RATE)

    print("Çalınıyor...", flush=True)
    data, sr = sf.read(str(fpath))
    sd.play(data, sr)
    sd.wait()

    print("BİTTİ", flush=True)

except Exception as e:
    print("HATA:", e, flush=True)
    traceback.print_exc()
