/*
 * C interface of GrudgeLap.Physics.Native.dll, the simulation core (vehicle dynamics, track, race rules) built
 * with NativeAOT. The layouts below mirror physics.native/NativeTypes.cs field for field; change both together
 * and bump GLP_ABI_VERSION, which glp_abi_version() returns so a caller can refuse a mismatched library.
 *
 * Coordinates are the simulation's: metres, +X right, +Y up, +Z forward. Godot shows them as (x, y, -z), Unreal
 * as (x, -z, y) * 100 cm. A session is used from one thread at a time; sessions are independent.
 * Functions return 0 on success and -1 on failure (glp_last_error describes it), unless noted.
 */
#pragma once

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define GLP_ABI_VERSION 16

typedef intptr_t glp_session; /* 0 is no session */
typedef intptr_t glp_engine;  /* 0 is no engine voice */
typedef intptr_t glp_finder;  /* 0 is no finder */

/* glp_create flags */
#define GLP_TRAFFIC 1 /* the drones of the original: five cars ahead, three oncoming, or as many as GLP_TRAFFIC_MASK says */
#define GLP_SPEED_ROUTE 2 /* the attract-mode driver takes the speed route (past the level crossing), not the stunt route */
#define GLP_HEAVY_TRAFFIC 4 /* ABI 11, with GLP_TRAFFIC: there are tipper trucks and a school bus among the drones (glp_traffic_bodies) */
/* The credit's weather (ABI 7): bits 4-5 hold a GLP_WEATHER_* value (0, dry, when left out); GLP_RANDOM_WEATHER has the core
 * draw one as the Godot version does (dry 55 %, overcast 20 %, wet 12 %, rain 13 %). */
#define GLP_WEATHER_SHIFT 4
#define GLP_WEATHER_MASK 0x30
#define GLP_RANDOM_WEATHER 0x40
/* How busy the road is (ABI 16), with GLP_TRAFFIC: bits 8-10 hold a GLP_DENSITY_* value; 0, when left out, is the usual road. */
#define GLP_TRAFFIC_SHIFT 8
#define GLP_TRAFFIC_MASK 0x700
#define GLP_DENSITY_LIGHT 1     /* 3 ahead, 2 oncoming */
#define GLP_DENSITY_NORMAL 2    /* 5 and 3 */
#define GLP_DENSITY_HEAVY 3     /* 10 and 7 */
#define GLP_DENSITY_RUSH_HOUR 4 /* 24 and 18 */
#define GLP_WEATHER_DRY 0      /* a clear day */
#define GLP_WEATHER_OVERCAST 1 /* grey sky, soft light, dry road */
#define GLP_WEATHER_WET 2      /* after rain: wet, dark, mirror-like road with puddles; grip 0.74 of dry (grass 0.80) */
#define GLP_WEATHER_RAIN 3     /* raining: the wet road, rain in the air; grip 0.68 (grass 0.75) */

/* DriverInputs. gear: -1 reverse, 0 neutral, 1..7, or GLP_NO_GEAR_CHANGE to keep the current one. */
#define GLP_NO_GEAR_CHANGE 99
typedef struct glp_inputs
{
    float steer;      /* -1 left .. 1 right */
    float throttle;   /* 0..1 */
    float brake;      /* 0..1 */
    float clutch;     /* 0..1, 1 = pedal down */
    int32_t gear;
    int32_t ignition; /* non-zero: turning the key */
    int32_t shift_up;
    int32_t shift_down;
    int32_t whole_lock; /* ABI 15, non-zero: steer is a share of the car's whole lock at every speed (a real steering wheel), not of what the speed leaves of it */
} glp_inputs;

/* ABI 14: how one axis of a controller is read. The raw readings with the control let go (rest), at its end (full) and at the other end of
 * one with two directions (opposite; the same as rest for a pedal); full below rest is an axis that runs backwards. dead_zone is the share of
 * the travel next to the rest that counts as rest, exponent the curve (1 a straight line), gain what the full travel gives (1 all of it). */
