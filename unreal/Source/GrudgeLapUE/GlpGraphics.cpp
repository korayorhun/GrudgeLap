#include "GlpGraphics.h"

#include "HAL/IConsoleManager.h"
#include "Scalability.h"

namespace
{
	/** The engine's quality groups (Engine/Config/BaseScalability.ini), 0 to 4; 3 is what a fresh game stands at. */
	struct FGroups
	{
		int32 Light;         // Lumen's gather: 1 the light one with probes in the world, 2 a coarse screen gather, 3 the full one, 4 twice as fine a side
		int32 Reflections;   // 1 none of Lumen's own (the rough part of its gather and the screen's), 2 at half the size, 3 full, 4 with the glass's front layer
		int32 Shadows;
		int32 Effects;
		int32 Finish;        // the engine's PostProcess and Shading
	};

	const FGroups Groups[GlpGraphics::Count] = { { 1, 2, 1, 2, 2 }, { 2, 2, 2, 3, 3 }, { 3, 3, 3, 3, 3 }, { 4, 4, 4, 4, 4 } };

	/**
	 * What the groups do not reach, for the project's own settings outrank them (DefaultEngine.ini), a value for each preset.
	 * A value below zero is the project's.
	 */
	struct FOwn
	{
		const TCHAR* Name;
		float Values[GlpGraphics::Count];
	};

	const FOwn Own[] = {
		{ TEXT("r.Streaming.PoolSize"), { 1200.f, 1800.f, -1.f, 4000.f } },        // MB of textures
		{ TEXT("r.MaxAnisotropy"), { 8.f, -1.f, -1.f, -1.f } },
		{ TEXT("r.Nanite.MaxPixelsPerEdge"), { 2.f, 1.4f, -1.f, -1.f } },          // how coarse a triangle may get on the screen
		{ TEXT("r.Nanite.Tessellation"), { 0.f, -1.f, -1.f, -1.f } },              // the shoulder's stones as relief; without it its shader paints their shade (road_shaders.py)
	};
}

const TCHAR* GlpGraphics::Name(EGlpGraphics Preset)
{
	static const TCHAR* const Names[Count] = { TEXT("LOW"), TEXT("MEDIUM"), TEXT("HIGH"), TEXT("ULTRA") };
	return Names[FMath::Clamp(static_cast<int32>(Preset), 0, Count - 1)];
}

EGlpGraphics GlpGraphics::Named(const FString& Text, EGlpGraphics Fallback)
{
	for (int32 i = 0; i < Count; i++)
	{
		if (Text.Equals(Name(static_cast<EGlpGraphics>(i)), ESearchCase::IgnoreCase))
		{
			return static_cast<EGlpGraphics>(i);
		}
	}
	return Fallback;
}

int32 GlpGraphics::NextResolution(int32 Percent, int32 Step)
{
	constexpr int32 Number = UE_ARRAY_COUNT(Resolutions);
	int32 At = 0;
	while (At < Number - 1 && Resolutions[At] > Percent)
	{
		At++;
	}
	return Resolutions[(At + Number + Step) % Number];
}

int32 GlpGraphics::FewerPixels(int64 Pixels)
{
	// 2560x1440 has 3.7 million; a window a little over it keeps them all.
	if (Pixels <= 4200000)
	{
		return 100;
	}
	for (const int32 Percent : Resolutions)
	{
		if (Pixels * Percent * Percent <= 38000000000)
		{
			return Percent;
		}
	}
	return Resolutions[UE_ARRAY_COUNT(Resolutions) - 1];
}

const GlpGraphics::FSuit& GlpGraphics::Suit(int32 Step)
{
	static constexpr FSuit Steps[SuitSteps] = {
		{ EGlpGraphics::Ultra, 2, true, false, 2.35f },
		{ EGlpGraphics::High, 2, true, false, 1.44f },
		{ EGlpGraphics::High, 2, false, false, 1.f },
		{ EGlpGraphics::High, 3, false, false, 0.85f },
		{ EGlpGraphics::High, 4, false, false, 0.78f },
		{ EGlpGraphics::High, 2, false, true, 1.f },
		{ EGlpGraphics::High, 3, false, true, 0.85f },
		{ EGlpGraphics::High, 4, false, true, 0.78f },
		{ EGlpGraphics::Medium, 4, false, true, 0.61f },
		{ EGlpGraphics::Low, 4, false, true, 0.54f },
		{ EGlpGraphics::Low, 5, false, true, 0.51f } };
	return Steps[FMath::Clamp(Step, 0, SuitSteps - 1)];
}

