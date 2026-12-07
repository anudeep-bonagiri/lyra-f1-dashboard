import streamlit as st
import time
from track_data import load_track_data, get_drs_zones, get_pit_entry_exit
from visualization import build_base_fig, update_car
from ui_elements import sidebar_controls, header

header()
lap, speed, pit_button = sidebar_controls()

year, gp, session_type = 2023, "Austin", "R"
session_data, telemetry = load_track_data(year, gp, session_type)
drs_zones = get_drs_zones("Austin")
pits = get_pit_entry_exit("Austin")

fig = build_base_fig(telemetry, drs_zones, pits)
plot_area = st.empty()

driven_path = []

# simulate car moving through telemetry data
for i in range(0, len(telemetry), int(50 * speed)):
    updated_fig = update_car(fig, telemetry, i, driven_path)
    plot_area.plotly_chart(updated_fig, use_container_width=True)
    time.sleep(0.1 / speed)

if pit_button:
    st.success("Pit stop completed. Strategy updated.")
