#pragma once

#include "CoreMinimal.h"
#include "Async/Future.h"
#include "GlpSoundTools.h"
#include "grudgelap_physics.h"

class FGlpLibrary;
struct FGlpCrashHeard;

/** A stroke of lightning: the sky has its flash from it, the ear its thunder Distance / 343 seconds later. */
struct FGlpStrike
{
	double Time = 0.0;      // s on the storm's clock, when it falls
	float Distance = 0.f;   // m from the listener
	float Azimuth = 0.f;    // rad in the simulation's ground plane, from +z towards +x: it stands in the level's direction (sin, -cos, 0)
	float Strength = 0.f;   // 0.25 for one eight kilometres off to 1.6 for one close by
};

/** What the sound needs of a frame besides the simulation's state; vectors in the simulation's coordinates (m; x right, y up, z forward). */
struct FGlpSoundScene
{
	const FGlpLibrary* Library = nullptr;
	glp_session Session = 0;
	glp_car_spec Car = {};
	const TArray<int32>* TrafficModels = nullptr;   // each drone's catalogue car, or after the last of them the tipper truck and the school bus
	FVector3f Eye = FVector3f::ZeroVector;          // the listener: the picture's camera
	FVector3f EyeRight = FVector3f(1.f, 0.f, 0.f);
	FVector3f EyeAhead = FVector3f(0.f, 0.f, 1.f);
	float Hours[4] = { 1.f, 0.f, 0.f, 0.f };   // by EGlpHour (day, sunrise, night, dusk), how much of each it is (FGlpMoment::Share)
	bool bInside = false;    // heard from the driver's seat, through the glass
	bool bWipers = false;    // the blades are seen going
	float WiperPhase = 0.f;  // s into the sweep's period
	bool bRain = false;
	const FGlpCrashHeard* Wreck = nullptr;   // what of a crash, a graze or a hurt radiator is to be heard in this frame (GlpCrashSound)
};

/**
 * The world's own sound, placed about the listener (the Godot version's WorldAudio and Thunderstorm): the prairie by
 * day and by night, the rain on the road and the roof, the wipers, the other cars, the train, the cows and the storm.
 *
 * The game thread works out where everything is and how it is heard from there: its level by distance, a pan of equal
 * power about the listener's own axes, the treble the air and the listener's head take, the Doppler shift. The audio
 * thread glides from one frame's figures to the next's and mixes. The recordings load on a background task and join
 * the mix when they are there; until then the world is silent.
 */
class FGlpWorldSound
{
public:
	/** How a source reaches the ears: a gain and a low-pass corner (Hz) for each, and the speed its recording plays at. */
	struct FHeard
	{
		float Left = 0.f, Right = 0.f;
		float LowLeft = 18000.f, LowRight = 18000.f;
		float Pitch = 1.f;
	};

	struct FEar
	{
		FVector3f At = FVector3f::ZeroVector, Right = FVector3f(1.f, 0.f, 0.f), Ahead = FVector3f(0.f, 0.f, 1.f), Velocity = FVector3f::ZeroVector;
	};

	static constexpr int32 Drones = 16, Coaches = 8, Herd = 4, Claps = 3, Cars = 14, Heavies = 2;

	/** Everything that sounds from a place, one voice each. */
	enum ESource
	{
		DroneEngine = 0,
		DroneTyres = DroneEngine + Drones,
		DroneSpray = DroneTyres + Drones,
		HeavyIdle = DroneSpray + Drones,   // the truck's engine and the bus's, standing
		CoachRoll = HeavyIdle + Heavies,
		Locomotive = CoachRoll + Coaches,
		Horn,
		Cow,
		Thunder = Cow + Herd,
		HeavyAir = Thunder + Claps,        // what their brakes let go
		Sources = HeavyAir + Heavies
	};

	/** A recording to start in a voice, from its beginning. */
	struct FStart
	{
		int32 Source = INDEX_NONE;
		int32 Take = 0;      // which of the source's recordings
	};

	struct FFrame
	{
		FHeard Heard[Sources];
		int32 DroneCar[Drones] = {};
		FStart Starts[8];
		int32 StartCount = 0;
		float Prairie = 0.f, MoreBirds = 0.f, Frogs = 0.f, Rain = 0.f, Roof = 0.f;
		float Heading = 0.f;        // rad, the listener's from +z towards +x: the prairie stays where it is as they turn
		float WiperStart = -1.f;    // a sweep began this many seconds ago
		float WiperLevel = 0.f;
		bool bInside = false;
		bool bSteam = true;
		// For the wheels on the rail joints, which the audio thread times itself: a frame's step is a tenth of the time between two axles.
		FEar Ear;
		FVector3f TrainAt = FVector3f::ZeroVector, TrainWay = FVector3f(0.f, 0.f, 1.f);
		float TrainAlong = 0.f, TrainSpeed = 0.f, TrainLevel = 0.f;
		int32 TrainCoaches = 0;
	};

