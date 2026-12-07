import streamlit as st

def sidebar_controls():
    st.sidebar.header("Controls")
    lap = st.sidebar.slider("Lap", 1, 20, 1)
    speed = st.sidebar.slider("Playback Speed", 0.5, 5.0, 1.0)
    pit_button = st.sidebar.button("Mark Pit Stop Complete")
    return lap, speed, pit_button

def header():
    st.title("Real-Time Race Strategy Dashboard")
    st.markdown("Displays live F1 telemetry and pit recommendations in real time.")
