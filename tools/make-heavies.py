"""The tipper truck and the school bus of the traffic: their engines pulling and idling, and the air their brakes let go.

    python tools/make-heavies.py <folder with the recordings below, <id>*.mp3> game/assets/audio/traffic

Their numbers follow the catalogue's cars': 14 the truck, 15 the bus.

engine: no recording holds a heavy diesel at one engine speed, near by and pulling, for longer than a second or two: it
        is heard going up through its gears. So the crankshaft's phase is followed through the pulls (by the firing,
        three to a turn of these straight sixes, and its harmonics), the sound is unwound to one engine speed and kept
        at one colour while the vehicle came nearer and drove away, and its cycles of two turns are strung together anew:
        mostly in the order they were recorded, with a leap now and then to one that goes on alike. The last joins the
        first in the same way, so that the loop has no seam and no beat.
idle:   as recorded, going round where it is likest itself.
air:    what the brakes let go, without the engines and the town under it.

truck: leo153, "dump truck_full stop_air breaks" (Freesound #521273), the pulls at 39.8, 46.4 and 54.6 s; YellowJacketStudios,
       "FORD LTL 9000_engine start and idle" (#435656), a tractor of the 1980s, from 10 s; rabbydaw,
       "air_brakes_loud_fade_out" (#504865).
bus:   pnwheeler, "Diesel bus pulling away" (#831721), an old bus in Oaxaca, the pulls at 3.7, 5.65 and 8.4 s; kyles, "school
       bus old rattly idle various diesel truck semi dump" (#450808), from 6 s; PostProdDog, "bus air brakes and drive
       away" (#607820), at 3.18 s.
"""
import glob
import subprocess
import sys
import wave

import numpy as np

SR = 44100
folder, out = sys.argv[1], sys.argv[2]


