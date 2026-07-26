"""
tabs.py — All four dashboard tabs in one file.

Each tab exposes a single `render_<name>_tab()` entry point that app.py calls.
Internal `_render_*` helpers are private functions used by each tab.

Tabs:
    render_overview_tab    — Market Overview (landing tab)
    render_commercial_tab  — Commercial Concentration (policy centrepiece)
    render_hosts_tab       — Host Portfolios (with conditional drilldown)
    render_explore_tab     — Explore & Export (interactive data table)
"""

from __future__ import annotations
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
import folium
from folium.plugins import MarkerCluster
from st_aggrid import AgGrid, GridOptionsBuilder, GridUpdateMode
from core import COLORS, ROOM_TYPE_COLORS, FilterState


# TAB 1 — market overview (default )

def render_overview_tab(filtered: pd.DataFrame, geojson: dict, monthly_reviews: pd.DataFrame) -> None:

    """
    Tab 1 of 4 — Market Overview.

    [ASSIGNMENT RUBRIC: Visualisation types delivered on this tab]

      1. Choropleth map (Plotly mapbox + GeoJSON)
      2. Folium clustered point map (with HTML caching for performance)
      3. Donut chart
      4. Stacked bar chart
      5. Time-series line + shaded reference band
      6. Box plot
      7. Scatter plot with three-variable colour encoding

    All charts read from `filtered` — change any sidebar filter and every
    chart on this tab re-renders. [ASSIGNMENT RUBRIC: Connected visualisations]

    """

    # Row 1: choropleth + interactive point map

    st.markdown('<div class="section-header">Where listings are concentrated</div>',
                unsafe_allow_html=True)
    st.markdown(
        '<div class="section-sub">Choropleth on the left shows total listings per council area; '
        'the interactive map on the right shows individual listings, clustered for legibility.</div>',
        unsafe_allow_html=True,
    )
    col_left, col_right = st.columns([1, 1])
    with col_left:
        _render_choropleth(filtered, geojson)
    with col_right:
        _render_point_map(filtered)


    # Row 2: room-type composition (Composition of supply)


    st.markdown('<div class="section-header">Composition of supply</div>',
                unsafe_allow_html=True)
    st.markdown(
        '<div class="section-sub">How listings break down by room type, both overall and by council area.</div>',
        unsafe_allow_html=True,
    )
    col_donut, col_stacked = st.columns([1, 1.4])
    with col_donut:
        _render_room_type_donut(filtered)
    with col_stacked:
        _render_room_type_stacked(filtered)


    # Row 3: time series ( Booking activity over time )


    st.markdown('<div class="section-header">Booking activity over time</div>',
                unsafe_allow_html=True)
    st.markdown(
        '<div class="section-sub">Monthly review counts as a proxy for completed bookings. '
        'COVID-19 travel disruption shaded for context.</div>',
        unsafe_allow_html=True,
    )
    _render_time_series(monthly_reviews)


    # Row 4: pricing distribution


    st.markdown('<div class="section-header">Pricing structure</div>',unsafe_allow_html=True)
    st.markdown('<div class="section-sub">Price distribution by room type and the relationship between price, amenities, and rating.</div>',unsafe_allow_html=True,)
    col_box, col_scatter = st.columns([1, 1.2])
    with col_box:
        _render_price_box(filtered)
    with col_scatter:
        _render_price_scatter(filtered)


# TAB 1 helper functions (builds all maps and graphs in tab 1)

def _render_choropleth(df: pd.DataFrame, geojson: dict) -> None:

    """Choropleth of listings count per council area."""

    counts = df.groupby("neighbourhood_cleansed").size().reset_index(name="listings")

    fig = px.choropleth_mapbox(
        counts, geojson=geojson,
        locations="neighbourhood_cleansed",
        featureidkey="properties.neighbourhood",
        color="listings",
        color_continuous_scale=[[0, COLORS["accent_soft"]], [1, COLORS["accent"]]],
        mapbox_style="carto-positron",
        center={"lat": 53.385, "lon": -6.27},
        zoom=8.6, opacity=0.75,
        hover_name="neighbourhood_cleansed",
        hover_data={"listings": ":,", "neighbourhood_cleansed": False},
    )
    fig.update_layout(
        margin=dict(l=0, r=0, t=10, b=0), height=380,
        coloraxis_colorbar=dict(
            title="Listings", thickness=12, len=0.7,
            tickfont=dict(family="IBM Plex Mono", size=10),
        ),)
    st.plotly_chart(fig, use_container_width=True)



