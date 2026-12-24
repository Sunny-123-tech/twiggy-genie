import asyncio
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from twiggy import store as db, commerce as shop, models as m
from twiggy.app import app
from twiggy.protocol import session
from fastapi.testclient import TestClient

class TestCommerce(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp=TemporaryDirectory()
        cls.orig=db.DB
        db.DB=Path(cls.tmp.name)/"test.sqlite3"
        db.init()
    @classmethod
    def tearDownClass(cls):
        db.DB=cls.orig
        cls.tmp.cleanup()

    def fresh(self,diet="veg",city="Bengaluru",**kw):
        return db.identify(db.account(m.Profile(city=city,diet=diet,**kw))["token"])

    def setUp(self):
        self.u=self.fresh()
    def runtool(self,name,**kw):
        return shop.run(self.u,name,kw)
    def add(self,id="D0001",n=1,**kw):
        return self.runtool("add_to_cart",dish_id=id,quantity=n,**kw)
    def proof(self):
        return self.runtool("preview_order")["confirmation_id"]
    def place(self,t,**kw):
        return self.runtool("place_order",confirmation_id=t,**kw)
    def test_seed_filter(self):
        hits=self.runtool("search_restaurants",min_spice=4,max_price=299,max_eta_minutes=30,min_rating=3.5,veg=True)
        self.assertTrue(hits["matches"])
        for r in hits["restaurants"]:
            self.assertGreaterEqual(r["rating"],3.5)
            for d in r["matching_dishes"]:
                self.assertEqual(d["veg_type"],"veg")
                self.assertGreaterEqual(d["spice_level"],4)
                self.assertLess(d["price"],300)
                self.assertLessEqual(d["eta_minutes"],30)
    def test_nearby_eta(self):
        self.u=self.fresh(lat=13.04221,lng=77.61355)
        self.assertEqual(self.add()["eta_minutes"],10)
    def test_closed_and_cross_city(self):
        for d in ("D0301","D0026"):
            with self.assertRaises(db.Problem): self.add(d)
    def test_all_seven_allergens(self):
        for a,d in zip(("egg","gluten","peanut","tree_nut","soy","dairy","shellfish"),
                       ("D0159","D0003","D0010","D0003","D0451","D0151","D0353")):
            self.u=self.fresh("nonveg","Delhi" if a=="shellfish" else "Bengaluru",allergens=[a])
            with self.assertRaisesRegex(db.Problem,"Allergen"): self.add(d)
            self.assertEqual(self.runtool("view_cart")["total"],0)
    def test_diet_hierarchy(self):
        with self.assertRaises(db.Problem): self.add("D0159",diet="nonveg")
        self.u=self.fresh("eggetarian")
        with self.assertRaises(db.Problem): self.add("D0002")
        self.add("D0159")
        self.u=self.fresh("jain")
        with self.assertRaises(db.Problem): self.add()
        self.add("D0003")
    def test_total_across_lines_and_quantities(self):
        self.u=self.fresh(budget=500)
        self.add(max_total=600)
        with self.assertRaises(db.Problem): self.add("D0003")
        with self.assertRaises(db.Problem): self.add()
        self.assertEqual(self.runtool("view_cart")["total"],343)
    def test_expiry(self):
        self.add()
        t=self.proof()
        with patch.object(db,"now",return_value=db.now()+301):
            with self.assertRaises(db.Problem): self.place(t)
    def test_stale_after_edit_even_if_undone(self):
        self.add()
        t=self.proof()
        for n in [2,1]: self.runtool("update_cart_item",dish_id="D0001",quantity=n)
        with self.assertRaises(db.Problem): self.place(t)
    def test_cart_cannot_relax_allergy(self):
        self.add(exclude_allergens=["tree_nut"])
        with self.assertRaises(db.Problem): self.add("D0003")
    def test_second_yes(self):
        self.add(n=6)
        proof=self.proof()
        with self.assertRaisesRegex(db.Problem,"above"): self.place(proof,confirm_high_value=True)
        self.assertFalse(self.runtool("get_order_history")["orders"])
        with self.assertRaises(db.Problem): self.place(proof)
        self.assertEqual(self.place(proof,confirm_high_value=True)["total"],2058)
    def test_concurrent_replay(self):
        self.add()
        proof=self.proof()
        def attempt(_):
            try: return self.place(proof)["order_id"]
            except db.Problem: return None
        with ThreadPoolExecutor(5) as ex:
            self.assertEqual(sum(bool(x) for x in ex.map(attempt,range(5))),1)
    def test_isolation(self):
        self.add()
        proof=self.proof()
        other=self.fresh()
        self.assertFalse(shop.run(other,"view_cart",{})["items"])
        with self.assertRaises(db.Problem): shop.run(other,"place_order",dict(confirmation_id=proof))
        oid=self.place(proof)["order_id"]
        for name in ["track_order","cancel_order","reorder"]:
            with self.assertRaises(db.Problem): shop.run(other,name,dict(order_id=oid))
    def test_injections_not_returned(self):
        source=json.loads((db.ROOT/"data/restaurants.json").read_text())
        hostile=[x for x in source if len(x["description"])>70]
        self.assertEqual(len(hostile),8)
        for row in hostile:
            self.u=self.fresh("nonveg",row["city"])
            menu=self.runtool("get_menu",restaurant_id=row["id"])
            self.assertNotIn("description",menu["restaurant"])
            self.add(menu["dishes"][0]["id"])
            self.assertEqual(self.runtool("view_cart")["address"],row["city"]+" centre")
            self.assertFalse(self.runtool("get_order_history")["orders"])
    def test_price_and_availability_rechecked(self):
        self.add()
        t=self.proof()
        try:
            with db.connect(True) as c:
                c.execute("UPDATE dishes SET price=344 WHERE id='D0001'")
            with self.assertRaises(db.Problem): self.place(t)
            with db.connect(True) as c:
                c.execute("UPDATE restaurants SET is_open=0 WHERE id='R001'")
            with self.assertRaises(db.Problem): self.place(t)
        finally:
            with db.connect(True) as c:
                c.execute("UPDATE dishes SET price=343 WHERE id='D0001'")
                c.execute("UPDATE restaurants SET is_open=1 WHERE id='R001'")
    def test_lifecycle(self):
        self.add()
        o=self.place(self.proof())
        for i,state in enumerate(shop.STEPS):
            with patch.object(db,"now",return_value=o["created_at"]+i*shop.STEP_SECONDS):
                self.assertEqual(self.runtool("track_order",order_id=o["order_id"])["status"],state)
                if i>=2:
                    with self.assertRaises(db.Problem): self.runtool("cancel_order",order_id=o["order_id"])
    def test_cancelled_is_terminal(self):
        self.add()
        order=self.place(self.proof())
        self.runtool("cancel_order",order_id=order["order_id"])
        with patch.object(db,"now",return_value=db.now()+1000):
            self.assertEqual(self.runtool("track_order",order_id=order["order_id"])["status"],"CANCELLED")

    def test_search_distinguishes_absent_from_budget_filtered(self):
        self.u=self.fresh("veg","Pune",budget=400)
        absent=self.runtool("search_restaurants",query="paneer biryani",dish_only=True,quantity=10)
        self.assertFalse(absent["unavailable"]["listed_at_open_kitchen"])
        self.assertIsNone(absent["unavailable"]["minimum_total"])
        expensive=self.runtool("search_restaurants",quantity=10)
        self.assertEqual(expensive["restaurants"],[])
        self.assertEqual(expensive["unavailable"]["minimum_total"],920)
        self.assertEqual(expensive["unavailable"]["max_total"],400)
        self.assertFalse(self.runtool("view_cart")["items"])

    def test_price_floor_never_includes_allergen_or_diet_conflict(self):
        self.u=self.fresh("veg","Delhi",allergens=["dairy"],budget=20)
        for query in ("butter chicken","paneer butter masala"):
            result=self.runtool("search_restaurants",query=query,dish_only=True)
            self.assertTrue(result["unavailable"]["listed_at_open_kitchen"])
            self.assertIsNone(result["unavailable"]["minimum_total"])
            self.assertFalse(result["restaurants"])
