import os
from datetime import datetime

import sounddevice as sd
import soundfile as sf

# Kayıt parametreleri
SAMPLE_RATE = 44100  # Hz
DURATION = 10       # saniye

def record_voice(output_dir="../data/raw", duration=DURATION, samplerate=SAMPLE_RATE):

    # data klasörü yoksa oluştur
    os.makedirs(output_dir, exist_ok=True)

    # Dosya adı (tarih+saat)
    filename = datetime.now().strftime("%Y%m%d_%H%M%S") + ".wav"
    filepath = os.path.join(output_dir, filename)

    print(f"{duration} saniye ses kaydı başlıyor...")
    audio = sd.rec(int(duration * samplerate),
                   samplerate=samplerate,
                   channels=1,
                   dtype="float32")
    sd.wait()  # Kayıt bitene kadar bekle

    sf.write(filepath, audio, samplerate)
    print(f"Ses kaydedildi: {filepath}")

if __name__ == "__main__":
    record_voice()
