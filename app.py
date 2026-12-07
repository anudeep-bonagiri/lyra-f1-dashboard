# app.py
# Streamlit COTA-like live simulation with:
# - wider track
# - smoothed centerline (approx COTA)
# - optimal racing line (green dashed)
# - driven trace in blue that grows
# - DRS zone highlighted
# - non-centered driving (average line) using lateral offsets
# - optional FastF1 data source (falls back to synthetic)
#
# Install: pip install streamlit pandas numpy plotly scipy fastf1

import streamlit as st
import numpy as np
import pandas as pd
import time
import plotly.graph_objects as go

# optional imports
try:
    from scipy.interpolate import interp1d
    SCIPY = True
except Exception:
    SCIPY = False

try:
    import fastf1
    FASTF1 = True
except Exception:
    FASTF1 = False

st.set_page_config(layout="wide", page_title="COTA Live Simulation with DRS and Trace")
st.title("COTA Live Simulation with DRS zones, optimal line, and driven trace")

# sidebar controls
st.sidebar.markdown("Controls")
use_fastf1 = st.sidebar.checkbox("Use FastF1 (if available)", value=False)
realtime_factor = st.sidebar.slider("Realtime factor", 0.2, 2.0, 1.0, 0.1)
lap_variation = st.sidebar.slider("Lap time variation (s)", 0.2, 4.0, 1.8, 0.1)
steps_per_lap = st.sidebar.slider("Steps per lap (smoothness)", 100, 600, 250, 50)
track_half_width = st.sidebar.slider("Track half width (visual units)", 6.0, 22.0, 12.0, 1.0)
show_optimal = st.sidebar.checkbox("Show optimal line", value=True)
show_drs = st.sidebar.checkbox("Show DRS zone", value=True)

# simplified, hand-traced approximate COTA centerline (units arbitrary)
# This is an approximation for demo only.
center_pts = np.array([
    [0, 0],[60, 18],[120, 50],[180,110],[220,170],[240,230],[220,270],[170,300],
    [110,300],[60,280],[30,240],[10,190],[0,140],[-10,95],[-20,60],[0,25],
    [40,8],[80,0],[120,6],[160,26],[180,50],[160,80],[120,100],[70,90],
    [30,60],[10,30],[0,0]
], dtype=float)

# parameterize by cumulative distance
deltas = np.diff(center_pts, axis=0)
seglen = np.hypot(deltas[:,0], deltas[:,1])
cumlen = np.concatenate(([0.0], np.cumsum(seglen)))
total_len = cumlen[-1]

# smooth centerline with many points
num_smooth = 1800
t_orig = cumlen / total_len
t_smooth = np.linspace(0.0, 1.0, num_smooth)
if SCIPY:
    fx = interp1d(t_orig, center_pts[:,0], kind='cubic')
    fy = interp1d(t_orig, center_pts[:,1], kind='cubic')
    smooth_x = fx(t_smooth)
    smooth_y = fy(t_smooth)
else:
    smooth_x = np.interp(t_smooth, t_orig, center_pts[:,0])
    smooth_y = np.interp(t_smooth, t_orig, center_pts[:,1])

# tangent and normal vectors for width and offsets
tx = np.gradient(smooth_x)
ty = np.gradient(smooth_y)
speed = np.hypot(tx, ty)
speed[speed == 0] = 1.0
nx = -ty / speed
ny = tx / speed

# generate wide track boundaries
left_x = smooth_x + nx * track_half_width
left_y = smooth_y + ny * track_half_width
right_x = smooth_x - nx * track_half_width
right_y = smooth_y - ny * track_half_width

# optimal racing line (a small inward offset)
optimal_offset = -6.0
opt_x = smooth_x + nx * optimal_offset
opt_y = smooth_y + ny * optimal_offset

# DRS zones: pick two segments by fraction along the path (approx)
# zone is defined as index ranges on smooth path
drs_zones = []
# example DRS zone 1: long straight approx between index a and b
a = int(0.05 * num_smooth)
b = int(0.18 * num_smooth)
drs_zones.append((a, b))
# example DRS zone 2: second straight
c = int(0.45 * num_smooth)
d = int(0.58 * num_smooth)
drs_zones.append((c, d))

