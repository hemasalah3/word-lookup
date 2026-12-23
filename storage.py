import csv
from datetime import datetime
import os
import sys
import threading

if getattr(sys, "frozen", False):
    APP_DIR = os.path.dirname(os.path.abspath(sys.executable))
else:
    APP_DIR = os.path.dirname(os.path.abspath(__file__))

HISTORY_FILE = os.path.join(APP_DIR, "history.csv")
HEADERS = ["word", "definition", "translation", "date"]
_write_lock = threading.Lock()


def save_lookup(word, definition, translation):
    """Append a translated word to history.csv (UTF-8 with BOM for Excel)."""
    if not translation:
        return ""

    date_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    row = [word, definition, translation, date_str]

    with _write_lock:
        try:
            needs_header = (
                not os.path.isfile(HISTORY_FILE)
                or os.path.getsize(HISTORY_FILE) == 0
            )
            with open(HISTORY_FILE, mode="a", encoding="utf-8-sig", newline="") as f:
                writer = csv.writer(f)
                if needs_header:
                    writer.writerow(HEADERS)
                writer.writerow(row)
        except PermissionError:
            return (
                "Could not save history.csv: it is open in another program "
                "(like Excel). Close it and try again."
            )
        except OSError as exc:
            return f"Could not save history.csv: {exc}"

    return ""


def load_history():
    """Return history rows as [(word, definition, translation, date), ...], newest first."""
    if not os.path.isfile(HISTORY_FILE):
        return []

    try:
        with open(HISTORY_FILE, mode="r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            rows = [
                (
                    row.get("word", ""),
                    row.get("definition", ""),
                    row.get("translation", ""),
                    row.get("date", ""),
                )
                for row in reader
            ]
    except OSError:
        return []

    rows.reverse()
    return rows


def delete_history_entry(target_row):
    """Remove the first matching (word, definition, translation, date) row from history.csv."""
    if not os.path.isfile(HISTORY_FILE):
        return ""

    target = tuple(target_row)
    with _write_lock:
        try:
            with open(HISTORY_FILE, mode="r", encoding="utf-8-sig", newline="") as f:
                reader = csv.reader(f)
                all_rows = list(reader)

            if not all_rows:
                return ""

            header = all_rows[0]
            body = all_rows[1:]
            # Remove from newest end so deleting a duplicate removes the matching latest entry.
            for idx in range(len(body) - 1, -1, -1):
                if tuple(body[idx]) == target:
                    del body[idx]
                    break

            with open(HISTORY_FILE, mode="w", encoding="utf-8-sig", newline="") as f:
                writer = csv.writer(f)
                writer.writerow(header)
                writer.writerows(body)
        except PermissionError:
            return (
                "Could not update history.csv: it is open in another program "
                "(like Excel). Close it and try again."
            )
        except OSError as exc:
            return f"Could not update history.csv: {exc}"

    return ""