	FGlpWorldSound();
	~FGlpWorldSound();

	/** Game thread: starts loading the recordings, once. */
	void Load(const FString& Directory);

	/** Game thread: a new session, whose herd, crossing and traffic are read afresh. */
	void Begin(const FGlpSoundScene& Scene);

	/** Whether the plain level's steam engine runs, or the photographed country's diesel. */
	void SetSteam(bool bSteam) { bSteamEngine = bSteam; }

	/** Game thread: a frame. bCovered: a deck keeps the rain off the roof. Returns false while there is nothing to hear yet. */
	bool Update(const glp_state& State, const FGlpSoundScene& Scene, bool bCovered, float DeltaSeconds, FFrame& Out);

	/** The recordings, for the audio thread to take before its first frame: nothing until they have loaded. */
	struct FBank;
	using FBankPtr = TSharedPtr<const FBank, ESPMode::ThreadSafe>;
	const FBankPtr& Recordings() const { return Bank; }

	/** Audio thread. */
	void Take(const FBankPtr& Set);
	void Apply(const FFrame& Frame);

	/** Audio thread: adds the world to a stereo block. */
	void Render(float* Out, int32 Frames);

	/**
	 * The storm's next stroke, for the flash that belongs to the thunder (game thread, any time after the frame's Update).
	 * Seconds counts down to it and on below nought while it flashes, for FlashSeconds; then the next one is told. False
	 * while there is no storm: without rain, and in the instant replay. It does not wait for the recordings to load, nor
	 * does it need a sound device.
	 */
	bool NextStroke(FGlpStrike& Stroke, float& Seconds) const;
	static constexpr float FlashSeconds = 1.f;

	/** One line of figures for the automated checks: the nearest other car and the locomotive, as FGlpWorldSound::TraceHead names them. */
	FString Trace(const FFrame& Frame) const;
	static const TCHAR* TraceHead();

	/** Read-only once loaded, and shared by both threads. */
	struct FBank
	{
		GlpSound::FTake Prairie, Night, RainOutside, RainRoof, Wipers, Tread, Spray, Steam, Whistle, Diesel, Roll;
		GlpSound::FTake Horns[4], Clacks[6], Moos[5], Claps[3];
		GlpSound::FTake Engines[Cars + Heavies];   // each catalogue car's own at the traffic's pace, the truck's and the bus's at theirs
		GlpSound::FTake Idles[Heavies], Airs[Heavies];
		// A crash's (GlpCrashSound): the petrol going off, the fire's roar and its crackle, steel over a road and over earth, glass, what lands, steam.
		GlpSound::FTake Blazes[2], Roar, Crackle, Steel, Earth, Hiss, Panes[3], Screen, Parts[5], Crumbs[8];
		// What gives way beside the road: a bay of rails, one of wire, a marker post, a letter box, a sawhorse's planks, a gate.
		GlpSound::FTake Woods[4], Wires[3], Posts[3], Boxes[2], Planks[3], Gates[2];
	};

private:
	friend class FGlpCrashSound;      // which places and plays its own the same way
	static FBankPtr LoadBank(const FString& Directory);

	struct FVoice
	{
		const GlpSound::FTake* Take = nullptr;
		bool bLoop = false;
		double Position = 0.0;
		FHeard Now;
		float HeldLeft = 0.f, HeldRight = 0.f;
	};

	/** One wheel on one joint: placed once, it is over before the train has moved a metre. */
	struct FClack
	{
		const GlpSound::FTake* Take = nullptr;
		double Position = 0.0;
		float Step = 1.f, Left = 0.f, Right = 0.f, LowLeft = 1.f, LowRight = 1.f, HeldLeft = 0.f, HeldRight = 0.f;
		int32 Wait = 0;   // samples of the block before it begins
	};

	static FHeard Place(const FEar& Ear, const FVector3f& At, const FVector3f& Velocity, float Unit, float Most, float Reach, float Gain);
	void PlaceTraffic(const glp_state& State, const FGlpSoundScene& Scene, const FEar& Ear, float Wetness, float DeltaSeconds, FFrame& Out);
	void PlaceHeavy(int32 Drone, int32 Kind, bool bNearest, const FVector3f& At, const FVector3f& Way, float Pace, const FEar& Ear, float Wetness, float DeltaSeconds, FFrame& Out);
	void PlaceTrain(const FGlpSoundScene& Scene, const FEar& Ear, float DeltaSeconds, FFrame& Out);
	void PlaceCows(const glp_state& State, const FGlpSoundScene& Scene, const FEar& Ear, FFrame& Out);
	void Brew(bool bRain, float DeltaSeconds);
	void Thunders(const FEar& Ear, FFrame& Out);
	static void Start(FFrame& Out, int32 Source, int32 Take);

