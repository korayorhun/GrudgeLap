#pragma once

#include "CoreMinimal.h"
#include "GlpRig.h"
#include "InputCoreTypes.h"
#include "grudgelap_physics.h"

class APlayerController;

/** Which way the pad is read (0.99): chosen on the menu's CONTROLS page and kept. */
enum class EGlpController : uint8
{
	Pad,         // a gamepad's stick, on the curve it has had since the Godot version
	MiniWheel,   // a pad with a little wheel in the place of its left stick (Thrustmaster's eSwap module): the wheel's own turn, straight
	WheelSet,    // a real steering wheel with its pedals and, where there is one, its lever (0.100): any that Windows knows, through DirectInput
};

/** What a button of the pad can be told to do while the little wheel steers. */
enum class EGlpShift : uint8 { Up, Down, Neutral, Reverse, Count };

/** The ways through a menu, whatever is pressed for them. */
enum class EGlpNav : uint8 { Up, Down, Left, Right, Take, Back };

/**
 * The little wheel's settings. Such a module gives no more than the left stick's sideways axis (it turns some 95 degrees and centres itself), and it moves what the d-pad
 * sends to four buttons on the pad's back: those must not be the gas and the brake while driving, so here they shift, and which one does what is the player's to say.
 */
struct FGlpWheelSetup
{
	static constexpr int32 LeastGain = 50, MostGain = 200, MostDeadZone = 20;
	int32 Gain = 100;       // %: how much of the lock the wheel's whole turn gives; at 200 half the turn gives all of it
	int32 DeadZone = 2;     // % of the turn either side of the middle that is straight ahead: a degree of the module's
	float Centre = 0.f;     // what the axis reads with the wheel let go
	FKey Buttons[static_cast<int32>(EGlpShift::Count)] = { EKeys::Gamepad_DPad_Right, EKeys::Gamepad_DPad_Left, EKeys::Gamepad_DPad_Up, EKeys::Gamepad_DPad_Down };

	/** The steering, -1 to 1, at a raw reading of the axis (the core's glp_axis_value). */
	float Read(float Raw) const;
	const FKey& Button(EGlpShift Does) const { return Buttons[static_cast<int32>(Does)]; }
	/** Gives a button its work; one that had other work changes places with it. False for a button that has fixed work (A, B, X, Y, the two in the middle). */
	bool Assign(EGlpShift Does, const FKey& Key);
	bool Uses(const FKey& Key) const;
	/** The buttons that can be given work. */
	static TConstArrayView<FKey> Free();
	/** The settings' lines (settings.ini). */
	FString Lines() const;
	bool ReadLine(const FString& Key, const FString& Value);
};

/**
 * The keyboard and the gamepad, read the game's way (InputSetup and KeyboardDriver): held keys become control
 * positions that ramp like hands and feet do, the pad's stick and triggers are positions already, gear keys and
 * toggles act on the press. The pad's layout is the Godot version's: left stick steers, the triggers are the
 * pedals, the shoulders shift, A starts, B skips, X is the clutch, Y the camera, the d-pad stands in for all.
 *
 * Automated runs can play keys from the command line: -GlpKeys=1:Enter,3-9:Up,4.5:E presses Enter at 1 s, holds
 * Up from 3 to 9 s and taps E at 4.5 s, in seconds since the level started (key names as FKey knows them; "+" may
 * stand for ",", which cmd would split the argument at). The Esc menu's mouse can be played too:
 * -GlpMouse=6:800,420+7:800,420:click puts it at that point of the HUD's 1600 x 900 canvas at 6 s and clicks there at 7.
 * For the showroom (0.79) an entry may end in :down or :up instead (the button pressed there and held, let go there)
 * and in :wheel<steps> (the wheel turned, positive towards the screen): 4:700,400:down+5:900,400:up drags the mouse
 * 200 px to the right over that second, moving evenly between the two entries as a hand does.
 *
 * A pad's axes can be played too (0.99): -GlpAxes=3-9:RT=1+4-6:LX=0~0.5+6-9:LX=0.5 holds the right trigger from 3 to 9 s, turns the stick or the little wheel
 * from the middle to half way right over two seconds and keeps it there (LX, LY, RX, RY from -1 to 1, LT, RT from 0 to 1). They go through the engine as a real
 * pad's do, its dead zone included. -GlpPadDriver has the attract mode's driver at the wheel and the triggers in the same way (the starter is still to be pressed). -GlpUnplug=<from>-<to> has the pad pulled out for that time, and -GlpAxisLog writes what the axes read four times a second.
 */
