#!/usr/bin/env python3
"""Legge le email nuove da Gmail senza segnarle come lette.
Prima volta: python mail.py   (serve una password per le app di Google)"""
import email, getpass, html, imaplib, json, os, re, sys
from datetime import datetime, timezone
from email.policy import default
from email.utils import parseaddr, parsedate_to_datetime
from pathlib import Path

CONFIG = Path.home() / ".config/jarvis/gmail.json"
HOST = "imap.gmail.com"
QUERY = "category:primary newer_than:3d"      # solo la scheda Principale, ultimi 3 giorni
MAX_SIZE = 5_000_000                          # email più grandi: solo mittente e oggetto

def connect(cfg):
    box = imaplib.IMAP4_SSL(HOST, timeout=30)
    box.login(cfg["user"], cfg["password"])
    box.select("INBOX", readonly=True)        # sola lettura: nulla viene segnato come letto
    return box

def text_of(msg):
    """Il testo dell'email, senza HTML."""
    part = msg.get_body(preferencelist=("plain", "html"))
    if part is None:
        return ""
    try:
        body = part.get_content()
    except (LookupError, ValueError):
        body = part.get_payload(decode=True).decode("utf-8", "replace")
    if part.get_content_subtype() == "html":
        body = re.sub(r"(?is)<(script|style).*?</\1>", " ", body)
        body = html.unescape(re.sub(r"<[^>]+>", " ", body))
    # toglie le righe citate delle risposte ("> ...") e il testo dopo "Il giorno ... ha scritto:"
    body = re.split(r"\n(?:On .{5,80} wrote:|Il giorno .{5,80} ha scritto:)", body)[0]
    lines = [l for l in body.splitlines() if not l.lstrip().startswith(">")]
    return " ".join(" ".join(lines).split())

def new_emails(since, limit=10):
    """Email arrivate dopo `since` (secondi), dalla più recente. Ritorna (lista, quante in totale)."""
    cfg = json.loads(CONFIG.read_text())
    box = connect(cfg)
    try:
        status, data = box.uid("SEARCH", "X-GM-RAW", f'"{QUERY}"')
        uids = data[0].split()[::-1] if status == "OK" and data[0] else []
        found = []
        for uid in uids:
            _, meta = box.uid("FETCH", uid, "(INTERNALDATE RFC822.SIZE X-GM-THRID)")
            info = meta[0].decode() if isinstance(meta[0], bytes) else meta[0][0].decode()
            when = imaplib.Internaldate2tuple(meta[0] if isinstance(meta[0], bytes) else meta[0][0])
            when = datetime(*when[:6], tzinfo=timezone.utc).timestamp() if when else 0
            if when and when < since:
                break                         # le altre sono ancora più vecchie
            size = int(re.search(r"RFC822\.SIZE (\d+)", info)[1])
            thread = int(re.search(r"X-GM-THRID (\d+)", info)[1])
            part = "BODY.PEEK[]" if size <= MAX_SIZE else "BODY.PEEK[HEADER]"
            _, raw = box.uid("FETCH", uid, f"({part})")
            msg = email.message_from_bytes(raw[0][1], policy=default)
            name, addr = parseaddr(str(msg.get("From", "")))
            found.append({"from": name or addr, "subject": " ".join(str(msg.get("Subject", "(senza oggetto)")).split()),
                          "text": text_of(msg) if size <= MAX_SIZE else "",
                          "link": f"https://mail.google.com/mail/?authuser={cfg['user']}#all/{thread:x}"})
        return found[:limit], len(found)
    finally:
        box.logout()

def setup():
    print("Serve una password per le app: myaccount.google.com/apppasswords\n"
          "(funziona solo con la verifica in due passaggi attiva).")
    cfg = {"user": input("Indirizzo Gmail: ").strip(),
           "password": getpass.getpass("Password per le app (non viene mostrata): ").replace(" ", "")}
    try:
        connect(cfg).logout()
    except imaplib.IMAP4.error as e:
        sys.exit(f"Accesso rifiutato da Gmail: {e}")
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    with os.fdopen(os.open(CONFIG, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w") as f:
        json.dump(cfg, f)
    mails, total = new_emails(0, limit=3)
    print(f"Fatto. Ultime email nella scheda Principale ({total} negli ultimi 3 giorni):")
    for m in mails:
        print(f"- {m['from']}: {m['subject']}")

if __name__ == "__main__":
    setup()
