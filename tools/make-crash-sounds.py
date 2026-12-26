"""The sounds of a crash after its blow (0.94): the petrol going off, the fire, metal over a road and over earth, glass, what lands, steam.

    python -I tools/make-crash-sounds.py <folder of sources> game/assets/audio/crash

The folder holds the recordings under their own numbers, each in a folder of its own or side by side (names, authors, licences and addresses: SOURCES.md):
bsb 1341, 1342 "Gasoline fire", 0987 "Big branching fire", 0805 "Pressure cooker", 1771, 1774, 1776 "Falling sheet steel bar" (BigSoundBank); Freesound 164939, 341069, 402016, 452670, 453367, 545562,
584204, 806423, 828101.

What it makes, all 44.1 kHz mono, 16 bits:
  blaze1-2        700 and 1050 ml of petrol catching fire, as recorded, their ends faded.
  fire-roar       the pool of burning petrol after it, 14 s, its slow drift of level taken out, its end folded into its beginning over a second.
  fire-crackle    a car burnt for a film, without what lies under 350 Hz (the roar's part), with a big wood fire's snaps over it, 12 s.
  scrape-road     no recording of a car on its roof is free. Built: grains of 0.2 s of sheet metal dragged over a workshop's floor and of a steel frame dragged over concrete, drawn at random from their
                  loud stretches, brought to one level and laid over one another round a ring of 9 s, so that it has no seam; over it the unevenness of a road, a few dB several times a second.
  scrape-earth    the same way: a heavy iron dragged over the ground, dull, and the stones of a gravel road under a car.
  steam           a pressure cooker's valve, its fall of pressure levelled out, softer on top: a radiator lets go through a wider hole.
  glass-pane1-3   windows broken with an axe and with a stick, their splinters falling.
  glass-screen    a big mirror cracking, which its recorder calls a windscreen for the likeness: it breaks and stays.
  glass-bit1-8    single pieces of glass falling on glass.
  part1-5         steel and sheet metal falling on the ground, the ring of the bars damped: a bumper's skin and a bonnet do not sing.

Loops are brought to -20 LUFS, what sounds once to -13 LUFS in its loudest tenth of a second, neither over a peak of -1.5 dBFS (BS.1770's weighting). GlpCrashSound holds their gains in the mix.
"""
import glob
import os
import site
import subprocess
import sys
import wave

sys.path.append(site.getusersitepackages())
import numpy as np

SR = 44100
SOURCES, OUT = sys.argv[1], sys.argv[2]
dice = np.random.default_rng(1989)


def load(number, start=0.0, seconds=None):
    """A stretch of a recording, mono."""
    found = [p for ext in ("wav", "flac", "mp3", "ogg") for p in glob.glob(os.path.join(SOURCES, "**", f"{number}.{ext}"), recursive=True)]
    if not found:
        raise SystemExit(f"{number}: no such recording under {SOURCES}")
    command = ["ffmpeg", "-v", "error", "-ss", str(start)] + (["-t", str(seconds)] if seconds else []) + ["-i", found[0], "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"]
    x = np.frombuffer(subprocess.run(command, capture_output=True, check=True).stdout, dtype=np.float32).astype(np.float64)
    if seconds and len(x) < 0.98 * seconds * SR:
        raise SystemExit(f"{number}: only {len(x) / SR:.2f} s from {start} s on")
    return x


def weigh(x, ring, gain):
    """A gain by frequency, without a shift in time; on a loop round its seam."""
    pad = 0 if ring else SR // 2
    y = np.pad(x, pad)
    spectrum = np.fft.rfft(y) * gain(np.fft.rfftfreq(len(y), 1.0 / SR))
    y = np.fft.irfft(spectrum, len(y))
    return y[pad:pad + len(x)]


def high(hz, order=4):
    return lambda f: 1.0 / np.sqrt(1.0 + (hz / np.maximum(f, 1e-3)) ** (2 * order))


def low(hz, order=2):
    return lambda f: 1.0 / np.sqrt(1.0 + (f / hz) ** (2 * order))


def k_weight(f):
    """BS.1770's weighting, near enough: the shelf of 4 dB over 1.7 kHz and the high-pass at 38 Hz."""
    return np.sqrt((1.0 + 2.512 * (f / 1500.0) ** 4) / (1.0 + (f / 1500.0) ** 4)) * high(38.0, 2)(f)


def loudness(x, ring):
    return -0.691 + 10.0 * np.log10(np.mean(weigh(x, ring, k_weight) ** 2) + 1e-12)


def loudest(x, seconds=0.1):
    y = weigh(x, False, k_weight) ** 2
    n = min(int(seconds * SR), len(y))
    total = np.concatenate([[0.0], np.cumsum(y)])
    return -0.691 + 10.0 * np.log10((total[n:] - total[:-n]).max() / n + 1e-12)


