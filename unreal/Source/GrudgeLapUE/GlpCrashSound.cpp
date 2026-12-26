#include "GlpCrashSound.h"

using namespace GlpSound;

namespace GlpCrashMix
{
	/**
	 * How a source is heard: its gain, the distance (m) at which that is its level, how much more it gets nearer than that, where it ends (m). From the seat a factor on that and up to which Hz the shell lets
	 * it through; the factor is above 1 for the fire, which stands nearer to the driver than any camera comes to it.
	 */
	struct FWay
	{
		float Gain, Unit, Most, Reach, Seat, SeatHz;
	};
	/**
	 * The loops are recordings of -20 LUFS, what sounds once is at -13 in its loudest tenth of a second (tools/make-crash-sounds.py). In this mix a drive is at -12 to -16 LUFS and the replay's tune at about
	 * -20; its camera stands some 8 to 20 m from the wreck. The blow stays the loudest thing of a crash, the petrol's ball comes next, the scraping lies over the tune as long as the wreck is fast, and the
	 * fire that burns on lies three or four dB under it.
	 */
	constexpr FWay Blaze = { 1.1f, 12.f, 1.1f, 260.f, 1.1f, 620.f };
	constexpr FWay Roar = { 1.f, 8.f, 1.f, 220.f, 1.35f, 480.f };
	constexpr FWay Crackle = { 0.45f, 8.f, 1.f, 110.f, 1.6f, 1100.f };
	constexpr FWay Steel = { 1.4f, 10.f, 1.3f, 260.f, 0.9f, 2300.f };       // through the floor and the seat: all of its low part, and what the bare shell does not hold back
	constexpr FWay Earth = { 1.2f, 8.f, 1.3f, 140.f, 0.75f, 900.f };
	constexpr FWay Rail = { 2.9f, 5.f, 1.2f, 200.f, 0.9f, 8000.f };         // right beside the door, and against an engine that still pulls
	constexpr FWay Hiss = { 0.6f, 2.5f, 1.2f, 28.f, 0.6f, 4500.f };
	constexpr FWay Pane = { 0.6f, 8.f, 1.3f, 240.f, 1.f, 20000.f };         // the driver's own glass: nothing lies between
	constexpr FWay Screen = { 1.1f, 8.f, 1.3f, 240.f, 1.f, 20000.f };
	constexpr FWay Slam = { 0.8f, 8.f, 1.3f, 240.f, 0.9f, 2500.f };
	constexpr FWay Part = { 0.7f, 8.f, 1.3f, 240.f, 0.6f, 1800.f };
	constexpr FWay Crumb = { 0.25f, 4.f, 1.f, 60.f, 0.5f, 1800.f };
	// What breaks beside the road breaks on the bumper, some eight metres before the camera behind the car and two before the driver, who has the windscreen between: under the crash's own blow, over a
	// drive. A marker post is a slap and no crash.
	constexpr FWay Wood = { 1.5f, 8.f, 1.4f, 260.f, 0.8f, 3400.f };
	constexpr FWay Wire = { 1.2f, 8.f, 1.4f, 240.f, 0.8f, 5000.f };
	constexpr FWay Post = { 0.8f, 8.f, 1.4f, 160.f, 0.85f, 2400.f };
	constexpr FWay Box = { 1.2f, 8.f, 1.4f, 240.f, 0.8f, 3600.f };
	constexpr FWay Planks = { 1.1f, 8.f, 1.4f, 240.f, 0.8f, 3400.f };
	constexpr FWay Gate = { 1.6f, 8.f, 1.4f, 280.f, 0.85f, 3600.f };
	constexpr float Swift = 18.f;        // m/s at which metal scrapes at its recording's own level
	constexpr float CrumbApart = 0.022f; // s between two pieces of glass that are heard
}

void FGlpCrashHeard::Add(EOnce What, const FVector3f& At, float Hard)
{
	int32 Slot = Count;
	if (Count == Most)
	{
		Slot = INDEX_NONE;
		for (int32 i = 0; i < Count && What != Crumb && Slot == INDEX_NONE; i++)
		{
			Slot = Once[i].What == Crumb ? i : INDEX_NONE;
		}
		if (Slot == INDEX_NONE)
		{
			return;
		}
	}
	Once[Slot] = { What, FMath::Clamp(Hard, 0.f, 1.f), At };
	Count = FMath::Max(Count, Slot + 1);
}

