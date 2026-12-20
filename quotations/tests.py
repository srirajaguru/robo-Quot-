import json

from django.contrib.auth.models import User
from django.test import TestCase

from quotations.models import Category, Product, Quote, QuoteItem


class DjangoOfficeQuoteTests(TestCase):
    def login(self, username, password):
        return self.client.post(
            "/login",
            {"username": username, "password": password},
            follow=True,
        )

    def logout(self):
        return self.client.post("/logout", follow=True)

    def test_seeded_categories_and_auth_guards(self):
        res = self.client.get("/dashboard")
        self.assertEqual(res.status_code, 302)
        self.assertIn("/login", res["Location"])

        api_res = self.client.post(
            "/api/quotes",
            data=json.dumps({}),
            content_type="application/json",
        )
        self.assertEqual(api_res.status_code, 401)

        cats = list(Category.objects.order_by("sort_order").values_list("name", flat=True))
        self.assertEqual(cats, ["Camera", "Desktop", "Printer"])

    def test_end_to_end_admin_staff_discounts_and_pdf(self):
        # Login page is clean without shop contact details or images
        login_page = self.client.get("/login")
        self.assertEqual(login_page.status_code, 200)
        login_html = login_page.content.decode("utf-8")
        self.assertIn("Office Quotation Portal", login_html)
        self.assertNotIn("P. Thangadurai", login_html)
        self.assertNotIn("robomusiri@gmail.com", login_html)
        self.assertNotIn("<img", login_html)

        # Admin logs in
        res = self.login("admin", "admin123")
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"Office Quotation Dashboard", res.content)
        self.assertNotIn(b"<img", res.content)
        self.assertNotIn(b"/account", res.content)

        # Admin creates a new staff user
        res = self.client.post(
            "/admin/staff/create",
            {
                "username": "anita",
                "full_name": "Anita Rao",
                "password": "pass1234",
                "role": "staff",
            },
            follow=True,
        )
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"@anita", res.content)

        # Catalog page has NO Office PDF Header / GST section
        catalog_page = self.client.get("/admin/catalog")
        self.assertEqual(catalog_page.status_code, 200)
        self.assertNotIn(b"Office PDF Header", catalog_page.content)
        self.assertNotIn(b"GST", catalog_page.content)

        # Admin sets Printer as default category and updates product price/material/discount
        printer_cat = Category.objects.get(name="Printer")
        printer_prod = Product.objects.filter(category=printer_cat).first()

        self.client.post(f"/admin/categories/{printer_cat.id}/set-default", follow=True)
        self.client.post(
            f"/admin/products/{printer_prod.id}/update",
            {
                "category_id": str(printer_cat.id),
                "name": "Pro Laser Printer X1",
                "material": "Heavy Steel Frame + Ceramic Fuser + 500-Sheet Tray",
                "unit": "unit",
                "price": "400.00",
                "discount_percent": "10",
                "is_active": "1",
            },
            follow=True,
        )
        self.logout()

        # Staff logs in
        res = self.login("anita", "pass1234")
        self.assertEqual(res.status_code, 200)
        self.assertIn(b"Anita Rao", res.content)

        # Staff cannot access admin staff management
        denied = self.client.get("/admin/staff")
        self.assertEqual(denied.status_code, 302)

        # Staff opens Quote Builder: sees Printer default, NO GST, NO Prepared By
        builder = self.client.get("/quotes/new")
        self.assertEqual(builder.status_code, 200)
        html = builder.content.decode("utf-8")
        self.assertIn(f'"defaultCategoryId": {printer_cat.id}', html)
        self.assertIn("Heavy Steel Frame + Ceramic Fuser + 500-Sheet Tray", html)
        self.assertNotIn("GST", html)
        self.assertNotIn("Prepared By", html)

        # Staff creates quote with extra discount (10%) and per-product discount clamping (50% -> 10%)
        quote_res = self.client.post(
            "/api/quotes",
            data=json.dumps(
                {
                    "customer_name": "Acme Corp",
                    "customer_company": "Acme Industries",
                    "customer_phone": "9876543210",
                    "discount_percent": 10,
                    "status": "sent",
                    "items": [
                        {
                            "product_id": printer_prod.id,
                            "quantity": 2,
                            "unit_price": 1.00,
                            "discount_percent": 50,
                        }
                    ],
                }
            ),
            content_type="application/json",
        )
        self.assertEqual(quote_res.status_code, 200)
        quote_id = json.loads(quote_res.content)["id"]

        # 400 * 2 = 800 -> 10% product discount = 720 -> 10% extra discount = 648.00 (no GST)
        saved_quote = Quote.objects.get(id=quote_id)
        saved_item = QuoteItem.objects.get(quote=saved_quote)
        self.assertAlmostEqual(saved_item.discount_percent, 10.0, places=2)
        self.assertAlmostEqual(saved_item.line_total, 720.00, places=2)
        self.assertAlmostEqual(saved_quote.subtotal, 720.00, places=2)
        self.assertAlmostEqual(saved_quote.total_amount, 648.00, places=2)

        # Printable view shows ROBO DIGITAL COMPUTERS letterhead, INR, NO GST, NO images, and NO Prepared By
        print_res = self.client.get(f"/quotes/{quote_id}/print")
        self.assertEqual(print_res.status_code, 200)
        print_html = print_res.content.decode("utf-8")
        self.assertIn("ROBO DIGITAL COMPUTERS", print_html)
        self.assertIn("Acme Corp", print_html)
        self.assertIn("₹648.00", print_html)
        self.assertIn("Download PDF", print_html)
        self.assertNotIn("<img", print_html)
        self.assertNotIn("GST", print_html)
        sheet_html = print_html.split('<div class="quote-sheet">', 1)[1]
        self.assertNotIn("Prepared By", print_html)
        self.assertNotIn("@anita", sheet_html)
        self.assertNotIn("Anita Rao", sheet_html)

        # PDF endpoint generates real PDF
        pdf_res = self.client.get(f"/quotes/{quote_id}/pdf")
        self.assertEqual(pdf_res.status_code, 200)
        self.assertEqual(pdf_res["Content-Type"], "application/pdf")
        self.assertTrue(pdf_res.content.startswith(b"%PDF-"))
        self.logout()

        # Other staff cannot view Anita's quote
        self.login("staff1", "staff123")
        self.assertEqual(self.client.get(f"/quotes/{quote_id}/print").status_code, 302)
        self.logout()

        # Admin disables Anita and verifies login blocked
        self.login("admin", "admin123")
        anita = User.objects.get(username="anita")
        self.client.post(f"/admin/staff/{anita.id}/toggle", follow=True)
        self.logout()

        disabled_login = self.login("anita", "pass1234")
        self.assertEqual(disabled_login.status_code, 403)
        self.assertIn(b"disabled", disabled_login.content)