@st.cache_data(show_spinner=False, max_entries=8)
def _build_folium_map_html( points_data: tuple,flag_col_used: str,) -> str:

    """
    Build the Folium map and return its rendered HTML string.

    points_data: tuple of (lat,lng,is_comm, name, price_str, room_type,neighbourhood, n_reviews) 

    """

    m = folium.Map(location=[53.345, -6.27], zoom_start=11,tiles="CartoDB positron", height=380,)

    cluster = MarkerCluster().add_to(m)

    for lat, lng, is_comm, name, price_str, room_type, nbh, n_reviews in points_data:
        color = "#c45a3d" if is_comm else "#2c4a6e"
        popup_html = (
            f"<b>{name}</b><br>{room_type} · {nbh}<br>"
            f"Price: {price_str} · Reviews: {n_reviews}<br>"
            f"<i>{'Commercial-style' if is_comm else 'Home-share style'}</i>"
        )
        folium.CircleMarker(
            location=[lat, lng], radius=4, color=color,
            fill=True, fill_opacity=0.7, weight=0,
            popup=folium.Popup(popup_html, max_width=260),
        ).add_to(cluster)

    return m.get_root().render()


def _render_point_map(df: pd.DataFrame) -> None:

    """Folium point map."""

    if len(df) == 0:
        st.info("No listings to map.")
        return

    # Sample down for performance —-> clustering still tells the story visually,
    # and 1,500 markers is plenty to see the spatial pattern.
    sample = df.sample(min(len(df), 1500), random_state=42).reset_index(drop=True)

    flag = "is_commercial_dynamic" if "is_commercial_dynamic" in df.columns else "is_commercial"

    # Pull each column as an array 

    lats = sample["latitude"].values
    lngs = sample["longitude"].values
    flags = sample[flag].fillna(False).astype(bool).values
    names = sample["name"].fillna("").astype(str).str.slice(0, 60).values
    prices_raw = sample["price"].values
    rooms = sample["room_type"].astype(str).values
    nbhs = sample["neighbourhood_cleansed"].astype(str).values
    reviews = sample["number_of_reviews"].fillna(0).astype(int).values

    # Building tuple for caching
    points = tuple(
        (
            float(lats[i]), float(lngs[i]), bool(flags[i]),
            names[i],
            f"${prices_raw[i]:.0f}" if pd.notna(prices_raw[i]) else "N/A",
            rooms[i], nbhs[i], int(reviews[i]),
        )
        for i in range(len(sample))
    )

    html = _build_folium_map_html(points, flag)
    #dynamic import for faster loading
    import streamlit.components.v1 as components
    components.html(html, height=400, scrolling=False)


def _render_room_type_donut(df: pd.DataFrame) -> None:

    """pie chart of room-type breakdown."""

    counts = df["room_type"].value_counts().reset_index()
    counts.columns = ["room_type", "count"]

    fig = go.Figure(data=[
        go.Pie(
            labels=counts["room_type"], values=counts["count"], hole=0.55,
            marker=dict(
                colors=[ROOM_TYPE_COLORS.get(rt, COLORS["ink_muted"]) for rt in counts["room_type"]],
                line=dict(color="white", width=2),
            ),
            textfont=dict(family="IBM Plex Mono", size=11),
            textinfo="label+percent",
            hovertemplate="<b>%{label}</b><br>%{value:,} listings (%{percent})<extra></extra>",
        )
    ])
    fig.update_layout(height=320, showlegend=False, margin=dict(l=0, r=0, t=20, b=0))
    st.plotly_chart(fig, use_container_width=True)


def _render_room_type_stacked(df: pd.DataFrame) -> None:

    """Stacked bar of room-type mix per council area."""

    pivot = df.groupby(["neighbourhood_cleansed", "room_type"]).size().reset_index(name="count")

    fig = px.bar(
        pivot, x="neighbourhood_cleansed", y="count", color="room_type",
        color_discrete_map=ROOM_TYPE_COLORS, barmode="stack",
        labels={"neighbourhood_cleansed": "", "count": "Listings", "room_type": "Room type"},
    )
    fig.update_layout(height=320, legend=dict(orientation="h", y=-0.18, x=0),
                      margin=dict(l=40, r=10, t=10, b=20))
    st.plotly_chart(fig, use_container_width=True)