/** One of a kind's recordings, not the last one again. */
const FTake* FGlpCrashSound::Pick(const FTake* Takes, int32 Count, int32& Last)
{
	int32 Which = Random.RandRange(0, Count - 1);
	if (Which == Last && Count > 1)
	{
		Which = (Which + 1 + Random.RandRange(0, Count - 2)) % Count;
	}
	Last = Which;
	return Takes[Which].Any() ? &Takes[Which] : nullptr;
}

bool FGlpCrashSound::Update(const FGlpSoundScene& Scene, const FGlpWorldSound::FBankPtr& Bank, float DeltaSeconds, FFrame& Out)
{
	Out = FFrame();
	Began.Reset();
	if (!Bank || DeltaSeconds <= 0.f)
	{
		return false;
	}
	static const FGlpCrashHeard Nothing;
	const bool bWanted = Scene.Wreck && Wanted(ELayer::Wreck);
	const FGlpCrashHeard& Heard = bWanted ? *Scene.Wreck : Nothing;
	Told = Heard;
	const FGlpWorldSound::FBank& Set = *Bank;
	FGlpWorldSound::FEar Ear;
	Ear.At = Scene.Eye;
	Ear.Right = Scene.EyeRight;
	Ear.Ahead = Scene.EyeAhead;
	// Everything here is near and none of it fast past the ear: no Doppler shift, which the cameras' cuts would only disturb.
	auto Place = [&Ear, bInside = Scene.bInside](const GlpCrashMix::FWay& Way, const FVector3f& At, float Level)
	{
		FGlpWorldSound::FHeard There = FGlpWorldSound::Place(Ear, At, FVector3f::ZeroVector, Way.Unit, Way.Most, Way.Reach, Way.Gain * Level);
		if (bInside)
		{
			There.Left *= Way.Seat;
			There.Right *= Way.Seat;
			There.LowLeft = FMath::Min(There.LowLeft, Way.SeatHz);
			There.LowRight = FMath::Min(There.LowRight, Way.SeatHz);
		}
		return There;
	};

	// A film slowed to a third with its sound left as it is sounds like two films; slowed as far as the picture, like nothing at all.
	Follow(ToneNow, FMath::Pow(FMath::Clamp(Heard.Pace, 0.1f, 1.f), 0.6f), DeltaSeconds, 9.f, 14.f);
	Out.Tone = ToneNow;
	Out.Level = Heard.Seen;
	Out.bCut = Heard.bCut;

	// The fire. The ball has its own recording; what follows it is the roar of the pool, whose recording flickers by itself, and the crackle of paint, rubber and plastics, which takes a moment to begin.
	const float Burns = Heard.Burns;
	const float Ball = Burns < 0.f ? 0.f : GlpSound::Smooth((Burns - 0.12f) / 0.3f) * (1.f - GlpSound::Smooth((Burns - 0.55f) / 0.9f));
	Follow(RoarNow, Burns < 0.f ? 0.f : FMath::Max(0.8f * Ball, 0.62f * Heard.Fire), DeltaSeconds, 14.f, 9.f);
	Follow(CrackleNow, Burns < 0.f ? 0.f : Heard.Fire * GlpSound::Smooth((Burns - 0.35f) / 0.9f), DeltaSeconds, 8.f, 9.f);
	if (RoarNow > 1e-4f || CrackleNow > 1e-4f)
	{
		Out.Heard[Roar] = Place(GlpCrashMix::Roar, Heard.FireAt, RoarNow);
		Out.Heard[Crackle] = Place(GlpCrashMix::Crackle, Heard.FireAt, CrackleNow);
		Out.Heard[Crackle].Pitch *= 0.94f;
	}

	// Metal over the ground: louder and higher the faster, a grumble at walking pace. On earth and grass it is a rush, and a quiet one.
	const float Swift = FMath::Max(Heard.Speed, 0.f);
	const float Sliding = GlpSound::Smooth((Swift - 0.4f) / 2.2f) * FMath::Pow(FMath::Min(Swift / GlpCrashMix::Swift, 1.5f), 0.6f);
	Follow(SoilNow, Heard.Soil, DeltaSeconds, 9.f, 9.f);
	Follow(SteelNow, Heard.Drag * Sliding * (1.f - SoilNow), DeltaSeconds, 32.f, 13.f);
	Follow(EarthNow, Heard.Drag * Sliding * SoilNow, DeltaSeconds, 22.f, 9.f);
	if (SteelNow > 1e-4f || EarthNow > 1e-4f)
	{
		Out.Heard[Steel] = Place(GlpCrashMix::Steel, Heard.DragAt, SteelNow);
		Out.Heard[Earth] = Place(GlpCrashMix::Earth, Heard.DragAt, EarthNow);
		Out.Heard[Steel].Pitch *= 0.62f + 0.5f * Clamp01(Swift / 24.f);
		Out.Heard[Earth].Pitch *= 0.7f + 0.45f * Clamp01(Swift / 24.f);
	}

	// A flank along a rail or along another car: told only in the frames in which it touches, and thin sheet rings on for a moment.
	if (Heard.Graze > 0.f)
	{
		RailAt = Heard.GrazeAt;
		RubNow = Heard.Rub;
	}
	Follow(RailNow, Heard.Graze * GlpSound::Smooth((Heard.Rub - 0.5f) / 4.f) * FMath::Pow(FMath::Min(Heard.Rub / 22.f, 1.4f), 0.6f), DeltaSeconds, 60.f, 6.5f);
	if (RailNow > 1e-4f)
	{
		// It goes along with the car: the place it was struck at stays behind within a frame or two.
		RailAt += Heard.Velocity * DeltaSeconds * FMath::Clamp(Heard.Pace, 0.f, 1.f);
		Out.Heard[Rail] = Place(GlpCrashMix::Rail, RailAt, RailNow);
		Out.Heard[Rail].Pitch *= 0.95f + 0.4f * Clamp01(RubNow / 30.f);
	}

	Follow(SteamNow, Heard.Steam, DeltaSeconds, 3.f, 3.f);
	if (SteamNow > 1e-3f)
	{
		Out.Heard[Steam] = Place(GlpCrashMix::Hiss, Heard.SteamAt, FMath::Sqrt(SteamNow));
	}

	SinceCrumb += DeltaSeconds;
	int32 Panes = 0, Pane = 0;
	for (int32 i = 0; i < Heard.Count; i++)
	{
		Panes += Heard.Once[i].What == FGlpCrashHeard::Pane;
	}
	for (int32 i = 0; i < Heard.Count; i++)
	{
		const FGlpCrashHeard::FOnce& One = Heard.Once[i];
		FShot Shot;
		const GlpCrashMix::FWay* Way = &GlpCrashMix::Crumb;
		float Level = 1.f, Spread = 0.06f, Pitch = 1.f;
		switch (One.What)
		{
		case FGlpCrashHeard::Blaze:
			Shot.Take = Pick(Set.Blazes, UE_ARRAY_COUNT(Set.Blazes), LastBlaze);
			Way = &GlpCrashMix::Blaze;
			Level = 0.75f + 0.25f * One.Hard;
			break;
		case FGlpCrashHeard::Pane:
			Shot.Take = Pick(Set.Panes, UE_ARRAY_COUNT(Set.Panes), LastPane);
			// All of a car's windows may go in one frame: together no louder than two of them, one just after the other.
			Way = &GlpCrashMix::Pane;
			Level = (0.5f + 0.5f * One.Hard) * FMath::Min(1.f, UE_SQRT_2 / FMath::Sqrt(static_cast<float>(Panes)));
			Shot.Wait = Pane++ * Random.FRandRange(0.025f, 0.055f);
			break;
		case FGlpCrashHeard::Screen:
			Shot.Take = Set.Screen.Any() ? &Set.Screen : nullptr;
			Way = &GlpCrashMix::Screen;
			break;
		case FGlpCrashHeard::Slam:
			Shot.Take = Pick(Set.Parts, UE_ARRAY_COUNT(Set.Parts), LastPart);
			Way = &GlpCrashMix::Slam;
			Level = 0.25f + 0.75f * One.Hard;
			Pitch = 0.55f;
			Out.Thump = FMath::Max(Out.Thump, 0.25f + 0.75f * One.Hard);
			break;
		case FGlpCrashHeard::Part:
			Shot.Take = Pick(Set.Parts, UE_ARRAY_COUNT(Set.Parts), LastPart);
			Way = &GlpCrashMix::Part;
			Level = 0.15f + 0.85f * One.Hard;
			Spread = 0.16f;
			break;
		case FGlpCrashHeard::Wood:
		case FGlpCrashHeard::Wire:
		case FGlpCrashHeard::Post:
		case FGlpCrashHeard::Box:
		case FGlpCrashHeard::Planks:
		case FGlpCrashHeard::Gate:
		{
			struct FKind { TArrayView<const FTake> Takes; int32& Last; const GlpCrashMix::FWay* Way; };
			const FKind Kinds[] = { { Set.Woods, LastWood, &GlpCrashMix::Wood }, { Set.Wires, LastWire, &GlpCrashMix::Wire }, { Set.Posts, LastPost, &GlpCrashMix::Post }, { Set.Boxes, LastBox, &GlpCrashMix::Box },
				{ Set.Planks, LastPlanks, &GlpCrashMix::Planks }, { Set.Gates, LastGate, &GlpCrashMix::Gate } };
			const FKind& Kind = Kinds[One.What - FGlpCrashHeard::Wood];
			Shot.Take = Pick(Kind.Takes.GetData(), Kind.Takes.Num(), Kind.Last);
			Way = Kind.Way;
			// Struck harder it is louder and breaks faster, which is a higher sound.
			Level = 0.3f + 0.7f * One.Hard;
			Pitch = 0.88f + 0.22f * One.Hard;
			break;
		}
		default:
			// Hundreds of crumbs land; some forty a second are heard one by one, and more would only be a hiss.
			if (SinceCrumb < GlpCrashMix::CrumbApart)
			{
				continue;
			}
			SinceCrumb = 0.f;
			Shot.Take = Pick(Set.Crumbs, UE_ARRAY_COUNT(Set.Crumbs), LastCrumb);
			Shot.bSmall = true;
			Shot.Wait = Random.FRandRange(0.f, 0.03f);
			Level = (0.2f + 0.8f * One.Hard) * FromDb(Random.FRandRange(-9.f, 0.f));
			Spread = 0.22f;
			break;
		}
		if (!Shot.Take)
		{
			continue;
		}
		Shot.Heard = Place(*Way, One.At, Level);
		Shot.Heard.Pitch *= Pitch * FMath::Exp(Random.FRandRange(-1.f, 1.f) * Spread);
		if (FMath::Max(Shot.Heard.Left, Shot.Heard.Right) > 1e-3f)
		{
			Out.Shots[Out.Count++] = Shot;
			Started++;
			Began.AppendChar(TEXT("BPWSTcfiobkg")[One.What]);      // blaze, pane, windscreen, slam, part, crumb; fence, wire, post, box, planks, gate
		}
	}

	// The last frame before it falls silent is still sent on, so that the loops glide to nought and do not stop.
	const bool bNow = Out.Count > 0 || RoarNow + CrackleNow + SteelNow + EarthNow + RailNow + SteamNow > 1e-3f;
	const bool bSend = bNow || bAwake || Heard.bCut;
	bAwake = bNow;
	return bSend;
}

