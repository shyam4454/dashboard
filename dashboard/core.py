"""
Infrastructure layer for the Dublin Airbnb Monitor.

This single file covers below functionalities
    Paths and constants                  
    CSS + Plotly theme        
    Cached data loaders                  
    Sidebar filters and logic       
    KPI computation and strip          
    Insight banner         

Tabs (in tabs.py)--> read from this core.py file; 
"""
from __future__ import annotations
from dataclasses import dataclass, field
from pathlib import Path
from typing import List

import json
import pandas as pd
import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st


# 1. PATHS AND CONSTANTS VALUES

ROOT = Path(__file__).parent
# folder name to fetch the cleaned dataset
DATA_DIR = ROOT / "cleaned_datasets" 
STYLES_DIR = ROOT / "styles"

# Listings file:  parquet first (faster, smaller), fall back to CSV.
# Either format works —> drop in whichever the user prefers.

LISTINGS_CANDIDATES = [DATA_DIR / "listings_cleaned.parquet",DATA_DIR / "listings_cleaned.csv"]

REVIEWS_MONTHLY_PATH = DATA_DIR / "reviews_monthly_for_time_series.csv"
GEOJSON_PATH = DATA_DIR / "neighbourhoods.geojson"
CSS_PATH = STYLES_DIR / "custom.css"

# Snapshot metadata

SNAPSHOT_DATE = "16 September 2025"
DATA_SOURCE = "Inside Airbnb"
DATA_SOURCE_URL = "https://insideairbnb.com/get-the-data/"

# Column-type hints, used when loading from CSV (parquet preserves dtypes natively)

DATETIME_COLS = ["host_since", "first_review", "last_review"]
BOOL_COLS = ["host_is_superhost", "host_has_profile_pic", "host_identity_verified","instant_bookable", "has_availability", "is_commercial",]

# colour palette 
COLORS = {
    "bg":          "#faf8f5",
    "surface":     "#ffffff",
    "ink":         "#1a1d24",
    "ink_muted":   "#6b7280",
    "border":      "#e8e4dd",
    "accent":      "#c45a3d",     # primary highlight 
    "accent_soft": "#f4e4dd",
    "positive":    "#5d8b6c",     
    "neutral":     "#2c4a6e",     
    "warn":        "#d4a04a",    
}

# chart palette
CHART_PALETTE = [COLORS["accent"], COLORS["neutral"], COLORS["positive"],COLORS["warn"], "#7e6b8f", "#3f3f4e"]
# Fixed colour mapping per room type 
ROOM_TYPE_COLORS = {"Entire home/apt": COLORS["accent"],"Private room": COLORS["neutral"],"Hotel room":COLORS["warn"],"Shared room": COLORS["positive"]}


# CSS INJECTION 

def inject_css() -> None:

    """Load styles/custom.css and inject into the page via st.markdown."""

    with open(CSS_PATH) as f:
        css = f.read()
    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)


# PLOTLY THEME
def register_plotly_template() -> None:

    """
    Build and register a Plotly template that matches the editorial aesthetic.

    Once registered as default, every chart inherits:
      
    """

    template = go.layout.Template()
    template.layout = go.Layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="'IBM Plex Sans', sans-serif", size=12, color=COLORS["ink"]),
        title=dict(
            font=dict(family="Fraunces, Georgia, serif", size=16, color=COLORS["ink"]),
            x=0, xanchor="left", pad=dict(l=0, t=0, b=10),
        ),
        xaxis=dict(
            gridcolor=COLORS["border"], linecolor=COLORS["border"], zerolinecolor=COLORS["border"],
            tickfont=dict(size=11, color=COLORS["ink_muted"]),
            title=dict(font=dict(size=12, color=COLORS["ink_muted"])),
        ),
        yaxis=dict(
            gridcolor=COLORS["border"], linecolor=COLORS["border"], zerolinecolor=COLORS["border"],
            tickfont=dict(size=11, color=COLORS["ink_muted"]),
            title=dict(font=dict(size=12, color=COLORS["ink_muted"])),
        ),
        colorway=CHART_PALETTE,
        margin=dict(l=60, r=20, t=40, b=50),
        legend=dict(font=dict(size=11), bgcolor="rgba(0,0,0,0)", borderwidth=0),
        hoverlabel=dict(
            bgcolor=COLORS["ink"],
            font=dict(family="'IBM Plex Mono', monospace", size=11, color="white"),
            bordercolor=COLORS["ink"],
        ),
    )
    pio.templates["editorial"] = template
    pio.templates.default = "editorial"