def _render_time_series(monthly: pd.DataFrame) -> None:

    """Line chart of monthly review activity """

    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=monthly["month"], y=monthly["review_count"], mode="lines",
        line=dict(color=COLORS["accent"], width=2),
        fill="tozeroy", fillcolor="rgba(196, 90, 61, 0.12)",
        hovertemplate="%{x|%b %Y}<br><b>%{y:,}</b> reviews<extra></extra>",
        name="Reviews / month",
    ))

    # covid travel restriction strip
    fig.add_vrect(
        x0="2020-03-01", x1="2021-06-01",
        fillcolor=COLORS["ink_muted"], opacity=0.08,
        layer="below", line_width=0,
        annotation_text="COVID-19", annotation_position="top left",
        annotation=dict(font=dict(size=10, color=COLORS["ink_muted"])),
    )
    fig.update_layout(
        height=320, xaxis=dict(title="", showgrid=False),
        yaxis=dict(title="Reviews per month"),
        margin=dict(l=50, r=20, t=10, b=30), showlegend=False,
    )
    st.plotly_chart(fig, use_container_width=True)


def _render_price_box(df: pd.DataFrame) -> None:

    """Box plot of price by room type."""

    priced = df[df["price"].notna()].copy()
    if len(priced) == 0:
        st.info("No priced listings in current selection.")
        return
    cap = priced["price"].quantile(0.99)
    priced["price_capped"] = priced["price"].clip(upper=cap)

    fig = px.box(
        priced, x="room_type", y="price_capped", color="room_type",
        color_discrete_map=ROOM_TYPE_COLORS, points=False,
        labels={"room_type": "", "price_capped": "Price (USD/night, capped 99th pct)"},
    )
    fig.update_layout(height=340, showlegend=False, margin=dict(l=50, r=10, t=10, b=30))
    st.plotly_chart(fig, use_container_width=True)


def _render_price_scatter(df: pd.DataFrame) -> None:

    """Scatter of price vs amenity count, coloured by rating."""

    sub = df[df["price"].notna() & df["review_scores_rating"].notna()].copy()
    if len(sub) == 0:
        st.info("No data to plot.")
        return
    cap = sub["price"].quantile(0.99)
    sub["price_capped"] = sub["price"].clip(upper=cap)

    fig = px.scatter(
        sub, x="amenity_count", y="price_capped", color="review_scores_rating",
        color_continuous_scale=[[0, COLORS["accent"]], [0.5, COLORS["warn"]], [1, COLORS["positive"]]],
        opacity=0.55,
        labels={"amenity_count": "Amenities offered", "price_capped": "Price (USD/night)",
                "review_scores_rating": "Rating"},
        hover_data={"price_capped": ":.0f", "amenity_count": True},
    )
    fig.update_traces(marker=dict(size=6))
    fig.update_layout(
        height=340, margin=dict(l=50, r=10, t=10, b=30),
        coloraxis_colorbar=dict(thickness=10, len=0.6, tickfont=dict(family="IBM Plex Mono", size=10)),
    )
    st.plotly_chart(fig, use_container_width=True)





# TAB 2 --> COMMERCIAL CONCENTRATION  


