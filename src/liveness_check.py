from datetime import datetime
import re


def get_today_phrase() -> str:
    today = datetime.now()

    day = today.day
    year = today.year

    months = {
        1: "Ocak",
        2: "Şubat",
        3: "Mart",
        4: "Nisan",
        5: "Mayıs",
        6: "Haziran",
        7: "Temmuz",
        8: "Ağustos",
        9: "Eylül",
        10: "Ekim",
        11: "Kasım",
        12: "Aralık"
    }

    month_name = months[today.month]

    return f"{day} {month_name} {year} tarihindeki işlemi onaylıyorum"


def extract_date_from_text(text: str) -> str | None:
    text = text.lower()

    # Eski format: 20.06.2026
    numeric_match = re.search(r"\b\d{2}\.\d{2}\.\d{4}\b", text)
    if numeric_match:
        return numeric_match.group(0)

    # Yeni format: 20 Haziran 2026
    months = {
        "ocak": "01",
        "şubat": "02",
        "subat": "02",
        "mart": "03",
        "nisan": "04",
        "mayıs": "05",
        "mayis": "05",
        "haziran": "06",
        "temmuz": "07",
        "ağustos": "08",
        "agustos": "08",
        "eylül": "09",
        "eylul": "09",
        "ekim": "10",
        "kasım": "11",
        "kasim": "11",
        "aralık": "12",
        "aralik": "12",
    }

    word_match = re.search(
        r"\b(\d{1,2})\s+([a-zçğıöşü]+)\s+(\d{4})\b",
        text
    )

    if word_match:
        day = word_match.group(1).zfill(2)
        month_word = word_match.group(2)
        year = word_match.group(3)

        if month_word in months:
            return f"{day}.{months[month_word]}.{year}"

    return None


def check_liveness_text(spoken_text: str) -> dict:
    expected_date = datetime.now().strftime("%d.%m.%Y")
    expected_phrase = get_today_phrase()

    found_date = extract_date_from_text(spoken_text)

    if found_date != expected_date:
        return {
            "passed": False,
            "reason": "Tarih hatalı veya bulunamadı",
            "expected_date": expected_date,
            "found_date": found_date,
            "expected_phrase": expected_phrase
        }

    return {
        "passed": True,
        "reason": "Tarih kontrolü başarılı",
        "expected_date": expected_date,
        "found_date": found_date,
        "expected_phrase": expected_phrase
    }