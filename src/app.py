"""Streamlit interface for the weekly meal planner.

Run from the repository root:
    pip install -r requirements.txt
    streamlit run src/app.py

Three tabs:
  - Weekly plan: 7 meals for your diet, CO2e AND cost per meal and per week, the best changes ranked by
    CO2e saved with the money saved next to them, and the yearly impact (value.py, dev log 11).
  - Buy the ingredients: shopping list in supermarket packs, links to the real product search at
    Mercadona or Dia, CSV download, and a simulated home-delivery order (dev log 10).
    Default matching "AI + team check": the LLM answers (precomputed, notebook 09) are shown next
    to the team check, so you can see what the AI got right and what the team corrected.
  - Analyse your recipe: write your own recipe (EN/ES/CA) and get its CO2e. If a local Ollama model
    is running, the AI matches new ingredients live; otherwise you choose from the closest foods.
"""
import importlib.util

import pandas as pd
import streamlit as st

from co2e import (SOURCE_CONFIRMED, SOURCE_CORRECTED, SOURCE_TEAM, ai_checked_available, get_matcher,
                  ingredient_co2e, load_recipes, recipe_co2e)
from own_recipe import RecipeAnalyser, apply_swaps, parse_recipe, parse_servings, suggest_swaps
from planner import ALLOWED_TAGS, DAYS, alternatives, plan_week, swap_meal, swap_savings, weekly_total
from shop import (FREE_DELIVERY_FROM, SLOTS, STORE_NAME, build_basket, delivery_days, load_catalogue,
                  order_number, shopping_list, totals)
from value import SUPERMARKETS, add_costs, best_swaps, per_year, recipe_costs, search_link, weekly_cost

MATCHER_LABELS = {
    "ai_checked": "AI + team check (recommended)",
    "labels": "Team-verified matches only",
    "rapidfuzz": "RapidFuzz baseline (automatic, not verified)",
    "ai": "Embedding AI (experimental, not verified)",
}
VERIFIED = {"ai_checked", "labels"}
EXAMPLE_RECIPE = """Lasaña de la abuela (4 personas)
400 g de ternera picada
12 placas de lasaña
2 cebollas
400 g tomàquet
100 g formatge parmesà
2 cucharadas de aceite de oliva
150 g quinoa"""


def ai_available() -> bool:
    return all(importlib.util.find_spec(m) is not None for m in ("faiss", "sentence_transformers"))


@st.cache_resource(show_spinner=False)
def load_data(matcher_name: str):
    """Recipes with kg CO2e per serving, and the ingredient-level matches behind them."""
    recipes, ingredients = load_recipes()
    ingredient_results = ingredient_co2e(ingredients, get_matcher(matcher_name))
    recipes = recipe_co2e(recipes, ingredient_results)
    recipes = add_costs(recipes, recipe_costs(ingredient_results, load_catalogue(), recipes))
    return recipes, ingredient_results


@st.cache_resource(show_spinner=False)
def live_ai():
    """LLM matcher on a local Ollama model, or None when Ollama is not running."""
    from llm_matching import LLMMatcher, ollama_available
    if not ollama_available():
        return None
    return LLMMatcher(provider="ollama", verify=True, fewshot=True, threshold=0.3)


@st.cache_resource(show_spinner=False)
def recipe_analyser(use_live_ai: bool):
    return RecipeAnalyser(live_ai=live_ai() if use_live_ai else None)


def fmt_kg(value) -> str:
    return "Not available" if pd.isna(value) else f"{value:.2f} kg CO₂e"


def all_complete(plan: pd.DataFrame) -> bool:
    return bool(plan["complete"].all())


st.set_page_config(page_title="Food Sustainability Meal Planner", page_icon="🥗", layout="wide")

st.title("🥗 Your Weekly Meal Planner")
st.write(
    "Create a weekly meal plan that matches your diet, explore lower-carbon alternatives "
    "and understand the estimated carbon footprint of your meals — or analyse a recipe of your own."
)

# ---------------------------------------------------------------- SIDEBAR: PREFERENCES
st.sidebar.header("Your preferences")

diet = st.sidebar.selectbox("Dietary preference", options=list(ALLOWED_TAGS), format_func=str.capitalize)