class FGlpInput
{
public:
	FGlpInput();

	/** Reads the frame's keys; call once per tick before the queries. */
	void Update(APlayerController* Player, float Time);

	bool Down(const FKey& Key) const;
	bool Pressed(const FKey& Key) const;

	/** The key's press has been taken: it counts as nothing else on this frame. */
	void Take(const FKey& Key) { WasHeld.Add(Key); }

	/** That the engine keeps its hands off the game's keys (-GlpSelfTest; Config/DefaultInput.ini). Returns how many checks were made. */
	static int32 SelfTest(TArray<FString>& Failures);

	/** Driver inputs for this frame (KeyboardDriver.Sample). The gear and the gearbox are what the little wheel's buttons go by: an automatic takes no shifts, only reverse and forward. */
	glp_inputs Drive(float DeltaSeconds, float SpeedMps, int32 Gear = 1, bool bAutomatic = false);

	bool Down(EGlpNav Way) const;
	bool Pressed(EGlpNav Way) const;

	EGlpController Controller = EGlpController::Pad;
	FGlpWheelSetup Wheel;
	/** The devices of a real set, what each of them does, and the walk that finds it out. They are looked for from the moment the set is chosen (Controller), not before. */
	FGlpDevices Devices;
	FGlpRig Rig;
	FGlpAssignment Assignment;
	/** How far the car's front wheels turn (rad, glp_car_spec.whole_lock): a real wheel's steering is a share of it. */
	float WholeLock = 0.56f;
	/** The player's hands are on a real set: its buttons are named by their numbers. */
	bool OnRig() const { return Controller == EGlpController::WheelSet && bOnPad && !bPadPlays; }

	/** The first button on this frame that can be given work, or an invalid key. */
	FKey PressedFree() const;
	/** Hands the engine a driver's steering and pedals as a pad's readings (-GlpPadDriver); they are read on the next frame. */
	void PlayDriver(APlayerController* Player, const glp_inputs& Wish);
	/** Any button of the pad went down on this frame. */
	bool PressedAnyOnPad() const;
	/** The pad's buttons that are down, for the CONTROLS page (a stick's directions are not buttons). */
	TArray<FKey> HeldOnPad() const;

	/** Watches the pads come and go; once, when the game begins. */
	void Attach();
	void Detach();
	/** A pad the game listens to is plugged in. */
	bool HasPad() const { return bHasPad; }
	/** More than one is: the engine hands the game the first, and the others are not heard. */
	bool HasSparePad() const { return bSparePad; }
	/** The player's hands are on the pad: what is printed names its buttons and not the keyboard's keys. */
	bool OnPad() const { return bOnPad; }
	/** The pad the player drove with has gone and is not back. */
	bool LostPad() const { return bLostPad && !bHasPad; }
	/**
	 * While there is none, has the engine look for a pad every so often: by itself it looks a single time when Windows reports a change, which can be before the pad's driver answers. To be called on
	 * every frame; bMay: this frame has the time for it (an empty socket is slow to answer: not under way).
	 */
	void LookForPads(double Now, bool bMay);

	/** What the axes read on this frame, for the CONTROLS page: the wheel or stick as the device gives it, what the game makes of it, and the pedals. */
	float RawSteer() const { return Controller == EGlpController::WheelSet ? Rig.Position(EGlpPedal::Steer) : RawX; }
	float SteerNow() const { return Controller == EGlpController::WheelSet ? Rig.SteerShare(WholeLock) : Controller == EGlpController::MiniWheel ? Wheel.Read(RawX) : PadCurve(StickX); }
	float Gas() const { return RightTrigger; }
	float BrakePedal() const { return LeftTrigger; }

