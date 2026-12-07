# app.py
import streamlit as st
import numpy as np
import pandas as pd
import time
import plotly.graph_objects as go

# try cubic interp, fallback to linear if scipy missing
try:
    from scipy.interpolate import interp1d
    SCIPY_AVAILABLE = True
except Exception:
    SCIPY_AVAILABLE = False

st.set_page_config(layout="wide", page_title="COTA Live Simulation")
st.title("COTA Live Simulation, Driven Trace, Optimal Line, Telemetry")

# --------- Track definition (simplified COTA-like centerline) ----------
# Points chosen to approximate the flow of COTA. Replace with GPS points if available.
center_pts = np.array([
    [0, 0],
    [60, 18],
    [120, 50],
    [180, 110],
    [220, 170],
    [240, 230],
    [220, 270],
    [170, 300],
    [110, 300],
    [60, 280],
    [30, 240],
    [10, 190],
    [0, 140],
    [-10, 95],
    [-20, 60],
    [0, 25],
    [40, 8],
    [80, 0],
    [120, 6],
    [160, 26],
    [180, 50],
    [160, 80],
    [120, 100],
    [70, 90],
    [30, 60],
    [0, 0]
], dtype=float)

# parameterize centerline by cumulative distance
deltas = np.diff(center_pts, axis=0)
seglen = np.hypot(deltas[:,0], deltas[:,1])
cumlen = np.concatenate(([0.0], np.cumsum(seglen)))
total_len = cumlen[-1]

# smooth centerline with interpolation
num_smooth = 1200
t_orig = cumlen / total_len
t_smooth = np.linspace(0.0, 1.0, num_smooth)

if SCIPY_AVAILABLE:
    fx = interp1d(t_orig, center_pts[:,0], kind='cubic')
    fy = interp1d(t_orig, center_pts[:,1], kind='cubic')
    smooth_x = fx(t_smooth)
    smooth_y = fy(t_smooth)
else:
    smooth_x = np.interp(t_smooth, t_orig, center_pts[:,0])
    smooth_y = np.interp(t_smooth, t_orig, center_pts[:,1])

smooth_pts = np.vstack((smooth_x, smooth_y)).T

# compute normals to make track width
# tangent vectors
tx = np.gradient(smooth_x)
ty = np.gradient(smooth_y)
# normalize
tnorm = np.hypot(tx, ty)
tnorm[tnorm == 0] = 1.0
nx = -ty / tnorm
ny = tx / tnorm

track_half_width = 12.0  # visible half width in same units as track coords
left_x = smooth_x + nx * track_half_width
left_y = smooth_y + ny * track_half_width
right_x = smooth_x - nx * track_half_width
right_y = smooth_y - ny * track_half_width

# optimal racing line (offset inward a bit)
optimal_offset = -6.0
opt_x = smooth_x + nx * optimal_offset
opt_y = smooth_y + ny * optimal_offset

# --------- simulation parameters ----------
laps = 20
steps_per_lap = 200  # smooth animation steps per lap
total_steps = laps * steps_per_lap
update_interval = 0.08  # seconds between UI frames
realtime_factor = st.sidebar.slider("Realtime factor", 0.2, 2.0, 1.0, 0.1)
# realistic lap times in seconds (range around 90-100s typical)
base_lap = 95.0
lap_variation = st.sidebar.slider("Lap time variation (s)", 0.5, 6.0, 2.2, 0.1)

# telemetry history containers
history_x = []
history_y = []
history_lap = []
history_time_stamp = []
history_lap_time = []
history_tire = []
history_fuel = []

# UI layout
col_map, col_right = st.columns([2, 1])
with col_map:
    map_placeholder = st.empty()
with col_right:
    st.subheader("Telemetry")
    lap_text = st.empty()
    lap_time_text = st.empty()
    lap_progress_text = st.empty()
    tire_text = st.empty()
    fuel_text = st.empty()
    decision_text = st.empty()
    st.markdown("")  # spacer
    st.subheader("Controls")
    start_btn = st.button("Start Simulation")
    stop_btn = st.button("Stop Simulation")
    st.write("Use sidebar to tune speed and variation.")