goal = st.sidebar.selectbox(
    "Planning goal",
    options=["low_carbon", "low_cost", "variety"],
    format_func=lambda x: {"variety": "More variety", "low_carbon": "Lower carbon footprint",
                           "low_cost": "Lower cost"}[x],
)

people = int(st.sidebar.number_input("Number of people", min_value=1, max_value=10, value=1, step=1))


# Use AI + team check by default when available
matcher_options = (["ai_checked"] if ai_checked_available() else []) + ["labels", "rapidfuzz"] \
    + (["ai"] if ai_available() else [])

default_matcher = "ai_checked" if "ai_checked" in matcher_options else "labels"

matcher_name = default_matcher

# Optional settings for comparing matching methods
with st.sidebar.expander("Advanced settings"):
    matcher_name = st.selectbox(
        "Ingredient matching method",
        options=matcher_options,
        index=matcher_options.index(default_matcher),
        format_func=MATCHER_LABELS.get,
    )

    if "ai_checked" not in matcher_options:
        st.caption(
            "AI + team check is unavailable: run notebook 09 "
            "to create data/ingredient_matches_llm.csv."
        )

    if matcher_name not in VERIFIED:
        st.warning(
            "Automatic matching makes mistakes (see the evaluation in the dev logs). "
            "Use it to compare methods, not to trust the CO₂e numbers."
        )


generate = st.sidebar.button("Generate my weekly plan", type="primary", width="stretch")

tab_plan, tab_shop, tab_recipe = st.tabs(["📅 Weekly plan", "🛒 Buy the ingredients", "🔍 Analyse your recipe"])

# ---------------------------------------------------------------- GENERATE A NEW WEEK
if generate:
    try:
        with st.spinner("Calculating ingredient emissions and creating your plan..."):
            recipes, ingredient_results = load_data(matcher_name)
            new_plan = plan_week(recipes, diet, goal=goal, seed=42)
        st.session_state.update(
            plan=new_plan,
            original_plan=new_plan.copy(),
            recipes=recipes,
            ingredient_results=ingredient_results,
            diet=diet,
            matcher_name=matcher_name,
        )
    except Exception as error:  # show the reason in the page instead of crashing
        tab_plan.error(f"Could not generate the plan: {error}")


def render_ai_summary(ingredient_results: pd.DataFrame) -> None:
    """What the AI did for the recipe ingredients (AI + team check only)."""
    ing = ingredient_results.drop_duplicates("ingredient_clean")
    counts = ing["source"].value_counts()
    confirmed, corrected, unsure = (int(counts.get(s, 0)) for s in (SOURCE_CONFIRMED, SOURCE_CORRECTED, SOURCE_TEAM))
    with st.expander(f"🤖 What did the AI do? It matched {confirmed} of {len(ing)} ingredients exactly "
                     f"as the team; the team corrected {corrected} and checked {unsure} where the AI was not sure."):
        st.write(
            "An LLM (Qwen 2.5 14B + a verification step, notebook 08/09) proposed an Agribalyse food for each "
            "ingredient. The team checked every proposal: the CO₂e uses the team-checked food, so the numbers "
            "are reliable, and you can see where the AI was right."
        )
        table = ing[["ingredient_clean", "source", "ai_suggestion", "agribalyse_name"]].rename(columns={
            "ingredient_clean": "Ingredient", "source": "Result", "ai_suggestion": "AI proposed",
            "agribalyse_name": "Food used for CO₂e"}).sort_values("Result")
        st.dataframe(table.fillna("—"), hide_index=True, width="stretch")


