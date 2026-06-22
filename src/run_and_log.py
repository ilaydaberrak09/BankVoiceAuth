# src/run_and_log.py
from __future__ import annotations

import argparse
import csv
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from subprocess import Popen, PIPE, STDOUT
from typing import Any, Callable

# -----------------------------------------------------------------------------
# Yollar
BASE_DIR = Path(__file__).resolve().parents[1]          # .../BankVoiceAuth
DATA_DIR = BASE_DIR / "data"
LOG_DIR = DATA_DIR / "logs"
LOG_FILE = LOG_DIR / "transactions.csv"

# ---- ÇIKTI SADELİĞİ (emoji + TR harfleri ASCII'ye) --------------------------
_EMOJI_RANGES = [
    (0x1F300, 0x1FAFF),  # çok emoji bloğu
    (0x2600, 0x27BF),    # semboller
]
def _strip_emoji(s: str) -> str:
    out = []
    for ch in s:
        code = ord(ch)
        if any(a <= code <= b for (a, b) in _EMOJI_RANGES):
            continue
        out.append(ch)
    return "".join(out)

_TR_MAP = str.maketrans({
    "İ": "I", "ı": "i",
    "Ğ": "G", "ğ": "g",
    "Ş": "S", "ş": "s",
    "Ç": "C", "ç": "c",
    "Ö": "O", "ö": "o",
    "Ü": "U", "ü": "u",
    "Â": "A", "â": "a",
    "Ê": "E", "ê": "e",
    "Ô": "O", "ô": "o",
})
def ascii_clean(s: str) -> str:
    s = _strip_emoji(s)
    return s.translate(_TR_MAP)

# ---- Parsleme yardımcıları ---------------------------------------------------
VOICE_LINE_RX = re.compile(
    r"Ses\s+karar[ıi]:\s*([A-ZÇĞİÖŞÜ_]+)\s*\|\s*Anomali:\s*([0-9.]+)",
    re.IGNORECASE
)
FINAL_DEC_RX = re.compile(r"NIHA[Iİ]\s+KARAR:\s*([A-Z_ÇĞİÖŞÜ]+)", re.IGNORECASE)

def parse_line_for_info(line: str, info: dict[str, Any]) -> None:
    """
    transfer_flow.py stdout'ından bilgi çek.
    info: {voice_decision, anomaly, otp_result, final_decision}
    """
    norm = ascii_clean(line).upper()

    # Ses kararı ve anomali
    m = VOICE_LINE_RX.search(norm)
    if m:
        info["voice_decision"] = m.group(1)         # Örn: ONAY / EK_DOGRULAMA_SMS
        try:
            info["anomaly"] = float(m.group(2))
        except ValueError:
            pass

    # OTP sonucu (Basarili / Basarisiz / Dogrulanamadi)
    if "DOGRULAMA: BASARILI" in norm or "OTP DOGRULANDI" in norm:
        info["otp_result"] = "OK"
    elif "DOGRULAMA: BASARISIZ" in norm or "DOGRULANAMADI" in norm:
        info["otp_result"] = "FAIL"

    # Nihai karar
    m2 = FINAL_DEC_RX.search(norm)
    if m2:
        info["final_decision"] = m2.group(1)

def stream_run_transfer(
    user: str,
    amount: float,
    otp_provider: str,
                        passthrough_args: list[str],
    ascii_out: bool,
) -> dict[str, Any]:
    """
    transfer_flow.py'ı çalıştırır, çıktıyı ekrana anlık basar, bilgileri toplar.
    """
    cmd = [
        sys.executable, "-u", str(Path(__file__).parent / "transfer_flow.py"),
        "--user", str(user),
        "--amount", f"{amount:.2f}",
        "--otp-provider", otp_provider,
    ] + passthrough_args

    env = os.environ.copy()
    # Alt süreç için UTF-8'i zorla
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"

    # stdout'u satır satır okuyalım (UTF-8, hata olursa replace)
    proc = Popen(
        cmd,
        stdout=PIPE,
        stderr=STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        bufsize=1,  # line-buffered
    )

    info: dict[str, Any] = {
        "voice_decision": "",
        "anomaly": "",
        "otp_result": "SKIPPED",
        "final_decision": "",
    }

    # Windows/Git Bash'te anlık görünmesi için flush ederek yaz
    if proc.stdout:
        for line in proc.stdout:
            out = ascii_clean(line) if ascii_out else line
            sys.stdout.write(out)
            sys.stdout.flush()
            parse_line_for_info(line, info)

    proc.wait()
    return info

# ---- CSV loglama -------------------------------------------------------------
def ensure_log_header(path: Path) -> None:
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow([
                "ts", "user", "amount",
                "voice_decision", "anomaly",
                "otp_provider", "otp_result",
                "final_decision",
            ])

def _fmt_anomaly(v: Any) -> str:
    if isinstance(v, (int, float)):
        return f"{float(v):.6f}"
    return str(v)

def append_log(path: Path, row: dict[str, Any]) -> None:
    ensure_log_header(path)
    with path.open("a", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow([
            row.get("ts", ""),
            row.get("user", ""),
            f"{float(row.get('amount', 0.0)):.2f}",
            row.get("voice_decision", ""),
            _fmt_anomaly(row.get("anomaly", "")),
            row.get("otp_provider", ""),
            row.get("otp_result", ""),
            row.get("final_decision", ""),
        ])

# ---- IO yardımcı -------------------------------------------------------------
def _reconfigure_stdout_utf8() -> None:
    """
    Pylance uyarısı vermeden ve eski Python sürümlerinde patlamadan
    stdout'u UTF-8'e almaya çalışır.
    """
    try:
        reconfig: Callable[..., Any] | None = getattr(sys.stdout, "reconfigure", None)
        if callable(reconfig):
            reconfig(encoding="utf-8", errors="replace")
    except Exception:
        pass

# ---- CLI ---------------------------------------------------------------------
def main() -> int:
    p = argparse.ArgumentParser(
        description="Transfer akışını çalıştırır ve sonucu CSV loga ekler."
    )
    p.add_argument("--user", required=True, help="Kullanıcı ID")
    p.add_argument("--amount", required=True, type=float, help="Tutar (TL)")
    p.add_argument(
        "--otp-provider", choices=["totp", "sms"], default="totp",
        help="OTP sağlayıcı (varsayılan: totp)",
    )
    p.add_argument(
        "--ascii-out", action="store_true",
        help="Terminale emoji/Türkçe yerine sade ASCII yaz.",
    )
    # Bilinmeyen argümanları pasla (örn. --threshold, --duration vs.)
    args, unknown = p.parse_known_args()

    # Konsolumuzun kendisi de UTF-8 olsun
    _reconfigure_stdout_utf8()

    info = stream_run_transfer(
        user=args.user,
        amount=args.amount,
        otp_provider=args.otp_provider,
        passthrough_args=unknown,
        ascii_out=args.ascii_out,
    )

    row: dict[str, Any] = {
        "ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "user": args.user,
        "amount": args.amount,
        "voice_decision": info.get("voice_decision", ""),
        "anomaly": info.get("anomaly", ""),
        "otp_provider": args.otp_provider,
        "otp_result": info.get("otp_result", ""),
        "final_decision": info.get("final_decision", ""),
    }
    append_log(LOG_FILE, row)
    print(f"[LOG] Yazıldı: {LOG_FILE}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
