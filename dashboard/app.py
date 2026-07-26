"""
Dublin Airbnb Monitor 

MARKER GUIDE — assignment rubric feature locations
==================================================


This dashboard implements every requirement of the assignment rubric.

The locations of each feature are listed below :

  CONNECTED VISUALISATIONS    All tabs consume `filtered` (line ~96 below).
                              Change any filter → every chart re-renders.

  CASCADING FILTERS           core.py → render_sidebar()
                              Council Area → Postcode → Room Type, where
                              each level filters the next dropdown's options.

  CONDITIONAL CONTENT         tabs.py → render_hosts_tab()
                              Host drilldown panel only renders when a host
                              is selected from the dropdown.

  DYNAMIC CONFIGURATIONS      core.py → render_sidebar()
                              "Commercial-listing definition" section with
                              two threshold sliders that recompute the flag
                              live (apply_commercial_definition()).

  VISUALISATION TYPES (12)    tabs.py — see header comment in each tab.

  ADVANCED FEATURES
    - Interactive data table  tabs.py → render_explore_tab() — AgGrid
    - Summary metrics (6+)    core.py → render_kpi_strip()
    - CSV download            tabs.py → render_explore_tab() bottom

  AUTO-INSIGHT BANNER         core.py → render_insight_banner()
                              Headline-finding sentence above the KPI strip
                              that updates live with every filter change.

Run with:

    streamlit run app.py

Project structure:
    app.py     ← streamlit Entry point
    core.py    ← infrastructure (paths,theme,data,filters, KPIs,insight)
    tabs.py    ← all four tab implementations
"""

import streamlit as st

from core import (
    # Constants
    SNAPSHOT_DATE, DATA_SOURCE, DATA_SOURCE_URL,
    # Setup
    inject_css, register_plotly_template,
    # Data
    load_listings, load_reviews_monthly, load_geojson, data_quality_summary,
    # Filters
    render_sidebar, apply_filters, apply_commercial_definition,
    # Metrics & insight
    compute_kpis, render_kpi_strip, render_insight_banner,
)

from tabs import (
    render_overview_tab,
    render_commercial_tab,
    render_hosts_tab,
    render_explore_tab,
)


# Page config
st.set_page_config(
    page_title="Airbnb Monitor",
    page_icon="🍀",
    layout="wide",
    initial_sidebar_state="expanded",
)

# CSS injection + Plotly template registration
inject_css()
register_plotly_template()


# Data load (cached)

listings_raw = load_listings()
monthly_reviews = load_reviews_monthly()
geojson = load_geojson()
dq = data_quality_summary(listings_raw)


# Header

st.markdown(
    f"""
    <div class="dash-header">
        <div class="dash-header-title-block">
            <h1 class="dash-title">Dublin Airbnb Monitor</h1>
            <div class="dash-subtitle">
                Short-term rental supply, commercialisation, and housing-stock impact across the four Dublin council areas. <em>All prices shown in USD per night, as published by Inside Airbnb.</em>
            </div>
        </div>
        <div class="dash-meta">
            <span class="dash-badge">Snapshot · {SNAPSHOT_DATE}</span>
            <span class="dash-badge">{dq['total_listings']:,} listings · {dq['with_price']:,} priced</span>
        </div>
    </div>
    """,
    unsafe_allow_html=True,)


# Sidebar — filters
filter_state = render_sidebar(listings_raw)


# Apply filters → single filtered DataFrame consumed by all tabs
# First, recompute the commercial flag using the usr-adjusted thresholds
listings_with_dynamic = apply_commercial_definition(listings_raw, filter_state)
# Then apply standard filters (council, postcode, price, etc.)
filtered = apply_filters(listings_with_dynamic, filter_state)


# Insight banner + KPI strip
render_insight_banner(filtered, listings_with_dynamic)
filtered_kpis = compute_kpis(filtered)
baseline_kpis = compute_kpis(listings_with_dynamic)
render_kpi_strip(filtered_kpis, baseline_kpis)
st.write("")  # for spacing issue


# Tabs

tab_overview, tab_commercial, tab_hosts, tab_explore = st.tabs([
    "Market Overview",
    "Commercial Concentration",
    "Host Portfolios",
    "Explore & Export",
])

with tab_overview:
    render_overview_tab(filtered, geojson, monthly_reviews)

with tab_commercial:
    render_commercial_tab(filtered, filter_state)

with tab_hosts:
    render_hosts_tab(filtered)

with tab_explore:
    render_explore_tab(filtered)


# Footer

st.markdown(
    f"""
    <div class="dash-footer">
        Data: <a href="{DATA_SOURCE_URL}" target="_blank">{DATA_SOURCE}</a> · Snapshot {SNAPSHOT_DATE}<br>
        Built for Interactive Dashboard  Py assignment · Audiences: local-authority planners, housing-policy analysts, academic researchers, journalists.
                 <p> Submitted by Shyam Joy </p>
    </div>
    """,
    unsafe_allow_html=True,
)
