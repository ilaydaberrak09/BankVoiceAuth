# BankVoiceAuth - Voice Biometric Authentication System
# This package contains voice processing, OTP verification, and banking integration modules

__version__ = "1.0.0"
__author__ = "BankVoiceAuth Team"

# Import main modules for easier access
try:
    from . import run_and_log
    from . import transfer_flow
    from . import voice_match
    from . import extract_mfcc
    from . import otp_totp
    from . import sms_sender
    from . import record_audio
    from . import play_audio
except ImportError:
    # Handle import errors gracefully
    pass

__all__ = [
    "run_and_log",
    "transfer_flow", 
    "voice_match",
    "extract_mfcc",
    "otp_totp",
    "sms_sender",
    "record_audio",
    "play_audio"
]