const TCHAR* FGlpCrashSound::TraceHead()
{
	return TEXT("pace,seen,burns,roar,crackle,drag,metal_speed,steel,earth,rail,steam,once,what");
}

FString FGlpCrashSound::Trace() const
{
	return FString::Printf(TEXT("%.2f,%.2f,%.2f,%.3f,%.3f,%.2f,%.1f,%.3f,%.3f,%.3f,%.3f,%d,%s"), Told.Pace, Told.Seen, Told.Burns, RoarNow, CrackleNow, Told.Drag, Told.Speed, SteelNow, EarthNow, RailNow, SteamNow, Started, *Began);
}

void FGlpCrashSound::Take(const FGlpWorldSound::FBankPtr& Set)
{
	Playing = Set;
	const FTake* Takes[Loops] = { &Set->Roar, &Set->Crackle, &Set->Steel, &Set->Steel, &Set->Earth, &Set->Hiss };
	for (int32 i = 0; i < Loops; i++)
	{
		Running[i] = FGlpWorldSound::FVoice();
		Running[i].Take = Takes[i];
		Running[i].bLoop = true;
		// Not at its beginning every time, and the two that share a recording not in step.
		Running[i].Position = Dice.Uniform() * FMath::Max(Takes[i]->Frames() - 2, 0);
	}
}