def render_plan() -> None:
    if "plan" not in st.session_state:
        st.info("Choose your preferences in the sidebar and click **Generate my weekly plan** to get started.")
        return

    plan = st.session_state["plan"]
    original_plan = st.session_state["original_plan"]
    recipes = st.session_state["recipes"]
    ingredient_results = st.session_state["ingredient_results"]
    plan_diet = st.session_state["diet"]
    plan_matcher = st.session_state["matcher_name"]
    verified = plan_matcher in VERIFIED
    show_sources = ingredient_results["source"].notna().any()

    if (diet, matcher_name) != (plan_diet, plan_matcher):
        st.info("You changed the diet or matching method. Click **Generate my weekly plan** to apply it.")

    # ------------------------------------------------------------ WEEKLY SUMMARY
    st.subheader("Your 7-day meal plan")
    st.caption(f"Diet: {plan_diet.capitalize()} | Matching: {MATCHER_LABELS[plan_matcher]} | People: {people}")

    current_total = weekly_total(plan, people)
    saved, comparable = swap_savings(original_plan, plan, people)

    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Meals planned", len(plan))
    col2.metric("Weekly CO₂e" if all_complete(plan) else "Known weekly CO₂e", f"{current_total:.2f} kg")
    col4.metric("Weekly food cost", f"{weekly_cost(plan, people):.2f} €",
                help="Price of the ingredients you eat (grams × price per gram), not of the packs you buy.")
    if comparable and abs(saved) < 0.005:
        col3.metric("Change vs original plan", "No change yet")
    elif comparable:
        # Negative = lower footprint than the original plan (shown in green)
        col3.metric("Change vs original plan", f"{-saved:+.2f} kg CO₂e",
                    delta=f"{-saved:+.2f} kg", delta_color="inverse")
    else:
        col3.metric("Change vs original plan", "Not calculated")

    if not all_complete(plan):
        st.warning(
            "Some ingredients have no confident match, so the weekly figure only includes the matched "
            "ingredients. It is a partial estimate, not the complete footprint."
        )
    if not verified:
        st.warning(
            "These numbers come from automatic matching, which is not verified by the team. "
            "Open a meal to see which Agribalyse food was used for each ingredient."
        )
    if show_sources:
        render_ai_summary(ingredient_results)
    st.divider()

    # ------------------------------------------------------------ DAILY MEALS
    for _, meal in plan.iterrows():
        with st.expander(f"{meal['day']} — {meal['recipe_name']} · {fmt_kg(meal['kg_co2e_serving'])} · "
                         f"{meal['eur_serving']:.2f} €"):
            c1, c2, c3, c4 = st.columns(4)
            c1.write(f"**Dietary category**  \n{str(meal['dietary_tag']).capitalize()}")
            c2.write(f"**Main protein**  \n{str(meal['main_protein']).capitalize()}")
            c3.write(f"**Estimated emissions per serving**  \n{fmt_kg(meal['kg_co2e_serving'])}")
            c4.write(f"**Cost per serving**  \n{meal['eur_serving']:.2f} €")

            if not meal["complete"]:
                st.warning(f"Incomplete estimate. No confident match for: {meal['uncertain_ingredients']}")
            elif verified:
                st.success("All ingredients matched with team-checked Agribalyse foods.")
            else:
                st.info("All ingredients matched automatically (not verified). Check the table below.")

            rows = ingredient_results[ingredient_results["recipe_id"] == meal["recipe_id"]]
            table = pd.DataFrame({
                "Ingredient": rows["ingredient_clean"],
                "Grams (recipe)": rows["quantity_g"],
                "Agribalyse food used": rows["agribalyse_name"].where(~rows["uncertain"], "— uncertain —"),
                "kg CO₂e (recipe)": rows["kg_co2e"].round(3),
            })
            if show_sources:
                table["Source"] = rows["source"].values
            st.dataframe(table, hide_index=True, width="stretch", column_config={"Source": None})
            st.caption(f"Recipe for {int(meal['servings'])} servings; the meal estimate is per serving.")

    st.divider()

    # ------------------------------------------------------------ BEST CHANGES (carbon + money)
    render_best_swaps(plan, recipes, plan_diet)
    st.divider()

    # ------------------------------------------------------------ REPLACE A MEAL
    st.subheader("🔄 Replace a meal")
    st.write(
        "Alternatives respect your diet and do not repeat a main protein. Only recipes with a "
        "complete estimate are offered, so the comparison is meaningful."
    )

    selected_day = st.selectbox("Which day would you like to change?", options=DAYS)
    current_meal = plan[plan["day"] == selected_day].iloc[0]
    options = alternatives(plan, recipes, plan_diet, selected_day)
    options = options[options["complete"]]

    st.write(f"Current meal: **{current_meal['recipe_name']}** ({fmt_kg(current_meal['kg_co2e_serving'])})")

    if options.empty:
        st.info("No alternative with a complete estimate is available for this day. Try another day.")
    else:
        labels = {
            f"{o['recipe_name']} — {o['kg_co2e_serving']:.2f} kg CO₂e "
            f"({o['kg_co2e_serving'] - current_meal['kg_co2e_serving']:+.2f}) · {o['eur_serving']:.2f} € "
            f"({o['eur_serving'] - current_meal['eur_serving']:+.2f} €)": o["recipe_id"]
            for _, o in options.iterrows()
        }
        choice = st.selectbox("Choose an alternative meal (lowest CO₂e first)", options=list(labels))
        if st.button("Replace meal", type="primary"):
            st.session_state["plan"] = swap_meal(plan, recipes, plan_diet, selected_day, labels[choice])
            st.rerun()

    if st.button("Reset to the original plan"):
        st.session_state["plan"] = original_plan.copy()
        st.rerun()

    st.divider()

    # ------------------------------------------------------------ IMPACT OF THE CHANGES
    st.subheader("Impact of your changes")
    changed_days = (plan.set_index("day")["recipe_id"] != original_plan.set_index("day")["recipe_id"]).sum()

    if changed_days == 0:
        st.info("You have not replaced any meal yet.")
    elif not comparable:
        st.warning("Saving not calculated: a replaced meal has an incomplete estimate.")
    elif saved > 0:
        eur = weekly_cost(original_plan, people) - weekly_cost(plan, people)
        money = (f"and **save {eur:.2f} €**" if eur > 0.005 else
                 f"and cost {abs(eur):.2f} € more" if eur < -0.005 else "at the same cost")
        st.success(
            f"Your {changed_days} change(s) reduce the estimated footprint by **{saved:.2f} kg CO₂e** "
            f"per week {money} for {people} person(s)."
        )
        y1, y2 = st.columns(2)
        y1.metric("CO₂e avoided in a year", f"{per_year(saved):.0f} kg")
        y2.metric("Money saved in a year" if eur >= 0 else "Extra cost in a year", f"{per_year(abs(eur)):.0f} €",
                  help="Over 52 weeks, with this week's prices and the same number of people.")
    elif saved < 0:
        st.info(f"Your {changed_days} change(s) increase the estimated footprint by {abs(saved):.2f} kg CO₂e.")
    else:
        st.info("Your changes do not alter the weekly estimate.")

    st.caption(
        "Estimates use Agribalyse 3.2 (kg CO₂e per kg of food) and one meal per day. "
        "A lower estimate is not proof of a real reduction in emissions."
    )


