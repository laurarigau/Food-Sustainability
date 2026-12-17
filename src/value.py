"""Carbon AND money: the added value on top of the weekly plan (dev log 11).

A chatbot can estimate the CO2e of one dish. What it cannot give is a consistent, checkable answer for a
whole week: the same numbers every time, from team-verified Agribalyse matches, with the price of the
same ingredients next to them. This module puts the two currencies side by side:

  - recipe_costs: euros per serving of every recipe, from the grams in the recipe and the price per gram
    of the supermarket product (data/shop_catalogue.csv). We price what you eat, not the packs you buy.
  - best_swaps: up to 3 replacements allowed by the planner rules that can be applied together, chosen
    by CO2e saved, with the money saved next to each. Low-carbon swaps usually also save money; when they cost more,
    the table says so.
  - per_year: the weekly change projected over 52 weeks, for the number of people.
  - search_link: a link that opens the product search of a real Spanish online supermarket.

Prices are approximate Spanish supermarket prices typed in by the team (declared, not live data).
"""
from urllib.parse import quote_plus

import pandas as pd

from planner import alternatives

WEEKS_PER_YEAR = 52

# Product search pages checked by hand on 17 Dec 2026 (they open the store's own search results).
SUPERMARKETS = {
    "Mercadona": "https://tienda.mercadona.es/search-results?query={q}",
    "Dia": "https://www.dia.es/search?q={q}",
}


def recipe_costs(ingredient_results: pd.DataFrame, catalogue: pd.DataFrame,
                 recipes: pd.DataFrame) -> pd.DataFrame:
    """recipe_id, eur_serving and priced (True when every ingredient has a price)."""
    price = catalogue.assign(eur_per_g=catalogue["price_eur"] / catalogue["pack_g"])
    rows = ingredient_results.merge(price[["ingredient_clean", "eur_per_g"]], on="ingredient_clean", how="left")
    rows["eur"] = rows["quantity_g"] * rows["eur_per_g"]
    per_recipe = rows.groupby("recipe_id").agg(eur=("eur", "sum"), priced=("eur_per_g", lambda s: s.notna().all()))
    out = recipes[["recipe_id", "servings"]].merge(per_recipe, on="recipe_id", how="left")
    out["eur_serving"] = (out["eur"] / out["servings"]).round(2)
    return out[["recipe_id", "eur_serving", "priced"]]


def add_costs(recipes: pd.DataFrame, costs: pd.DataFrame) -> pd.DataFrame:
    return recipes.drop(columns=["eur_serving", "priced"], errors="ignore").merge(costs, on="recipe_id", how="left")


def weekly_cost(plan: pd.DataFrame, people: int = 1) -> float:
    return float(plan["eur_serving"].sum() * people)


def best_swaps(plan: pd.DataFrame, recipes: pd.DataFrame, diet: str, people: int = 1, n: int = 3) -> pd.DataFrame:
    """Up to n changes that can be applied together, chosen one by one (greedy): each time the swap
    that saves the most kg CO2e on the plan with the previous swaps applied. Complete estimates only.
    Each row also gives the money saved per week (negative = costs more)."""
    from planner import swap_meal

    rows, current = [], plan.copy()
    for _ in range(n):
        best = None
        for _, meal in current.iterrows():
            if not meal["complete"] or meal["day"] in {r["day"] for r in rows}:
                continue
            options = alternatives(current, recipes, diet, meal["day"])
            options = options[options["complete"]]
            if options.empty:
                continue
            alt = options.iloc[0]                                # alternatives() sorts by CO2e
            kg = (meal["kg_co2e_serving"] - alt["kg_co2e_serving"]) * people
            if kg > 0.005 and (best is None or kg > best["kg_saved"]):
                best = {"day": meal["day"], "from_recipe": meal["recipe_name"], "to_recipe": alt["recipe_name"],
                        "to_recipe_id": alt["recipe_id"], "kg_saved": round(kg, 2),
                        "eur_saved": round((meal["eur_serving"] - alt["eur_serving"]) * people, 2)}
        if best is None:
            break
        rows.append(best)
        current = swap_meal(current, recipes, diet, best["day"], best["to_recipe_id"])
    return pd.DataFrame(rows, columns=["day", "from_recipe", "to_recipe", "to_recipe_id", "kg_saved", "eur_saved"])


def per_year(weekly_value: float) -> float:
    return weekly_value * WEEKS_PER_YEAR


def search_link(store: str, term: str) -> str:
    return SUPERMARKETS[store].format(q=quote_plus(str(term)))
