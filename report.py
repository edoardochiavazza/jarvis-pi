#!/usr/bin/env python3
"""Report del giorno: impegni, meteo, politica, AI, computer vision."""
import calendar, html, json, re, sys, time, unicodedata, urllib.request, warnings
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

warnings.filterwarnings("ignore")     # avvisi innocui delle librerie
import feedparser, icalendar, recurring_ical_events, trafilatura

# ---- DA CONFIGURARE ------------------------------------------------------------
CITY = "Roma"                       # città del meteo (solo per il titolo)
LATITUDE, LONGITUDE = 41.90, 12.50  # coordinate della tua città (es. da Google Maps)
TZ = ZoneInfo("Europe/Rome")        # fuso orario
# Altre impostazioni: fonti (ITALY, WORLD, AI_NEWS...), squadre (BIG), interessi
# (INTERESTS), modello (MODEL) e numero di notizie (N) più sotto in questo file.
# ----------------------------------------------------------------------------------
CALENDAR_FILE = Path.home() / ".config/jarvis/calendar_url"   # un indirizzo per riga
OUTPUT = Path.home() / "report.md"
HISTORY = Path.home() / ".config/jarvis/history.json"         # notizie già inviate
N = 10                              # notizie per sezione
SENTENCES = 4                      # frasi dei riassunti dell'LLM

WEATHER = (f"https://api.open-meteo.com/v1/forecast?latitude={LATITUDE}&longitude={LONGITUDE}"
           "&daily=weather_code,temperature_2m_max,temperature_2m_min,"
           "precipitation_probability_max,snowfall_sum"
           "&hourly=weather_code,precipitation,snowfall,wind_gusts_10m&timezone=Europe%2FRome&forecast_days=1")
# In ogni gruppo le fonti sono in ordine di preferenza: a parità vince la prima.
ITALY = {"ANSA": "https://www.ansa.it/sito/notizie/politica/politica_rss.xml",
         "Sky TG24": "https://tg24.sky.it/rss/tg24_politica.xml",
         "AGI": "https://www.agi.it/politica/rss",
         "Adnkronos": "https://www.adnkronos.com/RSS_Politica.xml"}
WORLD = {"ANSA Mondo": "https://www.ansa.it/sito/notizie/mondo/mondo_rss.xml",
         "NPR": "https://feeds.npr.org/1004/rss.xml",
         "Euronews": "https://www.euronews.com/rss?level=theme&name=news",
         "Al Jazeera": "https://www.aljazeera.com/xml/rss/all.xml"}
FEED_ONLY = {"NPR"}                # per queste usa solo la descrizione del feed
OFF_TOPIC = re.compile(r"\b(serie tv|film|movies?|album|concert[oi]?|cinema|attric[ei]|attor[ei]|"
                       r"actors?|actress|celebrity|calcio|football|soccer|olimpiadi|olympics|"
                       r"favorite|recipes?|news bulletin)\b", re.I)
AI_NEWS = {"TechCrunch": "https://techcrunch.com/category/artificial-intelligence/feed/",
           "MIT Technology Review":
               "https://www.technologyreview.com/topic/artificial-intelligence/feed"}
SERIE_A = {"ANSA": "https://www.ansa.it/sito/notizie/sport/calcio/calcio_rss.xml",
           "Sky Sport": "https://sport.sky.it/rss/sport_calcio_serie-a.xml",
           "Corriere dello Sport": "https://www.corrieredellosport.it/rss/calcio/serie-a",
           "Tuttosport": "https://www.tuttosport.com/rss/calcio/serie-a"}
