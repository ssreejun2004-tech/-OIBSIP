#!/usr/bin/env python3
"""
Voice Assistant: Beginner + Advanced tiers in one file.

Run:
    python assistant.py                      # advanced tier, microphone
    python assistant.py --tier beginner      # beginner tier only
    python assistant.py --text               # type instead of speak (no mic needed)

See README.md for setup and the privacy notes.
"""
import argparse
import datetime as dt
import difflib
import json
import math
import os
import re
import smtplib
import subprocess
import sys
import threading
import webbrowser
from collections import Counter, deque
from email.message import EmailMessage
from pathlib import Path
from urllib.parse import quote_plus

# Optional imports: lets the intent logic be tested without audio libraries.
try:
    import requests
except ImportError:
    requests = None
try:
    import speech_recognition as sr
except ImportError:
    sr = None
try:
    import pyttsx3
except ImportError:
    pyttsx3 = None
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass

BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / "config.json"

DEFAULT_CONFIG = {
    "assistant_name": "Assistant",
    "greeting": "Hello! How can I help you today?",
    "language": "en-US",
    "speech_rate": 170,
    "default_city": "London",
    "units": "metric",
    "contacts": {},
    "knowledge_base": {},
    "custom_commands": [],
    "app_commands": {},
    "search_dirs": ["Desktop", "Documents", "Downloads", "Pictures", "Videos", "Music", "~"],
}


# ---- app control ----
APP_COMMANDS = {
    "chrome": "chrome", "google chrome": "chrome",
    "edge": "msedge", "microsoft edge": "msedge",
    "notepad": "notepad",
    "calculator": "calc", "calc": "calc",
    "paint": "mspaint",
    "file explorer": "explorer", "explorer": "explorer", "files": "explorer",
    "word": "winword", "excel": "excel", "powerpoint": "powerpnt",
    "settings": "ms-settings",
    "spotify": "spotify",
    "vs code": "code", "visual studio code": "code", "code": "code",
    "command prompt": "cmd", "cmd": "cmd",
    "powershell": "powershell",
    "terminal": "wt",
}
SEARCH_DIRS = [
    Path.home() / "Desktop",
    Path.home() / "Documents",
    Path.home() / "Downloads",
    Path.home() / "Pictures",
    Path.home() / "Videos",
    Path.home() / "Music",
    Path.home(),
]


def load_config():
    cfg = dict(DEFAULT_CONFIG)
    if CONFIG_PATH.exists():
        try:
            cfg.update(json.loads(CONFIG_PATH.read_text(encoding="utf-8")))
        except json.JSONDecodeError as e:
            print(f"[warn] config.json is invalid JSON ({e}); using defaults.")
    return cfg


def save_config(cfg):
    CONFIG_PATH.write_text(json.dumps(cfg, indent=2), encoding="utf-8")


# ---------------------------------------------------------------- speech out
_speak_lock = threading.Lock()
_speech_rate = 170


def speak(text):
    """Print and speak a response (pyttsx3). Thread-safe so reminders can use it."""
    print(f"Assistant: {text}")
    if pyttsx3 is None:
        return
    with _speak_lock:
        try:
            engine = pyttsx3.init()
            engine.setProperty("rate", _speech_rate)
            engine.say(text)
            engine.runAndWait()
            engine.stop()
        except Exception as e:  # TTS driver problems should never crash the loop
            print(f"[tts error] {e}")


# ------------------------------------------------------------ intent parsing
# Beginner tier: plain keyword matching.
KEYWORDS = {
    "greeting": ["hello", "hi", "hey"],
    "time": ["time"],
    "date": ["date", "day is it", "today"],
    "search": ["search", "google", "look up"],
    "help": ["help", "what can you do"],
    "exit": ["exit", "quit", "goodbye", "bye", "stop listening"],
}


def classify_keyword(text):
    for intent, words in KEYWORDS.items():
        if any(re.search(rf"\b{re.escape(w)}\b", text) for w in words):
            return intent
    return None


