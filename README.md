# BankVoiceAuth
Voice biometric authentication system for banking.
## Kullanım

### Sanal ortam ve kurulum
```bash
cd ~/Desktop/BankVoiceAuth
source venv/Scripts/activate
pip install -r requirements.txt
```
### Dizin yapısı
```text
data/
  enroll/<USER_ID>/*.wav   # İlk kayıtlar (şablon)
  verify/<USER_ID>/*.wav   # İşlem anı kayıtları
  raw/*.wav                # Genel/deneme kayıtları
  features/*.csv           # MFCC öznitelikleri (gitignore)
  results/*.json           # Karar raporları (gitignore)
```
### ses kaydı
```bash 
python src/record_audio.py --mode enroll --user 1001 --duration 5
python src/record_audio.py --mode verify --user 1001 --duration 5
python src/record_audio.py --duration 2
```
### MFCC çıkarımı
```bash
python -u src/extract_mfcc.py --mode enroll --user 1001 --out data/features/mfcc_enroll_1001.csv
python -u src/extract_mfcc.py --mode verify --user 1001 --out data/features/mfcc_verify_1001.csv
python -u src/extract_mfcc.py --mode raw    --out data/features/mfcc_raw.csv
```
### Eşleştirme & Karar

```bash
# Varsayılan eşik: 0.82 (cosine). Kalite kontrolü aktiftir.
python -u src/voice_match.py --user 1001

# Sessizlik kırpma ve kalite eşikleri (gerekirse ayarla)
python -u src/voice_match.py --user 1001 --trim-top-db 25 --min-duration 1.0
python -u src/voice_match.py --user 1001 --threshold 0.85
````
### Gerekirse:
```bash
python -u src/voice_match.py --user 1001 --trim-top-db 25 --min-duration 1.0
python -u src/voice_match.py --user 1001 --threshold 0.85
```
### anomali skoru
```bash
anomaly = clamp01( 1 - (0.5*dur_score + 0.4*rms_score) + 0.3*clip_penalty )
```
### örnek
```bash
python -u src/voice_match.py --user 1001 \
  --trim-top-db 25 --min-duration 1.0 \
  --anom-target-dur 3.0 --anom-target-rms 0.01 --anom-clip-ref 0.05
```