def render_best_swaps(plan: pd.DataFrame, recipes: pd.DataFrame, plan_diet: str) -> None:
    """Top 3 changes for this week, ranked by CO2e saved, with the money saved next to them."""
    st.subheader("💡 Best changes for this week")
    swaps = best_swaps(plan, recipes, plan_diet, people)
    if swaps.empty:
        st.success("Your week is already the lowest-carbon option the rules allow: no change saves CO₂e.")
        return
    st.write("The changes that save the most CO₂e (same diet rules, they can all be applied together), "
             "with what they do to your bill:")
    for k, s in swaps.iterrows():
        money = (f"save {s['eur_saved']:.2f} €" if s["eur_saved"] > 0.005 else
                 f"costs {abs(s['eur_saved']):.2f} € more" if s["eur_saved"] < -0.005 else "same cost")
        c1, c2 = st.columns([5, 1])
        c1.markdown(f"**{s['day']}:** {s['from_recipe']} → **{s['to_recipe']}** · "
                    f"−{s['kg_saved']:.2f} kg CO₂e · {money} per week")
        if k == 0 and c2.button("Apply", key=f"apply_{s['day']}_{s['to_recipe_id']}", type="primary"):
            st.session_state["plan"] = swap_meal(plan, recipes, plan_diet, s["day"], s["to_recipe_id"])
            st.rerun()
    if st.button(f"Apply all {len(swaps)}", key="apply_all_swaps"):
        new = plan
        for _, s in swaps.iterrows():
            new = swap_meal(new, recipes, plan_diet, s["day"], s["to_recipe_id"])
        st.session_state["plan"] = new
        st.rerun()
    total_kg, total_eur = swaps["kg_saved"].sum(), swaps["eur_saved"].sum()
    st.caption(f"All {len(swaps)} together: −{total_kg:.2f} kg CO₂e and "
               f"{'−' if total_eur >= 0 else '+'}{abs(total_eur):.2f} € per week — about "
               f"{per_year(total_kg):.0f} kg CO₂e a year for {people} person(s).")


