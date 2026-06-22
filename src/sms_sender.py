# src/sms_sender.py
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Optional, Any


@dataclass
class SMSResult:
    ok: bool
    error: Optional[str] = None


class SMSClient:
    def send(self, to: str, body: str) -> SMSResult:
        raise NotImplementedError


class DemoSMSClient(SMSClient):
    def send(self, to: str, body: str) -> SMSResult:
        # Üretimde kullanma: sadece konsola yazar
        print(f"[DEMO SMS] to={to} body={body}")
        return SMSResult(ok=True)


class TwilioSMSClient(SMSClient):
    def __init__(
        self,
        sid: Optional[str] = None,
        token: Optional[str] = None,
        from_number: Optional[str] = None,
    ) -> None:
        # Çevre değişkenlerinden tamamla
        sid = sid or os.getenv("TWILIO_ACCOUNT_SID")
        token = token or os.getenv("TWILIO_AUTH_TOKEN")
        from_number = from_number or os.getenv("TWILIO_FROM_NUMBER")

        if not sid or not token or not from_number:
            raise RuntimeError(
                "Twilio credentials missing. "
                "Set TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_FROM_NUMBER."
            )

        # Assert ile tür daraltma (Pylance/mypy için)
        assert sid is not None and token is not None and from_number is not None

        self.sid: str = sid
        self.token: str = token
        self.from_number: str = from_number

        try:
            from twilio.rest import Client  # type: ignore
        except Exception as e:
            raise RuntimeError("twilio package not installed. 'pip install twilio'") from e

        self.client: Any = Client(self.sid, self.token)

    def send(self, to: str, body: str) -> SMSResult:
        try:
            self.client.messages.create(to=to, from_=self.from_number, body=body)
            return SMSResult(ok=True)
        except Exception as e:
            return SMSResult(ok=False, error=str(e))


def get_sms_client(provider: Optional[str]) -> SMSClient:
    """
    provider: 'twilio' -> TwilioSMSClient, diğer tüm değerler -> DemoSMSClient
    """
    p = (provider or "demo").lower()
    if p == "twilio":
        return TwilioSMSClient()
    return DemoSMSClient()


# Opsiyonel kısa yol (demo)
def send_sms_demo(to_number: str, body: str) -> bool:
    print(f"[DEMO SMS] to={to_number} body={body}")
    return True
