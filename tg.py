#!/usr/bin/env python3
"""Invio di messaggi Telegram.
python tg.py            collega te
python tg.py aggiungi   aggiunge una persona (non vede i tuoi impegni)
python tg.py rimuovi    toglie una persona"""
import getpass, html, json, os, sys, urllib.error, urllib.request
from pathlib import Path

API = "https://api.telegram.org"
CONFIG = Path.home() / ".config/jarvis/telegram.json"
LIMIT = 4000                       # Telegram accetta al massimo 4096 caratteri

def call(token, method, **params):
    req = urllib.request.Request(f"{API}/bot{token}/{method}", json.dumps(params).encode(),
                                 {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.load(r)["result"]

def to_html(line):
    text = html.escape(line.lstrip("# "), quote=False) if line.startswith("#") else html.escape(line, quote=False)
    return f"<b>{text}</b>" if line.startswith("#") else text

def split(text):
    """Divide in messaggi senza mai spezzare una riga."""
    parts, current = [], ""
    for line in map(to_html, text.strip().splitlines()):
        if current and len(current) + len(line) + 1 > LIMIT:
            parts.append(current)
            current = ""
        current += line + "\n"
    return parts + [current]

def load():
    return json.loads(CONFIG.read_text()) if CONFIG.exists() else {}

def save(cfg):
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(CONFIG, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(cfg, f)

def send(text, chat_id=None):
    cfg = load()
    for part in split(text):
        call(cfg["token"], "sendMessage", chat_id=chat_id or cfg["chat_id"], text=part,
             parse_mode="HTML", link_preview_options={"is_disabled": True})

def send_report(full, public):
    """A te il report completo, agli altri quello senza impegni."""
    for person in load().get("others", []):
        try:
            send(public, person["id"])
        except OSError as e:           # per esempio ha bloccato il bot
            print(f"Non inviato a {person['name']}: {e}")
    send(full)

def choose_chat(token, question, skip=()):
    """Cerca chi ha scritto al bot e chiede conferma."""
    for u in {u["message"]["chat"]["id"]: u["message"]["chat"]
              for u in call(token, "getUpdates")
              if u.get("message", {}).get("chat", {}).get("type") == "private"}.values():
        who = f"{u.get('first_name', '')} @{u.get('username', '-')}"
        if u["id"] not in skip and input(f"{question} {who}? [y/N] ").strip().lower() == "y":
            return u["id"], u.get("first_name", "?")
    sys.exit("Nessuna chat confermata. Scrivi 'ciao' al bot e riprova.")

def setup():
    token = getpass.getpass("Token di BotFather (non viene mostrato): ").strip()
    name = call(token, "getMe")["username"]
    input(f"Apri t.me/{name}, premi Avvia, scrivi 'ciao' e poi premi Invio qui. ")
    chat_id, _ = choose_chat(token, "Sei tu:")
    save({**load(), "token": token, "chat_id": chat_id})
    send("# Jarvis\nCollegamento riuscito.")
    print("Fatto, controlla Telegram.")

def add():
    cfg = load()
    if "token" not in cfg:
        sys.exit("Prima collega te stesso: python tg.py")
    name = call(cfg["token"], "getMe")["username"]
    input(f"L'altra persona apre t.me/{name}, preme Avvia e scrive 'ciao'. Poi premi Invio qui. ")
    others = cfg.setdefault("others", [])
    chat_id, person = choose_chat(cfg["token"], "Aggiungo", {cfg["chat_id"], *(p["id"] for p in others)})
    others.append({"id": chat_id, "name": person})
    save(cfg)
    send("# Jarvis\nDa ora riceverai il report del mattino.", chat_id)
    print(f"Fatto: {person} riceverà il report senza i tuoi impegni.")

def remove():
    cfg = load()
    cfg["others"] = [p for p in cfg.get("others", [])
                     if input(f"Tolgo {p['name']}? [y/N] ").strip().lower() != "y"]
    save(cfg)
    print("Ricevono il report, oltre a te:", ", ".join(p["name"] for p in cfg["others"]) or "nessuno")

if __name__ == "__main__":
    try:
        {"": setup, "aggiungi": add, "rimuovi": remove}[" ".join(sys.argv[1:])]()
    except KeyError as e:
        sys.exit(f"Uso: python tg.py [aggiungi | rimuovi]  ({e})")
    except urllib.error.HTTPError as e:
        sys.exit(f"Telegram ha risposto {e.code}: controlla il token.")
