#include "GlpWorldSound.h"

#include "Async/Async.h"
#include "GlpLibrary.h"
#include "Misc/Paths.h"

using namespace GlpSound;

DEFINE_LOG_CATEGORY_STATIC(LogGlpWorldSound, Log, All);

namespace
{
	// The world's level over all (the Godot version's World bus), and what the closed windows leave of it: 7 dB less
	// and little above 1.5 kHz, but for what comes in by the gap at the top of the driver's window, without which no lark
	// and no cricket reaches the seat. The rain on the roof and the wipers are heard in the car and do not pass the glass.
	constexpr float WorldLevel = 0.9f;
	constexpr float GlassLevel = 0.447f;
	constexpr float GapShare = 0.35f;
	constexpr float OpenCorner = 18000.f, GlassCorner = 1500.f;
	constexpr float RoofGain = 0.715f;    // 0.9 at -2 dB
	constexpr float WiperGain = 0.358f;   // 0.9 at -8 dB

	// How loud each kind of thing is: the distance at which its recording plays at its own level.
	constexpr float DroneUnit = 6.f, DroneReach = 260.f;
	constexpr float DroneEngineGain = 0.7f, DroneTyreGain = 0.8f, DroneSprayGain = 1.25f;
	constexpr float DronePace = 22.f;     // m/s, the traffic's usual: its engines' loops are made there

	/**
	 * The heavy vehicles after the catalogue's cars, by the simulation's TrafficBody: a loaded tipper truck and a school
	 * bus. A truck of the 1980s passes some 8 dB louder than a car; here it is about 5, so that the player's own engine
	 * is not drowned by it.
	 */
	struct FHeavy
	{
		float Engine, Axle;      // m ahead of its middle to the engine, behind it to the axle with the twin tyres
		float Tops[5];           // m/s at the governor in each gear
		float Cruise;            // m/s, at which its engine's loop was made, in the top gear
		float Idle;              // the idle's share of the governor's revs
		float Loud, Tread;       // the engine's and the tyres' gains
	};
	constexpr FHeavy HeavyKinds[FGlpWorldSound::Heavies] = {
		{ 2.4f, 2.06f, { 3.3f, 5.8f, 9.4f, 14.6f, 23.f }, 19.75f, 0.355f, 0.85f, 0.9f },   // 1,450 rpm at its pace, 600 idling
		{ 4.4f, 1.86f, { 5.6f, 10.4f, 16.f, 24.f, 24.f }, 20.25f, 0.26f, 0.75f, 1.f },     // 1,770 and 560, an automatic of four gears
	};
	constexpr float HeavyUnit = 9.f, HeavyMost = 2.f, HeavyReach = 420.f, IdleGain = 0.8f, AirGain = 0.9f;
	constexpr float SteamUnit = 24.f, DieselUnit = 42.f, RollUnit = 18.f, HornUnit = 90.f, ClackUnit = 18.f;
	constexpr float ClackGain = 0.35f;
	constexpr float CowUnit = 10.f, CowReach = 320.f;

	// The train's rails: 39 ft (11.9 m) long, the joints of one rail half way between the other's.
	constexpr double JointStep = 5.945;
	constexpr float CoachStep = 15.5f, CoachHalf = 7.f;   // m: the cars' spacing and half the locomotive's length

	/** What the air leaves of the treble over a distance, as the corner of a one-pole: 5 dB lost at 1 kHz in a kilometre, 9 at 8 kHz in a hundred metres. */
	float AirCorner(float Distance)
	{
		return FMath::Min(1000.f / FMath::Sqrt(FMath::Pow(10.f, 0.0005f * FMath::Max(Distance, 0.5f)) - 1.f), OpenCorner);
	}

	float At16(const FTake& Take, int32 Frame, int32 Channel)
	{
		return Take.Samples[Frame * Take.Channels + Channel] * (1.f / 32768.f);
	}

	/** A sample between two of a recording that goes round. */
	float Around(const FTake& Take, double Position, int32 Channel)
	{
		const int32 Count = Take.Frames();
		const int32 Index = static_cast<int32>(Position);
		return FMath::Lerp(At16(Take, Index % Count, Channel), At16(Take, (Index + 1) % Count, Channel), static_cast<float>(Position - Index));
	}

	double Advanced(double Position, double By, int32 Count)
	{
		Position += By;
		return Position < Count ? Position : FMath::Fmod(Position, static_cast<double>(Count));
	}
}

FGlpWorldSound::FGlpWorldSound() = default;

FGlpWorldSound::~FGlpWorldSound()
{
	if (Loading.IsValid())
	{
		Loading.Wait();
	}
}

FGlpWorldSound::FBankPtr FGlpWorldSound::LoadBank(const FString& Directory)
{
	const double From = FPlatformTime::Seconds();
	const TSharedPtr<FBank, ESPMode::ThreadSafe> Set = MakeShared<FBank, ESPMode::ThreadSafe>();
	auto Take = [&Directory](const FString& Name, FTake& Into) { LoadTake(FPaths::Combine(Directory, Name), Into); };
	Take(TEXT("ambience/prairie.wav"), Set->Prairie);
	Take(TEXT("ambience/night.wav"), Set->Night);
	Take(TEXT("ambience/rain-outside.wav"), Set->RainOutside);
	Take(TEXT("ambience/rain-roof.wav"), Set->RainRoof);
	Take(TEXT("ambience/wipers.wav"), Set->Wipers);
	Take(TEXT("train/steam.wav"), Set->Steam);
	Take(TEXT("train/whistle.wav"), Set->Whistle);
	Take(TEXT("train/diesel.wav"), Set->Diesel);
	Take(TEXT("train/roll.wav"), Set->Roll);
	for (int32 i = 0; i < UE_ARRAY_COUNT(Set->Horns); i++)
	{
		Take(FString::Printf(TEXT("train/horn%d.wav"), i + 1), Set->Horns[i]);
	}
	for (int32 i = 0; i < UE_ARRAY_COUNT(Set->Clacks); i++)
	{
		Take(FString::Printf(TEXT("train/clack%d.wav"), i + 1), Set->Clacks[i]);
	}
	for (int32 i = 0; i < UE_ARRAY_COUNT(Set->Moos); i++)
	{
		Take(FString::Printf(TEXT("cow/moo%d.wav"), i + 1), Set->Moos[i]);
	}
	Take(TEXT("thunder/near.wav"), Set->Claps[0]);
	Take(TEXT("thunder/mid.wav"), Set->Claps[1]);
	Take(TEXT("thunder/far.wav"), Set->Claps[2]);
	Take(TEXT("traffic/tread.wav"), Set->Tread);
	Take(TEXT("traffic/spray.wav"), Set->Spray);
	// The other cars drive with their own engines (tools/make-traffic-engines.py). Nothing here may ask the simulation's
	// library to make them: its garbage collector stops every thread that is in it, the mix's own among them, until the
	// one that works in the background has had its turn of the processor.
	for (int32 i = 0; i < UE_ARRAY_COUNT(Set->Engines); i++)
	{
		Take(FString::Printf(TEXT("traffic/engine%d.wav"), i), Set->Engines[i]);
	}
	for (int32 i = 0; i < Heavies; i++)
	{
		Take(FString::Printf(TEXT("traffic/idle%d.wav"), Cars + i), Set->Idles[i]);
		Take(FString::Printf(TEXT("traffic/air%d.wav"), Cars + i), Set->Airs[i]);
	}
	Take(TEXT("crash/fire-roar.wav"), Set->Roar);
	Take(TEXT("crash/fire-crackle.wav"), Set->Crackle);
	Take(TEXT("crash/scrape-road.wav"), Set->Steel);
	Take(TEXT("crash/scrape-earth.wav"), Set->Earth);
	Take(TEXT("crash/steam.wav"), Set->Hiss);
	Take(TEXT("crash/glass-screen.wav"), Set->Screen);
	auto Several = [&Take](const TCHAR* Name, TArrayView<FTake> Into)
	{
		for (int32 i = 0; i < Into.Num(); i++)
		{
			Take(FString::Printf(TEXT("crash/%s%d.wav"), Name, i + 1), Into[i]);
		}
	};
	Several(TEXT("blaze"), Set->Blazes);
	Several(TEXT("glass-pane"), Set->Panes);
	Several(TEXT("glass-bit"), Set->Crumbs);
	Several(TEXT("part"), Set->Parts);
	Several(TEXT("roadside_wood_"), Set->Woods);
	Several(TEXT("roadside_wire_"), Set->Wires);
	Several(TEXT("roadside_post_"), Set->Posts);
	Several(TEXT("roadside_box_"), Set->Boxes);
	Several(TEXT("roadside_planks_"), Set->Planks);
	Several(TEXT("roadside_gate_"), Set->Gates);
	UE_LOG(LogGlpWorldSound, Log, TEXT("the world's recordings read in %.0f ms"), (FPlatformTime::Seconds() - From) * 1000.0);
	return Set;
}

