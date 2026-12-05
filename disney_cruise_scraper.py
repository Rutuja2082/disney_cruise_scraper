"""
Disney Cruise Line scraper - Relu Consultancy Challenge Objective 1
(pandas-free: uses only csv/json from the standard library)

Steps (per the challenge PDF):
  1. Navigate to the site and accept the consent banner
  2. Click "View Dates" (optionally choosing the 'Sailing to' filter first)
  3. Wait until the result cards load
  4. Scroll / load until the end of the page, collecting every cruise card
  5. Clean data: strip text, no empty fields, no duplicates, locations present
  6. Save to results.csv
Then prints the answers to the 5 required questions.

Setup:
    python -m pip install playwright
    python -m playwright install chromium
    python disney_cruise_scraper.py
"""
import csv
import json
import re
import time
from collections import Counter

from playwright.sync_api import sync_playwright

URL = "https://disneycruise.disney.go.com/en-in/"
HEADLESS = False               # visible browser (set True once everything works)
PACIFIC_DESTINATION = "Pacific Coast"   # name of the option in the 'Sailing to' panel
MAX_STABLE_ROUNDS = 4          # stop after N scrolls that add no new cards
SCROLL_PAUSE = 2.5             # seconds to wait after each scroll
PAGE_TIMEOUT = 60_000          # ms

COLUMNS = [
    "Title", "Badge", "Offer", "Guarantee", "Departing From", "Sailing To",
    "Price INR", "Guests", "Number of Dates",
    "Booking URL", "Image URL",
]

# Words that identify a holiday / seasonal cruise (title, badge or image alt text)
HOLIDAY_WORDS = [
    "merrytime", "very merry", "halloween", "frightfully", "christmas", "holiday",
    "thanksgiving", "new year", "valentine", "fourth of july", "july 4",
    "st. patrick", "mardi gras",
]