# 3. DATA LOADERS  --> cached so each file is parsed once per session

@st.cache_data(show_spinner=False)
def load_listings() -> pd.DataFrame:

    """
    Load the cleaned listings file. Tries Parquet first, falls back to CSV.

    When loading from CSV the dtype conversions that Parquet preserves
    natively (datetimes, booleans) are re-applied so the rest of the app
    sees identical data regardless of source format.

    """

    source = next((p for p in LISTINGS_CANDIDATES if p.exists()), None)
    if source is None:
        raise FileNotFoundError(
            f"No listings file found. Expected one of: "
            f"{[p.name for p in LISTINGS_CANDIDATES]} in {DATA_DIR}"
        )

    # Firtst tries to check parquest file
    if source.suffix == ".parquet":
        df = pd.read_parquet(source)
    else:
        # CSV fallback
        df = pd.read_csv(source, low_memory=False)

        for col in DATETIME_COLS:
            if col in df.columns:
                df[col] = pd.to_datetime(df[col], errors="coerce")
        for col in BOOL_COLS:
            if col in df.columns and df[col].dtype == "object":
                df[col] = df[col].map({"True": True, "False": False, True: True, False: False})

    return df


@st.cache_data(show_spinner=False)

def load_reviews_monthly() -> pd.DataFrame:

    """Load the pre-aggregated monthly reviews time series csv"""

    return pd.read_csv(REVIEWS_MONTHLY_PATH, parse_dates=["month"])



# optional for choropleth map efficiency
# geojson file is obtained from inside Airbnb source

@st.cache_data(show_spinner=False)
def load_geojson() -> dict:

    """Load the council-area polygons used for the choropleth map."""

    with open(GEOJSON_PATH) as f:
        return json.load(f)


def data_quality_summary(df: pd.DataFrame) -> dict:

    """generate Summary stats shown in the header badge."""

    return {
        "total_listings": len(df),
        "with_price": int(df["price"].notna().sum()),
        "with_price_pct": float(df["price"].notna().mean() * 100),
        "with_reviews": int((df["number_of_reviews"] > 0).sum()),
       
    }


# 4. SIDEBAR FILTERS + filter logic


# Default values for every sidebar widget first-time rendering and for Reset Filters button.
WIDGET_DEFAULTS = {
    "f_council":        [],
    "f_postcode":       [],
    "f_room_type":      [],
    "f_price":          None,       
    "f_min_reviews":    0,
    "f_active_within":  9999,
    "f_superhost":      False,
    "f_comm_listings":  2,
    "f_comm_avail":     90,
}


@dataclass
class FilterState:

    """Holds every filter the user has set. Passed down to all tabs."""

    council_areas: List[str] = field(default_factory=list)
    postcodes: List[str] = field(default_factory=list)
    room_types: List[str] = field(default_factory=list)
    price_range: tuple = (0, 1000)
    min_reviews: int = 0
    superhost_only: bool = False
    active_within_days: int = 9999
    commercial_min_listings: int = 2
    commercial_min_availability: int = 90


