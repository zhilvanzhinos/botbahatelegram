from shop import Shop


def main():
    shop = Shop()
    print("فروشگاه آزمایشی | هیچ پرداخت واقعی انجام نمی‌شود.")
    while True:
        for i, name, price, count in shop.catalog():
            print(f"{i}) {name} | {price} اعتبار آزمایشی | موجودی {count}")
        choice = input("شماره محصول یا ۰ برای خروج > ").strip()
        if not choice.isdecimal():
            print("فقط شماره وارد کنید.")
            continue
        if len(choice) > 3:
            print("شماره نامعتبر است.")
            continue
        if int(choice) == 0:
            return
        try:
            number, name, price = shop.reserve(int(choice))
        except ValueError as error:
            print(error)
            continue
        print(f"سفارش {number} | {name} | {price} اعتبار آزمایشی")
        if input("برای تأیید پرداخت آزمایشی «بله» بنویسید. هر پاسخ دیگر لغو است > ").strip() != "بله":
            shop.cancel(number)
            print("سفارش لغو شد.")
            continue
        shop.simulate_payment(number)
        print("پرداخت آزمایشی تأیید شد.")
        print("کد آزمایشی", shop.deliver(number))


if __name__ == "__main__":
    try:
        main()
    except (EOFError, KeyboardInterrupt):
        print("\nپایان آزمایش")
