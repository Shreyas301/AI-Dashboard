# app.py
"""
Generic Streamlit Dashboard Builder (single-file)

- Upload CSV or Excel
- Detect date / numeric / categorical columns
- Time aggregation: Daily / Weekly / Monthly / Quarterly
- Create metric cards & charts (bar, line, scatter, histogram, pie)
- DAX-like custom measures using pandas.eval
- Drag & resize in a GridStack canvas
- Export to standalone HTML / ZIP
- Optional AI insights
"""

import streamlit as st
import pandas as pd
import plotly.express as px
import uuid, json, io, zipfile, os
import streamlit.components.v1 as components
from datetime import datetime

st.set_page_config(layout="wide", page_title="Generic Dashboard Builder")

# -------------------- Helpers & Utilities --------------------
@st.cache_data
def read_file(uploaded_file):
    name = uploaded_file.name.lower()
    if name.endswith('.csv'):
        return pd.read_csv(uploaded_file, low_memory=False)
    elif name.endswith(('.xls', '.xlsx')):
        return pd.read_excel(uploaded_file)
    else:
        return pd.read_csv(uploaded_file, low_memory=False)

def detect_column_types(df: pd.DataFrame):
    date_cols = [c for c in df.columns if pd.api.types.is_datetime64_any_dtype(df[c])]
    if not date_cols:
        for c in df.columns:
            if df[c].dtype == object:
                try:
                    sample = df[c].dropna().astype(str).head(200)
                    if sample.str.contains(r'[-/]').any() or sample.str.match(r'^\d{4}-\d{2}-\d{2}').any():
                        coerced = pd.to_datetime(df[c], errors='coerce')
                        if coerced.notna().sum() > 0:
                            df[c] = coerced
                except Exception:
                    pass
        date_cols = [c for c in df.columns if pd.api.types.is_datetime64_any_dtype(df[c])]

    numeric_cols = [c for c in df.columns if pd.api.types.is_numeric_dtype(df[c])]
    category_cols = [c for c in df.columns if (not pd.api.types.is_numeric_dtype(df[c])) and df[c].nunique() < 500]
    return date_cols, numeric_cols, category_cols, df

def fig_to_html_snippet(fig):
    # Make Plotly responsive to the parent container (the card body).
    return fig.to_html(full_html=False, include_plotlyjs='cdn', config={'responsive': True})

def safe_create_measure(df, expr, new_col_name):
    try:
        df = df.copy()
        df[new_col_name] = df.eval(expr)
        return df
    except Exception as e:
        st.error(f"Could not create measure: {e}")
        return df

def custom_quarter(date):
    month = date.month
    year = date.year
    q = (month - 1) // 3 + 1
    return pd.Period(year=year, quarter=q, freq='Q')

def aggregate_timeframe(df: pd.DataFrame, date_col: str, freq: str):
    if freq is None or date_col is None:
        return df.set_index(date_col) if date_col in df.columns else df
    d = df.copy()
    if freq == 'D':
        return d.set_index(date_col).sort_index()
    elif freq == 'W':
        return d.set_index(date_col).resample('W-MON').sum(numeric_only=True)
    elif freq == 'M':
        return d.set_index(date_col).resample('M').sum(numeric_only=True)
    elif freq == 'Q':
        d['CUSTOM_Q'] = d[date_col].apply(custom_quarter)
        return d.groupby('CUSTOM_Q').sum(numeric_only=True)
    else:
        return d.set_index(date_col)