void FGlpWorldSound::Load(const FString& Directory)
{
	if (!bAsked)
	{
		bAsked = true;
		Loading = AsyncThread([Directory]() { return LoadBank(Directory); });
	}
}

void FGlpWorldSound::Begin(const FGlpSoundScene& Scene)
{
	for (int32 i = 0; i < Drones; i++)
	{
		DroneTune[i] = static_cast<float>(Random.FRandRange(0.96f, 1.04f));
		VoiceOf[i] = INDEX_NONE;
	}
	for (FHaul& Haul : Hauls)
	{
		Haul = FHaul();
	}
	bEarKnown = false;
	bTrainRan = false;
	TrainShare = 0.f;
	TrainStill = 1.f;
	Blasts = 0;
	for (FMooing& One : Mooing)
	{
		One = FMooing();
	}
	Cows.SetNumZeroed(FMath::Max(Scene.Library->Cows(Scene.Session, nullptr, 0), 0));

	// Where the train crosses the road: the interface does not say, but a crossbuck stands on either side of the road there.
	TArray<glp_prop> Props;
	Props.SetNumZeroed(FMath::Max(Scene.Library->Props(Scene.Session, nullptr, 0), 0));
	const int32 Count = Props.IsEmpty() ? 0 : FMath::Min(Scene.Library->Props(Scene.Session, Props.GetData(), Props.Num()), Props.Num());
	int32 Bucks = 0;
	Crossing = FVector3f::ZeroVector;
	for (int32 i = 0; i < Count; i++)
	{
		if (Props[i].kind == GLP_PROP_CROSSBUCK)
		{
			Crossing += FVector3f(Props[i].position[0], Props[i].position[1], Props[i].position[2]);
			Bucks++;
		}
	}
	bCrossingKnown = Bucks > 0;
	Crossing /= FMath::Max(Bucks, 1);
}

FGlpWorldSound::FHeard FGlpWorldSound::Place(const FEar& Ear, const FVector3f& At, const FVector3f& Velocity, float Unit, float Most, float Reach, float Gain)
{
	const FVector3f Way = At - Ear.At;
	const float Distance = FMath::Max(Way.Size(), 0.1f);
	FHeard Heard;
	// The last third of a source's reach fades it out: inverse distance alone never ends.
	const float Level = Gain * FMath::Min(Unit / Distance, Most) * (1.f - Smooth((Distance / Reach - 0.7f) / 0.3f));
	if (Level <= 1e-6f)
	{
		return Heard;
	}
	const FVector3f Towards = Way / Distance;
	// Beside the ear a source has no side any more (it passes through the middle, not from one ear to the other within a
	// frame), and behind the listener the sides tell apart less.
	const float Behind = FMath::Max(-(Towards | Ear.Ahead), 0.f);
	const float Side = (Towards | Ear.Right) * Distance / (Distance + 1.f) * (0.95f - 0.2f * Behind);
	Heard.Left = Level * FMath::Sqrt(0.5f * (1.f - Side));
	Heard.Right = Level * FMath::Sqrt(0.5f * (1.f + Side));
	// The air takes the treble with the distance, the ears' shells what comes from behind, the head what comes round it.
	const float Corner = AirCorner(Distance) * (1.f - 0.45f * Behind);
	Heard.LowLeft = Corner * (1.f - 0.65f * FMath::Max(Side, 0.f));
	Heard.LowRight = Corner * (1.f - 0.65f * FMath::Max(-Side, 0.f));
	Heard.Pitch = FMath::Clamp((SpeedOfSound + (Ear.Velocity | Towards)) / FMath::Max(SpeedOfSound + (Velocity | Towards), 1.f), 0.5f, 2.f);
	return Heard;
}

void FGlpWorldSound::Start(FFrame& Out, int32 Source, int32 Take)
{
	if (Out.StartCount < UE_ARRAY_COUNT(Out.Starts))
	{
		Out.Starts[Out.StartCount++] = { Source, Take };
	}
}

