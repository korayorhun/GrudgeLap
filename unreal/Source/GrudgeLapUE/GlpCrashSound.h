#pragma once

#include "CoreMinimal.h"
#include "GlpSoundTools.h"
#include "GlpWorldSound.h"

/**
 * What of a crash, a graze or a hurt radiator can be heard, as the picture shows it: one frame's, told by FGlpCrash (TakeSound), which knows what burns, drags and flies in the drive, in the wreck's
 * two seconds and in the replay alike. Places in the simulation's coordinates (m; x right, y up, z forward).
 */
struct FGlpCrashHeard
{
	/** What sounds once. */
	enum EOnce : uint8
	{
		Blaze,     // the petrol goes off
		Pane,      // a window falls out of its frame in crumbs
		Screen,    // the windscreen cracks and stays
		Slam,      // the body comes down on the ground
		Part,      // a bumper, a lid, a mirror lands
		Crumb,     // a piece of glass lands
		Wood,      // a fence's bay of rails bursts (FGlpRoadside, as all of these)
		Wire,      // posts snap off and the wire between them whips free
		Post,      // a marker post is slapped flat
		Box,       // a letter box goes off its post
		Planks,    // a sawhorse flies apart
		Gate,      // a gate is thrown off its hinges
	};
	struct FOnce
	{
		EOnce What = Crumb;
		float Hard = 1.f;      // 0..1
		FVector3f At = FVector3f::ZeroVector;
	};
	static constexpr int32 Most = 16;
	FOnce Once[Most];
	int32 Count = 0;

	float Pace = 1.f;          // the picture's time against the clock's: below 1 in the replay's slow second
	float Seen = 1.f;          // 0 while the picture is black at a cut
	bool bCut = false;         // the picture has just jumped: into the replay, out of it, to the title. Nothing of the wreck rings on
	float Burns = -1.f;        // s of the picture's time since the petrol went off; below 0 nothing burns
	float Fire = 0.f;          // how much of the engine's fire there is, 0..1
	float Drag = 0.f;          // how much of the car lies or hangs on the ground by its metal, 0..1
	float Speed = 0.f;         // m/s, its own over that ground
	float Soil = 0.f;          // 0 a road, 1 the plain
	float Graze = 0.f;         // metal along a rail or another car's flank in this frame, 0..1
	float Rub = 0.f;           // m/s along it
	float Steam = 0.f;         // 0..1
	FVector3f FireAt = FVector3f::ZeroVector, DragAt = FVector3f::ZeroVector, GrazeAt = FVector3f::ZeroVector, SteamAt = FVector3f::ZeroVector, Velocity = FVector3f::ZeroVector;

	/** One more; glass that lands makes room for everything else. */
	void Add(EOnce What, const FVector3f& At, float Hard);
};

/**
 * The sound of what FGlpCrashHeard tells, placed about the listener as the world's own is (FGlpWorldSound): the petrol's ball and the fire after it, metal over asphalt and earth, glass, what lands,
 * steam. The recordings are the world's bank's (crash/ of the repository's recordings, tools/make-crash-sounds.py).
 *
 * From the seat what burns and hisses is heard through the bulkhead and the windscreen, dull; what scrapes comes up through the shell; the glass breaks beside the ear. The replay's slow second is
 * slow for the ear too: everything in it plays lower and longer, though not by all of the picture's three times, which would leave nothing above a rumble.
 */
class FGlpCrashSound
{
public:
	enum ELoop { Roar, Crackle, Steel, Rail, Earth, Steam, Loops };
	static constexpr int32 Voices = 20;

	/** A recording to start. */
	struct FShot
	{
		const GlpSound::FTake* Take = nullptr;
		FGlpWorldSound::FHeard Heard;
		float Wait = 0.f;         // s until it begins: what comes in one frame does not all start in it, nor everything on a frame's beat
		bool bSmall = false;      // glass that lands: it never takes a voice from anything else
	};

	struct FFrame
	{
		FGlpWorldSound::FHeard Heard[Loops];
		FShot Shots[FGlpCrashHeard::Most];
		int32 Count = 0;
		float Tone = 1.f;         // of every recording's speed
		float Level = 1.f;        // of all of it: nought while the picture is black
		bool bCut = false;        // what still rings ends here
		float Thump = 0.f;        // the weight under a body that comes down (GlpAudio's bump)
	};

	/** Game thread: a frame. Returns false while there is nothing to play. */
	bool Update(const FGlpSoundScene& Scene, const FGlpWorldSound::FBankPtr& Bank, float DeltaSeconds, FFrame& Out);

	/** Audio thread. */
	void Take(const FGlpWorldSound::FBankPtr& Set);
	void Apply(const FFrame& Frame);
	void Render(float* Out, int32 Frames);

	/** For the automated checks: a line of figures and what they are called. */
	FString Trace() const;
	static const TCHAR* TraceHead();

private:
	const GlpSound::FTake* Pick(const GlpSound::FTake* Takes, int32 Count, int32& Last);

	// Game thread.
	FRandomStream Random{ 23 };
	float RoarNow = 0.f, CrackleNow = 0.f, SteelNow = 0.f, RailNow = 0.f, EarthNow = 0.f, SteamNow = 0.f, ToneNow = 1.f, SoilNow = 0.f, RubNow = 0.f;
	FVector3f RailAt = FVector3f::ZeroVector;
	float SinceCrumb = 1.f;
	int32 LastBlaze = INDEX_NONE, LastPane = INDEX_NONE, LastCrumb = INDEX_NONE, LastPart = INDEX_NONE;
	int32 LastWood = INDEX_NONE, LastWire = INDEX_NONE, LastPost = INDEX_NONE, LastBox = INDEX_NONE, LastPlanks = INDEX_NONE, LastGate = INDEX_NONE;
	bool bAwake = false;
	FGlpCrashHeard Told;
	int32 Started = 0;            // of what sounds once, since the game began
	FString Began;                // the same, this frame's, a letter each: what the trace says of them

	// Audio thread.
	struct FRinging
	{
		FGlpWorldSound::FVoice Voice;
		FGlpWorldSound::FHeard To;
		int32 Wait = 0;           // samples of the mix until it begins
		bool bSmall = false;
	};
	FGlpWorldSound::FBankPtr Playing;
	FFrame Current;
	FGlpWorldSound::FVoice Running[Loops];
	FRinging Ringing[Voices];
	GlpSound::FNoise Dice{ 0x7A3D91C5u };
};
