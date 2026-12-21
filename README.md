# Jarvis per Raspberry Pi

Assistente personale che gira tutto in locale su un **Raspberry Pi 5**:

- **Report del mattino su Telegram**: impegni di Google Calendar, email nuove, meteo con le fasce orarie di pioggia, neve e vento, notizie di politica, AI, sport e computer vision, nuovi post di blog tecnici. I riassunti li scrive un LLM locale (Gemma) e vengono controllati con le fonti.
- **Chatbot da terminale** (via SSH): accende e spegne il PC, riavvia in Windows e comanda Spotify con frasi libere, interpretate dallo stesso LLM locale.

Nessun dato viene mandato a servizi di AI esterni: i modelli girano sul Raspberry.

## Come funziona

```
07:00  timer di systemd ──► report.py
          ├─ Google Calendar (indirizzo iCal segreto)
          ├─ Gmail (IMAP, sola lettura)
          ├─ meteo Open-Meteo
          ├─ feed RSS ──► filtra ──► ordina ──► apre gli articoli
          │                                     └─► riassunto con Gemma (Ollama, CPU)
          │                                         └─► controllo dei fatti sulla fonte
          └─ tg.py ──► Telegram (sezioni private solo a te)

jarvis.py (chat via SSH) ──► regole ──► Gemma (Ollama, CPU) se serve
          ├─ wakeonlan ──► accende il PC
          ├─ ssh ──► pc/jarvis-pc ──► spegne / riavvia in Windows
          └─ music.py ──► Spotify Web API ──► musica sul PC
```

### Come vengono scelte le notizie
1. Solo articoli usciti **dopo l'ultimo report** e mai inviati prima (`history.json`).
2. Filtri per sezione: niente spettacolo in politica, solo le squadre in `BIG` per la Serie A, niente generazione video in computer vision.
3. Gli articoli sulla stessa notizia vengono raggruppati: in cima va quella **riportata da più testate**; a parità vince la fonte più in alto nella lista.
4. Computer vision: articoli di Hugging Face Papers ordinati per voti, con prima quelli sui temi in `INTERESTS` (segnati con ★).

I riassunti dell'LLM sono segnati con `[LLM]`. Una frase viene scartata se contiene numeri, unità di misura o nomi che non compaiono nella fonte, o se è nella lingua sbagliata. In quel caso resta il testo originale.

## File

| File | Dove va | Cosa fa |
|---|---|---|
| `report.py` | Raspberry | prepara il report |
| `tg.py` | Raspberry | invio su Telegram e gestione dei destinatari |
| `mail.py` | Raspberry | legge le email nuove da Gmail |
| `music.py` | Raspberry | comanda Spotify |
| `jarvis.py` | Raspberry | chatbot per comandare il PC |
| `pc/jarvis-pc` | PC Linux | esegue solo i comandi permessi |
| `systemd/` | Raspberry | servizi e timer |

## Requisiti

