"""Password generator (beginner tier): command line.

Note: `random` is used as the project brief asks. It is not cryptographically
secure, so use the GUI version (which uses `secrets`) for real passwords.
"""
import random
import string

MIN_LENGTH = 8
MAX_LENGTH = 128

CHARACTER_SETS = {
    "uppercase letters": string.ascii_uppercase,
    "lowercase letters": string.ascii_lowercase,
    "numbers": string.digits,
    "symbols": string.punctuation,
}


def ask_yes_no(prompt):
    while True:
        answer = input(f"{prompt} (y/n): ").strip().lower()
        if answer in ("y", "yes"):
            return True
        if answer in ("n", "no"):
            return False
        print("Please type y or n.")


def ask_length():
    while True:
        text = input(f"Password length ({MIN_LENGTH}-{MAX_LENGTH}): ").strip()
        try:
            length = int(text)
        except ValueError:
            print("Please enter a whole number.")
            continue
        if MIN_LENGTH <= length <= MAX_LENGTH:
            return length
        print(f"Length must be between {MIN_LENGTH} and {MAX_LENGTH}.")


def ask_character_sets():
    while True:
        chosen = [chars for name, chars in CHARACTER_SETS.items()
                  if ask_yes_no(f"Include {name}?")]
        if len(chosen) >= 2:
            return chosen
        print("Select at least 2 character types.\n")


def generate_password(length, sets):
    # One character from each selected type, then fill the rest
    password = [random.choice(chars) for chars in sets]
    pool = "".join(sets)
    password += [random.choice(pool) for _ in range(length - len(password))]
    random.shuffle(password)
    return "".join(password)


def main():
    print("=== Password Generator ===")
    while True:
        length = ask_length()
        sets = ask_character_sets()
        print(f"\nYour password: {generate_password(length, sets)}\n")
        if not ask_yes_no("Generate another?"):
            print("Goodbye!")
            break


if __name__ == "__main__":
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\nGoodbye!")