bool FGlpWorldSound::Update(const glp_state& State, const FGlpSoundScene& Scene, bool bCovered, float DeltaSeconds, FFrame& Out)
{
	// The storm goes on whether it can be heard or not: its lightning is seen.
	const bool bReplay = State.phase == GLP_PHASE_REPLAY;
	Brew(Scene.bRain && !bReplay, DeltaSeconds);
	if (!Bank)
	{
		if (!Loading.IsValid() || !Loading.IsReady())
		{
			return false;
		}
		Bank = Loading.Get();
		Loading.Reset();
	}
	if (!Scene.Library || !Scene.Session)
	{
		return false;
	}

	FEar Ear;
	Ear.At = Scene.Eye;
	Ear.Right = Scene.EyeRight;
	Ear.Ahead = Scene.EyeAhead;
	// The listener's speed is the camera's own, from where it was a frame ago; a jump further than 120 m/s is a cut.
	const FVector3f Moved = (Ear.At - EarAt) / FMath::Max(DeltaSeconds, 1e-4f);
	const bool bCut = !bEarKnown || Moved.SizeSquared() > FMath::Square(120.f);
	EarVelocity = bCut ? (bEarKnown ? EarVelocity : FVector3f::ZeroVector) : EarVelocity + (Moved - EarVelocity) * Clamp01(DeltaSeconds * 8.f);
	EarAt = Ear.At;
	bEarKnown = true;
	Ear.Velocity = EarVelocity;

	Out.Ear = Ear;
	Out.bInside = Scene.bInside;
	Out.Heading = FMath::Atan2(Ear.Ahead.X, Ear.Ahead.Z);
	Follow(Wet, Clamp01(State.wetness), DeltaSeconds, 2.f, 2.f);
	// The instant replay has its music and nothing else.
	Follow(ReplayShare, bReplay ? 0.f : 1.f, DeltaSeconds, 2.f, 6.f);
	const float Speed = FVector3f(State.velocity[0], State.velocity[1], State.velocity[2]).Size();
	const float Beds = Wanted(ELayer::Beds) ? ReplayShare : 0.f;
	// Ears get used to an engine that idles and hear past it: the country comes forward while the car stands, by more
	// behind the glass, and steps back as the speed drowns it. The frogs are loud enough outside as they are.
	const float Standing = 1.f - Smooth(Speed / 14.f);
	const float Country = Beds * FromDb((Scene.bInside ? 9.f : 4.f) * Standing);
	const float Night = Beds * FromDb((Scene.bInside ? 8.f : 0.f) * Standing);

	// The larks keep quiet in the rain and after dark, when the frogs begin; at sunrise there are more of them than at noon.
	const bool bRaining = Scene.bRain;
	const float Birds = bRaining ? 0.2f : State.weather == GLP_WEATHER_WET ? 0.45f : State.weather == GLP_WEATHER_OVERCAST ? 0.6f : 1.f;
	const float Croaks = bRaining ? 0.35f : State.weather == GLP_WEATHER_OVERCAST ? 0.9f : 1.f;
	Out.Prairie = Country * Birds * (Scene.Hours[0] + Scene.Hours[1] + 0.45f * Scene.Hours[3]);
	Out.MoreBirds = Country * Birds * Scene.Hours[1];
	Out.Frogs = Night * Croaks * (Scene.Hours[2] + 0.55f * Scene.Hours[3]);
	Follow(RoofNow, bRaining && !bCovered ? 1.f : 0.f, DeltaSeconds, 6.f, 6.f);
	Out.Rain = bRaining ? Beds * (0.55f + 0.45f * RoofNow) : 0.f;
	Out.Roof = Beds * RoofNow * (1.f + 0.5f * Clamp01(Speed / 30.f));

	// A sweep is heard from when it is seen to begin; the phase falling back to nought tells of a new one.
	const bool bSweeps = Scene.bWipers && Scene.bInside;
	Out.WiperLevel = bSweeps ? Beds : 0.f;
	if (bSweeps && (LastWiperPhase < 0.f || Scene.WiperPhase < LastWiperPhase))
	{
		Out.WiperStart = Scene.WiperPhase;
	}
	LastWiperPhase = bSweeps ? Scene.WiperPhase : -1.f;

	PlaceTraffic(State, Scene, Ear, Wet, DeltaSeconds, Out);
	PlaceTrain(Scene, Ear, DeltaSeconds, Out);
	PlaceCows(State, Scene, Ear, Out);
	Thunders(Ear, Out);
	return true;
}

void FGlpWorldSound::PlaceTraffic(const glp_state& State, const FGlpSoundScene& Scene, const FEar& Ear, float Wetness, float DeltaSeconds, FFrame& Out)
{
	const bool bLive = State.phase == GLP_PHASE_START_ENGINE || State.phase == GLP_PHASE_DRIVING;
	Follow(DroneShare, bLive && Wanted(ELayer::Traffic) ? 1.f : 0.f, DeltaSeconds, 3.f, 3.f);
	Road.SetNum(FMath::Max(Scene.Library->Traffic(Scene.Session, nullptr, 0), 0), EAllowShrinking::No);
	Scene.Library->Traffic(Scene.Session, Road.GetData(), Road.Num());
	auto ModelOf = [&Scene](int32 Drone) { return Scene.TrafficModels && Scene.TrafficModels->IsValidIndex(Drone) ? FMath::Clamp((*Scene.TrafficModels)[Drone], 0, Cars + Heavies - 1) : 0; };
	auto Away = [this, &Ear](int32 Drone) { return (FVector3f(Road[Drone].position[0], Road[Drone].position[1], Road[Drone].position[2]) - Ear.At).Size(); };
	auto Hearing = [&ModelOf](int32 Drone) { return 1.1f * (ModelOf(Drone) >= Cars ? HeavyReach : DroneReach); };
	for (int32& Drone : VoiceOf)
	{
		Drone = Road.IsValidIndex(Drone) && Away(Drone) < Hearing(Drone) ? Drone : INDEX_NONE;
	}
	int32 Nearest[Heavies] = { INDEX_NONE, INDEX_NONE };   // of the trucks and of the buses: theirs are the voices of the standing engine and of the brakes
	for (int32 Drone = 0; Drone < Road.Num(); Drone++)
	{
		if (Away(Drone) >= Hearing(Drone))
		{
			continue;
		}
		if (!MakeArrayView(VoiceOf).Contains(Drone))
		{
			if (const int32 Free = MakeArrayView(VoiceOf).Find(INDEX_NONE); Free != INDEX_NONE)
			{
				VoiceOf[Free] = Drone;
			}
		}
		if (const int32 Kind = ModelOf(Drone) - Cars; Kind >= 0 && (Nearest[Kind] == INDEX_NONE || Away(Drone) < Away(Nearest[Kind])))
		{
			Nearest[Kind] = Drone;
		}
	}
	TracedDrone = FTraced();
	for (int32 i = 0; i < Drones; i++)
	{
		if (VoiceOf[i] == INDEX_NONE)
		{
			continue;
		}
		const glp_body& Body = Road[VoiceOf[i]];
		const FVector3f At(Body.position[0], Body.position[1], Body.position[2]);
		const FQuat4f Turn(Body.orientation[0], Body.orientation[1], Body.orientation[2], Body.orientation[3]);
		const FVector3f Way = Turn.RotateVector(FVector3f(0.f, 0.f, 1.f));
		const FVector3f Velocity = Way * Body.speed;
		const float Pace = FMath::Abs(Body.speed);
		const int32 Model = ModelOf(VoiceOf[i]);
		Out.DroneCar[i] = Model;
		const FHeard Whole = Place(Ear, At, Velocity, DroneUnit, 1.5f, DroneReach, DroneShare);
		const float Distance = (At - Ear.At).Size();
		if (Distance < TracedDrone.Distance)
		{
			TracedDrone = { Distance, ((At - Ear.At) | Ear.Right) / FMath::Max(Distance, 0.1f), Whole.Left, Whole.Right, Whole.Pitch, Model };
		}
		if (Model >= Cars)
		{
			PlaceHeavy(i, Model - Cars, Nearest[Model - Cars] == VoiceOf[i], At, Way, Pace, Ear, Wetness, DeltaSeconds, Out);
			continue;
		}
		auto Share = [&Whole](float Gain, float Pitch)
		{
			FHeard Part = Whole;
			Part.Left *= Gain;
			Part.Right *= Gain;
			Part.Pitch *= Pitch;
			return Part;
		};
		// Under two thirds of the traffic's pace it is in a lower gear, and the revs stay; one that stands at the level crossing (0.102) idles.
		const float Rolls = FMath::Clamp(Pace / 4.f, 0.f, 1.f);
		Out.Heard[DroneEngine + i] = Share(DroneEngineGain * FMath::Lerp(0.35f, 1.f, Rolls), DroneTune[i] * FMath::Lerp(0.42f, FMath::Clamp(Pace / DronePace, 0.66f, 1.4f), Rolls));
		// The tyres' noise grows by 32 dB for ten times the speed, a wet road's by more: the water they throw joins it. The
		// wet road's recording has both in it and takes the dry one's place.
		const float Rolling = FMath::Min(Pace / DronePace, 2.f), Tune = DroneTune[i] * (0.85f + 0.15f * Rolling);
		Out.Heard[DroneTyres + i] = Share(DroneTyreGain * (1.f - Wetness) * FMath::Pow(Rolling, 1.6f), Tune);
		Out.Heard[DroneSpray + i] = Share(DroneSprayGain * Wetness * FMath::Pow(Rolling, 2.f), Tune);
	}
}

