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

GlpGraphics::FSuit GlpGraphics::Suiting(float GpuMs, bool bReconstructs)
{
	// Forty pictures a second on a clear day, so that the rain, the night and the traffic stay over thirty. What each step leaves of the time without Ray Reconstruction
	// was measured on an RTX 5060 at 1080 lines (0.92); Ray Reconstruction puts a quarter on top of it.
	constexpr float Enough = 25.f;
	constexpr float Plenty = 9.f;
	constexpr float Reconstructing = 1.28f;
	struct FStep { EGlpGraphics Preset; int32 Upscaling; float Share; };
	static constexpr FStep Steps[] = { { EGlpGraphics::High, 2, 1.f }, { EGlpGraphics::High, 3, 0.76f }, { EGlpGraphics::High, 4, 0.64f }, { EGlpGraphics::Medium, 4, 0.50f } };
	if (GpuMs <= Plenty)
	{
		return { EGlpGraphics::Ultra, 2, true };
	}
	if (GpuMs <= Enough)
	{
		return { Default, 2, true };
	}
	const float Plain = bReconstructs ? GpuMs / Reconstructing : GpuMs;
	for (const FStep& Step : Steps)
	{
		if (Plain * Step.Share <= Enough)
		{
			return { Step.Preset, Step.Upscaling, false };
		}
	}
	return { EGlpGraphics::Low, 4, false };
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
	Check(Suiting(20.f, true).Preset == Default && Suiting(20.f, true).Upscaling == 2 && Suiting(20.f, true).bRayReconstruction, TEXT("a card that keeps up has the game's own picture"));
	Check(Suiting(5.f, true).Preset == EGlpGraphics::Ultra, TEXT("a card with time to spare has the finest"));
	Check(Suiting(30.f, true).Upscaling == 2 && !Suiting(30.f, true).bRayReconstruction, TEXT("a slower one does without Ray Reconstruction first"));
	Check(Suiting(30.f, false).Preset == Default && Suiting(30.f, false).Upscaling == 3, TEXT("one that never had it renders a smaller share"));
	Check(Suiting(200.f, true).Preset == EGlpGraphics::Low, TEXT("the slowest has the lightest"));
	for (const FOwn& Variable : Own)
	{
		Check(Variable.Values[static_cast<int32>(Default)] < 0.f, TEXT("HIGH is the project's own picture"));
		Check(IConsoleManager::Get().FindConsoleVariable(Variable.Name) != nullptr, TEXT("the engine knows the variable"));
	}
	return Checks;
}
