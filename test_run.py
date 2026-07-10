import time
from database import init_db
from scraper import OLXScraper

def main():
    print("Initializing Database for Test Run...")
    try:
        db_session = init_db()
        print("Database initialized successfully.")
    except Exception as e:
        print(f"Failed to initialize database. Ensure MySQL is running on localhost with root and no password.\nError: {e}")
        return

    print("Starting OLX Scraper (Test Mode - 5 Listings)...")
    scraper = OLXScraper(db_session)
    
    try:
        print("Gathering car listing URLs (Page 1 only)...")
        # max_pages=1 so we don't paginate forever
        urls = scraper.get_listing_urls(max_pages=1) 
        
        print(f"Found {len(urls)} URLs on page 1.")
        
        # Limit to 5 URLs for testing
        test_urls = urls[:5]
        print(f"Selecting 5 URLs to test: {test_urls}")
        
        if test_urls:
            scraper.scrape_and_save(test_urls)
            
        print("Test scraping completed! Check your MySQL database 'olx_cars_db'.")
        
    except KeyboardInterrupt:
        print("\nScraping interrupted by user.")
    except Exception as e:
        print(f"\nAn error occurred: {e}")
    finally:
        scraper.close()
        db_session.close()

if __name__ == "__main__":
    main()