def render_sidebar(df: pd.DataFrame) -> FilterState:
    """
    [ASSIGNMENT RUBRIC FEATURES IMPLEMENTED HERE]

      CASCADING FILTERS  — Council Area → Postcode → Room Type.
        Each lower level's options are computed from the data filtered by
        the higher level's selection (see the postcode_pool / roomtype_pool
        intermediate variables below). Pick a Council and the Postcode
        dropdown shows only postcodes within that Council, etc.

      DYNAMIC CONFIGURATIONS  — Commercial-listing definition section near
        the bottom of the sidebar exposes two threshold sliders:
            - min listings per host  (commercial_min_listings)
            - min days available     (commercial_min_availability)
        These flow into apply_commercial_definition() and recompute the
        is_commercial_dynamic flag, driving every commercial-tab chart.

    Reset: clicking the buton sets a flag in session_state on the next
    re-run this fn honours the flag by writing every widget key back
    to its default value befor the widgets render.

    """
    # Data-driven default for the price slider.
   
    price_max = max(1000, int(df["price"].quantile(0.99)) + 100)
    default_price_range = (0, price_max)
    WIDGET_DEFAULTS["f_price"] = default_price_range

    # datatype expectation for every widget key 
    expected_types = {
        "f_council":       list,
        "f_postcode":      list,
        "f_room_type":     list,
        "f_price":         tuple,   
        "f_min_reviews":   int,
        "f_active_within": int,
        "f_superhost":     bool,
        "f_comm_listings": int,
        "f_comm_avail":    int,
    }

    # Reset handler runs 1st —> before any widgets render.
    # Triggered by user clicking the Reset button on the previous run.
    if st.session_state.get("_reset_filters_flag", False):
        for key, default in WIDGET_DEFAULTS.items():
            st.session_state[key] = default
        st.session_state["_reset_filters_flag"] = False

    # First-launch 
    
    for key, expected in expected_types.items():
        current = st.session_state.get(key, None)
        needs_init = current is None or not isinstance(current, expected)

        if (not needs_init and key == "f_price"
                and not (len(current) == 2
                         and all(isinstance(v, (int, float)) for v in current))):
            needs_init = True
        if needs_init:
            st.session_state[key] = WIDGET_DEFAULTS[key]

    with st.sidebar:
        st.markdown("## Filters")
        st.caption("Refine the dataset. Charts and metrics update live.")

        # Cascade level 1: Council area 

        st.markdown("### Geography")
        council_options = sorted(df["neighbourhood_cleansed"].dropna().unique())
        council_areas = st.multiselect(
            "Council area",
            options=council_options,
            key="f_council",
            help="Select one or more Dublin council areas.",
        )

        # Cascade level 2: Postcode (filtered by council selection) 

        if council_areas:
            postcode_pool = df[df["neighbourhood_cleansed"].isin(council_areas)]
        else:
            postcode_pool = df
        postcode_options = sorted(postcode_pool["dublin_postcode"].dropna().unique())
        postcodes = st.multiselect(
            "Postcode / area",
            options=postcode_options,
            key="f_postcode",
            help="Postcode options update based on the council areas you selected.",
        )

        # Cascade level 3: Room type 

        if postcodes:
            roomtype_pool = postcode_pool[postcode_pool["dublin_postcode"].isin(postcodes)]
        else:
            roomtype_pool = postcode_pool
        roomtype_options = sorted(roomtype_pool["room_type"].dropna().unique())
        room_types = st.multiselect(
            "Room type",
            options=roomtype_options,
            key="f_room_type",
            help="Filter by listing room type.",
        )

        # Other Standard filters 

        st.markdown("### Listing attributes")

       
        price_range = st.slider(
            "Price range (USD/night)",
            min_value=0, max_value=price_max, step=10,
            key="f_price",
            help="Listings without a captured price are kept (visible in non-price views).",
        )

        min_reviews = st.slider(
            "Minimum review count",
            min_value=0, max_value=200, step=5,
            key="f_min_reviews",
            help="Hide listings with very few reviews — often new or inactive.",)

        active_within_days = st.select_slider(
            "Active within last...",
            options=[90, 180, 365, 730, 9999],
            format_func=lambda d: "Any" if d == 9999 else f"{d} days",
            key="f_active_within",
            help="Filter to listings reviewed recently — proxy for actively-let listings.",
        )

        superhost_only = st.toggle(
            "Superhosts only",
            key="f_superhost",
            help=(
                "Superhost is an Airbnb status awarded to hosts who meet strict "
                "performance criteria over 12 months: 4.8+ rating, 90%+ response "
                "rate, <1% cancellations, 10+ completed stays."
            ),
        )
        #superhost info text
        st.caption("ℹ️ A Superhost is an Airbnb-verified host with consistently high " "ratings, response rate and reliability.")

        # Dynamic configuration -> commercial-listing definition 

        st.markdown("### Commercial-listing definition")
        st.caption("These thresholds drive the commercial-flag analysis.")

        commercial_min_listings = st.slider(
            "Min. listings per host",
            min_value=1, max_value=10,
            key="f_comm_listings",
            help="Hosts operating fewer than this are treated as home-sharers, not commercial.",)
        
        commercial_min_availability = st.slider(
            "Min. days available / year",
            min_value=30, max_value=365, step=15,
            key="f_comm_avail",
            help="Listings available for fewer days are treated as occasional, not commercial.",
        )

        #  Reset button 
        st.markdown("---")
        if st.button("Reset all filters", use_container_width=True):
            st.session_state["_reset_filters_flag"] = True
            st.rerun()
        
            

    return FilterState(council_areas=council_areas,postcodes=postcodes,room_types=room_types,price_range=price_range,min_reviews=min_reviews,superhost_only=superhost_only,active_within_days=active_within_days,commercial_min_listings=commercial_min_listings,commercial_min_availability=commercial_min_availability,)


