# Screen Time Tracker

Screen Time Tracker is a simple Python application for Windows that monitors the active application and records usage time.

The program stores usage statistics in a local SQLite database and provides daily and weekly summaries through a command-line interface.

## Requirements

- Python 3.9+
- Windows
- Required Python packages:
  - psutil
  - pywin32

## Installation

Install the required dependencies:

```bash
pip install psutil pywin32
```

## Usage

Run the application:

```bash
python main.py
```

Available command-line options:

```bash
python main.py --daemon
python main.py --show
python main.py --week
python main.py --stop
```

## Data Storage

The application stores its data in the user's AppData directory:

- SQLite database
- JSON settings file