	void Reset();

	/** The command line plays keys (-GlpKeys). */
	bool HasScript() const { return !Script.IsEmpty(); }

	/**
	 * Whether the last Drive took each pedal from a key (all or nothing, which the simulation's core eases at the limit
	 * of grip: glp_feather_inputs) and not from a pad's trigger (a position the player holds).
	 */
	bool ThrottleFromKey() const { return bThrottleKey; }
	bool BrakeFromKey() const { return bBrakeKey; }

	/**
	 * A scripted run's mouse (-GlpMouse): where it stands on the HUD's canvas and whether it clicks on this frame. False
	 * when the run has none, or none yet: the real mouse then counts.
	 */
	bool ScriptedMouse(FVector2f& Point, bool& bClick) const;
	/** The scripted mouse's button is held (between a :down and its :up). */
	bool ScriptedMouseHeld() const { return bMouseHeld; }
	/** The scripted mouse's wheel steps on this frame (positive towards the screen). */
	int32 ScriptedWheel() const { return MouseWheel; }

private:
	struct FScripted
	{
		FKey Key;
		float From = 0.f;
		float To = 0.f;
		bool bSeen = false;
	};
	TArray<FScripted> Script;
	struct FScriptedAxis
	{
		FKey Axis;
		float From = 0.f, To = 0.f;
		float First = 0.f, Last = 0.f;   // its values at the span's two ends
	};
	TArray<FScriptedAxis> Axes;
	bool bDriven = false;           // a driver plays the axes (PlayDriver)
	TSet<FKey> AxesHeld;            // those the script moved on the last frame: let go once their spans are over
	FVector2f Unplugged = FVector2f(-1.f, -1.f);
	void PlayAxes(APlayerController* Player, float Time);
	void CountPads();
	/** The stick's curve past the engine's dead zone, -1 to 1 (KeyboardDriver). */
	static float PadCurve(float Stick);
	static TConstArrayView<FKey> KeysOf(EGlpNav Way);
	bool Counts(const FKey& Key) const;
	FDelegateHandle PadsChanged;
	int32 PadsPlugged = 0;
	bool bHasPad = false, bSparePad = false, bOnPad = false, bLostPad = false, bAsked = false;
	double LookedAt = 0.0;
	float LoggedAt = -1.f;
	float RawX = 0.f;           // the left stick's sideways axis as the device gives it, before the engine's dead zone
	bool bWheelSteers = false;  // the last frame's steering came from the little wheel, or from a real one
	bool bPadPlays = false;     // a pad was touched last, though a real set is chosen
	static constexpr int32 Unknown = MIN_int32;
	int32 LeverAt = Unknown;    // where the set's lever stood on the last frame
	int32 LeverWants = Unknown; // the gear it was moved into and the car has not taken yet
	struct FMouse
	{
		float At = 0.f;
		FVector2f Point = FVector2f::ZeroVector;
		bool bClick = false;
		int32 Button = 0;          // 1 the button goes down here and is held, -1 it is let go, 0 as it was
		int32 Wheel = 0;
	};
	TArray<FMouse> Mouse;
	int32 MouseNow = INDEX_NONE;   // the last entry whose time has come
	bool bMouseClick = false;      // it clicks (or its button goes down) on this frame
	bool bMouseHeld = false;       // its button is held
	int32 MouseWheel = 0;          // its wheel's steps on this frame
	FVector2f MousePoint = FVector2f::ZeroVector;   // where it is on this frame: on its way to the next entry while held
	TSet<FKey> Held;
	TSet<FKey> WasHeld;
	float Steer = 0.f;
	float Throttle = 0.f;
	float Brake = 0.f;
	float Clutch = 0.f;
	float StickX = 0.f;         // the pad's left stick, -1 to 1
	float RightTrigger = 0.f;   // 0 to 1
	float LeftTrigger = 0.f;
	bool bThrottleKey = true;
	bool bBrakeKey = true;
};
