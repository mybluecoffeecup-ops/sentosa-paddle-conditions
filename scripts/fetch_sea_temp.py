#!/usr/bin/env python3
"""Read today's Singapore water temperature from seatemperature.info and write it as JSON
for the conditions page.

Runs in GitHub Actions before each Pages deploy (see .github/workflows/deploy.yml).
Standard library only.

Usage: python3 fetch_sea_temp.py <output.json>

Exits non-zero, printing a page excerpt to the log, if no plausible temperature is found,
so a layout change on the source site is easy to fix. The page then falls back to the
Open-Meteo modelled sea-surface temperature.
"""
import datetime as dt
import html
import json
import re
import sys
import urllib.request

SOURCE_URL = "https://seatemperature.info/singapore-water-temperature.html"
SGT = dt.timezone(dt.timedelta(hours=8))
PLAUSIBLE_C = (22.0, 36.0)   # Singapore sea temperatures sit around 27–31°C

# Phrasings tried in order, most specific first. Each captures a Celsius value.
PATTERNS = [
    r"water temperature in Singapore today is\s*(-?\d+(?:\.\d+)?)\s*°\s*C",
    r"Singapore[^.]{0,80}?today[^.]{0,40}?(-?\d+(?:\.\d+)?)\s*°\s*C",
    r"today[^.]{0,60}?(-?\d+(?:\.\d+)?)\s*°\s*C",
]


def fetch(url):
    req = urllib.request.Request(url, headers={
        "User-Agent": "SentosaPaddleConditions/1.0 (+https://mybluecoffeecup-ops.github.io/sentosa-paddle-conditions/)",
        "Accept-Language": "en",
    })
    with urllib.request.urlopen(req, timeout=30) as resp:
        return resp.read().decode("utf-8", errors="replace")


def page_text(raw_html):
    raw_html = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", raw_html)
    text = re.sub(r"<[^>]+>", " ", raw_html)
    text = html.unescape(text).replace("&deg;", "°").replace("º", "°")
    return re.sub(r"\s+", " ", text)


def parse(raw_html):
    """Return (temperature °C, matched sentence) or (None, None)."""
    text = page_text(raw_html)
    for pattern in PATTERNS:
        for m in re.finditer(pattern, text, re.IGNORECASE):
            value = float(m.group(1))
            if PLAUSIBLE_C[0] <= value <= PLAUSIBLE_C[1]:
                start = text.rfind(".", 0, m.start()) + 1
                return value, text[start:m.end()].strip()
    return None, None


def diagnose(raw_html):
    """Print a short excerpt of the page so a layout change can be fixed from the Actions log."""
    text = page_text(raw_html)
    title = re.search(r"(?is)<title>(.*?)</title>", raw_html)
    print(f"page: {len(raw_html)} bytes, title: {title.group(1).strip() if title else '-'}")
    for i, m in enumerate(re.finditer(r"°\s*C", text)):
        if i >= 8:
            break
        print("text:", text[max(0, m.start() - 160):m.end() + 40])
    for i, m in enumerate(re.finditer(r"(?i)today", text)):
        if i >= 6:
            break
        print("text today:", text[max(0, m.start() - 120):m.end() + 160])
    # The number may be filled in by script: show inline scripts and anything that fetches data.
    for i, m in enumerate(re.finditer(r"(?is)<script\b([^>]*)>(.*?)</script>", raw_html)):
        attrs, body = m.group(1).strip(), re.sub(r"\s+", " ", m.group(2)).strip()
        if "googlesyndication" in attrs or "adsbygoogle" in body:
            continue
        print(f"script {i}: {attrs[:160]} | {body[:700]}")
    for m in re.finditer(r"(?i)<[^>]+(?:id|class)=\"[^\"]*(?:temp|water|today|current)[^\"]*\"[^>]*>[^<]{0,80}", raw_html):
        print("element:", m.group(0)[:220].replace("\n", " "))
    for m in re.finditer(r"""(?i)["'][^"']*(?:\.json|/api/|ajax|\.php)[^"']*["']""", raw_html):
        print("url:", m.group(0)[:200])
    for i, m in enumerate(re.finditer(r"Palawan", raw_html)):
        if i >= 3:
            break
        print("palawan html:", raw_html[max(0, m.start() - 400):m.end() + 600].replace("\n", " "))
    # The values are filled in by this script; show what it returns.
    try:
        req = urllib.request.Request("https://seatemperature.info/b.php", headers={
            "User-Agent": "SentosaPaddleConditions/1.0", "Referer": SOURCE_URL})
        with urllib.request.urlopen(req, timeout=30) as resp:
            js = resp.read().decode("utf-8", errors="replace")
        print(f"b.php: {len(js)} bytes")
        for i in range(0, min(len(js), 3000), 300):
            print("b.php:", js[i:i + 300].replace("\n", " "))
        for m in re.finditer(r"(?i)palawan", js):
            print("b.php palawan:", js[max(0, m.start() - 200):m.end() + 300].replace("\n", " "))
    except Exception as e:  # noqa: BLE001 - diagnostics only
        print("b.php failed:", e)


def main():
    if len(sys.argv) != 2:
        sys.exit("usage: fetch_sea_temp.py <output.json>")
    raw = fetch(SOURCE_URL)
    value, sentence = parse(raw)
    if value is None:
        diagnose(raw)
        sys.exit(f"no water temperature found on {SOURCE_URL}; page layout may have changed")
    out = {
        "source": SOURCE_URL,
        "location": "Singapore",
        "temp_c": value,
        "text": sentence,
        "fetched_at": dt.datetime.now(SGT).isoformat(timespec="seconds"),
    }
    with open(sys.argv[1], "w") as f:
        json.dump(out, f, indent=1)
    print(f"wrote {value}°C from: {sentence}")


if __name__ == "__main__":
    main()
