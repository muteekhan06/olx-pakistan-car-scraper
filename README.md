# OLX Pakistan Car Scraper

A Python scraper for OLX Pakistan car listings. It uses Selenium with `undetected-chromedriver` to load dynamic listing pages, BeautifulSoup to parse rendered HTML and embedded page state, and SQLAlchemy to persist normalized car listing records.

## Features

- Collects car listing URLs from OLX Pakistan.
- Extracts detailed listing data, including:
  - title
  - price
  - make, model, year, and variant
  - mileage
  - fuel type
  - transmission
  - condition
  - color
  - ownership and document details
  - body type and seats
  - registration city
  - assembly
  - features
  - description
- Uses layered extraction for dynamic OLX pages:
  - JSON-LD schema
  - embedded page state
  - rendered details grid
  - DOM proximity fallbacks
  - price-specific fallbacks
- Stores records with deduplication by OLX ad ID.
- Refreshes existing records if key scraped fields are incomplete.
- Includes parser regression tests for OLX detail-grid and embedded-state edge cases.

## Tech Stack

- Python 3.10+
- Selenium
- undetected-chromedriver
- BeautifulSoup4
- SQLAlchemy
- SQLite by default

## Project Structure

```text
.
├── config.py                  # Runtime configuration
├── database.py                # SQLAlchemy model and database initialization
├── main.py                    # Full scraper entry point
├── scraper.py                 # OLX scraping and parsing logic
├── test_parse_details_page.py # Parser regression tests
├── test_run.py                # Small 5-listing test run
├── requirements.txt           # Python dependencies
└── README.md
```

## Installation

Create and activate a virtual environment:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Install dependencies:

```powershell
pip install -r requirements.txt
```

Google Chrome must be installed because the scraper uses `undetected-chromedriver`.

## Configuration

Runtime settings are in `config.py`:

```python
DATABASE_URL = "sqlite:///olx_cars.db"
BASE_URL = "https://www.olx.com.pk/cars_c84"
HEADLESS = False
PAGE_WAIT = 10
MIN_DELAY = 1.0
MAX_DELAY = 3.0
```

Local `.env` files are ignored by Git and should not be committed.

## Usage

Run a small 5-listing test scrape:

```powershell
python test_run.py
```

Run the full scraper:

```powershell
python main.py
```

Full mode reads OLX's reported listing page count and visits each paginated URL, for example `?page=1`, `?page=2`, and so on. This can take a long time because every listing detail page is opened and parsed.

The default database is `olx_cars.db`, which is generated locally and ignored by Git.

## Database Schema

The `car_listings` table stores:

- `ad_id`
- `url`
- `title`
- `price`
- `make`
- `model`
- `year`
- `variant`
- `mileage`
- `fuel_type`
- `transmission`
- `condition_status`
- `color`
- `number_of_owners`
- `car_documents`
- `body_type`
- `number_of_seats`
- `registration_city`
- `assembly`
- `features`
- `description`
- `scraped_at`

The generic location `city` column has intentionally been removed. Use `registration_city` for vehicle registration data.

## Tests

Run parser regression tests:

```powershell
python -m unittest test_parse_details_page.py
```

Run a syntax check:

```powershell
python -m py_compile scraper.py database.py test_parse_details_page.py
```

## Notes

- OLX pages are dynamically rendered and can change without notice.
- The parser intentionally uses multiple fallbacks because some important fields are not always visible in the rendered details grid.
- Respect OLX terms of service, rate limits, and applicable laws when scraping.
- Do not commit local databases, `.env` files, browser profiles, or scraped exports.
