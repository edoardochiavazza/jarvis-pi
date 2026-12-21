#!/usr/bin/env python3
"""Comanda Spotify sul PC. 
python music.py            collega l'account
python music.py aggiungi   aggiunge un dispositivo, per esempio lo stesso PC su Windows"""
import getpass, json, os, re, sys
from pathlib import Path

import spotipy
from spotipy.oauth2 import SpotifyOAuth

CONFIG = Path.home() / ".config/jarvis/spotify.json"
TOKEN = Path.home() / ".config/jarvis/spotify_token.json"
REDIRECT = "http://127.0.0.1:8888/callback"
SCOPE = "user-read-playback-state user-modify-playback-state"

def client(cfg):
    return spotipy.Spotify(requests_timeout=10, auth_manager=SpotifyOAuth(
        client_id=cfg["id"], client_secret=cfg["secret"], redirect_uri=REDIRECT, scope=SCOPE,
        open_browser=False, cache_handler=spotipy.CacheFileHandler(cache_path=str(TOKEN))))

def find(sp, query):
    """(nome, parametri per far partire la musica), oppure None."""
    vague = re.match(r"(some|a bit of|un po' di) ", query, re.I) or \
        re.search(r"\b(music|musica|playlist)\b", query, re.I)
    kind = "playlist" if vague else "track"
    query = re.sub(r"^(some|a bit of|un po' di) ", "", query, flags=re.I)
    query = query if vague else re.sub(r" by ", " ", query, flags=re.I)
    found = [x for x in sp.search(q=query, type=kind, limit=5)[f"{kind}s"]["items"] if x]
    if not found:
        return None
    x = found[0]
    if vague:
        return f"playlist {x['name']}", {"context_uri": x["uri"]}
    return f"{x['name']} - {x['artists'][0]['name']}", {"uris": [x["uri"]]}

def run(action, text="", sp=None):
    """Esegue play, pause, resume, next, previous o volume e racconta com'è andata."""
    if sp is None:
        if not CONFIG.exists() or not TOKEN.exists():
            return "Spotify non è collegato: lancia music.py"
    try:
        cfg = json.loads(CONFIG.read_text())
        sp = sp or client(cfg)
        pc = next((d for d in sp.devices()["devices"] if d["name"] in cfg["devices"]), None)
        if pc is None:
            return "Spotify non è aperto sul PC."
        if action == "play" and text:
            match = find(sp, text)
            if match is None:
                return f"Non ho trovato '{text}'."
            sp.start_playback(device_id=pc["id"], **match[1])
            return f"In riproduzione: {match[0]}"
        if action in ("play", "resume"):
            sp.start_playback(device_id=pc["id"])
            return "Musica ripresa."
        if action == "volume":
            now = pc.get("volume_percent") or 0
            new = {"up": now + 15, "down": now - 15}.get(text)
            new = max(0, min(100, int(text) if new is None else new))
            sp.volume(new, device_id=pc["id"])
            return f"Volume al {new}%."
        {"pause": sp.pause_playback, "next": sp.next_track,
         "previous": sp.previous_track}[action](device_id=pc["id"])
        return "Fatto."
    except spotipy.SpotifyException as e:
        return f"Spotify ha risposto {e.http_status}: {e.msg}"
    except (OSError, spotipy.SpotifyOauthError) as e:
        return f"Spotify non raggiungibile ({type(e).__name__})."

def add_devices(sp, cfg):
    input("\nApri Spotify sul PC, fai partire un brano e premi Invio. ")
    while not (devices := sp.devices()["devices"]):
        input("Non vedo nessun dispositivo. Fai partire un brano e premi Invio. ")
    for d in devices:
        if d["name"] in cfg["devices"]:
            print(f"'{d['name']}' c'è già.")
        elif input(f"Uso '{d['name']}' ({d['type']})? [y/N] ").strip().lower() == "y":
            cfg["devices"].append(d["name"])
    if not cfg["devices"]:
        sys.exit("Nessun dispositivo scelto: riprova con Spotify aperto sul PC.")
    with os.fdopen(os.open(CONFIG, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        json.dump(cfg, f)
    print("Dispositivi:", ", ".join(cfg["devices"]))

def setup():
    cfg = {"id": input("Client ID: ").strip(),
           "secret": getpass.getpass("Client secret (non viene mostrato): ").strip()}
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    TOKEN.unlink(missing_ok=True)
    print("\nApri nel browser l'indirizzo qui sotto e premi Accetta. La pagina dopo darà errore:\n"
          "è normale. Copia TUTTO l'indirizzo dalla barra del browser e incollalo qui.\n")
    sp = client(cfg)
    cfg["devices"] = []
    add_devices(sp, cfg)
    print("Fatto. Prova:  python music.py play Yellow by Coldplay")

if __name__ == "__main__":
    if len(sys.argv) == 1:
        setup()
    elif sys.argv[1] == "aggiungi":
        if not CONFIG.exists():
            sys.exit("Prima collega l'account: python music.py")
        saved = json.loads(CONFIG.read_text())
        add_devices(client(saved), saved)
    else:
        print(run(sys.argv[1], " ".join(sys.argv[2:])))
