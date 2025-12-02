import pandas as pd
import plotly.express as px
from dash import Dash, dcc, html, Input, Output
from dash.exceptions import PreventUpdate
import sys
import time # Added for debugging the loading indicator

def load_and_clean_data(path="realcines_data.xlsx"):
    try:
        df = pd.read_excel(path)
    except FileNotFoundError:
        return pd.DataFrame()
    except Exception as e:
        return pd.DataFrame()
    df["Event Date"] = df["Event Date"].replace("-", pd.NA)
    df["Event Date"] = pd.to_datetime(df["Event Date"], format="%d-%b-%Y", errors="coerce")
    df["Latest FDA Received Date"] = df["Latest FDA Received Date"].replace("-", pd.NA)
    df["Latest FDA Received Date"] = pd.to_datetime(df["Latest FDA Received Date"], format="%d-%b-%Y", errors="coerce")

    df["Patient Age"] = df["Patient Age"].replace("Not Specified", pd.NA)
    df["Patient Age"] = df["Patient Age"].str.replace("YR", "", regex=False).str.strip()
    df["Patient Age"] = pd.to_numeric(df["Patient Age"], errors="coerce")

    if df.empty:
        print(
            "\nCRITICAL: DataFrame is empty after dropping NaN values. Check your source data for missing values in the 'required_cols'.")
        return df

    df["Lag (days)"] = (df["Latest FDA Received Date"] - df["Event Date"]).dt.days

    fill_defaults = {
        "Outcomes": "Unknown",
        "Suspect Product Names": "Unknown",
        "Reporter Type": "Unknown",
        "Case Priority": "Unknown",
        "Serious": "No",
        "Concomitant Product Names": "None"
    }
    df.fillna(fill_defaults, inplace=True)
    return df

df = load_and_clean_data()
if df.empty:
    print("Dash application will not run due to empty data.")
    sys.exit()  # Exit the script if data failed to load

app = Dash(__name__)
# CRITICAL ADDITION FOR GUNICORN DEPLOYMENT
server = app.server
app.title = "Dolutégravir Adverse Event Dashboard"

country_options = df["Country where Event occurred"].unique()
product_options = df["Suspect Product Names"].unique()

app.layout = html.Div([
    html.H1("💊 Dolutégravir Adverse Event Dashboard", style={"textAlign": "center", "color": "#2c3e50"}),
    html.P("Select your role to explore tailored insights from adverse event data.",
           style={"textAlign": "center", "fontSize": "16px", "color": "#34495e"}),

    html.Div([
        html.Label("👥 Choose Role", style={"fontWeight": "bold"}),
        dcc.RadioItems(
            id="role-selector",
            options=[
                {"label": "Patient", "value": "patient"},
                {"label": "Healthcare Professional", "value": "professional"},
                {"label": "Public Health Authority", "value": "authority"}
            ],
            value="patient",
            labelStyle={"display": "inline-block", "marginRight": "20px"}
        )
    ], style={"textAlign": "center", "marginBottom": "30px"}),

    html.Div([
        html.Div([
            html.Label("🌍 Country", style={"fontWeight": "bold"}),
            dcc.Dropdown(country_options,
                         id="country-filter", multi=True)
        ], style={"width": "45%", "display": "inline-block", "paddingRight": "20px"}),

        html.Div([
            html.Label("💊 Suspect Product", style={"fontWeight": "bold"}),
            dcc.Dropdown(product_options,
                         id="product-filter", multi=True)
        ], style={"width": "45%", "display": "inline-block"})
    ], style={"marginBottom": "40px"}),

    # Wrap the dashboard panels in dcc.Loading to show an indicator while graphs generate
    dcc.Loading(
        id="loading-panels",
        type="cube",  # 'default', 'dot', 'cube', 'spin', 'circle'
        children=[
            # Dashboard panels container is now a flexbox for 2-column grid
            html.Div(id="dashboard-panels", style={'display': 'flex', 'flex-wrap': 'wrap'}),
        ]
    ),

    html.Div([
        html.Hr(),
        html.P("Realcines 2025 | Data source: FDA adverse event reports",
               style={"textAlign": "center", "fontSize": "12px", "color": "#7f8c8d"})
    ])
], style={"padding": "40px", "fontFamily": "Arial, sans-serif", "backgroundColor": "#ecf0f1"})


def create_graph_div(figure):
    return html.Div(
        dcc.Graph(figure=figure),
        style={'width': '50%', 'padding': '10px', 'box-sizing': 'border-box'}
    )