def render_shop() -> None:
    """Shopping list of the current plan and a simulated order with home delivery."""
    st.subheader(f"🛒 Buy your week at {STORE_NAME}")
    st.caption(f"Demo: {STORE_NAME} is a fictional partner supermarket. No real order is sent and nothing is "
               "paid. Prices are approximate Spanish supermarket prices typed in by the team.")
    if "plan" not in st.session_state:
        st.info("First generate your weekly plan in the sidebar: the shopping list is built from it.")
        return

    plan = st.session_state["plan"]
    need = shopping_list(plan, st.session_state["ingredient_results"], people)
    basket = build_basket(need, load_catalogue())

    st.write(f"Everything you need for the **7 meals** of your plan for **{people} person(s)**, "
             "turned into supermarket packs. Untick what you already have at home.")
    store = st.radio("Find each product in your supermarket", list(SUPERMARKETS), horizontal=True,
                     help="Opens the real product search of the store's online shop in a new tab.")
    editor = pd.DataFrame({
        "Buy": True,
        "Aisle": basket["aisle"],
        "Product": basket["product_name"].fillna(basket["ingredient_clean"] + " (not sold)"),
        "Needed (g)": basket["grams"].round(0),
        "Packs": basket["packs"],
        "Price (€)": basket["cost_eur"],
        "kg CO₂e": basket["kg_co2e"].round(2),
        f"Find at {store}": [search_link(store, t) if pd.notna(t) else None for t in basket["search_es"]],
    })
    edited = st.data_editor(editor, hide_index=True, width="stretch", disabled=list(editor.columns[1:]),
                            key=f"basket_{'-'.join(plan['recipe_id'])}_{people}",
                            column_config={f"Find at {store}": st.column_config.LinkColumn(display_text="Search ↗")})
    chosen = basket[edited["Buy"].values & basket["product_name"].notna().values]
    t = totals(chosen)

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Products", int(chosen["packs"].sum()))
    c2.metric("Subtotal", f"{t['subtotal']:.2f} €")
    c3.metric("Delivery", "Free" if t["delivery"] == 0 else f"{t['delivery']:.2f} €")
    c4.metric("Food footprint of the week", f"{weekly_total(plan, people):.2f} kg CO₂e")
    eaten = float((chosen["grams"] * chosen["price_eur"] / chosen["pack_g"]).sum())
    if t["subtotal"] > 0:
        st.caption(f"Of the {t['subtotal']:.2f} € you buy, about **{eaten:.2f} €** is eaten in this week's meals; "
                   "the rest stays in your pantry (whole packs of oil, butter, spices...). Plan next week with it "
                   "to avoid food waste.")
    if 0 < t["subtotal"] < FREE_DELIVERY_FROM:
        st.caption(f"Add {FREE_DELIVERY_FROM - t['subtotal']:.2f} € more for free delivery.")
    st.caption("Tip: replacing a meat meal in the 📅 Weekly plan tab usually lowers both the CO₂e and the bill — "
               "the basket updates automatically.")

    if chosen.empty:
        st.info("Your basket is empty.")
        return

    shopping = pd.DataFrame({"Aisle": chosen["aisle"], "Product": chosen["product_name"],
                             "Packs": chosen["packs"], "Price (€)": chosen["cost_eur"],
                             f"Search at {store}": [search_link(store, t) for t in chosen["search_es"]]})
    st.download_button("⬇️ Download the shopping list (CSV)", shopping.to_csv(index=False).encode("utf-8"),
                       file_name="shopping_list.csv", mime="text/csv")

    st.divider()
    st.markdown("#### 🚚 Home delivery")
    with st.form("checkout"):
        a1, a2 = st.columns(2)
        name = a1.text_input("Name")
        address = a2.text_input("Delivery address")
        b1, b2, b3 = st.columns(3)
        postcode = b1.text_input("Postcode")
        day = b2.selectbox("Day", delivery_days(), format_func=lambda d: d.strftime("%A %d %b"))
        slot = b3.selectbox("Time slot", SLOTS)
        note = st.text_input("Note for the driver (optional)")
        paid = st.form_submit_button(f"Place order (demo) — {t['total']:.2f} €", type="primary")

    if paid:
        if not (name.strip() and address.strip() and postcode.strip().isdigit() and len(postcode.strip()) == 5):
            st.error("Write your name, an address and a 5-digit postcode.")
        else:
            st.session_state["order"] = {"number": order_number(), "name": name, "address": address,
                                         "postcode": postcode, "day": day, "slot": slot, "note": note,
                                         "total": t["total"], "items": int(chosen["packs"].sum()),
                                         "co2e": weekly_total(plan, people)}

    order = st.session_state.get("order")
    if order:
        st.success(f"✅ Order **{order['number']}** confirmed (simulated): {order['items']} products, "
                   f"**{order['total']:.2f} €**, delivered on {order['day'].strftime('%A %d %b')} "
                   f"between {order['slot']} to {order['address']}, {order['postcode']}.")
        st.caption(f"This week's meals: {order['co2e']:.2f} kg CO₂e. In a real product this step would call "
                   "the supermarket's online-shop API; here nothing leaves the app.")
        if st.button("New order"):
            del st.session_state["order"]
            st.rerun()


