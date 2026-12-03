"""Electrode layouts: channel names in stream order, 3D positions, and which
channels the single-trace markers use.

Positions are on a unit sphere: x = right, y = front, z = up. They come from the
standard 10-10 angles (tilt from the top of the head, direction around it) and
are approximate: good for drawing and neighbour relations, not for source work.
"""
import math

# name: (tilt from vertex in degrees, direction in degrees; 0 = right ear, 90 = nose)
_ANGLES = {
    "Cz": (0, 0),
    "Fz": (45, 90), "Pz": (45, -90), "C4": (45, 0), "C3": (45, 180),
    "T8": (90, 0), "T7": (90, 180), "Oz": (90, -90),
    "Fp2": (90, 72), "Fp1": (90, 108), "F8": (90, 36), "F7": (90, 144),
    "P8": (90, -36), "P7": (90, -144), "O2": (90, -72), "O1": (90, -108),
    "F4": (60, 51), "F3": (60, 129), "P4": (60, -51), "P3": (60, -129),
    "FC2": (31, 44), "FC1": (31, 136), "CP2": (31, -44), "CP1": (31, -136),
    "FC6": (71, 21), "FC5": (71, 159), "CP6": (71, -21), "CP5": (71, -159),
    "AF4": (74, 61), "AF3": (74, 119), "PO4": (74, -61), "PO3": (74, -119),
    "AF8": (90, 54), "AF7": (90, 126), "TP10": (105, -18), "TP9": (105, -162),
}


def position(name):
    tilt, direction = (math.radians(v) for v in _ANGLES[name])
    return [round(math.sin(tilt) * math.cos(direction), 4),
            round(math.sin(tilt) * math.sin(direction), 4),
            round(math.cos(tilt), 4)]


class Layout:
    def __init__(self, names, marker_names):
        self.names = names
        self.positions = [position(n) for n in names]
        self.marker_cols = [names.index(n) for n in marker_names]


# Keyed by the stream's channel count.
LAYOUTS = {
    # Muse. Markers use the two behind-the-ear channels, which are far less
    # affected by blinks and frowning than the forehead ones.
    4: Layout(["TP9", "AF7", "AF8", "TP10"], ["TP9", "TP10"]),
    # Enobio 32, standard array, in NIC2's channel order. Markers use the ten
    # posterior sites, where alpha is strongest.
    32: Layout("P7 P4 Cz Pz P3 P8 O1 O2 T8 F8 C4 F4 Fp2 Fz C3 F3 Fp1 T7 F7 Oz PO4 FC6 FC2 AF4 "
               "CP6 CP2 CP1 CP5 FC1 FC5 AF3 PO3".split(),
               "P7 P4 Pz P3 P8 O1 O2 Oz PO4 PO3".split()),
}


# Which electrodes the single-trace markers prefer, first match wins.
_MARKER_SETS = [["TP9", "TP10"], "P7 P4 Pz P3 P8 O1 O2 Oz PO4 PO3".split()]


def layout_from_labels(labels):
    """Build a layout from the channel names a stream publishes about itself.
    Names may carry a prefix such as "EEG_". Channels that are not known scalp
    electrodes (auxiliary inputs, for instance) are left out. Returns
    (indices of the channels to keep, Layout), or None if fewer than two are known."""
    keep, names = [], []
    for i, label in enumerate(labels):
        name = label.split("_")[-1].strip()
        match = next((k for k in _ANGLES if k.lower() == name.lower()), None)
        if match and match not in names:
            keep.append(i)
            names.append(match)
    if len(names) < 2:
        return None
    for wanted in _MARKER_SETS:
        have = [n for n in wanted if n in names]
        if len(have) >= 2:
            return keep, Layout(names, have)
    return keep, Layout(names, names)
