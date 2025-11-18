import streamlit as st
import pandas as pd
import plotly.express as px
import ast
import io
from datetime import datetime
import uuid

st.set_page_config(layout="wide")
st.title("📊 AI-Powered Custom Dashboard Builder")

# Initialize session state
if "data" not in st.session_state:
    st.session_state.data = None
if "custom_measures" not in st.session_state:
    st.session_state.custom_measures = {}
if "chart_count" not in st.session_state:
    st.session_state.chart_count = 0

# Sidebar layout
with st.sidebar:
    st.header("📁 Upload Dataset")
    uploaded_file = st.file_uploader("Upload your CSV", type=["csv"])

    if uploaded_file:
        df = pd.read_csv(uploaded_file)
        st.session_state.data = df
        st.success("Data uploaded successfully!")
        st.write(df.head())

    st.header("🧮 Create Custom Measure (DAX Style)")
    measure_name = st.text_input("Measure Name")
    formula = st.text_area("Formula (e.g., df['Sales'] * df['Quantity'])")

    if st.button("Save Measure"):
        try:
            temp_df = st.session_state.data.copy()
            temp_df[measure_name] = eval(formula)
            st.session_state.custom_measures[measure_name] = formula
            st.success(f"'{measure_name}' created successfully!")
        except Exception as e:
            st.error(f"❌ Error: {e}")

    st.header("🔎 Add Filters")
    if st.session_state.data is not None:
        df = st.session_state.data
        filter_col = st.selectbox("Select column to filter", df.columns)
        unique_vals = df[filter_col].unique()
        selected_vals = st.multiselect("Filter values", unique_vals, default=unique_vals)
        df = df[df[filter_col].isin(selected_vals)]

        st.session_state.filtered_df = df

    st.markdown("---")
    st.header("📐 Create a Chart")
    chart_type = st.selectbox("Chart Type", ["Bar", "Line", "Scatter", "Pie", "Histogram"])

    if st.session_state.data is not None:
        all_columns = list(st.session_state.data.columns) + list(st.session_state.custom_measures.keys())

        x_axis = st.selectbox("X-axis", all_columns, key="x_axis")
        y_axis = st.selectbox("Y-axis", all_columns, key="y_axis")

        chart_button = st.button("Generate Chart")

        if chart_button and x_axis and y_axis:
            df = st.session_state.filtered_df if "filtered_df" in st.session_state else st.session_state.data.copy()

            # Inject custom measure if used
            for m_name, m_formula in st.session_state.custom_measures.items():
                if m_name in [x_axis, y_axis] and m_name not in df.columns:
                    try:
                        df[m_name] = eval(m_formula)
                    except Exception as e:
                        st.error(f"Error applying custom measure '{m_name}': {e}")

            # Handle datetime and aggregation
            if pd.api.types.is_datetime64_any_dtype(df[x_axis]) or "date" in x_axis.lower():
                try:
                    df[x_axis] = pd.to_datetime(df[x_axis])
                except:
                    pass
                df = df.groupby(x_axis)[y_axis].sum().reset_index()

            chart = None
            if chart_type == "Bar":
                chart = px.bar(df, x=x_axis, y=y_axis, title=f"Bar Chart of {y_axis} vs {x_axis}")
            elif chart_type == "Line":
                chart = px.line(df, x=x_axis, y=y_axis, title=f"Line Chart of {y_axis} vs {x_axis}")
            elif chart_type == "Scatter":
                chart = px.scatter(df, x=x_axis, y=y_axis, title=f"Scatter Plot of {y_axis} vs {x_axis}")
            elif chart_type == "Pie":
                chart = px.pie(df, names=x_axis, values=y_axis, title=f"Pie Chart of {y_axis} by {x_axis}")
            elif chart_type == "Histogram":
                chart = px.histogram(df, x=x_axis, y=y_axis, title=f"Histogram of {y_axis} by {x_axis}")

            if chart:
                chart_id = f"chart_{uuid.uuid4()}"
                if "canvas" not in st.session_state:
                    st.session_state.canvas = {}
                st.session_state.canvas[chart_id] = chart

# Main canvas area
st.subheader("📌 Dashboard Canvas")
if "canvas" in st.session_state and st.session_state.canvas:
    for chart_id, chart_obj in st.session_state.canvas.items():
        st.plotly_chart(chart_obj, use_container_width=True)
else:
    st.info("Your charts will appear here after generation.")
