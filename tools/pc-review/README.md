PC chord review: one offline HTML page (pc-review.html) for checking chords on a computer.
pack.py (run from repo root) builds songs.json from the latest export in tools/lyrics/input + tab4u labels
from tools/btc/ft/labels.json; the page = template.html with __DATA__ replaced by songs.json.
The page exports the same format as the app's "ייצוא שירים" (format 2, source "pc", per-chord "ok").
