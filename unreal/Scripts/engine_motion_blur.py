"""One line for the engine's motion blur shader, once per engine (0.92): python unreal/Scripts/engine_motion_blur.py [the engine's folder, else UE_ROOT, else C:/UE/5.8]

The engine scatters the blur's samples by a fixed pattern of pixels to hide the steps between them, whatever the blur's length. The upscaler has done its work before that, so nothing
smooths the pattern out again: on an object that nearly keeps pace with the camera, the player's car above all, the blur is a few pixels long and every edge came out as a comb of single
pixels. With this line the samples are scattered only where the blur is longer than they can cover pixel by pixel. Without it the game runs just as well, with the combs.
A file changed already is left as it is; one that no longer has the place stops the script. The engine compiles the shader anew at the next start (a few minutes)."""
import os
import sys

MARK = "GrudgeLap: the samples are scattered"
BEFORE = "\tmb_half2 SearchVector0 ="          # the first use of the sample's random offset in MainCS
LINES = """\t// GrudgeLap: the samples are scattered only where the blur is longer than they can cover pixel by pixel. On the short blurs of an
\t// object that nearly keeps pace with the camera the scatter closed nothing and cut every edge into a comb of single pixels.
\tRandom = lerp(0.5, Random, saturate(length(Max0VelocityPixels) / float(MaxSampleCount) - 1.0));

"""


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("UE_ROOT", "C:/UE/5.8")
    path = os.path.join(root, "Engine", "Shaders", "Private", "MotionBlur", "MotionBlurApply.usf")
    with open(path, encoding="utf-8", newline="") as f:
        text = f.read()
    if MARK in text:
        print(f"{path}: has the line already")
        return
    if text.count(BEFORE) != 1:
        sys.exit(f"{path}: the place for the line is not there once but {text.count(BEFORE)} times; another version of the engine?")
    lines = LINES.replace("\n", "\r\n") if "\r\n" in text else LINES
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text.replace(BEFORE, lines + BEFORE))
    print(f"{path}: the line is in")


main()