def make_gridstack_export_page(charts_dict, layout, canvas_bg):
    items_html = []
    layout_map = {item['id']: item for item in (layout or [])}
    i = 0
    for cid, meta in charts_dict.items():
        l = layout_map.get(cid, {})
        x = l.get('x', (i*6) % 12)
        y = l.get('y', (i//2)*5)
        w = l.get('w', 6)
        h = l.get('h', 5)
        item = f'''<div class="grid-stack-item" data-gs-id="{cid}" data-gs-x="{x}" data-gs-y="{y}" data-gs-width="{w}" data-gs-height="{h}" data-gs-min-width="4" data-gs-min-height="3">
  <div class="grid-stack-item-content">
    <div class="card">
      <div class="card-header">{meta['title']}</div>
      <div class="card-body">{meta['html']}</div>
    </div>
  </div>
</div>'''
        items_html.append(item)
        i += 1

    page = f"""<!doctype html>
<html>
<head>
  <meta charset="utf-8"/>
  <meta name="viewport" content="width=device-width,initial-scale=1"/>
  <title>Exported Dashboard</title>
  <link href="https://cdn.jsdelivr.net/npm/gridstack@8/dist/gridstack.min.css" rel="stylesheet" />
  <style>
    body {{ background: {canvas_bg}; margin: 10px; font-family: Arial, sans-serif; }}
    .grid-stack {{ min-height: 80vh; }}
    .grid-stack-item-content {{ background: transparent; box-shadow: 0 2px 6px rgba(0,0,0,0.08); border-radius:8px; overflow:hidden; }}
    .card-header {{ padding:8px 12px; font-weight:600; background: rgba(255,255,255,0.95); cursor:move; }}
    .card-body {{ padding:6px; background: rgba(255,255,255,0.98); }}
  </style>
  <script src="https://cdn.plot.ly/plotly-latest.min.js"></script>
  <script src="https://cdn.jsdelivr.net/npm/gridstack@8/dist/gridstack-h5.js"></script>
</head>
<body>
  <div class="grid-stack">
    {''.join(items_html)}
  </div>
  <script>
    const grid = GridStack.init({{
      column: 12,
      float: true,
      cellHeight: 80,
      draggable: {{ handle: '.card-header' }},
      resizable: {{ handles: 'se, e, s, ne, nw, sw' }}
    }});
  </script>
</body>
</html>"""
    return page

# -------------------- Session defaults --------------------
if 'charts' not in st.session_state:
    st.session_state.charts = {}  # id -> {title, html, type, height}
if 'layout' not in st.session_state:
    st.session_state.layout = []
if 'uploaded_name' not in st.session_state:
    st.session_state.uploaded_name = None
if 'df_raw' not in st.session_state:
    st.session_state.df_raw = None

# -------------------- UI --------------------
st.title("📦 Generic Dashboard Builder — any dataset")

with st.sidebar:
    st.header("Data")
    uploaded = st.file_uploader("Upload CSV or Excel", type=["csv", "xls", "xlsx"])
    st.markdown("---")
    st.header("Canvas")
    canvas_bg = st.color_picker("Canvas background color", "#ffffff")
    st.markdown("---")
    st.header("Export")
    if st.button("Export dashboard HTML"):
        if st.session_state.charts:
            exported = make_gridstack_export_page(st.session_state.charts, st.session_state.layout, canvas_bg)
            st.download_button("Download dashboard HTML", data=exported.encode('utf-8'), file_name="dashboard_export.html", mime="text/html")
        else:
            st.warning("No charts to export.")
    if st.button("Download charts ZIP"):
        if st.session_state.charts:
            mem = io.BytesIO()
            with zipfile.ZipFile(mem, mode='w') as zf:
                zf.writestr('dashboard.html', make_gridstack_export_page(st.session_state.charts, st.session_state.layout, canvas_bg))
                for cid, meta in st.session_state.charts.items():
                    zf.writestr(f'charts/{cid}.html', meta['html'])
            mem.seek(0)
            st.download_button("Download ZIP", data=mem, file_name="dashboard_charts.zip")
        else:
            st.warning("No charts to include.")

# -------------------- Load Data --------------------
if uploaded is not None:
    try:
        df = read_file(uploaded)
        st.session_state.df_raw = df.copy()
        st.session_state.uploaded_name = uploaded.name
        st.success(f"Loaded {uploaded.name} — {df.shape[0]} rows, {df.shape[1]} columns")
    except Exception as e:
        st.error(f"Failed to read file: {e}")
        st.stop()

if st.session_state.df_raw is None:
    st.info("Upload a CSV or Excel file to get started.")
    st.stop()

df = st.session_state.df_raw.copy()

# detect columns
date_cols, numeric_cols, category_cols, df = detect_column_types(df)
all_cols = list(df.columns)

# -------------------- Filters & Timeframe --------------------
st.header("🎯 Filters & Timeframe")
col1, col2, col3 = st.columns(3)
with col1:
    date_col = st.selectbox("Date column (optional)", options=[None] + date_cols, index=0)
    timeframe = st.selectbox("Timeframe (aggregation)", ["None", "Daily", "Weekly", "Monthly", "Quarterly"])
with col2:
    cat_col = st.selectbox("Category column (optional)", options=[None] + category_cols, index=0)
    cat_values = None
    if cat_col:
        cat_values = st.multiselect("Filter categories", options=sorted(df[cat_col].dropna().unique()))
with col3:
    num_col = st.selectbox("Numeric column for slider (optional)", options=[None] + numeric_cols, index=0)
    num_range = None
    if num_col:
        lo = float(df[num_col].min())
        hi = float(df[num_col].max())
        num_range = st.slider("Numeric range", min_value=lo, max_value=hi, value=(lo, hi))

# apply filters
df_filtered = df.copy()
if date_col:
    if not pd.api.types.is_datetime64_any_dtype(df_filtered[date_col]):
        df_filtered[date_col] = pd.to_datetime(df_filtered[date_col], errors='coerce')
if date_col and timeframe != "None":
    freq_map = {"Daily": "D", "Weekly": "W", "Monthly": "M", "Quarterly": "Q"}
    df_agg = aggregate_timeframe(df_filtered, date_col, freq_map[timeframe])
    df_display = df_agg
else:
    df_display = df_filtered.set_index(date_col) if date_col in df_filtered.columns else df_filtered

if cat_col and cat_values:
    df_display = df_display[df_display[cat_col].isin(cat_values)]
if num_col and num_range:
    df_display = df_display[(df_display[num_col] >= num_range[0]) & (df_display[num_col] <= num_range[1])]

st.markdown(f"Filtered rows / groups: **{len(df_display)}**")

# -------------------- DAX-like measures --------------------
st.header("📐 Custom Measures (DAX-like)")
with st.expander("Create new calculated column (pandas.eval)"):
    measure_name = st.text_input("New column name (e.g. Profit)")
    measure_expr = st.text_input("Expression using column names (e.g. Revenue - Cost)")
    if st.button("Create measure"):
        if not measure_name or not measure_expr:
            st.error("Provide both a column name and an expression.")
        else:
            st.session_state.df_raw = safe_create_measure(st.session_state.df_raw, measure_expr, measure_name)
            df = st.session_state.df_raw.copy()
            date_cols, numeric_cols, category_cols, df = detect_column_types(df)
            st.success(f"Created column '{measure_name}'. Reload the chart builder to use it.")
            st.experimental_rerun()

# -------------------- Chart & Metric Builder --------------------
st.header("📊 Create metric card or chart")
b1, b2 = st.columns([2, 1])
with b1:
    widget_type = st.selectbox("Widget type", ["Metric card", "Chart"])
    if widget_type == "Metric card":
        metric_col = st.selectbox("Numeric column for metric", options=[None] + numeric_cols, index=0)
        agg_func = st.selectbox("Aggregation for metric", ["sum", "mean", "last", "count"])
        metric_title = st.text_input("Metric title")
    else:
        chart_type = st.selectbox("Chart type", ["bar", "line", "scatter", "histogram", "pie"])
        x_col = st.selectbox("X-axis (column)", options=[None] + all_cols, index=0)
        y_col = st.selectbox("Y-axis (numeric)", options=[None] + numeric_cols, index=0)
        color_col = st.selectbox("Color / group (optional)", options=[None] + all_cols, index=0)
        agg = st.selectbox("Aggregation (for bar)", ["sum", "mean", "count", "median"])
        chart_title = st.text_input("Chart title")
with b2:
    chart_color = st.color_picker("Widget main color", "#636EFA")
    widget_height = st.number_input("Widget height (px)", min_value=150, max_value=1000, value=360)
    add_widget_btn = st.button("Add widget")

# Build selected widget and add to session_state
if add_widget_btn:
    try:
        cid = str(uuid.uuid4())
        if widget_type == "Metric card":
            if not metric_col:
                st.error("Choose a numeric column for metric.")
            else:
                series = df_display[metric_col]
                if agg_func == 'sum':
                    val = series.sum()
                elif agg_func == 'mean':
                    val = series.mean()
                elif agg_func == 'last':
                    val = series.iloc[-1] if len(series) else None
                elif agg_func == 'count':
                    val = series.count()
                display_html = f"<div style='padding:8px; font-size:28px; font-weight:600;'>{metric_title or metric_col}</div>"
                display_html += f"<div style='padding:6px; font-size:22px;'>{val:,}</div>"
                # tiny sparkline
                try:
                    spark = px.line(series.reset_index(drop=True), y=metric_col if hasattr(series, 'name') else 0, height=70)
                    spark.update_layout(autosize=True, margin=dict(l=20, r=10, t=10, b=20))
                    spark_html = fig_to_html_snippet(spark)
                except Exception:
                    spark_html = ""
                st.session_state.charts[cid] = {
                    'title': metric_title or metric_col,
                    'html': display_html + spark_html,
                    'type': 'metric',
                    'height': widget_height
                }
                # WIDER & TALLER default tile
                st.session_state.layout.append({'id': cid, 'x': 0, 'y': 0, 'w': 6, 'h': 3})
                st.success("Metric card added to canvas.")
        else:
            # create chart
            dff = df_display.reset_index() if hasattr(df_display, 'index') else df_display
            fig = None
            if chart_type == 'bar':
                if not x_col:
                    st.error("Choose X-axis for bar chart.")
                else:
                    if y_col:
                        if agg != 'count':
                            df_agg = dff.groupby(x_col)[y_col].agg(agg).reset_index()
                            fig = px.bar(df_agg, x=x_col, y=y_col, color=color_col if color_col else None,
                                         title=chart_title or "Bar chart", height=widget_height)
                        else:
                            df_agg = dff.groupby(x_col).size().reset_index(name='count')
                            fig = px.bar(df_agg, x=x_col, y='count', title=chart_title or "Bar chart", height=widget_height)
                    else:
                        df_agg = dff.groupby(x_col).size().reset_index(name='count')
                        fig = px.bar(df_agg, x=x_col, y='count', title=chart_title or "Bar chart", height=widget_height)
            elif chart_type == 'line':
                fig = px.line(dff, x=x_col, y=y_col, color=color_col if color_col else None,
                              title=chart_title or "Line chart", height=widget_height)
            elif chart_type == 'scatter':
                fig = px.scatter(dff, x=x_col, y=y_col, color=color_col if color_col else None,
                                 title=chart_title or "Scatter chart", height=widget_height)
            elif chart_type == 'histogram':
                target = y_col if y_col else x_col
                fig = px.histogram(dff, x=target, title=chart_title or "Histogram", height=widget_height)
            elif chart_type == 'pie':
                if not x_col:
                    st.error("Choose X-axis (category) for pie chart.")
                else:
                    if y_col:
                        df_agg = dff.groupby(x_col)[y_col].sum().reset_index()
                        fig = px.pie(df_agg, names=x_col, values=y_col, title=chart_title or "Pie chart", height=widget_height)
                    else:
                        df_agg = dff[x_col].value_counts().reset_index()
                        df_agg.columns = [x_col, 'count']
                        fig = px.pie(df_agg, names=x_col, values='count', title=chart_title or "Pie chart", height=widget_height)

            if fig:
                fig.update_layout(
                    plot_bgcolor='rgba(0,0,0,0)',
                    autosize=True,  # let Plotly fill the card width
                    margin=dict(l=40, r=20, t=40, b=40)
                )
                try:
                    fig.update_traces(marker_color=chart_color)
                except Exception:
                    pass
                st.session_state.charts[cid] = {
                    'title': chart_title or chart_type,
                    'html': fig_to_html_snippet(fig),
                    'type': chart_type,
                    'height': widget_height
                }
                # WIDER & TALLER default tile for charts (prevents "skinny" look)
                st.session_state.layout.append({'id': cid, 'x': 0, 'y': 0, 'w': 6, 'h': 5})
                st.success("Chart added to canvas.")
    except Exception as e:
        st.error(f"Failed to add widget: {e}")

# -------------------- Canvas (GridStack in iframe) --------------------
st.header("🖱️ Canvas — drag & resize (live)")

def build_canvas_html(charts_dict, layout, canvas_bg):
    layout_map = {item['id']: item for item in (layout or [])}
    items = []
    i = 0
    for cid, meta in charts_dict.items():
        l = layout_map.get(cid, {})
        x = l.get('x', (i*6) % 12)
        y = l.get('y', (i//2)*5)
        w = l.get('w', 6)
        h = l.get('h', 5)
        item_html = f'''
<div class="grid-stack-item"
     gs-id="{cid}"
     data-gs-x="{x}" data-gs-y="{y}"
     data-gs-width="{w}" data-gs-height="{h}"
     data-gs-min-width="4" data-gs-min-height="3"
     data-gs-id="{cid}">
  <div class="grid-stack-item-content">
    <div class="card" style="height:100%;">
      <div class="card-header" style="display:flex;justify-content:space-between;align-items:center;padding:6px 10px;background:rgba(255,255,255,0.95);cursor:move;">
        <div style="font-weight:600;">{meta['title']}</div>
        <div style="font-size:11px;color:#666;">{cid[:8]}</div>
      </div>
      <div class="card-body" style="padding:4px; background: rgba(255,255,255,0.98);">{meta['html']}</div>
    </div>
  </div>
</div>
'''
        items.append(item_html)
        i += 1

    html = f'''
<!doctype html>
<html>
<head>
  <meta charset="utf-8"/>
  <meta name="viewport" content="width=device-width,initial-scale=1"/>
  <link href="https://cdn.jsdelivr.net/npm/gridstack@8/dist/gridstack.min.css" rel="stylesheet" />
  <style>
    html, body {{ height: 100%; }}
    body {{ margin:0; padding:8px; background: {canvas_bg}; font-family: Arial, sans-serif; }}
    .grid-stack {{ min-height: 720px; }}
    .grid-stack-item-content {{ background: transparent; border-radius:8px; box-shadow: 0 2px 6px rgba(0,0,0,0.08); overflow:hidden; }}
    .card-body > div.plotly-graph-div {{ width: 100% !important; }} /* keep Plotly at full card width */
  </style>
  <script src="https://cdn.plot.ly/plotly-latest.min.js"></script>
  <script src="https://cdn.jsdelivr.net/npm/gridstack@8/dist/gridstack-h5.js"></script>
</head>
<body>
  <div class="grid-stack">
    {''.join(items)}
  </div>

<script>
  (function() {{
    const grid = GridStack.init({{
      column: 12,
      float: true,
      cellHeight: 80,
      draggable: {{ handle: '.card-header' }},
      resizable: {{ handles: 'se, e, s, ne, nw, sw' }}
    }});
  }})();
</script>
</body>
</html>
'''
    return html

canvas_html = build_canvas_html(st.session_state.charts, st.session_state.layout, canvas_bg)
components.html(canvas_html, height=760, scrolling=True)

with st.expander("Current initial layout (session_state)"):
    if st.session_state.layout:
        st.dataframe(pd.DataFrame(st.session_state.layout))
    else:
        st.write("No layout yet — add widgets and drag/resize them.")

# -------------------- AI Insights (optional) --------------------
st.header("🔍 AI Insights (optional)")
insight_cols = st.multiselect("Columns to include in insight", options=list(df.columns), default=list(df.columns)[:4])
if st.button("Generate insights (OpenAI)"):
    try:
        import openai
        api_key = os.environ.get('OPENAI_API_KEY')
        if not api_key:
            st.error("Set OPENAI_API_KEY in environment to use AI insights.")
        else:
            openai.api_key = api_key
            sample = df[insight_cols].head(200).to_csv(index=False)
            system = "You are a data analyst. Provide concise insights and recommended visualizations."
            prompt = f"Data (CSV):\n{sample}\n\nProvide up to 8 insights and 3 suggested charts."
            completion = openai.ChatCompletion.create(
                model='gpt-4o-mini',
                messages=[{"role":"system","content":system},{"role":"user","content":prompt}],
                max_tokens=400
            )
            answer = completion['choices'][0]['message']['content']
            st.markdown(answer)
    except Exception as e:
        st.error(f"AI insights failed: {e}")

# -------------------- Cleanup / Manage widgets --------------------
st.sidebar.markdown("---")
if st.sidebar.button("Clear all widgets & layout"):
    st.session_state.charts = {}
    st.session_state.layout = []
    st.experimental_rerun()

remove_id = st.sidebar.text_input("Remove widget by id prefix")
if st.sidebar.button("Remove matching widget(s)"):
    if remove_id:
        to_remove = [k for k in st.session_state.charts.keys() if k.startswith(remove_id)]
        for k in to_remove:
            st.session_state.charts.pop(k, None)
        st.session_state.layout = [l for l in st.session_state.layout if l['id'] not in to_remove]
        st.sidebar.success(f"Removed {len(to_remove)} widget(s).")
        st.experimental_rerun()

st.info("Create widgets, then drag & resize them on the canvas (grab the card header). Export creates a standalone HTML with the current widgets.")
