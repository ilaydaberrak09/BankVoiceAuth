# Pylance recognize_google metodunu bazen uyarı olarak gösterebilir; çalışma zamanı testi OK.

import speech_recognition as sr

def speech_to_text(audio_path: str) -> str:
    recognizer = sr.Recognizer()

    with sr.AudioFile(audio_path) as source:
        audio = recognizer.record(source)

    try:
        text = recognizer.recognize_google(audio, language="tr-TR") # type: ignore[attr-defined]
        return text
    except Exception:
        return ""