BIG = re.compile(r"\b(juve|juventus|inter|milan|napoli|roma)\b", re.I)   # le squadre che segui
OTHER_SPORT = {"ANSA": "https://www.ansa.it/sito/notizie/sport/sport_rss.xml"}
NOT_FOOTBALL = re.compile(r"/sport/(?!calcio/)[a-z]\w*/")      # tennis, basket, f1...
PAPERS = "https://huggingface.co/api/daily_papers?limit=100"
# Prima gli articoli su questi temi, poi gli altri. Tutti ordinati per voti.
INTERESTS = re.compile(r"\b(track\w*|sim-?to-?real|sim2real|real-world|domain (adaptation|gap)|"
                       r"synthetic data|drones?|uavs?|edge|on-device|embedded|efficient|"
                       r"lightweight|quantiz\w*|robot\w*|jetson|raspberry|yolo\w*|opencv|cameras?)\b", re.I)
SKIP = re.compile(r"text-to-video|image-to-video|\bvideo\b.*\b(generat|synthes|diffusion)|"
                  r"\b(generat|synthes|diffusion)\w*\b.*\bvideo\b", re.I)   # generazione video
BLOGS = {"Karpathy": "https://karpathy.bearblog.dev/feed/",
         "Karpathy (vecchio blog)": "https://karpathy.github.io/feed.xml",
         "Sebastian Raschka": "https://magazine.sebastianraschka.com/feed",
         "Lilian Weng": "https://lilianweng.github.io/index.xml",
         "Eugene Yan": "https://eugeneyan.com/rss/",
         "Chip Huyen": "https://huyenchip.com/feed.xml",
         "Pete Warden": "https://petewarden.com/feed/"}
GUIDES = {"LearnOpenCV": "https://learnopencv.com/feed/",                # tutorial di visione
          "Hugging Face": "https://huggingface.co/blog/feed.xml",
          "Roboflow": "https://roboflow.com/blog/rss"}
VISION = re.compile(r"\b(vision|visual|images?|videos?|segmentation|detect\w*|track\w*|"
                    r"3d|depth|pose|camera|gaussian splatting|vlms?)\b", re.I)
LLM_URL = "http://localhost:11434/api/chat"     # Ollama sulla CPU (Hailo libero)
MODEL = "gemma4:e2b"
LANGUAGE = "Italian"
USE_LLM = "--llm" in sys.argv      # se il modello non risponde, resta il testo originale
PRIVATE = {"Impegni di oggi", "Email nuove"}    # sezioni che ricevi solo tu
QUIET = {"Dai blog", "Guide pratiche"}             # sezioni nascoste quando non hanno novità
DAYS = "lunedì martedì mercoledì giovedì venerdì sabato domenica".split()

def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "jarvis-report/1.0"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return r.read()

def clean(text, words=40):
    """Toglie i tag HTML e accorcia."""
    parts = html.unescape(re.sub(r"<[^>]+>", " ", text or "")).split()
    return " ".join(parts[:words]) + ("..." if len(parts) > words else "")

UNITS = set("second minute hour day week month year percent million billion trillion".split())

def words(text):
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.findall(r"[a-z]+|\d+(?:[.,]\d+)*", plain)

ENGLISH = dict(zip("""lunedi martedi mercoledi giovedi venerdi sabato domenica italia italiano italiana
    coppa campionato gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre
    novembre dicembre allenatore juve roma napoli milano spagna francia germania inghilterra
    stati uniti regno unito cina russia ucraina europa europeo europea giappone corea india
    israele iran canada brasile messico svizzera olanda belgio polonia grecia turchia""".split(),
    """monday tuesday wednesday thursday friday saturday sunday italy italian italian
    cup championship january february march april may june july august september october
    november december coach juventus rome naples milan spain france germany england
    states united kingdom united china russia ukraine europe european european japan korea india
    israel iran canada brazil mexico switzerland netherlands belgium poland greece turkey""".split()))
ITALIAN_UNITS = dict(zip("""secondo secondi minuto minuti ora ore giorno giorni settimana settimane
    mese mesi anno anni milione milioni miliardo miliardi percento""".split(),
    """second second minute minute hour hour day day week week month month year year
    million million billion billion percent""".split()))

def unit(word):
    word = ITALIAN_UNITS.get(word, word)
    return word[:-1] if word.endswith("s") else word