def apply_filters(df: pd.DataFrame, fs: FilterState) -> pd.DataFrame:

    """
    Apply every filter in `fs` to `df` and return the filtered copy.

    commercial thresholds are applied separately via apply_commercial_definition.
    """

    filtered = df

    if fs.council_areas:
        filtered = filtered[filtered["neighbourhood_cleansed"].isin(fs.council_areas)]
    if fs.postcodes:
        filtered = filtered[filtered["dublin_postcode"].isin(fs.postcodes)]
    if fs.room_types:
        filtered = filtered[filtered["room_type"].isin(fs.room_types)]

    # Price filter excludes priced listings outside the range, but keeps
    # listings with NaN price (still relevant for non-price views).

    if isinstance(fs.price_range, (tuple, list)) and len(fs.price_range) == 2:
        lo, hi = fs.price_range
        has_price = filtered["price"].notna()
        in_range = filtered["price"].between(lo, hi)
        filtered = filtered[(~has_price) | in_range]

    if fs.min_reviews > 0:
        filtered = filtered[filtered["number_of_reviews"] >= fs.min_reviews]

    if fs.superhost_only:
        filtered = filtered[filtered["host_is_superhost"] == True]   # noqa: E712

    if fs.active_within_days < 9999:
        # Keep recently-reviewed listings AND listings without any review
        recent = filtered["days_since_last_review"] <= fs.active_within_days
        no_reviews = filtered["days_since_last_review"].isna()
        filtered = filtered[recent | no_reviews]

    return filtered


def apply_commercial_definition(df: pd.DataFrame, fs: FilterState) -> pd.DataFrame:

    """
    Recompute the `is_commercial_dynamic` flag using the user-adjusted slide.
    The original `is_commercial` column is preserved unchanged.

    """
    df = df.copy()

    df["is_commercial_dynamic"] = (
        (df["calculated_host_listings_count"] >= fs.commercial_min_listings) &
        (df["room_type"] == "Entire home/apt") &
        (df["availability_365"] > fs.commercial_min_availability)
    )
    return df


# 5. KPI computation & strip

def compute_kpis(df: pd.DataFrame) -> dict:

    """Compute the six headline KPIs from dataFrame."""

    n = len(df)
    if n == 0:
        return {
            "total_listings": 0, "median_price": 0, "pct_entire_homes": 0,
            "pct_multi_listing_hosts": 0, "pct_commercial": 0, "total_revenue": 0,
        }

    priced = df[df["price"].notna()]
    median_price = priced["price"].median() if len(priced) > 0 else 0
    pct_entire = (df["room_type"] == "Entire home/apt").mean() * 100
    pct_multi = (df["calculated_host_listings_count"] >= 2).mean() * 100

    # Use the dynamic flag if it exists else fall back

    flag_col = "is_commercial_dynamic" if "is_commercial_dynamic" in df.columns else "is_commercial"
    pct_commercial = df[flag_col].mean() * 100
    revenue = df["estimated_revenue_l365d"].sum()

    return {"total_listings": n,"median_price": median_price,"pct_entire_homes": pct_entire,"pct_multi_listing_hosts": pct_multi,"pct_commercial": pct_commercial,"total_revenue": revenue,}


def _format_delta(value: float, baseline: float, unit: str = "%") -> str:

    """Format a comparison delta like '+12pp vs. all Dublin' or '—'."""

    if baseline == 0 or pd.isna(baseline):
        return "—"
    
    diff = value - baseline
    sign = "+" if diff >= 0 else ""
    if unit == "%":
        return f"{sign}{diff:.1f}pp vs. all Dublin"
    if unit == "$":
        return f"{sign}${diff:,.0f} vs. citywide median"
    
    return f"{sign}{diff:,.0f} vs. citywide"


def _delta_class(value: float, baseline: float) -> str:

    """Return 'up' / 'down' / '' for colouring the delta text."""

    if baseline == 0:
        return ""
    return "up" if value >= baseline else "down"


