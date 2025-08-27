# BankVoiceAuth - Basit Ses Benzerlik Kararı (Enroll Template + Verify Karşılaştırma)
# Not: Bu MVP; üretimde eşik tuning (EER), anti-spoofing ve daha güçlü modeller gerekir.

from pathlib import Path
from datetime import datetime
import argparse
import numpy as np
import librosa
import json
import sys, os
if os.name == "nt":
    try:
        # UTF-8 yaz, desteklemeyen karakterleri '?' ile değiştir
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

# Dizinler
BASE_DIR = Path(__file__).resolve().parents[1]  # .../BankVoiceAuth
DATA_DIR = BASE_DIR / "data"
ENROLL_DIR = DATA_DIR / "enroll"
VERIFY_DIR = DATA_DIR / "verify"
RESULTS_DIR = DATA_DIR / "results"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)

# Özellik parametreleri (extract_mfcc ile uyumlu)
TARGET_SR = 16000
N_MFCC = 13
N_FFT = 1024
HOP = 256

def quality_checks(y: np.ndarray, sr: int, min_duration=2.0, min_rms=0.003, top_db=30.0):
    """
    Sessizliği (baş/son) kırpıp kaliteyi konuşma üzerinde ölçer.
    - duration_raw: ham ses uzunluğu
    - duration_voiced: kırpılmış (konuşma) uzunluğu
    - rms_voiced: konuşma bölgesinin RMS'i
    - clipping_ratio: doygunluk oranı (ham seste)
    """
    dur_raw = librosa.get_duration(y=y, sr=sr)

    # Baş/son sessizlik kırpma (yalnız kalite için)
    yt, _ = librosa.effects.trim(y, top_db=top_db)
    dur_voiced = librosa.get_duration(y=yt, sr=sr) if yt.size > 0 else 0.0
    rms_voiced = float(np.sqrt(np.mean(yt ** 2))) if yt.size > 0 else 0.0

    # Donanım doygunluğu kontrolü (ham seste)
    clipping_ratio = float(np.mean(np.abs(y) >= 0.99))

    issues = []
    if dur_voiced < min_duration:
        issues.append(f"konuşma süresi kısa ({dur_voiced:.2f}s < {min_duration}s)")
    if rms_voiced < min_rms:
        issues.append(f"konuşma rms düşük ({rms_voiced:.4f} < {min_rms})")
    if clipping_ratio > 0.01:
        issues.append(f"clipping yüksek ({clipping_ratio*100:.2f}%)")

    return len(issues) == 0, {
        "duration_raw": dur_raw,
        "duration_voiced": dur_voiced,
        "rms_voiced": rms_voiced,
        "clipping_ratio": clipping_ratio,
        "issues": issues
    }

def wav_to_vector(wav_path: Path) -> np.ndarray:
    """Tek WAV'dan 52 boyutlu vektör: MFCC mean/std (13+13) + delta mean/std (13+13)."""
    y, sr = librosa.load(str(wav_path), sr=TARGET_SR, mono=True)
    mfcc = librosa.feature.mfcc(y=y, sr=sr, n_mfcc=N_MFCC, n_fft=N_FFT, hop_length=HOP)
    dmfcc = librosa.feature.delta(mfcc)

    feats = []
    # MFCC mean/std
    for i in range(N_MFCC):
        feats.append(float(np.mean(mfcc[i, :])))
    for i in range(N_MFCC):
        feats.append(float(np.std(mfcc[i, :])))
    # Delta MFCC mean/std
    for i in range(N_MFCC):
        feats.append(float(np.mean(dmfcc[i, :])))
    for i in range(N_MFCC):
        feats.append(float(np.std(dmfcc[i, :])))

    return np.array(feats, dtype=np.float32)

def build_enroll_template(user_id: str):
    """Kullanıcının enroll kayıtlarından ortalama vektör (template) üret."""
    user_dir = ENROLL_DIR / user_id
    wavs = sorted(user_dir.glob("*.wav"))
    if not wavs:
        raise FileNotFoundError(f"Enroll WAV bulunamadı: {user_dir}")

    vectors = [wav_to_vector(p) for p in wavs]
    template = np.mean(np.stack(vectors, axis=0), axis=0)  # ortalama şablon
    return template, [str(p) for p in wavs]

def cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    denom = (np.linalg.norm(a) * np.linalg.norm(b))
    if denom == 0:
        return 0.0
    return float(np.dot(a, b) / denom)

def l2_distance(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.linalg.norm(a - b))

def latest_verify_wav(user_id: str) -> Path:
    vdir = VERIFY_DIR / user_id
    wavs = list(vdir.glob("*.wav"))
    if not wavs:
        raise FileNotFoundError(f"Verify WAV bulunamadı: {vdir}")
    return max(wavs, key=lambda p: p.stat().st_mtime)  # en yeni dosya

def decide(sim: float, threshold: float) -> str:
    return "ONAY" if sim >= threshold else "EK_DOĞRULAMA_SMS"

def clamp01(x: float) -> float:
    return float(max(0.0, min(1.0, x)))