CHATTER = re.compile(r"\b(note|let me know|i have|i've|i did|as requested|"
                     r"(this|the) summary|here is|here's|sentences?|your request|"
                     r"nota|ecco|riassunto|fammi sapere|frasi|come richiesto)\b", re.I)

def checked(answer, source, n=None):
    """Tiene solo le prime frasi i cui numeri e nomi propri compaiono anche nella fonte."""
    src = words(source)
    known = set(src) | {ENGLISH[x] for x in src if x in ENGLISH}
    known |= {"italian", "italy"} if any(x.startswith("italia") for x in src) else set()
    pairs = {(a, unit(b)) for a, b in zip(src, src[1:])}
    good = []
    # toglie l'introduzione del modello, tipo "Here is a summary in 4 sentences:"
    answer = re.sub(r"^[^.!?]*?\b(summary|summarize|sentences?|riassunto|frasi)\b[^.!?]*?:\s*", "", answer.strip(), flags=re.I)
    for sentence in re.split(r"(?<=[.!?])\s+(?=[A-Z\"“])", answer.strip()):
        w = words(sentence)
        numbers = all(x in known for x in w if x[0].isdigit())
        units = all((a, unit(b)) in pairs for a, b in zip(w, w[1:])
                    if a[0].isdigit() and unit(b) in UNITS)
        names = all(x in known or x.rstrip("s") in known or ENGLISH.get(x) in known
                    for token in sentence.split()[1:] if re.search(r"[A-Z]", token)
                    for x in words(token) if len(x) > 1)
        if CHATTER.search(sentence) or sentence.startswith(("(", "-")):
            break                     # da qui in poi il modello parla di sé
        if numbers and units and names and sentence[-1] in ".!?\"”" \
                and not re.search(r":\s*\d\.$", sentence):
            good.append(sentence)
        if len(good) == (n or SENTENCES):
            break
    return " ".join(good)

MARKERS = {
    "Italian": "il lo gli della delle nella per che non sono è ha hanno anche questo questa ai alla",
    "Spanish": "el los las del para que está están ahora como esta este una muy también y según",
    "English": "the and is are of to with for this that has have will its their from",
}

def language(text):
    """La lingua più probabile del testo, contando le parole più comuni."""
    words = re.findall(r"[a-zàèéìòóù]+", text.lower())
    score = {name: sum(w in m.split() for w in words) for name, m in MARKERS.items()}
    score["Spanish"] += 2 * sum(w.endswith(("ción", "ciones")) or "ñ" in w for w in words)
    score["Italian"] += 2 * sum(w.endswith(("zione", "zioni")) for w in words)
    score["English"] += 2 * sum(w.endswith("tion") or w.endswith("tions") for w in words)
    return max(score, key=score.get) if max(score.values()) >= 2 else None

