import fastf1
import numpy as np

def load_track_data(year=2023, gp="Austin", session_type="R"):
    # enable FastF1 cache (create folder if missing)
    import os
    if not os.path.exists("f1_cache"):
        os.makedirs("f1_cache")
    fastf1.Cache.enable_cache("f1_cache")

    # load session and get telemetry
    session = fastf1.get_session(year, gp, session_type)
    session.load()
    fastest = session.laps.pick_fastest()
    telemetry = fastest.get_telemetry()

    # normalize position columns
    telemetry = telemetry.rename(columns={
        'X': 'x',
        'Y': 'y',
        'xPos': 'x',
        'yPos': 'y'
    })

    # fallback if no position data found
    if 'x' not in telemetry.columns or 'y' not in telemetry.columns:
        t = np.linspace(0, 2 * np.pi, 500)
        telemetry['x'] = np.cos(t) * 1000
        telemetry['y'] = np.sin(t) * 800

    print("Telemetry columns:", telemetry.columns)  # safe inside function
    return session, telemetry


def get_drs_zones(track):
    # dummy DRS zones for now
    return [
        {'start': 50, 'end': 120},
        {'start': 300, 'end': 370}
    ]


def get_pit_entry_exit(track):
    # dummy pit zone for now
    return {'entry': 10, 'exit': 30}
