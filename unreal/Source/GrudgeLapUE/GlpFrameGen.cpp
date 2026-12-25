#include "GlpFrameGen.h"

#include "GlpInstance.h"
#include "HAL/IConsoleManager.h"
#include "Misc/CommandLine.h"
#include "Misc/DelayedAutoRegister.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "RHIGlobals.h"

// Without NVIDIA's plugins (GrudgeLapUE.Build.cs) the game builds and runs, and has nothing to offer here.
#ifndef WITH_GLP_FRAMEGEN
#define WITH_GLP_FRAMEGEN 0
#endif
#if WITH_GLP_FRAMEGEN
#include "StreamlineLibraryDLSSG.h"
#include "StreamlineLibraryReflex.h"
#endif

DEFINE_LOG_CATEGORY_STATIC(LogGlpFrameGen, Log, All);

namespace
{
	const TCHAR* const FrameGenNames[FGlpFrameGen::Count] = { TEXT("OFF"), TEXT("2X"), TEXT("3X"), TEXT("4X"), TEXT("AUTO") };

	/** How long the road has to be back on the screen before pictures are generated again: the first ones after a cut have no movement to go by. */
	constexpr double FrameGenWait = 0.25;

	void SwitchFrameGen(const TCHAR* Name, int32 Value)
	{
		if (IConsoleVariable* Variable = IConsoleManager::Get().FindConsoleVariable(Name))
		{
			// Over the plugin's own value, under a console command's (an automated run's -ExecCmds stays the last word).
			Variable->Set(Value, ECVF_SetByCode);
		}
	}

#if WITH_GLP_FRAMEGEN && IS_MONOLITHIC
	// The one moment for it: the card is known by now, and the plugin's module reads its switch right after. In the editor the game comes later than the plugin, which DefaultEngine.ini leaves out there.
	const FDelayedAutoRegisterHelper Libraries(EDelayedRegisterRunPhase::ShaderTypesReady, []
	{
		FString Settings;
		FFileHelper::LoadFileToString(Settings, *FPaths::Combine(GlpInstance::DataDir(), TEXT("settings.ini")));
		const bool bLoad = FGlpFrameGen::CardModes(GRHIVendorId, GRHIDeviceId) > 1 && FGlpFrameGen::Wanted(FCommandLine::Get(), Settings);
		SwitchFrameGen(TEXT("r.Streamline.InitializePlugin"), bLoad ? 1 : 0);
		if (bLoad)
		{
			// The HUD is told from the road by the alpha in the window's picture. The engine's own choice of format has two bits for it, which NVIDIA advises against; this one has eight.
			SwitchFrameGen(TEXT("r.DefaultBackBufferPixelFormat"), 0);
		}
	});
#endif

#if WITH_GLP_FRAMEGEN
	/** The plugin's name for a mode. AUTO is NVIDIA's choice from frame to frame: as many as fill the screen where card and driver can change it on the way, else 2X or none. */
	EStreamlineDLSSGMode PluginMode(EGlpFrameGen Mode)
	{
		switch (Mode)
		{
		case EGlpFrameGen::Twice:
			return EStreamlineDLSSGMode::On2X;
		case EGlpFrameGen::Thrice:
			return EStreamlineDLSSGMode::On3X;
		case EGlpFrameGen::Fourfold:
			return EStreamlineDLSSGMode::On4X;
		case EGlpFrameGen::Auto:
			return UStreamlineLibraryDLSSG::IsDLSSGModeSupported(EStreamlineDLSSGMode::OnDynamic) ? EStreamlineDLSSGMode::OnDynamic : EStreamlineDLSSGMode::Auto;
		default:
			return EStreamlineDLSSGMode::Off;
		}
	}
#endif
}

const TCHAR* FGlpFrameGen::Name(EGlpFrameGen Mode)
{
	return FrameGenNames[FMath::Clamp(static_cast<int32>(Mode), 0, Count - 1)];
}

EGlpFrameGen FGlpFrameGen::Named(const FString& Text, EGlpFrameGen Fallback)
{
	for (int32 i = 0; i < Count; i++)
	{
		if (Text.Equals(FrameGenNames[i], ESearchCase::IgnoreCase))
		{
			return static_cast<EGlpFrameGen>(i);
		}
	}
	return Fallback;
}

int32 FGlpFrameGen::Pictures(EGlpFrameGen Mode)
{
	return Mode == EGlpFrameGen::Off ? 1 : Mode == EGlpFrameGen::Thrice ? 3 : Mode == EGlpFrameGen::Fourfold ? 4 : 2;
}

