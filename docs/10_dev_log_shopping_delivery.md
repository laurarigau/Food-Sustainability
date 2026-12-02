# Dev log 10 — Added value: buy the ingredients with home delivery

**Why:** feedback from the professor: add value beyond the plan, so the user can buy the ingredients
from a supermarket and get them delivered at home.

## What was added

| Part | File | What it does |
|---|---|---|
| Catalogue | `data/shop_catalogue.csv` | One supermarket product per ingredient (48): name, pack size, price, aisle |
| Shopping list | `shop.shopping_list` | Adds up the grams of every ingredient across the 7 meals, scaled from recipe servings to the number of people (a recipe used twice counts twice) |
| Basket | `shop.build_basket`, `shop.totals` | Grams → packs to buy (rounded up), price per line, subtotal, delivery 4.90 € (free from 50 €) |
| New tab | `app.render_shop` | "🛒 Buy the ingredients": list by aisle, untick what you already have, totals + week CO₂e, delivery form (address, postcode, day, slot), simulated order confirmation |

Changing a meal in the planner updates the basket, so the user sees the effect on **both** the CO₂e and the price.

## Real vs declared

| Real | Declared / simulated |
|---|---|
| Quantities from the recipes, scaling by people, packs, CO₂e of the week | Prices and pack sizes (typed in by the team, approximate Spanish supermarket prices, not live) · the supermarket (`FreshCart`, fictional) · the order (nothing is sent or paid) |

In a real product the "Place order" step would connect to a partner supermarket's online shop; for the
course prototype it is simulated.
