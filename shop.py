"""Single-session offline simulation."""
from threading import Lock


class Shop:
    def __init__(self):
        self._lock = Lock()
        self._products = {
            1: ("اشتراک ماهانه آزمایشی", 10, ["DEMO-M2", "DEMO-M1"]),
            2: ("فعال‌سازی آزمایشی", 25, ["DEMO-A1"]),
        }
        self._orders = {}

    def catalog(self):
        with self._lock:
            return [(i, name, price, len(stock))
                    for i, (name, price, stock) in self._products.items()]

    def reserve(self, product):
        with self._lock:
            if product not in self._products:
                raise ValueError("محصول پیدا نشد")
            name, price, stock = self._products[product]
            if not stock:
                raise ValueError("موجودی تمام شده است")
            number = len(self._orders) + 1
            self._orders[number] = [product, stock.pop(), "pending"]
            return number, name, price

    def _order(self, number, expected):
        order = self._orders.get(number)
        if not order or order[2] != expected:
            raise ValueError("وضعیت سفارش اجازه این عملیات را نمی‌دهد")
        return order

    def simulate_payment(self, number):
        with self._lock:
            self._order(number, "pending")[2] = "paid"

    def cancel(self, number):
        with self._lock:
            order = self._order(number, "pending")
            self._products[order[0]][2].append(order[1])
            order[1:] = [None, "cancelled"]

    def deliver(self, number):
        with self._lock:
            order = self._order(number, "paid")
            code = order[1]
            order[1:] = [None, "delivered"]
            return code