int32 FGlpFrameGen::DrawnCap(float Refresh, EGlpFrameGen Mode)
{
	if (Mode == EGlpFrameGen::Off || Mode == EGlpFrameGen::Auto)
	{
		// AUTO generates only for a screen that shows more than MostDrawn, and there this is half its rate or less.
		return FMath::Max(30, FMath::RoundToInt(Refresh / FMath::CeilToFloat(Refresh / MostDrawn)));
	}
	// More pictures than the screen shows would be work for nothing, and tear: rounded down, for one over is over.
	const float Times = static_cast<float>(Pictures(Mode));
	return FMath::Max(30, FMath::FloorToInt(Refresh / FMath::CeilToFloat(Refresh / (MostDrawn * Times)) / Times));
}

uint8 FGlpFrameGen::CardModes(uint32 Vendor, uint32 Device)
{
	// NVIDIA's numbers: the 40 series begins at 0x2600 and has 2X, the 50 series at 0x2B80 and has up to 4X.
	if (Vendor != 0x10DE || Device < 0x2600)
	{
		return 1;
	}
	return Device < 0x2B80 ? 1 << 0 | 1 << 1 | 1 << 4 : (1 << Count) - 1;
}

bool FGlpFrameGen::Wanted(const TCHAR* Switches, const FString& Settings)
{
	// Off-screen runs have no window to put pictures on and time their own frames.
	if (FParse::Param(Switches, TEXT("GlpNoFG")) || FParse::Param(Switches, TEXT("RenderOffScreen")))
	{
		return false;
	}
	if (float Stop = 0.f; FParse::Value(Switches, TEXT("GlpFrameGenTour="), Stop))
	{
		return true;
	}
	FString Mode;
	if (!FParse::Value(Switches, TEXT("GlpFrameGen="), Mode))
	{
		TArray<FString> Lines;
		Settings.ParseIntoArrayLines(Lines);
		for (const FString& Line : Lines)
		{
			if (FString Key, Value; Line.Split(TEXT("="), &Key, &Value) && Key == TEXT("framegen"))
			{
				Mode = Value;
			}
		}
	}
	return Named(Mode, EGlpFrameGen::Off) != EGlpFrameGen::Off;
}

void FGlpFrameGen::Probe()
{
	// Until NVIDIA's libraries are there to be asked, the menu goes by the card's number.
	Offered = CardModes(GRHIVendorId, GRHIDeviceId);
	Bar = Offered > 1 ? EGlpFrameGenBar::NextStart : EGlpFrameGenBar::None;
#if WITH_GLP_FRAMEGEN
	const IConsoleVariable* Loaded = IConsoleManager::Get().FindConsoleVariable(TEXT("r.Streamline.InitializePlugin"));
	if (!Loaded || !Loaded->GetBool())
	{
		UE_LOG(LogGlpFrameGen, Log, TEXT("frame generation and Reflex: NVIDIA's libraries are not loaded in this run (the card: %x, %x)"), GRHIVendorId, GRHIDeviceId);
		return;
	}
	const bool bLeftOut = FParse::Param(FCommandLine::Get(), TEXT("GlpNoFG")) || FParse::Param(FCommandLine::Get(), TEXT("RenderOffScreen"));
	const bool bReflex = UStreamlineLibraryReflex::IsReflexSupported();
	if (bReflex)
	{
		// Said either way: left to itself the plugin has Reflex work wherever it can.
		UStreamlineLibraryReflex::SetReflexMode(bLeftOut ? EStreamlineReflexMode::Off : EStreamlineReflexMode::Enabled);
	}
	if (bLeftOut)
	{
		UE_LOG(LogGlpFrameGen, Log, TEXT("frame generation and Reflex: left out of this run"));
		return;
	}
	const EStreamlineFeatureSupport Answer = UStreamlineLibraryDLSSG::QueryDLSSGSupport();
	FString List;
	if (Answer == EStreamlineFeatureSupport::Supported)
	{
		Bar = EGlpFrameGenBar::None;
		Offered = 1;
		for (int32 i = 1; i < Count; i++)
		{
			if (UStreamlineLibraryDLSSG::IsDLSSGModeSupported(PluginMode(static_cast<EGlpFrameGen>(i))))
			{
				Offered |= 1 << i;
				List += FString(TEXT(" ")) + FrameGenNames[i];
			}
		}
	}
	else
	{
		Bar = Answer == EStreamlineFeatureSupport::NotSupportedHardewareSchedulingDisabled ? EGlpFrameGenBar::Windows : EGlpFrameGenBar::Driver;
	}
	UE_LOG(LogGlpFrameGen, Log, TEXT("frame generation:%s, Reflex %s"), !List.IsEmpty() ? *List : *FString::Printf(TEXT(" none (%s)"), *UEnum::GetValueAsString(Answer)), bReflex ? TEXT("on") : TEXT("not on this card"));
#else
	Offered = 1;
	Bar = EGlpFrameGenBar::None;
#endif
}

