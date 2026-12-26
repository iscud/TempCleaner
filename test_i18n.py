import unittest

import i18n


class TextsTest(unittest.TestCase):
    def test_every_language_is_complete(self):
        self.assertEqual(set(i18n.TEXTS), set(i18n.NAMES))
        english = i18n.TEXTS["en"]
        for code, texts in i18n.TEXTS.items():
            self.assertEqual(set(texts), set(english), code)
            for key, text in texts.items():
                self.assertEqual(i18n.placeholders(text), i18n.placeholders(english[key]),
                                 f"{code}: {key}")


if __name__ == "__main__":
    unittest.main()
