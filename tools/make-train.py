"""The photographed country's train (0.91): a diesel-electric locomotive, its horn, its wagons' rolling and the wheels on the rail joints.

    python tools/make-train.py 843359.mp3 Nathan_M5.ogg 351919.mp3 613467.mp3 game/assets/audio/train

diesel:  chungus43A, "Canadian Pacific local freight train passing" (Freesound #843359): two EMD GP38-2 with 16-645
         Roots-blown two-strokes pulling at 380 rpm, 14.0-29.5 s in, where nothing but the engines sounds. The telephone
         that recorded it took the 51 Hz line 20 dB over all the rest, which a car's loudspeakers would only rattle with: a
         shelf takes 12 dB off below 90 Hz. A notch takes out the bell of the crossing (904 Hz), and the engine is played
         1.3 times as fast, about 500 rpm, the revs of a train that keeps its pace on the level. A 1.5 s cross-fade closes the loop.
horn1-4: HarveyHenkelmann, "Nathan M5.ogg" (Wikimedia Commons): a Nathan M5 five-chime air horn blowing the signal for a
         grade crossing, long, long, short, long; cut into its four blasts, each with the echo it leaves behind. The two
         first last four seconds and more there; the game's train is seen for fifteen before it reaches the crossing, so
         their middles are left out, a steady chord faded into itself.
roll:    filmsndfx, "8 Freight Train.aiff" (Freesound #351919): a freight train's wagons passing; 33.0-50.0 s, 1 s cross-fade.
clack1-6: rifualk, "freight train passing by" (Freesound #613467): single wheels on a rail joint, six of a slow train's.
"""
import subprocess
import sys
import wave

import numpy as np

SR = 44100


def decode(path, chain, rate=SR):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-threads", "1", "-i", path, "-af", chain, "-ac", "1", "-ar", str(rate),
                          "-f", "f32le", "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32).copy()


def rms(x):
    return float(np.sqrt(np.mean(x * x)))


def loop(x, start, seconds, fade, rate=SR):
    """The stretch with what follows it faded over its beginning, so that its end runs on into its start (equal power)."""
    n, k = int(seconds * rate), int(fade * rate)
    y = x[int(start * rate):int(start * rate) + n + k].copy()
    t = np.linspace(0.0, np.pi / 2, k, dtype=np.float32)
    y[:k] = y[:k] * np.sin(t) + y[n:n + k] * np.cos(t)
    return y[:n]


def cut(x, start, end, fade_in, fade_out):
    y = x[int(start * SR):int(end * SR)].copy()
    i, o = int(fade_in * SR), int(fade_out * SR)
    y[:i] *= np.linspace(0.0, 1.0, i, dtype=np.float32)
    y[-o:] *= np.cos(np.linspace(0.0, np.pi / 2, o, dtype=np.float32)) ** 2
    return y


def join(a, b, fade):
    """Two stretches of one steady sound, the first faded into the second (equal power)."""
    k = int(fade * SR)
    t = np.linspace(0.0, np.pi / 2, k, dtype=np.float32)
    return np.concatenate([a[:-k], a[-k:] * np.cos(t) + b[:k] * np.sin(t), b[k:]])


def save(path, y, level_db=None, peak_db=-1.0, rate=SR):
    if level_db is not None:
        y = y * (10 ** (level_db / 20) / rms(y))
    y = y * min(1.0, 10 ** (peak_db / 20) / float(np.abs(y).max()))
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(np.clip(np.round(y * 32767.0), -32768, 32767).astype("<i2").tobytes())
    print(f"{path}: {len(y) / rate:.2f} s, RMS {20 * np.log10(rms(y)):.1f} dBFS, peak {20 * np.log10(np.abs(y).max()):.1f}")


engine_src, horn_src, roll_src, clack_src, out = sys.argv[1:6]

# Decoding at SR / 1.3 and writing the samples as SR is what plays it faster.
SPEED = 1.3
engine = decode(engine_src, "highpass=f=30,lowshelf=f=90:g=-12:width_type=q:w=0.7,equalizer=f=904:width_type=q:w=12:g=-24", round(SR / SPEED))
save(f"{out}/diesel.wav", loop(engine, 14.0, 14.0, 1.5, round(SR / SPEED)), -20.0)

# Below 200 Hz there is the wind on the microphone, above 5 kHz something that ticks; a horn is heard a hundred metres off anyway.
horn = decode(horn_src, "highpass=f=210,highpass=f=210,lowpass=f=5000,lowpass=f=5000")
blasts = [
    join(cut(horn, 0.42, 2.75, 0.03, 0.001), cut(horn, 4.85, 6.3, 0.001, 0.9), 0.25),
    join(cut(horn, 6.86, 9.2, 0.03, 0.001), cut(horn, 10.45, 11.9, 0.001, 0.8), 0.25),
    cut(horn, 11.9, 13.05, 0.03, 0.6),
    cut(horn, 13.1, 17.6, 0.03, 1.2),
]
for i, blast in enumerate(blasts, 1):
    # As loud as one another while they last, whatever their echoes.
    steady = blast[int(0.12 * SR):int(0.5 * SR)] if i == 3 else blast[int(0.8 * SR):int(2.2 * SR)]
    save(f"{out}/horn{i}.wav", blast * (10 ** (-14 / 20) / rms(steady)))

save(f"{out}/roll.wav", loop(decode(roll_src, "highpass=f=45"), 33.0, 16.0, 1.0), -20.0)

clacks = decode(clack_src, "highpass=f=140,highpass=f=140")
envelope = np.convolve(np.abs(clacks), np.ones(88) / 88, "same")
for i, about in enumerate([62.65, 66.25, 71.22, 74.74, 75.87, 78.24], 1):
    lo, hi = int((about - 0.05) * SR), int((about + 0.05) * SR)
    hit = lo + int(np.argmax(envelope[lo:hi]))
    one = cut(clacks, hit / SR - 0.012, hit / SR + 0.26, 0.006, 0.2)
    save(f"{out}/clack{i}.wav", one * (10 ** (-3 / 20) / float(np.abs(one).max())))
