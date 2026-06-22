import tkinter as tk
from tkinter import messagebox
import subprocess
import sys
from pathlib import Path
import threading
import os
from datetime import datetime
import time
import re

BASE_DIR = Path(__file__).resolve().parents[1]

MONTHS_TR = {
    1: "Ocak", 2: "Şubat", 3: "Mart", 4: "Nisan",
    5: "Mayıs", 6: "Haziran", 7: "Temmuz", 8: "Ağustos",
    9: "Eylül", 10: "Ekim", 11: "Kasım", 12: "Aralık"
}

current_process = None
process_lock = threading.Lock()


def get_today_phrase() -> str:
    today = datetime.now()
    return f"{today.day} {MONTHS_TR[today.month]} {today.year} tarihindeki işlemi onaylıyorum"


def update_result(text: str, color: str = "blue"):
    root.after(0, lambda: result_label.config(text=text, fg=color))


def append_log(text: str):
    def write():
        log_text.insert(tk.END, text + "\n")
        log_text.see(tk.END)
    root.after(0, write)


def set_otp_state(enabled: bool):
    def update():
        otp_entry.config(state="normal" if enabled else "disabled")
        otp_button.config(state="normal" if enabled else "disabled")
    root.after(0, update)


def send_otp_to_process():
    global current_process

    otp_code = otp_entry.get().strip()

    if not otp_code:
        messagebox.showwarning("Uyarı", "OTP kodunu giriniz.")
        return

    with process_lock:
        p = current_process

    if p is None or p.poll() is not None or p.stdin is None:
        messagebox.showerror("Hata", "OTP bekleyen aktif işlem yok.")
        return

    try:
        p.stdin.write(otp_code + "\n")
        p.stdin.flush()
        set_otp_state(False)
        update_result("OTP gönderildi.\nSonuç bekleniyor...", "orange")
        append_log("[GUI] OTP kodu gönderildi.")
    except Exception as e:
        messagebox.showerror("Hata", f"OTP gönderilemedi: {e}")


def run_process_live_initial(inputs: str, mode: str) -> str:
    global current_process

    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"

    p = subprocess.Popen(
        [sys.executable, str(BASE_DIR / "src" / "transfer_flow.py")],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        cwd=str(BASE_DIR),
        env=env,
        bufsize=1
    )

    with process_lock:
        current_process = p

    if p.stdin:
        p.stdin.write(inputs)
        p.stdin.flush()

    output_lines = []

    if p.stdout:
        for line in p.stdout:
            line = line.rstrip()
            output_lines.append(line)
            append_log(line)

            if "Musteri olusturuldu" in line and "Kullanici ID" in line:
                match = re.search(r"Kullanici ID:\s*(\d+)", line)
                if match:
                    update_result(f"Müşteri oluşturuldu.\nKullanıcı ID: {match.group(1)}", "green")

            elif "1/3. ses kaydi basliyor" in line:
                update_result('1/3 ses kaydı alınıyor...\n"Merhaba ben [ADINIZ]"', "orange")

            elif "2/3. ses kaydi basliyor" in line:
                update_result('2/3 ses kaydı alınıyor...\n"Merhaba ben [ADINIZ]"', "orange")

            elif "3/3. ses kaydi basliyor" in line:
                update_result('3/3 ses kaydı alınıyor...\n"Merhaba ben [ADINIZ]"', "orange")

            elif "3 ses kaydindan ortak ses profili olusturuldu" in line:
                update_result("Müşteri oluşturuldu.\n3 ses kaydı tamamlandı.", "green")

            elif "Verify kaydi aliniyor" in line:
                update_result("Transfer doğrulama kaydı alınıyor...", "orange")

            elif "Tarih dogrulamasi basarili" in line:
                update_result("Tarih doğrulaması başarılı.\nSes eşleştirme yapılıyor...", "green")

            elif "Tarih dogrulamasi basarisiz" in line:
                update_result("Transfer REDDEDİLDİ\nSebep: Tarih doğrulaması başarısız.", "red")

            elif "Ses eslestirme calisiyor" in line:
                update_result("Ses eşleştirme çalışıyor...", "orange")

            elif "Email OTP gonderiliyor" in line:
                update_result("Ses doğrulanamadı.\nEmail OTP gönderiliyor...", "orange")

            elif "Email gonderildi" in line or "OTP email gönderildi" in line:
                update_result("Email OTP gönderildi.\nMaildeki kodu girip OTP Gönder'e basın.", "orange")

            elif "OTP kodunu giriniz (Email)" in line:
                update_result("OTP bekleniyor.\nMaildeki kodu GUI'ye girin.", "orange")
                set_otp_state(True)

            elif "KARAR: ONAY" in line:
                update_result("Ses doğrulandı.\nTransfer ONAYLANIYOR...", "green")

            elif "KARAR: EK" in line:
                update_result("Ses doğrulanamadı.\nEk doğrulama gerekli: OTP", "orange")

            elif "Email OTP dogrulandi" in line:
                update_result("Email OTP doğrulandı.\nTransfer onaylanıyor...", "green")

            elif "NIHAI KARAR: ONAY" in line:
                update_result("Transfer ONAYLANDI", "green")
                set_otp_state(False)

            elif "NIHAI KARAR: RED" in line:
                update_result("Transfer REDDEDİLDİ", "red")
                set_otp_state(False)

    p.wait()

    with process_lock:
        current_process = None

    set_otp_state(False)
    return "\n".join(output_lines)