typedef struct glp_axis
{
    float rest;
    float full;
    float opposite;
    float dead_zone;
    float exponent;
    float gain;
} glp_axis;

/* SessionPhase */
enum { GLP_PHASE_SELECT_TRANSMISSION, GLP_PHASE_START_ENGINE, GLP_PHASE_DRIVING, GLP_PHASE_REPLAY, GLP_PHASE_FINISHED };
/* TransmissionMode */
enum { GLP_AUTOMATIC, GLP_MANUAL_AUTO_CLUTCH, GLP_MANUAL_CLUTCH };
/* RouteKind */
enum { GLP_ROUTE_UNDECIDED, GLP_ROUTE_SPEED, GLP_ROUTE_STUNT };
/* SurfaceType */
enum { GLP_SURFACE_NONE, GLP_SURFACE_ROAD, GLP_SURFACE_GRASS, GLP_SURFACE_CHASM, GLP_SURFACE_PAD };
/* CrashReason */
enum { GLP_CRASH_NONE, GLP_CRASH_HARD_LANDING, GLP_CRASH_ROLLED_OVER, GLP_CRASH_FELL_OFF_BRIDGE, GLP_CRASH_HIT_TREE,
       GLP_CRASH_HIT_BUILDING, GLP_CRASH_HIT_TRAIN, GLP_CRASH_HIT_TRAFFIC, GLP_CRASH_HIT_COW };
/* RaceEvent: glp_state.events has bit (1 << event) set for each event of the last step. */
enum { GLP_EVENT_ENGINE_STARTED, GLP_EVENT_ENGINE_STALLED, GLP_EVENT_ROUTE_CHOSEN, GLP_EVENT_CHECKPOINT_PASSED,
       GLP_EVENT_LAP_COMPLETED, GLP_EVENT_NEW_BEST_LAP, GLP_EVENT_LEFT_ROAD, GLP_EVENT_OFF_ROAD_TIMEOUT,
       GLP_EVENT_WRONG_WAY, GLP_EVENT_CRASHED, GLP_EVENT_TIME_OUT, GLP_EVENT_COW_HIT, GLP_EVENT_SIGN_HIT,
       GLP_EVENT_KNOCKED, GLP_EVENT_COW_MOOED,
       GLP_EVENT_ROADSIDE_HIT /* ABI 13: something beside the road gave way in the last step (glp_roadside_hits) */ };
/* KnockKind: what the car knocked into (glp_state.knock_kind). */
enum { GLP_KNOCK_SOLID, GLP_KNOCK_DRONE, GLP_KNOCK_COW, GLP_KNOCK_LANDING, GLP_KNOCK_RAIL,
       GLP_KNOCK_ROADSIDE /* ABI 13: something beside the road that held (a pole, a tree; a fence met too slowly), by its place in glp_set_roadside's list */ };
/* PropKind */
enum { GLP_PROP_BARN, GLP_PROP_HOUSE, GLP_PROP_SHOP, GLP_PROP_HUT, GLP_PROP_TREE, GLP_PROP_COW, GLP_PROP_SIGN,
       GLP_PROP_SIGNPOST, GLP_PROP_TOWER, GLP_PROP_BARRIER, GLP_PROP_TRAIN, GLP_PROP_FLOWERS, GLP_PROP_FIELD,
       GLP_PROP_GATE, GLP_PROP_CROSSBUCK, GLP_PROP_PUMP, GLP_PROP_PIER };

/* RoadsideKind: what stands beside the road and gives way to the car, poles and trees excepted (ABI 13). */
enum { GLP_ROADSIDE_MARKER, GLP_ROADSIDE_MAILBOX, GLP_ROADSIDE_WIRE_FENCE, GLP_ROADSIDE_RAIL_FENCE, GLP_ROADSIDE_GATE, GLP_ROADSIDE_POLE,
       GLP_ROADSIDE_TREE /* the foot of a tree: its trunk alone */ };

