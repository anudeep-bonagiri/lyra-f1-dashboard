import matplotlib.pyplot as plt

def draw_track(track_df, drs_zones, pit_entry, pit_exit, car_position=None):
    fig, ax = plt.subplots(figsize=(8, 8))
    ax.plot(track_df['X'], track_df['Y'], color='gray', linewidth=1.5)

    # Highlight DRS zones
    for start, end in drs_zones:
        drs_zone = track_df[(track_df['Distance'] >= start) & (track_df['Distance'] <= end)]
        ax.plot(drs_zone['X'], drs_zone['Y'], color='green', linewidth=3)

    # Mark pit entry/exit
    pit_entry_df = track_df[track_df['Distance'].between(pit_entry - 5, pit_entry + 5)]
    pit_exit_df = track_df[track_df['Distance'].between(pit_exit - 5, pit_exit + 5)]
    ax.scatter(pit_entry_df['X'], pit_entry_df['Y'], color='red', label='Pit Entry')
    ax.scatter(pit_exit_df['X'], pit_exit_df['Y'], color='blue', label='Pit Exit')

    # Mark car position
    if car_position:
        x, y, _ = car_position
        ax.scatter(x, y, color='orange', s=80, label='Car')

    ax.legend()
    ax.axis('off')
    return fig
