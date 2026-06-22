import sounddevice as sd
import soundfile as sf
import os

def play_audio(file_path):
    if not os.path.exists(file_path):
        print(f" File not found: {file_path}")
        return

    data, samplerate = sf.read(file_path)
    print(f" Playing: {file_path}")
    sd.play(data, samplerate)
    sd.wait()  # Çalma bitene kadar bekler
    print(" Playback completed.")

if __name__ == "__main__":
    # En son kaydı seçmek için
    raw_dir = os.path.join(os.path.dirname(__file__), "..", "data", "raw")
    files = [f for f in os.listdir(raw_dir) if f.endswith(".wav")]
    if not files:
        print(" No .wav files found in data/raw folder.")
    else:
        # Son kaydedilen dosya
        files.sort()
        latest = os.path.join(raw_dir, files[-1])
        play_audio(latest)