float GlpGraphics::Cost(int32 Step, const FCard& Card)
{
	const FSuit& Of = Suit(Step);
	float Share = Of.Share;
	if (Of.bRayReconstruction && !Card.bReconstructs)
	{
		Share /= Suit(SuitBase).Share;
	}
	if (Of.Upscaling == 5 && !Card.bDlss)
	{
		Share = Suit(Step - 1).Share;   // TSR has no such mode: the step before it once more
	}
	if (Of.bFewerPixels)
	{
		// A fifth of so large a picture's time does not go by its pixels (the shadows' pages, the light's scene): 28.9 ms at 2560x2880, 16.2 at two thirds of it a side.
		Share *= 0.2f + 0.8f * FMath::Square(FewerPixels(Card.Pixels) * 0.01f);
	}
	return Share;
}

int32 GlpGraphics::Lighter(int32 Step, const FCard& Card)
{
	for (int32 Next = Step + 1; Next < SuitSteps; Next++)
	{
		if (Cost(Next, Card) < Cost(Step, Card) - 0.01f)
		{
			return Next;
		}
	}
	return INDEX_NONE;
}

int32 GlpGraphics::Finer(float GpuMs, int32 Step, int32 TooSlow, const FCard& Card)
{
	for (int32 Next = TooSlow + 1; Next < Step; Next++)
	{
		if (TooSlow >= 0 && Cost(Next, Card) > Cost(TooSlow, Card) - 0.01f)
		{
			continue;   // for this card and window the same picture as one it has failed at
		}
		const float Dearer = Cost(Next, Card) / Cost(Step, Card);
		if (Dearer > 1.02f && GpuMs * Dearer < SuitEnoughMs)
		{
			return Next;
		}
	}
	return INDEX_NONE;
}

int32 GlpGraphics::Suiting(float GpuMs, const FCard& Card)
{
	constexpr float Plenty = 9.f;
	if (GpuMs <= Plenty)
	{
		return 0;
	}
	const float Plain = GpuMs / Cost(SuitBase, Card);
	int32 Step = SuitBase;
	while (Plain * Cost(Step, Card) > SuitEnoughMs)
	{
		const int32 Next = Lighter(Step, Card);
		if (Next == INDEX_NONE)
		{
			break;
		}
		Step = Next;
	}
	return Step;
}

void GlpGraphics::Apply(EGlpGraphics Preset)
{
	const int32 Choice = FMath::Clamp(static_cast<int32>(Preset), 0, Count - 1);
	const FGroups& Set = Groups[Choice];
	Scalability::FQualityLevels Levels = Scalability::GetQualityLevels();
	Levels.GlobalIlluminationQuality = Set.Light;
	Levels.ReflectionQuality = Set.Reflections;
	Levels.ShadowQuality = Set.Shadows;
	Levels.EffectsQuality = Set.Effects;
	Levels.PostProcessQuality = Set.Finish;
	Levels.ShadingQuality = Set.Finish;
	Scalability::SetQualityLevels(Levels);

	// The project's own values as they were before the first preset touched them.
	static TMap<FString, float> Before;
	for (const FOwn& Variable : Own)
	{
		IConsoleVariable* Found = IConsoleManager::Get().FindConsoleVariable(Variable.Name);
		if (!Found)
		{
			continue;
		}
		const float Project = Before.FindOrAdd(Variable.Name, Found->GetFloat());
		const float Value = Variable.Values[Choice] < 0.f ? Project : Variable.Values[Choice];
		if (Found->GetFloat() != Value)
		{
			// Over the project's value, under a console command's (an automated run's -ExecCmds stays the last word).
			Found->Set(Value, ECVF_SetByCode);
		}
	}
}

