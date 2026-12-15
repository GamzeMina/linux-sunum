import os
import signal
import sys
import time

KAYIT = "kayit.txt"
sayi = 0

# Önceki çalışmadan kayıt kaldıysa oradan devam et
if os.path.exists(KAYIT):
    with open(KAYIT) as f:
        sayi = int(f.read())
    os.remove(KAYIT)
    print(f"Kayıt dosyası bulundu, {sayi} sayısından devam ediyorum.")


def nazik_kapan(sinyal, cerceve):
    print(f"\nSIGTERM aldım! Sayıyı ({sayi}) dosyaya kaydedip düzgünce kapanıyorum.", flush=True)
    with open(KAYIT, "w") as f:
        f.write(str(sayi))
    sys.exit(0)


signal.signal(signal.SIGTERM, nazik_kapan)

print(f"Sayaç2 başladı. PID: {os.getpid()}   PPID: {os.getppid()}")
print("SIGTERM'i yakalarım ama SIGKILL'i (kill -9) yakalayamam.")
print()

try:
    while True:
        sayi += 1
        print(f"Sayaç: {sayi}", flush=True)
        time.sleep(1)
except KeyboardInterrupt:
    print(f"\nCtrl+C ile kapatıldı. Son sayı: {sayi}")