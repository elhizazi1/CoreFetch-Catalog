import unittest
import price_detect as p


class PriceDetect(unittest.TestCase):
    def test_signals(self):
        self.assertEqual(p.detect('Includes in-app purchases for Pro features'),'iap')
        self.assertEqual(p.detect('No in-app purchases, no ads'),'free')
        self.assertEqual(p.detect('Buy it on Google Play, one-time purchase'),'paid')
        self.assertEqual(p.detect('Donate via PayPal'),'')
        self.assertEqual(p.detect(None,''),'')
        self.assertEqual(p.detect('```\nin-app purchases\n```'),'')
