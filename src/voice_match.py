# src/voice_match.py
# BankVoiceAuth - Basit Ses Benzerlik Kararı (Enroll Template + Verify Karşılaştırma)
# Not: Bu MVP; üretimde eşik tuning (EER), anti-spoofing ve daha güçlü modeller gerekir.

from __future__ import annotations

from pathlib import Path
from datetime import datetime
from typing import TypedDict, Any, Callable, Tuple
import argparse
import numpy as np
import json
import sys
import os
import torch
import torchaudio
from speechbrain.inference.speaker import EncoderClassifier
import soundfile as sf


# --- Windows konsolunda UTF-8 yazdırma (emoji/TR harfleri için) ---------------
def _reconfigure_stdout_utf8() -> None:
    """Pylance uyarısı vermeden stdout'u UTF-8'e al."""
    try:
        reconfig: Callable[..., Any] | None = getattr(sys.stdout, "reconfigure", None)
        if callable(reconfig):
            reconfig(encoding="utf-8", errors="replace")
    except Exception:
        pass

if os.name == "nt":
    _reconfigure_stdout_utf8()

# --- Dizinler -----------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parents[1]  # .../BankVoiceAuth
DATA_DIR = BASE_DIR / "data"
ENROLL_DIR = DATA_DIR / "enroll"
VERIFY_DIR = DATA_DIR / "verify"
RESULTS_DIR = DATA_DIR / "results"
RESULTS_DIR.mkdir(parents=True, exist_ok=True)

# --- Özellik parametreleri (extract_mfcc ile uyumlu) --------------------------
TARGET_SR = 16000
N_MFCC = 13
N_FFT = 1024
HOP = 256

# --- Tipler -------------------------------------------------------------------
class QualityDict(TypedDict):
    duration_raw: float
    duration_voiced: float
    rms_voiced: float
    clipping_ratio: float
    issues: list[str]

class AnomalyDict(TypedDict):
    score: float
    dur_score: float
    rms_score: float
    clip_penalty: float

# --- Yardımcılar --------------------------------------------------------------
def quality_checks(
    y: np.ndarray,
    sr: float,
    min_duration: float = 2.0,
    min_rms: float = 0.003,
    top_db: float = 30.0,
) -> Tuple[bool, QualityDict]:
    """
    Basit kalite kontrolü.
    """
    dur_raw = len(y) / sr
    dur_voiced = dur_raw
    rms_voiced = float(np.sqrt(np.mean(y ** 2)))
    clipping_ratio = float(np.mean(np.abs(y) >= 0.99))

    issues: list[str] = []

    if dur_voiced < min_duration:
        issues.append(f"konusma suresi kisa ({dur_voiced:.2f}s < {min_duration}s)")

    if rms_voiced < min_rms:
        issues.append(f"konusma rms dusuk ({rms_voiced:.4f} < {min_rms})")

    if clipping_ratio > 0.01:
        issues.append(f"clipping yuksek ({clipping_ratio*100:.2f}%)")

    qd: QualityDict = {
        "duration_raw": float(dur_raw),
        "duration_voiced": float(dur_voiced),
        "rms_voiced": rms_voiced,
        "clipping_ratio": clipping_ratio,
        "issues": issues,
    }

    return len(issues) == 0, qd

_speaker_model = None


def get_speaker_model() -> EncoderClassifier:
    global _speaker_model

    if _speaker_model is None:
        _speaker_model = EncoderClassifier.from_hparams(
            source="speechbrain/spkrec-ecapa-voxceleb",
            savedir=str(BASE_DIR / "models" / "spkrec-ecapa-voxceleb"),
            run_opts={"device": "cpu"},
        )

    return _speaker_model # type: ignore[return-value]


def wav_to_vector(wav_path: Path) -> np.ndarray:
    """Tek WAV dosyasından ECAPA-TDNN speaker embedding üretir."""
    classifier = get_speaker_model()

    audio, fs = sf.read(str(wav_path), dtype="float32")

    if audio.ndim > 1:
        audio = np.mean(audio, axis=1)

    signal = torch.tensor(audio, dtype=torch.float32).unsqueeze(0)

    if fs != 16000:
        resampler = torchaudio.transforms.Resample(fs, 16000)
        signal = resampler(signal)

    with torch.no_grad():
        embedding = classifier.encode_batch(signal)  # type: ignore[attr-defined]

    vector = embedding.squeeze().cpu().numpy().astype(np.float32)

    return vector

def build_enroll_template(user_id: str) -> tuple[np.ndarray, list[str]]:
    """Kullanıcının enroll kayıtlarından ECAPA-TDNN ortalama speaker embedding üret."""
    user_dir = ENROLL_DIR / user_id
    wavs = sorted(user_dir.glob("*.wav"))
    if not wavs:
        raise FileNotFoundError(f"Enroll WAV bulunamadi: {user_dir}")

    vectors = [wav_to_vector(p) for p in wavs]
    template = np.mean(np.stack(vectors, axis=0), axis=0)
    return template, [str(p) for p in wavs]

def cosine_similarity(a: np.ndarray, b: np.ndarray) -> float:
    denom = float(np.linalg.norm(a) * np.linalg.norm(b))
    if denom == 0.0:
        return 0.0
    return float(np.dot(a, b) / denom)

