import os
import sys
import time
import signal
import subprocess

if not sys.platform.startswith("linux"):
    print("Bu program Linux (veya WSL) üzerinde çalışır.")
    sys.exit(1)

isler = {}        
zombiler = []     
orphanlar = []    
is_sayaci = 0


def durum_oku(pid):
    """Sürecin STAT harfini ve PPID'ini döndürür. Süreç yoksa None."""
    try:
        with open(f"/proc/{pid}/stat") as f:
            s = f.read()
    except FileNotFoundError:
        return None
    sag = s[s.rfind(")") + 2:].split()
    return sag[0], int(sag[1])


def isleri_listele():
    """jobs komutunun karşılığı."""
    if not isler:
        print("  (hiç iş yok)")
        return
    for no in list(isler):
        pid = isler[no]
        d = durum_oku(pid)
        if d is None or d[0] == "Z":
            try:
                os.waitpid(pid, os.WNOHANG)
            except ChildProcessError:
                pass
            print(f"[{no}]  Done        uzun_islem  (PID {pid})")
            del isler[no]
        else:
            ad = "Stopped" if d[0] == "T" else "Running"
            print(f"[{no}]  {ad:<10}  uzun_islem  PID={pid}  STAT={d[0]}")


def is_sec():
    isleri_listele()
    if not isler:
        return None
    g = input("İş numarası: ").strip()
    if g.isdigit() and int(g) in isler:
        return int(g)
    print("Geçersiz numara.")
    return None


def baslat():
    """fork() + exec() ile yeni süreç başlatır."""
    global is_sayaci
    is_sayaci += 1
    sys.stdout.flush()
    pid = os.fork()                      
    if pid == 0:
        try:
        
            os.execvp("bash", ["bash", "-c", "exec -a uzun_islem sleep 300"])
        finally:
            os._exit(1)
    isler[is_sayaci] = pid
    print(f"[{is_sayaci}] {pid}  -> fork() + exec() ile 'uzun_islem' başladı")
    print(f"Çocuğun PID'i {pid}, PPID'i bu programın PID'i ({os.getpid()})")


def ps_goster():
    """ps ile PID, PPID, STAT bilgisi."""
    pidler = [os.getpid()] + list(isler.values()) + zombiler + orphanlar
    print(f"(İlk satır bu programın kendisi: PID {os.getpid()})")
    subprocess.run(["ps", "-o", "pid,ppid,stat,etime,cmd",
                    "-p", ",".join(map(str, pidler))])
    print("STAT: R=çalışıyor  S=uyuyor  D=kesilemeyen uyku  T=durdurulmuş  Z=zombie")


def agac_goster():
    """Parent / child ağacı."""
    subprocess.run(["ps", "--forest", "-s", str(os.getsid(0)),
                    "-o", "pid,ppid,stat,cmd"])


def durdur():
    """Ctrl+Z karşılığı: SIGSTOP."""
    no = is_sec()
    if no is None:
        return
    os.kill(isler[no], signal.SIGSTOP)
    time.sleep(0.2)
    d = durum_oku(isler[no])
    print(f"[{no}]+ Stopped   uzun_islem   (STAT={d[0] if d else '?'})")


def arka_plan():
    """bg karşılığı: SIGCONT."""
    no = is_sec()
    if no is None:
        return
    os.kill(isler[no], signal.SIGCONT)
    time.sleep(0.2)
    d = durum_oku(isler[no])
    print(f"[{no}]+ Running   uzun_islem &   (STAT={d[0] if d else '?'})")


def on_plana():
    """fg karşılığı: devam ettir ve bitmesini bekle."""
    no = is_sec()
    if no is None:
        return
    pid = isler[no]
    os.kill(pid, signal.SIGCONT)
    print("uzun_islem  (ön planda; Ctrl+C ile kesebilirsin)")
    try:
        os.waitpid(pid, 0)
        print("İş tamamlandı.")
    except KeyboardInterrupt:
        print("\nCtrl+C: sinyal hem programa hem işe gitti.")
        try:
            os.waitpid(pid, 0)
        except ChildProcessError:
            pass
    isler.pop(no, None)


def sonlandir(sinyal):
    """kill (SIGTERM) ve kill -9 (SIGKILL)."""
    no = is_sec()
    if no is None:
        return
    pid = isler[no]
    d = durum_oku(pid)
    os.kill(pid, sinyal)
    if sinyal == signal.SIGTERM and d and d[0] == "T":
        os.kill(pid, signal.SIGCONT)
        print("Not: Durdurulmuş süreç SIGTERM'i ancak devam edince alır, SIGCONT da gönderildi.")
    try:
        _, durum = os.waitpid(pid, 0)
        if os.WIFSIGNALED(durum):
            ad = signal.Signals(os.WTERMSIG(durum)).name
            print(f"wait(): süreç {ad} ile sonlandı ve kaydı silindi.")
    except ChildProcessError:
        pass
    del isler[no]


def zombi_olustur():
    """Çocuk exit() yapar ama ebeveyn wait() çağırmaz."""
    pid = os.fork()
    if pid == 0:
        os._exit(0)                     
    zombiler.append(pid)
    time.sleep(0.3)
    print(f"Çocuk (PID {pid}) exit() ile bitti, ama ben wait() ÇAĞIRMADIM.")
    subprocess.run(["ps", "-o", "pid,ppid,stat,cmd", "-p", str(pid)])
    print("STAT = Z  ->  zombie (defunct). Seçenek 11 ile wait() çağırıp temizleyebilirsin.")