void FGlpFrameGen::Choose(EGlpFrameGen Mode)
{
	Choice = Mode;
	// Some hundred megabytes on the card: kept through a pause, so that it ends without a stutter, and given back when the player wants none of it.
	SwitchFrameGen(TEXT("r.Streamline.DLSSG.RetainResourcesWhenOff"), InForce() != EGlpFrameGen::Off ? 1 : 0);
}

void FGlpFrameGen::Step(int32 Direction)
{
	if (Offered <= 1)
	{
		return;   // the card has none: the choice kept stands, for one that has
	}
	int32 Next = static_cast<int32>(Nearest());
	do
	{
		Next = (Next + (Direction < 0 ? Count - 1 : 1)) % Count;
	} while (!Has(static_cast<EGlpFrameGen>(Next)));
	Choose(static_cast<EGlpFrameGen>(Next));
}

EGlpFrameGen FGlpFrameGen::Nearest() const
{
	if (Choice == EGlpFrameGen::Auto)
	{
		return Has(EGlpFrameGen::Auto) ? EGlpFrameGen::Auto : EGlpFrameGen::Off;
	}
	int32 Mode = static_cast<int32>(Choice);
	while (!Has(static_cast<EGlpFrameGen>(Mode)))
	{
		Mode--;
	}
	return static_cast<EGlpFrameGen>(Mode);
}

FString FGlpFrameGen::Line() const
{
	const EGlpFrameGen Mode = Nearest();
	const TCHAR* Yet = Mode == EGlpFrameGen::Off || Bar == EGlpFrameGenBar::None ? TEXT("") : Bar == EGlpFrameGenBar::NextStart ? TEXT("   (NEXT START)")
		: Bar == EGlpFrameGenBar::Windows ? TEXT("   (OFF IN WINDOWS)") : TEXT("   (NEEDS A NEWER DRIVER)");
	return FString::Printf(TEXT("DLSS FRAME GENERATION: %s%s"), Name(Mode), Yet);
}

FString FGlpFrameGen::Advice() const
{
	if (Nearest() == EGlpFrameGen::Off || Bar == EGlpFrameGenBar::None)
	{
		return FString();
	}
	return Bar == EGlpFrameGenBar::NextStart ? TEXT("Frame generation comes on when the game is started again")
		: Bar == EGlpFrameGenBar::Windows ? TEXT("Windows Settings, Display, Graphics: turn on hardware-accelerated GPU scheduling")
		: TEXT("Frame generation needs NVIDIA's latest driver for this card");
}

void FGlpFrameGen::Hold(double Seconds)
{
	RoadSince = -1.0;
	Held = Seconds;
}

EGlpFrameGen FGlpFrameGen::Due(bool bRoad, float Refresh, double Now)
{
	if (!bRoad)
	{
		RoadSince = -1.0;
		return EGlpFrameGen::Off;
	}
	if (RoadSince < 0.0 || Now < RoadSince)
	{
		RoadSince = Now;
	}
	if (Now - RoadSince < FMath::Max(FrameGenWait, Held))
	{
		return EGlpFrameGen::Off;
	}
	Held = 0.0;
	// AUTO leaves a screen alone that the card can fill or nearly fill by itself: half as many drawn pictures would be the worse of the two.
	const EGlpFrameGen Mode = InForce();
	return Mode == EGlpFrameGen::Auto && Refresh <= MostDrawn ? EGlpFrameGen::Off : Mode;
}

