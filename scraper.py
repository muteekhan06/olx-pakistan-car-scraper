import undetected_chromedriver as uc
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from bs4 import BeautifulSoup
import time
import json
import random
import config
from database import CarListing
from sqlalchemy.orm import Session
from sqlalchemy import text
import re
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

class OLXScraper:
    def __init__(self, db_session: Session):
        self.db = db_session
        options = uc.ChromeOptions()
        if config.HEADLESS:
            options.add_argument('--headless')
        options.add_argument('--disable-gpu')
        options.add_argument('--no-sandbox')
        options.add_argument('--disable-dev-shm-usage')
        self.driver = uc.Chrome(options=options)
        self.wait = WebDriverWait(self.driver, config.PAGE_WAIT)

    def random_delay(self):
        time.sleep(random.uniform(config.MIN_DELAY, config.MAX_DELAY))

    def _collect_listing_urls_from_html(self, html):
        soup = BeautifulSoup(html, 'html.parser')
        urls = set()

        for listing in soup.find_all('li', {'aria-label': 'Listing'}):
            a_tag = listing.find('a')
            if a_tag and 'href' in a_tag.attrs:
                href = a_tag['href']
                url = href if href.startswith('http') else "https://www.olx.com.pk" + href
                if '/item/' in url:
                    urls.add(url)

        return urls

    def _dismiss_popups(self):
        for button_text in ("Don't Allow", "Not now", "Maybe later"):
            try:
                button = self.driver.find_element(
                    By.XPATH,
                    f"//button[normalize-space()={json.dumps(button_text)}]"
                )
                if button.is_displayed() and button.is_enabled():
                    button.click()
                    time.sleep(0.5)
            except Exception:
                pass

    def _url_with_page(self, base_url, page_number):
        parsed = urlparse(base_url)
        query = dict(parse_qsl(parsed.query, keep_blank_values=True))
        query['page'] = str(page_number)
        return urlunparse(parsed._replace(query=urlencode(query)))

    def _extract_page_count(self, html):
        page_count_match = re.search(r'"page_count"\s*:\s*(\d+)', html)
        if page_count_match:
            return int(page_count_match.group(1))
        return None

    def get_listing_urls(self, max_pages=None):
        urls = set()
        page_index = 0
        total_pages = None
        empty_or_duplicate_pages = 0

        while True:
            if max_pages and page_index >= max_pages:
                break

            if total_pages is not None and page_index >= total_pages:
                break

            page_url = config.BASE_URL if page_index == 0 else self._url_with_page(config.BASE_URL, page_index)
            print(f"Collecting listing page {page_index + 1}{f'/{total_pages}' if total_pages else ''}: {page_url}")

            self.driver.get(page_url)
            self.random_delay()
            self._dismiss_popups()

            try:
                self.wait.until(EC.presence_of_element_located((By.CSS_SELECTOR, "li[aria-label='Listing']")))
            except:
                print("No listings found or timeout on this page.")
                empty_or_duplicate_pages += 1
                if empty_or_duplicate_pages >= 3 or total_pages is None:
                    break
                page_index += 1
                continue

            html = self.driver.page_source
            if total_pages is None:
                total_pages = self._extract_page_count(html)
                if total_pages:
                    print(f"OLX reports {total_pages} listing pages.")

            before_count = len(urls)
            page_urls = self._collect_listing_urls_from_html(html)
            urls.update(page_urls)

            new_count = len(urls) - before_count
            print(f"Found {len(page_urls)} URLs on this page, {new_count} new, {len(urls)} total unique URLs so far.")

            if not page_urls or new_count == 0:
                empty_or_duplicate_pages += 1
            else:
                empty_or_duplicate_pages = 0

            if total_pages is None and empty_or_duplicate_pages >= 3:
                print("Reached end of listings: multiple pages returned no new listing URLs.")
                break

            page_index += 1
        
        return list(urls)

    def parse_details_page(self, html, url):
        soup = BeautifulSoup(html, 'html.parser')

        def clean_text(value):
            if value is None:
                return ""
            if not isinstance(value, str):
                value = str(value)
            if '<' in value and '>' in value:
                value = BeautifulSoup(value, 'html.parser').get_text(" ")
            value = value.replace('\xa0', ' ').replace('\u200e', '').replace('\u200f', '')
            value = re.sub(r'\s+', ' ', value)
            return value.strip(' >:-\t\r\n')

        def norm(value):
            return re.sub(r'[^a-z0-9]+', '', clean_text(value).lower())

        def walk_json(value):
            if isinstance(value, dict):
                yield value
                for child in value.values():
                    yield from walk_json(child)
            elif isinstance(value, list):
                for child in value:
                    yield from walk_json(child)

        def value_from_json(obj, *paths):
            for path in paths:
                current = obj
                for part in path:
                    if isinstance(current, dict) and part in current:
                        current = current[part]
                    else:
                        current = None
                        break
                value = clean_text(current)
                if value:
                    return value
            return ""

        def set_if_empty(field, value):
            value = clean_text(value)
            if value and not data.get(field):
                data[field] = value

        def humanize_code(value):
            value = clean_text(value).replace('_', ' ').replace('-', ' ')
            if not value:
                return ""
            acronyms = {'cng': 'CNG', 'lpg': 'LPG', 'pkr': 'PKR'}
            lowered = value.lower()
            if lowered in acronyms:
                return acronyms[lowered]
            return " ".join(part.capitalize() if part.lower() not in acronyms else acronyms[part.lower()] for part in value.split())

        def embedded_value(*keys):
            for key in keys:
                patterns = [
                    rf'"{re.escape(key)}"\s*:\s*"([^"]*)"',
                    rf'"{re.escape(key)}"\s*:\s*([0-9]+(?:\.[0-9]+)?)',
                    rf"'{re.escape(key)}'\s*:\s*'([^']*)'",
                    rf"'{re.escape(key)}'\s*:\s*([0-9]+(?:\.[0-9]+)?)",
                ]
                for pattern in patterns:
                    match = re.search(pattern, html, re.IGNORECASE)
                    if match:
                        return clean_text(match.group(1))
            return ""

        def split_joined_label_value(text, labels, labels_by_norm=None):
            text = clean_text(text)
            text_norm = norm(text)
            for label in labels:
                label_norm = norm(label)
                if text_norm.startswith(label_norm) and text_norm != label_norm:
                    match = re.match(rf'^\s*{re.escape(label)}\s*[:\-]?\s*(.+)$', text, re.IGNORECASE)
                    if match:
                        value = clean_text(match.group(1))
                        if labels_by_norm:
                            value_norm = norm(value)
                            for other_label_norm in labels_by_norm:
                                if other_label_norm != label_norm and other_label_norm in value_norm:
                                    return ""
                        return value
            return ""

        def direct_text_chunks(tag):
            chunks = []
            for string in tag.stripped_strings:
                text = clean_text(string)
                if text and text not in chunks:
                    chunks.append(text)
            return chunks

        def find_value_near_label(label_element, labels_by_norm):
            label_text = clean_text(label_element.get_text(" ", strip=True))
            label_norm = norm(label_text)

            for sibling in label_element.find_next_siblings(['span', 'div', 'p', 'strong', 'b'], limit=4):
                value = clean_text(sibling.get_text(" ", strip=True))
                if value and norm(value) not in labels_by_norm and norm(value) != label_norm:
                    return value

            parent = label_element.parent
            for _ in range(5):
                if not parent or not getattr(parent, 'name', None):
                    break

                chunks = direct_text_chunks(parent)
                for index, chunk in enumerate(chunks):
                    chunk_norm = norm(chunk)
                    if chunk_norm == label_norm:
                        for candidate in chunks[index + 1:index + 4]:
                            candidate_norm = norm(candidate)
                            if candidate and candidate_norm not in labels_by_norm:
                                return candidate

                    joined_value = split_joined_label_value(chunk, [label_text], labels_by_norm)
                    if joined_value:
                        return joined_value

                for sibling in parent.find_next_siblings(['span', 'div', 'p'], limit=3):
                    value = clean_text(sibling.get_text(" ", strip=True))
                    value_norm = norm(value)
                    if value and value_norm not in labels_by_norm and value_norm != label_norm:
                        return value

                parent = parent.parent

            cursor = label_element
            for _ in range(8):
                cursor = cursor.find_next(['span', 'div', 'p', 'strong', 'b'])
                if not cursor:
                    break
                value = clean_text(cursor.get_text(" ", strip=True))
                value_norm = norm(value)
                if value_norm in labels_by_norm and value_norm != label_norm:
                    break
                if value and value_norm != label_norm:
                    return split_joined_label_value(value, [label_text], labels_by_norm) or value

            return ""

        def extract_detail_pairs():
            labels_to_fields = {
                'Make': 'make',
                'Model': 'model',
                'Year': 'year',
                'Condition': 'condition_status',
                'Color': 'color',
                'Number of Owners': 'number_of_owners',
                'Number of owners': 'number_of_owners',
                'Car documents': 'car_documents',
                'Car Documents': 'car_documents',
                'Body Type': 'body_type',
                'Body type': 'body_type',
                'Number of seats': 'number_of_seats',
                'Number of Seats': 'number_of_seats',
                'Registration city': 'registration_city',
                'Registration City': 'registration_city',
                'Registered In': 'registration_city',
                'Registered in': 'registration_city',
                'Assembly': 'assembly',
                "KM's driven": 'mileage',
                'KMs driven': 'mileage',
                'KM Driven': 'mileage',
                'Mileage': 'mileage',
                'Fuel Type': 'fuel_type',
                'Fuel type': 'fuel_type',
                'Fuel': 'fuel_type',
                'Transmission': 'transmission',
            }
            labels_by_norm = {norm(label): field for label, field in labels_to_fields.items()}

            for tag in soup.find_all(['span', 'div', 'p', 'strong', 'b']):
                text = clean_text(tag.get_text(" ", strip=True))
                text_norm = norm(text)
                field = labels_by_norm.get(text_norm)

                if field:
                    set_if_empty(field, find_value_near_label(tag, labels_by_norm))
                    continue

                for label, candidate_field in labels_to_fields.items():
                    value = ""
                    if len(direct_text_chunks(tag)) <= 3:
                        value = split_joined_label_value(text, [label], labels_by_norm)
                    if value:
                        set_if_empty(candidate_field, value)

        def valid_price_candidate(value):
            value = clean_text(value)
            if not value or len(value) > 80:
                return False
            if any(bad in value.lower() for bad in ('whatsapp', 'call', 'click', 'seller', 'location')):
                return False
            price_re = r'(?:rs\.?|pkr)\s*[\d,.]+(?:\s*(?:lacs?|lac|crore|million|billion))?|[\d,.]+(?:\s*(?:lacs?|lac|crore|million|billion))?\s*(?:rs\.?|pkr)'
            return bool(re.search(price_re, value, re.IGNORECASE))

        def normalize_price(value):
            value = clean_text(value)
            price_re = r'(?:rs\.?|pkr)\s*[\d,.]+(?:\s*(?:lacs?|lac|crore|million|billion))?|[\d,.]+(?:\s*(?:lacs?|lac|crore|million|billion))?\s*(?:rs\.?|pkr)'
            match = re.search(price_re, value, re.IGNORECASE)
            return clean_text(match.group(0)) if match else value

        def extract_price():
            for selector in [
                {'aria-label': re.compile(r'^price$', re.IGNORECASE)},
                {'data-aut-id': re.compile(r'price', re.IGNORECASE)},
            ]:
                for tag in soup.find_all(['span', 'div', 'h1', 'h2', 'h3'], attrs=selector):
                    value = clean_text(tag.get_text(" ", strip=True) or tag.get('content'))
                    if value:
                        return normalize_price(value)

            for attrs in [
                {'property': re.compile(r'(product:)?price(:amount)?|og:price:amount', re.IGNORECASE)},
                {'name': re.compile(r'(product:)?price(:amount)?|price', re.IGNORECASE)},
                {'itemprop': re.compile(r'price', re.IGNORECASE)},
            ]:
                for tag in soup.find_all(['meta', 'span'], attrs=attrs):
                    value = clean_text(tag.get('content') or tag.get_text(" ", strip=True))
                    if value:
                        return normalize_price(value)

            price_candidates = []
            for string in soup.find_all(string=True):
                value = clean_text(string)
                if valid_price_candidate(value):
                    price_candidates.append(normalize_price(value))
            if price_candidates:
                price_candidates.sort(key=lambda item: (0 if re.search(r'^(rs\.?|pkr)\b', item, re.IGNORECASE) else 1, len(item)))
                return price_candidates[0]

            return ""

        data = {
            'url': url,
            'ad_id': url.split('-iid-')[-1] if '-iid-' in url else url.rstrip('/').split('/')[-1],
            'title': "",
            'price': "",
            'make': "",
            'model': "",
            'year': "",
            'variant': "",
            'mileage': "",
            'fuel_type': "",
            'transmission': "",
            'condition_status': "",
            'color': "",
            'number_of_owners': "",
            'car_documents': "",
            'body_type': "",
            'number_of_seats': "",
            'registration_city': "",
            'assembly': "",
            'features': "",
            'description': "",
        }

        title_h1 = soup.find('h1')
        data['title'] = clean_text(title_h1.get_text(" ", strip=True)) if title_h1 else ""

        json_objects = []
        for script in soup.find_all('script', type='application/ld+json'):
            try:
                if script.string:
                    json_objects.extend(walk_json(json.loads(script.string)))
            except Exception as e:
                print(f"JSON-LD parsing error: {e}")

        for script in soup.find_all('script', id='__NEXT_DATA__'):
            try:
                if script.string:
                    json_objects.extend(walk_json(json.loads(script.string)))
            except Exception:
                pass

        for item in json_objects:
            item_type = item.get('@type') or item.get('type')
            item_type_text = " ".join(item_type) if isinstance(item_type, list) else clean_text(item_type)
            looks_like_vehicle = 'vehicle' in item_type_text.lower() or any(key in item for key in ('fuelType', 'vehicleTransmission', 'mileageFromOdometer'))

            if looks_like_vehicle:
                set_if_empty('title', value_from_json(item, ('name',)))
                set_if_empty('price', value_from_json(item, ('offers', 'price'), ('offers', 'priceSpecification', 'price'), ('price',)))
                set_if_empty('make', value_from_json(item, ('manufacturer', 'name'), ('brand', 'name'), ('manufacturer',), ('brand',)))
                set_if_empty('model', value_from_json(item, ('model',)))
                set_if_empty('year', value_from_json(item, ('vehicleModelDate',), ('modelDate',), ('productionDate',)))
                set_if_empty('mileage', value_from_json(item, ('mileageFromOdometer', 'value'), ('mileageFromOdometer',)))
                set_if_empty('fuel_type', value_from_json(item, ('fuelType',)))
                set_if_empty('transmission', value_from_json(item, ('vehicleTransmission',)))
                set_if_empty('color', value_from_json(item, ('color',)))
                set_if_empty('body_type', value_from_json(item, ('bodyType',)))
                set_if_empty('number_of_seats', value_from_json(item, ('numberOfSeats',)))
                set_if_empty('number_of_owners', value_from_json(item, ('numberOfPreviousOwners',)))
                condition = value_from_json(item, ('offers', 'itemCondition'), ('itemCondition',))
                if condition:
                    set_if_empty('condition_status', condition.replace('https://schema.org/', '').replace('Condition', ''))

            set_if_empty('registration_city', value_from_json(item, ('registrationCity',), ('registration_city',), ('registeredIn',)))
            set_if_empty('assembly', value_from_json(item, ('assembly',), ('vehicleAssembly',)))

        set_if_empty('price', embedded_value('price'))
        set_if_empty('fuel_type', humanize_code(embedded_value('fuel_type', 'fuelType', 'petrol', 'fuel')))
        set_if_empty('registration_city', humanize_code(embedded_value('registration_city', 'registrationCity', 'registeredIn')))
        set_if_empty('assembly', humanize_code(embedded_value('assembly', 'vehicleAssembly')))

        extract_detail_pairs()

        if not data['price']:
            data['price'] = extract_price()
        else:
            data['price'] = normalize_price(data['price'])

        if data['title'] and data['make'] and data['model']:
            title_words = data['title'].split()
            variant_parts = []
            make_words = {word.lower() for word in data['make'].split()}
            model_words = {word.lower() for word in data['model'].split()}
            for word in title_words:
                word_lower = word.lower()
                if word_lower not in make_words and word_lower not in model_words and word != data['year']:
                    variant_parts.append(word)
            data['variant'] = clean_text(" ".join(variant_parts))

        features_dict = {}
        features_heading = soup.find(string=lambda text: text and clean_text(text) == 'Features')
        if features_heading and features_heading.parent:
            feat_container = features_heading.parent.parent or features_heading.parent
            for sibling in feat_container.find_all_next('div'):
                if sibling.find(string=lambda text: text and clean_text(text) == 'Description'):
                    break
                cat_span = sibling.find('span', recursive=False)
                if cat_span and clean_text(cat_span.get_text(" ", strip=True)):
                    cat_name = clean_text(cat_span.get_text(" ", strip=True))
                    if cat_name != 'Features':
                        features_dict[cat_name] = []
                        feature_container = sibling.find_next_sibling('div')
                        if feature_container:
                            for tag in feature_container.find_all(['span', 'div']):
                                feat_text = clean_text(tag.get_text(" ", strip=True))
                                if feat_text and feat_text not in features_dict[cat_name] and len(feat_text) < 30:
                                    features_dict[cat_name].append(feat_text)

        clean_features = {key: value for key, value in features_dict.items() if value}
        data['features'] = json.dumps(clean_features) if clean_features else ""

        description_heading = soup.find(string=lambda text: text and clean_text(text) == 'Description')
        if description_heading and description_heading.parent:
            desc_div = description_heading.parent.find_next_sibling('div')
            data['description'] = clean_text(desc_div.get_text(" ", strip=True)) if desc_div else ""

        for key, value in list(data.items()):
            data[key] = clean_text(value)

        return data

    def scrape_and_save(self, urls):
        import sqlalchemy.exc
        
        for i, url in enumerate(urls):
            print(f"Scraping {i+1}/{len(urls)}: {url}")
            
            # Robust ID extraction
            ad_id = url.split('-iid-')[-1] if '-iid-' in url else url.split('/')[-1]
            if not ad_id:
                print(f"Skipping {url}, invalid ID format.")
                continue
                
            # Primary check to avoid unnecessary page loads
            try:
                existing = self.db.query(CarListing).filter_by(ad_id=ad_id).first()
                target_fields = ('price', 'fuel_type', 'registration_city', 'assembly')
                has_all_target_fields = existing and all((getattr(existing, field) or '').strip() for field in target_fields)
                if has_all_target_fields:
                    print(f"Skipping {ad_id}, already securely stored in database.")
                    continue
                if existing:
                    print(f"Refreshing {ad_id}, existing database row is missing one or more target fields.")
            except sqlalchemy.exc.OperationalError:
                # If DB connection drops, try to rollback and continue
                self.db.rollback()

            max_retries = 3
            for attempt in range(max_retries):
                try:
                    self.driver.get(url)
                    self.random_delay()
                    
                    # Wait for essential content to load
                    self.wait.until(EC.presence_of_element_located((By.TAG_NAME, 'h1')))
                    
                    html = self.driver.page_source
                    car_data = self.parse_details_page(html, url)
                    
                    # Ensure AD ID is set in the data dictionary
                    car_data['ad_id'] = ad_id
                    
                    listing = CarListing(**car_data)
                    
                    # db.merge guarantees an UPSERT operation. 
                    # If it exists, it updates; if not, it inserts. Perfect deduplication.
                    self.db.merge(listing) 
                    self.db.commit()
                    print(f"Successfully Saved: {car_data['title']}")
                    break # Success, break out of retry loop
                    
                except sqlalchemy.exc.IntegrityError as e:
                    print(f"Database integrity error for {url}: {e}. Rolling back.")
                    self.db.rollback()
                    break # Don't retry DB errors
                except Exception as e:
                    print(f"Attempt {attempt + 1} failed for {url}. Error: {str(e)[:100]}...")
                    self.db.rollback()
                    if attempt == max_retries - 1:
                        print(f"Failed to scrape {url} after {max_retries} attempts.")
                    else:
                        time.sleep(2) # Brief pause before retry

    def close(self):
        self.driver.quit()
