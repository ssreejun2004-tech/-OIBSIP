# Python Voice Assistant

A voice assistant with two tiers. Beginner uses keyword matching; Advanced adds intent parsing, email, reminders, weather, Q&A and custom commands.

## Setup
```bash
pip install -r requirements.txt   # PyAudio: Windows `pip install pyaudio`; macOS `brew install portaudio` first; Linux `sudo apt install portaudio19-dev espeak`
cp .env.example .env              # add OpenWeatherMap key + a TEST email account
python assistant.py               # advanced tier
python assistant.py --tier beginner
python assistant.py --text        # type instead of speaking (handy for testing)
```

## Feature checklist
**Beginner**
- [x] Microphone input via `speech_recognition` (`Assistant.listen`)
- [x] "Hello" returns the greeting from `config.json`
- [x] Current time and date
- [x] Web search ("search for python tutorials") opens the browser with the query
- [x] If speech isn't understood, it asks you to repeat (3 attempts); also handles timeouts, no internet, no mic
- [x] All responses spoken with `pyttsx3`

**Advanced**
- [x] Intent parsing: cosine similarity of the sentence against example utterances plus regex slot extraction (city, duration, topic, recipient), so "how hot is it outside in Paris" works without exact keywords. Swap in `nltk`/`transformers` inside `classify_nlu` if you want.
- [x] Email via `smtplib` with spoken recipient/subject/body and a **verbal confirmation** before sending
- [x] Reminders: "remind me to stretch in 10 minutes" fires a beep + spoken alert (background timer)
- [x] Live weather from OpenWeatherMap (free tier)
- [x] Q&A: local `knowledge_base` in `config.json` first, then Wikipedia's public API
- [x] Custom commands: edit `custom_commands` in `config.json` (`say` or `url` actions) or say "add a custom command"

## Example phrases
"Hello" · "What time is it?" · "What's the weather in Chennai?" · "Search for machine learning courses" · "Remind me to call mom in 15 minutes" · "Send an email to test" · "Who is Alan Turing?" · "Add a custom command" · "Goodbye"

## Privacy: what data is processed and how
| Data | Where it goes | Stored? |
|---|---|---|
| Microphone audio | Sent to **Google's free Web Speech API** (`recognize_google`) for transcription. Only captured while the assistant is listening. | Not saved by this app. Google's own retention policy applies. For fully offline recognition, replace with `recognize_sphinx` / Vosk. |
| Transcribed text | Processed locally for intent parsing. | Not saved, except custom-command phrases you add (in `config.json`). |
| Search queries | Passed to your browser / Google Search. | By your browser/Google. |
| Weather city | Sent to OpenWeatherMap with your API key. | Not stored by this app. |
| Questions | Sent to Wikipedia's public API when not answered locally. | Not stored by this app. |
| Email address, subject, body | Sent to your SMTP server. | Not stored by this app. |
| Credentials | Read from environment / `.env`. | Never hard-coded or logged; keep `.env` out of git. |
| Reminders | Held in memory only. | Lost when the program exits. |

Other notes: the assistant never records audio to disk and keeps no conversation log. Email is only sent after you say "yes". Custom commands cannot run shell commands (by design). Use a throwaway email account for testing.

## Files
- `assistant.py` main program · `config.json` greeting, contacts, knowledge base, custom commands · `.env.example` secrets template · `requirements.txt`