# function to compute curvature to vary speed
# curvature formula using derivatives
dx = np.gradient(smooth_x)
dy = np.gradient(smooth_y)
ddx = np.gradient(dx)
ddy = np.gradient(dy)
curv = np.abs(dx * ddy - dy * ddx) / (dx * dx + dy * dy + 1e-9) ** 1.5
# normalize curvature for speed scaling
curv_norm = (curv - curv.min()) / (curv.max() - curv.min() + 1e-9)

# utility: sample realistic lap time based on curvature
def estimate_base_lap_time():
    # base time in seconds
    base = 95.0
    # add small penalty proportional to curvature integral
    penalty = 10.0 * curv_norm.mean()
    return base + penalty

base_lap_time = estimate_base_lap_time()

# optional: try to load a real laps trace with FastF1 if user selected and available
use_fastf1_actual = use_fastf1 and FASTF1
fastf1_lap_coords = None
if use_fastf1_actual:
    try:
        st.sidebar.write("FastF1 detected. Attempting to load sample session. If network blocked this will fail.")
        year = st.sidebar.number_input("FastF1 year", min_value=2018, max_value=2025, value=2023, step=1)
        gp = st.sidebar.text_input("Grand Prix name for FastF1 (case sensitive)", value="United States")
        session_type = st.sidebar.selectbox("Session", ["Q", "R", "S", "FP1", "FP2", "FP3"], index=2)
        if st.sidebar.button("Load FastF1 session"):
            try:
                session = fastf1.get_session(year, gp, session_type)
                session.load()
                laps = session.laps.pick_fastest()
                tel = laps.get_car_data().add_distance()
                # some fastf1 telemetry uses X and Y in meters relative coords
                fx = tel['X'].to_numpy()
                fy = tel['Y'].to_numpy()
                # downsample and embed into smooth arrays
                fastf1_lap_coords = np.vstack((fx, fy)).T
                st.sidebar.success("Loaded FastF1 lap coordinates (may need scaling).")
            except Exception as e:
                st.sidebar.error(f"FastF1 load failed: {e}")
                fastf1_lap_coords = None
    except Exception:
        fastf1_lap_coords = None

# if FastF1 coordinates available, replace smooth arrays (with resampling)
if fastf1_lap_coords is not None:
    # resample to num_smooth
    from scipy.interpolate import splprep, splev
    xp = fastf1_lap_coords[:,0]
    yp = fastf1_lap_coords[:,1]
    tck, u = splprep([xp, yp], s=0)
    u_new = np.linspace(0, 1, num_smooth)
    smooth_x, smooth_y = splev(u_new, tck)
    # recompute normals
    tx = np.gradient(smooth_x); ty = np.gradient(smooth_y)
    speed = np.hypot(tx, ty); speed[speed==0]=1.0
    nx = -ty / speed; ny = tx / speed
    left_x = smooth_x + nx * track_half_width
    left_y = smooth_y + ny * track_half_width
    right_x = smooth_x - nx * track_half_width
    right_y = smooth_y - ny * track_half_width
    opt_x = smooth_x + nx * (optimal_offset)

# UI layout
col_map, col_right = st.columns([2, 1])
with col_map:
    map_pl = st.empty()
with col_right:
    st.subheader("Telemetry")
    lap_metric = st.empty()
    lap_time_metric = st.empty()
    progress_metric = st.empty()
    tire_metric = st.empty()
    fuel_metric = st.empty()
    decision_box = st.empty()
    st.markdown("")  # spacer
    st.subheader("Controls")
    start = st.button("Start")
    stop = st.button("Stop")
    reset = st.button("Reset Trace")

# session state
if 'running' not in st.session_state:
    st.session_state.running = False
if 'stop' not in st.session_state:
    st.session_state.stop = False
if 'trace_x' not in st.session_state:
    st.session_state.trace_x = []
    st.session_state.trace_y = []
if reset:
    st.session_state.trace_x = []
    st.session_state.trace_y = []

if start:
    st.session_state.running = True
    st.session_state.stop = False
if stop:
    st.session_state.stop = True
    st.session_state.running = False

# simulation params
laps = 20
total_steps = laps * steps_per_lap
step = 0
# precompute per-step curvature-based speed factor along path
# higher curvature -> slower speed factor
speed_factor = 1.0 - 0.5 * curv_norm  # between 0.5 and 1.0 roughly