# ------------------------------------------------------------------ helpers
def log(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def try_click(page, selectors, timeout=4000):
    """Retry until `timeout` ms. For each selector, check EVERY match (the first
    match is often a hidden menu copy) in the page and all iframes, and click
    the first one that is visible."""
    deadline = time.time() + timeout / 1000
    while True:
        for frame in page.frames:
            for sel in selectors:
                try:
                    for loc in frame.locator(sel).all():
                        if loc.is_visible():
                            loc.scroll_into_view_if_needed(timeout=1500)
                            loc.click(timeout=3000)
                            return True
                except Exception:
                    continue
        if time.time() > deadline:
            return False
        page.wait_for_timeout(500)


def dump_debug(page, name="debug"):
    """Save a screenshot + HTML so we can see what the browser actually saw."""
    try:
        page.screenshot(path=f"{name}.png", full_page=True)
        with open(f"{name}.html", "w", encoding="utf-8") as f:
            f.write(page.content())
        log(f"Saved {name}.png and {name}.html  (URL: {page.url})")
    except Exception as e:
        log(f"Could not save debug files: {e}")


# ------------------------------------------------------------------ step 1
def navigate_and_agree(page):
    page.goto(URL, wait_until="domcontentloaded", timeout=PAGE_TIMEOUT)
    try:
        page.wait_for_load_state("networkidle", timeout=30000)
    except Exception:
        pass  # some sites never go fully idle; continue anyway
    page.wait_for_timeout(5000)
    log(f"Loaded: {page.url} | title: {page.title()}")
    clicked = try_click(page, [
        "#onetrust-accept-btn-handler",
        "button:has-text('Accept All')",
        "button:has-text('I Agree')",
        "button:has-text('Agree')",
        "button:has-text('Accept')",
    ])
    log("Consent banner accepted" if clicked else "No consent banner found (continuing)")


# ------------------------------------------------------------------ step 2
def apply_filters_and_search(page, destination=None):
    """Optionally choose a 'Sailing to' destination, then click View Dates."""
    if destination:
        opened = try_click(page, [
            "button:has-text('Sailing to')",
            "text=/^Sailing to/i",
            "[aria-label*='Sailing to' i]",
        ])
        if not opened:
            dump_debug(page, "debug_sailing_to")
            raise RuntimeError("Could not open the 'Sailing to' filter")
        page.wait_for_timeout(1500)
        picked = try_click(page, [f"text=/{re.escape(destination)}/i"], timeout=8000)
        if not picked:
            dump_debug(page, "debug_destination_filter")
            raise RuntimeError(f"Destination '{destination}' not found in filter")
        page.wait_for_timeout(1000)
        try:
            shown = page.locator("button:has-text('Sailing to')").first.inner_text()
            log(f"Destination filter now shows: {shown.replace(chr(10), ' ')}")
        except Exception:
            log(f"Destination filter selected: {destination}")

    if not try_click(page, [
        "button:has-text('View Dates')",
        "a:has-text('View Dates')",
        "[role='button']:has-text('View Dates')",
        "text=/View\\s+Dates/i",
    ], timeout=30000):
        dump_debug(page, "debug_view_dates")
        raise RuntimeError("View Dates button not found - see debug_view_dates.png/.html")
    log("Clicked View Dates")


# ------------------------------------------------------------------ step 3
def wait_for_cards(page):
    """Cards are recognised by their 'Show N Dates' button."""
    page.wait_for_selector("text=/Show \\d+ Dates?/i", timeout=PAGE_TIMEOUT)
    page.wait_for_timeout(2000)
    log("Results loaded")


# JS run in the page: finds each card without relying on CSS class names.
# For every "Show N Dates" button, climb up until the container holds
# "Price from" and "Sailing to" but only ONE such button.
EXTRACT_JS = r"""
() => {
  const btnRe = /^\s*Show\s+\d+\s+Dates?\s*$/i;
  const buttons = [...document.querySelectorAll('button, a')]
      .filter(b => btnRe.test(b.innerText || ''));
  const out = [];
  for (const b of buttons) {
    let node = b;
    for (let i = 0; i < 12 && node.parentElement; i++) {
      node = node.parentElement;
      const t = node.innerText || '';
      const n = [...node.querySelectorAll('button, a')]
          .filter(x => btnRe.test(x.innerText || '')).length;
      if (n === 1 && /Price from/i.test(t) && /Sailing to/i.test(t)) {
        // Ribbons such as "Very Merrytime" are often siblings of the white card, not
        // inside it: keep climbing (max 3 levels) while the parent still holds only
        // THIS card's "Show N Dates" button.
        let outer = node;
        for (let k = 0; k < 3 && outer.parentElement; k++) {
          const p = outer.parentElement;
          const pn = [...p.querySelectorAll('button, a')]
              .filter(x => btnRe.test(x.innerText || '')).length;
          if (pn !== 1) break;
          outer = p;
        }
        const a = b.closest('a') || outer.querySelector('a[href*="cruise"]');
        const img = outer.querySelector('img');
        const alts = [...outer.querySelectorAll('img')].map(i => i.alt || '').filter(Boolean);
        // ribbon text (e.g. "Very Merrytime", "Marvel Days at Sea", "One-Way Cruise")
        const banners = [...outer.querySelectorAll('[class*="banner__text"]')]
            .map(e => (e.textContent || '').trim()).filter(Boolean);
        out.push({text: outer.innerText || t, href: a ? a.href : '', img: img ? img.src : '',
                  alts: alts, banners: banners, html: outer.outerHTML.slice(0, 6000)});
        break;
      }
    }
  }
  return out;
}
"""


def extract_cards(page):
    return page.evaluate(EXTRACT_JS)


# ------------------------------------------------------------------ step 4
def load_all_cards(page):
    """Scroll to the bottom (and press any 'Load more' button) until no new cards appear."""
    stable, last_count, rounds = 0, 0, 0
    while stable < MAX_STABLE_ROUNDS:
        page.mouse.wheel(0, 20000)
        page.evaluate("window.scrollTo(0, document.body.scrollHeight)")
        try_click(page, [
            "button:has-text('Load More')",
            "button:has-text('Show More')",
            "button:has-text('View More')",
        ], timeout=800)
        page.wait_for_timeout(int(SCROLL_PAUSE * 1000))
        count = len(extract_cards(page))
        rounds += 1
        log(f"scroll {rounds}: {count} cards")
        if count == last_count:
            stable += 1
        else:
            stable, last_count = 0, count
    return extract_cards(page)


# ------------------------------------------------------------------ parsing
def split_joined(s):
    """innerText sometimes glues neighbouring items ('MexicoGeorge Town'); add a separator."""
    return re.sub(r"(?<=[a-z\)])(?=[A-Z])", " | ", s)


def parse_card(raw):
    """Turn a card's visible text into a dict of raw text fields."""
    lines = [l.strip() for l in raw["text"].splitlines() if l.strip()]
    text = "\n".join(lines)

    # title = first line that looks like "N-Night ... Cruise"
    title_idx = next((i for i, l in enumerate(lines) if re.search(r"\d+-?\s*Night", l, re.I)), None)
    title = lines[title_idx] if title_idx is not None else ""

    # lines before the title: short ones are badges, long ones are promo/offer text
    pre = lines[:title_idx] if title_idx else []
    pre = [l for l in pre if not re.search(r"Guaranteed|Price from", l, re.I)]
    # ribbon elements first (reliable), pre-title lines as a backup; de-duplicated
    ribbon_texts = [re.sub(r"\s+", " ", b).strip() for b in raw.get("banners", [])]
    offers, badges, seen_parts = [], [], set()
    for l in ribbon_texts + pre:
        parts = [l] if len(l) > 45 else split_joined(l).split(" | ")
        for part in parts:
            part = re.sub(r"\s*Learn More$", "", part).strip()
            if not part or part.lower() in seen_parts or re.search(r"Guaranteed|Price from", part, re.I):
                continue
            seen_parts.add(part.lower())
            (offers if len(part) > 45 else badges).append(part)
    guaranteed = "Guaranteed with Restrictions" if re.search(r"Guaranteed with Restrictions", text, re.I) else ""

    inr = re.search(r"₹\s?([\d,]+)", text)
    guests = re.search(r"(\d+)\s+Guests?", text, re.I)
    ndates = re.search(r"Show\s+(\d+)\s+Dates?", text, re.I)

    # "Sailing to" -> everything after that label up to the end of the card block
    sailing = ""
    m = re.search(r"Sailing to\s*\n(.+?)(?:\n(?:Show\s+\d+|Price from|Rate Details)|$)", text, re.S | re.I)
    if m:
        sailing = split_joined(m.group(1).strip())
        sailing = re.sub(r"\s*\n\s*", " | ", sailing)
        sailing = re.sub(r"(\s*\|\s*)+", " | ", sailing).strip(" |")

    # departure port = text after "from", without suffixes like "ending in San Juan"
    dep = re.search(r"\bfrom\s+(.+)$", title, re.I)
    dep_full = dep.group(1).strip() if dep else ""
    dep_port = re.split(r"\s+(?:ending|with)\b", dep_full, maxsplit=1, flags=re.I)[0].strip()

    return {
        "Title": title,
        "Badge": " | ".join(badges),
        "Offer": " | ".join(offers),
        "Guarantee": guaranteed,
        "Departing From": dep_port,
        "Sailing To": sailing,
        "Price INR": inr.group(1).replace(",", "") if inr else "",
        "Guests": guests.group(1) if guests else "",
        "Number of Dates": ndates.group(1) if ndates else "",
        "Booking URL": raw.get("href", "") or URL,
        "Image URL": raw.get("img", ""),
        # internal helper fields (not written to the CSV)
        "_alts": " | ".join(raw.get("alts", [])),
        "_html": raw.get("html", ""),
        "_raw": text,
    }


# ------------------------------------------------------------------ step 5
def clean(rows):
    # 1) normalise whitespace in every field
    cleaned = [{k: re.sub(r"\s+", " ", str(v)).strip() for k, v in r.items()} for r in rows]

    # 2) locations and title are mandatory: drop rows missing them
    before = len(cleaned)
    cleaned = [r for r in cleaned if r["Title"] and r["Sailing To"] and r["Departing From"]]
    log(f"Dropped {before - len(cleaned)} rows with missing title/location")

    # 3) remove duplicates (same listing scraped twice while scrolling)
    before, seen, unique = len(cleaned), set(), []
    for r in cleaned:
        key = (r["Title"], r["Sailing To"], r["Price INR"], r["Number of Dates"])
        if key not in seen:
            seen.add(key)
            unique.append(r)
        else:
            log(f"  duplicate dropped: {r['Title']} | {r['Sailing To']} | "
                f"price INR='{r['Price INR']}' | {r['Number of Dates']} dates")
            log(f"    raw card text: {r['_raw'][:300]}")
    log(f"Dropped {before - len(unique)} duplicate rows")

    # 4) no empty fields: optional fields get explicit placeholders
    for r in unique:
        for col in ("Badge", "Offer", "Guarantee"):
            if not r[col]:
                r[col] = "None"
        for col in COLUMNS:
            if not r[col]:
                r[col] = "Not Available"
    return unique


# ------------------------------------------------------------------ scrape runner
def scrape(playwright, destination=None):
    browser = playwright.chromium.launch(headless=HEADLESS)
    ctx = browser.new_context(
        viewport={"width": 1440, "height": 900},
        user_agent=("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"),
        locale="en-IN",
    )
    ctx.add_init_script("Object.defineProperty(navigator, 'webdriver', {get: () => undefined})")
    page = ctx.new_page()
    page.set_default_timeout(PAGE_TIMEOUT)
    try:
        navigate_and_agree(page)
        apply_filters_and_search(page, destination)
        wait_for_cards(page)
        raw_cards = load_all_cards(page)
    finally:
        browser.close()
    return [parse_card(r) for r in raw_cards]


def holiday_badges(row):
    """Ribbon texts that contain a holiday word, e.g. 'Very Merrytime'."""
    return [b.strip() for b in row["Badge"].split("|")
            if any(w in b.lower() for w in HOLIDAY_WORDS)]


def is_holiday(row):
    """Holiday = a holiday ribbon (e.g. 'Very Merrytime') or a holiday word in the title.
    Other themed ribbons ('Marvel Days at Sea', 'One-Way Cruise') do not count."""
    if holiday_badges(row):
        return True
    return any(w in row["Title"].lower() for w in HOLIDAY_WORDS)


def is_holiday_by_alt(row):
    """Info only: holiday word in the card photo's alt text (a looser proxy)."""
    return any(w in row.get("_alts", "").lower() for w in HOLIDAY_WORDS)


# ------------------------------------------------------------------ main
def main():
    with sync_playwright() as p:
        # Run A: no filters -> every cruise (answers Q2-Q5 and the CSV)
        rows = clean(scrape(p))
        # Run B: filter 'Sailing to' = Pacific Coast (answers Q1)
        try:
            pacific_rows = clean(scrape(p, destination=PACIFIC_DESTINATION))
            pacific_note = "from the site's own filter"
        except Exception as e:
            log(f"Pacific filter failed: {e}")
            # Fallback ESTIMATE only (not the same as the filter)
            pacific_rows = [r for r in rows
                            if "pacific" in f"{r['Title']} {r['Sailing To']}".lower()]
            pacific_note = "FALLBACK ESTIMATE - filter failed, do not submit this"

    with open("results.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=COLUMNS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    with open("raw_temp.json", "w", encoding="utf-8") as f:
        json.dump([{k: v for k, v in r.items() if not k.startswith("_")} for r in rows],
                  f, ensure_ascii=False, indent=2)
    with open("cards_debug.json", "w", encoding="utf-8") as f:
        json.dump([{"Title": r["Title"], "alts": r["_alts"], "html": r["_html"][:2500]}
                   for r in rows], f, ensure_ascii=False, indent=1)
    log(f"Saved results.csv with {len(rows)} rows")

    # ---- Verification summaries (check these against the live site)
    print("\nBADGES:", dict(Counter(r["Badge"] for r in rows)))
    print("OFFER present on:", sum(1 for r in rows if r["Offer"] != "None"), "cards")
    print("DEPARTING FROM:", dict(Counter(r["Departing From"] for r in rows)))
    print("MISSING PER COLUMN:", {c: sum(1 for r in rows if r[c] == "Not Available") for c in COLUMNS})
    alts = Counter(a for r in rows for a in r["_alts"].split(" | ") if a)
    print("IMAGE ALT TEXTS (top 25):", alts.most_common(25))
    kw = re.compile(r"holiday|merry|halloween|season|festiv|christmas|lights|theme|ribbon|badge|banner", re.I)
    classes = Counter()
    for r in rows:
        for grp in re.findall(r'class="([^"]+)"', r["_html"]):
            for tok in grp.split():
                if kw.search(tok):
                    classes[tok] += 1
    print("HOLIDAY-ISH CLASS NAMES:", classes.most_common(25))
    print("HOLIDAY RIBBONS:", dict(Counter(b for r in rows for b in holiday_badges(r))))
    print("HOLIDAY WORDS IN TITLE/BADGE:", dict(Counter(
        w for r in rows for w in HOLIDAY_WORDS
        if w in f"{r['Title']} {r['Badge']}".lower())))
    print("HOLIDAY BY IMAGE ALT TEXT (info only, looser):",
          sum(1 for r in rows if is_holiday_by_alt(r)))

    # ---- Answers
    q1 = len(pacific_rows)
    q2 = len(rows)
    q3 = sum(1 for r in rows if is_holiday(r))
    q4 = sum(1 for r in rows if r["Number of Dates"].isdigit() and int(r["Number of Dates"]) > 2)
    miami = sum(1 for r in rows if "miami" in r["Departing From"].lower())
    london = sum(1 for r in rows if "london" in r["Departing From"].lower())
    southampton = sum(1 for r in rows if "southampton" in r["Departing From"].lower())

    print("\n" + "=" * 60)
    print("ANSWERS")
    print("=" * 60)
    print(f"(i)   Total cruises for Pacific destination : {q1}  ({pacific_note})")
    print(f"(ii)  Total cruises                          : {q2}")
    print(f"(iii) Holiday cruises                        : {q3}")
    print(f"(iv)  Cruises with more than 2 dates         : {q4}")
    print(f"(v)   Departing from Miami: {miami} | London: {london} | Combined: {miami + london}"
          f"   (Southampton: {southampton})")
    print("=" * 60)


if __name__ == "__main__":
    main()