# Advanced tier: bag-of-words cosine similarity against example utterances,
# so free-form phrasing ("could you tell me how things look outside in Paris")
# still maps to an intent without exact keywords.
EXAMPLES = {
    "greeting": ["hello", "hi there", "hey assistant", "good morning", "good evening"],
    "time": ["what time is it", "tell me the time", "what is the current time", "do you know the time"],
    "date": ["what is today's date", "what day is it today", "tell me the date", "which day is it"],
    "search": ["search for python tutorials", "google something", "look up cheap flights",
               "find information about space on the web", "search the web for"],
    "weather": ["what's the weather like", "how is the weather in london", "is it going to rain",
                "tell me the temperature", "weather forecast", "how hot is it outside"],
    "email": ["send an email", "email john", "write an email to my boss", "compose a mail",
              "send a message to"],
    "reminder": ["remind me in ten minutes", "set a reminder for five minutes", "set a timer",
                 "wake me up in an hour", "remind me to call mom in 30 minutes", "remind me in 10 minutes"],
    "add_command": ["add a custom command", "teach you a new command", "create a new command",
                    "learn a new phrase"],
    "help": ["what can you do", "help me", "show commands", "list your features"],
    "exit": ["goodbye", "exit", "quit", "stop listening", "bye bye", "shut down"],
}
STOP = {"the", "a", "an", "is", "it", "of", "to", "me", "you", "for", "my", "s", "what", "how",
        "do", "does", "can", "could", "please", "in", "on", "at", "about", "i", "tell", "know"}
SYNONYMS = {"mail": "email", "emails": "email", "timer": "reminder", "remind": "reminder",
            "reminders": "reminder", "lookup": "search", "google": "search", "find": "search",
            "temperature": "weather", "rain": "weather", "forecast": "weather", "hot": "weather",
            "cold": "weather", "hi": "hello", "hey": "hello", "bye": "goodbye", "quit": "exit",
            "day": "date", "shut": "exit", "compose": "email", "write": "email"}


def tokens(text):
    out = []
    for w in re.findall(r"[a-z0-9]+", text.lower()):
        if w in STOP:
            continue
        if len(w) > 3 and w.endswith("s"):
            w = w[:-1]
        out.append(SYNONYMS.get(w, w))
    return out


def cosine(a, b):
    ca, cb = Counter(a), Counter(b)
    num = sum(ca[t] * cb[t] for t in ca)
    den = math.sqrt(sum(v * v for v in ca.values())) * math.sqrt(sum(v * v for v in cb.values()))
    return num / den if den else 0.0


def classify_nlu(text, threshold=0.4):
    if re.search(r"\bwhat (can|could|do) you do\b", text):  # every word is a stop word
        return "help"
    if re.search(r"\b(remind|reminder|timer|alarm)\b", text):  # strong cue; the rest is free-form
        return "reminder"
    toks = tokens(text)
    best, best_score = None, 0.0
    for intent, examples in EXAMPLES.items():
        score = max(cosine(toks, tokens(e)) for e in examples)
        if score > best_score:
            best, best_score = intent, score
    return best if best_score >= threshold else None


QUESTION_START = re.compile(r"^(who|what|where|when|why|how|which|is|are|was|were|did|does|do|can)\b")

NUM_WORDS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
             "seven": 7, "eight": 8, "nine": 9, "ten": 10, "fifteen": 15, "twenty": 20,
             "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60}


def parse_duration(text):
    """Return (seconds, match_start, match_end) or None."""
    m = re.search(r"half an? hour", text)
    if m:
        return 1800, m.start(), m.end()
    for m in re.finditer(r"(\d+(?:\.\d+)?|[a-z]+)\s*(second|sec|minute|min|hour|hr)s?\b", text):
        raw = m.group(1)
        n = float(raw) if raw.replace(".", "", 1).isdigit() else NUM_WORDS.get(raw)
        if n is None:
            continue
        unit = m.group(2)
        mult = 1 if unit.startswith("sec") else 60 if unit.startswith("min") else 3600
        return int(n * mult), m.start(), m.end()
    return None


def humanize(seconds):
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    parts = [f"{v} {n}{'s' if v != 1 else ''}" for v, n in ((h, "hour"), (m, "minute"), (s, "second")) if v]
    return " and ".join(parts) or "0 seconds"


def extract_search_topic(text):
    m = re.search(r"(?:search(?: the web| online)?(?: for)?|google|look up|lookup|"
                  r"find(?: information)?(?: about)?|browse(?: for)?)\s+(.+)", text)
    if not m:
        return None
    topic = re.sub(r"\s+(?:on|in) (?:google|the web|the internet|chrome)$", "", m.group(1)).strip()
    return topic or None


