import streamlit as st
import pandas as pd
import numpy as np
import time
import plotly.graph_objects as go
from scipy.interpolate import interp1d

st.set_page_config(layout="wide")
st.title("🏎️ Circuit of the Americas Live Strategy Dashboard")

# Simplified COTA layout (hand-shaped)
track_pts = [
    (0, 0), (50, 20), (100, 60), (150, 110), (180, 170),
    (200, 230), (170, 270), (120, 290), (70, 270), (40, 230),
    (20, 180), (0, 120), (-20, 80), (-30, 40), (0, 10)
]
track_x, track_y = zip(*track_pts)

# Smooth the track using interpolation
num_interp = 500
t = np.linspace(0, 1, len(track_x))
interp_x = interp1d(t, track_x, kind='cubic')
interp_y = interp1d(t, track_y, kind='cubic')

t_smooth = np.linspace(0, 1, num_interp)
smooth_x = interp_x(t_smooth)
smooth_y = interp_y(t_smooth)

# Generate an optimal line (slightly offset)
optimal_x = smooth_x * 0.98
optimal_y = smooth_y * 0.98

# Simulation setup
laps = 20
update_interval = 0.3
np.random.seed(42)

data = []
tire_wear = 0
fuel = 100
lap_time_base = 90

for lap in range(1, laps + 1):
    lap_time = lap_time_base + np.random.normal(0, 0.8) + (lap * 0.4)
    tire_wear += np.random.uniform(3, 5)
    fuel -= np.random.uniform(3, 6)
    data.append([lap, lap_time, tire_wear, fuel])
df = pd.DataFrame(data, columns=["lap", "lap_time", "tire_wear", "fuel"])

# Layout
col1, col2 = st.columns([1.6, 1])
with col1:
    st.subheader("Track Simulation")
    track_plot = st.empty()
with col2:
    st.subheader("Telemetry & Pit Strategy")
    lap_chart = st.empty()
    decision_card = st.empty()

def get_decision(tire_wear, lap_delta):
    if tire_wear > 70 or lap_delta > 0.6:
        return "PIT NOW", "red"
    elif tire_wear > 45:
        return "Monitor Tires", "yellow"
    else:
        return "Stay Out", "green"

# Simulation loop
prev_lap_time = df.loc[0, "lap_time"]

for lap_idx, row in df.iterrows():
    lap = row["lap"]
    lap_time = row["lap_time"]
    tire_wear = row["tire_wear"]
    fuel = row["fuel"]

    lap_delta = (lap_time - prev_lap_time) / prev_lap_time
    prev_lap_time = lap_time

    # Animate car smoothly along the track path
    steps = 20
    for step in range(steps):
        frac = (lap - 1 + step / steps) / laps
        pos_idx = int(frac * (len(smooth_x) - 1))
        x = smooth_x[pos_idx]
        y = smooth_y[pos_idx]

        fig = go.Figure()
        # Track
        fig.add_trace(go.Scatter(x=smooth_x, y=smooth_y, mode="lines",
                                 line=dict(color="gray", width=4), name="Track"))
        # Optimal Line
        fig.add_trace(go.Scatter(x=optimal_x, y=optimal_y, mode="lines",
                                 line=dict(color="green", width=2, dash="dot"), name="Optimal Line"))
        # Car
        fig.add_trace(go.Scatter(x=[x], y=[y], mode="markers",
                                 marker=dict(size=14, color="blue"), name="Car"))
        fig.update_layout(height=450, margin=dict(l=0, r=0, t=0, b=0),
                          xaxis=dict(visible=False), yaxis=dict(visible=False),
                          showlegend=False)
        track_plot.plotly_chart(fig, use_container_width=True)

        time.sleep(update_interval)

    # Lap chart update
    fig2 = go.Figure()
    fig2.add_trace(go.Scatter(x=df["lap"][:lap_idx+1], y=df["lap_time"][:lap_idx+1],
                              mode="lines+markers", name="Lap Time"))
    fig2.update_layout(xaxis_title="Lap", yaxis_title="Lap Time (s)", height=250)
    lap_chart.plotly_chart(fig2, use_container_width=True)

    # Decision logic
    decision, color = get_decision(tire_wear, lap_delta)
    decision_card.markdown(
        f"""
        <div style='background-color:{color};padding:18px;border-radius:8px;text-align:center'>
        <h3 style='color:white;'>{decision}</h3>
        <p style='color:white;'>Lap {lap} | Tire Wear {tire_wear:.1f}% | Fuel {fuel:.1f}%</p>
        </div>
        """,
        unsafe_allow_html=True
    )