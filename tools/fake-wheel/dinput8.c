/*
 * A steering wheel, pedals and a lever that are not there: put beside the game's executable as dinput8.dll, this stands in for Windows' own DirectInput, so that a hidden
 * run goes the whole way a real set's readings go (GlpDevices: looking for devices, opening them, their ranges, losing them and finding them again). For tests only: it is
 * not part of the game and never ships.
 *
 * GLP_FAKE_WHEEL names a script (tools/fake-wheel/README.md). Its seconds count from the moment the file <script>.go appears:
 *   device <number> <product, hex> <axes, e.g. 0,1,5> <buttons> <name...>     a device; a name that begins with "pad:" is an XInput pad's second appearance
 *   rest <number> a<axis> <value>                                             what an axis reads while nobody moves it, -1 to 1 (0 without this line)
 *   <from> <to> <number> a<axis> <value> [<value at the end>]                 an axis moved for the span; it stays where it was last put
 *   <from> <to> <number> b<button>                                            a button held, counted from 1
 *   <from> <to> <number> hat <degrees>                                        the direction cross
 *   <from> <to> <number> off                                                  the device is unplugged
 *   <from> <to> <number> moved                                                the same, and then it is in another socket: what was opened before is dead for good
 */
#define DIRECTINPUT_VERSION 0x0800
#define INITGUID
#include <windows.h>
#include <dbt.h>
#include <dinput.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct { double from, to, a, b; int device, index; char what; } LINE;
typedef struct { int used, axes[8], buttons, pad; DWORD product; char name[64]; double rest[8]; } SPEC;
static LINE lines[1024];
static SPEC specs[8];
static int count = -1;
static char go[MAX_PATH + 4];
static LONGLONG zero = 0, frequency = 1;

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

static int is_off(int device, double t)
{
    int i;
    for (i = 0; i < count; i++) if ((lines[i].what == 'o' || lines[i].what == 'm') && lines[i].device == device && t >= lines[i].from && t < lines[i].to) return 1;
    return 0;
}

/* An open device whose plug has been put into another socket since. */
static int is_dead(int device, double born, double t)
{
    int i;
    for (i = 0; i < count; i++) if (lines[i].what == 'm' && lines[i].device == device && t >= lines[i].from && born < lines[i].from) return 1;
    return 0;
}

/* Windows tells every top-level window when a plug goes in or out. */
static DWORD WINAPI tell(LPVOID unused)
{
    int was[8] = { 0 }, d;
    (void)unused;
    for (;;)
    {
        int changed = 0;
        double t = now();
        for (d = 0; d < 8; d++) if (specs[d].used && is_off(d, t) != was[d]) { was[d] = !was[d]; changed = 1; }
        if (changed)
        {
            HWND window = NULL;
            while ((window = FindWindowExW(NULL, window, L"GlpDeviceListener", NULL)) != NULL)
            {
                DWORD process = 0;
                GetWindowThreadProcessId(window, &process);
                if (process == GetCurrentProcessId()) PostMessageW(window, WM_DEVICECHANGE, DBT_DEVNODES_CHANGED, 0);
            }
        }
        Sleep(50);
    }
}

static void load(void)
{
    char path[MAX_PATH] = "", text[256];
    LARGE_INTEGER f;
    FILE* file;
    count = 0;
    QueryPerformanceFrequency(&f);
    frequency = f.QuadPart;
    if (!GetEnvironmentVariableA("GLP_FAKE_WHEEL", path, MAX_PATH) || !(file = fopen(path, "r"))) return;
    sprintf(go, "%s.go", path);
    while (count < 1024 && fgets(text, sizeof text, file))
    {
        int d, k, n;
        unsigned product;
        double value;
        char axes[64], what[16];
        LINE* l = &lines[count];
        text[strcspn(text, "\r\n")] = 0;
        n = 0;
        if (sscanf(text, "device %d %x %63s %d %n", &d, &product, axes, &k, &n) == 4 && d >= 0 && d < 8)
        {
            char* one = strtok(axes, ",");
            specs[d].used = 1;
            specs[d].product = product;
            specs[d].buttons = k;
            specs[d].pad = !strncmp(text + n, "pad:", 4);
            strncpy(specs[d].name, text + n, 63);
            for (; one; one = strtok(NULL, ",")) if (*one >= '0' && *one <= '7') specs[d].axes[*one - '0'] = 1;
        }
        else if (sscanf(text, "rest %d a%d %lf", &d, &k, &value) == 3 && d >= 0 && d < 8 && k >= 0 && k < 8) specs[d].rest[k] = value;
        else if ((n = sscanf(text, "%lf %lf %d %15s %lf %lf", &l->from, &l->to, &l->device, what, &l->a, &l->b)) >= 4)
        {
            l->what = what[0];
            l->index = atoi(what + 1);
            if (n < 6) l->b = l->a;
            count++;
        }
    }
    fclose(file);
    CreateThread(NULL, 0, tell, NULL, 0, NULL);
}