void FGlpWorldSound::PlaceHeavy(int32 Drone, int32 Kind, bool bNearest, const FVector3f& At, const FVector3f& Way, float Pace, const FEar& Ear, float Wetness, float DeltaSeconds, FFrame& Out)
{
	const FHeavy& Of = HeavyKinds[Kind];
	FHaul& Haul = Hauls[Drone];
	const bool bNew = Haul.Drone != VoiceOf[Drone];
	if (bNew)
	{
		Haul = FHaul();
		Haul.Drone = VoiceOf[Drone];
		Haul.Pace = Pace;
		Haul.bParked = Pace < 0.1f;
	}
	// Up a gear at the governor, down one when the revs would still be under three quarters of it there.
	while (Haul.Gear + 1 < static_cast<int32>(UE_ARRAY_COUNT(Of.Tops)) && Pace > Of.Tops[Haul.Gear])
	{
		Haul.Gear++;
	}
	while (Haul.Gear > 0 && Pace < 0.75f * Of.Tops[Haul.Gear - 1])
	{
		Haul.Gear--;
	}
	// What it gains, over a tenth of a second: a frame of a fast screen may have none of the simulation's steps in it. Under
	// a walking pace the clutch slips: pulling away the revs are up before the wheels are.
	if (DeltaSeconds > 1e-4f)
	{
		const float Share = 1.f - FMath::Exp(-10.f * DeltaSeconds);
		Haul.Gains += ((Pace - Haul.Pace) / DeltaSeconds - Haul.Gains) * Share;
	}
	Haul.Pace = Pace;
	const bool bPulls = Haul.Gains > 0.2f;
	const float Turns = FMath::Max(Pace / Of.Tops[Haul.Gear], bPulls ? 0.5f : Of.Idle);
	// The gears take the best part of a second to change, and the foot is off the pedal for as long.
	const bool bChanging = Haul.Turns > Turns + 0.08f && Pace > 1.f;
	if (bNew)
	{
		Haul.Turns = Turns;
	}
	Follow(Haul.Turns, Turns, DeltaSeconds, 3.f, 2.5f);
	Follow(Haul.Pull, Haul.Gains < -0.5f || bChanging ? 0.f : bPulls ? 1.f : 0.5f, DeltaSeconds, 4.f, 6.f);

	const FVector3f Velocity = Way * Pace, Up(0.f, 1.f, 0.f);
	const FHeard Nose = Place(Ear, At + Way * Of.Engine + Up, Velocity, HeavyUnit, HeavyMost, HeavyReach, DroneShare);
	const FHeard Rear = Place(Ear, At - Way * Of.Axle, Velocity, HeavyUnit, HeavyMost, HeavyReach, DroneShare);
	if (TracedDrone.Model == Cars + Kind)
	{
		TracedDrone.Left = Nose.Left;
		TracedDrone.Right = Nose.Right;
		TracedDrone.Pitch = Nose.Pitch;
		TracedDrone.Turns = Haul.Turns;
	}
	auto Share = [](FHeard Part, float Gain, float Pitch)
	{
		Part.Left *= Gain;
		Part.Right *= Gain;
		Part.Pitch *= Pitch;
		return Part;
	};
	// Idling and running are two recordings of it, one passing into the other as the revs rise.
	const float Runs = Smooth((Haul.Turns - 1.15f * Of.Idle) / (0.5f - 1.15f * Of.Idle));
	const float Loud = Of.Loud * FromDb(8.f * (Haul.Pull - 0.5f));
	Out.Heard[DroneEngine + Drone] = Share(Nose, Loud * FMath::Sqrt(Runs), FMath::Clamp(Haul.Turns * Of.Tops[UE_ARRAY_COUNT(Of.Tops) - 1] / Of.Cruise, 0.5f, 1.3f));
	if (bNearest)
	{
		Out.Heard[HeavyIdle + Kind] = Share(Nose, Of.Loud * IdleGain * FMath::Sqrt(1.f - Runs), FMath::Clamp(Haul.Turns / Of.Idle, 0.9f, 1.6f));
	}
	// Six broad tyres of a metre: the cars' noise, lower and more of it.
	const float Rolling = FMath::Min(Pace / DronePace, 2.f), Tune = 0.8f * (0.85f + 0.15f * Rolling);
	Out.Heard[DroneTyres + Drone] = Share(Rear, Of.Tread * (1.f - Wetness) * FMath::Pow(Rolling, 1.6f), Tune);
	Out.Heard[DroneSpray + Drone] = Share(Rear, Of.Tread * DroneSprayGain / DroneTyreGain * Wetness * FMath::Pow(Rolling, 2.f), Tune);

	// A second after it has come to a stand the driver sets the brake, and lets it off, with less air, to go on.
	const bool bStands = Pace < 0.1f;
	Haul.Stood = bStands ? Haul.Stood + DeltaSeconds : 0.f;
	const bool bSets = bStands && !Haul.bParked && Haul.Stood > 0.9f, bLetsGo = !bStands && Haul.bParked;
	if (bSets || bLetsGo)
	{
		Haul.bParked = bSets;
		Haul.Air = bSets ? 1.f : 0.5f;
	}
	if (bNearest)
	{
		Out.Heard[HeavyAir + Kind] = Share(Rear, AirGain * Haul.Air, 1.f);
		if (bSets || bLetsGo)
		{
			Start(Out, HeavyAir + Kind, Kind);
		}
	}
}

