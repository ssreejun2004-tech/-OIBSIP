# Password Generator

Needs Python 3.8 or newer.

## Beginner (command line)
    python password_generator_cli.py

## Advanced (GUI)
    pip install pyperclip
    python password_generator_gui.py

On Linux you may need `sudo apt install python3-tk xclip`.

## How it works
- One character is picked from each selected type, the rest from the combined pool, then the result is shuffled so the guaranteed characters are not always first.
- The CLI uses `random` (predictable, for learning only). The GUI uses `secrets`, which is cryptographically secure.
- Strength score: +1 each for length 10+, 12+ and 16+, plus (number of types - 1). 4+ is Strong, 2-3 Medium, below that Weak.
- History holds the last 5 passwords in memory only and is cleared on exit. The clipboard keeps the last copied password until you overwrite it.
