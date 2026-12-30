/*
 * A pad that is not there: put beside the game's executable as XINPUT1_4.dll, this stands in for Windows' own XInput library, so that a hidden run goes the whole way a
 * real pad's readings go (the engine's XInput plugin, its player input with its dead zones, the game), the plugging in and out included. For tests only: it is not part of
 * the game and never ships.
 *
 * GLP_FAKE_PAD names a script of lines "<from> <to> <what> [<value> [<value at the end>]]", in seconds since the file <script>.go appeared (tools/fake-pad/README.md):
 *   lx ly rx ry   a stick's axis, -1 to 1      lt rt   a trigger, 0 to 1
 *   up down left right start back ls rs lb rb a b x y   a button, held for the span
 *   off           the pad is unplugged for the span
 * Without the variable the pad is plugged in and nobody touches it.
 */
#include <windows.h>
#include <stdio.h>
#include <string.h>

typedef struct { WORD wButtons; BYTE bLeftTrigger, bRightTrigger; SHORT sThumbLX, sThumbLY, sThumbRX, sThumbRY; } PAD;
typedef struct { DWORD dwPacketNumber; PAD Gamepad; } STATE;

typedef struct { double from, to, a, b; char what[8]; } LINE;
static LINE lines[512];
static int count = -1;
static char go[MAX_PATH + 4];
static LONGLONG zero = 0, frequency = 1;
static DWORD packet = 0;

static void load(void)
{
    char path[MAX_PATH] = "", text[256];
    LARGE_INTEGER f;
    FILE* file;
    count = 0;
    QueryPerformanceFrequency(&f);
    frequency = f.QuadPart;
    if (!GetEnvironmentVariableA("GLP_FAKE_PAD", path, MAX_PATH) || !(file = fopen(path, "r"))) return;
    sprintf(go, "%s.go", path);
    while (count < 512 && fgets(text, sizeof text, file))
    {
        LINE* l = &lines[count];
        int n = sscanf(text, "%lf %lf %7s %lf %lf", &l->from, &l->to, l->what, &l->a, &l->b);
        if (n < 3 || text[0] == '#') continue;
        if (n < 4) l->a = 1;
        if (n < 5) l->b = l->a;
        count++;
    }
    fclose(file);
}

static double now(void)
{
    LARGE_INTEGER t;
    QueryPerformanceCounter(&t);
    if (!zero)
    {
        if (!go[0] || GetFileAttributesA(go) == INVALID_FILE_ATTRIBUTES) return -1;
        zero = t.QuadPart;
    }
    return (double)(t.QuadPart - zero) / (double)frequency;
}

static SHORT stick(double v) { v = v < -1 ? -1 : v > 1 ? 1 : v; return (SHORT)(v < 0 ? v * 32768.0 : v * 32767.0); }

__declspec(dllexport) DWORD WINAPI XInputGetState(DWORD user, STATE* state)
{
    static const struct { const char* name; WORD bit; } buttons[] = { { "up", 1 }, { "down", 2 }, { "left", 4 }, { "right", 8 }, { "start", 16 }, { "back", 32 }, { "ls", 64 }, { "rs", 128 },
        { "lb", 256 }, { "rb", 512 }, { "a", 0x1000 }, { "b", 0x2000 }, { "x", 0x4000 }, { "y", 0x8000 } };
    double t;
    int i, k;
    if (count < 0) load();
    if (user != 0) return ERROR_DEVICE_NOT_CONNECTED;
    memset(state, 0, sizeof *state);
    t = now();
    for (i = 0; i < count; i++) if (t >= lines[i].from && t < lines[i].to && !strcmp(lines[i].what, "off")) return ERROR_DEVICE_NOT_CONNECTED;
    for (i = 0; i < count; i++)
    {
        const LINE* l = &lines[i];
        double v;
        if (t < l->from || t >= l->to) continue;
        v = l->a + (l->b - l->a) * (t - l->from) / (l->to > l->from ? l->to - l->from : 1);
        if (!strcmp(l->what, "lx")) state->Gamepad.sThumbLX = stick(v);
        else if (!strcmp(l->what, "ly")) state->Gamepad.sThumbLY = stick(v);
        else if (!strcmp(l->what, "rx")) state->Gamepad.sThumbRX = stick(v);
        else if (!strcmp(l->what, "ry")) state->Gamepad.sThumbRY = stick(v);
        else if (!strcmp(l->what, "lt")) state->Gamepad.bLeftTrigger = (BYTE)(v * 255);
        else if (!strcmp(l->what, "rt")) state->Gamepad.bRightTrigger = (BYTE)(v * 255);
        else for (k = 0; k < (int)(sizeof buttons / sizeof buttons[0]); k++) if (!strcmp(l->what, buttons[k].name)) state->Gamepad.wButtons |= buttons[k].bit;
    }
    state->dwPacketNumber = ++packet;
    return ERROR_SUCCESS;
}

__declspec(dllexport) DWORD WINAPI XInputSetState(DWORD user, void* vibration) { (void)vibration; return user ? ERROR_DEVICE_NOT_CONNECTED : ERROR_SUCCESS; }
__declspec(dllexport) DWORD WINAPI XInputGetCapabilities(DWORD user, DWORD flags, void* capabilities) { (void)flags; memset(capabilities, 0, 20); return user ? ERROR_DEVICE_NOT_CONNECTED : ERROR_SUCCESS; }
__declspec(dllexport) void WINAPI XInputEnable(BOOL enable) { (void)enable; }