void FGlpWorldSound::PlaceTrain(const FGlpSoundScene& Scene, const FEar& Ear, float DeltaSeconds, FFrame& Out)
{
	glp_body Bodies[Coaches] = {};
	const int32 Count = FMath::Clamp(Scene.Library->Train(Scene.Session, Bodies, Coaches), 0, Coaches);
	// A simulation at rest (after a credit) holds the train where it was, with its speed: then it is let roll on out of hearing.
	const FVector3f Seen(Bodies[0].position[0], Bodies[0].position[1], Bodies[0].position[2]);
	TrainStill = (Seen - TrainSeen).SizeSquared() > 1e-6f ? 0.f : TrainStill + DeltaSeconds;
	TrainSeen = Seen;
	const bool bRuns = Count > 0 && FMath::Abs(Bodies[0].speed) > 0.1f && TrainStill < 0.25f;
	if (bRuns)
	{
		if (!bTrainRan)
		{
			Blasts = 0;
		}
		Train.SetNumUninitialized(Count, EAllowShrinking::No);
		FMemory::Memcpy(Train.GetData(), Bodies, Count * sizeof(glp_body));
	}
	bTrainRan = bRuns;
	// It comes out of the distance and goes back into it over a second or two, where the simulation has it appear and vanish.
	Follow(TrainShare, bRuns && Wanted(ELayer::Train) ? 1.f : 0.f, DeltaSeconds, 1.f, 1.5f);
	Out.bSteam = bSteamEngine;
	TracedTrain = FTraced();
	if (Train.IsEmpty() || TrainShare < 1e-3f)
	{
		return;
	}
	const FQuat4f Turn(Train[0].orientation[0], Train[0].orientation[1], Train[0].orientation[2], Train[0].orientation[3]);
	const FVector3f Way = Turn.RotateVector(FVector3f(0.f, 0.f, 1.f));
	const float Pace = Train[0].speed;
	const FVector3f Velocity = Way * Pace;
	const float Level = TrainShare * ReplayShare;
	for (int32 c = 0; c < Train.Num(); c++)
	{
		glp_body& Coach = Train[c];
		if (!bRuns)
		{
			for (int32 a = 0; a < 3; a++)
			{
				Coach.position[a] += Velocity[a] * DeltaSeconds;
			}
		}
		const FVector3f At(Coach.position[0], Coach.position[1] + 1.f, Coach.position[2]);
		Out.Heard[CoachRoll + c] = Place(Ear, At, Velocity, RollUnit, 3.f, 900.f, Level);
		Out.Heard[CoachRoll + c].Pitch *= 0.97f + 0.012f * c;
	}
	const FVector3f Head(Train[0].position[0], Train[0].position[1], Train[0].position[2]);
	const FVector3f Stack = Head + FVector3f(0.f, 3.f, 0.f);
	Out.Heard[Locomotive] = bSteamEngine ? Place(Ear, Stack, Velocity, SteamUnit, 1.41f, 1200.f, Level) : Place(Ear, Stack, Velocity, DieselUnit, 4.f, 1200.f, Level);
	Out.Heard[Horn] = Place(Ear, Head + FVector3f(0.f, 4.5f, 0.f), Velocity, HornUnit, 1.4f, 4000.f, Level);
	const float Distance = (Stack - Ear.At).Size();
	const FHeard& Engine = Out.Heard[Locomotive];
	TracedTrain = { Distance, ((Stack - Ear.At) | Ear.Right) / FMath::Max(Distance, 0.1f), Engine.Left, Engine.Right, Engine.Pitch };

	Out.TrainAt = Head;
	Out.TrainWay = Way;
	Out.TrainAlong = Head | Way;
	Out.TrainSpeed = Pace;
	Out.TrainLevel = Level;
	Out.TrainCoaches = Train.Num();

	// The signal for a crossing: a diesel's long, long, short and long, a steam engine's two whistles. The train is seen
	// for fifteen seconds before it, so the blasts follow one another closer than a railway's rule book has them. One
	// that is more than a second late (a session begins with the train under way) is left out.
	if (bRuns && bCrossingKnown)
	{
		static const float Diesel[] = { 14.f, 10.2f, 6.5f, 4.6f };
		static const float SteamWhistle[] = { 9.f, 5.f };
		const TConstArrayView<float> Signal = bSteamEngine ? TConstArrayView<float>(SteamWhistle) : TConstArrayView<float>(Diesel);
		const float Seconds = (((Crossing - Head) | Way) - CoachHalf) / FMath::Max(Pace, 1.f);
		while (Blasts < Signal.Num() && Seconds < Signal[Blasts])
		{
			if (Seconds > Signal[Blasts] - 1.f)
			{
				Start(Out, Horn, bSteamEngine ? INDEX_NONE : Blasts);
			}
			Blasts++;
		}
	}
}

void FGlpWorldSound::PlaceCows(const glp_state& State, const FGlpSoundScene& Scene, const FEar& Ear, FFrame& Out)
{
	const int32 Count = Cows.IsEmpty() ? 0 : FMath::Clamp(Scene.Library->Cows(Scene.Session, Cows.GetData(), Cows.Num()), 0, Cows.Num());
	auto Moo = [&](int32 Which, float Gain)
	{
		if (Which < 0 || Which >= Count || !Wanted(ELayer::Cows))
		{
			return;
		}
		// Drawn at random without the last one again, with a spread of pitch and level, as the Godot version's randomizer plays them.
		int32 Take = Random.RandRange(0, UE_ARRAY_COUNT(FBank::Moos) - 1);
		if (Take == LastMoo)
		{
			Take = (Take + 1 + Random.RandRange(0, UE_ARRAY_COUNT(FBank::Moos) - 2)) % UE_ARRAY_COUNT(FBank::Moos);
		}
		LastMoo = Take;
		Mooing[NextMooing] = { Which, Gain * FromDb(static_cast<float>(Random.FRandRange(-2.f, 2.f))), FMath::Exp(static_cast<float>(Random.FRandRange(-1.f, 1.f)) * FMath::Loge(1.07f)) };
		Start(Out, Cow + NextMooing, Take);
		NextMooing = (NextMooing + 1) % Herd;
	};
	if ((State.events & (1u << GLP_EVENT_COW_HIT)) != 0)
	{
		// The simulation names the cow by its place among the props, which is what its body is numbered by.
		for (int32 i = 0; i < Count; i++)
		{
			if (Cows[i].colour == State.last_soft_hit)
			{
				Moo(i, FromDb(2.f));
			}
		}
	}
	if ((State.events & (1u << GLP_EVENT_COW_MOOED)) != 0)
	{
		Moo(State.cow_mooed, FromDb(-4.f));
	}
	for (int32 v = 0; v < Herd; v++)
	{
		const FMooing& One = Mooing[v];
		if (One.Cow >= 0 && One.Cow < Count)
		{
			const glp_body& Body = Cows[One.Cow];
			const FQuat4f Turn(Body.orientation[0], Body.orientation[1], Body.orientation[2], Body.orientation[3]);
			const FVector3f Head = FVector3f(Body.position[0], Body.position[1], Body.position[2]) + Turn.RotateVector(FVector3f(1.1f, 1.2f, 0.f));
			Out.Heard[Cow + v] = Place(Ear, Head, FVector3f::ZeroVector, CowUnit, 2.f, CowReach, One.Gain * ReplayShare);
			Out.Heard[Cow + v].Pitch *= One.Pitch;
		}
	}
}

void FGlpWorldSound::Brew(bool bRain, float DeltaSeconds)
{
	// The Godot version's Thunderstorm: the first stroke six to sixteen seconds into the rain, the next one a quarter of
	// a minute to nearly a whole one later, from under a kilometre to eight, more of them near than far off. Each is drawn
	// as soon as the last has flashed, so that the picture can be told of it before it falls (NextStroke).
	Clock += DeltaSeconds;
	auto Draw = [this](double In)
	{
		Coming.Time = Clock + In;
		Coming.Distance = 900.f + 7100.f * FMath::Pow(Random.FRand(), 1.5f);
		Coming.Azimuth = UE_TWO_PI * Random.FRand();
		Coming.Strength = FMath::Clamp(2500.f / Coming.Distance, 0.25f, 1.6f);
		bFallen = false;
	};
	if (!bRain)
	{
		bStorm = false;
		return;
	}
	if (!bStorm)
	{
		bStorm = true;
		Draw(6.0 + 10.0 * Random.FRand());
	}
	else if (!bFallen && Clock >= Coming.Time)
	{
		bFallen = true;
		Strikes++;
		Unheard.Add(Coming);
	}
	else if (bFallen && Clock >= Coming.Time + FlashSeconds)
	{
		Draw(18.0 - FlashSeconds + 35.0 * Random.FRand());
	}
}