def render_own_recipe() -> None:
    st.subheader("Analyse your own recipe")
    st.write(
        "Write one ingredient per line, in English, Spanish or Catalan (for example `300 g merluza`, "
        "`1 kg patates`, `2 huevos` or `2 cucharadas de aceite`). We estimate its carbon footprint, "
        "compare it with the meals of the planner and show what to change to reduce it."
    )
    ai = live_ai()
    if ai is not None:
        st.caption(f"🤖 Live AI: **on** (local model `{ai.model_name}` via Ollama). New ingredients are matched "
                   "by the AI; if it is not sure, you choose.")
    else:
        st.caption("🤖 Live AI: **off**. Ingredients the team already checked are recognised automatically; "
                   "for new ones you choose from the closest Agribalyse foods. To turn the AI on, install "
                   "[Ollama](https://ollama.com) and run `ollama pull qwen2.5:7b`.")

    c1, c2 = st.columns([3, 1])
    name = c1.text_input("Recipe name", value="My recipe")
    text = st.text_area("Ingredients", value=EXAMPLE_RECIPE, height=200)
    servings = int(c2.number_input("Servings", min_value=1, max_value=20,
                                   value=parse_servings(text) or 2, step=1))

    parsed, errors = parse_recipe(text)
    if errors:
        st.warning("These lines were skipped (write a quantity first, e.g. `5 g sal`): " + "; ".join(errors))
    if parsed["estimated"].any():
        st.caption("Estimated weights (pieces or spoons; write grams to be exact): " + ", ".join(
            f"{r.ingredient} ≈ {r.quantity_g:.0f} g" for r in parsed[parsed["estimated"]].itertuples()))
    if parsed.empty:
        st.info("Add at least one ingredient with its weight.")
        return

    analyser = recipe_analyser(ai is not None)
    resolved = st.session_state.setdefault("resolved_cache", {})
    todo = [i for i in parsed["ingredient"].unique() if i not in resolved]
    if todo:
        with st.spinner(f"Matching {len(todo)} ingredient(s)..."):
            for ing in todo:
                resolved[ing] = analyser.resolve(ing)

    # Human in the loop: the user chooses the food for the ingredients nobody matched
    choices = {}
    missing = [i for i in parsed["ingredient"].unique() if resolved[i]["agribalyse_code"] is None]
    if missing:
        st.markdown("**Help us with these ingredients** — choose the closest food, or leave it out. "
                    "Your choice is remembered, so next time it is automatic:")
        for ing in missing:
            cands = analyser.candidates(ing, first=resolved[ing].get("candidate_codes"))
            opts = [None] + [c for c, _ in cands]
            names = dict(cands)
            choices[ing] = st.selectbox(
                f"“{ing}”", options=opts, key=f"pick_{ing}",
                format_func=lambda c: "— leave it out —" if c is None else names[c],
            )
            if choices[ing] and analyser.remembered.get(ing) != choices[ing]:
                analyser.remember(ing, choices[ing])
        st.caption("Tip: if the list does not fit, write the ingredient in English (e.g. `mushroom`).")

    result = analyser.co2e(parsed, choices, resolved)
    known = result["kg_co2e"].notna()
    total = float(result.loc[known, "kg_co2e"].sum())
    per_serving = total / servings

    st.divider()
    m1, m2, m3 = st.columns(3)
    m1.metric("Total CO₂e" if known.all() else "Known CO₂e", f"{total:.2f} kg")
    m2.metric("Per serving", f"{per_serving:.2f} kg")
    recipes, _ = load_data("labels")
    complete = recipes[recipes["complete"]]
    median = float(complete["kg_co2e_serving"].median())
    if known.all():
        m3.metric("vs typical planner meal", f"{per_serving - median:+.2f} kg",
                  delta=f"{(per_serving / median - 1) * 100:+.0f}%", delta_color="inverse")
    else:                                              # a partial total would look lower than it is
        m3.metric("vs typical planner meal", "—", help="Not compared: some ingredients are left out.")
        st.warning("Some ingredients are left out, so this is a partial estimate and we do not compare it "
                   "with the planner: " + ", ".join(result.loc[~known, "ingredient"]))

    table = pd.DataFrame({
        "Ingredient": result["ingredient"],
        "Grams": result["quantity_g"],
        "Agribalyse food used": result["agribalyse_name"].fillna("— left out —"),
        "How it was matched": result["source"].fillna("—"),
        "kg CO₂e": result["kg_co2e"].round(3),
    })
    st.dataframe(table, hide_index=True, width="stretch", column_config={"How it was matched": None})

    if known.any() and total > 0:
        top = result.loc[known].sort_values("kg_co2e", ascending=False).iloc[0]
        share = top["kg_co2e"] / total * 100
        of = "the footprint" if known.all() else "the known footprint"
        st.markdown(f"**Biggest contributor:** {top['ingredient']} ({share:.0f}% of {of} of {name}).")
        st.bar_chart(result.loc[known].set_index("ingredient")["kg_co2e"], horizontal=True,
                     x_label="kg CO₂e", y_label="")
        lowest = complete.sort_values("kg_co2e_serving").iloc[0]
        st.caption(f"For reference: the lowest-carbon meal in the planner is **{lowest['recipe_name']}** "
                   f"({lowest['kg_co2e_serving']:.2f} kg CO₂e per serving); the typical one is {median:.2f} kg.")
        render_swaps(result, total, servings, analyser.agb, complete=bool(known.all()))