/* TrafficKind: what a drone is (ABI 11). */
enum { GLP_DRONE_CAR, GLP_DRONE_TRUCK, GLP_DRONE_BUS };

/* ABI 11: a drone's kind and size, the same for the whole session. */
typedef struct glp_traffic_body
{
    int32_t kind;       /* GLP_DRONE_* */
    float half_length;  /* m, from the middle of its length, where its pose is */
    float half_width;
    float height;       /* m over the road */
    float wheel_radius; /* m, rolling */
} glp_traffic_body;

/* A quaternion is x, y, z, w in simulation space throughout. */
typedef struct glp_state
{
    float position[3];        /* car's centre of gravity */
    float orientation[4];
    float velocity[3];
    float speed;              /* m/s along the car's forward axis */
    float steer_angle;        /* rad of the front wheels, positive to the right */
    float rpm;
    int32_t gear;
    int32_t phase;
    int32_t lap;
    int32_t on_road;
    int32_t airborne;
    float time_remaining;     /* s */
    float lap_time;           /* s */
    float best_lap_time;      /* s, +inf before the first lap */
    int64_t score;
    float wheel_spin[4];      /* rad, accumulated; front left, front right, rear left, rear right */
    float wheel_compression[4]; /* m of suspension travel used; 0 when the wheel is in the air, but the static sag, with
                                   wheel_contact 0, while the car has been set down and not stepped yet */
    int32_t wheel_contact[4];
    float hub_height;         /* m, the wheel hubs' rest plane below the centre of gravity (VehicleSpec.HubHeight) */
    float suspension_rest;    /* m of travel at full droop (VehicleSpec.SuspensionRest) */
    /* ABI 2 */
    int32_t car;              /* catalogue index */
    int32_t forward_gears;
    int32_t transmission;     /* GLP_AUTOMATIC.. */
    int32_t engine_running;
    float engine_torque;      /* N m at the crank, negative on the overrun */
    float lateral_acceleration;      /* m/s2, positive to the right */
    float longitudinal_acceleration; /* m/s2, positive forward */
    int32_t wheel_surface[4]; /* GLP_SURFACE_* */
    float wheel_slip_angle[4];       /* rad */
    float wheel_slip_ratio[4];
    int32_t route;            /* GLP_ROUTE_* */
    int32_t off_road;
    float off_road_timer;     /* s since the car left the road; at the limit it is put back */
    int32_t wrong_way;
    int32_t crash_count;
    int32_t last_crash;       /* GLP_CRASH_* */
    uint32_t events;          /* bit (1 << GLP_EVENT_*) per event of the last step */
    int32_t last_soft_hit;    /* prop index of the sign or cow hit in the last step, or -1 */
    int32_t grudge_match;     /* a best lap is loaded: its ghost races */
    int32_t ghost_visible;
    float ghost_position[3];
    float ghost_orientation[4];
    float ghost_steer;
    float replay_time;        /* s into the instant replay */
    float replay_seconds;     /* its length */
    float replay_position[3]; /* the recorded pose at replay_time */
    float replay_orientation[4];
    float replay_steer;
    float elapsed;            /* s since the session started */
    int32_t train_running;
    /* ABI 5 */
    float credit_best_lap;    /* s, the best lap of this credit alone (a loaded ghost's does not count); +inf before one */
    int32_t credit_best_route; /* GLP_ROUTE_* of that lap */
    /* ABI 6: knocks the car survives (below the crash speed it bounces off, dented) and the cows */
    float damage;             /* 0 sound .. 1 a write-off (a crash); repaired after the replay */
    int32_t knock_kind;       /* GLP_KNOCK_* of the last knock (GLP_EVENT_KNOCKED) */
    float knock_point[3];     /* where it struck, in the car's frame (x right, y up, z forward, from the centre of gravity) */
    float knock_normal[3];    /* the way the blow pushed in, car's frame: from the car towards what it hit */
    float knock_speed;        /* closing speed, m/s */
    int32_t knock_index;      /* prop, drone, cow or roadside index by knock_kind; -1 for a landing and a deck's rail */
    int32_t cow_mooed;        /* index into glp_cows of a cow that mooed on its own in the last step (GLP_EVENT_COW_MOOED), or -1 */
    /* ABI 7: the weather of the credit */
    int32_t weather;          /* GLP_WEATHER_* */
    float wetness;            /* 0 dry .. 1 streaming: the view's darkening, roughness and puddles */
    /* ABI 12: the water the tyres stand in and the wind the car drives through */
    float wheel_water[4];     /* mm under the tyre: a film of 0.5 in the rain, up to 5 in a puddle; 0 on a dry road and in the air */
    float wheel_afloat[4];    /* 0 the tyre is on the road .. 1 it floats (aquaplaning) and holds nothing */
    float wind[3];            /* the air's velocity, m/s, x east, y up, z north */
} glp_state;