bool FGlpWorldSound::NextStroke(FGlpStrike& Stroke, float& Seconds) const
{
	if (!bStorm)
	{
		return false;
	}
	Stroke = Coming;
	Seconds = static_cast<float>(Coming.Time - Clock);
	return true;
}

void FGlpWorldSound::Thunders(const FEar& Ear, FFrame& Out)
{
	for (int32 i = Unheard.Num() - 1; i >= 0; i--)
	{
		const FGlpStrike Strike = Unheard[i];
		if (Clock < Strike.Time + Strike.Distance / SpeedOfSound)
		{
			continue;
		}
		Unheard.RemoveAt(i);
		Clapping[NextClap] = { Strike.Azimuth, FromDb(-2.f) * FMath::Clamp(1000.f / Strike.Distance, 0.1f, 1.f), static_cast<float>(Random.FRandRange(0.94f, 1.06f)) };
		if (Wanted(ELayer::Storm))
		{
			Start(Out, Thunder + NextClap, Strike.Distance < 2000.f ? 0 : Strike.Distance < 4500.f ? 1 : 2);
		}
		NextClap = (NextClap + 1) % Claps;
	}
	for (int32 v = 0; v < Claps; v++)
	{
		// A clap comes from kilometres of channel: its side is there, but it never leaves the other ear alone. Its
		// recordings have the air in them already.
		const FClap& Clap = Clapping[v];
		const FVector3f Towards(FMath::Sin(Clap.Azimuth), 0.3f, FMath::Cos(Clap.Azimuth));
		const float Side = (Towards | Ear.Right) * 0.6f;
		FHeard& Heard = Out.Heard[Thunder + v];
		Heard.Left = Clap.Gain * FMath::Sqrt(1.f - Side) * ReplayShare;
		Heard.Right = Clap.Gain * FMath::Sqrt(1.f + Side) * ReplayShare;
		Heard.Pitch = Clap.Pitch;
	}
}

const TCHAR* FGlpWorldSound::TraceHead()
{
	return TEXT("car_m,car_side,car_left,car_right,car_pitch,train_m,train_side,train_left,train_right,train_pitch,prairie,frogs,rain,roof,strikes,stroke_m,stroke_in,sweep,car_model,car_turns");
}

FString FGlpWorldSound::Trace(const FFrame& Frame) const
{
	auto Of = [](const FTraced& One) { return FString::Printf(TEXT("%.1f,%.2f,%.4f,%.4f,%.3f"), One.Distance, One.Side, One.Left, One.Right, One.Pitch); };
	return FString::Printf(TEXT("%s,%s,%.2f,%.2f,%.2f,%.2f,%d,%.0f,%.2f,%d,%d,%.3f"), *Of(TracedDrone), *Of(TracedTrain), Frame.Prairie, Frame.Frogs, Frame.Rain, Frame.Roof, Strikes,
		bStorm ? Coming.Distance : 0.f, bStorm ? Coming.Time - Clock : 0.0, Frame.WiperStart >= 0.f ? 1 : 0, TracedDrone.Model, TracedDrone.Turns);
}

void FGlpWorldSound::Take(const FBankPtr& Set)
{
	Playing = Set;
}

void FGlpWorldSound::Apply(const FFrame& Frame)
{
	if (!Playing)
	{
		return;
	}
	const int32 Before = Current.TrainCoaches;
	Current = Frame;
	Current.StartCount = 0;
	const FBank& Set = *Playing;
	for (int32 i = 0; i < Frame.StartCount; i++)
	{
		const FStart& One = Frame.Starts[i];
		FVoice& Voice = Voices[One.Source];
		Voice = FVoice();
		Voice.Take = One.Source == Horn ? (One.Take < 0 ? &Set.Whistle : &Set.Horns[One.Take]) : One.Source >= HeavyAir ? &Set.Airs[One.Take] : One.Source >= Thunder ? &Set.Claps[One.Take] : &Set.Moos[One.Take];
		// Its recording has an attack of its own, which a glide from silence would soften.
		Voice.Now = Frame.Heard[One.Source];
	}
	if (Frame.TrainCoaches == 0 || Before == 0 || FMath::Abs(Frame.TrainAlong - TrainAlong) > 4.0)
	{
		TrainAlong = Frame.TrainAlong;
	}
	if (Frame.WiperStart >= 0.f && Set.Wipers.Any())
	{
		// The recording holds four sweeps of the picture's own length, one after another.
		FSweep& Sweep = Sweeps[SweepNext];
		const double Length = Set.Wipers.Frames() / 4.0;
		const double First = SweepCount * Length;
		Sweep.Position = First + FMath::Min(static_cast<double>(Frame.WiperStart * Set.Wipers.Rate), Length * 0.9);
		Sweep.End = First + Length;
		Sweep.Fade = 0.f;
		SweepNext ^= 1;
		SweepCount = (SweepCount + 1) % 4;
	}
}

void FGlpWorldSound::Play(FVoice& Voice, const FHeard& To, float* Out, int32 Frames)
{
	if (!Voice.Take || !Voice.Take->Any())
	{
		return;
	}
	const FTake& Of = *Voice.Take;
	const int32 Count = Of.Frames();
	// Towards the frame's figures by a time constant of 20 ms: longer than a frame, so that its steps are not heard.
	const float K = 1.f - FMath::Exp(-Frames / (0.02f * MixRate));
	const FHeard From = Voice.Now;
	FHeard& Now = Voice.Now;
	Now.Left += (To.Left - Now.Left) * K;
	Now.Right += (To.Right - Now.Right) * K;
	Now.LowLeft += (To.LowLeft - Now.LowLeft) * K;
	Now.LowRight += (To.LowRight - Now.LowRight) * K;
	Now.Pitch += (To.Pitch - Now.Pitch) * K;
	const double Rate = Of.Rate / MixRate;
	if (FMath::Max(FMath::Max(From.Left, From.Right), FMath::Max(Now.Left, Now.Right)) < 3e-5f)
	{
		// Too quiet to be mixed (-90 dB), but it goes on.
		Voice.HeldLeft = Voice.HeldRight = 0.f;
		Voice.Position += Rate * Now.Pitch * Frames;
		if (Voice.Position + 1.0 >= Count)
		{
			if (Voice.bLoop)
			{
				Voice.Position = FMath::Fmod(Voice.Position, static_cast<double>(Count));
			}
			else
			{
				Voice.Take = nullptr;
			}
		}
		return;
	}
	const float LowLeft = OnePole(Now.LowLeft), LowRight = OnePole(Now.LowRight);
	const float Step = 1.f / Frames;
	const int32 Other = Of.Channels - 1;
	for (int32 i = 0; i < Frames; i++)
	{
		const float T = (i + 1) * Step;
		const int32 Index = static_cast<int32>(Voice.Position);
		if (!Voice.bLoop && Index + 1 >= Count)
		{
			Voice.Take = nullptr;
			break;
		}
		const int32 Next = Index + 1 < Count ? Index + 1 : 0;
		const float Between = static_cast<float>(Voice.Position - Index);
		const float Left = FMath::Lerp(At16(Of, Index, 0), At16(Of, Next, 0), Between);
		const float Right = Other ? FMath::Lerp(At16(Of, Index, 1), At16(Of, Next, 1), Between) : Left;
		Voice.HeldLeft += (Left - Voice.HeldLeft) * LowLeft;
		Voice.HeldRight += (Right - Voice.HeldRight) * LowRight;
		Out[2 * i] += Voice.HeldLeft * FMath::Lerp(From.Left, Now.Left, T);
		Out[2 * i + 1] += Voice.HeldRight * FMath::Lerp(From.Right, Now.Right, T);
		Voice.Position += Rate * FMath::Lerp(From.Pitch, Now.Pitch, T);
		if (Voice.bLoop && Voice.Position >= Count)
		{
			Voice.Position -= Count;
		}
	}
}