def ask_llm(task, text, sentences=None):
    """Risposta del modello, oppure None. Il modello vede solo il testo della fonte."""
    global USE_LLM
    if not USE_LLM or not text:
        return None
    rule = (f"Write {sentences or SENTENCES} short sentences in {LANGUAGE}. Use only facts in the text. "
            "Reply with the summary only, as plain sentences, without lists or numbers.")
    if LANGUAGE == "Italian":
        rule += " Scrivi SOLO in italiano, anche se il testo è in inglese."
    for attempt in range(2):           # se sbaglia lingua, riprova una volta
        body = {"model": MODEL, "stream": False, "think": False,
                "options": {"num_predict": 400, "temperature": 0.2 if attempt else 0.5},
                "messages": [{"role": "system", "content": f"{task} {rule}"},
                             {"role": "user", "content": f"{text}\n\n{rule}"}]}
        req = urllib.request.Request(LLM_URL, json.dumps(body).encode(),
                                     {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=300) as r:
                raw = clean(json.load(r)["message"]["content"], 400)
        except (OSError, ValueError, KeyError, TypeError):
            USE_LLM = False            # non insistere con gli altri articoli
            return None
        # toglie i numeri di elenco rimasti ("... Flash 5. 2. Mistral Nano ... 4.")
        raw = re.sub(r"(^|\s)\d{1,2}\.(?=\s+[A-ZÀ-Ú]|\s*$)", " ", raw).strip()
        if language(raw) in (LANGUAGE, None):
            answer = checked(raw, text, sentences)
            return f"[LLM] {answer}" if answer else None
    return None                        # lingua sbagliata due volte: testo originale

VIDEO_PAGE = re.compile(r"/video/|/videos?/|/watch")
LISTING = re.compile(r"\b\d{1,2} (gen|feb|mar|apr|mag|giu|lug|ago|set|ott|nov|dic|jan|may|jun|jul|aug|"
                     r"sep|oct|dec)\w* (\d{4} )?- \d{1,2}:\d\d")

def article(url, title=""):
    """Testo della pagina senza righe ripetute, oppure "" se non si riesce a leggerla
    o se è una pagina video o un elenco di altri articoli."""
    if VIDEO_PAGE.search(url):
        return ""
    try:
        text = trafilatura.extract(fetch(url), include_comments=False) or ""
    except Exception:
        return ""
    seen, lines = {tidy(title)}, []
    for line in text.splitlines():
        line = line.strip("-# ")
        if line and tidy(line) not in seen:
            seen.add(tidy(line))
            lines.append(line)
    text = "\n".join(lines)
    if len(LISTING.findall(text)) >= 3 or re.search(r"prossimi video|altri video|leggi anche", text, re.I):
        return ""                  # elenco di link, non un articolo
    return text

def tidy(title):
    return " ".join(title.replace("++", " ").split())

def lead(text, words=80):
    """Inizio dell'articolo, tagliato se possibile alla fine di una frase."""
    short = clean(text, words)
    if short.endswith("..."):
        ends = [m.end() for m in re.finditer(r"[.!?][\"'”»]?(?= )", short)]
        if ends and ends[-1] > len(short) / 3:
            return short[:ends[-1]]
    return short

def item(title, body, link):
    return "\n  ".join(x for x in (tidy(title), body, link) if x)

def events(today):
    if not CALENDAR_FILE.exists():
        return ["Calendario non configurato."]
    found = []
    for url in CALENDAR_FILE.read_text().split():
        cal = icalendar.Calendar.from_ical(fetch(url))
        for e in recurring_ical_events.of(cal).at(today):
            if str(e.get("STATUS", "")).upper() == "CANCELLED":
                continue
            start, title = e["DTSTART"].dt, str(e.get("SUMMARY", "(senza titolo)"))
            if isinstance(start, datetime):
                start = start.astimezone(TZ) if start.tzinfo else start
                hour = start.strftime("%H:%M") if start.date() == today else "in corso"
            else:
                hour = "tutto il giorno"
            place = f" ({e['LOCATION']})" if e.get("LOCATION") else ""
            found.append((hour if hour[0].isdigit() else "", f"{hour}  {' '.join((title + place).split())}"))
    return [text for _, text in sorted(found)] or ["Nessun impegno."]

def sky(code):
    for limit, name in [(0, "sereno"), (2, "poco nuvoloso"), (3, "coperto"), (48, "nebbia"),
                        (57, "pioviggine"), (67, "pioggia"), (77, "neve"), (82, "rovesci"),
                        (86, "rovesci di neve"), (99, "temporale")]:
        if code <= limit:
            return name
    return "?"

GUSTS = 40                         # km/h: raffiche da segnalare

def windows(hours):
    """Ore consecutive -> fasce (inizio, fine). Un buco di un'ora non spezza la fascia."""
    spans = []
    for h in hours:
        if spans and h - spans[-1][1] <= 2:
            spans[-1][1] = h
        else:
            spans.append([h, h])
    return spans

def when(spans):
    def hour(h): return f"{h % 24}:00"          # mezzanotte = 0:00
    return ", ".join(f"dalle {hour(a)} alle {hour(b + 1)}" if b > a else f"verso le {hour(a)}"
                     for a, b in spans)

def weather(today):
    data = json.loads(fetch(WEATHER))
    d = {k: v[0] for k, v in data["daily"].items()}
    lines = [f"{sky(d['weather_code']).capitalize()}, da {d['temperature_2m_min']:.0f} a "
             f"{d['temperature_2m_max']:.0f} °C, precipitazioni {d['precipitation_probability_max']}%"]
    h = data.get("hourly", {})
    hours = [int(t[11:13]) for t in h.get("time", [])]
    snow, rain, storm, wind = [], [], [], []
    for i, hour in enumerate(hours):
        code, mm, cm = h["weather_code"][i] or 0, h["precipitation"][i] or 0, h["snowfall"][i] or 0
        if cm >= 0.1 or 71 <= code <= 77 or code in (85, 86):
            snow.append(i)
        elif code >= 95:
            storm.append(i)
        elif mm >= 0.2:
            rain.append(i)
        if (h["wind_gusts_10m"][i] or 0) >= GUSTS:
            wind.append(i)
    def total(key, idx):
        return sum(h[key][i] or 0 for i in idx)
    if snow:
        lines.append(f"❄️ Neve {when(windows([hours[i] for i in snow]))} "
                     f"(circa {max(1, round(total('snowfall', snow)))} cm)")
    if storm:
        lines.append(f"⛈️ Temporali {when(windows([hours[i] for i in storm]))}")
    if rain:
        lines.append(f"🌧️ Pioggia {when(windows([hours[i] for i in rain]))} "
                     f"(circa {max(1, round(total('precipitation', rain)))} mm)")
    if wind:
        top = max(h["wind_gusts_10m"][i] for i in wind)
        lines.append(f"💨 Vento forte {when(windows([hours[i] for i in wind]))} "
                     f"(raffiche fino a {top:.0f} km/h)")
    return lines

MONTHS = "gen feb mar apr mag giu lug ago set ott nov dic".split()

def timestamp(e):
    """Data dell'articolo in secondi, anche se scritta in italiano (gio, 17 dic 2026 19:35:00 GMT)."""
    if e.get("published_parsed"):
        return calendar.timegm(e.published_parsed)
    m = re.search(r"(\d{1,2}) (\w{3})\w* (\d{4}) (\d\d):(\d\d)", e.get("published", ""))
    if m and m[2].lower() in MONTHS:
        return calendar.timegm((int(m[3]), MONTHS.index(m[2].lower()) + 1, int(m[1]),
                                int(m[4]), int(m[5]), 0))
    return None

class History:
    """Ricorda le notizie inviate nei giorni scorsi. Quelle di oggi non contano,
    così rifare il report nello stesso giorno dà lo stesso risultato."""
    def __init__(self, today):
        try:
            data = json.loads(HISTORY.read_text())
            self.reports, self.items = data["reports"], data["items"]
        except (OSError, ValueError, KeyError):
            self.reports, self.items = {}, []
        self.today, self.used = today.isoformat(), []
        self.old = [i for i in self.items if i["date"] < self.today]
        self.links = {i["link"] for i in self.old}
        before = [t for d, t in self.reports.items() if d < self.today]
        # solo notizie uscite dopo l'ultimo report (36 ore la prima volta, massimo 72)
        self.since = max(max(before), time.time() - 72 * 3600) if before else time.time() - 36 * 3600

    def is_new(self, link, title):
        w = keywords(title)
        return link not in self.links and not any(
            link == i["link"] or same_title(w, set(i["words"])) for i in self.old + self.used)

    def use(self, link, title):
        self.used.append({"date": self.today, "link": link, "words": sorted(keywords(title))})

    def save(self):
        limit = (date.fromisoformat(self.today) - timedelta(days=30)).isoformat()
        self.reports[self.today] = time.time()
        data = {"reports": {d: t for d, t in self.reports.items() if d >= limit},
                "items": [i for i in self.old if i["date"] >= limit] + self.used}
        HISTORY.parent.mkdir(parents=True, exist_ok=True)
        temp = HISTORY.with_suffix(".tmp")
        temp.write_text(json.dumps(data))
        temp.replace(HISTORY)

def same_title(a, b):
    """Quasi lo stesso titolo. Un vero aggiornamento della notizia invece passa."""
    return len(a & b) >= 3 and len(a & b) / len(a | b) >= 0.6

def recent(url):
    limit, entries = history.since, []
    for e in feedparser.parse(fetch(url)).entries:
        when = timestamp(e)
        e.title = clean(e.get("title"), 60)
        if e.title and e.get("link") and (when is None or when >= limit) \
                and history.is_new(e.link, e.title):
            entries.append(e)
    return entries

STOP = {k[:6] for k in """della delle degli dello dalla dalle nella nelle alla alle agli sulla sulle
    dopo prima contro anche ancora sono stato stata cosa come quando perche senza verso oggi
    domani anni with from that this they their after before over into about what will have says said
    more than amid against first news world year years video live latest morning evening
    serie partita calcio giornata diretta probabili formazioni video""".split()}

def keywords(title):
    """Parole importanti, accorciate a 6 lettere: 'Philippines' e 'Philippine' coincidono."""
    plain = unicodedata.normalize("NFKD", title).encode("ascii", "ignore").decode().lower()
    plain = plain.replace("juventus", "juve")
    return {w[:6] for w in re.findall(r"[a-z0-9]{4,}", plain) if not w.isdigit()} - STOP

def rank(feeds, mix=False):
    """Mette prima le notizie riportate da più fonti (almeno 2 parole importanti in comune).
    A parità vince la fonte più in alto nella lista; con mix=True le fonti si alternano."""
    left = [{"entry": e, "source": name, "words": keywords(e.title),
             "key": (pos, order) if mix else (order, pos)}
            for order, (name, entries) in enumerate(feeds) for pos, e in enumerate(entries)]
    names, stories = [name for name, _ in feeds], []
    def same(a):
        return [b for b in left if a is b or len(a["words"] & b["words"]) >= 2]
    while left:
        # l'articolo più rappresentativo: quello che somiglia a quelli di più testate
        best = min(left, key=lambda a: (-len({b["source"] for b in same(a)}),
                                         bool(VIDEO_PAGE.search(getattr(a["entry"], "link", ""))), a["key"]))
        group = same(best)
        found = {b["source"] for b in group}
        stories.append({"entry": best["entry"], "source": best["source"],
                        "sources": [n for n in names if n in found]})
        left = [a for a in left if a not in group]
    return stories

def news(sources, n=N, summarize=False, only_serious=False, mix=False, keep=None):
    feeds, notes = [], []
    for name, url in sources.items():
        try:
            feeds.append((name, [e for e in recent(url)
                                 if not (only_serious and OFF_TOPIC.search(e.title))
                                 and (keep is None or keep(e))]))
        except Exception as e:
            notes.append(f"{name} non disponibile ({type(e).__name__})")
    result = []
    for story in rank(feeds, mix):
        if len(result) == n:
            break
        if not history.is_new(story["entry"].link, story["entry"].title):
            continue                  # già uscita in un'altra sezione di oggi
        history.use(story["entry"].link, story["entry"].title)
        e, names = story["entry"], ", ".join(story["sources"])
        body = clean(e.get("summary"))
        full = "" if story["source"] in FEED_ONLY else article(e.link, e.title)
        if summarize:
            text = full if len(full) > len(body) else body
            body = ask_llm("Summarize this news article.",
                           f"{e.title}\n\n{clean(text, 600)}") or body
            body = body or lead(full)  # senza LLM né descrizione: inizio dell'articolo
        elif len(full) > len(body):
            body = lead(full)          # inizio dell'articolo, parole originali
        result.append(item(f"{e.title} ({names})", body, e.link))
    return (result or ["Nessuna novità."]) + notes

def papers(today, days=4):
    limit, out = datetime.now(timezone.utc) - timedelta(days=days), []
    for p in json.loads(fetch(PAPERS)):
        when = datetime.fromisoformat(p["publishedAt"].replace("Z", "+00:00"))
        link = f"https://arxiv.org/abs/{p['paper']['id']}"
        title = " ".join(p["title"].split())
        if when >= limit and VISION.search(title) and not SKIP.search(title) \
                and history.is_new(link, title):
            out.append((bool(INTERESTS.search(title)), p["paper"].get("upvotes", 0), title, link,
                        p["paper"].get("summary") or p.get("summary", "")))
    out.sort(reverse=True)
    for _, _, title, link, _ in out[:N]:
        history.use(link, title)
    return [item(f"{'★ ' if star else ''}{t} ({v} voti)", lead(a, 70), link)
            for star, v, t, link, a in out[:N]] or ["Nessuna novità."]

def emails():
    """Le email arrivate dopo l'ultimo report, con un riassunto di 2 frasi."""
    import mail
    if not mail.CONFIG.exists():
        return ["Gmail non collegato: lancia mail.py"]
    found, total = mail.new_emails(history.since)
    out = []
    for m in found:
        body = ask_llm("Summarize this email for its recipient.",
                       f"Da: {m['from']}\nOggetto: {m['subject']}\n\n{clean(m['text'], 500)}",
                       sentences=2) or lead(m["text"], 40)
        out.append(item(f"{m['from']}: {m['subject']}", body, m["link"]))
    if total > len(found):
        out.append(f"... e altre {total - len(found)} email")
    return out or ["Nessuna email nuova."]

def build(today):
    global history
    history = History(today)
    sections = [("Impegni di oggi", lambda: events(today)),
                ("Email nuove", emails),
                (f"Meteo a {CITY}", lambda: weather(today)),
                ("Politica italiana", lambda: news(ITALY)),
                ("Politica internazionale", lambda: news(WORLD, n=N, only_serious=True)),
                ("AI", lambda: news(AI_NEWS, summarize=True, mix=True)),
                ("Computer vision (Hugging Face Papers)", lambda: papers(today)),
                ("Dai blog", lambda: news(BLOGS, n=3, summarize=True,
                                           keep=lambda e: not SKIP.search(e.title))),
                ("Guide pratiche", lambda: news(GUIDES, n=3, summarize=True, mix=True,
                    keep=lambda e: (INTERESTS.search(e.title) or VISION.search(e.title))
                                   and not SKIP.search(e.title))),
                ("Serie A: le big", lambda: news(SERIE_A, n=4, summarize=True,
                                                 keep=lambda e: BIG.search(e.title))),
                ("Altri sport", lambda: news(OTHER_SPORT, n=3, summarize=True,
                                             keep=lambda e: NOT_FOOTBALL.search(e.link)))]
    lines = [f"# Report di {DAYS[today.weekday()]} {today:%d/%m/%Y}"]
    for title, get in sections:
        try:
            items = get()
        except Exception as e:      # una fonte rotta non deve bloccare le altre
            items = [f"Non disponibile ({type(e).__name__})"]
        if title in QUIET and all(i == "Nessuna novità." or "disponibil" in i for i in items):
            continue                 # sezione che compare solo quando c'è qualcosa
        lines += ["", f"## {title}"] + [f"- {i}" for i in items]
    return "\n".join(lines + ["", "Dati meteo: Open-Meteo.com (CC BY 4.0)"]) + "\n"

def without_private(text):
    """Il report senza i tuoi impegni."""
    keep, out = True, []
    for line in text.splitlines():
        if line.startswith("## "):
            keep = line[3:] not in PRIVATE
        if keep:
            out.append(line)
    return "\n".join(out) + "\n"

if __name__ == "__main__":
    today = datetime.now(TZ).date()
    text = OUTPUT.read_text() if "--cached" in sys.argv and OUTPUT.exists() else ""
    built = f"{today:%d/%m/%Y}" not in text.partition("\n")[0]
    if built:
        text = build(today)
        OUTPUT.write_text(text)
    print(text)
    if "--telegram" in sys.argv:
        import tg
        tg.send_report(text, without_private(text))
        if built:
            history.save()        # solo dopo un invio riuscito: le prove non contano