void FGlpFrameGen::Tick(bool bRoad, float Refresh, double Now)
{
	const EGlpFrameGen Mode = Due(bRoad, Refresh, Now);
	if (TourSeconds > 0.0 && bRoad && Held <= 0.0 && Now >= TourNext)
	{
		// OFF, the card's modes, OFF again: the card gets warm on the way, and slower.
		if (TourStop >= 0)
		{
			Report(Now);
		}
		do
		{
			TourStop++;
		} while (TourStop < Count && !Has(static_cast<EGlpFrameGen>(TourStop)));
		Choose(TourStop < Count ? static_cast<EGlpFrameGen>(TourStop) : EGlpFrameGen::Off);
		TourNext = TourStop <= Count ? Now + TourSeconds : TNumericLimits<double>::Max();
		CountFrom = Now + 1.0;
		Drawn = 0;
		OnScreen = 0;
		return;
	}
	Ask(Mode, Now);
	if (Now >= CountFrom)
	{
		Drawn++;
		OnScreen += Shown();
	}
}

void FGlpFrameGen::Ask(EGlpFrameGen Mode, double Now)
{
	if (Mode == Asked)
	{
		return;
	}
	if (Asked != EGlpFrameGen::Off && TourSeconds <= 0.0)
	{
		// What the player had, for a report of a picture that was not smooth.
		Report(Now);
	}
#if WITH_GLP_FRAMEGEN
	UStreamlineLibraryDLSSG::SetDLSSGMode(PluginMode(Mode));
#endif
	Asked = Mode;
	// Its first second is not counted: the rates are those it settles at.
	CountFrom = Now + 1.0;
	Drawn = 0;
	OnScreen = 0;
	UE_LOG(LogGlpFrameGen, Log, TEXT("frame generation: %s"), Name(Mode));
}

void FGlpFrameGen::Report(double Now) const
{
	if (const double Seconds = Now - CountFrom; Seconds > 1.0)
	{
		float Delay = 0.f;
#if WITH_GLP_FRAMEGEN
		Delay = UStreamlineLibraryReflex::GetGameToRenderLatencyInMs();
#endif
		UE_LOG(LogGlpFrameGen, Log, TEXT("frame generation: %s for %.1f s, %.1f pictures drawn a second, %.1f on the screen; %.0f ms from the game's step to the drawn picture"),
			Name(Asked), Seconds, Drawn / Seconds, OnScreen / Seconds, Delay);
	}
}

int32 FGlpFrameGen::Shown() const
{
	int32 Frames = 1;
#if WITH_GLP_FRAMEGEN
	if (Asked != EGlpFrameGen::Off)
	{
		float Rate = 0.f;
		UStreamlineLibraryDLSSG::GetDLSSGFrameTiming(Rate, Frames);
	}
#endif
	return FMath::Max(1, Frames);
}

void FGlpFrameGen::Close()
{
	Ask(EGlpFrameGen::Off, FPlatformTime::Seconds());
}

