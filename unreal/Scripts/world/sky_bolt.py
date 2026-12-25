"""The rod that a stroke of lightning is laid from: Import/World/Sky/bolt.glb, a metre long along y from the origin, a metre thick, open at its ends (GlpStorm.cpp scales it).

Usage: python sky_bolt.py <Import/World/Sky/bolt.glb>
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from glb import Writer

SIDES = 6


def main():
    turn = np.arange(SIDES) * 2.0 * np.pi / SIDES
    ring = np.stack([0.5 * np.cos(turn), np.zeros(SIDES), 0.5 * np.sin(turn)], 1)
    k = np.arange(SIDES)
    after = (k + 1) % SIDES
    # From below and from above the same: both ways round, for the camera may stand on either side of a thin thing.
    side = np.concatenate([np.stack([k, k + SIDES, after + SIDES], 1), np.stack([k, after + SIDES, after], 1)])
    writer = Writer()
    writer.mesh("Bolt", [dict(position=np.concatenate([ring, ring + [0.0, 1.0, 0.0]]), normal=np.concatenate([2.0 * ring, 2.0 * ring]), uv0=np.zeros((2 * SIDES, 2)),
                              index=np.concatenate([side, side[:, ::-1]]), material="W_Sky_Bolt")])
    writer.save(sys.argv[1])


if __name__ == "__main__":
    main()
