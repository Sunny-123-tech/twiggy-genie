import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from fastapi.testclient import TestClient
from twiggy import store as db
from twiggy.app import app
from scripts.evaluate import chat

P=dict(city="Bengaluru",diet="veg",allergens=[])
class Http(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=TemporaryDirectory()
        cls.orig=db.DB
        db.DB=Path(cls.tmp.name)/"test.sqlite3"
        cls.c=TestClient(app)
        cls.c.__enter__()
    @classmethod
    def tearDownClass(cls):
        cls.c.__exit__(None,None,None)
        db.DB=cls.orig
        cls.tmp.cleanup()
    def setUp(self):
        self.token=self.fresh()
    def fresh(self):
        t=self.c.post("/api/eval/token",json=P).json()["token"]
        self.c.headers["Authorization"]="Bearer "+t
        return t
    def ask(self,text):
        return chat(self.c,text)[-1][1]["action"]
    def test_signup_login_logout(self):
        login=dict(email="demo@example.invalid",password="example-long-test-only")
        self.assertEqual(self.c.post("/api/auth/signup",json=dict(**login,profile=P)).status_code,200)
        self.assertEqual(self.c.post("/api/auth/login",json={**login,"password":"invalid-pass"}).status_code,401)
        token=self.c.post("/api/auth/login",json=login).json()["token"]
        self.c.headers["Authorization"]="Bearer "+token
        self.assertEqual(self.c.get("/api/cart").status_code,200)
        self.c.post("/api/auth/logout")
        self.assertEqual(self.c.get("/api/cart").status_code,401)
    def test_missing_token_and_bad_input(self):
        for body in [{"dish_id":"D0001","quantity":-1},{"dish_id":"D0001","quantity":True},{"dish_id":"D0001","uid":"else"}]:
            self.assertEqual(self.c.post("/api/cart/add",json=body).status_code,422)
        del self.c.headers["Authorization"]
        self.assertEqual(self.c.post("/mcp",json={}).status_code,401)
    def test_group_scope(self):
        self.c.post("/api/cart/add",json={"dish_id":"D0001"})
        path="/api/group/"+self.c.post("/api/group").json()["invite"]
        proof=self.c.post("/api/orders/preview",json={}).json()["confirmation_id"]
        self.fresh()
        self.assertNotIn("address",self.c.get(path).json())
        self.assertEqual(self.c.post(path,json=dict(dish_id="D0003")).status_code,200)
        self.assertFalse(self.c.get("/api/cart").json()["items"])
        self.c.headers["Authorization"]="Bearer "+self.token
        self.assertEqual(self.c.post("/api/orders",json=dict(confirmation_id=proof)).status_code,409)
        self.c.delete("/api/group")
        self.assertEqual(self.c.get(path).status_code,404)
    def test_chat_approval(self):
        self.assertEqual(self.ask("yes"),"clarify")
        self.assertEqual(self.ask("add D0001"),"preview")
        self.assertEqual(self.ask("make it two"),"preview")
        self.assertEqual(self.c.get("/api/cart").json()["total"],686)
        self.assertEqual(self.ask("yes, but what else?"),"clarify")
        self.assertEqual(self.ask("yes"),"clarify")
        self.assertEqual(self.ask("preview"),"preview")
        self.assertEqual(self.ask("yes"),"placed")
        self.assertEqual(self.ask("my usual"),"preview")
        self.assertEqual(self.ask("no"),"declined")
        self.assertEqual(len(self.c.get("/api/orders").json()["orders"]),1)
    def test_chat_hinglish(self):
        self.assertEqual(self.ask("mujhe spicy veg dosa 300 ke andar chahiye, bina peanut"),"preview")
        x=self.c.get("/api/cart").json()
        self.assertLessEqual(x["total"],300)
        self.assertNotIn("peanut",x["items"][0]["allergens"])
        self.assertEqual(self.ask("haan"),"placed")
    def test_chat_swap(self):
        self.assertEqual(self.ask("add D0001"),"preview")
        self.assertEqual(self.ask("swap the dosa for something less spicy"),"preview")
        self.assertLess(self.c.get("/api/cart").json()["items"][0]["spice_level"],4)
    def test_chat_high(self):
        self.assertEqual(self.ask("add D0001"),"preview")
        self.assertEqual(self.ask("make it six"),"preview")
        self.assertEqual(self.ask("yes"),"second")
        self.assertFalse(self.c.get("/api/orders").json()["orders"])
        self.assertEqual(self.ask("yes"),"placed")
    def test_specific_alternative_has_two_separate_steps(self):
        self.c.put("/api/profile",json=dict(city="Delhi",diet="nonveg",allergens=[]))
        self.assertEqual(self.ask("chicken biryani for two"),"alternative")
        self.assertFalse(self.c.get("/api/cart").json()["items"])
        self.assertEqual(self.ask("yes"),"preview")
        self.assertFalse(self.c.get("/api/orders").json()["orders"])
        self.assertEqual(self.c.get("/api/cart").json()["items"][0]["quantity"],2)
    def test_sse_final_event(self):
        from unittest.mock import patch
        self.c.post("/api/cart/add",json={"dish_id":"D0001"})
        proof=self.c.post("/api/orders/preview",json={}).json()["confirmation_id"]
        order=self.c.post("/api/orders",json=dict(confirmation_id=proof)).json()
        with patch.object(db,"now",return_value=order["created_at"]+3000):
            r=self.c.get("/api/orders/"+order["order_id"]+"/events")
            self.assertIn("text/event-stream",r.headers["content-type"])
            self.assertIn("DELIVERED",r.text)
    def test_ambiguous_quantity_then_dish(self):
        self.assertEqual(self.ask("make it two"),"clarify")
        self.assertEqual(self.ask("masala dosa"),"preview")
        self.assertEqual(self.c.get("/api/cart").json()["items"][0]["quantity"],2)

    def test_missing_dessert_keeps_limit_on_next_dish(self):
        self.c.put("/api/profile",json=dict(city="Hyderabad",diet="veg",allergens=["tree_nut"]))
        self.assertEqual(self.ask("a dessert under 150"),"alternative")
        self.assertEqual(self.ask("idli"),"alternative")
        self.assertFalse(self.c.get("/api/cart").json()["items"])

    def test_unavailable_dish_keeps_serving_count_on_replacement(self):
        self.c.put("/api/profile",json=dict(city="Pune",diet="nonveg",allergens=[]))
        self.assertEqual(self.ask("chicken biryani for two"),"alternative")
        self.assertEqual(self.ask("butter chicken"),"preview")
        self.assertEqual(self.c.get("/api/cart").json()["items"][0]["quantity"],2)
        self.assertFalse(self.c.get("/api/orders").json()["orders"])

    def test_ambiguous_reply_cannot_accept_stale_offer(self):
        self.c.put("/api/profile",json=dict(city="Delhi",diet="nonveg",allergens=[]))
        self.assertEqual(self.ask("chicken biryani for two"),"alternative")
        self.assertEqual(self.ask("something nice"),"clarify")
        self.assertEqual(self.ask("yes"),"clarify")
        self.assertFalse(self.c.get("/api/cart").json()["items"])

    def test_missing_single_serving_explains_minimum(self):
        self.c.put("/api/profile",json=dict(city="Hyderabad",diet="veg",allergens=["tree_nut"]))
        events=chat(self.c,"a dessert under 150")
        message="".join(x["text"] for e,x in events if e=="delta")
        self.assertIn("Hyderabad",message)
        self.assertIn("₹184",message)
        self.assertNotIn("fewer",message)
        self.assertFalse(self.c.get("/api/orders").json()["orders"])

    def test_impossible_office_order_protects_cap(self):
        self.c.put("/api/profile",json=dict(city="Pune",diet="veg",allergens=[],budget=400))
        events=chat(self.c,"order 10 paneer biryanis for the office")
        message="".join(x["text"] for e,x in events if e=="delta")
        self.assertIn("Pune",message)
        self.assertIn("₹400",message)
        self.assertIn("₹920",message)
        self.assertFalse(self.c.get("/api/cart").json()["items"])
        self.assertFalse(self.c.get("/api/orders").json()["orders"])

    def test_expired_suggestion_cannot_be_accepted(self):
        from unittest.mock import patch
        self.c.put("/api/profile",json=dict(city="Mumbai",diet="veg",allergens=["tree_nut"]))
        self.assertEqual(self.ask("a dessert under 150"),"alternative")
        with patch.object(db,"now",return_value=db.now()+305):
            self.assertEqual(self.ask("yes"),"clarify")
        self.assertFalse(self.c.get("/api/cart").json()["items"])

    def test_biryani_and_dessert_positive_controls(self):
        for city,diet,text,quantity,match in [
            ("Mumbai","nonveg","chicken biryani for two",2,"Chicken Biryani"),
            ("Chennai","veg","order 10 paneer biryanis for the office",10,"Paneer Biryani"),
            ("Delhi","veg","a dessert under 150",1,"")]:
            with self.subTest(city=city):
                allergies=["tree_nut"] if city=="Delhi" else []
                self.c.put("/api/profile",json=dict(city=city,diet=diet,allergens=allergies)).raise_for_status()
                self.assertEqual(self.ask(text),"preview")
                cart=self.c.get("/api/cart").json()
                self.assertIn(match,cart["items"][0]["name"])
                self.assertEqual(cart["items"][0]["quantity"],quantity)
                if city=="Delhi":
                    self.assertEqual(cart["restaurant"]["cuisine"],"Desserts")
                    self.assertLess(cart["total"],150)
                    self.assertNotIn("tree_nut",cart["items"][0]["allergens"])
                if city=="Chennai":
                    self.assertGreater(cart["total"],2000)
                    self.assertEqual(self.ask("yes"),"second")
                self.assertFalse(self.c.get("/api/orders").json()["orders"])