def l2_distance(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.linalg.norm(a - b))

def latest_verify_wav(user_id: str) -> Path:
    vdir = VERIFY_DIR / user_id
    wavs = list(vdir.glob("*.wav"))
    if not wavs:
        raise FileNotFoundError(f"Verify WAV bulunamadi: {vdir}")
    # st_mtime_ns -> int (Pylance ile key tip ayrımını önler)
    return max(wavs, key=lambda p: p.stat().st_mtime_ns)

def decide(sim: float, threshold: float) -> str:
    return "ONAY" if sim >= threshold else "EK_DOĞRULAMA_OTP"

def clamp01(x: float) -> float:
    return float(max(0.0, min(1.0, x)))

def compute_anomaly(
    quality: QualityDict,
    target_dur: float = 3.0,
    target_rms: float = 0.01,
    clip_ref: float = 0.05,
) -> AnomalyDict:
    """
    Basit anomali skoru:
      - dur_score: 0..1 (konuşma süresi / target_dur)
      - rms_score: 0..1 (konuşma RMS / target_rms)
      - clip_penalty: 0..1 (clipping_ratio / clip_ref)
      - anomaly = 1 - (0.5*dur_score + 0.4*rms_score) + 0.3*clip_penalty  → 0 iyi, 1 riskli
    """
    dv = float(quality["duration_voiced"])
    rv = float(quality["rms_voiced"])
    cr = float(quality["clipping_ratio"])

    dur_score = clamp01(dv / max(1e-9, target_dur))
    rms_score = clamp01(rv / max(1e-9, target_rms))
    clip_pen = clamp01(cr / max(1e-9, clip_ref))

    anomaly = clamp01(1.0 - (0.5 * dur_score + 0.4 * rms_score) + (0.3 * clip_pen))
    ad: AnomalyDict = {
        "score": anomaly,
        "dur_score": dur_score,
        "rms_score": rms_score,
        "clip_penalty": clip_pen,
    }
    return ad

# --- CLI ----------------------------------------------------------------------
def main() -> int:
    parser = argparse.ArgumentParser(description="Enroll template + Verify karşılaştırma")
    parser.add_argument("--user", "--musteri", dest="user", required=True, help="Müşteri ID")
    parser.add_argument("--verify", type=str, default=None, help="Doğrudan bir verify .wav yolu (opsiyonel)")
    parser.add_argument("--threshold", type=float, default=0.75, help="Cosine benzerlik eşiği (0-1)")
    parser.add_argument("--min-duration", type=float, default=2.0, help="Kalite kontrol: minimum konuşma süresi (sn)")
    parser.add_argument("--min-rms", type=float, default=0.0001, help="Kalite kontrol: minimum konuşma RMS")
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
            print(f" Verify dosyası yok: {verify_path}")
            return 1
    else:
        verify_path = latest_verify_wav(user_id)

    # 3) Kalite kontrolü
    y, sr = sf.read(str(verify_path), dtype="float32")

    if y.ndim > 1:
        y = np.mean(y, axis=1)

    ok, q = quality_checks(
        y, sr,
        min_duration=args.min_duration,
        min_rms=args.min_rms,
        top_db=args.trim_top_db
    )

    # 3.5) Anomali skoru (rapor amaçlı)
    anom = compute_anomaly(
        q,
        target_dur=args.anom_target_dur,
        target_rms=args.anom_target_rms,
        clip_ref=args.anom_clip_ref
    )

    # 4) Vektör ve skorlar
    v_vec = wav_to_vector(verify_path)
    cos = cosine_similarity(template, v_vec)
    dist = l2_distance(template, v_vec)
    decision = decide(cos, args.threshold)

    # Kalite kötü ise onay da olsa OTP'e düşür
    if not ok and decision == "ONAY":
        decision = "EK_DOĞRULAMA_"

    # 5) Raporla
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    report: dict[str, Any] = {
        "user_id": user_id,
        "verify_file": str(verify_path),
        "enroll_files": used_enroll,
        "scores": {
            "cosine_similarity": float(cos),
            "l2_distance": float(dist),
        },
        "threshold": float(args.threshold),
        "quality": q,
            "anomaly": anom,
        "decision": decision,
        "timestamp": stamp,
    }

    # Konsol çıktısı (Türkçe)
    print(f"   Müşteri: {user_id}")
    print(f"   Enroll adet: {len(used_enroll)}")
    print(f"   Verify: {verify_path.name}")
    print(f"   Cosine: {cos:.4f} | L2: {dist:.4f} | Eşik: {args.threshold:.2f}")
    if q["issues"]:
        print(f"   Kalite uyarıları: {', '.join(q['issues'])}")
    print(f"   Anomali skoru: {anom['score']:.2f} (0 iyi / 1 riskli)")
    print(f"  KARAR: {decision}")

    # 6) JSON raporu kaydet
    out_json = RESULTS_DIR / f"decision_user-{user_id}_{stamp}.json"
    with out_json.open("w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(f" Rapor: {out_json}")

    return 0

if __name__ == "__main__":
    raise SystemExit(main())
