"""The sounds of the roadside giving way to a car: rails and timber breaking, a wire fence, marker posts, letter boxes, a barrier's planks, gates.

    python -I tools/make-roadside-sounds.py <folder of sources> game/assets/audio/crash [the beginning of the names to make]

The folder holds the recordings under their own numbers, each in a folder of its own or side by side. All are Freesound's (names, authors, licences and addresses: SOURCES.md): 7149, 153110, 176656, 176659,
176661, 193712, 207137, 219587, 322147, 352184, 352191, 352208, 455808, 494823, 516306, 589866, 611284, 697567, 698124, 798843, 869103. The blows' places in the table are those in the Ogg previews.

What it makes, all 48 kHz mono, 16 bits, begun at the blow:
  roadside_wood_1-4       panels of an old fence snapped and smashed (1, 2, 3); a dead lodgepole pine splintering, the wood that the rails are made of (2, 4); boarding prised off with a crowbar (4).
  roadside_wire_1-3       the wire of an old country fence twanged (1, 2, 3), with a metal fence (2) and one of wire mesh (3) that were struck.
  roadside_post_1-3       a sign's sheet or pipe struck, dull (1, 3), and thin metal things struck (1, 2, 3): over after a fifth of a second.
  roadside_box_1-2        a sheet-metal mailbox slammed shut, then a metal box landing (1); a metal box falling off a table and tumbling (2).
  roadside_planks_1-3     planks dropped on concrete, one after the other.
  roadside_gate_1-2       a light metal gate falling shut (1); an old metal gate's blow, a farm gate between two pastures and the rattle of a third one banged shut (2).

No free recording of a car driving through such things was found. So each sound (but wire_2) has under the thing itself, 4 to 10 dB lower, an empty car body smacked with the hand: the car's half of the blow.

All stand at -13 LUFS in their loudest tenth of a second, no peak over -1.5 dBFS (BS.1770's weighting), as the crash's sounds that come once do; wood_2 and wood_4, which are all cracks, a decibel under that.
"""
import glob
import os
import site
import subprocess
import sys
import wave

sys.path.append(site.getusersitepackages())
import numpy as np

SR = 48000
SOURCES, OUT = sys.argv[1], sys.argv[2]
ONLY = sys.argv[3] if len(sys.argv) > 3 else ""
LOUD, PEAK = -13.0, -1.5
decoded = {}


def load(number, side):
    """A whole recording, its left or right microphone alone or both together. Whole, because a stretch asked of ffmpeg may begin some milliseconds off."""
    if (number, side) not in decoded:
        found = [p for ext in ("wav", "flac", "ogg", "mp3") for p in glob.glob(os.path.join(SOURCES, "**", f"{number}.{ext}"), recursive=True)]
        if not found:
            raise SystemExit(f"{number}: no such recording under {SOURCES}")
        channel = ["-af", f"pan=mono|c0=c{'LR'.index(side)}"] if side else []
        command = ["ffmpeg", "-v", "error", "-i", found[0], *channel, "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"]
        decoded[number, side] = np.frombuffer(subprocess.run(command, capture_output=True, check=True).stdout, dtype=np.float32).astype(np.float64)
    return decoded[number, side]


def butter(hz, order, high):
    """A Butterworth filter's answer by frequency, phase and all: one without a shift in time would ring before the blow."""
    poles = np.exp(1j * np.pi * (2 * np.arange(order) + order + 1) / (2 * order))

    def gain(f):
        s = 1j * f / hz
        h = np.ones(len(f), complex)
        for p in poles:
            h = h * (s if high else 1.0) / (s - p)
        return h
    return gain


def shelf(f):
    """The shelf of 4 dB over 1.7 kHz in BS.1770's weighting, near enough."""
    return np.sqrt((1.0 + 2.512 * (f / 1500.0) ** 4) / (1.0 + (f / 1500.0) ** 4))