# function: compute lap time for a given lap index
def sample_lap_time(lap_idx):
    # small random trend per lap
    rng = np.random.RandomState(1000 + lap_idx)
    noise = rng.normal(scale=lap_variation)
    # occasional faster laps due to clean air
    bias = -1.5 if (lap_idx % 7 == 0) else 0.0
    return max(80.0, base_lap + bias + noise)

# decision rule
def pit_decision(tire_wear, fuel_level, lap_delta):
    score = 0
    if tire_wear > 72:
        score += 60
    if lap_delta > 0.008:
        score += 20
    if fuel_level < 8:
        score += 20
    if score >= 60:
        return "PIT NOW", "red"
    if score >= 30:
        return "Monitor Tires", "orange"
    return "Stay Out", "green"

# prepare plotly figure base with wide track and optimal line
def build_base_fig():
    fig = go.Figure()
    # fill track area polygon: left boundary then reversed right boundary
    xs = np.concatenate([left_x, right_x[::-1], left_x[:1]])
    ys = np.concatenate([left_y, right_y[::-1], left_y[:1]])
    fig.add_trace(go.Scatter(x=xs, y=ys, fill="toself", mode="none",
                             marker=dict(color="lightgray"), showlegend=False, opacity=0.95))
    # centerline faint
    fig.add_trace(go.Scatter(x=smooth_x, y=smooth_y, mode="lines",
                             line=dict(color="darkgray", width=2), name="Centerline"))
    # optimal line
    fig.add_trace(go.Scatter(x=opt_x, y=opt_y, mode="lines",
                             line=dict(color="green", width=2, dash="dash"), name="Optimal Line"))
    # initial driven path (empty)
    fig.add_trace(go.Scatter(x=[], y=[], mode="lines", line=dict(color="blue", width=3), name="Driven Trace"))
    # car marker
    fig.add_trace(go.Scatter(x=[smooth_x[0]], y=[smooth_y[0]], mode="markers+text",
                             marker=dict(size=12, color="red"), text=["Car"], textposition="top center",
                             name="Car"))
    fig.update_layout(height=720, margin=dict(l=0, r=0, t=30, b=0),
                      xaxis=dict(visible=False), yaxis=dict(visible=False),
                      legend=dict(yanchor="top", y=0.99, xanchor="left", x=0.01))
    return fig

# control state
running = False
if 'sim_running' not in st.session_state:
    st.session_state.sim_running = False
if 'stop_request' not in st.session_state:
    st.session_state.stop_request = False

if start_btn:
    st.session_state.sim_running = True
    st.session_state.stop_request = False
if stop_btn:
    st.session_state.stop_request = True
    st.session_state.sim_running = False

# main simulation loop
if st.session_state.sim_running:
    running = True
else:
    running = False

fig_base = build_base_fig()
map_display = map_placeholder.plotly_chart(fig_base, use_container_width=True)

# precompute lap times
lap_times = [sample_lap_time(i) for i in range(laps)]

# simulation variables
step = 0
start_time_wall = time.time()
sim_start_wall = start_time_wall
sim_elapsed = 0.0