void FGlpCrashSound::Apply(const FFrame& Frame)
{
	if (!Playing)
	{
		return;
	}
	Current = Frame;
	Current.Count = 0;
	if (Frame.bCut)
	{
		// Told, not read from the level: the picture is black for some 25 ms only, less than a voice needs to fade, and after a skipped replay hardly at all.
		for (FRinging& One : Ringing)
		{
			One.To.Left = One.To.Right = 0.f;
		}
	}
	for (int32 i = 0; i < Frame.Count; i++)
	{
		const FShot& Shot = Frame.Shots[i];
		// Glass has the last eight voices, everything else all of them; when none is free glass goes unheard, and something larger takes the glass's that has rung longest.
		FRinging* Free = nullptr;
		FRinging* Oldest = nullptr;
		for (int32 v = Shot.bSmall ? Voices - 8 : 0; v < Voices && !Free; v++)
		{
			FRinging& One = Ringing[v];
			Free = One.Voice.Take ? nullptr : &One;
			Oldest = One.bSmall && (!Oldest || One.Voice.Position > Oldest->Voice.Position) ? &One : Oldest;
		}
		Free = Free ? Free : Shot.bSmall ? nullptr : Oldest;
		if (Free)
		{
			*Free = FRinging();
			Free->Voice.Take = Shot.Take;
			Free->To = Shot.Heard;
			Free->bSmall = Shot.bSmall;
			Free->Wait = FMath::RoundToInt(Shot.Wait * MixRate);
			// Its recording has an attack of its own, which a glide from silence would soften.
			Free->Voice.Now = Shot.Heard;
			Free->Voice.Now.Left *= Frame.Level;
			Free->Voice.Now.Right *= Frame.Level;
			Free->Voice.Now.Pitch *= Frame.Tone;
		}
	}
}

