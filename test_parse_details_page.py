import unittest

from scraper import OLXScraper


class ParseDetailsPageTests(unittest.TestCase):
    def parse(self, html):
        scraper = OLXScraper.__new__(OLXScraper)
        return scraper.parse_details_page(html, "https://www.olx.com.pk/item/test-car-iid-123456789")

    def test_extracts_nested_details_grid_and_aria_price(self):
        html = """
        <html>
          <body>
            <h1>Toyota Corolla GLI 2018</h1>
            <span aria-label="Price">Rs 4,250,000</span>
            <section>
              <h2>Details</h2>
              <div class="grid">
                <div><div><span>Registration city</span></div><div><span>Lahore</span></div></div>
                <div><div><span>Assembly</span></div><div><span>Local</span></div></div>
                <div><div><span>Fuel Type</span></div><div><span>Petrol</span></div></div>
              </div>
            </section>
          </body>
        </html>
        """

        data = self.parse(html)

        self.assertEqual(data["price"], "Rs 4,250,000")
        self.assertEqual(data["registration_city"], "Lahore")
        self.assertEqual(data["assembly"], "Local")
        self.assertEqual(data["fuel_type"], "Petrol")
        self.assertNotIn("city", data)

    def test_extracts_joined_label_value_text_and_json_ld_price(self):
        html = """
        <html>
          <head>
            <script type="application/ld+json">
              {
                "@type": "Vehicle",
                "name": "Honda Civic 2020",
                "fuelType": "Hybrid",
                "offers": {"price": "6800000"}
              }
            </script>
          </head>
          <body>
            <div>Registration city: Islamabad</div>
            <div>Assembly Imported</div>
          </body>
        </html>
        """

        data = self.parse(html)

        self.assertEqual(data["price"], "6800000")
        self.assertEqual(data["registration_city"], "Islamabad")
        self.assertEqual(data["assembly"], "Imported")
        self.assertEqual(data["fuel_type"], "Hybrid")

    def test_uses_short_price_candidate_without_seller_noise(self):
        html = """
        <html>
          <body>
            <h1>Suzuki Alto 2022</h1>
            <div>Call seller for details. Price is fair.</div>
            <div>Rs 2,850,000</div>
            <div><span>Fuel</span><span>Petrol</span></div>
            <div><span>Registered In</span><span>Karachi</span></div>
            <div><span>Assembly</span><span>Local</span></div>
          </body>
        </html>
        """

        data = self.parse(html)

        self.assertEqual(data["price"], "Rs 2,850,000")
        self.assertEqual(data["registration_city"], "Karachi")
        self.assertEqual(data["assembly"], "Local")
        self.assertEqual(data["fuel_type"], "Petrol")

    def test_preserves_lacs_price_format(self):
        html = """
        <html>
          <body>
            <h1>Daihatsu Mira 2021</h1>
            <div>Rs 32.90 Lacs</div>
            <div><span>Fuel Type</span><span>Petrol</span></div>
            <div><span>Registration city</span><span>Un-Registered</span></div>
            <div><span>Assembly</span><span>Imported</span></div>
          </body>
        </html>
        """

        data = self.parse(html)

        self.assertEqual(data["price"], "Rs 32.90 Lacs")
        self.assertEqual(data["registration_city"], "Un-Registered")
        self.assertEqual(data["assembly"], "Imported")
        self.assertEqual(data["fuel_type"], "Petrol")

    def test_extracts_registration_and_assembly_from_embedded_state(self):
        html = """
        <html>
          <body>
            <h1>Suzuki Alto 2024</h1>
            <script>
              window.state = {"items":{"elements":{"111":{"price":2750000,"petrol":"petrol","assembly":"local","registration_city":"karachi"}}}};
            </script>
          </body>
        </html>
        """

        data = self.parse(html)

        self.assertEqual(data["price"], "2750000")
        self.assertEqual(data["registration_city"], "Karachi")
        self.assertEqual(data["assembly"], "Local")
        self.assertEqual(data["fuel_type"], "Petrol")


if __name__ == "__main__":
    unittest.main()