/* The catalogue's static facts about a car: what instruments and a car body need. */
typedef struct glp_car_spec
{
    int32_t style;            /* 0 flat-12, 1 V8, 2 hot hatch, 3 rally hatch (turbo four), 4 V6 hatch, 5 saloon, 6 estate, 7 fleet saloon,
                                 8 flat-plane V8, 9 five-cylinder hatch, 10 1.6 hatch, 11 turbo hot hatch of 2018, 12 boxer coupe (CarStyle; 8-12 since ABI 8) */
    int32_t forward_gears;
    float speedo_max_mph;
    float redline_rpm;
    float wheel_radius;       /* m */
    float half_track;         /* m, hub to centre line */
    float front_axle;         /* m, centre of gravity to the front hubs */
    float rear_axle;          /* m, centre of gravity to the rear hubs */
    float hub_height;         /* m, the hubs' rest plane below the centre of gravity */
    float suspension_rest;    /* m of travel at full droop */
    float cg_height;          /* m, the centre of gravity over the road at rest, with the static sag */
    float whole_lock;         /* rad the front wheels turn to each side at a standstill: what glp_inputs.steer is a share of with whole_lock (ABI 15) */
} glp_car_spec;

/* A moving body: a traffic car (colour: paint index), a car of the train (colour: 0 locomotive, 1 wagon) or a cow
 * (glp_cows; colour: the cow's prop index in glp_props, position on the ground under its middle, its head along +x). */
typedef struct glp_body
{
    float position[3];        /* traffic: centre of gravity; train: on the ground, mid-car */
    float orientation[4];
    float speed;              /* m/s */
    int32_t colour;
} glp_body;

typedef struct glp_prop
{
    int32_t kind;             /* GLP_PROP_* */
    float position[3];
    float yaw_degrees;
    float size[3];
    int32_t knocked;          /* a sign the car has tipped over */
} glp_prop;

/* ABI 13: a thing beside the road. */
typedef struct glp_roadside_thing
{
    int32_t kind;             /* GLP_ROADSIDE_* */
    float start[3];           /* on the ground: the foot of what stands on one post, or one end of a fence's bay or a gate */
    float end[3];             /* the bay's other end; start again for what stands on one post */
    int32_t broken;           /* the car has broken it this credit (glp_set_roadside does not read it) */
} glp_roadside_thing;

/* ABI 13: one of them giving way. */
typedef struct glp_roadside_hit
{
    int32_t index;            /* into the list of glp_set_roadside */
    float point[3];           /* where the car touched it, at the height of the car's centre of gravity */
    float velocity[3];        /* the car's velocity there at that moment, m/s, before it lost any */
} glp_roadside_hit;

