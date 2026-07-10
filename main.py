import time
from database import init_db
from scraper import OLXScraper

def main():
    print("Initializing Database...")
    try:
        db_session = init_db()
        print("Database initialized successfully.")
    except Exception as e:
        print(f"Failed to initialize database. Ensure MySQL is running and credentials in config.py are correct.\nError: {e}")
        return

    print("Starting OLX Scraper...")
    scraper = OLXScraper(db_session)
    
    try:
        # Step 1: Gather URLs
        # You can set max_pages to limit how many list pages it scrapes (e.g., max_pages=5)
        # Leaving it None will attempt to scrape all available pages (which can take a very long time)
        print("Gathering car listing URLs...")
        urls = scraper.get_listing_urls(max_pages=None) 
        
        print(f"Total unique URLs to scrape: {len(urls)}")
        
        # Step 2: Scrape details and save to DB
        if urls:
            scraper.scrape_and_save(urls)
            
        print("Scraping completed!")
        
    except KeyboardInterrupt:
        print("\nScraping interrupted by user.")
    except Exception as e:
        print(f"\nAn error occurred: {e}")
    finally:
        scraper.close()
        db_session.close()

if __name__ == "__main__":
    main()