def weigh(x, *gains):
    n = len(x) + SR // 2
    spectrum = np.fft.rfft(x, n)
    for gain in gains:
        spectrum = spectrum * gain(np.fft.rfftfreq(n, 1.0 / SR))
    return np.fft.irfft(spectrum, n)[:len(x)]


def loudest(x, seconds=0.1):
    """The loudest tenth of a second, LUFS."""
    y = weigh(np.pad(x, SR // 10), shelf, butter(38.0, 2, True)) ** 2
    n = int(seconds * SR)
    total = np.concatenate([[0.0], np.cumsum(y)])
    return -0.691 + 10.0 * np.log10((total[n:] - total[:-n]).max() / n + 1e-12)


def hold(x, top):
    """Peaks held to a height, the gain moving within a millisecond and a half."""
    n = int(0.0015 * SR) | 1
    peaks = np.lib.stride_tricks.sliding_window_view(np.pad(np.abs(x), n - 1, mode="edge"), n).max(axis=1)
    gain = np.minimum(1.0, top / np.maximum(peaks, 1e-9))
    window = np.hanning(n + 2)[1:-1]
    return x * np.convolve(gain, window / window.sum(), mode="valid")[:len(x)]


def take(number, side, at, seconds, db=0.0, high=60.0, damp=None, later=0.0, out=0.3):
    """One recording's part in a sound: so many seconds of it from its blow on, without what lies under a frequency (wind, steps, the hand on the recorder), its loudest tenth of a second so many dB
    from the first part's, begun so many seconds after it. The damping is a time constant: it takes away a room, not the blow."""
    k = int(round(at * SR)) + SR
    x = np.pad(load(number, side), (SR, 2 * SR))[k - SR:k + int(seconds * SR)]      # with the second before it, for the filter to settle on
    x = weigh(x, butter(high, 4, True))[SR:]
    if damp:
        x = x * np.exp(-np.arange(len(x)) / SR / damp)
    n = int(0.001 * SR)
    x[:n] *= 0.5 - 0.5 * np.cos(np.linspace(0.0, np.pi, n))
    n = int(out * SR)
    x[-n:] *= np.cos(np.linspace(0.0, np.pi / 2, n)) ** 2
    return int(later * SR), x * 10.0 ** ((db - loudest(x)) / 20.0)


def car(side, at, db, damp=0.08):
    """An empty car body smacked with the hand. Only the first ten blows of the recording are single ones; the seven after 15 s are several of them laid together."""
    return take("798843", side, at, 0.4, db, high=80.0, damp=damp)


def save(name, *parts):
    x = np.zeros(max(at + len(p) for at, p in parts))
    for at, p in parts:
        x[at:at + len(p)] += p
    x = weigh(x, butter(17500.0, 10, False))      # the game's mix runs at 44.1 kHz and reads between two samples: what lies higher, and a gate's rattle has much of it, would fold back into what is heard
    n = int(0.02 * SR)
    x[-n:] *= np.cos(np.linspace(0.0, np.pi / 2, n)) ** 2
    raw = 20.0 * np.log10(np.abs(x).max())
    low, high = raw - 8.0, raw      # never held by more: a crack is its peak
    for _ in range(12):
        middle = (low + high) / 2.0
        held = hold(x, 10.0 ** (middle / 20.0))
        low, high = (middle, high) if 20.0 * np.log10(np.abs(held).max()) - loudest(held) < PEAK - LOUD - 0.05 else (low, middle)
    x = hold(x, 10.0 ** (low / 20.0))
    x = x * 10.0 ** (min(LOUD - loudest(x), PEAK - 20.0 * np.log10(np.abs(x).max())) / 20.0)
    with wave.open(os.path.join(OUT, f"roadside_{name}.wav"), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(np.round(x * 32767.0).astype("<i2").tobytes())
    e = np.abs(x) / np.abs(x).max()
    begun = "a tenth of it after {:4.1f} ms, half after {:4.1f} ms".format(*(1000.0 * np.argmax(e > share) / SR for share in (0.1, 0.5)))
    print(f"roadside_{name:9s} {len(x) / SR:5.2f} s  {loudest(x):6.1f} LUFS  peak {20 * np.log10(np.abs(x).max()):5.1f} dBFS, held by {raw - low:3.1f} dB  {begun}")


SOUNDS = {
    "wood_1": lambda: (take("352184", "L", 0.6840, 1.1), car("L", 1.4275, -7.0)),
    "wood_2": lambda: (take("869103", "L", 3.8713, 0.68, damp=0.5, out=0.25), take("352191", "L", 0.5773, 0.68, -2.0), car("R", 4.9139, -4.0)),
    "wood_3": lambda: (take("352208", "R", 0.1228, 0.9), car("L", 6.6415, -7.0)),
    "wood_4": lambda: (take("869103", "R", 2.6552, 0.95, damp=0.35), take("322147", "L", 113.6260, 0.9, -3.0, damp=0.3), car("R", 2.8410, -4.0)),
    "wire_1": lambda: (take("153110", "L", 0.0230, 1.3, high=90.0, out=0.6), car("L", 1.4275, -10.0)),
    "wire_2": lambda: (take("153110", "L", 6.4902, 1.3, high=90.0, damp=0.7, out=0.6), take("516306", "", 1.7480, 1.2, -4.0, high=300.0, damp=0.8, out=0.6)),
    "wire_3": lambda: (take("7149", "R", 0.0010, 1.1, high=100.0, damp=0.6, out=0.5), take("153110", "L", 1.8268, 1.2, -4.0, high=90.0, damp=0.6, out=0.6), car("L", 6.6415, -10.0)),
    "post_1": lambda: (take("455808", "R", 21.9429, 0.42, high=70.0, damp=0.2, out=0.2), take("176661", "L", 0.0000, 0.42, -5.0, high=90.0, out=0.2), car("L", 1.4275, -5.0)),
    "post_2": lambda: (take("176656", "L", 0.0000, 0.42, high=90.0, out=0.2), car("L", 6.6415, -4.0, 0.07)),
    "post_3": lambda: (take("455808", "R", 10.0213, 0.42, high=70.0, damp=0.2, out=0.2), take("176659", "L", 0.0000, 0.42, -5.0, high=90.0, out=0.2), car("L", 7.9224, -5.0)),
    "box_1": lambda: (take("611284", "L", 1.1202, 0.5, high=90.0, out=0.25), take("698124", "L", 0.7000, 0.6, -12.0, high=90.0, later=0.3), car("R", 4.9139, -7.0)),
    "box_2": lambda: (take("697567", "L", 0.9730, 1.2, high=90.0), car("L", 12.5285, -7.0)),
    "planks_1": lambda: (take("589866", "", 0.6634, 1.2), car("R", 2.8410, -8.0)),
    "planks_2": lambda: (take("589866", "", 5.3787, 1.5), car("R", 4.9139, -8.0)),
    "planks_3": lambda: (take("589866", "", 10.7757, 1.2), car("L", 12.5285, -8.0)),
    "gate_1": lambda: (take("219587", "R", 3.0570, 1.4, damp=0.5, out=0.6), car("L", 1.4275, -7.0, 0.1)),
    "gate_2": lambda: (take("207137", "", 2.9650, 1.0, high=90.0, damp=0.5, out=0.4), take("193712", "L", 10.8354, 0.6, -3.0, high=150.0, damp=0.3), take("494823", "L", 0.4600, 1.3, -5.0, high=90.0, out=0.5),
                       car("L", 0.0135, -6.0, 0.1)),
}

os.makedirs(OUT, exist_ok=True)
for name, parts in SOUNDS.items():
    if name.startswith(ONLY):
        save(name, *parts())