	static void Play(FVoice& Voice, const FHeard& To, float* Out, int32 Frames);
	void PlayBed(const GlpSound::FTake& Take, double& Position, float From, float To, float HeadingFrom, float HeadingTo, GlpSound::FBiquad* High, float* Out, int32 Frames);
	void PlayStereo(const GlpSound::FTake& Take, double& Position, float From, float To, float* Out, int32 Frames);
	void PlayClacks(float* Out, int32 Frames);

	// Game thread.
	TFuture<FBankPtr> Loading;
	FBankPtr Bank;
	bool bAsked = false;
	FRandomStream Random{ 11 };
	bool bEarKnown = false;
	FVector3f EarAt = FVector3f::ZeroVector, EarVelocity = FVector3f::ZeroVector;
	float Wet = 0.f, DroneShare = 0.f, RoofNow = 0.f, ReplayShare = 1.f;
	float DroneTune[Drones] = {};
	/**
	 * Which of the road's cars each of the traffic's voices is for (0.102): a full road has more cars than there are voices. One that comes within hearing takes a free one and keeps
	 * it until it is out of hearing again.
	 */
	int32 VoiceOf[Drones];
	TArray<glp_body> Road;
	/** The trucks and the bus are driven through their gears, each by its voice. */
	struct FHaul
	{
		int32 Drone = INDEX_NONE;
		int32 Gear = 0;
		float Turns = 0.f;     // of the governor's
		float Pull = 0.5f;     // 0 rolling with the foot off, 0.5 keeping its pace, 1 pulling
		float Pace = 0.f;      // m/s, the last frame's
		float Gains = 0.f;     // m/s^2
		float Stood = 0.f;     // s
		bool bParked = false;  // its brake is set
		float Air = 1.f;       // how much of it the brakes last let go
	};
	FHaul Hauls[Drones];
	bool bSteamEngine = true;
	bool bCrossingKnown = false;
	FVector3f Crossing = FVector3f::ZeroVector;
	bool bTrainRan = false;
	float TrainShare = 0.f, TrainStill = 1.f;   // how much of it is heard; s since it last moved
	FVector3f TrainSeen = FVector3f::ZeroVector;
	TArray<glp_body> Train;
	int32 Blasts = 0;             // the horn's or the whistle's of this approach already blown
	struct FMooing { int32 Cow = INDEX_NONE; float Gain = 1.f, Pitch = 1.f; };
	FMooing Mooing[Herd];
	int32 NextMooing = 0, LastMoo = INDEX_NONE;
	TArray<glp_body> Cows;
	float LastWiperPhase = -1.f;
	double Clock = 0.0;
	bool bStorm = false;
	FGlpStrike Coming;            // drawn as soon as the last one has flashed
	bool bFallen = false;         // it has struck and is flashing
	int32 Strikes = 0;
	TArray<FGlpStrike> Unheard;   // whose thunder is still on its way
	struct FClap { float Azimuth = 0.f, Gain = 0.f, Pitch = 1.f; };
	FClap Clapping[Claps];
	int32 NextClap = 0;
	struct FTraced { float Distance = 9999.f, Side = 0.f, Left = 0.f, Right = 0.f, Pitch = 1.f; int32 Model = INDEX_NONE; float Turns = 0.f; };
	FTraced TracedDrone, TracedTrain;

	// Audio thread.
	FBankPtr Playing;
	FFrame Current;
	FVoice Voices[Sources];
	FClack Clacks[24];
	double TrainAlong = 0.0;
	GlpSound::FNoise Dice{ 0x51ED270Bu };
	double PrairieAt = 0.0, BirdsAt = 0.0, NightAt = 0.0, RainAt = 0.0, RoofAt = 0.0;
	float PrairieNow = 0.f, BirdsNow = 0.f, FrogsNow = 0.f, RainNow = 0.f, RoofLevel = 0.f, HeadingNow = 0.f;
	GlpSound::FBiquad BirdsHigh[4];
	bool bBirdsSet = false;
	struct FSweep { double Position = -1.0; double End = 0.0; float Fade = 0.f; };
	FSweep Sweeps[2];
	int32 SweepNext = 0, SweepCount = 0;
	float WiperNow = 0.f;
	float Glass = 0.f;
	GlpSound::FBiquad GlassLow[2];
	TArray<float> World;
};
