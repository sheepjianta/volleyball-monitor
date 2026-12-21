#!/usr/bin/env python3
"""Email me when Brandeis Sunday, Intermediate Court 1, 4pm has spots. Standard library only."""
import json, os, random, re, smtplib, sys, time, urllib.request
from email.message import EmailMessage
from html.parser import HTMLParser

URL = os.environ.get("PAGE_URL") or "https://www.nyurban.com/?page_id=400&filter_id=1&gametypeid=1"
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
    msg.set_content(f"{body}\n\nSign up (click the Brandeis / Sunday tab): {URL}")
    with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=30) as server:
        server.login(EMAIL, PASSWORD)
        server.send_message(msg)

def wanted(key):
    date, gym, level, when = key.lower().split(" | ")
    return (date.startswith("sun") and "brandeis" in gym and "intermediate" in level
            and bool(re.search(r"court 1\b", level)) and bool(re.match(r"4(:00)? ?p", when)))

def load_tab():
    """Open the page in a headless browser and click the Brandeis / Sunday tab."""
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch()
        try:
            page = browser.new_page()
            page.goto(URL, timeout=60000)
            page.get_by_text(re.compile(r"Brandeis\W*Sunday", re.I)).first.click(timeout=30000)
            page.wait_for_timeout(8000)  # give the tab time to load
            return page.content(), page.inner_text("body")
        finally:
            browser.close()

def check():
    html, visible = load_tab()
    found = parse(html)
    sunday = {k: v for k, v in found.items() if k.startswith("Sun") and "brandeis" in k.lower()}
    slots = {k: v for k, v in sunday.items() if wanted(k)}
    # "No open session" is normal before release. Anything else unexpected is an error.
    if not sunday and "NO OPEN SESSION" not in visible.upper():
        raise RuntimeError(f"Brandeis / Sunday tab did not load. Rows seen: {list(found)[:4]}")
    if sunday and not slots:
        print("Brandeis Sunday rows, none matched:", list(sunday))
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