void FGlpWorldSound::PlayBed(const FTake& Take, double& Position, float From, float To, float HeadingFrom, float HeadingTo, FBiquad* High, float* Out, int32 Frames)
{
	const int32 Count = Take.Frames();
	const double Step = Take.Rate / MixRate;
	if (!Take.Any())
	{
		return;
	}
	if (From < 1e-4f && To < 1e-4f)
	{
		Position = Advanced(Position, Step * Frames, Count);
		return;
	}
	// The recording's two channels, and the same two half its length on, stand in the four corners of the country and
	// stay there: a listener who turns hears the same lark move over to the other ear. Whichever way they face, the four
	// add up to the recording's own level in each ear.
	float LeftFrom[4], LeftTo[4], RightFrom[4], RightTo[4];
	for (int32 c = 0; c < 4; c++)
	{
		static constexpr float Corners[4] = { -0.25f, 0.25f, 0.75f, -0.75f };   // of a half turn: ahead left, ahead right, behind right, behind left
		const float SideFrom = 0.85f * FMath::Sin(Corners[c] * UE_PI - HeadingFrom), SideTo = 0.85f * FMath::Sin(Corners[c] * UE_PI - HeadingTo);
		LeftFrom[c] = From * 0.5f * FMath::Sqrt(1.f - SideFrom);
		RightFrom[c] = From * 0.5f * FMath::Sqrt(1.f + SideFrom);
		LeftTo[c] = To * 0.5f * FMath::Sqrt(1.f - SideTo);
		RightTo[c] = To * 0.5f * FMath::Sqrt(1.f + SideTo);
	}
	const int32 Other = Take.Channels - 1;
	const double Half = Count / 2;
	const float Share = 1.f / Frames;
	for (int32 i = 0; i < Frames; i++)
	{
		const float T = (i + 1) * Share;
		const double Far = Position + Half < Count ? Position + Half : Position + Half - Count;
		float Corner[4] = { Around(Take, Position, 0), Around(Take, Position, Other), Around(Take, Far, 0), Around(Take, Far, Other) };
		float Left = 0.f, Right = 0.f;
		for (int32 c = 0; c < 4; c++)
		{
			const float Value = High ? High[c].Process(Corner[c]) : Corner[c];
			Left += Value * FMath::Lerp(LeftFrom[c], LeftTo[c], T);
			Right += Value * FMath::Lerp(RightFrom[c], RightTo[c], T);
		}
		Out[2 * i] += Left;
		Out[2 * i + 1] += Right;
		Position = Advanced(Position, Step, Count);
	}
}

void FGlpWorldSound::PlayStereo(const FTake& Take, double& Position, float From, float To, float* Out, int32 Frames)
{
	if (!Take.Any())
	{
		return;
	}
	const int32 Count = Take.Frames(), Other = Take.Channels - 1;
	const double Step = Take.Rate / MixRate;
	if (From < 1e-4f && To < 1e-4f)
	{
		Position = Advanced(Position, Step * Frames, Count);
		return;
	}
	const float Share = 1.f / Frames;
	for (int32 i = 0; i < Frames; i++)
	{
		const float Level = FMath::Lerp(From, To, (i + 1) * Share);
		Out[2 * i] += Around(Take, Position, 0) * Level;
		Out[2 * i + 1] += Around(Take, Position, Other) * Level;
		Position = Advanced(Position, Step, Count);
	}
}

void FGlpWorldSound::PlayClacks(float* Out, int32 Frames)
{
	// The train's way over this block, by its speed and drawn towards the frames' own, whose clock is not the mix's.
	const double Before = TrainAlong;
	if (Current.TrainCoaches > 0)
	{
		const double Seconds = static_cast<double>(Frames) / MixRate;
		Current.TrainAlong += Current.TrainSpeed * static_cast<float>(Seconds);
		Current.TrainAt += Current.TrainWay * (Current.TrainSpeed * static_cast<float>(Seconds));
		TrainAlong += Current.TrainSpeed * Seconds;
		TrainAlong += (Current.TrainAlong - TrainAlong) * FMath::Min(1.0, 2.0 * Seconds);
	}
	if (Current.TrainCoaches > 0 && Current.TrainLevel > 1e-3f && TrainAlong > Before && Playing->Clacks[0].Any())
	{
		for (int32 c = 0; c < Current.TrainCoaches; c++)
		{
			for (int32 a = 0; a < 4; a++)
			{
				// Two trucks of two axles each, the locomotive's axles further apart than a wagon's.
				const double Offset = (a < 2 ? 4.2 : -4.2) + (a % 2 == 0 ? 1.0 : -1.0) * (c == 0 ? 1.4 : 0.84) - c * CoachStep;
				const double Joint = FMath::FloorToDouble((TrainAlong + Offset) / JointStep);
				if (Joint == FMath::FloorToDouble((Before + Offset) / JointStep))
				{
					continue;
				}
				const float Along = static_cast<float>(Joint * JointStep) - Current.TrainAlong;
				// The near rail's joints and the far rail's between them, the locomotive's wheels heavier than the wagons'.
				const float Weight = (FMath::Fmod(Joint, 2.0) == 0.0 ? 1.f : 0.6f) * (c == 0 ? 1.25f : 1.f) * FMath::Lerp(0.8f, 1.2f, Dice.Uniform());
				const FHeard Heard = Place(Current.Ear, Current.TrainAt + Current.TrainWay * Along + FVector3f(0.f, 0.3f, 0.f), FVector3f::ZeroVector, ClackUnit, 3.f, 500.f, ClackGain * Weight * Current.TrainLevel);
				if (FMath::Max(Heard.Left, Heard.Right) < 1.5e-3f)
				{
					continue;   // under the train's own rumble
				}
				for (FClack& One : Clacks)
				{
					if (!One.Take)
					{
						One = FClack();
						One.Take = &Playing->Clacks[FMath::Min(static_cast<int32>(Dice.Uniform() * UE_ARRAY_COUNT(Playing->Clacks)), static_cast<int32>(UE_ARRAY_COUNT(Playing->Clacks)) - 1)];
						One.Step = One.Take->Rate / MixRate * FMath::Lerp(0.94f, 1.06f, Dice.Uniform());
						One.Left = Heard.Left;
						One.Right = Heard.Right;
						One.LowLeft = OnePole(Heard.LowLeft);
						One.LowRight = OnePole(Heard.LowRight);
						One.Wait = FMath::Clamp(static_cast<int32>((Joint * JointStep - Before - Offset) / (TrainAlong - Before) * Frames), 0, Frames - 1);
						break;
					}
				}
			}
		}
	}
	for (FClack& One : Clacks)
	{
		if (!One.Take)
		{
			continue;
		}
		const int32 Count = One.Take->Frames();
		for (int32 i = One.Wait; i < Frames; i++)
		{
			const int32 Index = static_cast<int32>(One.Position);
			if (Index + 1 >= Count)
			{
				One.Take = nullptr;
				break;
			}
			const float Value = FMath::Lerp(At16(*One.Take, Index, 0), At16(*One.Take, Index + 1, 0), static_cast<float>(One.Position - Index));
			One.HeldLeft += (Value - One.HeldLeft) * One.LowLeft;
			One.HeldRight += (Value - One.HeldRight) * One.LowRight;
			Out[2 * i] += One.HeldLeft * One.Left;
			Out[2 * i + 1] += One.HeldRight * One.Right;
			One.Position += One.Step;
		}
		One.Wait = 0;
	}
}