# compute distance along smooth path
dxs = np.diff(smooth_x); dys = np.diff(smooth_y)
dists = np.hypot(dxs, dys)
cum_d = np.concatenate(([0.0], np.cumsum(dists)))
lap_distance = cum_d[-1]

# compute per-step arc-length parameterization for one lap
arc_idxs = np.linspace(0, len(smooth_x)-1, steps_per_lap, dtype=int)

# simulate per-lap times using curvature weighting
per_step_base_speed = 1.0 + (1.0 - curv_norm)  # faster on low curvature
# map arc_idxs to curvature and compute lap time
lap_time_est = ((1.0 / per_step_base_speed[arc_idxs]).sum()) * 0.12 + lap_variation * 0.1
# set base lap time roughly around base_lap_time, we will re-scale
rescale = base_lap_time / lap_time_est
per_step_speed = per_step_base_speed[arc_idxs] * rescale

# main loop (non-blocking style)
if st.session_state.running and not st.session_state.stop:
    start_wall = time.time()
    sim_elapsed = 0.0
    last_update = start_wall
    # random seed for lateral deviation pattern per lap, to simulate average driving line
    rng = np.random.RandomState(42)
    # initial fuel and tire
    init_fuel = 100.0
    init_tire = 0.0

    while step < total_steps and not st.session_state.stop:
        loop_wall = time.time()
        # advance simulated time scaled by realtime_factor
        delta_wall = loop_wall - last_update
        last_update = loop_wall
        sim_elapsed += delta_wall * realtime_factor

        # map sim_elapsed to lap index and fraction inside lap
        # for simplicity compute lap durations as base_lap_time plus small random jitter per lap
        # build cumulative lap lengths (seconds)
        lap_times = []
        for li in range(laps):
            jitter = np.random.normal(scale=lap_variation)
            lap_times.append(max(78.0, base_lap_time + jitter))
        lap_cum = np.cumsum(lap_times)
        if sim_elapsed >= lap_cum[-1]:
            sim_elapsed = lap_cum[-1] - 1e-3

        cur_lap_idx = int(np.searchsorted(lap_cum, sim_elapsed))
        cur_lap = cur_lap_idx + 1
        lap_start_time = lap_cum[cur_lap_idx-1] if cur_lap_idx > 0 else 0.0
        time_into_lap = sim_elapsed - lap_start_time
        frac = (time_into_lap / lap_times[cur_lap_idx]) % 1.0

        # which step along the lap (0..steps_per_lap-1)
        step_in_lap = int(frac * steps_per_lap)
        global_idx = cur_lap_idx * steps_per_lap + step_in_lap

        # index along smooth path
        path_idx = arc_idxs[step_in_lap]  # integer index into smooth arrays

        # simulate lateral offset from centerline to make car not exactly centered
        # average line offset: follow optimal line sometimes, deviate towards inner or outer based on curve and randomness
        curvature_here = curv_norm[path_idx]
        # prefer inside line on corners, outside on exit. Simple heuristic:
        prefer_inside = curvature_here > 0.2
        lateral_noise = rng.normal(scale=1.5) * (0.6 - curvature_here)  # less noise in sharp corners
        lateral_bias = -3.0 if prefer_inside else 3.0
        lateral_offset = lateral_bias * (0.6 * curvature_here) + lateral_noise

        x = smooth_x[path_idx] + nx[path_idx] * lateral_offset
        y = smooth_y[path_idx] + ny[path_idx] * lateral_offset

        # append to trace history
        st.session_state.trace_x.append(x)
        st.session_state.trace_y.append(y)

        # tire and fuel estimates
        tire_wear = min(100.0, init_tire + (cur_lap-1) * (100.0 / (laps * 1.1)))
        fuel_level = max(0.0, init_fuel - ( (cur_lap-1) + frac ) * (100.0 / laps) )

        # lap delta estimate: compare this lap base to previous lap base
        prev_base = lap_times[cur_lap_idx-1] if cur_lap_idx>0 else lap_times[cur_lap_idx]
        lap_delta = (lap_times[cur_lap_idx] - prev_base) / (prev_base + 1e-9)

        # decision
        score = 0
        if tire_wear > 72: score += 60
        if lap_delta > 0.008: score += 20
        if fuel_level < 8: score += 20
        if score >= 60:
            decision = "PIT NOW"; color = "red"
        elif score >= 30:
            decision = "Monitor Tires"; color = "orange"
        else:
            decision = "Stay Out"; color = "green"

        # build figure
        fig = go.Figure()
        # track fill polygon
        xs = np.concatenate([left_x, right_x[::-1], left_x[:1]])
        ys = np.concatenate([left_y, right_y[::-1], left_y[:1]])
        fig.add_trace(go.Scatter(x=xs, y=ys, fill="toself", mode="none",
                                 marker=dict(color="lightgray"), showlegend=False, opacity=0.95))
        # centerline
        fig.add_trace(go.Scatter(x=smooth_x, y=smooth_y, mode="lines",
                                 line=dict(color="darkgray", width=2), name="Centerline"))
        # optimal line
        if show_optimal:
            fig.add_trace(go.Scatter(x=opt_x, y=opt_y, mode="lines",
                                     line=dict(color="green", width=2, dash="dash"), name="Optimal"))

        # DRS highlight areas
        if show_drs:
            for (u,v) in drs_zones:
                # polygon for drs strip between left and right inside that segment
                seg_x = np.concatenate([left_x[u:v+1], right_x[u:v+1][::-1]])
                seg_y = np.concatenate([left_y[u:v+1], right_y[u:v+1][::-1]])
                fig.add_trace(go.Scatter(x=seg_x, y=seg_y, fill="toself", mode="none",
                                         marker=dict(color="rgba(255,0,0,0.12)"), showlegend=False))
                # also draw a centerline overlay for DRS
                mid_x = smooth_x[u:v+1]; mid_y = smooth_y[u:v+1]
                fig.add_trace(go.Scatter(x=mid_x, y=mid_y, mode="lines",
                                         line=dict(color="red", width=2), showlegend=False))

        # driven trace
        fig.add_trace(go.Scatter(x=np.array(st.session_state.trace_x), y=np.array(st.session_state.trace_y),
                                 mode="lines", line=dict(color="blue", width=3), name="Driven Trace"))

        # car marker
        fig.add_trace(go.Scatter(x=[x], y=[y], mode="markers",
                                 marker=dict(size=12, color="magenta"), name="Car"))

        fig.update_layout(height=720, margin=dict(l=0, r=0, t=30, b=0),
                          xaxis=dict(visible=False), yaxis=dict(visible=False),
                          showlegend=False)
        map_pl.plotly_chart(fig, use_container_width=True)

        # update telemetry
        lap_metric.metric("Lap", f"{cur_lap}/{laps}")
        lap_time_metric.metric("Lap time (s)", f"{lap_times[cur_lap_idx]:.2f}")
        progress_metric.metric("Lap progress", f"{int(frac*100)}%")
        tire_metric.metric("Tire wear %", f"{tire_wear:.1f}")
        fuel_metric.metric("Fuel %", f"{fuel_level:.1f}")
        decision_box.markdown(f"<div style='background-color:{color};padding:10px;border-radius:6px;text-align:center'><b style='color:white'>{decision}</b></div>", unsafe_allow_html=True)

        # show a short pause to control wall-clock speed
        time.sleep(0.04)  # small pause to keep UI responsive

        step += 1

    st.session_state.running = False
    st.success("Simulation ended or stopped.")

else:
    st.info("Press Start to run simulation. Tune realtime factor, steps per lap, and show options in the sidebar.")

# new state flags
if "in_pit" not in st.session_state:
    st.session_state.in_pit = False
if "pit_count" not in st.session_state:
    st.session_state.pit_count = 0
if "pit_timer" not in st.session_state:
    st.session_state.pit_timer = 0.0

# define pit entry and exit indices
pit_entry_idx = int(0.94 * num_smooth)
pit_exit_idx = int(0.05 * num_smooth)

# draw pit lane
fig.add_trace(go.Scatter(x=smooth_x[pit_entry_idx:],
                         y=smooth_y[pit_entry_idx:], mode="lines",
                         line=dict(color="gray", width=8, dash="dot"), name="Pit Lane"))

# during loop:
if decision == "PIT NOW" and not st.session_state.in_pit:
    st.session_state.in_pit = True
    st.session_state.pit_timer = time.time()

if st.session_state.in_pit:
    if st.button("Complete Pit"):
        st.session_state.in_pit = False
        st.session_state.pit_count += 1
        fuel = 100.0
        tire = 0.0