# ------------------------------------------------------------- web services
def get_weather(city, cfg):
    key = os.getenv("OPENWEATHER_API_KEY")
    if not key:
        return "I need an OpenWeatherMap API key. Please set OPENWEATHER_API_KEY."
    if requests is None:
        return "The requests library is not installed."
    try:
        r = requests.get("https://api.openweathermap.org/data/2.5/weather",
                         params={"q": city, "appid": key, "units": cfg["units"]}, timeout=8)
        if r.status_code == 404:
            return f"I couldn't find a place called {city}."
        if r.status_code == 401:
            return "The weather API key was rejected."
        r.raise_for_status()
        d = r.json()
        unit = "degrees Celsius" if cfg["units"] == "metric" else "degrees Fahrenheit"
        return (f"In {d['name']} it's {round(d['main']['temp'])} {unit} with "
                f"{d['weather'][0]['description']}. It feels like {round(d['main']['feels_like'])}, "
                f"and humidity is {d['main']['humidity']} percent.")
    except requests.RequestException:
        return "I couldn't reach the weather service right now."


def local_answer(question, cfg):
    kb = cfg.get("knowledge_base", {})
    if not kb:
        return None
    match = difflib.get_close_matches(question.strip(" ?").lower(), [k.lower() for k in kb], n=1, cutoff=0.6)
    if match:
        for k, v in kb.items():
            if k.lower() == match[0]:
                return v
    return None


def wiki_answer(question):
    if requests is None:
        return None
    topic = re.sub(r"^(who|what|where|when|why|how)\s+(is|are|was|were|did|does|do)\s+(the\s+|a\s+|an\s+)?",
                   "", question.strip(" ?")).strip()
    headers = {"User-Agent": "VoiceAssistantStudentProject/1.0"}
    try:
        s = requests.get("https://en.wikipedia.org/w/api.php",
                         params={"action": "query", "list": "search", "srsearch": topic,
                                 "srlimit": 1, "format": "json"}, headers=headers, timeout=8).json()
        hits = s.get("query", {}).get("search", [])
        if not hits:
            return None
        title = hits[0]["title"]
        r = requests.get(f"https://en.wikipedia.org/api/rest_v1/page/summary/{quote_plus(title)}",
                         headers=headers, timeout=8).json()
        extract = r.get("extract")
        if not extract:
            return None
        sentences = re.split(r"(?<=[.!?])\s+", extract)
        return " ".join(sentences[:2])
    except (requests.RequestException, ValueError):
        return None


def send_email(to_addr, subject, body):
    host = os.getenv("SMTP_HOST", "smtp.gmail.com")
    port = int(os.getenv("SMTP_PORT", "587"))
    user, pwd = os.getenv("EMAIL_ADDRESS"), os.getenv("EMAIL_PASSWORD")
    if not user or not pwd:
        raise RuntimeError("EMAIL_ADDRESS / EMAIL_PASSWORD are not set.")
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = user, to_addr, subject
    msg.set_content(body)
    with smtplib.SMTP(host, port, timeout=15) as server:
        server.starttls()
        server.login(user, pwd)
        server.send_message(msg)


# ------------------------------------------------------------- app / files
def launch(target):
    """Open an app command or file with the OS. Only used with config-defined apps or found files."""
    if sys.platform.startswith("win"):
        if target.endswith(":") or os.path.exists(target):
            os.startfile(target)  # URI schemes (ms-settings:) and files
        else:
            subprocess.Popen(["cmd", "/c", "start", "", target])
    elif sys.platform == "darwin":
        subprocess.Popen(["open", target])
    else:
        subprocess.Popen(["xdg-open", target])


def resolve_dirs(names):
    dirs = []
    for n in names:
        p = Path.home() if n == "~" else (Path(n) if os.path.isabs(n) else Path.home() / n)
        if p.is_dir():
            dirs.append((p, n == "~"))  # home itself is scanned top-level only
    return dirs