int32 FGlpFrameGen::SelfTest(TArray<FString>& Failures)
{
	int32 Checks = 0;
	auto Check = [&Failures, &Checks](bool bHeld, const TCHAR* What)
	{
		Checks++;
		if (!bHeld)
		{
			Failures.Add(FString::Printf(TEXT("frame generation: %s"), What));
		}
	};
	using E = EGlpFrameGen;
	for (int32 i = 0; i < Count; i++)
	{
		const E Mode = static_cast<E>(i);
		Check(Named(FString(Name(Mode)).ToLower(), i == 0 ? E::Auto : E::Off) == Mode, TEXT("a mode is found by its name"));
	}
	Check(Named(TEXT("7x"), E::Twice) == E::Twice, TEXT("an unknown name leaves the choice alone"));

	// The screens in the shops: the drawn pictures as before without it, and with it never more in all than the screen shows.
	Check(DrawnCap(60.f, E::Off) == 60 && DrawnCap(144.f, E::Off) == 72 && DrawnCap(165.f, E::Off) == 83 && DrawnCap(240.f, E::Off) == 80, TEXT("without it the caps are the game's own"));
	Check(DrawnCap(144.f, E::Twice) == 72 && DrawnCap(144.f, E::Thrice) == 48 && DrawnCap(144.f, E::Fourfold) == 36, TEXT("a 144 Hz screen is filled"));
	Check(DrawnCap(60.f, E::Twice) == 30 && DrawnCap(60.f, E::Fourfold) == 30, TEXT("no fewer than thirty are drawn"));
	for (const float Screen : { 100.f, 120.f, 143.f, 144.f, 165.f, 180.f, 240.f, 280.f, 360.f, 480.f })
	{
		for (const E Mode : { E::Twice, E::Thrice, E::Fourfold })
		{
			const int32 Cap = DrawnCap(Screen, Mode);
			Check(Cap <= MostDrawn && (Cap == 30 || Cap * Pictures(Mode) <= Screen), TEXT("no more pictures than the screen shows"));
		}
		Check(DrawnCap(Screen, E::Auto) * 2 <= Screen + 1.f, TEXT("AUTO has room for two of each picture"));
	}

	// The choice on cards that have less than was chosen: one of the 40 series has 2X and AUTO, an older one nothing.
	FGlpFrameGen Card;
	Card.Offered = 1 << 0 | 1 << 1 | 1 << 4;
	Card.Choice = E::Fourfold;
	Check(Card.InForce() == E::Twice, TEXT("4X comes down to the most the card has"));
	Card.Choice = E::Off;
	Card.Step(1);
	Check(Card.Chosen() == E::Twice, TEXT("OFF steps to 2X"));
	Card.Step(1);
	Check(Card.Chosen() == E::Auto, TEXT("a mode the card has not is stepped over"));
	Card.Step(1);
	Check(Card.Chosen() == E::Off, TEXT("the last mode steps to the first"));
	Card.Step(-1);
	Check(Card.Chosen() == E::Auto && Card.HasLine(), TEXT("and back"));
	FGlpFrameGen Old;
	Old.Choice = E::Auto;
	Check(Old.InForce() == E::Off && !Old.HasLine(), TEXT("an older card has no line and generates nothing"));
	Check(CardModes(0x10DE, 0x2D19) == 0x1F && CardModes(0x10DE, 0x2684) == 0x13, TEXT("a 5060 has all modes, a 4090 has 2X and AUTO"));
	Check(CardModes(0x10DE, 0x2204) == 1 && CardModes(0x1002, 0x744C) == 1 && CardModes(0, 0) == 1, TEXT("a 3090, another maker's card and none at all have only OFF"));

	// NVIDIA's libraries: for the player's choice or a run's switch, and otherwise not.
	Check(!Wanted(TEXT(""), FString()) && !Wanted(TEXT(""), TEXT("fps=1\nframegen=off\nhands=1\n")) && Wanted(TEXT(""), TEXT("fps=1\nframegen=2x\nhands=1\n")), TEXT("the settings' choice decides"));
	Check(Wanted(TEXT("-GlpFrameGen=3x"), FString()) && !Wanted(TEXT("-GlpFrameGen=off"), TEXT("framegen=4x\n")) && Wanted(TEXT("-GlpFrameGenTour=6"), FString()), TEXT("a run's switch goes before them"));
	Check(!Wanted(TEXT("-GlpFrameGen=2x -GlpNoFG"), TEXT("framegen=2x\n")) && !Wanted(TEXT("-RenderOffScreen"), TEXT("framegen=2x\n")), TEXT("left out is left out"));
	FGlpFrameGen Later;
	Later.Offered = 0x1F;
	Later.Bar = EGlpFrameGenBar::NextStart;
	Check(Later.HasLine() && Later.Advice().IsEmpty() && !Later.Line().Contains(TEXT("START")), TEXT("OFF needs no word about the next start"));
	Later.Step(1);
	Check(Later.Chosen() == E::Twice && Later.InForce() == E::Off && Later.Line().Contains(TEXT("2X   (NEXT START)")) && !Later.Advice().IsEmpty(), TEXT("a mode chosen before the libraries are there waits for the next start"));

	// When: only on a moving road, a moment after it is back, later after a new credit, and for AUTO on a screen that has room.
	Check(Card.Due(false, 144.f, 10.0) == E::Off && Card.Due(true, 144.f, 11.0) == E::Off && Card.Due(true, 144.f, 11.3) == E::Auto, TEXT("it comes back a moment after the menu closes"));
	Check(Card.Due(false, 144.f, 11.4) == E::Off && Card.Due(true, 144.f, 11.5) == E::Off, TEXT("it goes at once and waits again"));
	Card.Hold(1.0);
	Check(Card.Due(true, 144.f, 20.0) == E::Off && Card.Due(true, 144.f, 20.9) == E::Off && Card.Due(true, 144.f, 21.0) == E::Auto, TEXT("a new credit is given its time"));
	Check(Card.Due(true, 60.f, 22.0) == E::Off, TEXT("AUTO leaves a 60 Hz screen to the drawn pictures"));
	Card.Choice = E::Twice;
	Check(Card.Due(true, 60.f, 23.0) == E::Twice, TEXT("2X is the player's word on any screen"));
	return Checks;
}