def zombi_temizle():
    if not zombiler:
        print("Temizlenecek zombie yok.")
        return
    for pid in zombiler:
        try:
            os.waitpid(pid, 0)
            print(f"wait() çağrıldı -> PID {pid} kaydı silindi.")
        except ChildProcessError:
            pass
    zombiler.clear()


def orphan_olustur():
    """Ebeveyn önce biter, çocuk çalışmaya devam eder."""
    r, w = os.pipe()
    p = os.fork()
    if p == 0:                           
        os.close(r)
        c = os.fork()
        if c == 0:                    
            os.close(w)
            try:
                os.execvp("bash", ["bash", "-c", "exec -a yetim_islem sleep 120"])
            finally:
                os._exit(1)
        os.write(w, str(c).encode())
        os.close(w)
        os._exit(0)                      
    os.close(w)
    c = int(os.read(r, 100).decode())
    os.close(r)
    os.waitpid(p, 0)
    time.sleep(0.5)
    orphanlar.append(c)
    d = durum_oku(c)
    print(f"Ebeveyn bitti, çocuk (PID {c}) çalışmaya devam ediyor.")
    if d:
        print(f"Çocuğun yeni PPID'i: {d[1]}  (genelde 1 = systemd/init sahiplendi)")
    subprocess.run(["ps", "-o", "pid,ppid,stat,cmd", "-p", str(c)])


def pipe_demo():
    """IPC: pipe."""
    r, w = os.pipe()
    pid = os.fork()
    if pid == 0:
        os.close(r)
        os.write(w, "Merhaba, ben çocuk süreçten geliyorum".encode())
        os._exit(0)
    os.close(w)
    mesaj = os.read(r, 200).decode()
    os.close(r)
    os.waitpid(pid, 0)
    print("os.pipe(): ebeveyn şunu okudu ->", mesaj)
    print("\nTerminaldeki karşılığı:  ls | grep py")
    p1 = subprocess.Popen(["ls"], stdout=subprocess.PIPE)
    p2 = subprocess.Popen(["grep", "py"], stdin=p1.stdout,
                          stdout=subprocess.PIPE, text=True)
    p1.stdout.close()
    print(p2.communicate()[0] or "(eşleşen dosya yok)")
    p1.wait()


def fork_exec_demo():
    """fork, exec, wait, exit hepsi bir arada."""
    print("1) fork() çağrılıyor...")
    sys.stdout.flush()
    pid = os.fork()
    if pid == 0:
        print(f"   [ÇOCUK] Ben çocuğum. PID={os.getpid()}  PPID={os.getppid()}", flush=True)
        print("   [ÇOCUK] 2) exec() ile 'echo' programına dönüşüyorum...", flush=True)
        os.execvp("echo", ["echo", "   [EXEC] Merhaba, ben yeni program (PID aynı kaldı)"])
        os._exit(1)
    _, durum = os.waitpid(pid, 0)
    print(f"   [EBEVEYN] 3) wait(): çocuk (PID {pid}) 4) exit() ile bitti, "
          f"çıkış kodu = {os.WEXITSTATUS(durum)}")


def top_goster():
    subprocess.run("top -b -n 1 | head -15", shell=True)


def ps_aux_goster():
    subprocess.run("ps aux | head -15", shell=True)


def cikis_temizligi():
    for pid in list(isler.values()):
        try:
            os.kill(pid, signal.SIGKILL)
            os.waitpid(pid, 0)
        except (ProcessLookupError, ChildProcessError):
            pass
    for pid in zombiler:
        try:
            os.waitpid(pid, 0)
        except ChildProcessError:
            pass
    for pid in orphanlar:
        try:
            os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass


MENU = """
==================== SÜREÇ İZLEME VE KONTROL ====================
 1  Süreç başlat (fork + exec)       9  kill -9 (SIGKILL)
 2  jobs (işleri listele)           10  Zombie oluştur
 3  ps (PID, PPID, STAT)            11  Zombiyi temizle (wait)
 4  Süreç ağacı (parent/child)      12  Orphan oluştur
 5  Ctrl+Z (durdur)                 13  Pipe (IPC) demosu
 6  bg (arka planda devam)          14  fork-exec-wait-exit demosu
 7  fg (ön plana al)                15  top (tek görünüm)
 8  kill (SIGTERM)                  16  ps aux
 0  Çıkış
=================================================================
"""

ISLEMLER = {
    "1": baslat, "2": isleri_listele, "3": ps_goster, "4": agac_goster,
    "5": durdur, "6": arka_plan, "7": on_plana,
    "8": lambda: sonlandir(signal.SIGTERM),
    "9": lambda: sonlandir(signal.SIGKILL),
    "10": zombi_olustur, "11": zombi_temizle, "12": orphan_olustur,
    "13": pipe_demo, "14": fork_exec_demo, "15": top_goster, "16": ps_aux_goster,
}

while True:
    print(MENU)
    try:
        secim = input("Seçim: ").strip()
    except (EOFError, KeyboardInterrupt):
        break
    if secim == "0":
        break
    islem = ISLEMLER.get(secim)
    if islem is None:
        print("Geçersiz seçim.")
        continue
    print()
    try:
        islem()
    except KeyboardInterrupt:
        print("\n(iptal edildi)")

cikis_temizligi()
print("Program kapandı, başlattığım süreçler temizlendi.")