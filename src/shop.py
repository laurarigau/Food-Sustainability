"""Shopping list and simulated grocery delivery for the weekly plan.

From the 7 planned meals we add up the grams of each ingredient (scaled from the recipe's servings to
the number of people), turn them into supermarket packs, and price the basket. The checkout is a
DEMO: no order is sent and nothing is paid. Prices and pack sizes in data/shop_catalogue.csv are
approximate Spanish supermarket prices typed in by the team (declared, not live data).
"""
import math
import random
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

DATA = Path(__file__).resolve().parent.parent / "data"
STORE_NAME = "FreshCart"            # fictional partner supermarket used in the demo
DELIVERY_FEE = 4.90                 # euros
FREE_DELIVERY_FROM = 50.0           # euros
SLOTS = ["09:00–11:00", "11:00–13:00", "17:00–19:00", "19:00–21:00"]


def load_catalogue() -> pd.DataFrame:
    return pd.read_csv(DATA / "shop_catalogue.csv")


def shopping_list(plan: pd.DataFrame, ingredient_results: pd.DataFrame, people: int = 1) -> pd.DataFrame:
    """Grams and kg CO2e needed of each ingredient for the week, for `people` people (one meal a day)."""
    meals = plan[["recipe_id", "servings"]]
    rows = ingredient_results.merge(meals, on="recipe_id")       # a recipe twice in the plan counts twice
    factor = people / rows["servings"]
    rows = rows.assign(grams=rows["quantity_g"] * factor, co2e=rows["kg_co2e"] * factor)
    need = rows.groupby("ingredient_clean", as_index=False).agg(
        grams=("grams", "sum"), kg_co2e=("co2e", lambda s: s.sum(min_count=len(s))),
        meals=("recipe_id", "nunique"))
    return need


def build_basket(need: pd.DataFrame, catalogue: pd.DataFrame) -> pd.DataFrame:
    """One row per ingredient: product, packs to buy and price. Ingredients not sold get no product."""
    basket = need.merge(catalogue, on="ingredient_clean", how="left")
    basket["packs"] = [math.ceil(g / p) if pd.notna(p) else 0 for g, p in zip(basket["grams"], basket["pack_g"])]
    basket["cost_eur"] = (basket["packs"] * basket["price_eur"]).round(2)
    basket["aisle"] = basket["aisle"].fillna("Not available")
    return basket.sort_values(["aisle", "ingredient_clean"]).reset_index(drop=True)


def totals(basket: pd.DataFrame) -> dict:
    subtotal = round(float(basket["cost_eur"].fillna(0).sum()), 2)
    fee = 0.0 if subtotal >= FREE_DELIVERY_FROM or subtotal == 0 else DELIVERY_FEE
    return {"subtotal": subtotal, "delivery": fee, "total": round(subtotal + fee, 2)}


def delivery_days(today: date | None = None, n: int = 5) -> list[date]:
    """Next n days, starting tomorrow (no Sunday deliveries)."""
    today = today or date.today()
    days, d = [], today
    while len(days) < n:
        d += timedelta(days=1)
        if d.weekday() != 6:
            days.append(d)
    return days


def order_number(seed: int | None = None) -> str:
    return f"FC-{random.Random(seed).randint(100000, 999999)}"