/* ---- a device ---- */

typedef struct { const IDirectInputDevice8WVtbl* table; LONG refs; int device, acquired; LONG low, high; double born; } DEVICE;

static HRESULT STDMETHODCALLTYPE dev_query(IDirectInputDevice8W* me, REFIID id, void** out) { (void)me; (void)id; *out = NULL; return E_NOINTERFACE; }
static ULONG STDMETHODCALLTYPE dev_add(IDirectInputDevice8W* me) { return InterlockedIncrement(&((DEVICE*)me)->refs); }
static ULONG STDMETHODCALLTYPE dev_release(IDirectInputDevice8W* me) { LONG n = InterlockedDecrement(&((DEVICE*)me)->refs); if (!n) free(me); return n; }
static HRESULT STDMETHODCALLTYPE dev_caps(IDirectInputDevice8W* me, LPDIDEVCAPS caps)
{
    int i;
    const SPEC* s = &specs[((DEVICE*)me)->device];
    caps->dwFlags = DIDC_ATTACHED;
    caps->dwAxes = 0;
    for (i = 0; i < 8; i++) caps->dwAxes += s->axes[i];
    caps->dwButtons = s->buttons;
    caps->dwPOVs = 1;
    return DI_OK;
}
static HRESULT STDMETHODCALLTYPE dev_objects(IDirectInputDevice8W* me, LPDIENUMDEVICEOBJECTSCALLBACKW f, LPVOID p, DWORD d) { (void)me; (void)f; (void)p; (void)d; return DIERR_UNSUPPORTED; }
static HRESULT STDMETHODCALLTYPE dev_get(IDirectInputDevice8W* me, REFGUID what, LPDIPROPHEADER to)
{
    const DEVICE* d = (DEVICE*)me;
    if ((const void*)what == (const void*)MAKEDIPROP(12))   /* DIPROP_GUIDANDPATH */
    {
        DIPROPGUIDANDPATH* path = (DIPROPGUIDANDPATH*)to;
        swprintf(path->wszPath, MAX_PATH, specs[d->device].pad ? L"\\\\?\\hid#vid_045e&pid_02ff&ig_00#%d" : L"\\\\?\\hid#vid_%04x#%d", specs[d->device].pad ? d->device : (int)(specs[d->device].product & 0xffff), d->device);
        return DI_OK;
    }
    return DIERR_UNSUPPORTED;
}
static HRESULT STDMETHODCALLTYPE dev_set(IDirectInputDevice8W* me, REFGUID what, LPCDIPROPHEADER from)
{
    if ((const void*)what == (const void*)MAKEDIPROP(4)) { ((DEVICE*)me)->low = ((const DIPROPRANGE*)from)->lMin; ((DEVICE*)me)->high = ((const DIPROPRANGE*)from)->lMax; }
    return DI_OK;
}
static HRESULT STDMETHODCALLTYPE dev_acquire(IDirectInputDevice8W* me)
{
    DEVICE* d = (DEVICE*)me;
    if (is_off(d->device, now()) || is_dead(d->device, d->born, now())) return DIERR_UNPLUGGED;
    if (d->acquired) return S_FALSE;
    d->acquired = 1;
    return DI_OK;
}
static HRESULT STDMETHODCALLTYPE dev_unacquire(IDirectInputDevice8W* me) { ((DEVICE*)me)->acquired = 0; return DI_OK; }
static HRESULT STDMETHODCALLTYPE dev_state(IDirectInputDevice8W* me, DWORD size, LPVOID to)
{
    DEVICE* d = (DEVICE*)me;
    DIJOYSTATE2* js = (DIJOYSTATE2*)to;
    double t = now(), axis[8];
    LONG* places[8];
    int i;
    if (size != sizeof *js) return DIERR_INVALIDPARAM;
    if (is_off(d->device, t) || is_dead(d->device, d->born, t)) { d->acquired = 0; return DIERR_INPUTLOST; }
    if (!d->acquired) return DIERR_NOTACQUIRED;
    memset(js, 0, sizeof *js);
    for (i = 0; i < 4; i++) js->rgdwPOV[i] = 0xFFFFFFFF;
    for (i = 0; i < 8; i++) axis[i] = specs[d->device].rest[i];
    for (i = 0; i < count; i++)
    {
        const LINE* l = &lines[i];
        if (l->device != d->device || t < l->from) continue;
        if (l->what == 'a' && l->index >= 0 && l->index < 8) axis[l->index] = t >= l->to || l->to <= l->from ? l->b : l->a + (l->b - l->a) * (t - l->from) / (l->to - l->from);
        if (t >= l->to) continue;
        if (l->what == 'b' && l->index >= 1 && l->index <= 128) js->rgbButtons[l->index - 1] = 0x80;
        if (l->what == 'h') js->rgdwPOV[0] = (DWORD)(l->a * 100);
    }
    places[0] = &js->lX; places[1] = &js->lY; places[2] = &js->lZ; places[3] = &js->lRx; places[4] = &js->lRy; places[5] = &js->lRz; places[6] = &js->rglSlider[0]; places[7] = &js->rglSlider[1];
    for (i = 0; i < 8; i++) if (specs[d->device].axes[i]) *places[i] = d->low + (LONG)((axis[i] + 1) * 0.5 * (d->high - d->low) + 0.5);
    return DI_OK;
}
static HRESULT STDMETHODCALLTYPE dev_data(IDirectInputDevice8W* me, DWORD a, LPDIDEVICEOBJECTDATA b, LPDWORD c, DWORD e) { (void)me; (void)a; (void)b; (void)c; (void)e; return DIERR_UNSUPPORTED; }
static HRESULT STDMETHODCALLTYPE dev_format(IDirectInputDevice8W* me, LPCDIDATAFORMAT f) { (void)me; return f->dwDataSize == sizeof(DIJOYSTATE2) ? DI_OK : DIERR_INVALIDPARAM; }
static HRESULT STDMETHODCALLTYPE dev_event(IDirectInputDevice8W* me, HANDLE h) { (void)me; (void)h; return DI_OK; }
static HRESULT STDMETHODCALLTYPE dev_level(IDirectInputDevice8W* me, HWND w, DWORD f)
{
    /* As Windows has it: a top-level window of this very process, and one of each pair of levels. */
    DWORD process = 0;
    (void)me;
    GetWindowThreadProcessId(w, &process);
    return process == GetCurrentProcessId() && f == (DISCL_BACKGROUND | DISCL_NONEXCLUSIVE) ? DI_OK : E_HANDLE;
}
static HRESULT STDMETHODCALLTYPE dev_object(IDirectInputDevice8W* me, LPDIDEVICEOBJECTINSTANCEW o, DWORD at, DWORD how)
{
    static const DWORD places[8] = { DIJOFS_X, DIJOFS_Y, DIJOFS_Z, DIJOFS_RX, DIJOFS_RY, DIJOFS_RZ, DIJOFS_SLIDER(0), DIJOFS_SLIDER(1) };
    int i;
    if (how != DIPH_BYOFFSET || o->dwSize != sizeof *o) return DIERR_INVALIDPARAM;
    for (i = 0; i < 8; i++) if (places[i] == at && specs[((DEVICE*)me)->device].axes[i]) return DI_OK;
    return DIERR_OBJECTNOTFOUND;
}
static HRESULT STDMETHODCALLTYPE dev_info(IDirectInputDevice8W* me, LPDIDEVICEINSTANCEW i) { (void)me; (void)i; return DIERR_UNSUPPORTED; }
static HRESULT STDMETHODCALLTYPE dev_panel(IDirectInputDevice8W* me, HWND w, DWORD f) { (void)me; (void)w; (void)f; return DIERR_UNSUPPORTED; }
static HRESULT STDMETHODCALLTYPE dev_init(IDirectInputDevice8W* me, HINSTANCE h, DWORD v, REFGUID g) { (void)me; (void)h; (void)v; (void)g; return DI_OK; }
static HRESULT STDMETHODCALLTYPE dev_poll(IDirectInputDevice8W* me) { return ((DEVICE*)me)->acquired ? DI_NOEFFECT : DIERR_NOTACQUIRED; }

