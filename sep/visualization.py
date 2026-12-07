import plotly.graph_objects as go
import time

print("Telemetry columns:", telemetry.columns)

def build_base_fig(telemetry, drs_zones, pits):
    fig = go.Figure()

    # Track layout
    fig.add_trace(go.Scatter(x=telemetry['x'], y=telemetry['y'],
                             mode="lines", line=dict(color="lightgray", width=10),
                             name="Track"))

    # DRS zones
    for drs in drs_zones:
        fig.add_trace(go.Scatter(
            x=telemetry['x'][drs['start']:drs['end']],
            y=telemetry['Y'][drs['start']:drs['end']],
            mode="lines", line=dict(color="green", width=5),
            name="DRS Zone"
        ))

    # Pit lane
    fig.add_trace(go.Scatter(
        x=telemetry['x'][pits['entry']:pits['exit']],
        y=telemetry['y'][pits['entry']:pits['exit']],
        mode="lines", line=dict(color="red", width=6),
        name="Pit Lane"
    ))

    fig.update_layout(
        height=700, margin=dict(l=0, r=0, t=0, b=0),
        xaxis=dict(visible=False), yaxis=dict(visible=False),
        showlegend=True
    )
    return fig

def update_car(fig, telemetry, idx, driven_path):
    # Append the current car position to the driven path
    driven_path.append((telemetry['x'].iloc[idx], telemetry['y'].iloc[idx]))
    path_x, path_y = zip(*driven_path)

    # Remove old car and driven trace
    fig.data = [trace for trace in fig.data if trace.name not in ["Car", "Driven"]]

    # Add driven path
    fig.add_trace(go.Scatter(
        x=path_x,
        y=path_y,
        mode="lines",
        line=dict(color="blue", width=3),
        name="Driven"
    ))

    # Add car marker
    fig.add_trace(go.Scatter(
        x=[telemetry['x'].iloc[idx]],
        y=[telemetry['y'].iloc[idx]],
        mode="markers",
        marker=dict(size=14, color="orange"),
        name="Car"
    ))

    return fig