int32_t glp_abi_version(void);
int32_t glp_car_count(void);
/* The car's name as UTF-8, like glp_message. */
int32_t glp_car_name(int32_t car, char* buffer, int32_t capacity);
int32_t glp_get_car_spec(int32_t car, glp_car_spec* out);
/* A line of what the showroom and the title screen print about a car, as UTF-8 like glp_car_name (ABI 10): line 0 its
 * layout (the year, where the engine sits, the driven wheels, the gearbox, the weight on each axle), line 1 its figures
 * (power, torque, mass, tyres), line 2 the title screen's short line (power, mass, driven wheels, gears). Worked out
 * from the car's specification, so the figures are the simulation's own. Returns -1 for any other line. */
int32_t glp_car_facts(int32_t car, int32_t line, char* buffer, int32_t capacity);
/* car: catalogue index; flags: GLP_TRAFFIC | GLP_SPEED_ROUTE or 0. Returns 0 on failure. */
glp_session glp_create(int32_t car, int32_t flags);
void glp_destroy(glp_session session);
int32_t glp_choose_transmission(glp_session session, int32_t mode);
/* Skips the instant replay, or puts the car back on the road while the off-road clock runs. */
int32_t glp_abort(glp_session session);
/* The attract-mode driver: the inputs it would give now (it turns the key, then drives the lap). */
int32_t glp_scripted_inputs(glp_session session, glp_inputs* out);
/* Advances the session by dt seconds (the vehicle integrates at 240 Hz inside). */
int32_t glp_step(glp_session session, const glp_inputs* inputs, float dt);
/* ABI 9: the pedals a driver on keys actually holds. A key is all or nothing, so a key's throttle is eased against
 * wheelspin and its brake against a locking wheel, in place; say which pedals come from keys (a pad's trigger has a
 * position of its own and is left alone). Call before glp_step with the inputs the keys gave. */
int32_t glp_feather_inputs(glp_session session, glp_inputs* inputs, int32_t throttle_from_key, int32_t brake_from_key);
/* ABI 14: the control's position at a raw reading of its axis: -1 (opposite) .. 0 (rest) .. 1 (full). Needs no session. */
float glp_axis_value(const glp_axis* axis, float raw);
/* ABI 15: finds the axis a player has just moved ("turn the wheel to the left", "press the gas and let it go"). One finder for one question:
 * feed it the readings of all axes (-1 .. 1 over each one's range) on every frame, seconds after the last, and ask. The two questions return the
 * axis's index and how it reads, or -1 while there is none. taken says for each axis what has been given away of it: 0 nothing, 1 the part above
 * its rest, -1 the part below (two pedals can share an axis), 2 all of it. */
glp_finder glp_finder_create(int32_t axes);
void glp_finder_destroy(glp_finder finder);
int32_t glp_finder_feed(glp_finder finder, const float* raw, int32_t count, float seconds);
int32_t glp_finder_wheel(glp_finder finder, glp_axis* out);
int32_t glp_finder_pedal(glp_finder finder, const int32_t* taken, int32_t count, glp_axis* out);
/* ABI 9: the ground's height (m) at a point: the terrain with the roads at grade; a deck (a bridge, the loop) is not
 * ground. For cameras, which must stay over it. */