@app.callback(
    Output("dashboard-panels", "children"),
    Input("role-selector", "value"),
    Input("country-filter", "value"),
    Input("product-filter", "value")
)
def render_panels(role, selected_countries, selected_products):
    time.sleep(1)

    if df.empty:
        return [html.P("Data failed to load at startup. Check console for error messages.",
                       style={"color": "red", "textAlign": "center"})]

    filtered = df.copy()

    if selected_countries:
        filtered = filtered[filtered["Country where Event occurred"].isin(selected_countries)]
    if selected_products:
        filtered = filtered[filtered["Suspect Product Names"].isin(selected_products)]

    if filtered.empty:
        return [html.P("No data available for selected filters.",
                       style={"color": "red", "textAlign": "center", "marginTop": "50px"})]

    # Check if the filtered data is too small to plot certain charts (e.g., if only 1 row)
    if len(filtered) < 2 and role != "authority":
        return [
            html.P("Not enough data to generate rich charts for the selected filters. Try broadening your selection.",
                   style={"color": "#f39c12", "textAlign": "center", "marginTop": "50px"})]

    filtered_age = filtered.dropna(subset=['Patient Age'])

    if role == "patient":
        plots = [
            create_graph_div(
                px.pie(filtered.groupby('Reactions').size().reset_index(name='Count').nlargest(10, 'Count'),
                       names="Reactions", values="Count", title="🧠 Top 10 Common Reactions", template="plotly_white")
                .update_traces(textinfo='percent+label')),
            create_graph_div(px.pie(filtered.groupby('Outcomes').size().reset_index(name='Count'),
                                    names="Outcomes", values="Count", title="✅ Outcomes Distribution",
                                    template="plotly_white")
                             .update_traces(textinfo='percent+label')),

            create_graph_div(px.histogram(filtered, x="Event Date", nbins=50, title="📅 Event Count Over Time",
                                          template="plotly_white")),
            create_graph_div(
                px.bar(filtered.groupby(['Reactions', 'Sex']).size().reset_index(name='Count').nlargest(10, 'Count'),
                       x="Reactions", y="Count", color="Sex", title="🚻 Top Reactions by Sex", template="plotly_white")),

            create_graph_div(
                px.box(filtered_age, x="Sex", y="Patient Age", title="👤 Age & Sex Distribution",
                       template="plotly_white")),
            create_graph_div(
                px.bar(filtered.groupby('Suspect Product Names').size().reset_index(name='Count').nlargest(10, 'Count'),
                       x="Suspect Product Names", y='Count', title="💊 Top 10 Suspect Products",
                       template="plotly_white")),

            create_graph_div(px.bar(
                filtered.groupby('Concomitant Product Names').size().reset_index(name='Count').nlargest(10, 'Count'),
                x="Concomitant Product Names", y='Count', title="🧪 Top 10 Co-Medications", template="plotly_white")),
            create_graph_div(px.histogram(filtered_age, x="Patient Age", nbins=20, title="👶 Patient Age Distribution",
                                          template="plotly_white")),

            create_graph_div(px.pie(filtered.groupby('Serious').size().reset_index(name='Count'),
                                    names="Serious", values="Count", title="⚠️ Serious vs. Non-Serious",
                                    template="plotly_white")
                             .update_traces(textinfo='percent+label')),
            create_graph_div(px.box(filtered, x='Serious', y="Lag (days)", title="⏱️ Reporting Lag by Seriousness",
                                    template="plotly_white")),
        ]
        return plots

    elif role == "professional":
        sunburst_data = filtered.groupby(["Suspect Product Names", "Reactions"]).size().reset_index(name="Count")
        if not filtered_age.empty and len(filtered_age) >= 2:
            age_bins = pd.cut(filtered_age['Patient Age'], bins=5)
            reaction_age_data = filtered_age.groupby(['Reactions', age_bins]).size().reset_index(name='Count')
            reaction_age_data.rename(columns={'Patient Age': 'Age Group'}, inplace=True)

            age_plot_figure = px.bar(
                reaction_age_data.nlargest(10, 'Count'),
                x="Reactions", y='Count', color='Age Group', title="⭐ Top Reactions by Age Group",
                template="plotly_white")

            age_group_plot = create_graph_div(age_plot_figure)
        else:
            age_group_plot = html.Div(
                html.Div(
                    html.P("⚠️ Age data is too sparse or missing for binning and grouping.",
                           style={'textAlign': 'center', 'color': '#c0392b', 'fontSize': '16px'}),
                    style={'padding': '20px', 'height': '100%', 'display': 'flex', 'alignItems': 'center',
                           'justifyContent': 'center', 'backgroundColor': '#fdeded', 'borderRadius': '8px'}
                ),
                style={'width': '50%', 'padding': '10px', 'box-sizing': 'border-box', 'min-height': '400px',
                       'display': 'flex', 'align-items': 'center', 'justify-content': 'center'}
            )

        plots = [
            create_graph_div(px.sunburst(sunburst_data, path=["Suspect Product Names", "Reactions"], values="Count",
                                         title="🌐 Product-to-Reaction Breakdown", template="plotly_white")),
            create_graph_div(px.bar(
                filtered.groupby(['Suspect Product Names', 'Outcomes']).size().reset_index(name='Count').nlargest(10,
                                                                                                                  'Count'),
                x="Suspect Product Names", y='Count', color='Outcomes', title="💊 Outcomes by Product",
                template="plotly_white")),

            create_graph_div(
                px.box(filtered_age, x="Sex", y="Patient Age", color="Serious", title="📊 Age vs Seriousness",
                       template="plotly_white")),
            create_graph_div(px.bar(filtered.groupby(['Sex', 'Serious']).size().reset_index(name='Count'),
                                    x="Sex", y='Count', color='Serious', title="🚻 Seriousness by Sex",
                                    template="plotly_white")),

            create_graph_div(
                px.scatter(filtered, x="Event Date", y="Patient Age", color="Sex", title="📈 Case Evolution Over Time",
                           template="plotly_white")),
            create_graph_div(px.scatter(filtered_age, x="Patient Age", y="Lag (days)", color="Serious",
                                        title="📉 Age vs. Reporting Lag", template="plotly_white")),

            create_graph_div(px.bar(filtered.groupby(['Reporter Type', 'Serious']).size().reset_index(name='Count'),
                                    x="Reporter Type", y="Count", color="Serious",
                                    title="📝 Reporter Type & Seriousness", template="plotly_white")),
            age_group_plot,

            create_graph_div(px.pie(filtered.groupby('Reporter Type').size().reset_index(name='Count'),
                                    names="Reporter Type", values="Count", title="📢 Proportion of Reporter Types",
                                    template="plotly_white")
                             .update_traces(textinfo='percent+label')),
            create_graph_div(px.treemap(filtered, path=["Reactions", "Outcomes"], title="🌲 Reaction-Outcome Treemap",
                                        template="plotly_white")),
        ]
        return plots

    elif role == "authority":
        country_agg = filtered.groupby("Country where Event occurred")["Lag (days)"].mean().reset_index(
            name="Avg Lag (days)")

        plots = [
            create_graph_div(
                px.choropleth(country_agg, locations="Country where Event occurred", locationmode="country names",
                              color="Avg Lag (days)", title="🗺️ Geographic Spread (Avg Reporting Lag)",
                              template="plotly_white")),
            create_graph_div(px.bar(filtered.groupby('Outcomes').size().reset_index(name='Count'),
                                    x="Outcomes", y='Count', title="✅ Outcomes Distribution", template="plotly_white")),

            create_graph_div(px.treemap(filtered, path=["Sex", "Outcomes"], title="🌲 Outcomes by Demographics",
                                        template="plotly_white")),
            create_graph_div(
                px.bar(
                    filtered.groupby(['Reactions', 'Serious']).size().reset_index(name='Count').nlargest(10, 'Count'),
                    x="Reactions", y='Count', color='Serious', title="🧠 Top 10 Reactions by Seriousness",
                    template="plotly_white")),
            create_graph_div(px.histogram(filtered, x="Lag (days)", nbins=50, title="⏱️ Reporting Lag Distribution",
                                          template="plotly_white")),

            create_graph_div(px.box(filtered_age, x="Country where Event occurred", y="Patient Age",
                                    title="👤 Age Distribution by Country", template="plotly_white")),

            create_graph_div(px.bar(filtered.groupby('Case Priority').size().reset_index(name='Count'),
                                    x="Case Priority", y='Count', title="🚨 Case Priority Distribution",
                                    template="plotly_white")),
            create_graph_div(
                px.bar(
                    filtered.groupby(['Suspect Product Names', 'Serious']).size().reset_index(name='Count').nlargest(10,
                                                                                                                     'Count'),
                    x="Suspect Product Names", y='Count', color='Serious', title="💊 Top 10 Products by Seriousness",
                    template="plotly_white")),

            create_graph_div(px.bar(
                filtered.groupby(['Country where Event occurred', 'Serious']).size().reset_index(name='Count').nlargest(
                    10, 'Count'),
                x="Country where Event occurred", y='Count', color='Serious', title="🌍 Seriousness by Country",
                template="plotly_white")),
            create_graph_div(
                px.box(filtered, x="Country where Event occurred", y="Lag (days)", title="⏳ Reporting Lag by Country",
                       template="plotly_white")),
        ]
        return plots
    raise PreventUpdate


if __name__ == "__main__":
    app.run(debug=True, port=8056)