- Raspberry Pi 5 (8 GB consigliati) con Raspberry Pi OS 64 bit
- [Ollama](https://ollama.com) con `gemma4:e2b`, usato sia per i riassunti sia per il chatbot
- Facoltativo: AI HAT+ 2 (Hailo-10H). Il progetto **non lo richiede**: vedi in fondo come usarlo
- Un bot Telegram, e facoltativamente Spotify Premium, Google Calendar e Gmail

## Installazione

Tutti i comandi vanno dati **sul Raspberry**, tranne dove è indicato il PC.

### 1. File e librerie
```bash
git clone https://github.com/edoardochiavazza/jarvis-pi.git
cp jarvis-pi/*.py ~/
sudo apt install -y python3-venv wakeonlan
python3 -m venv ~/.venv
~/.venv/bin/pip install -r jarvis-pi/requirements.txt
mkdir -p ~/.config/jarvis ~/.config/systemd/user
```

### 2. Impostazioni da cambiare
Apri i file e modifica i valori nei blocchi `DA CONFIGURARE`:

| File | Valore | Dove lo trovi |
|---|---|---|
| `report.py` | `CITY`, `LATITUDE`, `LONGITUDE` | coordinate della tua città, per esempio da Google Maps |
| `report.py` | `BIG`, `INTERESTS`, le liste di fonti, `N` | squadre, temi e testate che preferisci |
| `jarvis.py` | `PC_MAC` | sul PC, `ip -br link`: il MAC della scheda Ethernet |
| `pc/jarvis-pc` | `WINDOWS_ENTRY` | sul PC, `efibootmgr`: il numero di "Windows Boot Manager" |

**Segreti, token e password non vanno mai nel codice.** Gli script di configurazione li chiedono a terminale e li salvano in `~/.config/jarvis/`, leggibili solo dal tuo utente. Il `.gitignore` esclude quei file dal repository.

### 3. LLM per i riassunti
```bash
curl -fsSL https://ollama.com/install.sh | sh
ollama pull gemma4:e2b
```

### 4. Google Calendar (facoltativo)
In Google Calendar apri Impostazioni → il tuo calendario → "Integra calendario" e copia l'**indirizzo segreto in formato iCal**. Se hai più calendari, metti un indirizzo per riga.
```bash
nano ~/.config/jarvis/calendar_url
chmod 600 ~/.config/jarvis/calendar_url
```

### 5. Gmail (facoltativo)
Serve la verifica in due passaggi e una [password per le app](https://myaccount.google.com/apppasswords).
```bash
~/.venv/bin/python ~/mail.py
```
La casella viene aperta in sola lettura: le email non vengono segnate come lette.

### 6. Telegram
Crea un bot con [@BotFather](https://t.me/BotFather) (`/newbot`), poi:
```bash
~/.venv/bin/python ~/tg.py            # collega te
~/.venv/bin/python ~/tg.py aggiungi   # facoltativo: un'altra persona
```
Le altre persone ricevono il report **senza** le sezioni private (impegni ed email).

### 7. Prova e programmazione
```bash
~/.venv/bin/python ~/report.py --llm          # prova, senza inviare
cp jarvis-pi/systemd/report.* ~/.config/systemd/user/
sudo loginctl enable-linger $USER
systemctl --user daemon-reload
systemctl --user enable --now report.timer
systemctl --user start report.service         # primo invio
```

## Chatbot e comandi del PC (facoltativo)

### Accensione del PC (Wake-on-LAN)
Serve il **cavo Ethernet**. Attiva "Wake on LAN" nel BIOS e sul PC:
```bash
sudo ethtool -s NOME_SCHEDA wol g
```

### Comandi via SSH, con permessi minimi
Sul **Raspberry**:
```bash
ssh-keygen -t ed25519 -f ~/.ssh/jarvis -N ""
cat >> ~/.ssh/config <<'CFG'
Host jarvis-pc
    HostName IP_DEL_PC
    User UTENTE_DEL_PC
    IdentityFile ~/.ssh/jarvis
    IdentitiesOnly yes
CFG
cat ~/.ssh/jarvis.pub
```
Sul **PC**:
```bash
sudo install -m 755 pc/jarvis-pc /usr/local/bin/jarvis-pc
sudo systemctl enable --now sshd
```
In `~/.ssh/authorized_keys` del PC, su una sola riga:
```
command="/usr/local/bin/jarvis-pc",restrict CHIAVE_PUBBLICA_DEL_RASPBERRY
```
Con `sudo visudo -f /etc/sudoers.d/jarvis`, permetti solo questi comandi:
```
UTENTE_DEL_PC ALL=(root) NOPASSWD: /usr/bin/systemctl poweroff, /usr/bin/systemctl reboot, /usr/bin/efibootmgr --bootnext NUMERO_WINDOWS
```

### Spotify (Premium)
Crea un'app su [developer.spotify.com](https://developer.spotify.com/dashboard) con redirect URI `http://127.0.0.1:8888/callback`, apri Spotify sul PC e lancia:
```bash
~/.venv/bin/pip install spotipy
~/.venv/bin/python ~/music.py            # collega l'account e il PC
~/.venv/bin/python ~/music.py aggiungi   # lo stesso PC quando è in Windows
```

### Avvio
```bash
~/.venv/bin/python ~/jarvis.py
```
Esempi: `turn on the pc`, `switch to windows`, `play Yellow by Coldplay`, `it's too loud`, `report`. Con `DRY_RUN = True` i comandi del PC vengono solo stampati.

### Facoltativo: il chatbot sull'AI HAT+ 2
Tutto funziona sulla CPU. Se hai l'AI HAT+ 2 puoi far girare il modello del chatbot sull'Hailo, così la CPU resta libera. Installa `hailo-ollama` dal pacchetto Hailo GenAI Model Zoo nella versione uguale ai tuoi driver, poi:
```bash
cp jarvis-pi/systemd/hailo-ollama.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now hailo-ollama
curl -s http://localhost:8000/api/pull -H 'Content-Type: application/json' -d '{"model": "qwen2.5-instruct:1.5b"}'
```
e in `jarvis.py` usa `LLM_URL = "http://localhost:8000/api/chat"` e `MODEL = "qwen2.5-instruct:1.5b"`. Sull'Hailo i modelli disponibili sono pochi e piccoli: per i riassunti in italiano Gemma sulla CPU si è rivelata molto migliore.

## Limiti noti

- I modelli piccoli sbagliano ancora: i testi segnati `[LLM]` vanno presi come indicazione, e per i dettagli conviene aprire il link.
- Gemma occupa circa 5 GB di RAM mentre lavora, poi Ollama la libera.

## Licenza
MIT
