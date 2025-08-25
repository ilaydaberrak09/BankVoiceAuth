import os
from datetime import datetime
import traceback

print("BAŞLANGIÇ", flush=True)

try:
    import sounddevice as sd
    import soundfile as sf
    print("İçe aktarımlar tamam", flush=True)

    BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    RAW_DIR = os.path.join(BASE_DIR, "data", "raw")
    SAMPLE_RATE = 44100
    DURATION = 5  # saniye

    print("Kayıtlar bu klasöre yazılacak:", RAW_DIR, flush=True)

    os.makedirs(RAW_DIR, exist_ok=True)
    fname = datetime.now().strftime("%Y%m%d_%H%M%S") + ".wav"
    fpath = os.path.join(RAW_DIR, fname)

    print("Kayıt başlıyor...", flush=True)
    audio = sd.rec(int(DURATION * SAMPLE_RATE), samplerate=SAMPLE_RATE, channels=1, dtype="float32")
    sd.wait()

    print("Dosyaya yazılıyor:", fpath, flush=True)
    sf.write(fpath, audio, SAMPLE_RATE)

    print("Çalınıyor...", flush=True)
    data, sr = sf.read(fpath)
    sd.play(data, sr)
    sd.wait()

    print("BİTTİ", flush=True)

except Exception as e:
    print("HATA:", e, flush=True)
    traceback.print_exc()

