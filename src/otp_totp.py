# src/otp_totp.py
from __future__ import annotations

from pathlib import Path
from datetime import datetime
import argparse
import json
import pyotp
from typing import Optional

# QR kod isteğe bağlı (yoksa zorunlu değil)
try:
    import qrcode  # pip install qrcode[pil]
except Exception:  # pragma: no cover
    qrcode = None  # QR üretimi kapalı olur

# ---------------------------------------------------------------------
# Dizinler
BASE_DIR = Path(__file__).resolve().parents[1]          # .../BankVoiceAuth
DATA_DIR = BASE_DIR / "data"
OTP_DIR = DATA_DIR / "otp"
OTP_DIR.mkdir(parents=True, exist_ok=True)


def secret_path(user_id: str) -> Path:
    """Kullanıcıya ait TOTP secret JSON dosya yolu."""
    return OTP_DIR / f"user-{user_id}.json"


# ---------------------------------------------------------------------
# İşlevler
def enroll(user_id: str, issuer: str, label: str) -> Path:
    """
    Kullanıcı için TOTP secret üretir ve JSON olarak kaydeder.
    Varsa üzerine yazmaz; mevcut dosya durur.
    """
    sp = secret_path(user_id)
    if sp.exists():
        print("[INFO] Secret already exists for this user:", sp)
        return sp

    secret = pyotp.random_base32()
    totp = pyotp.TOTP(secret)
    otpauth = totp.provisioning_uri(name=label, issuer_name=issuer)

    payload = {
        "user": user_id,
        "issuer": issuer,
        "label": label,
        "secret": secret,          # DİKKAT: küçük harf "secret"
        "otpauth_url": otpauth,
        "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }

    with open(str(sp), "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    print("[OK] TOTP secret created:", sp)

    # QR kod isteğe bağlı olarak PNG'ye yazılabilir
    if qrcode is not None:
        png = sp.with_suffix(".png")
        img = qrcode.make(otpauth)
        try:
            with open(str(png), 'wb') as f:
                img.save(f)
        except Exception as e:
            print(f"[WARNING] QR PNG kaydedilemedi: {e}")
        print("[OK] QR PNG generated:", png)
    else:
        print("[INFO] qrcode package not available; QR PNG not generated.")
        print("[INFO] For manual app addition, otpauth URL:")
        print(otpauth)

    return sp


def verify(user_id: str, code: Optional[str] = None) -> bool:
    """
    Kullanıcı için kayıtlı secret ile TOTP doğrulaması yapar.
    code None ise CLI'dan kullanıcıdan ister.
    """
    sp = secret_path(user_id)
    if not sp.exists():
        print("[ERR] No secret for this user. Please --enroll first.")
        return False

    with open(str(sp), "r", encoding="utf-8") as f:
        data = json.load(f)

    # DİKKAT: anahtar "secret" (büyük harfli "SECRET" değil)
    totp = pyotp.TOTP(data["secret"])

    if code is None:
        try:
            code = input("Enter TOTP code: ").strip()
        except KeyboardInterrupt:
            print("\n[ERR] Operation cancelled.")
            return False

    ok = totp.verify(code, valid_window=1)  # ±30 sn tolerans
    print("[OK] TOTP verification:", "SUCCESS" if ok else "FAILED")
    return ok


# ---------------------------------------------------------------------
def main() -> int:
    p = argparse.ArgumentParser(description="TOTP enroll/verify tool")
    p.add_argument("--user", required=True, help="User ID")
    p.add_argument("--issuer", default="BankVoiceAuth", help="Issuer name")
    p.add_argument("--label", help="Name to display on authenticator (default: user)")

    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--enroll", action="store_true", help="Generate and save secret")
    g.add_argument("--verify", action="store_true", help="Verify code")

    p.add_argument("--code", help="TOTP code to use in verification (optional)")
    args = p.parse_args()

    label = args.label or args.user

    if args.enroll:
        enroll(args.user, args.issuer, label)
        return 0

    if args.verify:
        ok = verify(args.user, args.code)
        return 0 if ok else 2

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