static IDirectInputDevice8WVtbl device_table;

/* ---- the library ---- */

typedef struct { const IDirectInput8WVtbl* table; LONG refs; } INPUT8;
static const GUID instance_base = { 0x67726c70, 0, 0, { 0, 0, 0, 0, 0, 0, 0, 0 } };

static HRESULT STDMETHODCALLTYPE in_query(IDirectInput8W* me, REFIID id, void** out) { (void)me; (void)id; *out = NULL; return E_NOINTERFACE; }
static ULONG STDMETHODCALLTYPE in_add(IDirectInput8W* me) { return InterlockedIncrement(&((INPUT8*)me)->refs); }
static ULONG STDMETHODCALLTYPE in_release(IDirectInput8W* me) { LONG n = InterlockedDecrement(&((INPUT8*)me)->refs); if (!n) free(me); return n; }
static HRESULT STDMETHODCALLTYPE in_create(IDirectInput8W* me, REFGUID id, LPDIRECTINPUTDEVICE8W* out, LPUNKNOWN outer)
{
    DEVICE* d;
    (void)me; (void)outer;
    if (id->Data1 != instance_base.Data1 || id->Data2 >= 8 || !specs[id->Data2].used) return DIERR_DEVICENOTREG;
    d = (DEVICE*)calloc(1, sizeof *d);
    d->table = &device_table;
    d->refs = 1;
    d->device = id->Data2;
    d->high = 65535;
    d->born = now();
    *out = (IDirectInputDevice8W*)d;
    return DI_OK;
}
static HRESULT STDMETHODCALLTYPE in_enum(IDirectInput8W* me, DWORD type, LPDIENUMDEVICESCALLBACKW f, LPVOID p, DWORD flags)
{
    int d;
    double t = now();
    (void)me; (void)type; (void)flags;
    Sleep(300);   /* the real one takes its time, and not on the thread that draws */
    for (d = 0; d < 8; d++)
    {
        DIDEVICEINSTANCEW i;
        if (!specs[d].used || is_off(d, t)) continue;
        memset(&i, 0, sizeof i);
        i.dwSize = sizeof i;
        i.guidInstance = instance_base;
        i.guidInstance.Data2 = (USHORT)d;
        i.guidProduct.Data1 = specs[d].product;
        i.dwDevType = DI8DEVTYPE_DRIVING;
        MultiByteToWideChar(CP_UTF8, 0, specs[d].name, -1, i.tszProductName, MAX_PATH);
        if (f(&i, p) == DIENUM_STOP) break;
    }
    return DI_OK;
}
static HRESULT STDMETHODCALLTYPE in_status(IDirectInput8W* me, REFGUID g) { (void)me; (void)g; return DI_OK; }

