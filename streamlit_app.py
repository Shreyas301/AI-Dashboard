import streamlit as st
import pandas as pd
import io
import requests
import base64
import matplotlib.pyplot as plt
import seaborn as sns
from io import BytesIO
import streamlit.components.v1 as components

st.set_page_config(page_title="AI Dashboard Generator", layout="wide")

# ===== Custom Styling =====
def get_base64(file_path):
    with open(file_path, "rb") as f:
        data = f.read()
    return base64.b64encode(data).decode()

image_base64 = get_base64("codioful-formerly-gradienta-bKESVqfxass-unsplash.jpg")

st.markdown(
    f"""
    <style>
    .stApp {{
        background-image: url("data:image/jpg;base64,{image_base64}");
        background-size: cover;
        background-position: center;
        background-repeat: no-repeat;
        background-attachment: fixed;
    }}
    .block-container {{
        background-color: rgba(0, 0, 0, 0.6);
        padding: 2rem;
        border-radius: 12px;
    }}
    h1, h2, h3, h4, h5, h6, p, label, .stTextInput > div > div > input {{
        color: white !important;
    }}
    </style>
    """,
    unsafe_allow_html=True
)

st.title("\U0001F4CA AI Dashboard Generator with NLP Support")

uploaded_file = st.file_uploader("Upload your CSV file", type=["csv"])

if uploaded_file is not None:
    try:
        content = uploaded_file.read().decode("utf-8", errors="replace")
        df = pd.read_csv(io.StringIO(content))
        st.success("\u2705 File successfully read!")
        st.subheader("\U0001F4C4 Data Preview")
        st.dataframe(df)

        response = requests.post(
            "http://127.0.0.1:8000/upload",
            files={"file": ("uploaded.csv", content, "text/csv")}
        )

        if response.status_code == 200:
            st.success("\U0001F680 File uploaded to backend successfully.")
        else:
            st.error("\u274C Upload failed: " + response.text)

        st.markdown("### \U0001F4AC Ask a question about your data (Natural Language)")
        user_query = st.text_input("For example: 'Show average sales by category'")

        if user_query:
            try:
                query_response = requests.post(
                    "http://127.0.0.1:8000/query",
                    json={"question": user_query, "csv_data": content}
                )
                if query_response.status_code == 200:
                    result = query_response.json()
                    st.markdown("#### \U0001F916 Answer:")
                    st.success(result.get("answer", "No answer returned."))
                else:
                    st.error("\u274C Error: " + query_response.text)
            except Exception as e:
                st.error(f"\u274C Exception occurred: {str(e)}")

        def download_figure(fig, filename="chart.png"):
            buf = BytesIO()
            fig.savefig(buf, format="png")
            buf.seek(0)
            b64 = base64.b64encode(buf.read()).decode()
            href = f'<a href="data:image/png;base64,{b64}" download="{filename}">Download Chart</a>'
            return href

        # ===== Custom Dashboard Section with Drag-and-Drop =====
        st.markdown("---")
        st.subheader("\U0001F4C6 Custom Dashboard Designer")

        st.markdown("### \U0001F527 Design Your Own Dashboard")
        st.markdown("Select chart options below and then drag generated charts into the dashboard canvas.")

        chart_type = st.selectbox("Select chart type", ["Bar", "Line", "Pie", "Scatter", "Boxplot", "Histogram"])
        x_axis = st.selectbox("X-axis", df.columns)
        y_axis = st.selectbox("Y-axis", df.columns)
        color = st.color_picker("Pick a chart color", "#69b3a2")

        if st.button("Generate Custom Chart"):
            fig, ax = plt.subplots(figsize=(6, 4))
            try:
                if chart_type == "Bar":
                    sns.barplot(x=df[x_axis], y=df[y_axis], ax=ax, color=color)
                    ax.set_title(f"Bar Chart: {y_axis} by {x_axis}")
                elif chart_type == "Line":
                    ax.plot(df[x_axis], df[y_axis], color=color)
                    ax.set_title(f"Line Chart: {y_axis} over {x_axis}")
                elif chart_type == "Pie":
                    pie_data = df.groupby(x_axis)[y_axis].sum()
                    ax.pie(pie_data, labels=pie_data.index, autopct='%1.1f%%', colors=[color]*len(pie_data))
                    ax.set_title(f"Pie Chart of {y_axis} grouped by {x_axis}")
                    ax.set_ylabel("")
                elif chart_type == "Scatter":
                    sns.scatterplot(x=df[x_axis], y=df[y_axis], ax=ax, color=color)
                    ax.set_title(f"Scatter Plot: {y_axis} vs {x_axis}")
                elif chart_type == "Boxplot":
                    sns.boxplot(x=df[x_axis], y=df[y_axis], ax=ax)
                    ax.set_title(f"Boxplot: {y_axis} by {x_axis}")
                elif chart_type == "Histogram":
                    sns.histplot(df[x_axis], ax=ax, color=color)
                    ax.set_title(f"Histogram of {x_axis}")

                st.markdown("#### \U0001F5BC Generated Chart Preview")
                st.pyplot(fig)
                st.markdown(download_figure(fig, filename="custom_dashboard_chart.png"), unsafe_allow_html=True)

                st.markdown("### \U0001F4CB Drag Chart into Your Dashboard Canvas")
                drag_html = """
                <style>
                .canvas {
                    border: 2px dashed #aaa;
                    background: #fff;
                    padding: 20px;
                    min-height: 300px;
                    border-radius: 10px;
                }
                .chart-item {
                    background: #f0f0f0;
                    border-radius: 8px;
                    padding: 10px;
                    margin: 10px;
                    cursor: grab;
                }
                </style>
                <div class='canvas' ondrop='drop(event)' ondragover='allowDrop(event)'>
                    <div id='custom-chart' class='chart-item' draggable='true'>
                        📊 Custom Chart (drag me!)
                    </div>
                </div>
                <script>
                function allowDrop(ev) {
                    ev.preventDefault();
                }
                function drop(ev) {
                    ev.preventDefault();
                    var data = ev.dataTransfer.getData("text");
                    ev.target.appendChild(document.getElementById(data));
                }
                </script>
                """
                components.html(drag_html, height=400)

            except Exception as e:
                st.error(f"\u274C Error rendering chart: {e}")

    except Exception as e:
        st.error(f"\u274C Error reading file: {str(e)}")
