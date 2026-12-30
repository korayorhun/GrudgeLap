# A pad that is not there

`xinput1_4.c` builds into a stand-in for Windows' `XINPUT1_4.dll`. Beside the game's executable it is loaded in the
real library's place, and the game then has a pad that plays a script. The readings go the whole way a real pad's go:
the engine's XInput plugin, its player input with its dead zones, the game; so do plugging the pad in and pulling it out.
It is a test tool: it is not built with the game and never ships.

    cl /O2 /LD /MT /D_CRT_SECURE_NO_WARNINGS xinput1_4.c /Fe:XINPUT1_4.dll

- `GLP_FAKE_PAD=<file>` in the environment names the script: lines of `<from> <to> <what> [<value> [<value at the end>]]`
  in seconds. `lx ly rx ry` go from -1 to 1 and `lt rt` from 0 to 1 (two values: a ramp from one to the other);
  `up down left right start back ls rs lb rb a b x y` hold a button; `off` pulls the pad out for the span.
- The clock starts when the file `<script>.go` appears, so that a run can wait until the level has loaded (its log says
  `new session`). Until then the pad is plugged in and nobody touches it.

Example: choose the little wheel, drive off, lose the pad for three seconds.

    1.5 1.65 back
    ...
    8.6 8.75 a
    9.3 9.45 right
    9.5 16 rt 1
    13 13.6 lx 0 0.25
    16 19 off
    20.5 20.65 a