static IDirectInput8WVtbl input_table;

/* The header has the declaration, without the word that exports it. */
#pragma comment(linker, "/export:DirectInput8Create")
HRESULT WINAPI DirectInput8Create(HINSTANCE module, DWORD version, REFIID id, LPVOID* out, LPUNKNOWN outer)
{
    INPUT8* made;
    (void)module; (void)version; (void)id; (void)outer;
    if (count < 0) load();
    device_table.QueryInterface = dev_query; device_table.AddRef = dev_add; device_table.Release = dev_release; device_table.GetCapabilities = dev_caps; device_table.EnumObjects = dev_objects;
    device_table.GetProperty = dev_get; device_table.SetProperty = dev_set; device_table.Acquire = dev_acquire; device_table.Unacquire = dev_unacquire; device_table.GetDeviceState = dev_state;
    device_table.GetDeviceData = dev_data; device_table.SetDataFormat = dev_format; device_table.SetEventNotification = dev_event; device_table.SetCooperativeLevel = dev_level;
    device_table.GetObjectInfo = dev_object; device_table.GetDeviceInfo = dev_info; device_table.RunControlPanel = dev_panel; device_table.Initialize = dev_init; device_table.Poll = dev_poll;
    input_table.QueryInterface = in_query; input_table.AddRef = in_add; input_table.Release = in_release; input_table.CreateDevice = in_create; input_table.EnumDevices = in_enum; input_table.GetDeviceStatus = in_status;
    made = (INPUT8*)calloc(1, sizeof *made);
    made->table = &input_table;
    made->refs = 1;
    *out = made;
    return DI_OK;
}