int32 GlpGraphics::SelfTest(TArray<FString>& Failures)
{
	int32 Checks = 0;
	auto Check = [&Failures, &Checks](bool bHeld, const TCHAR* What)
	{
		Checks++;
		if (!bHeld)
		{
			Failures.Add(FString::Printf(TEXT("graphics: %s"), What));
		}
	};
	for (int32 i = 0; i < Count; i++)
	{
		const EGlpGraphics Preset = static_cast<EGlpGraphics>(i);
		Check(Named(FString(Name(Preset)).ToLower(), i == 0 ? EGlpGraphics::High : EGlpGraphics::Low) == Preset, TEXT("a preset is found by its name"));
		Check(i == 0 || (Groups[i].Light >= Groups[i - 1].Light && Groups[i].Reflections >= Groups[i - 1].Reflections && Groups[i].Shadows >= Groups[i - 1].Shadows),
			TEXT("a higher preset is no coarser"));
	}
	Check(Named(TEXT("neither"), Default) == Default, TEXT("an unknown name leaves the choice alone"));
	const FCard Rtx{ 1920 * 1080, true, true };
	const FCard Other{ 1920 * 1080, false, false };
	const FCard RtxWide{ 3840 * 2160, true, true };
	Check(Suiting(20.f, Rtx) == SuitBase && Suiting(20.f, Other) == SuitBase && Suit(SuitBase).Preset == Default && Suit(SuitBase).Upscaling == 2 && Suit(SuitBase).bRayReconstruction,
		TEXT("a card that keeps up has the game's own picture"));
	Check(Suit(Suiting(5.f, Rtx)).Preset == EGlpGraphics::Ultra, TEXT("a card with time to spare has the finest"));
	Check(Suit(Suiting(30.f, Rtx)).Upscaling == 2 && !Suit(Suiting(30.f, Rtx)).bRayReconstruction, TEXT("a slower one does without Ray Reconstruction first"));
	Check(Suit(Suiting(25.f, Other)).Preset == Default && Suit(Suiting(25.f, Other)).Upscaling == 3, TEXT("one that never had it renders a smaller share"));
	Check(Suit(Suiting(300.f, Rtx)).Preset == EGlpGraphics::Low && Suit(Suiting(300.f, Rtx)).Upscaling == 5, TEXT("the slowest has the lightest"));
	Check(Suit(Suiting(300.f, Other)).Upscaling == 4, TEXT("a card without DLSS is never given a mode it lacks"));
	Check(!Suit(Suiting(40.f, RtxWide)).bFewerPixels && Suit(Suiting(70.f, RtxWide)).bFewerPixels && Suit(Suiting(70.f, RtxWide)).Preset == Default,
		TEXT("a very large window gives up pixels before the look"));
	// What an RTX 5060 told at 2560x2880 (0.94): 63.1 ms with every pixel, 16.9 at the step this pointed to, 19.1 at the next finer one, where it stays.
	const FCard RtxTall{ 2560 * 2880, true, true };
	const int32 Careful = Suiting(63.1f, RtxTall);
	Check(Suit(Careful).bFewerPixels && Suit(Careful).Preset == Default && Finer(16.9f, Careful, SuitBase, RtxTall) == Careful - 1 && Finer(19.1f, Careful - 1, SuitBase, RtxTall) == INDEX_NONE,
		TEXT("a large window's first guess is put right by one step"));
	// And a card that is far quicker there than the shares foretell.
	const int32 Bolder = Finer(12.f, Careful, SuitBase, RtxTall);
	Check(Bolder != INDEX_NONE && !Suit(Bolder).bFewerPixels && Suit(Bolder).Preset == Default, TEXT("a guess that was too careful is followed by a finer step"));
	Check(Finer(12.f, Careful, Bolder, RtxTall) > Bolder && Finer(12.f, Careful, Careful - 1, RtxTall) == INDEX_NONE, TEXT("a step the card has failed at is not tried again"));
	Check(Finer(22.4f, 2, SuitBase, Rtx) == INDEX_NONE && Finer(22.4f, 4, SuitBase, Rtx) == INDEX_NONE, TEXT("a step that fits stays"));
	for (const FCard& Card : { Rtx, Other, RtxWide })
	{
		int32 Steps = 1;
		for (int32 Step = SuitBase, Next = 0; (Next = Lighter(Step, Card)) != INDEX_NONE; Step = Next)
		{
			Steps++;
			Check(Cost(Next, Card) < Cost(Step, Card) && Suit(Next).Preset <= Suit(Step).Preset, TEXT("every step down is a lighter one"));
		}
		Check(Steps >= 5, TEXT("no card runs out of steps early"));
	}
	Check(FewerPixels(2560 * 1440) == 100 && FewerPixels(3840 * 2160) == 67 && FewerPixels(2560 * 2880) == 67 && FewerPixels(5120 * 2880) == 50, TEXT("only a very large window has fewer pixels"));
	Check(NextResolution(100, 1) == 85 && NextResolution(100, -1) == 50 && NextResolution(50, 1) == 100 && NextResolution(70, 1) == 50, TEXT("the resolutions are a ring"));
	for (const FOwn& Variable : Own)
	{
		Check(Variable.Values[static_cast<int32>(Default)] < 0.f, TEXT("HIGH is the project's own picture"));
		Check(IConsoleManager::Get().FindConsoleVariable(Variable.Name) != nullptr, TEXT("the engine knows the variable"));
	}
	return Checks;
}
