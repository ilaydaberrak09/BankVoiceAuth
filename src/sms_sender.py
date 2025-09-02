# src/sms_sender.py
from __future__ import annotations
import os
from dataclasses import dataclass

@dataclass
class SMSResult:
    ok: bool
    error: str | None = None

class SMSClient:
    def send(self, to: str, body: str) -> SMSResult:
        raise NotImplementedError

class DemoSMSClient(SMSClient):
    def send(self, to: str, body: str) -> SMSResult:
        # Üretimde kullanma: sadece konsola yazar
        print(f"[DEMO SMS] to={to} body={body}")
        return SMSResult(ok=True)

class TwilioSMSClient(SMSClient):
    def __init__(self,
                 sid: str | None = None,
                 token: str | None = None,
                 from_number: str | None = None):
        self.sid = sid or os.getenv("TWILIO_ACCOUNT_SID")
        self.token = token or os.getenv("TWILIO_AUTH_TOKEN")
        self.from_number = from_number or os.getenv("TWILIO_FROM_NUMBER")

        if not self.sid or not self.token or not self.from_number:
            raise RuntimeError("Twilio bilgileri eksik. "
                               "TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, TWILIO_FROM_NUMBER ayarla.")

        try:
            from twilio.rest import Client  # type: ignore
        except Exception as e:
            raise RuntimeError("twilio paketi kurulu değil. 'pip install twilio'") from e

        self.client = Client(self.sid, self.token)

    def send(self, to: str, body: str) -> SMSResult:
        try:
            self.client.messages.create(to=to, from_=self.from_number, body=body)
            return SMSResult(ok=True)
        except Exception as e:
            return SMSResult(ok=False, error=str(e))

def get_sms_client(provider: str) -> SMSClient:
    provider = (provider or "demo").lower()
    if provider == "twilio":
        return TwilioSMSClient()
    return DemoSMSClient()

# src/sms_sender.py (opsiyonel - demo)
def send_sms_demo(to_number: str, body: str) -> bool:
    print(f"[DEMO SMS] to={to_number} body={body}")
    return True