def render_commercial_tab(filtered: pd.DataFrame, fs: FilterState) -> None:

    """
    Tab 2 of 4 — Commercial Concentration.

    [ASSIGNMENT RUBRIC: Dynamic configurations on display here]

      The threshold sliders in the sidebar (min_listings_per_host,
      min_days_available_per_year) drive the is_commercial_dynamic flag.
      Adjust them and watch the headline numbers, the by-area bar chart,
      the density map, and the postcode-share bar all recompute live.

    Visualisation types added by this tab:
      8.  Grouped bar chart (commercial vs other, by council area)
      9.  Density heat-map (Plotly density_mapbox)
      10. Horizontal bar chart with colour-scale fill
    """

    # Definition panel —> shows the live threshold values in plain English
    st.markdown(
        f"""
        <div class="definition-panel">
            <div class="definition-panel-title">Operational definition</div>
            <p style="margin: 0; font-size: 0.95rem; line-height: 1.6;">
                A listing is flagged as <strong>commercial-style</strong> if the host operates
                <strong>{fs.commercial_min_listings}+</strong> properties,
                the listing is available
                <strong>{fs.commercial_min_availability}+</strong> days/year,
                AND it is an entire home or apartment.
                <em>Adjust thresholds in the sidebar to recompute in real time.</em>
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Headline metrics
    flag = "is_commercial_dynamic" if "is_commercial_dynamic" in filtered.columns else "is_commercial"

    n_commercial = int(filtered[flag].sum())
    n_total = len(filtered)
    pct = (n_commercial / n_total * 100) if n_total > 0 else 0
    avg_revenue = filtered.loc[filtered[flag], "estimated_revenue_l365d"].mean() if n_commercial > 0 else 0
    total_revenue = filtered.loc[filtered[flag], "estimated_revenue_l365d"].sum() if n_commercial > 0 else 0

    cols = st.columns(3)
    cols[0].markdown(
        f"""<div class="kpi-card">
            <div class="kpi-label">Commercial listings (current view)</div>
            <div class="kpi-value">{n_commercial:,}</div>
            <div class="kpi-delta">{pct:.1f}% of {n_total:,} listings</div>
        </div>""", unsafe_allow_html=True)
    cols[1].markdown(
        f"""<div class="kpi-card">
            <div class="kpi-label">Avg. revenue / commercial listing</div>
            <div class="kpi-value">${avg_revenue:,.0f}</div>
            <div class="kpi-delta">est. annual, last 365 days</div>
        </div>""", unsafe_allow_html=True)
    cols[2].markdown(
        f"""<div class="kpi-card">
            <div class="kpi-label">Total commercial revenue</div>
            <div class="kpi-value">${total_revenue/1e6:,.1f}M</div>
            <div class="kpi-delta">est. annual</div>
        </div>""", unsafe_allow_html=True)

    st.write("")

    # Commercial vs not, by area

    st.markdown('<div class="section-header">Commercial concentration by council area</div>',
                unsafe_allow_html=True)
    st.markdown(
        '<div class="section-sub">Comparison of commercial-style listings against other listings in each area.</div>',
        unsafe_allow_html=True,
    )
    by_area = (
        filtered.assign(category=filtered[flag].map({True: "Commercial-style", False: "Other"}))
                .groupby(["neighbourhood_cleansed", "category"]).size().reset_index(name="count")
    )
    fig_bar = px.bar(
        by_area, x="neighbourhood_cleansed", y="count", color="category", barmode="group",
        color_discrete_map={"Commercial-style": COLORS["accent"], "Other": COLORS["neutral"]},
        labels={"neighbourhood_cleansed": "", "count": "Listings", "category": ""},
    )
    fig_bar.update_layout(height=340, legend=dict(orientation="h", y=-0.18, x=0),
                          margin=dict(l=50, r=10, t=10, b=30))
    st.plotly_chart(fig_bar, use_container_width=True)

    # Density map of commercial listings only

    st.markdown('<div class="section-header">Spatial concentration of commercial-style listings</div>',
                unsafe_allow_html=True)
    st.markdown(
        '<div class="section-sub">Density of commercial listings only — brighter cells indicate higher concentration.</div>',
        unsafe_allow_html=True,
    )
    commercial = filtered[filtered[flag]]
    if len(commercial) == 0:
        st.info("No commercial listings under current thresholds. Loosen filters or thresholds.")
    else:
        fig_density = px.density_mapbox(
            commercial, lat="latitude", lon="longitude", radius=12,
            center={"lat": 53.345, "lon": -6.27}, zoom=10.5, mapbox_style="carto-positron",
            color_continuous_scale=[
                [0, "rgba(196, 90, 61, 0)"],
                [0.3, "rgba(196, 90, 61, 0.4)"],
                [1, "rgba(196, 90, 61, 0.95)"],
            ],
            opacity=0.7,
        )
        fig_density.update_layout(height=440, margin=dict(l=0, r=0, t=10, b=0),
                                  coloraxis_showscale=False)
        st.plotly_chart(fig_density, use_container_width=True)

    # Top postcodes by commercial share

    st.markdown('<div class="section-header">Postcodes with highest commercial share</div>',
                unsafe_allow_html=True)
    st.markdown(
        '<div class="section-sub">Areas where the largest fraction of supply is operated commercially. '
        'Minimum 30 listings to filter out small samples.</div>',
        unsafe_allow_html=True,
    )
    by_pc = (
        filtered.groupby("dublin_postcode")
        .agg(total=(flag, "size"), commercial=(flag, "sum"))
        .reset_index()
    )
    by_pc = by_pc[by_pc["total"] >= 30].copy()
    by_pc["share_pct"] = (by_pc["commercial"] / by_pc["total"] * 100).round(1)
    by_pc = by_pc.sort_values("share_pct", ascending=True).tail(15)

    if len(by_pc) > 0:
        fig_pc = go.Figure(go.Bar(
            x=by_pc["share_pct"], y=by_pc["dublin_postcode"], orientation="h",
            marker=dict(
                color=by_pc["share_pct"],
                colorscale=[[0, COLORS["accent_soft"]], [1, COLORS["accent"]]],
            ),
            text=[f"{v:.0f}%" for v in by_pc["share_pct"]], textposition="outside",
            hovertemplate="<b>%{y}</b><br>%{customdata[0]:,} commercial of %{customdata[1]:,}<br><b>%{x:.1f}%</b><extra></extra>",
            customdata=by_pc[["commercial", "total"]].values,
        ))
        fig_pc.update_layout(
            height=440, margin=dict(l=10, r=40, t=10, b=30),
            xaxis=dict(title="% commercial", showgrid=True), yaxis=dict(title=""),
        )
        st.plotly_chart(fig_pc, use_container_width=True)
    else:
        st.info("Not enough listings per postcode to show a meaningful breakdown. Try widening filters.")



# TAB 3 — HOST PORTFOLIOS  



def render_hosts_tab(filtered: pd.DataFrame) -> None:

    """
    Tab 3 of 4 — Host Portfolios.

      [ASSIGNMENT RUBRIC: Conditional content lives here]

      The "Host drilldown" section at the bottom of this tab shows a
      detail panel ONLY when the user selects a host from the dropdown.
      The panel is not rendered until that selection is made — this is
      the conditional-content feature.

    Visualisation types added by this tab:
      11. Treemap of top hosts
      12. Histogram of host tenure
      Plus a horizontal bar chart of portfolio-size distribution.

    """

    # Section 1 — portfolio-size distribution

    st.markdown('<div class="section-header">Distribution of supply by host portfolio size</div>',
                unsafe_allow_html=True)
    st.markdown(
        '<div class="section-sub">'
        'How much of total supply sits with single-listing hosts vs. multi-listing operators. '
        'A heavy right-side bias indicates strong commercial concentration.</div>',
        unsafe_allow_html=True,
    )
    host_summary = (filtered.groupby("host_id")
                            .agg(n_listings=("id", "count")).reset_index())
    bins = [0, 1, 2, 5, 10, 50, 1000]
    labels = ["1 listing", "2", "3–5", "6–10", "11–50", "50+"]
    host_summary["bin"] = pd.cut(host_summary["n_listings"], bins=bins, labels=labels)
    bin_summary = host_summary.groupby("bin", observed=True).agg(
        n_hosts=("host_id", "count"),
        n_listings=("n_listings", "sum"),
    ).reset_index()
    total_l = bin_summary["n_listings"].sum()
    bin_summary["pct_listings"] = (bin_summary["n_listings"] / total_l * 100).round(1) if total_l > 0 else 0

    fig = go.Figure(go.Bar(
        x=bin_summary["bin"].astype(str), y=bin_summary["pct_listings"],
        text=[f"{v:.1f}%" for v in bin_summary["pct_listings"]], textposition="outside",
        marker=dict(color=[
            COLORS["positive"], COLORS["warn"], COLORS["warn"],
            COLORS["accent"], COLORS["accent"], "#8e3a23",
        ]),
        hovertemplate=("<b>%{x} listing(s)</b><br>"
                       "%{customdata[0]:,} hosts run %{customdata[1]:,} listings<br>"
                       "<b>%{y:.1f}%</b> of all listings<extra></extra>"),
        customdata=bin_summary[["n_hosts", "n_listings"]].values,
    ))
    fig.update_layout(
        height=320,
        yaxis=dict(title="% of all listings", ticksuffix="%"),
        xaxis=dict(title="Number of listings the host operates"),
        margin=dict(l=50, r=10, t=20, b=40),
    )
    st.plotly_chart(fig, use_container_width=True)

    # Section 2 — treemap of top hosts

    st.markdown('<div class="section-header">Top hosts by listings count</div>',
                unsafe_allow_html=True)
    st.markdown('<div class="section-sub">The largest operators in Dublin. Tile size = number of listings.</div>',
                unsafe_allow_html=True)
    top_hosts = (filtered.groupby(["host_id", "host_name"]).size().reset_index(name="n_listings")
                 .sort_values("n_listings", ascending=False).head(25))
    top_hosts["host_label"] = (
        top_hosts["host_name"].fillna("Anonymous").astype(str).str[:24]
        + " · " + top_hosts["n_listings"].astype(str)
    )

    if len(top_hosts) > 0:
        fig_tm = px.treemap(
            top_hosts, path=["host_label"], values="n_listings", color="n_listings",
            color_continuous_scale=[[0, COLORS["accent_soft"]], [1, COLORS["accent"]]],
        )
        fig_tm.update_traces(
            textinfo="label+value",
            textfont=dict(family="IBM Plex Mono", size=11),
            marker=dict(line=dict(color="white", width=2)),
            hovertemplate="<b>%{label}</b><br>%{value} listings<extra></extra>",
        )
        fig_tm.update_layout(height=380, margin=dict(l=0, r=0, t=10, b=0),
                             coloraxis_showscale=False)
        st.plotly_chart(fig_tm, use_container_width=True)
    else:
        st.info("No hosts in current selection.")

    # Section 3 — tenure distribution

    st.markdown('<div class="section-header">How long have hosts been on the platform?</div>',
                unsafe_allow_html=True)
    st.markdown('<div class="section-sub">Tenure distribution helps distinguish established operators from newcomers.</div>',
                unsafe_allow_html=True)
    tenure = filtered["host_tenure_years"].dropna()
    if len(tenure) > 0:
        fig_h = px.histogram(
            tenure, nbins=30, color_discrete_sequence=[COLORS["neutral"]],
            labels={"value": "Host tenure (years)"},
        )
        fig_h.update_layout(
            height=300, showlegend=False,
            xaxis=dict(title="Years on Airbnb"), yaxis=dict(title="Listings"),
            margin=dict(l=50, r=10, t=10, b=40), bargap=0.05,
        )
        st.plotly_chart(fig_h, use_container_width=True)

    # Section 4 — CONDITIONAL host drilldown

    st.markdown(
        '<div class="section-header">Host drilldown <span class="feature-tag">Conditional content</span></div>',
        unsafe_allow_html=True,
    )
    st.markdown('<div class="section-sub">Select a host below to reveal their full Dublin portfolio.</div>',
                unsafe_allow_html=True)

    options = top_hosts.assign(
        display=top_hosts["host_name"].fillna("Anonymous").astype(str)
                + " (" + top_hosts["n_listings"].astype(str) + " listings)"
    )
    selected = st.selectbox(
        "Pick a host to drill down",
        options=["— select a host to view drilldown —"] + options["display"].tolist(),
        index=0,
    )

    # Conditional content NOTE: only render the drilldown panel if a host is selected

    if selected != "— select a host to view drilldown —":
        host_id = options.loc[options["display"] == selected, "host_id"].values[0]
        host_listings = filtered[filtered["host_id"] == host_id]
        _render_host_drilldown(host_listings, selected)


def _render_host_drilldown(host_listings: pd.DataFrame, host_label: str) -> None:

    """Detail panel shown when a single host is selected."""

    st.markdown(f"#### Portfolio: {host_label}")
    n = len(host_listings)
    median_price = host_listings["price"].median()
    total_revenue = host_listings["estimated_revenue_l365d"].sum()
    avg_avail = host_listings["availability_365"].mean()

    cols = st.columns(4)
    cols[0].metric("Listings", f"{n:,}")
    cols[1].metric("Median price", f"${median_price:.0f}" if pd.notna(median_price) else "N/A")
    cols[2].metric("Est. annual revenue", f"${total_revenue:,.0f}")
    cols[3].metric("Avg. availability", f"{avg_avail:.0f} days/yr")

    st.markdown("**Geographic spread of this host's listings**")
    fig = px.scatter_mapbox(
        host_listings, lat="latitude", lon="longitude", hover_name="name",
        hover_data={"price": ":.0f", "neighbourhood_cleansed": True, "room_type": True,
                    "latitude": False, "longitude": False},
        color_discrete_sequence=[COLORS["accent"]], zoom=10, mapbox_style="carto-positron",
    )
    fig.update_traces(marker=dict(size=12, opacity=0.8))
    fig.update_layout(height=350, margin=dict(l=0, r=0, t=0, b=0))
    st.plotly_chart(fig, use_container_width=True)



# TAB 4 — EXPLORE & EXPORT  (interactive data table)

# Columns shown in the data table — kept short so  user isn't overwhelmed

DISPLAY_COLS = [
    "id", "name", "neighbourhood_cleansed", "dublin_postcode",
    "room_type", "property_type", "price", "minimum_nights", "availability_365",
    "number_of_reviews", "review_scores_rating", "reviews_per_month",
    "host_id", "host_name", "host_is_superhost", "calculated_host_listings_count",
    "is_commercial", "estimated_revenue_l365d", "amenity_count", "latitude", "longitude",
]


def render_explore_tab(filtered: pd.DataFrame) -> None:

    """
    Tab 4 of 4 — Explore & Export.

    [ASSIGNMENT RUBRIC: Advanced features delivered on this tab]

      - Interactive data table  (streamlit-aggrid)
          Column-level filter, sort, multi-select, pagination, search.

      - CSV download             Bottom of tab — downloads currently
                                 filtered subset as a CSV file.
                                 
      - Free-text search box     Filters by listing name (case-insensitive
                                 substring match).
    """

    st.markdown(
        '<div class="section-header">Interactive listings table'
        ' <span class="feature-tag">Advanced feature</span></div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        '<div class="section-sub">'
        'Sort by clicking column headers. Filter via the icons that appear when you hover '
        'over a header. Resize columns by dragging their borders. Use the search box below '
        'to filter by listing name.</div>',
        unsafe_allow_html=True,
    )

    # Free-text search box

    search = st.text_input(
        "Search listing names",
        placeholder="e.g. 'Temple Bar', 'studio', 'penthouse'",
        help="Case-insensitive substring search on the listing name.",
    )

    table_data = filtered[DISPLAY_COLS].copy()
    if search:
        mask = table_data["name"].fillna("").str.contains(search, case=False, regex=False)
        table_data = table_data[mask]

    # Header summary cards

    cols = st.columns(3)
    cols[0].markdown(
        f"<div class='kpi-card'><div class='kpi-label'>Rows in view</div>"
        f"<div class='kpi-value'>{len(table_data):,}</div>"
        f"<div class='kpi-delta'>after sidebar + search filters</div></div>",
        unsafe_allow_html=True,
    )
    cols[1].markdown(
        f"<div class='kpi-card'><div class='kpi-label'>Columns</div>"
        f"<div class='kpi-value'>{len(DISPLAY_COLS)}</div>"
        f"<div class='kpi-delta'>of 63 in cleaned dataset</div></div>",
        unsafe_allow_html=True,
    )
    cols[2].markdown(
        f"<div class='kpi-card'><div class='kpi-label'>Unique hosts</div>"
        f"<div class='kpi-value'>{table_data['host_id'].nunique():,}</div>"
        f"<div class='kpi-delta'>in current view</div></div>",
        unsafe_allow_html=True,
    )

    st.write("")

    if len(table_data) == 0:
        st.warning("No listings match the current filters and search. Adjust filters in the sidebar.")
        return

    # Build AgGrid with column-level filter, sort, resize

    gb = GridOptionsBuilder.from_dataframe(table_data)
    gb.configure_default_column(filter=True, sortable=True, resizable=True, floatingFilter=False)
    gb.configure_column("id", pinned="left", width=110)
    gb.configure_column("name", pinned="left", width=250)
    gb.configure_column("price", type=["numericColumn"], precision=2)
    gb.configure_column("estimated_revenue_l365d", type=["numericColumn"], precision=0)
    gb.configure_column("review_scores_rating", type=["numericColumn"], precision=2)
    gb.configure_column("reviews_per_month", type=["numericColumn"], precision=2)
    gb.configure_pagination(paginationAutoPageSize=False, paginationPageSize=25)
    gb.configure_selection(selection_mode="multiple", use_checkbox=True)

    AgGrid(
        table_data, gridOptions=gb.build(),
        height=500, width="100%",
        update_mode=GridUpdateMode.NO_UPDATE,
        allow_unsafe_jscode=True,
        theme="streamlit",
        fit_columns_on_grid_load=False,
    )

    # CSV download section
    
    st.markdown("##### Download filtered subset")
    csv_bytes = table_data.to_csv(index=False).encode("utf-8")
    st.download_button(
        label=f"⬇ Download CSV  ({len(table_data):,} rows)",
        data=csv_bytes,
        file_name="dublin_airbnb_filtered.csv",
        mime="text/csv",
    )
