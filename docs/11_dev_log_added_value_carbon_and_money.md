# Dev log 11 — Added value after the demo: carbon AND money, real supermarkets

**Date:** 17 December 2026 · **Author:** Carla Escassi (with Claude as coding assistant)

## Why

Feedback after the demo: "Claude could do this" — the tool has to add value beyond what a chatbot, or the
one-prompt Open Food Facts prototype shown in class, already gives. That prototype looks up **one product**
(scores, data gaps, greener swaps in the same category, an AI explanation). A chatbot can estimate the CO₂e
of **one dish**, but every answer is different and nothing is checked.

What our tool can do that they cannot: plan a **whole week** with **team-verified** Agribalyse matches,
always with the same numbers, and now put the **money** next to the carbon so the user sees that the
low-carbon choice is usually also the cheaper one.

## What was added

| Part | File | What it does |
|---|---|---|
| Cost per serving | `value.recipe_costs` | € per serving of each recipe = grams in the recipe × price per gram of the product in `data/shop_catalogue.csv` (we price what is eaten, not the packs) |
| Weekly cost + new goal | `app.py`, `planner.plan_week(goal="low_cost")` | "Weekly food cost" next to the weekly CO₂e; every meal shows kg CO₂e **and** €; new planning goal "Lower cost" |
| Best changes for this week | `value.best_swaps` | Up to 3 meal swaps (same diet rules, can be applied together) ranked by CO₂e saved, each with the € saved; "Apply" / "Apply all" |
| Yearly impact | `value.per_year` | The change of the week projected over 52 weeks, in kg CO₂e and € |
| Real supermarkets | `value.search_link`, `shop_catalogue.csv` (`search_es`) | Each product in the basket links to the real product search at **Mercadona** or **Dia** (both checked by hand on 17 Dec 2026; Carrefour's search URL only opened the home page, so it was left out) |
| Shopping list file | `app.render_shop` | Download the basket as CSV with the supermarket links |
| Pantry / waste note | `app.render_shop` | Shows how much of the basket is eaten this week vs left in the pantry (whole packs) |

## Results (team-verified matches, 1 person)

| Diet | Goal | kg CO₂e / week | € / week (eaten) |
|---|---|---:|---:|
| Omnivore | More variety | 8.01 | 9.46 |
| Omnivore | Lower carbon | 1.91 | 5.40 |
| Omnivore | Lower cost | 2.14 | 4.63 |
| Vegan | More variety | 2.73 | 6.31 |
| Vegan | Lower carbon | 2.14 | 5.94 |

"Best changes" on the omnivore *variety* week: Beef Burger → Lentil Salad (−5.56 kg, −1.96 €) and Baked
Salmon → Vegetable Stir Fry (−0.55 kg, −1.79 €): **−6.10 kg CO₂e and −3.75 € per week, about 317 kg CO₂e
and 195 € a year** for one person. In all four diets the suggested swaps lowered the bill too, except one
vegan swap (+0.25 €), which the app shows as "costs more".

## Fix in the catalogue

The recipes weigh lentils **cooked** (team label L024), but the catalogue sold **dry** lentils, so the
basket bought far more than needed. Changed to cooked lentils in a jar, 400 g drained, 0.90 € (price seen at
Mercadona online on 17 Dec 2026).

## Real vs declared

| Real | Declared / simulated |
|---|---|
| CO₂e (Agribalyse 3.2, team-verified matches), swaps, € per serving computed from the catalogue, the supermarket search links | Prices are approximate, typed in by the team (not live); FreshCart checkout is still simulated; the yearly figure assumes the same week every week |

## Tests

`tests/test_smoke.py::test_value_costs_swaps_and_links`: every recipe has a price; the suggested swaps can
all be applied together without repeating a protein; kg and € saved add up; "Lower cost" is not more
expensive than "variety"; links point to the store search. Smoke test passes.
