"""Named load profile 'steady': browse, add to cart, check out. Calls only the kept services."""
import random
from locust import HttpUser, task, between

PRODUCTS = ["OLJCESPC7Z", "66VCHSJNUP", "1YMWWN1N4O", "L9ECAV7KIM", "2ZYFJ3GM2N", "0PUK6V6EV0", "LS4PSXUNUM", "9SIQT8TOJO", "6E92ZMYYFZ", "HQTGWGPNH4"]

class Shopper(HttpUser):
    wait_time = between(1, 3)

    @task(4)
    def browse(self):
        self.client.get("/api/products", name="products")
        self.client.get(f"/api/products/{random.choice(PRODUCTS)}", name="product")

    @task(2)
    def add_to_cart(self):
        self.client.post("/api/cart", json={"item": {"productId": random.choice(PRODUCTS), "quantity": 1}, "userId": "load"}, name="cart add")

    @task(1)
    def checkout(self):
        uid = f"u{random.randint(1, 10000)}"
        self.client.post("/api/cart", json={"item": {"productId": random.choice(PRODUCTS), "quantity": 1}, "userId": uid}, name="cart add")
        self.client.post("/api/checkout?currencyCode=USD", json={"userId": uid, "email": "a@example.com",
            "address": {"streetAddress": "1 Main St", "city": "Pune", "state": "MH", "country": "India", "zipCode": "411001"},
            "userCurrency": "USD",
            "creditCard": {"creditCardNumber": "4432-8015-6152-0454", "creditCardExpirationMonth": 1, "creditCardExpirationYear": 2030, "creditCardCvv": 672}},
            name="checkout")