int32_t glp_ground_height(glp_session session, float x, float z, float* out_height);
int32_t glp_get_state(glp_session session, glp_state* out);
/* The HUD message as UTF-8, cut to capacity - 1 bytes and terminated; returns its full length in bytes. */
int32_t glp_message(glp_session session, char* buffer, int32_t capacity);
/* These fill up to capacity entries and return how many there are (call with 0 to count). */
int32_t glp_traffic(glp_session session, glp_body* out, int32_t capacity);
/* ABI 11: entry i is what glp_traffic's entry i is. */
int32_t glp_traffic_bodies(glp_session session, glp_traffic_body* out, int32_t capacity);
int32_t glp_train(glp_session session, glp_body* out, int32_t capacity);
int32_t glp_props(glp_session session, glp_prop* out, int32_t capacity);
/* ABI 6: the cows as they stand now (they are shoved, stagger and trot off). */
int32_t glp_cows(glp_session session, glp_body* out, int32_t capacity);
/* ABI 13: the host says what stands beside the road, once, before the first step: the level's own instances, so that what
 * is struck is what is seen. Replaces the list, and all of it stands. A thing that gives way costs the car the energy it
 * takes to break and some of its paint (glp_state.damage), and is out of the way for the rest of the credit; one that
 * holds is a knock (GLP_KNOCK_ROADSIDE), a pole or a tree above the crash speed a crash (GLP_CRASH_HIT_BUILDING,
 * GLP_CRASH_HIT_TREE). The trees among glp_props are solid without it. Bays that share an end (within 0.6 m) are one fence.
 * Fails on an unknown kind and on a bay longer than 50 m; the old list then stays. */
int32_t glp_set_roadside(glp_session session, const glp_roadside_thing* things, int32_t count);
/* These fill up to capacity entries and return how many there are. */
int32_t glp_roadside(glp_session session, glp_roadside_thing* out, int32_t capacity);
/* What gave way in the last glp_step, in the order it was met. */
int32_t glp_roadside_hits(glp_session session, glp_roadside_hit* out, int32_t capacity);
/* ABI 13, for tests: sets the car down on the ground at (x, z), its nose along heading_degrees (0 along +z, 90 along +x),
 * rolling at speed m/s in a gear that suits it, the engine running. The next step may strike something. The lap in progress
 * no longer counts. Returns -1 when the session is not driving (GLP_PHASE_DRIVING). */
int32_t glp_place(glp_session session, float x, float z, float heading_degrees, float speed);
/* The best lap (the ghost's recording) serialized; returns its size, 0 when there is none. */
int32_t glp_best_lap(glp_session session, uint8_t* buffer, int32_t capacity);
/* Installs a best lap from glp_best_lap's bytes before the start: its ghost races. */
int32_t glp_load_best_lap(glp_session session, const uint8_t* data, int32_t length);
/*
 * The engine sound (the repository's audio/GranularEngine): an engine rebuilt firing pulse by firing pulse from
 * recordings. folder (UTF-8) holds engine_drive.wav/.json and, optionally, engine_idle.wav/.json as
 * tools/make-engine-bank.py writes them; cylinders: 8 or 12. Returns 0 on failure. An engine voice is used from
 * one thread at a time (a host's audio thread) and is independent of sessions.
 */
glp_engine glp_engine_create(const char* folder, int32_t cylinders);
/* The voice of the catalogue's car (0 .. glp_car_count() - 1) from the banks in folder, with that car's cylinders,
 * voiced for its body and trimmed over its redline. glp_engine_create finds the car by the folder's name, which names
 * one car only while every car has banks of its own (the five cars added in cars13 played the nearest existing banks
 * until theirs landed in cars13 stage 2), so a host that knows the car calls this one. ABI 8; the rest is ABI 7's, unchanged, but for the
 * catalogue's five more cars (glp_car_count, glp_car_spec's style 8-12). */
glp_engine glp_engine_create_for_car(const char* folder, int32_t car);
void glp_engine_destroy(glp_engine engine);
/* The rate the voice renders at, its recordings' (Hz). */
int32_t glp_engine_sample_rate(glp_engine engine);
/* Fills frames mono samples: the engine at rpm under load (0 closed throttle .. 1 full), gliding from the previous
 * call's values across the block. running 0 fades it out; interior non-zero hears it from the cabin. */
int32_t glp_engine_render(glp_engine engine, float* out, int32_t frames, float rpm, float load, int32_t running, int32_t interior, float volume);
/* The last failure on this thread, like glp_message. */
int32_t glp_last_error(char* buffer, int32_t capacity);

#ifdef __cplusplus
}
#endif
