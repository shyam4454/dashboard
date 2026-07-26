
Required dependencies:

=====================

streamlit>=1.31.0
pandas>=2.0.0
numpy>=1.24.0
plotly>=5.18.0
folium>=0.15.0
streamlit-aggrid>=0.3.4
pyarrow>=14.0.0





# How to run

    1. Install dependencies

        pip install -r requirements.txt

                OR
                
        pip install "streamlit>=1.31.0" "pandas>=2.0.0" "numpy>=1.24.0" "plotly>=5.18.0" "folium>=0.15.0" "streamlit-aggrid>=0.3.4" "pyarrow>=14.0.0"


    2. Launch the dashboard

        streamlit run app.py   (make sure you inside dashboard folder)


========================================================================================================================================================



# Project structure

dashboard/
├── app.py                          ← Streamlit entry point file
├── core.py                         ← paths, theme, data loaders,
│                                      filters, KPIs, insight banner
├── tabs.py                         ← All four tab implementations
├── styles/
│   └── custom.css                  ← Global styling
├── cleaned_datasets/
│   ├── listings_clean.parquet      ← Output of EDA notebook (preferred)
│   ├── listings_clean.csv          ← Output of EDA notebook CSV version ( both formats will work)
│   ├── reviews_monthly.csv         ← Output of EDA notebook - Pre-aggregated review 
│   └── neighbourhoods.geojson      ← Council area polygons (optional)
├── README.txt
└── requirements.txt