def create_customer():
    name = name_entry.get().strip()
    phone = phone_entry.get().strip()
    email = email_entry.get().strip()

    if not name or not phone or not email:
        messagebox.showwarning("Uyarı", "Ad soyad, telefon ve email giriniz.")
        return

    log_text.delete("1.0", tk.END)
    set_otp_state(False)

    update_result(
        'Müşteri oluşturuluyor...\nLütfen 3 kez şu cümleyi söyleyin:\n"Merhaba ben [ADINIZ]"',
        "orange"
    )

    def task():
        output = run_process_live_initial(f"1\n{name}\n{phone}\n{email}\n", mode="customer")

        if "zaten kayitli" in output:
            update_result("Bu telefon veya email zaten kayıtlı.", "red")
        elif "Kullanici ID" not in output:
            update_result("Müşteri oluşturma tamamlandı.\nLog çıktısını kontrol edin.", "blue")

    threading.Thread(target=task, daemon=True).start()


def start_transfer():
    user_id = id_entry.get().strip()
    amount = amount_entry.get().strip()

    if not user_id or not amount:
        messagebox.showwarning("Uyarı", "Kullanıcı ID ve transfer tutarı giriniz.")
        return

    log_text.delete("1.0", tk.END)
    otp_entry.delete(0, tk.END)
    set_otp_state(False)

    phrase = get_today_phrase()

    update_result(
        f'Hazırlanın...\n3 saniye sonra kayıt başlayacak.\nSöylenecek cümle:\n"{phrase}"',
        "orange"
    )

    def task():
        time.sleep(3)

        update_result(
            f'Kayıt başladı.\nLütfen söyleyin:\n"{phrase}"',
            "orange"
        )

        # OTP kodu burada gönderilmiyor.
        # Transfer akışı OTP isterse süreç açık kalıyor, kullanıcı OTP Gönder butonuyla kodu sonradan iletiyor.
        run_process_live_initial(f"2\n{user_id}\n{amount}\n", mode="transfer")

    threading.Thread(target=task, daemon=True).start()


root = tk.Tk()
root.title("BankVoiceAuth")
root.geometry("850x740")

title = tk.Label(root, text="BankVoiceAuth", font=("Arial", 20, "bold"))
title.pack(pady=10)

frame1 = tk.LabelFrame(root, text="Yeni Müşteri Oluştur", padx=10, pady=10)
frame1.pack(fill="x", padx=20, pady=8)

tk.Label(frame1, text="Ad Soyad").grid(row=0, column=0, sticky="w")
name_entry = tk.Entry(frame1, width=50)
name_entry.grid(row=0, column=1, padx=5, pady=3)

tk.Label(frame1, text="Telefon").grid(row=1, column=0, sticky="w")
phone_entry = tk.Entry(frame1, width=50)
phone_entry.grid(row=1, column=1, padx=5, pady=3)

tk.Label(frame1, text="Email").grid(row=2, column=0, sticky="w")
email_entry = tk.Entry(frame1, width=50)
email_entry.grid(row=2, column=1, padx=5, pady=3)

create_button = tk.Button(
    frame1,
    text="Müşteri Oluştur + Ses Kaydı Al",
    width=30,
    command=create_customer
)
create_button.grid(row=3, column=1, pady=10)

frame2 = tk.LabelFrame(root, text="Para Transferi", padx=10, pady=10)
frame2.pack(fill="x", padx=20, pady=8)

tk.Label(frame2, text="Kullanıcı ID").grid(row=0, column=0, sticky="w")
id_entry = tk.Entry(frame2, width=50)
id_entry.grid(row=0, column=1, padx=5, pady=3)

tk.Label(frame2, text="Transfer Tutarı (TL)").grid(row=1, column=0, sticky="w")
amount_entry = tk.Entry(frame2, width=50)
amount_entry.grid(row=1, column=1, padx=5, pady=3)

tk.Label(frame2, text="OTP Kodu").grid(row=2, column=0, sticky="w")
otp_entry = tk.Entry(frame2, width=50)
otp_entry.grid(row=2, column=1, padx=5, pady=3)

otp_button = tk.Button(
    frame2,
    text="OTP Gönder",
    width=20,
    command=send_otp_to_process
)
otp_button.grid(row=3, column=1, pady=5)

transfer_button = tk.Button(
    frame2,
    text="Transfer Başlat",
    width=20,
    command=start_transfer
)
transfer_button.grid(row=4, column=1, pady=10)

result_label = tk.Label(
    root,
    text="Sonuç burada görüntülenecek",
    fg="blue",
    font=("Arial", 12),
    justify="center"
)
result_label.pack(pady=10)

log_frame = tk.LabelFrame(root, text="İşlem Detayları", padx=10, pady=10)
log_frame.pack(fill="both", expand=True, padx=20, pady=10)

log_text = tk.Text(log_frame, height=14, wrap="word")
log_text.pack(fill="both", expand=True)

set_otp_state(False)

root.mainloop()