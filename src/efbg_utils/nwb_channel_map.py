"""
Build a channel map from an NWB file and check it against the original SpikeGLX .meta file.

Method
------
1. The NWB electrodes table holds one row per recorded channel (id, shank/group, x, y).
   That table IS the channel map, so we read it into a pandas DataFrame.
2. The ground truth is the SpikeGLX .ap.meta file, read independently of the NWB
   conversion (via probeinterface), so the check is not circular.
3. We compare the two geometries and also check that the ElectricalSeries points at
   the right rows of the electrodes table.

Complexity
----------
Only metadata is read, never the raw traces. All steps are O(n) in the number of
channels n (1536 here), except the sort in the comparison, which is O(n log n).

Assumptions (verify these by printing the columns first)
--------------------------------------------------------
* The electrodes table has x/y columns named "rel_x" / "rel_y" and a shank column
  named "group_name". Change the constants below if print(df.columns) shows otherwise.
* The series name is "ElectricalSeriesAP" (taken from your dataset path in cell 22).
"""

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from probeinterface import read_spikeglx

# Column names in the NWB electrodes table (CHECK against df.columns)
X_COL = "rel_x"
Y_COL = "rel_y"
GROUP_COL = "group_name"
SERIES_NAME = "ElectricalSeriesAP"


def get_channel_map(nwbfile):
    """
    Return the electrodes table of an NWB file as a DataFrame (the channel map).

    Works on the in-memory nwbfile from nwb_converter.create_nwbfile(), so you can
    test BEFORE the long write. For a file already written with the zarr backend:

        from hdmf_zarr import NWBZarrIO
        with NWBZarrIO(str(nwb_full_file), mode="r") as io:
            nwbfile = io.read()
            channel_map = get_channel_map(nwbfile)   # use it inside the with-block
    """
    df = nwbfile.electrodes.to_dataframe()
    print("Electrodes table columns:", df.columns.tolist())
    print("Number of channels:", len(df))
    return df


def get_source_positions(meta_path):
    """
    Read contact positions straight from the SpikeGLX .meta file.
    Returns an (n, 2) array of x, y in micrometers.
    """
    probe = read_spikeglx(meta_path)
    return np.asarray(probe.contact_positions)


def compare_to_source(channel_map, meta_path, decimals=2):
    """
    Check that the NWB channel map has the same contact geometry as the .meta file.

    The comparison ignores row order (rows may be ordered differently), so we
    round each (x, y) pair, sort both lists, and compare them element by element.
    """
    # Positions from the NWB electrodes table
    nwb_xy = channel_map[[X_COL, Y_COL]].to_numpy()
    # Positions from the original recording
    src_xy = get_source_positions(meta_path)

    print("Channels in NWB:   ", len(nwb_xy))
    print("Channels in source:", len(src_xy))
    if len(nwb_xy) != len(src_xy):
        print("MISMATCH: different number of channels")
        return False

    # Round so tiny floating-point differences do not cause false alarms
    nwb_pairs = []
    for row in nwb_xy:
        nwb_pairs.append((round(float(row[0]), decimals), round(float(row[1]), decimals)))
    src_pairs = []
    for row in src_xy:
        src_pairs.append((round(float(row[0]), decimals), round(float(row[1]), decimals)))

    # Sorting makes the comparison independent of row order
    nwb_pairs.sort()
    src_pairs.sort()

    n_mismatch = 0
    for i in range(len(nwb_pairs)):
        if nwb_pairs[i] != src_pairs[i]:
            n_mismatch += 1

    if n_mismatch == 0:
        print("OK: all contact positions match the .meta file")
        return True
    print(f"MISMATCH: {n_mismatch} contact positions differ")
    return False


def check_series_links_to_table(nwbfile, n_expected):
    """
    Check that each column of the ElectricalSeries data maps to the intended row of
    the electrodes table. Expect row indices 0, 1, 2, ... n_expected-1 in order.
    """
    series = nwbfile.acquisition[SERIES_NAME]
    rows = np.asarray(series.electrodes.data[:])

    print("Series points at", len(rows), "electrode rows")
    if len(rows) != n_expected:
        print("MISMATCH: series has", len(rows), "channels, expected", n_expected)
        return False

    for i in range(len(rows)):
        if rows[i] != i:
            print(f"Channel {i} points at electrodes row {rows[i]} (out of order)")
            return False

    print("OK: series channel i -> electrodes row i for every channel")
    return True


def plot_channel_map(channel_map, save_path=None):
    """Scatter the contacts, one color per shank (group)."""
    fig, ax = plt.subplots(figsize=(6, 10))

    group_names = sorted(channel_map[GROUP_COL].unique())
    for group in group_names:
        subset = channel_map[channel_map[GROUP_COL] == group]
        ax.scatter(subset[X_COL], subset[Y_COL], s=4, label=f"{group} (n={len(subset)})")

    ax.set_xlabel("x (um)")
    ax.set_ylabel("y (um)")
    ax.set_title("Channel map from NWB electrodes table")
    ax.legend(markerscale=3, fontsize=7)
    ax.set_aspect("equal")

    if save_path is not None:
        fig.savefig(save_path, dpi=150, bbox_inches="tight")
    return fig
