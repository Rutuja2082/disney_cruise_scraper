# Disney Cruise Line Scraper

A Python web scraper that extracts every cruise listing from [disneycruise.disney.go.com](https://disneycruise.disney.go.com/en-in/), cleans the data, and saves it to a CSV file. It was built for the Relu Consultancy Data Extraction Engineer challenge (Objective 1).

**Code notebook (Google Colab):** [Open in Colab](https://colab.research.google.com/drive/1b8_lrVYHWfmrt1U50hhVVsctlG-FCiwU?usp=sharing)

> **Note on Colab:** the Disney site returns *Access Denied* to Google Colab's cloud servers, so the notebook is for reading the code. The script and `results.csv` were produced by running the script locally.

---

## What it does

The scraper follows the six steps from the challenge brief:

| Step | Action | How it is done |
|------|--------|----------------|
| 1 | Navigate and agree | Opens the `/en-in/` page and accepts the consent banner if one appears |
| 2 | Search | Clicks **View Dates**. For the Pacific question it first opens the **Sailing to** filter and picks **Pacific Coast** |
| 3 | Wait for results | Waits until the cruise cards (each has a "Show N Dates" button) are on the page |
| 4 | Collect cards | Scrolls and presses any "Load more" button until no new cards appear for several scrolls in a row |
| 5 | Clean data | Normalises whitespace, requires title and locations, removes duplicates, fills optional fields with explicit placeholders |
| 6 | Save | Writes `results.csv` and a temporary `raw_temp.json` |

After saving, the script prints the answers to the five challenge questions in the terminal.

## Tech stack

- Python 3.9 or newer
- [Playwright](https://playwright.dev/python/) (Chromium) for browser automation
- Python standard library only for cleaning and output (`csv`, `json`, `re`)

## Setup

```bash
# 1. Clone the repository
git clone <your-repo-url>
cd <your-repo-folder>

# 2. (Optional) create a virtual environment
python -m venv venv
venv\Scripts\activate          # Windows
# source venv/bin/activate     # macOS / Linux

# 3. Install dependencies
python -m pip install playwright
python -m playwright install chromium
```

## Run

```bash
python disney_cruise_scraper.py
```

- A Chromium window opens by default so you can watch it work. To run without a window, set `HEADLESS = True` near the top of the script.
- A full run takes about 6 minutes, because it makes two passes (all cruises, then the Pacific Coast filter).
- If something fails, the script saves a screenshot and the page HTML (for example `debug_view_dates.png`) so the problem can be seen.

## Output files

| File | Description |
|------|-------------|
| `results.csv` | Final cleaned data, one row per cruise |
| `raw_temp.json` | The same records in JSON (temporary data from Step 5) |

### CSV columns

| Column | Meaning |
|--------|---------|
| Title | Cruise name, for example "4-Night Western Caribbean Cruise from Galveston" |
| Badge | Ribbon on the card image, for example "Very Merrytime", "Marvel Days at Sea", "One-Way Cruise" (`None` if no ribbon) |
| Offer | Promotional text on the card (`None` if no offer) |
| Guarantee | "Guaranteed with Restrictions" tag (`None` if absent) |
| Departing From | Departure port, taken from the title |
| Sailing To | Ports and destinations, separated by ` | ` |
| Price INR | "Price from" amount in Indian rupees, digits only |
| Guests | Number of guests the price is quoted for |
| Number of Dates | The N in the "Show N Dates" button |
| Booking URL | Link column (see Known limitations) |
| Image URL | Card photo URL |

## Results

Snapshot taken on 5 December 2026. The site's listings change over time, so a later run may differ.

| # | Question | Answer |
|---|----------|--------|
| i | Total cruises with Pacific as the destination | **2** (site's own "Pacific Coast" filter) |
| ii | Total cruises | **148** |
| iii | Holiday cruises | **58** (37 "Very Merrytime" + 21 "Halloween on the High Seas") |
| iv | Cruises offering more than 2 dates | **56** |
| v | Cruises departing from Miami and London | **0** and **0** |

How the answers are defined:

- **Holiday cruise:** the card's ribbon or title contains a holiday word (Merrytime, Halloween, Christmas and so on). Other themed ribbons such as "Marvel Days at Sea" and "Pixar Days at Sea" are not counted.
- **More than 2 dates:** the number in the "Show N Dates" button is greater than 2.
- **Miami / London:** neither is a departure port on the site. The ports found are Fort Lauderdale, Port Canaveral, San Diego, Galveston, San Juan, Southampton (8 cruises), New York, Vancouver, Barcelona and Singapore. Southampton is not counted as London.

## Design notes

- **Class-name independent card detection.** Each card is found from its "Show N Dates" button and its surrounding container, so small changes to the site's CSS classes do not break the scraper.
- **Robust clicking.** Every match of a selector is checked (the first match is often a hidden menu item), iframes are searched, and the script waits and retries until a deadline.
- **Lazy loading.** The script scrolls until the card count stays the same for four scrolls in a row.
- **Ribbon capture.** Ribbon text such as "Very Merrytime" is read directly from the ribbon element, because it does not appear in the card's normal text order.
- **Duplicate check.** A row is a duplicate only if its title, destinations, INR price and number of dates all match.

## Known limitations

- **Booking URL:** the cruise cards use a "Show N Dates" button, not a per-cruise link, so every row currently holds the same generic placeholder link. Treat this column as not meaningful.
- **Price INR:** 5 of the 148 cards had no price when scraped and show `Not Available`. These are consecutive cards, which suggests their prices had not finished loading.
- **Price in USD:** the live site shows USD and INR together in a normal browser, but the script's fresh browser session only received INR, so there is no USD column.
- **Region and bot protection:** the site blocks Google Colab, so the scraper must be run from a normal local connection.

## Responsible use

This project was written as a hiring challenge exercise. Check the website's terms of use and `robots.txt` before scraping, keep request rates modest, and do not use the data in ways the site does not allow.

## Project structure

```
.
├── disney_cruise_scraper.py   # the scraper
├── results.csv                # final output (148 rows)
├── raw_temp.json              # temporary JSON copy of the data
└── README.md
```