def decode(number, start, end):
    path = glob.glob(f"{folder}/**/{number}*.mp3", recursive=True)[0]
    raw = subprocess.run(["ffmpeg", "-v", "error", "-threads", "1", "-ss", str(start), "-t", str(end - start), "-i", path, "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32).astype(np.float64)


def crank(x, low, high):
    """The crankshaft's turns since the beginning, for every sample: the likeliest track through the spectra, then the firing's own phase."""
    n, hop, size = int(0.2 * SR), SR // 100, 1 << 17
    window = np.hanning(n)
    grid = np.arange(low, high, 0.1)
    orders = ((1.5, 0.5), (3, 1.0), (4.5, 0.5), (6, 0.8), (9, 0.4))
    padded = np.concatenate([np.zeros(n // 2), x, np.zeros(n // 2)])
    scores = []
    for i in range(0, len(x), hop):
        s = np.log(np.abs(np.fft.rfft(padded[i:i + n] * window, size)) + 1e-6)
        floor = np.median(s[int(20 * size / SR):int(600 * size / SR)])
        scores.append(sum(w * np.maximum(s[np.round(grid * o * size / SR).astype(int)] - floor, 0) for o, w in orders))
    scores = np.array(scores)
    reach = 4   # of the grid's steps from one hop to the next: 40 Hz of the crankshaft in a second
    best, back = scores[0].copy(), []
    for s in scores[1:]:
        shifted = np.stack([np.roll(best, k) - 0.05 * abs(k) for k in range(-reach, reach + 1)])
        choice = shifted.argmax(0)
        back.append(np.arange(len(grid)) - (choice - reach))
        best = shifted.max(0) + s
    track = [int(best.argmax())]
    for b in reversed(back):
        track.append(int(np.clip(b[track[-1]], 0, len(grid) - 1)))
    rate = grid[np.array(track[::-1])]
    rate = np.interp(np.arange(len(x)), np.arange(len(rate)) * hop, np.convolve(np.pad(rate, 8, "edge"), np.ones(17) / 17, "valid"))
    turns = np.cumsum(rate) / SR
    # What is left between the track and the firing itself, slowly varying.
    beat = x * np.exp(-2j * np.pi * 3 * turns)
    k = np.hanning(int(0.09 * SR))
    beat = np.convolve(beat, k / k.sum(), "same")
    left = np.unwrap(np.angle(beat)) / (2 * np.pi * 3)
    return turns + left, rate


def unwind(x, turns, rate):
    """The sound at one engine speed: samples at even steps of the crankshaft's turn."""
    even = np.arange(turns[0], turns[-1], rate / SR)
    at = np.interp(even, turns, np.arange(len(x)))
    i = at.astype(int).clip(0, len(x) - 2)
    return x[i] + (x[i + 1] - x[i]) * (at - i)


CENTRES = 40 * 2 ** np.arange(0, 9, 0.5)
N, HOP = 4096, 1024
F = np.fft.rfftfreq(N, 1 / SR)
BANDS = np.array([(F > c / 1.3) & (F < c * 1.3) for c in CENTRES], dtype=float)


def spectra(x):
    window = np.sqrt(np.hanning(N + 1)[:N])
    padded = np.concatenate([np.zeros(N), x, np.zeros(2 * N)])
    return window, np.array([np.fft.rfft(padded[i:i + N] * window) for i in range(0, len(x) + N, HOP)])


def colour(x):
    """The mean power in bands of half an octave."""
    return (np.abs(spectra(x)[1][4:-4]) ** 2 @ BANDS.T).mean(0)


def settle(x, to):
    """x with the colour `to` all through: a vehicle that comes nearer and drives away gets brighter and duller, louder and quieter."""
    window, s = spectra(x)
    power = np.abs(s) ** 2 @ BANDS.T
    k = np.hanning(17)[1:-1]   # a third of a second: the engine's own unevenness stays
    count = np.convolve(np.ones(len(power)), k, "same")
    power = np.stack([np.convolve(b, k, "same") / count for b in power.T], 1)
    gains = np.clip(np.sqrt(to / np.maximum(power, 1e-12)), 0.05, 12)
    curve = np.array([np.exp(np.interp(np.log(np.maximum(F, 1)), np.log(CENTRES), np.log(g))) for g in gains])
    y = np.zeros(len(x) + 4 * N)
    for i, frame in enumerate(s * curve):
        y[i * HOP:i * HOP + N] += np.fft.irfft(frame, N) * window
    return y[N:N + len(x)] / (N / HOP / 2)


def string(parts, cycle, seconds, seed):
    """A loop of whole cycles from the parts, each unwound to the same engine speed: runs of cycles as recorded, joined where the sound goes on alike."""
    dice = np.random.default_rng(seed)
    fade = cycle // 2
    starts = [(p, s) for p, x in enumerate(parts) for s in range(0, len(x) - 2 * cycle - fade, cycle // 6)]   # at any firing
    ahead = np.array([parts[p][s:s + fade] for p, s in starts])
    ahead_norm = np.sqrt((ahead ** 2).sum(1)) + 1e-9

    def on(end):   # the places to go on at from what would have followed, the likest first
        return np.argsort(-(ahead @ end) / ahead_norm)

    count = round(seconds * SR / cycle)
    ramp = 0.5 - 0.5 * np.cos(np.pi * (np.arange(fade) + 0.5) / fade)
    loop = np.zeros(count * cycle)
    p, s = starts[int(dice.integers(len(starts)))]
    used, runs, at, joins = np.zeros(len(starts)), [], 0, []
    while at < count:
        room = (len(parts[p]) - s - fade) // cycle
        run = int(min(room, count - at, dice.integers(2, 6)))
        runs.append((p, s, run))
        at += run
        used += [0.35 if q == p and abs(t - s) < 3 * cycle else 0 for q, t in starts]
        end = parts[p][s + run * cycle:s + run * cycle + fade]
        order = (ahead @ end) / (ahead_norm * np.sqrt((end ** 2).sum()) + 1e-9) - used
        order[[i for i, (q, t) in enumerate(starts) if (len(parts[q]) - t - fade) // cycle < 1]] = -9
        best = int(order.argmax())
        p, s = starts[best]
    at = 0
    for i, (p, s, run) in enumerate(runs):
        body = parts[p][s:s + run * cycle + fade].copy()
        q, t, length = runs[i - 1]
        before = parts[q][t + length * cycle:t + length * cycle + fade]
        joins.append(float(before @ body[:fade] / np.sqrt((before @ before) * (body[:fade] @ body[:fade]))))
        # Alike they add up as sounds in step, unlike as noises do: between the two by how alike they are.
        c = max(joins[-1], 0)
        gain = 1 / np.sqrt(ramp ** 2 + (1 - ramp) ** 2 + 2 * c * ramp * (1 - ramp))
        body[:fade] = (before * (1 - ramp) + body[:fade] * ramp) * gain
        loop[at * cycle:(at + run) * cycle] = body[:run * cycle]
        at += run
    return loop, runs, joins


def save(name, y, level):
    y = y * (10 ** (level / 20) / np.sqrt(np.mean(y * y)))
    peak = np.abs(y).max()
    if peak > 0.97:
        y = np.tanh(y / 0.97) * 0.97 if peak < 1.4 else y * 0.97 / peak
    with wave.open(f"{out}/{name}.wav", "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(np.clip(np.round(y * 32767), -32768, 32767).astype("<i2").tobytes())
    d = np.abs(np.diff(np.append(y, y[0])))
    print(f"{name}: {len(y) / SR:.2f} s, {20 * np.log10(np.sqrt(np.mean(y * y))):.1f} dBFS, peak {20 * np.log10(np.abs(y).max()):.1f}, seam {d[-1]:.4f}, steps up to {d.max():.4f}")


def engine(name, number, pulls, low, high, rate, seconds, seed, level=-20, middle=0):
    parts = []
    cycle = round(2 * SR / rate)
    rate = 2 * SR / cycle
    for start, end in pulls:
        x = without(decode(number, start, end), 28)
        turns, track = crank(x, low, high)
        print(f"  {number} {start:.1f} to {end:.1f} s: {60 * track[SR // 10]:.0f} to {60 * track[-SR // 10]:.0f} rpm, unwound to {60 * rate:.0f}")
        parts.append(unwind(x, turns, rate))
    to = colour(parts[middle])
    parts = [settle(p, to) for p in parts]
    loop, runs, joins = string(parts, cycle, seconds, seed)
    print(f"  {len(runs)} runs of {np.mean([r for _, _, r in runs]):.1f} cycles; alike at the joins {min(joins):.2f} to {max(joins):.2f}, their mean {np.mean(joins):.2f}")
    save(name, loop, level)


def without(x, corner):
    f = np.fft.rfftfreq(len(x), 1 / SR)
    return np.fft.irfft(np.fft.rfft(x) / np.sqrt(1 + (corner / np.maximum(f, 0.1)) ** 8), len(x))


def idle(name, number, start, seconds, level=-20):
    fade, most = int(0.25 * SR), int(0.45 * SR)
    x = without(decode(number, start - 0.5, start + seconds + 1.5), 20)[SR // 2:]
    first = x[:fade]
    length = int(seconds * SR)
    # The end goes over into what came before the beginning's like: the likest place within half a second.
    likeness = [float(first @ x[length + k:length + k + fade] / np.sqrt((first @ first) * (x[length + k:length + k + fade] @ x[length + k:length + k + fade]))) for k in range(0, most, 4)]
    length += 4 * int(np.argmax(likeness))
    ramp, c = 0.5 - 0.5 * np.cos(np.pi * (np.arange(fade) + 0.5) / fade), max(likeness)
    y = x[:length].copy()
    y[:fade] = (x[length:length + fade] * (1 - ramp) + x[:fade] * ramp) / np.sqrt(ramp ** 2 + (1 - ramp) ** 2 + 2 * max(c, 0) * ramp * (1 - ramp))
    print(f"  {number} from {start:.1f} s: alike at the join {c:.2f}")
    save(name, y, level)


def air(name, number, start, seconds):
    x = without(decode(number, max(start - 0.2, 0), start + seconds + 0.2), 350)[int(min(start, 0.2) * SR):][:int(seconds * SR)]
    n, fade = int(0.004 * SR), int(0.6 * SR)
    x[:n] *= np.arange(n) / n
    x[-fade:] *= np.cos(np.pi / 2 * np.arange(fade) / fade) ** 2
    x[-1] = 0
    first = x[:SR // 2]
    save(name, x, -15 + 20 * np.log10(np.sqrt(np.mean(x * x)) / np.sqrt(np.mean(first * first))))   # its first half second at -15 dBFS


if __name__ == "__main__":
    engine("engine14", 521273, [(46.4, 51.8), (39.8, 43.3), (54.6, 59.6)], 14, 27, 1450 / 60, 6, 14)
    idle("idle14", 435656, 10, 5)
    air("air14", 504865, 0, 1.6)
    engine("engine15", 831721, [(3.7, 5.15), (5.65, 6.95), (8.4, 10.4)], 20, 36, 1770 / 60, 6, 15)
    idle("idle15", 450808, 6, 5)
    air("air15", 607820, 3.18, 1.6)