void FGlpCrashSound::Render(float* Out, int32 Frames)
{
	if (!Playing || Frames <= 0)
	{
		return;
	}
	auto Toned = [this](FGlpWorldSound::FHeard To)
	{
		To.Left *= Current.Level;
		To.Right *= Current.Level;
		To.Pitch *= Current.Tone;
		return To;
	};
	for (int32 i = 0; i < Loops; i++)
	{
		// One that begins does not come down from the treble or up from another pitch.
		FGlpWorldSound::FVoice& Voice = Running[i];
		const FGlpWorldSound::FHeard To = Toned(Current.Heard[i]);
		if (FMath::Max(Voice.Now.Left, Voice.Now.Right) < 3e-5f)
		{
			Voice.Now.LowLeft = To.LowLeft;
			Voice.Now.LowRight = To.LowRight;
			Voice.Now.Pitch = To.Pitch;
		}
		else if (FMath::Max(To.Left, To.Right) < 3e-5f)
		{
			// One that ends keeps its colour while it goes.
			FGlpWorldSound::FHeard Ends = Voice.Now;
			Ends.Left = Ends.Right = 0.f;
			FGlpWorldSound::Play(Voice, Ends, Out, Frames);
			continue;
		}
		FGlpWorldSound::Play(Voice, To, Out, Frames);
	}
	for (FRinging& One : Ringing)
	{
		if (!One.Voice.Take)
		{
			continue;
		}
		const int32 Waits = FMath::Min(One.Wait, Frames);
		One.Wait -= Waits;
		if (Waits < Frames)
		{
			FGlpWorldSound::Play(One.Voice, Toned(One.To), Out + 2 * Waits, Frames - Waits);
		}
		if (One.To.Left + One.To.Right <= 0.f && (Waits > 0 || FMath::Max(One.Voice.Now.Left, One.Voice.Now.Right) < 1e-3f))
		{
			One.Voice.Take = nullptr;      // the cut has silenced it
		}
	}
}