def level(x, window):
    """The level over a window, dB, sample by sample."""
    n = int(window * SR) | 1
    total = np.concatenate([[0.0], np.cumsum(np.pad(x ** 2, n // 2, mode="reflect"))])
    return 10.0 * np.log10((total[n:] - total[:-n]) / n + 1e-10)


def even(x, window, most=12.0):
    """The slow drift of its level taken out."""
    drift = level(x, window)
    return x * 10.0 ** (np.clip(np.median(drift) - drift, -most, most) / 20.0)


def tame(x, over):
    """Peaks held to so many dB over the level of all: a pop stays a pop, but one of them no longer sets how loud the rest may be."""
    n = int(0.004 * SR) | 1
    top = np.lib.stride_tricks.sliding_window_view(np.pad(np.abs(x), n - 1, mode="edge"), n).max(axis=1)      # the most within 4 ms before and after
    most = np.sqrt(np.mean(x ** 2)) * 10.0 ** (over / 20.0)
    gain = np.minimum(1.0, most / np.maximum(top, 1e-9))
    window = np.hanning(n + 2)[1:-1]
    return x * np.convolve(gain, window / window.sum(), mode="valid")[:len(x)]


def fold(x, seconds, over):
    """A loop: what follows its end fades out over its beginning."""
    n, m = int(seconds * SR), int(over * SR)
    y, t = x[:n].copy(), np.arange(m) / m
    y[:m] = y[:m] * np.sin(t * np.pi / 2) + x[n:n + m] * np.cos(t * np.pi / 2)
    return y


def grains(stretches, seconds, grain=0.2, apart=0.05):
    """A steady noise of the stretches' own kind, round a ring: grains drawn from them, each at the level of all."""
    n, g = int(seconds * SR), int(grain * SR)
    window = np.hanning(g)
    out = np.zeros(n)
    levels = [np.sqrt(np.mean(s ** 2)) for s in stretches]
    share = np.array([len(s) - g for s in stretches], dtype=float)
    last = None
    for k in range(int(seconds / apart)):
        while True:
            i = dice.choice(len(stretches), p=share / share.sum())
            at = int(dice.integers(0, len(stretches[i]) - g))
            if last is None or last[0] != i or abs(last[1] - at) > g // 3:      # not the same moment twice running: it would ring at the grains' rate
                break
        last = (i, at)
        piece = stretches[i][at:at + g]
        piece = piece * np.clip(1.0 / max(np.sqrt(np.mean(piece ** 2)), 1e-6), 0.5 / levels[i], 2.0 / levels[i])
        where = (int(k * apart * SR + dice.uniform(-0.35, 0.35) * apart * SR) + np.arange(g)) % n
        out[where] += piece * window
    return out


def hushed(x, most=16.0):
    """A ring's standing tones brought down to what lies about them: played faster and slower, a line that never stops is a whistle."""
    spectrum = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1.0 / SR)
    width = max(int(6.0 * len(x) / SR), 3) | 1      # of 6 Hz
    power = np.convolve(np.abs(spectrum) ** 2, np.ones(width) / width, mode="same") + 1e-12
    points = np.geomspace(30.0, 16000.0, 900)
    fine = 10.0 * np.log10(np.interp(points, f, power))
    about = np.array([np.median(fine[max(i - 32, 0):i + 33]) for i in range(len(fine))])      # a third of an octave to either side
    line = np.interp(f, points, about, left=about[0], right=about[-1])
    return np.fft.irfft(spectrum * 10.0 ** (np.clip(line + 2.0 - 10.0 * np.log10(power), -most, 0.0) / 20.0), len(x))


def bumps(seconds, deep, rates):
    """The unevenness of a road, dB as a factor: sums of sines that fit the ring."""
    t = np.arange(int(seconds * SR)) / (seconds * SR)
    turns = np.unique(np.round(np.geomspace(rates[0], rates[1], 14) * seconds))
    y = sum(np.sin(2 * np.pi * (k * t + dice.uniform())) for k in turns)
    return 10.0 ** (deep * y / np.std(y) / 20.0)


def once(number, start, seconds, out=0.15, damp=None, high_hz=None):
    """A sound that comes once: from just before its attack, 5 ms in, its end faded."""
    x = load(number, start, seconds)
    x -= x.mean()
    if high_hz:
        x = weigh(x, False, high(high_hz))
    if damp:
        x *= np.exp(-np.arange(len(x)) / SR / damp)
    n = int(0.005 * SR)
    x[:n] *= 0.5 - 0.5 * np.cos(np.linspace(0.0, np.pi, n))
    n = int(out * SR)
    x[-n:] *= np.cos(np.linspace(0.0, np.pi / 2, n)) ** 2
    return x


def save(name, x, ring):
    x = x - x.mean()
    now, wanted = (loudness(x, True), -20.0) if ring else (loudest(x), -13.0)
    x = x * 10.0 ** ((wanted - now) / 20.0)
    peak = np.abs(x).max()
    held = min(1.0, 10.0 ** (-1.5 / 20.0) / peak)
    x = x * held
    pcm = np.round(x * 32767.0).astype("<i2")
    with wave.open(os.path.join(OUT, name + ".wav"), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    heard = loudness(x, True) if ring else loudest(x)
    seam = abs(x[0] - x[-1]) / (np.sqrt(np.mean(np.diff(x) ** 2)) + 1e-9)
    print(f"{name:14s} {len(x) / SR:5.2f} s  {heard:6.1f} LUFS  RMS {10 * np.log10(np.mean(x ** 2)):6.1f}  peak {20 * np.log10(np.abs(x).max()):5.1f} dBFS" + (f"  step at the seam {seam:.1f} x a usual one" if ring else f"  first {x[0]:+.4f} last {x[-1]:+.4f}"))


os.makedirs(OUT, exist_ok=True)

# The petrol going off, and the pool that burns on.
save("blaze1", once("1341", 0.0, 1.7, 1.0, high_hz=28.0), False)
save("blaze2", once("1342", 0.0, 1.9, 1.1, high_hz=28.0), False)
roar = weigh(tame(load("1342", 8.5, 16.5), 10.0), False, lambda f: high(32.0)(f) * low(2200.0)(f))
save("fire-roar", fold(even(roar, 1.5), 14.0, 1.0), True)
car = weigh(even(load("164939", 0.6, 14.5), 1.0), False, high(350.0))
wood = weigh(even(load("0987", 0.2, 14.5), 1.5), False, high(700.0))
unit = lambda x: x / np.sqrt(np.mean(x ** 2))
crackle = tame(unit(tame(car, 14.0)) + 0.9 * unit(tame(wood, 17.0)), 15.0)
save("fire-crackle", fold(crackle, 12.0, 1.0), True)

# Metal over a road.
sheet = [load("453367", a, b) for a, b in ((3.05, 1.5), (19.75, 1.35), (23.6, 1.55), (18.0, 0.7), (5.6, 0.75))]
frame = [load("584204", 0.17, 0.85)]
road = hushed(unit(grains(sheet, 9.0)) + 0.6 * unit(grains(frame, 9.0, 0.24, 0.06)))
save("scrape-road", weigh(road * bumps(9.0, 2.2, (3.0, 19.0)), True, high(45.0)), True)
iron = [load("545562", a, b) for a, b in ((8.4, 3.0), (13.6, 2.5), (27.0, 1.4))]
stones = [load("341069", 1.0, 5.0)]
earth = hushed(unit(grains(iron, 9.0, 0.3, 0.075)) + 0.7 * unit(grains(stones, 9.0, 0.35, 0.09)))
save("scrape-earth", weigh(tame(earth, 13.0) * bumps(9.0, 2.5, (1.5, 9.0)), True, lambda f: high(35.0)(f) * low(2600.0, 1)(f)), True)

# Steam.
hiss = weigh(even(load("0805", 26.0, 12.5), 1.0), False, lambda f: high(250.0)(f) * low(5200.0, 1)(f))
save("steam", fold(hiss, 11.0, 1.0) * bumps(11.0, 0.9, (0.6, 5.0)), True)

# Glass.
save("glass-pane1", once("452670", 0.105, 2.2, 0.7, high_hz=60.0), False)
save("glass-pane2", once("402016", 3.655, 1.95, 0.4, high_hz=60.0), False)
save("glass-pane3", once("402016", 11.54, 1.5, 0.4, high_hz=60.0), False)
save("glass-screen", once("806423", 0.018, 0.95, 0.4, high_hz=50.0), False)
for i, (at, seconds) in enumerate(((2.803, 0.17), (2.987, 0.165), (4.319, 0.115), (5.097, 0.25), (9.083, 0.115), (9.268, 0.25), (3.376, 0.12), (7.512, 0.19))):
    save(f"glass-bit{i + 1}", once("828101", at, seconds, 0.05, high_hz=300.0), False)

# What lands.
for i, (number, at, seconds, damp) in enumerate((("1774", 0.098, 0.8, 0.22), ("1776", 0.05, 0.7, 0.2), ("1771", 0.03, 0.42, 0.2), ("453367", 13.09, 0.42, None), ("453367", 14.055, 0.4, None))):
    save(f"part{i + 1}", once(number, at, seconds, 0.2, damp, 40.0), False)
