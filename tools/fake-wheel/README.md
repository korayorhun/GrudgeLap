# A steering wheel that is not there

`dinput8.c` builds into a stand-in for Windows' `dinput8.dll`. Beside the game's executable it is loaded in the real
library's place, and the game then has a wheel, pedals and a lever that play a script. The readings go the whole way a
real set's go: looking for devices on a thread of its own, opening them, their ranges, losing one and finding it again.
It is a test tool: it is not built with the game and never ships.

    cl /O2 /LD /MT /D_CRT_SECURE_NO_WARNINGS dinput8.c user32.lib /Fe:dinput8.dll

- `GLP_FAKE_WHEEL=<file>` in the environment names the script. The devices come first:
  `device <number> <product, hex> <axes> <buttons> <name>` with the axes as `0,1,5` (0 to 7: X Y Z RX RY RZ and two
  sliders), and `rest <number> a<axis> <value>` for an axis that does not read 0 while nobody touches it. A name that
  begins with `pad:` is an XInput pad's second appearance, which the game has to leave alone.
- Then what happens, in seconds: `<from> <to> <number> <what>` with `a<axis> <value> [<value at the end>]` (it stays where
  it was last put), `b<button>` (counted from 1, held for the span), `hat <degrees>` `off` (unplugged for the span) or
  `moved` (the same, and afterwards in another USB socket: what the game had opened never answers again).
- The clock starts when the file `<script>.go` appears, so that a run can wait until the level has loaded.