void FGlpWorldSound::Render(float* Out, int32 Frames)
{
	if (!Playing || Frames <= 0)
	{
		return;
	}
	const FBank& Set = *Playing;
	const float Seconds = static_cast<float>(Frames) / MixRate;
	World.SetNumUninitialized(2 * Frames, EAllowShrinking::No);
	FMemory::Memzero(World.GetData(), 2 * Frames * sizeof(float));
	float* Mix = World.GetData();

	// The beds change with the hour and the weather, over a second.
	const float Slow = 1.f - FMath::Exp(-3.f * Seconds);
	auto Bed = [Slow](float& Now, float To) { const float From = Now; Now += (To - Now) * Slow; return From; };
	const float HeadingFrom = HeadingNow;
	HeadingNow += FMath::FindDeltaAngleRadians(HeadingNow, Current.Heading) * (1.f - FMath::Exp(-Seconds / 0.03f));
	const float PrairieFrom = Bed(PrairieNow, Current.Prairie), BirdsFrom = Bed(BirdsNow, Current.MoreBirds), FrogsFrom = Bed(FrogsNow, Current.Frogs), RainFrom = Bed(RainNow, Current.Rain);
	if (!bBirdsSet && Set.Prairie.Any())
	{
		// The sunrise's other birds: the same country a sixth of the recording on, without what lies under their voices.
		bBirdsSet = true;
		BirdsAt = Set.Prairie.Frames() / 6;
		for (FBiquad& High : BirdsHigh)
		{
			High.SetHighPass(1600.f, 0.7f);
		}
	}
	PlayBed(Set.Prairie, PrairieAt, PrairieFrom, PrairieNow, HeadingFrom, HeadingNow, nullptr, Mix, Frames);
	PlayBed(Set.Prairie, BirdsAt, BirdsFrom, BirdsNow, HeadingFrom, HeadingNow, BirdsHigh, Mix, Frames);
	PlayBed(Set.Night, NightAt, FrogsFrom, FrogsNow, HeadingFrom, HeadingNow, nullptr, Mix, Frames);
	PlayStereo(Set.RainOutside, RainAt, RainFrom, RainNow, Mix, Frames);

	for (int32 s = 0; s < Horn; s++)
	{
		const FTake* Loop = s < DroneTyres ? &Set.Engines[FMath::Clamp(Current.DroneCar[s - DroneEngine], 0, static_cast<int32>(UE_ARRAY_COUNT(Set.Engines)) - 1)]
			: s < DroneSpray ? &Set.Tread : s < HeavyIdle ? &Set.Spray : s < CoachRoll ? &Set.Idles[s - HeavyIdle] : s < Locomotive ? &Set.Roll : Current.bSteam ? &Set.Steam : &Set.Diesel;
		FVoice& Voice = Voices[s];
		if (Voice.Take != Loop)
		{
			// Another recording (another session's traffic) begins when the last has gone.
			Play(Voice, FHeard(), Mix, Frames);
			if (!Voice.Take || FMath::Max(Voice.Now.Left, Voice.Now.Right) < 1e-4f)
			{
				Voice = FVoice();
				Voice.Take = Loop;
				Voice.bLoop = true;
				// Each begins at a place of its own: two cars with one recording in step would sound as one.
				Voice.Position = Dice.Uniform() * FMath::Max(Loop->Frames() - 2, 0);
			}
			continue;
		}
		Play(Voice, Current.Heard[s], Mix, Frames);
	}
	for (int32 s = Horn; s < Sources; s++)
	{
		Play(Voices[s], Current.Heard[s], Mix, Frames);
	}
	PlayClacks(Mix, Frames);

	// Through the glass, or not; on a change of view it closes over a quarter of a second.
	const float GlassFrom = Glass;
	Glass += ((Current.bInside ? 1.f : 0.f) - Glass) * (1.f - FMath::Exp(-8.f * Seconds));
	const float LevelFrom = WorldLevel * FMath::Pow(GlassLevel, GlassFrom), LevelTo = WorldLevel * FMath::Pow(GlassLevel, Glass);
	const float ShareFrom = Clamp01(GlassFrom * 4.f), ShareTo = Clamp01(Glass * 4.f);
	const float Corner = OpenCorner * FMath::Pow(GlassCorner / OpenCorner, Glass);
	GlassLow[0].SetLowPass(Corner, 0.4f);
	GlassLow[1].SetLowPass(Corner, 0.4f);
	const float Step = 1.f / Frames;
	for (int32 i = 0; i < Frames; i++)
	{
		const float T = (i + 1) * Step;
		const float Level = FMath::Lerp(LevelFrom, LevelTo, T), Behind = FMath::Lerp(ShareFrom, ShareTo, T);
		for (int32 e = 0; e < 2; e++)
		{
			const float Clear = Mix[2 * i + e];
			Out[2 * i + e] += (Clear + (GlassLow[e].Process(Clear) - Clear) * Behind * (1.f - GapShare)) * Level;
		}
	}

	// In the cabin: the roof's drumming and the wipers.
	const float RoofFrom = RoofLevel;
	RoofLevel = Current.Roof * Glass * RoofGain;
	PlayStereo(Set.RainRoof, RoofAt, RoofFrom, RoofLevel, Out, Frames);
	const float WiperFrom = WiperNow;
	WiperNow = Current.WiperLevel * Glass * WiperGain;
	for (FSweep& Sweep : Sweeps)
	{
		if (Sweep.Position < 0.0)
		{
			continue;
		}
		const FTake& Of = Set.Wipers;
		const int32 Other = Of.Channels - 1;
		const double Rate = Of.Rate / MixRate;
		for (int32 i = 0; i < Frames; i++)
		{
			// In over 5 ms and out over the last 15: the recording's sweeps run on into one another.
			Sweep.Fade = FMath::Min(Sweep.Fade + 1.f / (0.005f * MixRate), 1.f);
			const double Left = Sweep.End - Sweep.Position;
			if (Left <= 1.0)
			{
				Sweep.Position = -1.0;
				break;
			}
			const float Level = FMath::Lerp(WiperFrom, WiperNow, (i + 1) * Step) * Sweep.Fade * FMath::Min(static_cast<float>(Left / (0.015 * Of.Rate)), 1.f);
			Out[2 * i] += Around(Of, Sweep.Position, 0) * Level;
			Out[2 * i + 1] += Around(Of, Sweep.Position, Other) * Level;
			Sweep.Position += Rate;
		}
	}
}
