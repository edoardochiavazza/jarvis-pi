#!/usr/bin/env python3
"""Jarvis: chatbot da terminale per comandare il PC e Spotify dal Raspberry Pi."""
import json, re, readline, subprocess, sys, urllib.request
from pathlib import Path

# ---- DA CONFIGURARE ------------------------------------------------------------
PC_MAC = "AA:BB:CC:DD:EE:FF"  # MAC della scheda Ethernet del PC (sul PC: ip -br link)
PC_SSH = "jarvis-pc"          # nome dell'host in ~/.ssh/config del Raspberry (vedi README)
# LLM per le frasi libere: Ollama sulla CPU, lo stesso modello del report.
# Con l'AI HAT+ 2 puoi usare invece hailo-ollama (vedi README):
#   LLM_URL = "http://localhost:8000/api/chat"; MODEL = "qwen2.5-instruct:1.5b"
LLM_URL = "http://localhost:11434/api/chat"
MODEL = "gemma4:e2b"
DRY_RUN = True                # True = stampa soltanto. Mettilo a False quando tutto funziona
# ----------------------------------------------------------------------------------

COMMANDS = {
    "wake":    ["wakeonlan", PC_MAC],
    "status":  ["ssh", PC_SSH, "status"],
    "off":     ["ssh", PC_SSH, "off"],
    "windows": ["ssh", PC_SSH, "windows"],
    "report":  [sys.executable, str(Path(__file__).with_name("report.py")), "--cached"],
}
MUSIC = {"play", "pause", "resume", "next", "previous", "volume"}
CONFIRM = {"off", "windows"}

RULES = [                     # le parentesi (...) catturano il testo da passare all'azione
    (r"^(?:play|metti) (.+)$",        "play"),
    (r"^(?:pause|stop)\b",            "pause"),
    (r"^(?:play|resume)$",            "resume"),
    (r"^(?:next|skip)\b",             "next"),
    (r"^(?:previous|back)\b",         "previous"),
    (r"^volume (?:to )?(up|down|\d{1,3})%?$", "volume"),
    (r"\b(?:turn on|wake)\b",           "wake"),
    (r"\b(?:turn off|shut ?down)\b",    "off"),
    (r"\b(?:switch|reboot) to windows\b", "windows"),
    (r"^status$",                     "status"),
    (r"\b(?:report|news|briefing)\b",   "report"),
]

PROMPT = """You control a PC. Reply with JSON only: {"action": "...", "text": "..."}
Actions: wake (turn the PC on), off (shut it down), windows (reboot into Windows),
status (is the PC on?), report (news, weather and calendar of the day),
play (music on Spotify: put what to search in "text"), pause, next,
volume ("text" is up or down), chat (anything else: put your short answer in "text").

User: I'm done for today, kill the computer
{"action": "off", "text": ""}
User: I want to play a Windows-only game
{"action": "windows", "text": ""}
User: put on something relaxing
{"action": "play", "text": "relaxing music"}
User: hi, how are you?
{"action": "chat", "text": "Fine, thanks! What can I do for you?"}"""

def ask_llm(text):
    body = {"model": MODEL, "stream": False, "messages": [
        {"role": "system", "content": PROMPT},
        {"role": "user", "content": text}]}
    if ":11434" in LLM_URL:            # Ollama: niente ragionamento, risposta solo in JSON
        body.update(think=False, format="json")
    body = json.dumps(body).encode()
    req = urllib.request.Request(LLM_URL, body, {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            content = json.load(r)["message"]["content"]
        reply = json.loads(re.search(r"\{.*\}", content, re.S)[0])   # toglie eventuali ```json
        return reply["action"], str(reply.get("text", ""))
    except OSError:
        return "chat", "(LLM non raggiungibile)"
    except (ValueError, KeyError, TypeError, AttributeError, IndexError):
        return "chat", "(non ho capito)"

def decide(text):
    for pattern, action in RULES:
        m = re.search(pattern, text, re.I)
        if m:
            return action, m.group(1).lower() if m.groups() else ""
    return ask_llm(text)

def execute(action):
    if action in CONFIRM and input(f"Confermi '{action}'? [y/N] ").strip().lower() != "y":
        return "Annullato."
    cmd = COMMANDS[action]
    if DRY_RUN and action != "report":
        return "Eseguirei: " + " ".join(cmd)
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=100)
    except (OSError, subprocess.TimeoutExpired) as e:
        return f"Errore: {e}"
    return (r.stdout or r.stderr).strip() or "Fatto."

def main():
    print("Jarvis pronto. Scrivi 'exit' per uscire.")
    while True:
        try:
            text = input("> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if text == "exit":
            break
        if not text:
            continue
        action, reply = decide(text)
        if action in MUSIC:
            if action == "volume" and not re.fullmatch(r"up|down|\d{1,3}", reply):
                print("(non ho capito)")
            else:
                import music
                print(music.run(action, reply))
        elif action in COMMANDS:
            print(execute(action))
        else:
            print(reply or "(non ho capito)")

if __name__ == "__main__":
    main()
