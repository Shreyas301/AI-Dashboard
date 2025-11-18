import streamlit as st
import pandas as pd
import plotly.express as px
import uuid
from io import BytesIO
from PIL import Image
import base64

st.set_page_config(layout="wide")

st.title("📊 AI Dashboard Builder")

if "charts" not in st.session_state:
    st.session_state.charts = []

if "custom_measures" not in st.session_state:
    st.session_state.custom_measures = {}

# Sidebar
with st.sidebar:
    st.header("⚙️ Upload & Configure")
    uploaded_file = st.file_uploader("Upload your CSV", type=["csv"])

    if uploaded_file:
        df = pd.read_csv(uploaded_file)
        st.session_state.df = df

        st.subheader("📄 Data Preview")
        st.dataframe(df.head())

        filter_col = st.selectbox("Select column to filter", df.columns)
        filter_values = st.multiselect("Values to include", df[filter_col].unique())

        if filter_values:
            df = df[df[filter_col].isin(filter_values)]

        st.session_state.filtered_df = df

    st.subheader("🧮 Custom Measures (DAX-like)")
    measure_name = st.text_input("Measure name")
    measure_formula = st.text_input("DAX-style formula (e.g., SUM(Sales) / COUNT(Sales))")
    if st.button("Add Measure"):
        try:
            formula = measure_formula.replace("SUM", "df['").replace("COUNT", "df['")
            formula = formula.replace(")", "'].").replace("/", "']/")
            for col in st.session_state.df.columns:
                formula = formula.replace(col, f"{col}")
            result = eval(formula)
            st.session_state.df[measure_name] = result
            st.session_state.custom_measures[measure_name] = result
            st.success(f"Added measure '{measure_name}'")
        except Exception as e:
            st.error(f"❌ Error: {e}")

# Main chart builder
st.header("📈 Create a Chart")

if "filtered_df" in st.session_state:
    df = st.session_state.filtered_df
    numeric_cols = df.select_dtypes(include='number').columns.tolist() + list(st.session_state.custom_measures.keys())
    all_cols = df.columns.tolist() + list(st.session_state.custom_measures.keys())

    col1, col2, col3 = st.columns(3)
    with col1:
        x_axis = st.selectbox("X Axis", options=all_cols)
    with col2:
        y_axis = st.selectbox("Y Axis", options=numeric_cols)
    with col3:
        chart_type = st.selectbox("Chart Type", ["Bar", "Line", "Scatter", "Histogram"])

    chart_btn = st.button("Add to Dashboard")

    if chart_btn:
        chart_id = str(uuid.uuid4())
        st.session_state.charts.append({
            "id": chart_id,
            "x": x_axis,
            "y": y_axis,
            "type": chart_type
        })

# Render dashboard canvas
st.markdown("## 🧩 Your Dashboard Canvas")
canvas = st.container()

cols = canvas.columns(3)
chart_imgs = []

if "filtered_df" in st.session_state:
    df = st.session_state.filtered_df
    for idx, chart in enumerate(st.session_state.charts):
        x, y, chart_type, chart_id = chart["x"], chart["y"], chart["type"], chart["id"]

        if x in df.columns and y in df.columns:
            fig = None
            if chart_type == "Bar":
                fig = px.bar(df, x=x, y=y, title=f"{chart_type} of {y} vs {x}")
            elif chart_type == "Line":
                fig = px.line(df, x=x, y=y, title=f"{chart_type} of {y} vs {x}")
            elif chart_type == "Scatter":
                fig = px.scatter(df, x=x, y=y, title=f"{chart_type} of {y} vs {x}")
            elif chart_type == "Histogram":
                fig = px.histogram(df, x=x, y=y, title=f"{chart_type} of {y} vs {x}")

            with cols[idx % 3]:
                st.plotly_chart(fig, use_container_width=True)
                if st.button("🗑️ Delete", key=f"del_{chart_id}"):
                    st.session_state.charts = [c for c in st.session_state.charts if c["id"] != chart_id]

                # Save to image for download
                img_bytes = fig.to_image(format="png")
                chart_imgs.append(Image.open(BytesIO(img_bytes)))

# Download all charts as single image
if chart_imgs:
    from PIL import ImageOps
    widths, heights = zip(*(i.size for i in chart_imgs))
    total_width = max(widths)
    total_height = sum(heights)

    dashboard_img = Image.new('RGB', (total_width, total_height), (255, 255, 255))
    y_offset = 0
    for im in chart_imgs:
        dashboard_img.paste(im, (0, y_offset))
        y_offset += im.size[1]

    buf = BytesIO()
    dashboard_img.save(buf, format="PNG")
    byte_im = buf.getvalue()
    b64 = base64.b64encode(byte_im).decode()
    href = f'<a href="data:file/png;base64,{b64}" download="dashboard.png">📥 Download Dashboard</a>'
    st.markdown(href, unsafe_allow_html=True)
else:
    st.info("Add some charts to download the dashboard.")