def render_swaps(result: pd.DataFrame, total: float, servings: int, agb: pd.DataFrame,
                 complete: bool = True) -> None:
    """Lower-carbon swaps for the biggest emitters; tick them to see the new footprint."""
    st.markdown("#### 🌱 How to reduce it")
    swaps = suggest_swaps(result, agb)
    if not swaps:
        if complete:
            st.info("No high-impact ingredient (meat, fish, cheese, butter): this recipe is already low-carbon.")
        else:                                          # the missing ingredient could be the big emitter
            st.info("No high-impact ingredient among the ones we could match. Some ingredients are left out, "
                    "so we cannot say this recipe is low-carbon: choose a food for them above.")
        return
    chosen, used = [], set()
    for k, s in enumerate(swaps):
        text = (f"Use **half the {s['ingredient']}** ({s['quantity_g']:.0f} g → {s['quantity_g'] / 2:.0f} g)"
                if s["swap_to"] == "half" else
                f"Swap **{s['ingredient']}** ({s['quantity_g']:.0f} g) for **{s['swap_to']}**")
        label = f"{text}: −{s['kg_saved']:.2f} kg CO₂e (−{s['pct_of_recipe']:.0%} of the recipe)"
        if st.checkbox(label, key=f"swap_{k}_{s['ingredient']}_{s['swap_to']}",
                       disabled=s["ingredient"] in used):
            chosen.append(s)
            used.add(s["ingredient"])                  # one swap per ingredient
    if chosen:
        new_total = float(apply_swaps(result, chosen, agb)["kg_co2e"].sum())
        st.success(f"With these changes: **{new_total / servings:.2f} kg CO₂e per serving** instead of "
                   f"{total / servings:.2f} (−{(1 - new_total / total):.0%}).")
    st.caption("Swaps keep the same weight (a simplification, not a nutrition rule). "
               "Your choices of food are saved in data/user_confirmations.csv and never used to score the AI.")


with tab_plan:
    render_plan()
with tab_shop:
    render_shop()
with tab_recipe:
    render_own_recipe()