# If user clicked start, run loop
if running:
    # reset history
    history_x.clear()
    history_y.clear()
    history_lap.clear()
    history_time_stamp.clear()
    history_lap_time.clear()
    history_tire.clear()
    history_fuel.clear()

    # initial state
    current_lap = 1
    time_into_lap = 0.0
    car_total_dist_per_lap = total_len
    total_elapsed_sim = 0.0

    # fuel and tire base
    init_fuel = 100.0
    init_tire = 0.0

    # loop until stop or end of laps
    while step < total_steps and not st.session_state.stop_request:
        # compute simulated wall delta and map to simulated seconds
        frame_wall = time.time()
        # advance simulated time by update_interval * realtime_factor
        sim_advance = update_interval * realtime_factor
        total_elapsed_sim += sim_advance
        # derive which lap and fraction of lap we are on
        # map elapsed to lap progress using lap_times sequence repeating
        # compute cumulative lap time thresholds
        lap_cum = np.cumsum(lap_times)
        # if passed end, cap
        if total_elapsed_sim >= lap_cum[-1]:
            total_elapsed_sim = lap_cum[-1] - 0.001

        lap_idx = np.searchsorted(lap_cum, total_elapsed_sim)
        current_lap = lap_idx + 1
        time_at_lap_start = lap_cum[lap_idx-1] if lap_idx > 0 else 0.0
        time_into_lap = total_elapsed_sim - time_at_lap_start
        this_lap_time = lap_times[lap_idx]

        frac_of_lap = (time_into_lap / this_lap_time) % 1.0
        # which index along smooth path
        idx_along = int(frac_of_lap * (len(smooth_x)-1))
        x = smooth_x[idx_along]
        y = smooth_y[idx_along]

        # append to history
        history_x.append(x)
        history_y.append(y)
        history_lap.append(current_lap)
        history_time_stamp.append(total_elapsed_sim)

        # compute telemetry values
        # lap_time reported when crossing lap boundary, so we estimate current instantaneous lap pace
        # lap delta as small relative change vs previous lap base
        prev_lap_base = lap_times[lap_idx-1] if lap_idx > 0 else lap_times[0]
        lap_delta = (this_lap_time - prev_lap_base) / prev_lap_base if prev_lap_base != 0 else 0.0

        # tire wear and fuel degrade linearly per lap
        tire_wear = min(100.0, init_tire + (current_lap-1) * (100.0 / (laps * 1.2)))
        fuel_level = max(0.0, init_fuel - (total_elapsed_sim / lap_cum[-1]) * init_fuel)

        history_lap_time.append(this_lap_time)
        history_tire.append(tire_wear)
        history_fuel.append(fuel_level)

        # decision
        decision, color = pit_decision(tire_wear, fuel_level, lap_delta)

        # build fig update
        fig = go.Figure()
        # fill track area
        xs = np.concatenate([left_x, right_x[::-1], left_x[:1]])
        ys = np.concatenate([left_y, right_y[::-1], left_y[:1]])
        fig.add_trace(go.Scatter(x=xs, y=ys, fill="toself", mode="none",
                                 marker=dict(color="lightgray"), showlegend=False, opacity=0.95))
        # centerline
        fig.add_trace(go.Scatter(x=smooth_x, y=smooth_y, mode="lines",
                                 line=dict(color="darkgray", width=2), name="Centerline"))
        # optimal line
        fig.add_trace(go.Scatter(x=opt_x, y=opt_y, mode="lines",
                                 line=dict(color="green", width=2, dash="dash"), name="Optimal Line"))
        # driven trace so far
        fig.add_trace(go.Scatter(x=np.array(history_x), y=np.array(history_y), mode="lines",
                                 line=dict(color="blue", width=3), name="Driven Trace"))
        # car marker
        fig.add_trace(go.Scatter(x=[x], y=[y], mode="markers",
                                 marker=dict(size=14, color="red"), name="Car"))
        fig.update_layout(height=720, margin=dict(l=0, r=0, t=30, b=0),
                          xaxis=dict(visible=False), yaxis=dict(visible=False),
                          showlegend=False)
        map_placeholder.plotly_chart(fig, use_container_width=True)

        # update telemetry panel
        lap_text.metric("Lap", f"{current_lap}/{laps}")
        lap_time_text.metric("Lap time (s)", f"{this_lap_time:.2f}")
        lap_progress_text.metric("Lap progress", f"{int(frac_of_lap*100)}%")
        tire_text.metric("Tire wear %", f"{tire_wear:.1f}")
        fuel_text.metric("Fuel %", f"{fuel_level:.1f}")
        decision_text.markdown(
            f"<div style='background-color:{color};padding:12px;border-radius:6px;text-align:center'>"
            f"<b style='color:white'>{decision}</b></div>", unsafe_allow_html=True
        )

        # advance step and sleep to control wall time speed
        step += 1
        # adapt sleep to keep smooth frame rate and realtime factor
        sleep_time = update_interval
        time.sleep(sleep_time)
        # allow user to stop
        if st.session_state.stop_request:
            break

    st.session_state.sim_running = False
    st.success("Simulation finished or stopped by user.")

else:
    st.info("Press Start Simulation to run. Use sidebar to tune realtime factor and lap variation.")
