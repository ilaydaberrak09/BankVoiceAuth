import os
from datetime import datetime

import sounddevice as sd
import soundfile as sf

# Proje kökü ve data/raw klasörü
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUTPUT_DIR = os.path.join(BASE_DIR, "data", "raw")

SAMPLE_RATE = 44100  # Hz
DURATION = 10        # saniye

def record_voice(output_dir=OUTPUT_DIR, duration=DURATION, samplerate=SAMPLE_RATE):
    os.makedirs(output_dir, exist_ok=True)
    filename = datetime.now().strftime("%Y%m%d_%H%M%S") + ".wav"
    filepath = os.path.join(output_dir, filename)

    print(f"{duration} saniye ses kaydı başlıyor...")
    audio = sd.rec(int(duration * samplerate),
                   samplerate=samplerate,
                   channels=1,
                   dtype="float32")
    sd.wait()
    sf.write(filepath, audio, samplerate)
    print(f"✅ Ses kaydedildi: {filepath}")

if __name__ == "__main__":
    record_voice()