def compute_anomaly(quality: dict, target_dur=3.0, target_rms=0.01, clip_ref=0.05):
    """
    Basit anomali skoru:
      - dur_score: 0..1 (konuşma süresi / target_dur)
      - rms_score: 0..1 (konuşma RMS / target_rms)
      - clip_penalty: 0..1 (clipping_ratio / clip_ref)
      - anomaly = 1 - (0.5*dur_score + 0.4*rms_score) + 0.3*clip_penalty  → 0 iyi, 1 riskli
    """
    dv = float(quality.get("duration_voiced", 0.0))
    rv = float(quality.get("rms_voiced", 0.0))
    cr = float(quality.get("clipping_ratio", 0.0))

    dur_score = clamp01(dv / max(1e-9, target_dur))
    rms_score = clamp01(rv / max(1e-9, target_rms))
    clip_pen  = clamp01(cr / max(1e-9, clip_ref))

    anomaly = clamp01(1.0 - (0.5 * dur_score + 0.4 * rms_score) + (0.3 * clip_pen))
    return {
        "score": anomaly,
        "dur_score": dur_score,
        "rms_score": rms_score,
        "clip_penalty": clip_pen
    }

def main():
    parser = argparse.ArgumentParser(description="Enroll template + Verify karşılaştırma")
    parser.add_argument("--user", "--musteri", dest="user", required=True, help="Müşteri ID")
    parser.add_argument("--verify", type=str, default=None, help="Doğrudan bir verify .wav yolu (opsiyonel)")
    parser.add_argument("--threshold", type=float, default=0.82, help="Cosine benzerlik eşiği (0-1)")
    parser.add_argument("--min-duration", type=float, default=2.0, help="Kalite kontrol: minimum konuşma süresi (sn)")
    parser.add_argument("--min-rms", type=float, default=0.003, help="Kalite kontrol: minimum konuşma RMS")
    parser.add_argument("--trim-top-db", type=float, default=30.0,
                        help="Sessizlik kırpma eşiği (dB). Daha düşük → daha agresif kırpar.")
    # Anomali hedefleri
    parser.add_argument("--anom-target-dur", type=float, default=3.0,
                        help="Anomali için hedef konuşma süresi (sn)")
    parser.add_argument("--anom-target-rms", type=float, default=0.01,
                        help="Anomali için hedef konuşma RMS")
    parser.add_argument("--anom-clip-ref", type=float, default=0.05,
                        help="Anomali için referans clipping oranı")
    args = parser.parse_args()

    user_id = str(args.user)

    # 1) Enroll şablonu
    template, used_enroll = build_enroll_template(user_id)

    # 2) Verify hedef WAV
    if args.verify:
        verify_path = Path(args.verify)
        if not verify_path.exists():
            print(f"❌ Verify dosyası yok: {verify_path}")
            return 1
    else:
        verify_path = latest_verify_wav(user_id)

    # 3) Kalite kontrolü (yalnız kalite ölçümü için sessizlik kırpma)
    y, sr = librosa.load(str(verify_path), sr=TARGET_SR, mono=True)
    ok, q = quality_checks(y, sr,
                           min_duration=args.min_duration,
                           min_rms=args.min_rms,
                           top_db=args.trim_top_db)

    # 3.5) Anomali skoru (rapor amaçlı)
    anom = compute_anomaly(
        q,
        target_dur=args.anom_target_dur,
        target_rms=args.anom_target_rms,
        clip_ref=args.anom_clip_ref
    )

    # 4) Vektör ve skorlar (özellik çıkarımı tüm kaydı kullanır)
    v_vec = wav_to_vector(verify_path)
    cos = cosine_similarity(template, v_vec)
    dist = l2_distance(template, v_vec)
    decision = decide(cos, args.threshold)

    # Kalite kötü ise onay da olsa SMS'e düşür
    if not ok and decision == "ONAY":
        decision = "EK_DOĞRULAMA_SMS"

    # 5) Raporla
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report = {
        "user_id": user_id,
        "verify_file": str(verify_path),
        "enroll_files": used_enroll,
        "scores": {
            "cosine_similarity": cos,
            "l2_distance": dist
        },
        "threshold": args.threshold,
        "quality": q,
        "anomaly": anom,
        "decision": decision,
        "timestamp": stamp,
    }

    # Konsol çıktısı (Türkçe)
    print(f"📌 Kullanıcı: {user_id}")
    print(f"   Enroll adet: {len(used_enroll)}")
    print(f"   Verify: {verify_path.name}")
    print(f"   Cosine: {cos:.4f} | L2: {dist:.4f} | Eşik: {args.threshold:.2f}")
    if q['issues']:
        print(f"   Kalite uyarıları: {', '.join(q['issues'])}")
    print(f"   Anomali skoru: {anom['score']:.2f} (0 iyi / 1 riskli)")
    print(f"➡️  KARAR: {decision}")

    # 6) JSON raporu kaydet
    out_json = RESULTS_DIR / f"decision_user-{user_id}_{stamp}.json"
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(f"📝 Rapor: {out_json}")

    return 0

if __name__ == "__main__":
    raise SystemExit(main())
