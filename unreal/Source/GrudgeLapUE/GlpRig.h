#pragma once

#include "CoreMinimal.h"
#include "GlpDevices.h"
#include "grudgelap_physics.h"

/** The controls of a real set that have a travel. */
enum class EGlpPedal : uint8 { Steer, Gas, Brake, Clutch, Count };

/** The work a button of a real set can have. A lever's gears are buttons too: each is down for as long as the lever stands in it. */
enum class EGlpWork : uint8 { ShiftUp, ShiftDown, First, Second, Third, Fourth, Fifth, Sixth, Seventh, Reverse, Take, Back, Camera, Menu, Count };

/** What one device does in the set (0.100). Kept per device, so that a wheel keeps its settings while another stands on the desk, and pedals theirs whichever wheel is beside them. */
struct FGlpDeviceWork
{
	static constexpr int32 LeastTurn = 180, MostTurn = 1440, LeastRatio = 6, MostRatio = 24, MostDeadZone = 10;
	struct FAxis
	{
		int32 Index = INDEX_NONE;
		glp_axis How{};
	};
	FString Name;
	FAxis Axes[static_cast<int32>(EGlpPedal::Count)];
	int32 Buttons[static_cast<int32>(EGlpWork::Count)];
	// The steering's, which count on the device that steers:
	int32 Turn = 900;       // degrees from stop to stop, as the wheel's own driver has it: the game cannot ask a wheel for that
	int32 Ratio = 12;       // degrees of the wheel for one of the car's front wheels, as the wheel on the screen turns (GlpCarView's SteeringRatio)
	int32 DeadZone = 0;     // % of the turn either side of the middle

	FGlpDeviceWork();
	bool Steers() const { return Axes[0].Index != INDEX_NONE; }
};

/**
 * A real steering wheel's set: which device's axis steers, which are the pedals, which button does what, and what they say on this frame. No maker is known here. Everything
 * was found out by the assignment screen (FGlpAssignment), and the sums are the simulation core's (ControlAxis).
 */
class FGlpRig
{
public:
	/** Takes the frame's readings. */
	void Update(const TArray<FGlpDevice>& Devices);

	/** Something that steers has been assigned and is plugged in. */
	bool HasWheel() const { return bWheel; }
	bool IsAssigned() const;
	bool Has(EGlpPedal Pedal) const { return bHas[static_cast<int32>(Pedal)]; }
	/** Where a control stands: the wheel's turn as a share of the half its driver gives it, -1 to 1, a pedal 0 to 1. */
	float Position(EGlpPedal Pedal) const { return Positions[static_cast<int32>(Pedal)]; }
	bool Down(EGlpWork Work) const { return (Held >> static_cast<int32>(Work) & 1) != 0; }
	bool Pressed(EGlpWork Work) const { return ((Held & ~WasHeld) >> static_cast<int32>(Work) & 1) != 0; }
	/** The first device's cross: degrees clockwise from up, -1 let go. */
	int32 Hat() const { return Cross; }
	/** A lever is there, and the gear it stands in: 1 to 7, -1 reverse, 0 none. */
	bool HasLever() const { return bLever; }
	int32 LeverGear() const;
	/** Any of the set was moved or pressed on this frame. */
	bool Touched() const { return bTouched; }

	/** The steering as a share of the car's whole lock (rad), at every speed the same: the wheel's degrees over the ratio. */
	float SteerShare(float WholeLock) const;

	/** The settings of the device that steers; those of a device that is not there when none does. */
	FGlpDeviceWork& Steering();
	const FGlpDeviceWork& Steering() const { return const_cast<FGlpRig*>(this)->Steering(); }
	/** The number of the button that has a work, counted from 1 as the makers' own programs do; 0 when none has it. */
	int32 ButtonOf(EGlpWork Work) const { return Numbers[static_cast<int32>(Work)]; }

	/** Every device that has work, there or not, by its id. */
	TMap<FString, FGlpDeviceWork> Known;

	/** The settings' lines: rig.<device>.<what>=<how>. */
	FString Lines() const;
	bool ReadLine(const FString& Key, const FString& Value);

	static int32 SelfTest(TArray<FString>& Failures);

private:
	bool bWheel = false, bLever = false, bTouched = false;
	bool bHas[static_cast<int32>(EGlpPedal::Count)] = {};
	float Positions[static_cast<int32>(EGlpPedal::Count)] = {};
	float Before[static_cast<int32>(EGlpPedal::Count)] = {};
	int32 Numbers[static_cast<int32>(EGlpWork::Count)] = {};
	uint32 Held = 0, WasHeld = 0;
	int32 Cross = -1;
	FString SteeringId;
	FGlpDeviceWork Nobody;
};

/**
 * The assignment screen's walk through a set (0.100): one question at a time, "turn the wheel to the left", "press the gas and let it go", answered by doing it. What the
 * readings mean is found out by the simulation core (glp_finder): pedals that run backwards, that read full until they are touched, or that share one axis.
 */
class FGlpAssignment
{
public:
	~FGlpAssignment() { Drop(); }

	void Begin(const FGlpRig& Rig);
	/** Ends it; what was found is thrown away unless it was finished. */
	void Drop();
	bool IsOn() const { return Step != INDEX_NONE; }

	/** The frame's readings. True on the frame on which a question was answered. */
	bool Update(const TArray<FGlpDevice>& Devices, float DeltaSeconds);
	/** There is no such control: on to the next question. */
	void Skip();
	void StepBack();
	/** The last question has been answered: hand it over and end. True when it was. A device that was not plugged in meanwhile keeps the work it had. */
	bool Finish(FGlpRig& Rig);

	int32 Number() const { return Step + 1; }
	static int32 Count();
	/** What to do now, and what may be done instead. */
	const TCHAR* Question() const;
	const TCHAR* Hint() const;
	bool IsDone() const { return Step >= Count(); }
	/** What has been found, for the page to list. */
	const TArray<FString>& Found() const { return Says; }

	static int32 SelfTest(TArray<FString>& Failures);

private:
	void Ask(int32 NewStep);
	void Answer(FString Text);
	int32 Step = INDEX_NONE;
	glp_finder Finder = 0;
	bool bFresh = false;                    // the question was put on this frame: what is down now was down before it
	TMap<FString, FGlpDeviceWork> Draft;
	TArray<TMap<FString, FGlpDeviceWork>> Past;   // the draft as it was before each question, for the way back
	TArray<FString> Order;                        // the devices behind the finder's axes, eight to each
	TMap<FString, TArray<uint32>> Down;
	TSet<FString> Met;                            // the devices that were there while the questions stood
	TArray<FString> Says;
};
