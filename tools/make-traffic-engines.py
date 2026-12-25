"""The other cars' engines (0.91): three seconds of each catalogue car's own engine voice at the traffic's pace, going round.

    python tools/make-traffic-engines.py unreal/Binaries/Win64/GrudgeLap.Physics.Native.dll game/assets/audio

The Unreal version gives every other car on the road the engine of the car it is. The voice itself (audio/GranularEngine,
glp_engine_* of the simulation core's DLL) would cost the mix a tenth of a millisecond for each, and a third of a second
to make; made in the background of a drive, its garbage collector held the sound up. At the traffic's steady pace a loop
has all there is to hear: 22 m/s in the top gear, a third of the throttle, from outside, -20 dBFS. It is a whole number of
the engine's cycles (two turns) long, so that its end meets its beginning in step, and the game plays it faster and
slower with the car. To be made again when the catalogue, a car's gearing or its engine's recordings change: the gearing
is read from GlpCarNoise.cpp's table.
"""
import ctypes as C
import os
import re
import sys
import wave

import numpy as np

SR, PACE, BLOCK = 44100, 22.0, 1024


class Spec(C.Structure):
    _fields_ = [("style", C.c_int32), ("gears", C.c_int32), ("speedo", C.c_float), ("redline", C.c_float), ("radius", C.c_float)] + [
        (n, C.c_float) for n in ("half_track", "front_axle", "rear_axle", "hub_height", "suspension_rest", "cg_height")]


dll, audio = os.path.abspath(sys.argv[1]), sys.argv[2]
core = C.CDLL(dll)
core.glp_engine_create_for_car.restype = C.c_ssize_t
core.glp_engine_create_for_car.argtypes = [C.c_char_p, C.c_int32]
core.glp_engine_destroy.argtypes = [C.c_ssize_t]
core.glp_engine_render.argtypes = [C.c_ssize_t, C.POINTER(C.c_float), C.c_int32, C.c_float, C.c_float, C.c_int32, C.c_int32, C.c_float]
source = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "unreal", "Source", "GrudgeLapUE")
table = open(os.path.join(source, "GlpCarNoise.cpp"), encoding="utf-8").read().split("static const FCar Cars[] =", 1)[1].split("};", 1)[0]
cars = [([float(v.rstrip("f")) for v in re.findall(r"[\d.]+f", row.split("{")[0])][0], [float(v.rstrip("f")) for v in re.findall(r"[\d.]+f", row.split("{")[1])])
        for row in re.findall(r"\{ ([^\n]*?\{[^}]*\}) \}", table)]
folders = re.findall(r'TEXT\("(\w+)"\)', open(os.path.join(source, "GlpSoundTools.cpp"), encoding="utf-8").read().split("const Folders[] =", 1)[1].split("};", 1)[0])
assert core.glp_car_count() == len(cars) == len(folders), (core.glp_car_count(), len(cars), len(folders))

for car, (final, ratios) in enumerate(cars):
    spec = Spec()
    assert core.glp_get_car_spec(car, C.byref(spec)) == 0
    rpm = PACE / (2 * np.pi * spec.radius) * final * ratios[spec.gears] * 60
    cycle = 120 / rpm * SR
    length, fade, settle = round(round(3 * SR / cycle) * cycle), SR // 4, 24 * BLOCK
    engine = core.glp_engine_create_for_car(os.path.join(audio, folders[spec.style]).encode(), spec.style)
    assert engine
    block, parts = (C.c_float * BLOCK)(), []
    for _ in range((settle + length + fade) // BLOCK + 1):
        assert core.glp_engine_render(engine, block, BLOCK, rpm, 0.35, 1, 0, 1.0) == 0
        parts.append(np.array(block))
    core.glp_engine_destroy(engine)
    x = np.concatenate(parts)[settle:]
    y = x[:length].copy()
    t = np.arange(fade) / fade
    y[:fade] = x[:fade] * t + x[length:length + fade] * (1 - t)
    y *= 0.1 / np.sqrt(np.mean(y * y))
    path = f"{audio}/traffic/engine{car}.wav"
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(np.clip(np.round(y * 32767), -32768, 32767).astype("<i2").tobytes())
    print(f"{path}: {folders[spec.style]}, {rpm:.0f} rpm, {length / SR:.3f} s, peak {20 * np.log10(np.abs(y).max()):.1f} dBFS, seam {abs(y[0] - y[-1]):.4f}, steps up to {np.abs(np.diff(y)).max():.4f}")