def find_files(query, dir_names, max_depth=3, limit=5):
    words = [w for w in re.findall(r"[a-z0-9]+", query.lower()) if w not in ("file", "folder", "document", "the", "my")]
    if not words:
        return []
    found = []
    for base, shallow in resolve_dirs(dir_names):
        base_depth = len(base.parts)
        for root, dirnames, files in os.walk(base):
            depth = len(Path(root).parts) - base_depth
            dirnames[:] = [] if (shallow or depth >= max_depth) else [d for d in dirnames if not d.startswith(".")]
            for name in files:
                low = name.lower()
                if all(w in low for w in words):
                    found.append(Path(root) / name)
                    if len(found) >= limit * 4:
                        break
        if len(found) >= limit * 4:
            break
    found.sort(key=lambda p: -difflib.SequenceMatcher(None, query.lower(), p.stem.lower()).ratio())
    return found[:limit]


# ------------------------------------------------------------ app / file control
def find_app(text):
    """Map a spoken app name to a key of APP_COMMANDS (allow-list only)."""
    name = re.sub(r"\b(the|app|application|program)\b", "", text).strip()
    if name in APP_COMMANDS:
        return name
    for key in sorted(APP_COMMANDS, key=len, reverse=True):
        if re.search(rf"\b{re.escape(key)}\b", name):
            return key
    match = difflib.get_close_matches(name, list(APP_COMMANDS), n=1, cutoff=0.8)
    return match[0] if match else None


def launch_app(key):
    target = APP_COMMANDS[key]
    if target.endswith(":"):            # URI such as ms-settings:
        os.startfile(target)
    else:                               # fixed allow-list value, no shell string built from speech
        subprocess.Popen(["cmd", "/c", "start", "", target])


def find_file(query, max_depth=3):
    """Breadth-first search of SEARCH_DIRS for a file/folder whose name contains every word."""
    words = [w for w in re.findall(r"[a-z0-9]+", query.lower()) if w]
    if not words:
        return None
    for base in SEARCH_DIRS:
        depth_limit = 1 if base == Path.home() else max_depth
        queue = deque([(base, 0)])
        while queue:
            folder, level = queue.popleft()
            try:
                entries = list(os.scandir(folder))
            except OSError:
                continue
            for e in entries:
                name = e.name.lower()
                if all(w in name for w in words):
                    return Path(e.path)
            if level < depth_limit:
                for e in entries:
                    if e.name.startswith(".") or e.name.lower() == "appdata":
                        continue
                    try:
                        if e.is_dir(follow_symlinks=False):
                            queue.append((Path(e.path), level + 1))
                    except OSError:
                        pass
    return None


