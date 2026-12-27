# BMI Calculator

A Python BMI (Body Mass Index) calculator. Enter your height and weight, and it shows your BMI and the matching weight category.

## Features

- Height entered in **centimetres (cm)**, weight in **kilograms (kg)**
- Calculates BMI and shows the weight category
- Input validation with clear messages for empty, non-numeric, zero or negative values
- Command-line version (beginner)
- GUI version (advanced) with saved history and a progress chart

## How BMI is calculated

```
BMI = weight (kg) / (height (m) x height (m))
```

Since height is entered in cm, it is divided by 100 first.

| BMI          | Category      |
|--------------|---------------|
| Below 18.5   | Underweight   |
| 18.5 to 24.9 | Normal weight |
| 25.0 to 29.9 | Overweight    |
| 30.0 and above | Obese       |

## Requirements

- Python 3.8 or newer
- Command-line version: no extra packages
- GUI version: `tkinter` (included with most Python installs), `matplotlib`, and `sqlite3` (built in)

```bash
pip install matplotlib
```

## Usage

### Command-line version

```bash
python bmi_cli.py
```

```
Enter your weight (kg): 68
Enter your height (cm): 172
Your BMI is 22.99 (Normal weight)
```

### GUI version

```bash
python bmi_gui.py
```

1. Enter your height in cm and your weight in kg.
2. Click **Calculate** to see your BMI and category.
3. Past results are stored in a local SQLite database and can be shown as a chart.

## Project structure

```
bmi-calculator/
├── bmi_cli.py     # command-line version
├── bmi_gui.py     # GUI version
├── bmi.db         # created automatically by the GUI version
└── README.md
```

Rename the files above to match your own project if they differ.

## Advantages

- Simple and fast: one calculation, instant result
- Clear error messages instead of crashes
- Works offline and needs very few dependencies

## Limitations

- BMI does not separate muscle from fat, so it can be misleading for athletes and very muscular people
- It does not account for age, sex or body shape
- The categories are general guidelines, not a medical diagnosis

## Disclaimer

This tool is for general information only. For health advice, please consult a qualified doctor.

## Author

S. Sreejun
