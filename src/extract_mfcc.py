from pathlib import Path
from datetime import datetime
import argparse
import numpy as np
import pandas as pd
import librosa

# Proje / dizinler
BASE_DIR = Path(__file__).resolve().parents[1]     # .../BankVoiceAuth
DATA_DIR = BASE_DIR / "data"
FEATURES_DIR = DATA_DIR / "features"
FEATURES_DIR.mkdir(parents=True, exist_ok=True)

# Ses / MFCC parametreleri
TARGET_SR = 16000
N_MFCC = 13
N_FFT = 1024
HOP = 256

def extract_mfcc_features(wav_path: Path) -> dict:
    """Tek bir wav dosyasından özet MFCC (mean/std) + delta MFCC (mean/std) çıkarır."""
    y, sr = librosa.load(str(wav_path), sr=TARGET_SR, mono=True)
    dur = librosa.get_duration(y=y, sr=sr)

    mfcc = librosa.feature.mfcc(y=y, sr=sr, n_mfcc=N_MFCC, n_fft=N_FFT, hop_length=HOP)
    dmfcc = librosa.feature.delta(mfcc)

    row = {
        "filepath": str(wav_path),
        "filename": wav_path.name,
        "sr": sr,
        "duration_sec": round(dur, 3),
        "n_frames": int(mfcc.shape[1]),
    }

    # MFCC mean/std
    for i in range(N_MFCC):
        row[f"mfcc{i+1}_mean"] = float(np.mean(mfcc[i, :]))
        row[f"mfcc{i+1}_std"]  = float(np.std(mfcc[i, :]))

    # Delta-MFCC mean/std
    for i in range(N_MFCC):
        row[f"dmfcc{i+1}_mean"] = float(np.mean(dmfcc[i, :]))
        row[f"dmfcc{i+1}_std"]  = float(np.std(dmfcc[i, :]))

    return row

def main():
    parser = argparse.ArgumentParser(description="MFCC feature extraction")
    parser.add_argument("--mode", choices=["enroll", "verify", "raw"], default="raw",
                        help="Specify which folder to read from.")
    parser.add_argument("--user", "--customer", dest="user", type=str,
                        help="Customer ID required if mode=enroll/verify.")
    parser.add_argument("--out", type=str, default=None,
                        help="Output CSV file (default auto-generated name).")
    args = parser.parse_args()

    # Girdi klasörü seçimi
    if args.mode in {"enroll", "verify"}:
        if not args.user:
            print(" --user required for this mode. Example: --mode enroll --user 1001")
            return 1
        in_dir = DATA_DIR / args.mode / str(args.user)
    else:
        in_dir = DATA_DIR / "raw"

    if not in_dir.exists():
        print(f" Input folder not found: {in_dir}")
        return 1

    wavs = sorted(in_dir.glob("*.wav"))
    if not wavs:
        print(f" No WAV files found: {in_dir}")
        return 0

    print(f" {len(wavs)} files found, extracting MFCC... ({in_dir})")

    rows = []
    for p in wavs:
        try:
            rows.append(extract_mfcc_features(p))
            print(f"  [OK] {p.name}")
        except Exception as e:
            print(f"  [ERR] {p.name} skipped: {e}")

    df = pd.DataFrame(rows)

    # Çıktı dosyası
    if args.out:
        out_path = Path(args.out)
    else:
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        if args.mode in {"enroll", "verify"}:
            out_path = FEATURES_DIR / f"mfcc_{args.mode}_user-{args.user}_{stamp}.csv"
        else:
            out_path = FEATURES_DIR / f"mfcc_raw_{stamp}.csv"

    df.to_csv(out_path, index=False)
    print(f" Features written: {out_path} (rows: {len(df)}, columns: {df.shape[1]})")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