# ---------------------------------------------------------------- assistant
class Assistant:
    def __init__(self, tier="advanced", text_mode=False):
        self.cfg = load_config()
        global _speech_rate
        _speech_rate = self.cfg["speech_rate"]
        self.tier = tier
        self.text_mode = text_mode
        self.running = True
        self.recognizer = sr.Recognizer() if (sr and not text_mode) else None

    # ---- input
    def listen(self, prompt=None, retries=3):
        """Capture one utterance. Asks the user to repeat if it isn't understood."""
        if prompt:
            speak(prompt)
        for _ in range(retries):
            if self.text_mode:
                text = input("You: ").strip().lower()
                if text:
                    return text
                continue
            try:
                with sr.Microphone() as source:
                    self.recognizer.adjust_for_ambient_noise(source, duration=0.5)
                    print("Listening...")
                    audio = self.recognizer.listen(source, timeout=6, phrase_time_limit=12)
                text = self.recognizer.recognize_google(audio, language=self.cfg["language"]).lower()
                print(f"You: {text}")
                return text
            except sr.WaitTimeoutError:
                speak("I didn't hear anything. Please say that again.")
            except sr.UnknownValueError:
                speak("Sorry, I didn't understand that. Could you repeat it?")
            except sr.RequestError:
                speak("I can't reach the speech service. Check your internet connection.")
                return None
            except OSError:
                speak("I couldn't access the microphone.")
                return None
        return None

    def confirm(self, prompt):
        answer = self.listen(prompt, retries=2)
        return bool(answer) and bool(re.search(r"\b(yes|yeah|yep|sure|confirm|send it|go ahead)\b", answer))

    # ---- handlers
    def handle_time(self):
        speak("It's " + dt.datetime.now().strftime("%I:%M %p").lstrip("0") + ".")

    def handle_date(self):
        speak("Today is " + dt.datetime.now().strftime("%A, %B %d, %Y") + ".")

    def handle_search(self, text):
        topic = extract_search_topic(text) or self.listen("What should I search for?")
        if not topic:
            return
        speak(f"Searching the web for {topic}.")
        webbrowser.open("https://www.google.com/search?q=" + quote_plus(topic))

    def handle_weather(self, text):
        m = re.search(r"\b(?:in|for|at)\s+([a-z .'-]+?)(?:\s+(?:today|tomorrow|now|right now))?$", text)
        city = m.group(1).strip() if m else self.cfg["default_city"]
        speak(get_weather(city, self.cfg))

    def handle_reminder(self, text):
        parsed = parse_duration(text)
        if not parsed:
            answer = self.listen("How long should I wait? For example, 10 minutes.")
            parsed = parse_duration(answer or "")
            if not parsed:
                speak("Sorry, I couldn't work out the duration.")
                return
            text = f"{text} {answer}"
            parsed = parse_duration(text)
        seconds, start, end = parsed
        m = re.search(r"\b(?:to|that|about)\s+(.+)", text[end:])
        if not m:
            m = re.search(r"remind me (?:to|that|about)\s+(.+?)\s*(?:in|after|for)?\s*$", text[:start])
        message = m.group(1).strip() if m else "your timer is up"
        timer = threading.Timer(seconds, self._fire_reminder, args=(message,))
        timer.daemon = True
        timer.start()
        speak(f"Okay, I'll remind you in {humanize(seconds)}.")

    @staticmethod
    def _fire_reminder(message):
        try:
            import winsound
            for _ in range(3):
                winsound.Beep(1000, 400)
        except ImportError:
            print("\a\a\a")
        speak(f"Reminder: {message}")

    def handle_email(self, text):
        contacts = {k.lower(): v for k, v in self.cfg.get("contacts", {}).items()}
        m = re.search(r"\bto\s+(\w+)", text) or re.search(r"\bemail\s+(?!to\b|an\b|a\b)(\w+)", text)
        name = m.group(1) if m else None
        if name is None or not difflib.get_close_matches(name, contacts, n=1, cutoff=0.7):
            spoken = self.listen("Who should I send it to? Say a contact name.")
            name = spoken.strip() if spoken else None
        if not name:
            return
        match = difflib.get_close_matches(name, contacts, n=1, cutoff=0.7)
        if match:
            to_addr = contacts[match[0]]
        else:
            guess = re.sub(r"\s+", "", name.replace(" at ", "@").replace(" dot ", "."))
            if "@" not in guess:
                speak(f"I don't have a contact called {name}. Add them to config.json.")
                return
            to_addr = guess
        subject = self.listen("What is the subject?")
        body = self.listen("What should the message say?") if subject else None
        if not (subject and body):
            speak("Email cancelled.")
            return
        if not self.confirm(f"Send an email to {to_addr} with subject {subject}? Say yes to confirm."):
            speak("Okay, I won't send it.")
            return
        try:
            send_email(to_addr, subject.capitalize(), body.capitalize())
            speak("Email sent.")
        except Exception as e:
            print(f"[email error] {e}")
            speak("Sorry, I couldn't send the email. Check your email settings.")

    def handle_add_command(self):
        phrase = self.listen("What phrase should trigger the new command?")
        reply = self.listen("What should I say in response?") if phrase else None
        if phrase and reply:
            self.cfg["custom_commands"].append({"phrase": phrase, "action": "say", "value": reply})
            save_config(self.cfg)
            speak(f"Done. When you say {phrase}, I'll say: {reply}")
        else:
            speak("Okay, cancelled.")

    def handle_question(self, text):
        answer = local_answer(text, self.cfg) or wiki_answer(text)
        speak(answer or "Sorry, I don't know the answer to that.")

    def handle_open(self, target):
        apps = {k.lower(): v for k, v in self.cfg.get("app_commands", {}).items()}
        target = target.strip().rstrip(".")
        match = difflib.get_close_matches(target, apps, n=1, cutoff=0.8)
        if match:
            speak(f"Opening {match[0]}.")
            try:
                launch(apps[match[0]])
            except OSError:
                speak(f"Sorry, I couldn't open {match[0]} on this computer.")
            return True
        if not re.match(r"(file|folder|document)\b", target) and len(target.split()) > 4:
            return False
        results = find_files(target, self.cfg.get("search_dirs", []))
        if not results:
            speak(f"I couldn't find an app or file called {target}.")
            return True
        speak(f"Opening {results[0].name}." + (f" I found {len(results) - 1} other matches too." if len(results) > 1 else ""))
        try:
            launch(str(results[0]))
        except OSError:
            speak("Sorry, I couldn't open that file.")
        return True

    def handle_open(self, text):
        """'open chrome' / 'open file budget'. Returns False if it isn't an open request."""
        m = re.match(r"(open|launch|start|run)\s+(.+)", text)
        if not m:
            return False
        verb, target = m.group(1), m.group(2).strip()
        app = find_app(target)
        if app is None and verb in ("start", "run"):
            return False                      # e.g. "start a timer" goes to the normal intents
        if sys.platform != "win32":
            speak("Opening apps and files is only supported on Windows.")
            return True
        if app:
            speak(f"Opening {app}.")
            launch_app(app)
            return True
        query = re.sub(r"\b(file|folder|document|the|my|named|called)\b", "", target).strip()
        path = find_file(query)
        if path:
            speak(f"Opening {path.name}.")
            os.startfile(str(path))
        else:
            speak(f"I couldn't find anything called {query}.")
        return True

    def handle_help(self):
        base = "I can greet you, tell the time and date, and search the web."
        adv = (" I can also check the weather, send emails, set reminders, answer questions, "
               "open apps and files, learn custom commands, and open apps or files on Windows.")
        speak(base + (adv if self.tier == "advanced" else ""))

    def try_custom_command(self, text):
        for cmd in self.cfg.get("custom_commands", []):
            phrase = cmd["phrase"].lower()
            if phrase in text or difflib.SequenceMatcher(None, phrase, text).ratio() > 0.85:
                if cmd["action"] == "url":
                    speak(cmd.get("response", "Opening that for you."))
                    webbrowser.open(cmd["value"])
                else:
                    speak(cmd["value"])
                return True
        return False

    # ---- dispatch
    def process(self, text):
        if self.tier == "advanced" and self.try_custom_command(text):
            return
        if self.tier == "advanced" and self.handle_open(text):
            return
        m = re.match(r"^(?:please\s+)?(?:open|launch|start)\s+(.+)$", text)
        if self.tier == "advanced" and m and self.handle_open(m.group(1)):
            return
        intent = classify_keyword(text) if self.tier == "beginner" else classify_nlu(text)
        if intent is None and self.tier == "advanced" and QUESTION_START.match(text):
            return self.handle_question(text)
        if intent == "greeting":
            speak(self.cfg["greeting"])
        elif intent == "time":
            self.handle_time()
        elif intent == "date":
            self.handle_date()
        elif intent == "search":
            self.handle_search(text)
        elif intent == "help":
            self.handle_help()
        elif intent == "exit":
            speak("Goodbye!")
            self.running = False
        elif self.tier == "advanced" and intent == "weather":
            self.handle_weather(text)
        elif self.tier == "advanced" and intent == "reminder":
            self.handle_reminder(text)
        elif self.tier == "advanced" and intent == "email":
            self.handle_email(text)
        elif self.tier == "advanced" and intent == "add_command":
            self.handle_add_command()
        else:
            speak("Sorry, I'm not sure how to help with that. Say help to hear what I can do.")

    def run(self):
        speak(f"{self.cfg['assistant_name']} ready in {self.tier} mode. Say hello to begin.")
        while self.running:
            text = self.listen()
            if text:
                self.process(text)


def main():
    parser = argparse.ArgumentParser(description="Python voice assistant")
    parser.add_argument("--tier", choices=["beginner", "advanced"], default="advanced")
    parser.add_argument("--text", action="store_true", help="type commands instead of using the microphone")
    args = parser.parse_args()
    if not args.text and sr is None:
        raise SystemExit("SpeechRecognition is not installed. Run: pip install -r requirements.txt")
    if pyttsx3 is None:
        print("[warn] pyttsx3 not installed; responses will be printed only.")
    try:
        Assistant(args.tier, args.text).run()
    except KeyboardInterrupt:
        print("\nBye!")


if __name__ == "__main__":
    main()
