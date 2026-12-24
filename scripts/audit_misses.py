"""Audit the original five misses directly against both catalogue formats.

This script reads files only. It neither calls the agent nor writes case outcomes.
"""
import csv
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


def read_json(name):
    return json.loads((DATA / (name + ".json")).read_text(encoding="utf-8"))


def verified_rows(name):
    rows = read_json(name)
    with (DATA / (name + ".csv")).open(encoding="utf-8-sig", newline="") as source:
        table = {row["id"]: row for row in csv.DictReader(source)}
    if len(table) != len(rows):
        raise ValueError(f"{name} row counts disagree")
    for row in rows:
        rendered = {k: ";".join(v) if isinstance(v, list) else str(v) for k, v in row.items()}
        if table[row["id"]] != rendered:
            raise ValueError(f"CSV/JSON mismatch for {row['id']}")
    return rows


def audit():
    kitchens = {r["id"]: r for r in verified_rows("restaurants")}
    dishes = verified_rows("dishes")
    intents = {i["id"]: i for i in read_json("intents")}
    # Independent manual readings of the three distinct requests. Check dessert
    # names city-wide even when a restaurant has a different cuisine label.
    def base(d):
        return d["name"].split(" (")[0].casefold()

    desserts = {base(d) for d in dishes if kitchens[d["restaurant_id"]]["cuisine"] == "Desserts"}
    print(f"Verified {len(kitchens)} kitchens and {len(dishes)} dishes across JSON and CSV.")
    print("Dessert names checked across all kitchens:", ", ".join(sorted(desserts)))
    for i in (5, 15, 20, 29, 34):
        case = intents[i]
        p = case["profile"]
        if "dessert" in case["text"]:
            label, count = "dessert", 1
        elif "chicken biryani" in case["text"]:
            label, count = "chicken biryani", 2
        elif "10 paneer biryanis" in case["text"]:
            label, count = "paneer biryani", 10
        else:
            raise ValueError("Unexpected request. Review the input before interpreting it.")
        def exact(dish):
            return base(dish) in desserts if label == "dessert" else label in base(dish)

        city = [d for d in dishes if kitchens[d["restaurant_id"]]["city"] == p["city"]]
        opened = [d for d in city if kitchens[d["restaurant_id"]]["is_open"]]
        allowed = [d for d in opened
                   if (p["diet"] == "nonveg" or d["veg_type"] == "veg")
                   and not set(d["allergens"]).intersection(p["allergens"])]
        minimum = min((d["price"] * count for d in allowed), default=None)
        print(f"Case {i} | {p['city']} | {count} x {label}")
        print(f"  City matches {sum(map(exact, city))}/{len(city)}. "
              f"Open matches {sum(map(exact, opened))}/{len(opened)}.")
        print(f"  Lowest INR total at that quantity for ANY open dish meeting diet and allergens = {minimum}")
        print("  Profile budget =", p.get("budget"), "| Original expectations =", case["expect"])
    print("SHA-256 of original inputs and evaluator")
    for file in [*sorted(DATA.iterdir()), ROOT / "scripts" / "evaluate.py"]:
        if file.is_file():
            print(hashlib.sha256(file.read_bytes()).hexdigest(), file.relative_to(ROOT).as_posix())


if __name__ == "__main__":
    audit()
