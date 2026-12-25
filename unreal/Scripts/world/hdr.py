"""Radiance .hdr (RGBE, run-length coded) to float32 rows."""
import numpy as np
from numba import njit

@njit(cache=True)
def _decode(data, start, w, h, out):
    at = start
    line = np.empty((4, w), np.uint8)
    for y in range(h):
        if data[at] != 2 or data[at + 1] != 2 or (int(data[at + 2]) << 8 | int(data[at + 3])) != w:
            return y
        at += 4
        for c in range(4):
            x = 0
            while x < w:
                n = int(data[at]); at += 1
                if n > 128:
                    n -= 128
                    v = data[at]; at += 1
                    for _ in range(n):
                        line[c, x] = v; x += 1
                else:
                    for _ in range(n):
                        line[c, x] = data[at]; at += 1; x += 1
        for x in range(w):
            e = int(line[3, x])
            f = 2.0 ** (e - 136) if e else 0.0
            for c in range(3):
                out[y, x, c] = (line[c, x] + 0.5) * f if e else 0.0
    return h

def read(path, rows=None):
    data = np.fromfile(path, np.uint8)
    head = data[:2048].tobytes()
    end = head.index(b"\n\n") + 2
    size = head[end:head.index(b"\n", end)].split()
    h, w = int(size[1]), int(size[3])
    start = head.index(b"\n", end) + 1
    n = min(rows or h, h)
    out = np.empty((n, w, 3), np.float32)
    got = _decode(data, start, w, n, out)
    assert got == n, (got, n)
    return out
