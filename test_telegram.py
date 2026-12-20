import unittest
from telegram_bot import run


class TelegramTest(unittest.TestCase):
    def test_polling(self):
        sent = []
        steps = iter([(1, "/start"), (1, "خرید 1"), (1, "تأیید"),
                      (2, "لغو"), (2, "وضعیت"), (1, "وضعیت"),
                      (9, "تأیید"), (9, "تأیید")])
        ref = None

        def api(method, **params):
            nonlocal ref
            if method == "sendMessage":
                sent.append((params["chat_id"], params["text"]))
                button = params["reply_markup"]["keyboard"][0][0]["text"]
                if button.startswith("تأیید "):
                    ref = button.split()[1]
                return
            self.assertEqual(method, "getUpdates")
            user, action = next(steps)
            if ref:
                action += " " + ref
            return [{"update_id": params["offset"], "message": {
                "chat": {"type": "private", "id": user},
                "from": {"id": user}, "text": action}}]

        with self.assertRaises(StopIteration):
            run(api, 9)
        self.assertEqual(len(sent), 10)
        for i in (3, 4, 5, 9):
            self.assertIn("غیرمجاز", sent[i][1])
        self.assertIn("انتظار", sent[6][1])
        self.assertEqual([(i, u) for i, (u, t) in enumerate(sent) if "DEMO-" in t],
                         [(7, 1)])
