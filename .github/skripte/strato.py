"""Lädt _strato/index.html in den Ordner Gemeinde-Manager bei STRATO.

Sicherungen:
- Es wird nur die Datei index.html ersetzt, nichts wird gelöscht.
- Der Zugang muss direkt im Ordner Gemeinde-Manager landen, sonst bricht der Ablauf ab.
- Die bisherige Fassung wird vorher gesichert und bei einem Fehler zurückgespielt.
- Der Server wird am gespeicherten Schlüssel wiedererkannt (.github/strato-hostkey).
"""
import hashlib, os, pathlib, sys, time, urllib.request
import paramiko

NEU = pathlib.Path(os.environ.get('NEU', '_strato/index.html'))
KEYS = pathlib.Path(os.environ.get('KEYS', '.github/strato-hostkey'))
SICHER = pathlib.Path(os.environ.get('SICHER', 'sicherung'))
WEB = os.environ.get('WEB', 'https://efgg-erkelenz.de/Gemeinde-Manager/index.html')
PORT = int(os.environ.get('PORT', '22'))
MERKMAL = '<title>Gemeinde-Manager'.encode()

def ende(text):
    print(f'::error::{text}'); sys.exit(1)
def summe(b): return hashlib.sha256(b).hexdigest()
def lesen(sftp, name):
    with sftp.open(name, 'rb') as f: return f.read()

def tauschen(sftp, inhalt, name='index.html'):
    """Erst vollständig daneben hochladen und prüfen, dann in einem Schritt umbenennen."""
    tmp = name + '.neu'
    with sftp.open(tmp, 'wb') as f: f.write(inhalt)
    if summe(lesen(sftp, tmp)) != summe(inhalt): raise RuntimeError('Übertragung unvollständig')
    sftp.posix_rename(tmp, name)
    if summe(lesen(sftp, name)) != summe(inhalt): raise RuntimeError('Datei stimmt nach dem Austausch nicht')

def im_netz():
    """Prüfsumme der öffentlich ausgelieferten Datei, None wenn nicht erreichbar."""
    try:
        r = urllib.request.Request(f'{WEB}?x={time.time()}', headers={'Cache-Control': 'no-cache', 'User-Agent': 'Mozilla/5.0 Gemeinde-Manager'})
        with urllib.request.urlopen(r, timeout=30) as a: return summe(a.read())
    except Exception as e:
        print('Internetseite nicht abrufbar:', e); return None

def main():
    neu = NEU.read_bytes()
    if len(neu) < 100_000 or MERKMAL not in neu or not neu.rstrip().endswith(b'</html>'):
        ende('Die neue index.html sieht unvollständig aus. Es wurde nichts hochgeladen.')
    c = paramiko.SSHClient()
    if KEYS.exists():
        c.load_host_keys(str(KEYS)); c.set_missing_host_key_policy(paramiko.RejectPolicy())
    else:
        c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    try:
        c.connect(os.environ['STRATO_SERVER'].strip(), PORT, os.environ['STRATO_BENUTZER'].strip(), os.environ['STRATO_PASSWORT'],
                  allow_agent=False, look_for_keys=False, timeout=30, banner_timeout=30, auth_timeout=30)
    except paramiko.AuthenticationException:
        ende('STRATO lehnt Benutzername oder Passwort ab. Bitte die drei Geheimnisse bei GitHub prüfen.')
    except paramiko.BadHostKeyException:
        ende('Der STRATO-Server hat einen anderen Schlüssel als beim ersten Mal. Zur Sicherheit abgebrochen.')
    except (OSError, paramiko.SSHException) as e:
        ende(f'STRATO-Server nicht erreichbar ({type(e).__name__}). Servername prüfen oder später erneut versuchen.')
    if not KEYS.exists(): c.save_host_keys(str(KEYS))
    sftp = c.open_sftp()
    namen = sftp.listdir('.')
    if 'index.html' not in namen or 'manifest.webmanifest' not in namen:
        ende('Der Zugang landet nicht im Ordner Gemeinde-Manager. Bitte bei STRATO das Startverzeichnis prüfen. Es wurde nichts geändert.')
    alt = lesen(sftp, 'index.html')
    if MERKMAL not in alt:
        ende('Im Startverzeichnis liegt eine andere Seite, nicht der Gemeinde-Manager. Es wurde nichts geändert.')
    SICHER.mkdir(exist_ok=True); (SICHER / 'index.html').write_bytes(alt)
    print('Bisher:', summe(alt)[:12], len(alt), 'Bytes')
    print('Neu:   ', summe(neu)[:12], len(neu), 'Bytes')
    if alt == neu: print('::notice::Diese Fassung ist schon online.'); return
    try:
        tauschen(sftp, neu)
        for versuch in range(5):
            netz = im_netz()
            if netz == summe(neu): print('::notice::Neue Fassung ist online und geprüft.'); return
            time.sleep(float(os.environ.get('PAUSE', '6')))
        if netz is None:
            print('::warning::Bei STRATO liegt die neue Fassung. Die Internetseite konnte von hier aus nicht geprüft werden.'); return
        raise RuntimeError('Die Internetseite zeigt nicht die neue Fassung')
    except Exception as e:
        try: tauschen(sftp, alt)
        except Exception as f: ende(f'{e}. Auch das Zurückspielen schlug fehl ({f}). Die alte Fassung liegt in der Sicherung.')
        ende(f'{e}. Die bisherige Fassung wurde zurückgespielt.')

main()
