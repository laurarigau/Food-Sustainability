import streamlit as st
import pandas as pd
import seaborn as sns
import matplotlib.pyplot as plt
import random
import os
from datetime import datetime

st.set_page_config(
    page_title="A/B Test - High Income Households",
    page_icon="📊",
    layout="wide"
)

# ----------------------------
# CONFIG
# ----------------------------
RESULTS_FILE = "ab_test_results.csv"

HIGH_INCOME_GROUPS = [
    "100000 to 149999",
    "150000 to 199999",
    "200000+"
]

# ----------------------------
# HELPERS
# ----------------------------
@st.cache_data
def load_data(file):
    if file is not None:
        if file.name.endswith(".json"):
            df = pd.read_json(file)
        elif file.name.endswith(".csv"):
            df = pd.read_csv(file)
        else:
            raise ValueError("Unsupported file format. Please upload JSON or CSV.")
    else:
        df = pd.read_json("income.json")
    return df


def prepare_data(df):
    required_cols = {"region", "group", "pct"}
    missing = required_cols - set(df.columns)
    if missing:
        raise ValueError(f"Missing required columns: {missing}")

    df = df.copy()
    df["pct"] = pd.to_numeric(df["pct"], errors="coerce")
    df = df.dropna(subset=["region", "group", "pct"])

    df_high = df[df["group"].isin(HIGH_INCOME_GROUPS)].copy()

    df_region = (
        df_high.groupby("region", as_index=False)["pct"]
        .sum()
        .sort_values("pct", ascending=False)
        .reset_index(drop=True)
    )

    df_region["pct_percent"] = df_region["pct"] * 100
    return df_region


def get_correct_answer(df_region):
    return df_region.loc[df_region["pct"].idxmax(), "region"]


def save_result(user_name, chart_seen, selected_region, correct_region, is_correct):
    row = pd.DataFrame(
        [{
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "user_name": user_name,
            "chart_seen": chart_seen,
            "selected_region": selected_region,
            "correct_region": correct_region,
            "is_correct": is_correct
        }]
    )

    if os.path.exists(RESULTS_FILE):
        old = pd.read_csv(RESULTS_FILE)
        new = pd.concat([old, row], ignore_index=True)
        new.to_csv(RESULTS_FILE, index=False)
    else:
        row.to_csv(RESULTS_FILE, index=False)


def load_results():
    if os.path.exists(RESULTS_FILE):
        return pd.read_csv(RESULTS_FILE)
    return pd.DataFrame(columns=[
        "timestamp", "user_name", "chart_seen",
        "selected_region", "correct_region", "is_correct"
    ])


def plot_chart_a(df_region):
    fig, ax = plt.subplots(figsize=(8, 5))
    sns.barplot(data=df_region, x="region", y="pct_percent", ax=ax)
    ax.set_title("Chart A - High-Income Household Concentration by Region")
    ax.set_xlabel("Region")
    ax.set_ylabel("Percentage of High-Income Households")
    ax.tick_params(axis="x", rotation=20)
    plt.tight_layout()
    return fig


def plot_chart_b(df_region):
    fig, ax = plt.subplots(figsize=(7, 7))
    ax.pie(
        df_region["pct_percent"],
        labels=df_region["region"],
        autopct="%1.1f%%",
        startangle=90
    )
    ax.set_title("Chart B - Share of High-Income Households by Region")
    plt.tight_layout()
    return fig


def plot_results_summary(results_df):
    summary = (
        results_df.groupby("chart_seen", as_index=False)["is_correct"]
        .mean()
    )
    summary["accuracy_percent"] = summary["is_correct"] * 100

    fig, ax = plt.subplots(figsize=(6, 4))
    sns.barplot(data=summary, x="chart_seen", y="accuracy_percent", ax=ax)
    ax.set_title("A/B Test Results")
    ax.set_xlabel("Chart Version")
    ax.set_ylabel("Accuracy (%)")
    ax.set_ylim(0, 100)
    plt.tight_layout()
    return fig


# ----------------------------
# SIDEBAR
# ----------------------------
st.sidebar.header("Options")
uploaded_file = st.sidebar.file_uploader(
    "Upload a dataset (JSON or CSV)",
    type=["json", "csv"]
)
show_data = st.sidebar.checkbox("Show prepared data", value=False)
show_results = st.sidebar.checkbox("Show A/B test results", value=True)

# ----------------------------
# LOAD + PREPARE DATA
# ----------------------------
try:
    df = load_data(uploaded_file)
    df_region = prepare_data(df)
except Exception as e:
    st.error(f"Error loading or preparing data: {e}")
    st.stop()

correct_region = get_correct_answer(df_region)

# ----------------------------
# RANDOMIZE CHART ONCE PER SESSION
# ----------------------------
if "chart_version" not in st.session_state:
    st.session_state.chart_version = random.choice(["A", "B"])

if "submitted" not in st.session_state:
    st.session_state.submitted = False

if "last_result" not in st.session_state:
    st.session_state.last_result = None

# ----------------------------
# MAIN APP
# ----------------------------
st.title("📊 A/B Testing App: High-Income Households by Region")
st.markdown(
    """
**Business question:**  
Which regions have a higher concentration of high-income households?

This app compares two chart designs to see which one helps users answer the question more accurately.
"""
)

col1, col2 = st.columns([2, 1])

with col1:
    st.subheader("Visualization")

    if st.session_state.chart_version == "A":
        st.caption("You are seeing Chart A")
        fig = plot_chart_a(df_region)
        st.pyplot(fig)
    else:
        st.caption("You are seeing Chart B")
        fig = plot_chart_b(df_region)
        st.pyplot(fig)

with col2:
    st.subheader("Your Answer")

    user_name = st.text_input("Enter your name", value="")
    selected_region = st.selectbox(
        "Which region has the highest concentration of high-income households?",
        options=df_region["region"].tolist()
    )

    if st.button("Submit Answer"):
        is_correct = selected_region == correct_region

        save_result(
            user_name=user_name if user_name.strip() else "Anonymous",
            chart_seen=st.session_state.chart_version,
            selected_region=selected_region,
            correct_region=correct_region,
            is_correct=is_correct
        )

        st.session_state.submitted = True
        st.session_state.last_result = is_correct

    if st.session_state.submitted:
        if st.session_state.last_result:
            st.success(f"Correct! The region with the highest concentration is: {correct_region}")
        else:
            st.error(f"Incorrect. The correct answer is: {correct_region}")

        if st.button("Try Again with Another Chart"):
            st.session_state.chart_version = random.choice(["A", "B"])
            st.session_state.submitted = False
            st.session_state.last_result = None
            st.rerun()

# ----------------------------
# OPTIONAL DATA VIEW
# ----------------------------
if show_data:
    st.subheader("Prepared Data")
    st.dataframe(df_region, use_container_width=True)

# ----------------------------
# RESULTS SECTION
# ----------------------------
if show_results:
    st.subheader("A/B Test Results")
    results_df = load_results()

    if len(results_df) == 0:
        st.info("No results yet. Submit at least one answer to see the experiment results.")
    else:
        c1, c2, c3 = st.columns(3)
        c1.metric("Total responses", len(results_df))
        c2.metric("Chart A responses", int((results_df["chart_seen"] == "A").sum()))
        c3.metric("Chart B responses", int((results_df["chart_seen"] == "B").sum()))

        fig_results = plot_results_summary(results_df)
        st.pyplot(fig_results)

        st.dataframe(results_df, use_container_width=True)