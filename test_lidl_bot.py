import unittest

import lidl_bot as bot


def product(**kw):
    return {"code": "1", "name": "PARKSIDE Alat", "url": "https://x/p1", "price": 1999,
            "old_price": None, "note": "", "start": 1798412400, "end": 1798671599, **kw}


class BotTest(unittest.TestCase):
    def test_brand(self):
        self.assertTrue(bot.brand_matches("PARKSIDE PERFORMANCE", "parkside"))
        self.assertFalse(bot.brand_matches("LUPILU × PARKSIDE", "PARKSIDE"))

    def test_price(self):
        self.assertEqual(bot.format_price(6499), "6.499 din")
        self.assertEqual(bot.format_price(999.99), "999,99 din")

    def test_dates_in_belgrade_time(self):
        self.assertEqual(bot.format_dates(1798412400, 1798671599),
                         "od 28.12.2026. do 30.12.2026.")
        self.assertEqual(bot.format_dates(1798585200, 1798671599), "samo 30.12.2026.")
        self.assertIn("kraj nije naveden", bot.format_dates(1798412400, None))

    def test_lidl_plus_only_price(self):
        p = bot.parse_product({
            "productId": 1, "fullTitle": "A", "canonicalPath": "/p/a/p1", "price": {},
            "regionsPrices": {"1": {"currentLidlPlusPrice": {
                "price": {"price": 6499, "oldPrice": 6999}}}}})
        self.assertIn("6.499 din</b> uz Lidl Plus (redovno 6.999 din)",
                      bot.format_product(p))

    def test_select_new_skips_sent_and_expired(self):
        now = 1798500000
        sent, expired = product(code="2"), product(code="3", end=now - 1)
        new = bot.select_new([product(), sent, expired], {bot.offer_key(sent): 1}, now)
        self.assertEqual([p["code"] for p in new], ["1"])

    def test_messages_respect_limits_and_keep_everything(self):
        messages = bot.build_messages([product(code=str(i)) for i in range(150)])
        self.assertEqual(sum(len(b) for _, b in messages), 150)
        for text, batch in messages:
            self.assertLessEqual(len(text), bot.MAX_CHARS)
            self.assertLessEqual(len(batch), bot.MAX_ITEMS)


if __name__ == "__main__":
    unittest.main()
