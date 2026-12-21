#!/usr/bin/env python3
"""Email me when Brandeis Sunday, Intermediate Court 1, 4pm has spots. Standard library only."""
import json, os, random, re, smtplib, sys, time, urllib.request
from email.message import EmailMessage
from html.parser import HTMLParser

# The gym tabs differ by filter_id; check them all and keep only the session you want.
URLS = [f"https://www.nyurban.com/?page_id=400&filter_id={i}&gametypeid=1" for i in range(1, 9)]
EMAIL = os.environ.get("EMAIL", "")
PASSWORD = os.environ.get("EMAIL_APP_PASSWORD", "")
STATE = "state.json"
DATE = re.compile(r"^(Mon|Tue|Wed|Thu|Fri|Sat|Sun)\w*\.? \d{1,2}/\d{1,2}")

class Rows(HTMLParser):
    def __init__(self):
        super().__init__()
        self.rows, self.row, self.cell = [], [], None
    def handle_starttag(self, tag, attrs):
        if tag == "tr": self.row, self.cell = [], None
        elif tag in ("td", "th"): self.cell = []
    def handle_data(self, data):
        if self.cell is not None: self.cell.append(data)
    def handle_endtag(self, tag):
        if tag in ("td", "th") and self.cell is not None:
            self.row.append(" ".join("".join(self.cell).split()))
            self.cell = None
        elif tag == "tr" and self.row:
            self.rows.append(self.row)
            self.row = []

def parse(html):
    p = Rows(); p.feed(html)
    slots = {}
    for row in p.rows:
        i = next((n for n, c in enumerate(row) if DATE.match(c)), None)
        if i is None or len(row) < i + 6: continue
        date, gym, level, when, fee, avail = row[i:i + 6]
        slots[f"{date} | {gym} | {level} | {when}"] = avail
    return slots

def is_open(avail):
    a = avail.lower()
    return a == "yes" or bool(re.match(r"[1-9]\d* space", a))

def notify(title, body):
    print(title, body, sep="\n", flush=True)
    if not (EMAIL and PASSWORD): raise RuntimeError("Set EMAIL and EMAIL_APP_PASSWORD")
    msg = EmailMessage()
    msg["Subject"], msg["From"], msg["To"] = title, EMAIL, EMAIL
    msg.set_content(f"{body}\n\nSign up: {URLS[0].split('&filter_id')[0]}&filter_id=1&gametypeid=1")
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as server:
        server.login(EMAIL, PASSWORD)
        server.send_message(msg)

def wanted(key):
    date, gym, level, when = key.lower().split(" | ")
    return (date.startswith("sun") and "brandeis" in gym and "intermediate" in level
            and bool(re.search(r"court 1\b", level)) and bool(re.match(r"4(:00)? ?p", when)))

def check():
    slots, seen = {}, set()
    for url in URLS:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (personal availability check)"})
        with urllib.request.urlopen(req, timeout=30) as r:
            found = parse(r.read().decode("utf-8", "replace"))
        seen.update(k for k in found if k.startswith("Sun") and "brandeis" in k.lower())
        slots.update({k: v for k, v in found.items() if wanted(k)})
    if not slots: raise RuntimeError(f"No matching session. Brandeis Sunday rows seen: {sorted(seen) or 'none'}")
    first = not os.path.exists(STATE)
    old = {} if first else json.load(open(STATE))
    new = [f"{k}: {v}" for k, v in slots.items() if is_open(v) and not is_open(old.get(k, ""))]
    if first:
        notify("Volleyball monitor started", "\n".join(new) or "Watching. Nothing open right now.")
    elif new:
        notify("Volleyball spot open: Brandeis Sunday 4pm", "\n".join(new))
    # Saved only after the alert is sent, so a failed send is retried.
    with open(STATE, "w") as f: json.dump(slots, f, indent=1, sort_keys=True)

if __name__ == "__main__":
    if "--loop" not in sys.argv:
        check()
    else:
        fails = 0
        while True:
            try:
                check(); fails = 0
            except Exception as e:
                fails += 1
                print("Check failed:", e, flush=True)
                if fails == 5:
                    try: notify("Volleyball monitor is failing", str(e))
                    except Exception: pass
            time.sleep(random.randint(100, 140))
