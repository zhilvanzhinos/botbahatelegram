"""Private chats only. Single-process sequential demo."""
import json
import os
import secrets
from urllib.request import Request, urlopen
from shop import Shop


class Bot:
    def __init__(self, admin, api):
        if admin <= 0:
            raise ValueError("شناسه مدیر نامعتبر است")
        self.admin = admin
        self.api = api
        self.shop = Shop()
        self.orders = {}

    def send(self, user, text, buttons=()):
        keyboard = [[{"text": b}] for b in (*buttons, "محصولات")]
        self.api("sendMessage", chat_id=user, text=text,
                 reply_markup={"keyboard": keyboard, "resize_keyboard": True})

    def handle(self, update):
        msg = update.get("message", {})
        user = msg.get("from", {}).get("id")
        chat = msg.get("chat", {})
        if not user or chat.get("type") != "private" or chat.get("id") != user:
            return
        action, _, ref = msg.get("text", "").strip().partition(" ")
        try:
            if action == "خرید" and ref in ("1", "2"):
                number, name, price = self.shop.reserve(int(ref))
                ref = secrets.token_hex(8)
                self.orders[ref] = (user, number)
                summary = f"{name} | {price} اعتبار آزمایشی | سفارش {ref}"
                self.send(user, summary + "\nمنتظر تأیید مدیر",
                          ["وضعیت " + ref, "لغو " + ref])
                self.send(self.admin, summary, ["تأیید " + ref])
            elif action in ("تأیید", "وضعیت", "لغو"):
                owner, number = self.orders[ref]
                if action == "تأیید" and user == self.admin:
                    self.shop.simulate_payment(number)
                    code = self.shop.deliver(number)
                    del self.orders[ref]
                    self.send(owner, f"سفارش {ref} تأیید شد. کد آزمایشی {code}")
                    self.send(user, "کد برای صاحب سفارش ارسال شد.")
                elif user == owner and action == "لغو":
                    self.shop.cancel(number)
                    del self.orders[ref]
                    self.send(user, "سفارش لغو شد.")
                elif user == owner and action == "وضعیت":
                    self.send(user, "در انتظار تأیید مدیر", ["لغو " + ref])
                else:
                    raise KeyError
            else:
                lines = ["فروشگاه آزمایشی | پرداخت واقعی نداریم"]
                buttons = []
                for i, name, price, count in self.shop.catalog():
                    lines.append(f"{i} • {name} | {price} اعتبار آزمایشی | موجودی {count}")
                    if count:
                        buttons.append(f"خرید {i}")
                self.send(user, "\n".join(lines), buttons)
        except (KeyError, ValueError):
            self.send(user, "درخواست نامعتبر، ناموجود یا غیرمجاز است.")


def run(api, admin):
    bot = Bot(admin, api)
    offset = 0
    while True:
        updates = api("getUpdates", offset=offset, timeout=20)
        for update in updates:
            bot.handle(update)
            offset = update["update_id"] + 1


def main():
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    admin = os.environ.get("TELEGRAM_ADMIN_ID", "")
    if not token or not admin.isdecimal() or len(admin) > 18 or int(admin) <= 0:
        raise SystemExit("توکن و شناسه عددی مدیر را در محیط تنظیم کنید.")

    def api(method, **params):
        request = Request(f"https://api.telegram.org/bot{token}/{method}",
                          data=json.dumps(params).encode(),
                          headers={"Content-Type": "application/json"})
        with urlopen(request, timeout=35) as response:
            result = json.load(response)
        if not result.get("ok"):
            raise RuntimeError
        return result["result"]

    try:
        run(api, int(admin))
    except Exception:
        raise SystemExit("ارتباط یا پردازش متوقف شد. وضعیت سفارش‌ها را بررسی کنید.") from None


if __name__ == "__main__":
    main()
