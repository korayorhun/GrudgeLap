"""The other cars' tyres going by (0.91): two endless loops with the very colour of recorded cars, on a dry road and on a wet one.

    python tools/make-passby.py 465397.mp3 351380.mp3 game/assets/audio/traffic

A car is beside the microphone for a quarter of a second, too short for a loop, and what is heard of its tyres is noise.
So the spectrum of that moment is measured and three seconds of noise are made with it, each partial at a phase of its
own drawn at random: the loop has no seam, since every partial goes round in it a whole number of times. The game
brings the car up to the listener and away again by itself.

tread: JPBILLINGSLEYJR, "One car passing by" (Freesound #465397): the moment at 5.3 s.
spray: Kinoton, "Cars pass by on wet country road, medium speed" (Freesound #351380): four cars at 80 to 100 km/h on a
       wet road in a quiet forest; the moments at 13.6, 24.2, 45.2 and 63.1 s, the mean of the four.
"""
import subprocess
import sys
import wave

import numpy as np

SR = 44100
SECONDS = 3


def decode(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-threads", "1", "-i", path, "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32).copy()


def spectrum(x, about):
    """The power spectrum of a third of a second at the loudest place within half a second of a time (Welch)."""
    lo = int((about - 0.5) * SR)
    level = np.convolve(x[lo:lo + SR] ** 2, np.ones(SR // 20), "same")
    middle = lo + int(np.argmax(level))
    n, hop = 2048, 512
    window = np.hanning(n)
    starts = range(middle - SR // 6, middle + SR // 6 - n, hop)
    return np.mean([np.abs(np.fft.rfft(x[s:s + n] * window)) ** 2 for s in starts], axis=0)


def endless(powers, seed):
    mean = np.mean([p / p.sum() for p in powers], axis=0)
    n = SECONDS * SR
    f = np.fft.rfftfreq(n, 1 / SR)
    shape = np.sqrt(np.interp(f, np.fft.rfftfreq(2048, 1 / SR), mean))
    # Below 80 Hz the recordings have the wind on the microphone, above 14 kHz nothing the MP3 has kept.
    shape *= 1 / np.sqrt(1 + (80 / np.maximum(f, 1)) ** 8) / np.sqrt(1 + (f / 14000) ** 16)
    phase = np.random.default_rng(seed).uniform(0, 2 * np.pi, len(f))
    y = np.fft.irfft(shape * np.exp(1j * phase), n)
    return y * (10 ** (-20 / 20) / np.sqrt(np.mean(y * y)))


def save(path, y):
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(np.clip(np.round(y * 32767.0), -32768, 32767).astype("<i2").tobytes())
    print(f"{path}: {len(y) / SR:.1f} s, peak {20 * np.log10(np.abs(y).max()):.1f} dBFS, seam {abs(y[0] - y[-1]):.4f}, a step in it {np.abs(np.diff(y)).mean():.4f}")


dry, wet, out = sys.argv[1:4]
x = decode(dry)
save(f"{out}/tread.wav", endless([spectrum(x, 5.3)], 1))
x = decode(wet)
save(f"{out}/spray.wav", endless([spectrum(x, t) for t in (13.6, 24.2, 45.2, 63.1)], 2))
