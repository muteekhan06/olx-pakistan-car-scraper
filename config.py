import os
from dotenv import load_dotenv

load_dotenv()

# Database Configuration (SQLite)
DATABASE_URL = "sqlite:///olx_cars.db"

# Scraper Settings
BASE_URL = "https://www.olx.com.pk/cars_c84"
HEADLESS = False  # Set to False to see what the browser is doing
PAGE_WAIT = 10
DETAIL_WAIT = 8
MIN_DELAY = 1.0
MAX_DELAY = 3.0