def render_kpi_strip(filtered_kpis: dict, baseline_kpis: dict) -> None:

    """
    Render the 6-card KPI strip given filtered + baseline metric dicts.

    [ASSIGNMENT RUBRIC: Summary metrics] — six metric cards displayed as a horizontal
    
    row directly below the insight banner. Each card shows the filtered
    value plus a delta comparison to the unfiltered citywide baseline.
    The cards are: listings shown, median price, % entire homes,
    % multi-listing hosts, % commercial-style, estimated annual revenue.

    """

    cards = [
        {
            "label": "Listings shown",
            "value": f"{filtered_kpis['total_listings']:,}",
            "delta": f"of {baseline_kpis['total_listings']:,} citywide",
            "cls": "",
        },
        {
            "label": "Median price",
            "value": f"${filtered_kpis['median_price']:,.0f}",
            "delta": _format_delta(filtered_kpis["median_price"], baseline_kpis["median_price"], "$"),
            "cls": _delta_class(filtered_kpis["median_price"], baseline_kpis["median_price"]),
        },
        {
            "label": "Entire home/apt",
            "value": f"{filtered_kpis['pct_entire_homes']:.0f}%",
            "delta": _format_delta(filtered_kpis["pct_entire_homes"], baseline_kpis["pct_entire_homes"]),
            "cls": _delta_class(filtered_kpis["pct_entire_homes"], baseline_kpis["pct_entire_homes"]),
        },
        {
            "label": "Multi-listing hosts",
            "value": f"{filtered_kpis['pct_multi_listing_hosts']:.0f}%",
            "delta": _format_delta(filtered_kpis["pct_multi_listing_hosts"], baseline_kpis["pct_multi_listing_hosts"]),
            "cls": _delta_class(filtered_kpis["pct_multi_listing_hosts"], baseline_kpis["pct_multi_listing_hosts"]),
        },
        {
            "label": "Commercial-style",
            "value": f"{filtered_kpis['pct_commercial']:.0f}%",
            "delta": _format_delta(filtered_kpis["pct_commercial"], baseline_kpis["pct_commercial"]),
            "cls": _delta_class(filtered_kpis["pct_commercial"], baseline_kpis["pct_commercial"]),
        },
        {
            "label": "Est. annual revenue",
            "value": f"${filtered_kpis['total_revenue']/1e6:,.1f}M",
            "delta": f"~{filtered_kpis['total_revenue']/max(filtered_kpis['total_listings'],1):,.0f}/listing",
            "cls": "",
        },
    ]

    cols = st.columns(6, gap="small")
    for col, card in zip(cols, cards):
        with col:
            st.markdown(
                f"""
                <div class="kpi-card">
                    <div class="kpi-label">{card['label']}</div>
                    <div class="kpi-value">{card['value']}</div>
                    <div class="kpi-delta {card['cls']}">{card['delta']}</div>
                </div>
                """,
                unsafe_allow_html=True,)


# insight banner

def render_insight_banner(filtered: pd.DataFrame, baseline: pd.DataFrame) -> None:

    """
    Render the headline-finding banner above the KPI strip.

    [ASSIGNMENT RUBRIC-DASHBOARD ENHANCEMENT] — auto-generates a sentence describing the
    most interesting feature of the currently-filtered subset. Updates
    live as filters change. This is the dashboard's "narrative" element
    that tells users what to notice, rather than just showing charts.
    
    """

    if len(filtered) == 0:
        st.markdown(
            """
            <div class="insight-banner">
                <span class="label">No matches</span>
                Your current filter combination returns zero listings.
                Loosen the filters in the sidebar to see results.
            </div>
            """,
            unsafe_allow_html=True,
        )
        return

    sentence = _build_insight_sentence(filtered, baseline)

    st.markdown(
        f"""
        <div class="insight-banner">
            <span class="label">Headline finding</span>
            {sentence}
        </div>
        """,
        unsafe_allow_html=True,
    )


def _build_insight_sentence(filtered: pd.DataFrame, baseline: pd.DataFrame) -> str:

    """Templated descriptive sentence about the filtered view """

    n = len(filtered)
    n_total = len(baseline)
    pct_of_total = n / n_total * 100

    top_area = filtered["neighbourhood_cleansed"].value_counts().index[0]
    top_area_pct = (filtered["neighbourhood_cleansed"] == top_area).mean() * 100
    multi_pct = (filtered["calculated_host_listings_count"] >= 2).mean() * 100

    flag = "is_commercial_dynamic" if "is_commercial_dynamic" in filtered.columns else "is_commercial"

    commercial_pct = filtered[flag].mean() * 100

    return (
        f"<strong>{n:,}</strong> listings in view ({pct_of_total:.0f}% of all Dublin), "
        f"concentrated in <strong>{top_area}</strong> ({top_area_pct:.0f}%). "
        f"<strong>{multi_pct:.0f}%</strong> are operated by multi-listing hosts, and "
        f"<strong>{commercial_pct:.0f}%</strong> meet the commercial-listing definition."
    )
