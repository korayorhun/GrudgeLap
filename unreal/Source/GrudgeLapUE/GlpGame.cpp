#include "GlpGame.h"

#include "Async/Async.h"
#include "Camera/CameraComponent.h"
#include "Components/DirectionalLightComponent.h"
#include "Components/ExponentialHeightFogComponent.h"
#include "Components/SceneCaptureComponent2D.h"
#include "Components/StaticMeshComponent.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Components/SkyAtmosphereComponent.h"
#include "Components/SkyLightComponent.h"
#include "Algo/Find.h"
#include "Components/SpotLightComponent.h"
#include "Components/VolumetricCloudComponent.h"
#include "Engine/DirectionalLight.h"
#include "Engine/SkyLight.h"
#include "Engine/Engine.h"
#include "Engine/GameEngine.h"
#include "Engine/GameViewportClient.h"
#include "Engine/ExponentialHeightFog.h"
#include "Framework/Application/SlateApplication.h"
#include "Engine/PostProcessVolume.h"
#include "Engine/StaticMesh.h"
#include "Engine/TextureCube.h"
#include "Engine/TextureLightProfile.h"
#include "Engine/TextureRenderTarget2D.h"
#include "EngineUtils.h"
#include "ContentStreaming.h"
#include "Engine/Texture2D.h"
#include "Kismet/KismetMaterialLibrary.h"
#include "Materials/MaterialParameterCollection.h"
#include "GameFramework/GameUserSettings.h"
#include "GeneralProjectSettings.h"
#include "GameFramework/PlayerController.h"
#include "HAL/FileManager.h"
#include "HAL/PlatformProcess.h"
#include "GlpAudio.h"
#include "GlpBirds.h"
#include "GlpCarShade.h"
#include "GlpCrash.h"
#include "GlpRoadside.h"
#include "GlpSkyMix.h"
#include "GlpHud.h"
#include "GlpInstance.h"
#include "GlpInstruments.h"
#include "GlpLibrary.h"
#include "GlpMist.h"
#include "GlpSpace.h"
#include "GlpStorm.h"
#include "GlpStructures.h"
#include "GlpTune.h"
#include "HAL/FileManager.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "HAL/PlatformMisc.h"
#include "Misc/App.h"
#include "Misc/CommandLine.h"
#if WITH_GLP_DLSS
#include "DLSSLibrary.h"
#endif
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "RenderUtils.h"
#include "TextureResource.h"
#include "RHIGlobals.h"
#if WITH_EDITOR
#include "ShaderCompiler.h"
#include "AssetCompilingManager.h"
#endif
#include "UnrealClient.h"
#include "Widgets/SWindow.h"

DEFINE_LOG_CATEGORY_STATIC(LogGlpGame, Log, All);

namespace
{
	TAutoConsoleVariable<FString> CVarGlpLook(TEXT("glp.Look"), TEXT(""), TEXT("Values of the hour's look tried in place of the game's own (GlpLook.h, GlpTryLook)."));

	// The driver's eye height over the road and distance behind the centre of gravity, per body style
	// (CarView.BodyStyle.EyeH / EyeZ); the driver sits 0.38 m left of the centre line (CarView.DriverX).
	struct FEyePoint
	{
		float Height;
		float Back;
	};
	const FEyePoint EyePoints[] = { { 0.98f, 0.15f }, { 1.02f, 0.12f }, { 1.14f, 0.42f }, { 1.13f, 0.55f }, { 1.17f, 0.45f },
		{ 1.18f, 0.22f }, { 1.16f, 0.50f }, { 1.17f, 0.48f } };

	// The cars the title screen offers, as the Godot game's line-up (Lineup.cs): the 1970s saloon, the two Bravos and
	// the Leon Cupra drive in the traffic only, at the owner's word of 8 November 2026 (the saloon out of the cars to
	// drive; the Bravos and the Cupra looked "drawn by a child"). Their catalogue indices (VehicleSpec.Catalogue).
	bool IsDrivable(int32 Index)
	{
		return Index != 5 && Index != 9 && Index != 10 && Index != 11;
	}

	void HideTree(AActor* Actor, bool bHidden)
	{
		if (!Actor)
		{
			return;
		}
		Actor->SetActorHiddenInGame(bHidden);
		TArray<AActor*> Children;
		Actor->GetAttachedActors(Children, true, true);
		for (AActor* Child : Children)
		{
			Child->SetActorHiddenInGame(bHidden);
		}
	}

	AActor* Tagged(UWorld* World, const FString& Tag)
	{
		const FName Name(*Tag);
		for (TActorIterator<AActor> It(World); It; ++It)
		{
			if (It->ActorHasTag(Name))
			{
				return *It;
			}
		}
		return nullptr;
	}

	bool Event(const glp_state& State, int32 Event)
	{
		return (State.events & (1u << Event)) != 0;
	}

	// The upscaler's modes as the settings and -GlpUpscaling name them, in AGlpGame::UpscaleChoice's order.
	/** The menu's TRAFFIC line (0.102), by GLP_DENSITY_*, and its words in the settings and on the command line. */
	const TCHAR* const TrafficNames[] = { TEXT("NONE"), TEXT("LIGHT"), TEXT("NORMAL"), TEXT("HEAVY"), TEXT("RUSH HOUR") };
	const TCHAR* const TrafficTags[] = { TEXT("none"), TEXT("light"), TEXT("normal"), TEXT("heavy"), TEXT("rush") };
	int32 TrafficOf(const FString& Tag, int32 Otherwise)
	{
		const int32 Found = MakeArrayView(TrafficTags).IndexOfByPredicate([&Tag](const TCHAR* One) { return Tag.Equals(One, ESearchCase::IgnoreCase); });
		return Found == INDEX_NONE ? Otherwise : Found;
	}

	const TCHAR* const UpscaleTags[] = { TEXT("off"), TEXT("native"), TEXT("quality"), TEXT("balanced"), TEXT("performance"), TEXT("ultra") };

	int32 UpscaleOf(const FString& Tag, int32 Fallback)
	{
		for (int32 i = 0; i < UE_ARRAY_COUNT(UpscaleTags); i++)
		{
			if (Tag.Equals(UpscaleTags[i], ESearchCase::IgnoreCase))
			{
				return i;
			}
		}
		return Fallback;
	}

	/**
	 * A car's beams by its era (0.77), linear: halogen (the Godot version's sRGB 1, 0.95, 0.86), xenon on the 2000s and
	 * 2010s saloons and the 458, LED on the McLaren, the Leon Cupra and the BRZ (catalogue indices, VehicleSpec.Catalogue).
	 */
	FLinearColor BeamColour(int32 Catalogue)
	{
		switch (Catalogue)
		{
		case 1:
		case 11:
		case 12:
			return FLinearColor::FromSRGBColor(FColor(235, 245, 255));
		case 7:
		case 8:
			return FLinearColor::FromSRGBColor(FColor(245, 250, 255));
		default:
			return FLinearColor::FromSRGBColor(FColor(255, 242, 219));
		}
	}
}

AGlpGame::AGlpGame()
{
	PrimaryActorTick.bCanEverTick = true;
	PrimaryActorTick.TickGroup = TG_PrePhysics;
	Camera = CreateDefaultSubobject<UCameraComponent>(TEXT("Camera"));
	RootComponent = Camera;
	Camera->SetConstraintAspectRatio(false);
	Audio = CreateDefaultSubobject<UGlpAudio>(TEXT("Audio"));
	Audio->SetupAttachment(Camera);
}

void AGlpGame::ProbeUpscaler()
{
#if WITH_GLP_DLSS
	// DLSS needs an RTX card and a driver that knows this DLSS; its Ray Reconstruction (0.74) hardware ray tracing as
	// well. -GlpNoRR leaves Ray Reconstruction out of a run, for a comparison with the engine's own denoisers.
	bDlss = UDLSSLibrary::IsDLSSSupported();
	bDlssRR = bDlss && UDLSSLibrary::IsDLSSRRSupported() && UDLSSLibrary::IsRayTracingAvailable() && !FParse::Param(FCommandLine::Get(), TEXT("GlpNoRR"));
	UE_LOG(LogGlpGame, Log, TEXT("upscaler: DLSS %s, Ray Reconstruction %s (supported %d, ray tracing %d)"), bDlss ? TEXT("available") : TEXT("not available"),
		bDlssRR ? TEXT("available") : TEXT("not available"), UDLSSLibrary::IsDLSSRRSupported() ? 1 : 0, UDLSSLibrary::IsRayTracingAvailable() ? 1 : 0);
#endif
	FrameGen.Probe();
}

FIntPoint AGlpGame::WindowSize() const
{
	FVector2D Size(0.0, 0.0);
	if (GEngine && GEngine->GameViewport)
	{
		GEngine->GameViewport->GetViewportSize(Size);
	}
	return FIntPoint(FMath::RoundToInt32(Size.X), FMath::RoundToInt32(Size.Y));
}

/** The picture's share of the window a side, per cent. The one the card's timing chose for a very large window is not a small one's (F11), which can have all its pixels; the player's own stays. */
int32 AGlpGame::ShareNow() const
{
	const FIntPoint Window = WindowSize();
	return SuitedFor.X > 0 ? FMath::Max(ResolutionShare, GlpGraphics::FewerPixels(static_cast<int64>(Window.X) * Window.Y)) : ResolutionShare;
}

FIntPoint AGlpGame::PictureSize() const
{
	const FIntPoint Window = WindowSize();
	const float Share = ShareNow() * 0.01f;
	return FIntPoint(FMath::CeilToInt32(Window.X * Share), FMath::CeilToInt32(Window.Y * Share));
}

void AGlpGame::ApplyUpscaling()
{
	UpscaledFor = WindowSize();
	const FIntPoint Picture = PictureSize();
	// The share of the window's width and height that is rendered, per cent; the upscaler makes the window's picture of
	// it. TSR's are the game's own: 75 % is the share every picture since 0.44 was judged at (DefaultEngine.ini).
	static const float TsrPercent[] = { 75.f, 100.f, 75.f, 62.f, 50.f, 50.f };
	const int32 Choice = FMath::Clamp(UpscaleChoice, bDlss ? 0 : 1, bDlss ? 5 : 4);
	float Percent = TsrPercent[Choice];
	bool bReconstruct = false;
#if WITH_GLP_DLSS
	if (bDlss)
	{
		// OFF hands the upscaling back to TSR, at the 75 % it has on any other card.
		const bool bOn = Choice != 0;
		UDLSSLibrary::EnableDLSS(bOn);
		if (bOn)
		{
			static const UDLSSMode Modes[] = { UDLSSMode::Off, UDLSSMode::DLAA, UDLSSMode::Quality, UDLSSMode::Balanced, UDLSSMode::Performance, UDLSSMode::UltraPerformance };
			const FVector2D Screen = Picture.X > 0 ? FVector2D(Picture) : FVector2D(1920.0, 1080.0);
			bool bSupported = false;
			bool bFixed = false;
			float Optimal = 0.f, Lowest = 0.f, Highest = 0.f, Sharpness = 0.f;
			UDLSSLibrary::GetDLSSModeInformation(Modes[Choice], Screen, bSupported, Optimal, bFixed, Lowest, Highest, Sharpness);
			if (bSupported && Optimal > 0.f)
			{
				// The plugin picks its mode by the share rendered. QUALITY keeps the game's 75 %, which lies inside that
				// mode's range and above NVIDIA's own 67 %: the picture the game has had on an RTX card since 0.44.
				Percent = Choice == 2 ? FMath::Clamp(75.f, Lowest, Highest) : Optimal;
			}
		}
		// Ray Reconstruction (0.74): one trained denoiser in the place of Lumen's reflection denoisers and the shadow
		// denoiser, which keeps the hit-lit reflections sharp where those smeared them. The plugin's switch turns those
		// denoisers off and on itself; the bilateral filter of Lumen's reflections is NVIDIA's further recommendation
		// (safe to change at run time since 5.4) and goes back to what it was with Ray Reconstruction off.
		bReconstruct = bOn && bDlssRR && bRayReconstruction;
		UDLSSLibrary::EnableDLSSRR(bReconstruct);
		// The network without Ray Reconstruction (0.94). By itself DLSS takes K for DLAA, QUALITY and BALANCED, M for
		// PERFORMANCE and L for ULTRA PERFORMANCE. M made PERFORMANCE nearly as dear as BALANCED: from the seat an RTX 5060
		// took 27.0 ms against 28.8 at 2560x2880 and 13.9 against 14.1 at 1920x1080. With K it takes 25.4 and 13.0, and in
		// motion only a far fence is a little more ragged. ULTRA PERFORMANCE keeps L, for there K loses that fence. An RTX 20
		// or 30 has K there too: M and L reckon in eight-bit floats, for which it has no hardware (not measured on one).
		if (IConsoleVariable* Network = IConsoleManager::Get().FindConsoleVariable(TEXT("r.NGX.DLSS.Preset")))
		{
			const bool bOldCard = GRHIAdapterName.Contains(TEXT("GeForce RTX 20")) || GRHIAdapterName.Contains(TEXT("GeForce RTX 30"));
			Network->Set(Choice == 4 || (Choice == 5 && bOldCard) ? 11 : 0, ECVF_SetByCode);   // 11 is K, 0 the mode's own
		}
		if (IConsoleVariable* Bilateral = IConsoleManager::Get().FindConsoleVariable(TEXT("r.Lumen.Reflections.BilateralFilter")))
		{
			if (BilateralBefore < 0)
			{
				BilateralBefore = Bilateral->GetInt();
			}
			Bilateral->Set(bReconstruct ? 0 : BilateralBefore, ECVF_SetByGameSetting);
		}
	}
#endif
	if (IConsoleVariable* Whole = IConsoleManager::Get().FindConsoleVariable(TEXT("r.SecondaryScreenPercentage.GameViewport")))
	{
		Whole->Set(static_cast<float>(ShareNow()), ECVF_SetByCode);
	}
	if (IConsoleVariable* Share = IConsoleManager::Get().FindConsoleVariable(TEXT("r.ScreenPercentage")))
	{
		// Over the project's own value, under a console command's (an automated run's -ExecCmds stays the last word).
		Share->Set(Percent, ECVF_SetByCode);
	}
	UE_LOG(LogGlpGame, Log, TEXT("upscaler: %s, %.0f %% a side of a picture of %dx%d in a window of %dx%d, Ray Reconstruction %s"), *UpscalingLine(), Percent, Picture.X, Picture.Y, UpscaledFor.X, UpscaledFor.Y,
		bReconstruct ? TEXT("on") : TEXT("off"));
}

void AGlpGame::StepUpscaling(int32 Direction)
{
	// A card without DLSS has no OFF (TSR is its upscaler) and no ULTRA PERFORMANCE (a third a side is DLSS's alone).
	const int32 First = bDlss ? 0 : 1;
	const int32 Count = (bDlss ? 5 : 4) - First + 1;
	UpscaleChoice = First + (FMath::Clamp(UpscaleChoice, First, First + Count - 1) - First + (Direction < 0 ? Count - 1 : 1)) % Count;
	OwnPicture();
	ApplyUpscaling();
	SaveSettings();
}

FString AGlpGame::UpscalingLine() const
{
	static const TCHAR* const Names[] = { TEXT("OFF"), TEXT("DLAA"), TEXT("QUALITY"), TEXT("BALANCED"), TEXT("PERFORMANCE"), TEXT("ULTRA PERFORMANCE") };
	const int32 Choice = FMath::Clamp(UpscaleChoice, bDlss ? 0 : 1, bDlss ? 5 : 4);
	if (bDlss)
	{
		return FString::Printf(TEXT("DLSS: %s"), Names[Choice]);
	}
	return FString::Printf(TEXT("UPSCALING: TSR %s"), Choice == 1 ? TEXT("NATIVE") : Names[Choice]);
}

void AGlpGame::BeginPlay()
{
	Super::BeginPlay();
	// Movie Render Queue renders the level under its own game mode with the sequences' cameras; the game stays out.
	if (!GetWorld()->GetAuthGameMode<AGlpGameMode>())
	{
		SetActorTickEnabled(false);
		return;
	}
	Library = FGlpLibrary::Get();
	if (!Library)
	{
		return;
	}

	if (FParse::Param(FCommandLine::Get(), TEXT("GlpFocus")))
	{
		// A check in a window that must not take the keyboard: held at the player's frame rate, not at the background's.
		FApp::SetHasFocusFunction([] { return true; });
	}
	// On a screen the game holds its own frame rate (ApplyFrameCap); the off-screen automation runs set theirs.
	bFrameCap = GEngine && !FParse::Param(FCommandLine::Get(), TEXT("RenderOffScreen"));
	if (bFrameCap)
	{
		FrameCapBefore = GEngine->GetMaxFPS();
		ApplyFrameCap();
	}
	// The packaged game is the engine's Development build: its warnings are for the log, not for the player's screen.
	GAreScreenMessagesEnabled = false;
	// The road and the ground stand in a light channel of their own beside the world's, for the tail lamps' red, which must not light the car it comes out of (FGlpCarView::BuildLamps, 0.93).
	int32 Underfoot = 0;
	for (AActor* Actor : TActorRange<AActor>(GetWorld()))
	{
		Actor->ForEachComponent<UStaticMeshComponent>(false, [&Underfoot](UStaticMeshComponent* Mesh)
		{
			UMaterialInterface* Worn = Mesh->GetStaticMesh() ? Mesh->GetMaterial(0) : nullptr;
			if (const FString Of = Worn ? GetNameSafe(Worn->GetBaseMaterial()) : FString(); Of.StartsWith(TEXT("M_Road")) || Of == TEXT("M_GroundWorld"))
			{
				Mesh->SetLightingChannels(true, false, true);
				Underfoot++;
			}
		});
	}
	UE_LOG(LogGlpGame, Log, TEXT("%d pieces of road and ground take the tail lamps' light"), Underfoot);
	ProbeUpscaler();
	bAttract = FParse::Param(FCommandLine::Get(), TEXT("GlpAttract"));
	// What the earlier versions kept comes over before anything is read (0.78), and what the Godot game left in the
	// game's own folder goes.
	GlpInstance::Import();
	GlpInstance::Tidy();
	LoadScores();
	if (FString Busy; FParse::Value(FCommandLine::Get(), TEXT("GlpTraffic="), Busy))
	{
		FixedTraffic = TrafficOf(Busy, -1);
		if (FixedTraffic < 0)
		{
			UE_LOG(LogGlpGame, Warning, TEXT("-GlpTraffic=%s: none, light, normal, heavy or rush wanted; the player's choice stands"), *Busy);
		}
	}
	if (FParse::Param(FCommandLine::Get(), TEXT("GlpNoTraffic")))
	{
		FixedTraffic = 0;
	}
	bSpeedRoute = FParse::Param(FCommandLine::Get(), TEXT("GlpSpeedRoute"));
	FParse::Value(FCommandLine::Get(), TEXT("GlpWeather="), FixedWeather);
	// The hour for automated runs (0.77), by the Godot version's --light= names. Not -GlpTime: Godot's --time= is the
	// credit's clock, not the hour.
	if (FString Light; FParse::Value(FCommandLine::Get(), TEXT("GlpLight="), Light))
	{
		FixedLight = GlpLook::ParseChoice(Light);
		if (FixedLight < 0)
		{
			UE_LOG(LogGlpGame, Warning, TEXT("-GlpLight=%s: day, sunrise, dusk, night or random wanted; the player's choice stands"), *Light);
		}
	}
	// An hour by the clock, and how fast it goes (0.101).
	if (FString Text; FParse::Value(FCommandLine::Get(), TEXT("GlpClock="), Text))
	{
		FixedClock = static_cast<float>(GlpDaylight::Parse(Text));
		if (FixedClock < 0.f)
		{
			UE_LOG(LogGlpGame, Warning, TEXT("-GlpClock=%s: an hour from 0:00 to 23:59 wanted; the player's choice stands"), *Text);
		}
	}
	FParse::Value(FCommandLine::Get(), TEXT("GlpPace="), FixedPace);
	// The clear day has several photographed skies (0.96): the first of a player's evening is drawn by lot, an automated run has the first of them or the one it names.
	if (!FParse::Value(FCommandLine::Get(), TEXT("GlpSky="), SkyTurn) && FixedLight < 0 && FixedClock < 0.f)
	{
		SkyTurn = FMath::RandRange(0, 1023);
	}
	// MegaLights for the night's lamps (0.77): the night's score of lights at a flat cost, the yards' lamps with ray-traced
	// shadows, where the classic path pays for each light and each shadow. It needs hardware ray tracing (this engine does
	// not allow its software tracing); without it, or with -GlpNoMegaLights for a comparison, the lamps take the classic
	// path and only the player's two beams cast shadows, as in Godot.
	bMegaLightsAvailable = IsRayTracingEnabled() && !FParse::Param(FCommandLine::Get(), TEXT("GlpNoMegaLights"));
	if (FString Text; FParse::Value(FCommandLine::Get(), TEXT("GlpCamera="), Text, false))
	{
		// The Godot version's --camera= (Bootstrap): an eye and a point looked at in simulation metres, and a vertical
		// field of view (50 by default).
		const TArray<double> V = GlpSpace::Numbers(Text);
		if (V.Num() >= 6)
		{
			FGlpShot Shot;
			Shot.Location = GlpSpace::SimToUnreal(FVector(V[0], V[1], V[2]));
			Shot.Rotation = FRotationMatrix::MakeFromXZ(GlpSpace::SimToUnreal(FVector(V[3], V[4], V[5])) - Shot.Location, FVector::UpVector).ToQuat();
			Shot.HorizontalFov = GlpSpace::HorizontalFov(V.Num() > 6 ? static_cast<float>(V[6]) : 50.f);
			FixedCamera = Shot;
		}
		else
		{
			UE_LOG(LogGlpGame, Warning, TEXT("-GlpCamera=%s: six or seven numbers wanted"), *Text);
		}
	}
	if (FString Text; FParse::Value(FCommandLine::Get(), TEXT("GlpOrbit="), Text, false))
	{
		const TArray<double> V = GlpSpace::Numbers(Text);
		if (V.Num() == 3)
		{
			Orbit = FVector(V[0], V[1], V[2]);
		}
	}
	if (FString Text; FParse::Value(FCommandLine::Get(), TEXT("GlpRainAir="), Text, false))
	{
		const TArray<double> V = GlpSpace::Numbers(Text);
		if (V.Num() == 2)
		{
			RainAir = FVector2f(static_cast<float>(V[0]), static_cast<float>(V[1]));
		}
	}
	if (FString Text; FParse::Value(FCommandLine::Get(), TEXT("GlpMirror="), Text, false))
	{
		if (const TArray<double> V = GlpSpace::Numbers(Text); V.Num() == 3)
		{
			MirrorSize = FIntPoint(FMath::Clamp(static_cast<int32>(V[0]), 64, 4096), FMath::Clamp(static_cast<int32>(V[1]), 32, 2048));
			MirrorEvery = static_cast<uint32>(FMath::Max(V[2], 1.0));
			bMirrorFixed = true;
		}
	}
	// The driver's seat (0.78, see the class comment).
	FParse::Value(FCommandLine::Get(), TEXT("GlpFov="), FixedFov);
	FParse::Value(FCommandLine::Get(), TEXT("GlpDrop="), FixedDrop);
	FParse::Value(FCommandLine::Get(), TEXT("GlpCockpit="), CockpitText, false);
	if (FString File; FParse::Value(FCommandLine::Get(), TEXT("GlpCockpits="), File, false))
	{
		CockpitFile = GlpCockpits::Load(File);
		UE_LOG(LogGlpGame, Log, TEXT("-GlpCockpits: %d seat(s) read from %s"), CockpitFile.Num(), *File);
	}
	if (FString Text; FParse::Value(FCommandLine::Get(), TEXT("GlpLocal="), Text, false))
	{
		const TArray<double> V = GlpSpace::Numbers(Text);
		if (V.Num() >= 2)
		{
			CabinShadow = static_cast<float>(V[0]);
			CabinHighlight = static_cast<float>(V[1]);
			CabinDetail = V.Num() > 2 ? static_cast<float>(V[2]) : CabinDetail;
			LocalBlend = V.Num() > 3 ? static_cast<float>(V[3]) : LocalBlend;
		}
	}
	FParse::Value(FCommandLine::Get(), TEXT("GlpCabinEv="), CabinEv);
	FParse::Value(FCommandLine::Get(), TEXT("GlpCabinFill="), CabinFill);
	FParse::Value(FCommandLine::Get(), TEXT("GlpLeafLight="), LeafLightTry);
	FParse::Value(FCommandLine::Get(), TEXT("GlpTour="), TourSeconds);
	if (FString File; FParse::Value(FCommandLine::Get(), TEXT("GlpStills="), File, false))
	{
		Stills = GlpStills::Load(File);
		FParse::Value(FCommandLine::Get(), TEXT("GlpStillsSettle="), StillSettle);
		if (!FParse::Value(FCommandLine::Get(), TEXT("GlpStillsOut="), StillsFolder, false))
		{
			StillsFolder = FPaths::Combine(FPaths::ProjectSavedDir(), TEXT("Screenshots"), TEXT("Glp"));
		}
	}
	// The windows' glass from the seat: by the level's soft reference (cooked with the game); a level built before 0.78
	// has none and the windows keep their glass.
	if (UMaterialInterface* Glass = InsideGlassMaterial.LoadSynchronous())
	{
		InsideGlass = UMaterialInstanceDynamic::Create(Glass, this);
	}
	else
	{
		UE_LOG(LogGlpGame, Warning, TEXT("no glass for the seat (M_GlassInside): build the level again with this module"));
	}
	// The glass's picture from the seat (0.80, SyncWindscreen): by the level's soft reference too; a level built before
	// 0.80 has none and the glass stays clear.
	GlassPane = GlassPaneMaterial.LoadSynchronous();
	if (UMaterialInterface* Picture = WindscreenMaterial.LoadSynchronous(); Picture && GlassPane)
	{
		Windscreen = UMaterialInstanceDynamic::Create(Picture, this);
		// Where the glass is, the picture reads from the custom depth and its stencil (FGlpCarView::MarkGlass): the pass
		// is wanted with its stencil, and drawn without the upscaler's jitter. The scene's own depth is the upscaler's
		// input, moved by a part of a pixel every frame: read from it, the glass's edge along the dashboard, the pillars
		// and the mirror stood half a pixel off from frame to frame however the jitter was taken out of the reading
		// (measured: 0.8 to 1.0 pixels of unrest over eight frames, 1.3 to 1.5 without the correction), and flickered.
		// Both are the project's own settings (Config/DefaultEngine.ini), so the engine starts with them. They are only
		// set here where a project's settings lack them: a change of r.CustomDepth has the engine flush the renderer
		// and register every component of the world anew (SceneUtils.cpp OnCustomDepthChanged), which a start need
		// not pay for.
		const TPair<const TCHAR*, int32> Wanted[] = { { TEXT("r.CustomDepth"), 3 }, { TEXT("r.CustomDepthTemporalAAJitter"), 0 } };
		for (const TPair<const TCHAR*, int32>& Variable : Wanted)
		{
			if (IConsoleVariable* Found = IConsoleManager::Get().FindConsoleVariable(Variable.Key); Found && Found->GetInt() != Variable.Value)
			{
				UE_LOG(LogGlpGame, Warning, TEXT("%s was %d: set to %d for the glass's picture (it belongs in DefaultEngine.ini)"), Variable.Key, Found->GetInt(), Variable.Value);
				Found->Set(Variable.Value, ECVF_SetByCode);
			}
		}
	}
	else
	{
		UE_LOG(LogGlpGame, Warning, TEXT("no picture on the glass (M_Windscreen, M_Pane): build the level again with this module"));
	}
	FGlpCarShade::Adopt(*GetWorld());
	if (UMaterialInterface* Lens = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/World/Lens/Materials/M_DashLens.M_DashLens"), nullptr, LOAD_NoWarn | LOAD_Quiet))
	{
		DashLens.Reset(UMaterialInstanceDynamic::Create(Lens, this));
	}
	else
	{
		UE_LOG(LogGlpGame, Warning, TEXT("no dash camera's lens (M_DashLens): dress the level's step look again"));
	}
	if (FString Text; FParse::Value(FCommandLine::Get(), TEXT("GlpWindscreen="), Text, false))
	{
		const TArray<double> V = GlpSpace::Numbers(Text);
		if (V.Num() == 1 && V[0] == 0.0)
		{
			bGlassPicture = false;
		}
		for (int32 i = 0; i < V.Num() && i < 3 && V.Num() > 1; i++)
		{
			GlassTune[i] = static_cast<float>(V[i]);
		}
	}
	// The cameras outside the car stay over the ground (0.78): the level has no collision to trace, the core knows its
	// terrain. Unreal's (x, y) is the simulation's (x, -z) in centimetres (GlpSpace).
	Rig.Ground = [this](const FVector& Point) -> TOptional<double>
	{
		float Height = 0.f;
		if (!Session || !Library || Library->GroundHeight(Session, static_cast<float>(Point.X / 100.0), static_cast<float>(-Point.Y / 100.0), &Height) != 0)
		{
			return {};
		}
		return Height * 100.0;
	};
	FParse::Value(FCommandLine::Get(), TEXT("GlpDropTune="), DropTest);
	if (GEngine && GEngine->GameViewport)
	{
		TuneCatcher = GlpTune::Catcher([this](const FString& File) { TakeTune(File); });
		TuneCatcher->SetVisibility(EVisibility::HitTestInvisible);
		GEngine->GameViewport->AddViewportWidgetContent(TuneCatcher.ToSharedRef(), 100);
	}
	FString Shots;
	if (FParse::Value(FCommandLine::Get(), TEXT("GlpShots="), Shots, false))
	{
		// "4+9+16" as well as "4,9,16": cmd splits batch arguments at commas.
		TArray<FString> Parts;
		const TCHAR* Separators[] = { TEXT(","), TEXT("+") };
		Shots.ParseIntoArray(Parts, Separators, UE_ARRAY_COUNT(Separators));
		for (const FString& Part : Parts)
		{
			ShotTimes.Add(FCString::Atof(*Part));
		}
		ShotTimes.Sort();
	}
	FParse::Value(FCommandLine::Get(), TEXT("GlpQuitAfter="), QuitAfter);
	bClockFromStart = FParse::Param(FCommandLine::Get(), TEXT("GlpTitleShots"));
	bSaveBest = FParse::Param(FCommandLine::Get(), TEXT("GlpSaveBest"));
	bHold = FParse::Param(FCommandLine::Get(), TEXT("GlpHold"));
	// The attract-mode driver changes gear itself, as in the Godot version (Bootstrap._attractMode, --auto).
	AttractGearbox = FParse::Param(FCommandLine::Get(), TEXT("GlpAuto")) ? GLP_AUTOMATIC : GLP_MANUAL_AUTO_CLUTCH;

	// The imported car of each catalogue entry: GLP.Car for the first, GLP.Car1 and so on for the others.
	const int32 CarCount = Library->CarCount();
	Cars.SetNum(CarCount);
	for (int32 i = 0; i < CarCount; i++)
	{
		Cars[i] = FGlpCarView::FromLevel(GetWorld(), FName(i == 0 ? FString(TEXT("GLP.Car")) : FString::Printf(TEXT("GLP.Car%d"), i)));
		CarNames.Add(Library->CarName(i));
		// For the showroom and the title screen (0.79): what they print about each car, and the car's measures to stand
		// it on the road without a session.
		Library->CarSpec(i, &Specs.AddDefaulted_GetRef());
		for (int32 Line = 0; Line < UE_ARRAY_COUNT(Facts); Line++)
		{
			Facts[Line].Add(Library->CarFacts(i, Line));
		}
	}
	// The traffic's truck and school bus (0.92), which nobody drives; the level keeps them out of sight.
	Heavies[0] = FGlpCarView::FromLevel(GetWorld(), TEXT("GLP.Truck"));
	Heavies[1] = FGlpCarView::FromLevel(GetWorld(), TEXT("GLP.Bus"));
	for (const TUniquePtr<FGlpCarView>& Heavy : Heavies)
	{
		if (Heavy && FixedTraffic != 0)
		{
			Heavy->SetVisible(false);   // a level made for pictures of them stands them on the road
		}
	}
	Paints.Reset(CarCount);
	Worn.Init(FGlpPaintChoice(), CarCount);
	if (!Cars.IsValidIndex(0) || !Cars[0])
	{
		UE_LOG(LogGlpGame, Error, TEXT("no actor tagged GLP.Car: the level was not built by Scripts/build_scene.py"));
		return;
	}
	for (int32 i = 0;; i++)
	{
		AActor* Car = Tagged(GetWorld(), FString::Printf(TEXT("GLP.Train%d"), i));
		if (!Car)
		{
			break;
		}
		TrainCars.Add(Car);
	}
	// The night's lamps (0.77): their assets by the level's soft references (cooked with the game), held while it runs.
	LampAssets.Glow = LampGlowMaterial.LoadSynchronous();
	LampAssets.LowBeam = LowBeamProfile.LoadSynchronous();
	LampAssets.Plane = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Plane.Plane"));
	NightAssets = { LampAssets.Glow, LampAssets.LowBeam, LampAssets.Plane };
	NightCollection = LoadObject<UMaterialParameterCollection>(nullptr, TEXT("/Game/GrudgeLap/Materials/MPC_Night.MPC_Night"));
	CarCollection = LoadObject<UMaterialParameterCollection>(nullptr, TEXT("/Game/World/Cover/Materials/MPC_Car.MPC_Car"), nullptr, LOAD_NoWarn | LOAD_Quiet);
	NightAssets.Add(CarCollection);
	if (!LampAssets.Glow || !LampAssets.LowBeam || !NightCollection)
	{
		UE_LOG(LogGlpGame, Warning, TEXT("night assets missing (glow %d, low beam %d, MPC_Night %d): build the level again with this module"),
			LampAssets.Glow ? 1 : 0, LampAssets.LowBeam ? 1 : 0, NightCollection ? 1 : 0);
	}
	// -GlpRainGain=<x> (0.77): the share of a rain streak the beams light (MPC_Night's RainGain, Scripts/build_scene.py
	// RAIN_GAIN), for checks.
	if (float RainGain = 0.f; NightCollection && FParse::Value(FCommandLine::Get(), TEXT("GlpRainGain="), RainGain))
	{
		UKismetMaterialLibrary::SetScalarParameterValue(GetWorld(), NightCollection, TEXT("RainGain"), RainGain);
	}
	// The stars (0.77): one instance, added to the look on a clear night (ApplyWeather); -GlpStarGain=<x> sets their gain for
	// checks (the material's 10; 1 is the catalogue's own brightness).
	if (UMaterialInterface* Stars = NightSkyMaterial.LoadSynchronous())
	{
		NightStars = UMaterialInstanceDynamic::Create(Stars, this);
		if (float StarGain = 1.f; FParse::Value(FCommandLine::Get(), TEXT("GlpStarGain="), StarGain))
		{
			NightStars->SetScalarParameterValue(TEXT("StarGain"), StarGain);
		}
	}
	BuildNightLamps();
	// The motion blur reads the picture between its pixels, not at them: with the samples no longer scattered (Config/DefaultEngine.ini, r.MotionBlurSeparable) a moving
	// edge is a smooth ramp instead of a comb (0.92). The engine takes this one from code alone.
	if (IConsoleVariable* Between = IConsoleManager::Get().FindConsoleVariable(TEXT("r.MotionBlurFiltering")))
	{
		Between->Set(1, ECVF_SetByCode);
	}

	Instruments = NewObject<UGlpInstruments>(this);
	Instruments->Create(this);
	Gauges = MakeShared<FGlpGauges>();
	Mirror = NewObject<USceneCaptureComponent2D>(this, TEXT("Mirror"));
	Mirror->bCaptureEveryFrame = false;
	Mirror->bCaptureOnMovement = false;
	// It keeps what it saw last, so that the engine leaves out what is hidden behind the hills and the trees (0.94: 1.3 ms of each of its pictures by day, 2 at 2560x2880).
	Mirror->bAlwaysPersistRenderingState = true;
	Mirror->RegisterComponent();

	// The tyre marks (0.76): unit planes in world space, stretched along each strip.
	Skids = NewObject<UInstancedStaticMeshComponent>(this, TEXT("Skids"));
	Skids->SetStaticMesh(LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Plane.Plane")));
	if (UMaterialInterface* SkidBase = SkidMaterial.LoadSynchronous())
	{
		Skids->SetMaterial(0, SkidBase);
	}
	Skids->SetCastShadow(false);
	Skids->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	// Drawn before every other translucent surface: a modulating strip drawn after the smoke or a window would darken
	// them too (the rear-view mirror's capture showed it).
	Skids->TranslucencySortPriority = -2;
	Skids->SetNumCustomDataFloats(4);   // the mark's strength at the strip's two ends, then the metres marked (M_SkidMark)
	Skids->SetUsingAbsoluteLocation(true);
	Skids->SetUsingAbsoluteRotation(true);
	Skids->SetUsingAbsoluteScale(true);
	Skids->SetupAttachment(GetRootComponent());
	Skids->RegisterComponent();
	Skids->SetWorldTransform(FTransform::Identity);

	// The wheels' dust, tyre smoke and spray (0.76): the ring of puffs, all hidden until a wheel throws one. Not in the
	// ray tracing scene nor the sky's capture: a puff faces the eye and would show as a flat card in a reflection. As
	// one primitive the puffs sort by the box of all of them: they are put after the car's glass from outside (the
	// young smoke lies between the camera and the car) and before it from the seat (SyncViews).
	Puffs = NewObject<UInstancedStaticMeshComponent>(this, TEXT("Puffs"));
	Puffs->SetStaticMesh(LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Plane.Plane")));
	if (UMaterialInterface* PuffBase = PuffMaterial.LoadSynchronous())
	{
		Puffs->SetMaterial(0, PuffBase);
	}
	Puffs->SetCastShadow(false);
	Puffs->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Puffs->TranslucencySortPriority = 1;
	Puffs->bVisibleInRayTracing = false;
	Puffs->bVisibleInRealTimeSkyCaptures = false;
	Puffs->bVisibleInReflectionCaptures = false;
	Puffs->bAffectDynamicIndirectLighting = false;
	Puffs->bAffectDistanceFieldLighting = false;
	Puffs->SetUsingAbsoluteLocation(true);
	Puffs->SetUsingAbsoluteRotation(true);
	Puffs->SetUsingAbsoluteScale(true);
	Puffs->SetNumCustomDataFloats(4);
	Puffs->SetupAttachment(GetRootComponent());
	Puffs->RegisterComponent();
	Puffs->SetWorldTransform(FTransform::Identity);
	{
		// Four wheels' dust and smoke, 48 puffs each over a puff's life (the Godot version's PerWheel), their spray and
		// the traffic's (at most 43 alive per emitter on a streaming road); the oldest give way when it is full.
		constexpr int32 PuffCapacity = 1536;
		PuffPool.SetNum(PuffCapacity);
		PuffTransforms.Init(FTransform(FQuat::Identity, FVector::ZeroVector, FVector::ZeroVector), PuffCapacity);
		PuffData.Init(0.f, PuffCapacity * 4);
		Puffs->AddInstances(PuffTransforms, false, true);
		PuffRandom.Initialize(1989);
	}
	if (GlpCrashScene::On())
	{
		Crash = MakeShared<FGlpCrash>(this, Library);
		Crash->AskDrone = [this](int32 Drone, FGlpCarView*& Like) -> FGlpCarView*
		{
			const int32 Model = TrafficModels.IsValidIndex(Drone) ? TrafficModels[Drone] : INDEX_NONE;
			Like = Cars.IsValidIndex(Model) ? Cars[Model].Get() : nullptr;
			return Like && TrafficCars.IsValidIndex(Drone) ? TrafficCars[Drone].Get() : nullptr;
		};
		Crash->AskHeavy = [this](int32 Drone, FGlpCarView*& Like) -> FGlpCarView*
		{
			const int32 Kind = DroneBodies.IsValidIndex(Drone) ? DroneBodies[Drone].kind - GLP_DRONE_TRUCK : INDEX_NONE;
			Like = Kind >= 0 && Kind < UE_ARRAY_COUNT(Heavies) ? Heavies[Kind].Get() : nullptr;
			return Like && TrafficCars.IsValidIndex(Drone) ? TrafficCars[Drone].Get() : nullptr;
		};
		Roadside = MakeShared<FGlpRoadside>(this, Library);
		Roadside->Burst = [this](const FVector& At, const FVector& Goes, float Dust, int32 Chips, const FLinearColor& Colour) { Crash->Shatter(At, Goes, Dust, Chips, Colour); };
		Roadside->Dent = [this](const FVector& At, const FVector& Velocity, float Depth) { Crash->Scuff(At, Velocity, Depth); };
		Crash->AskTrunk = [this](const FVector& Here, bool bTree, FVector& Foot) { return Roadside->Holds(Here, bTree, Foot); };
		Crash->AskRoadside = [this](int32 Index) { return Roadside->KindOf(Index); };
		Crash->LayPost = [this](const UStaticMeshComponent* Rows, int32 Index, const FVector& Goes) { return Roadside->Press(Rows, Index, Goes, Crash->Moment()); };
		Crash->AskInCar = [this](const FVector& Local) { return Roadside->InCar(Local); };
		Crash->AskInCabin = [this](const FVector& Local, FVector& Out, double& Deep) { return Roadside->InCabin(Local, Out, Deep); };
		Crash->AskFreeWay = [this](const FVector& Place, const FVector& Way, double Wide) { return Roadside->FreeWay(Place, Way, Wide); };
		Crash->AskFences = [this](const FVector& Centre, double Radius, TArray<FGlpFence>& Out) { Roadside->Fences(Centre, Radius, Out); };
	}
	Birds = MakeShared<FGlpBirds>(this);

	LoadSettings();
	Input.Attach();
	if (int32 Hands = 1; FParse::Value(FCommandLine::Get(), TEXT("GlpHands="), Hands))
	{
		bHands = Hands != 0;
	}
	ShowHands();
	if (FString Chosen; FParse::Value(FCommandLine::Get(), TEXT("GlpLens="), Chosen))
	{
		bDashcam = Chosen == TEXT("dashcam");
	}
	// The picture's preset (0.92): the player's (the settings), -GlpGraphics for a run.
	if (FString Preset; FParse::Value(FCommandLine::Get(), TEXT("GlpGraphics="), Preset))
	{
		Graphics = GlpGraphics::Named(Preset, Graphics);
		OwnPicture();
	}
	bPictureChosen |= FApp::IsUnattended() && !FParse::Param(FCommandLine::Get(), TEXT("GlpSuitCard"));   // no automated run may choose for itself
	GlpGraphics::Apply(Graphics);
	// The upscaler's mode (0.78): the player's (the settings), -GlpUpscaling for a run.
	if (FString Mode; FParse::Value(FCommandLine::Get(), TEXT("GlpUpscaling="), Mode))
	{
		UpscaleChoice = UpscaleOf(Mode, UpscaleChoice);
	}
	if (int32 Percent = 100; FParse::Value(FCommandLine::Get(), TEXT("GlpResolution="), Percent))
	{
		ResolutionShare = FMath::Clamp(Percent, 50, 100);
	}
	ApplyUpscaling();
	// Frame generation (0.92): the player's (the settings), -GlpFrameGen for a run, -GlpFrameGenTour for each mode in turn.
	FString Generated;
	FParse::Value(FCommandLine::Get(), TEXT("GlpFrameGen="), Generated);
	FrameGen.Choose(FGlpFrameGen::Named(Generated, FrameGen.Chosen()));
	if (float Stop = 0.f; FParse::Value(FCommandLine::Get(), TEXT("GlpFrameGenTour="), Stop))
	{
		FrameGen.Tour(Stop);
	}
	// This copy's version and its updater (0.78), which contacts nobody until the player asks.
	VersionText = GetDefault<UGeneralProjectSettings>()->ProjectVersion;
	Updater.Start(VersionText, GlpInstance::DataDir());
	// The view: the player's last (the settings), -GlpView for an automated run.
	if (FString View; FParse::Value(FCommandLine::Get(), TEXT("GlpView="), View))
	{
		Rig.View = View.Equals(TEXT("chase"), ESearchCase::IgnoreCase) ? EGlpView::Chase
			: View.Equals(TEXT("film"), ESearchCase::IgnoreCase) ? EGlpView::Film : EGlpView::Cockpit;
	}
	if (FixedCamera || Orbit)
	{
		// A view from outside: the car is drawn whole, as for the chase camera.
		Rig.View = EGlpView::Chase;
	}
	// -GlpCar=<catalogue index> drives that car (automation: the off-screen shots of each car, 0.74).
	FParse::Value(FCommandLine::Get(), TEXT("GlpCar="), CarIndex);
	if (!Cars.IsValidIndex(CarIndex) || !Cars[CarIndex] || !IsDrivable(CarIndex))
	{
		CarIndex = 0;
	}
	// The showroom and the paints for automated runs (0.79, see the class comment).
	if (FString Text; FParse::Value(FCommandLine::Get(), TEXT("GlpPaint="), Text, false))
	{
		if (FGlpPaintChoice Choice; FGlpPaintChoice::TryParse(Text, Choice))
		{
			RunPaint = Choice;
		}
		else
		{
			UE_LOG(LogGlpGame, Warning, TEXT("-GlpPaint=%s: a preset's name or number, or #RRGGBB[:solid|metallic|pearl] wanted; the car keeps its paint"), *Text);
		}
	}
	if (float Turn = 0.f; FParse::Value(FCommandLine::Get(), TEXT("GlpTurn="), Turn))
	{
		HeldTurn = Turn;
	}
	FParse::Value(FCommandLine::Get(), TEXT("GlpShowroomPaint="), ShowroomPaintText, false);
	bShowroomAtStart = FParse::Param(FCommandLine::Get(), TEXT("GlpShowroom")) || FParse::Value(FCommandLine::Get(), TEXT("GlpShowroom="), ShowroomStartCar);
	if (TourSeconds > 0.f)
	{
		// The tour (0.78): every car to drive in the catalogue's order, or -GlpTourCars' ("1+8": cmd splits at commas).
		if (FString List; FParse::Value(FCommandLine::Get(), TEXT("GlpTourCars="), List, false))
		{
			TArray<FString> Parts;
			const TCHAR* Separators[] = { TEXT(","), TEXT("+") };
			List.ParseIntoArray(Parts, Separators, UE_ARRAY_COUNT(Separators));
			for (const FString& Part : Parts)
			{
				TourCars.Add(FCString::Atoi(*Part));
			}
		}
		else
		{
			for (int32 i = 0; i < Cars.Num(); i++)
			{
				TourCars.Add(i);
			}
		}
		TourCars.RemoveAll([this](int32 Index) { return !Cars.IsValidIndex(Index) || !Cars[Index] || !IsDrivable(Index); });
		if (!TourCars.IsEmpty())
		{
			CarIndex = TourCars[0];
			TourCars.RemoveAt(0);
		}
	}
	if (FParse::Param(FCommandLine::Get(), TEXT("GlpSelfTest")))
	{
		// The paints' and the showroom's own checks (0.79), the windscreen's (0.80) and the HUD's (0.81), for an automated
		// run: the result in the log, and out with it as the exit code (0 when every check held).
		TArray<FString> Failures;
		const int32 Checks = GlpPaint::SelfTest(Failures) + FGlpShowroom::SelfTest(Failures) + GlpWindscreen::SelfTest(Failures) + GlpHudLines::SelfTest(Failures) + GlpGraphics::SelfTest(Failures) + FGlpFrameGen::SelfTest(Failures) + FGlpInput::SelfTest(Failures) + FGlpDevices::SelfTest(Failures) + FGlpRig::SelfTest(Failures) + FGlpAssignment::SelfTest(Failures)
			+ GlpTune::SelfTest(Failures, UGlpAudio::OwnTune()) + FGlpStructures::SelfTest(Failures) + FGlpRoadside::SelfTest(this, Library, Failures) + GlpDaylight::SelfTest(Failures);
		for (const FString& Failure : Failures)
		{
			UE_LOG(LogGlpGame, Error, TEXT("self test failed: %s"), *Failure);
		}
		UE_LOG(LogGlpGame, Display, TEXT("self test: %d checks, %d failed"), Checks, Failures.Num());
		GlpInstance::Leave(Failures.IsEmpty() ? 0 : 3);
		return;
	}
	SyncPaints();
	NewSession();
	if (bShowroomAtStart && Session)
	{
		OpenShowroom(false);
		if (Room.bOpen && Cars.IsValidIndex(ShowroomStartCar) && Cars[ShowroomStartCar])
		{
			// Any car of the catalogue, as the Godot version's --showroom= (a car out of the line-up too).
			PutOnShow(ShowroomStartCar);
		}
		if (FGlpPaintChoice Choice; Room.bOpen && FGlpPaintChoice::TryParse(ShowroomPaintText, Choice))
		{
			if (Choice.IsCustom())
			{
				Room.OpenPicker();
				Room.Picker->Set(Choice);
				Room.ApplyPicker();
			}
			else
			{
				Room.ChooseSlot(Choice.Preset);
			}
		}
	}
}

/**
 * The photographed skies are the largest pictures there are, 22 MB each and the first day's 89: the one that is shown is whole in the card's memory and the others go (0.96; until then all of them
 * stayed). It comes in at once, or the first moments under a new sky would show a blur.
 */
static void HoldSky(const TArray<AActor*>& Domes, const AActor* Shown)
{
	UTexture2D* Whole = nullptr;
	for (const AActor* Dome : Domes)
	{
		const UStaticMeshComponent* Mesh = Dome->FindComponentByClass<UStaticMeshComponent>();
		const UMaterialInterface* Material = Mesh ? Mesh->GetMaterial(0) : nullptr;
		UTexture* Found = nullptr;
		if (Material && Material->GetTextureParameterValue(FHashedMaterialParameterInfo(TEXT("Picture")), Found))
		{
			if (UTexture2D* Picture = Cast<UTexture2D>(Found))
			{
				Picture->SetForceMipLevelsToBeResident(Dome == Shown ? 1.0e9f : -1.f);   // nought is still this frame, in which all of them were asked for below
				Whole = Dome == Shown ? Picture : Whole;
			}
		}
	}
	if (Whole && !Whole->IsFullyStreamedIn())
	{
		IStreamingManager::Get().StreamAllResources(0.5f);
	}
}

void AGlpGame::ApplyWeather()
{
	// What the credit's weather and hour do to the level (0.13, the hours 0.77), as WorldBuilder.ApplyWeather does in
	// Godot: under any weather but a clear sky the light drops to a wide soft source behind the cloud, the clouds close
	// over, the air thickens and the camera opens up; a wet road darkens and shines through MPC_Weather (the ground
	// materials, Scripts/build_scene.py); rain is streaks falling past the camera (FallRain). The hour turns the one
	// directional light into the low sun or the moon, dims the night's sky, and sets the exposure, the clouds and the
	// lens's finish (GlpLookFor). The clear day keeps every value the level was built with.
	UWorld* World = GetWorld();
	if (!World)
	{
		return;
	}
	if (Storm)
	{
		Storm->Rest();   // it may hold the light this sets
	}
	if (!bByClock)
	{
		LeaveClock();
	}
	const int32 Weather = Current.weather;
	const bool bOvercast = Weather != GLP_WEATHER_DRY;
	const bool bRaining = Weather == GLP_WEATHER_RAIN;
	FGlpLook Look = GlpLookFor(Hour, Weather);
	GlpTryLook(Look, CVarGlpLook.GetValueOnGameThread());
	if (Gauges)
	{
		Gauges->SetClock(bByClock ? static_cast<float>(Clock) : GlpLook::ClockAt(Hour));
	}
	UMaterialParameterCollection* Collection = LoadObject<UMaterialParameterCollection>(nullptr, TEXT("/Game/GrudgeLap/Materials/MPC_Weather.MPC_Weather"));
	if (Collection)
	{
		UKismetMaterialLibrary::SetScalarParameterValue(World, Collection, TEXT("Wetness"), Current.wetness);
		UKismetMaterialLibrary::SetScalarParameterValue(World, Collection, TEXT("Rain"), bRaining ? 1.f : 0.f);
	}
	// The photographed skies (0.90, Scripts/world/dress.py sky): one dome an hour and a weather, tagged GLP.Sky and GLP.Sky.<name>, and none of the drawn clouds'
	// grain. A dome with a sun or a moon in its photograph says where it stands (GLP.SkySun=<share of the width>,<degrees up>): the dome is turned until it
	// stands where the hour's light comes from, and the light takes its height from it.
	AActor* Dome = nullptr;
	const FString DomeTag = FString::Printf(TEXT("GLP.Sky.%s"), GlpLook::SkyName(Hour, Weather));
	TSortedMap<int32, AActor*> Photographs;   // the hour's, by their numbers: GLP.Sky.day is 1, GLP.Sky.day.2 is 2
	TArray<AActor*> Domes;
	for (AActor* Actor : TActorRange<AActor>(World))
	{
		if (Actor->ActorHasTag(TEXT("GLP.Sky")))
		{
			Domes.Add(Actor);
			Actor->SetActorHiddenInGame(true);
			for (const FName& Tag : Actor->Tags)
			{
				const FString Text = Tag.ToString();
				if (Text == DomeTag || Text.StartsWith(DomeTag + TEXT(".")))
				{
					Photographs.Add(FMath::Max(1, FCString::Atoi(*Text.RightChop(DomeTag.Len() + 1))), Actor);
				}
			}
		}
	}
	if (Photographs.Num() > 0)
	{
		TArray<AActor*> InTurn;
		Photographs.GenerateValueArray(InTurn);
		Dome = InTurn[FMath::Abs(SkyTurn) % InTurn.Num()];
		Dome->SetActorHiddenInGame(bByClock);   // a passing day has a dome of its own (ApplyMoment)
	}
	HoldSky(Domes, bByClock ? nullptr : Dome);
	if (!Dome)
	{
		Look = GlpLookWithoutDome(Look, Hour, Weather);
	}
	if (Collection)
	{
		UKismetMaterialLibrary::SetScalarParameterValue(World, Collection, TEXT("LeafLight"), LeafLightTry >= 0.f ? LeafLightTry : Look.LeafLight);
	}
	TArray<double> DomeSun;
	FLinearColor DomeShadows(1.f, 0.f, 0.f);   // which of the three fields of cloud shadows its clouds lay on the land (dress.py, CLOUD_SHADOWS_HLSL)
	TArray<double> DomeStarts;                 // and the places of that field, metres, from which a game begins well: x and y of each (sky_shadows.py, starts)
	TSortedMap<double, TArray<double>> DomeRound;
	FLinearColor DomeWhite = FLinearColor::Black, DomeHaze = FLinearColor::Black, DomeLight = FLinearColor::Black;
	if (Dome)
	{
		for (const FName& Tag : Dome->Tags)
		{
			FString Name, Value;
			if (!Tag.ToString().Split(TEXT("="), &Name, &Value))
			{
				continue;
			}
			const TArray<double> V = GlpSpace::Numbers(Value);
			if (Name == TEXT("GLP.SkySun"))
			{
				DomeSun = V;
			}
			else if (Name == TEXT("GLP.SkyShadows") && V.Num() == 3)
			{
				DomeShadows = FLinearColor(static_cast<float>(V[0]), static_cast<float>(V[1]), static_cast<float>(V[2]));
			}
			else if (Name == TEXT("GLP.SkyStarts"))
			{
				DomeStarts = V;
			}
			else if (Name == TEXT("GLP.SkyFill") && V.Num() == 3)
			{
				Look.SkyFill = Look.SkyFill * FLinearColor(static_cast<float>(V[0]), static_cast<float>(V[1]), static_cast<float>(V[2]));
			}
			else if (Name.StartsWith(TEXT("GLP.SkyRound")))
			{
				DomeRound.Add(FCString::Atod(*Name.RightChop(12)), V);
			}
			else if (Name == TEXT("GLP.SkyWhite") && V.Num() == 3)
			{
				DomeWhite = FLinearColor(static_cast<float>(V[0]), static_cast<float>(V[1]), static_cast<float>(V[2])) * Look.SkyGain;
			}
			else if (V.Num() == 3 && (Name == TEXT("GLP.SkyHaze") || Name == TEXT("GLP.SkyLight")))
			{
				(Name == TEXT("GLP.SkyHaze") ? DomeHaze : DomeLight) = FLinearColor(static_cast<float>(V[0]), static_cast<float>(V[1]), static_cast<float>(V[2])) * Look.SkyGain;
			}
		}
		if (UStaticMeshComponent* Mesh = Dome->FindComponentByClass<UStaticMeshComponent>(); Mesh && !DomeSun.IsEmpty())
		{
			if (UMaterialInstanceDynamic* Shown = Mesh->CreateAndSetMaterialInstanceDynamic(0))
			{
				Shown->SetScalarParameterValue(TEXT("Gain"), Look.SkyGain);
			}
		}
	}
	AirLight = bOvercast && Dome ? DomeLight : Look.AirLight;
	for (ASkyLight* Vault : TActorRange<ASkyLight>(World))
	{
		if (USkyLightComponent* Light = Vault->GetLightComponent())
		{
			SkyIntensity = SkyIntensity < 0.f ? Light->Intensity : SkyIntensity;
			const float Fill = Look.SkyFill.GetMax();
			Light->SetIntensity(SkyIntensity * (Dome ? Look.SkyLightGain * Fill : 1.f));
			Light->SetLightColor(Dome && Fill > 0.f ? FLinearColor(Look.SkyFill.R / Fill, Look.SkyFill.G / Fill, Look.SkyFill.B / Fill) : FLinearColor::White);
		}
	}
	// No two clear days have the same air before the range: one is washed by the night's rain, another stands full of summer haze (0.98). By the turn of the skies, so that a picture's name tells its air too.
	static const float Airs[] = { 1.f, 0.75f, 1.5f, 1.2f, 1.9f, 0.6f, 2.6f, 1.4f };
	const float FarAir = Look.Air * (bOvercast || Hour == EGlpHour::Night ? 1.f : Airs[FMath::Abs(SkyTurn) % UE_ARRAY_COUNT(Airs)]);
	Look.Haze *= FarAir;
	// The night's cold air still lies on the low ground at sunrise, and after rain: one morning thick, another hardly there (0.98).
	static const float Mists[] = { 1.f, 0.5f, 0.f, 1.4f, 0.8f, 1.7f, 0.25f, 1.1f };
	FGlpCarShade::SetSkyShare(Look.SkyOnGround);
	if (IConsoleVariable* Brightest = IConsoleManager::Get().FindConsoleVariable(TEXT("r.Lumen.Reflections.MaxRayIntensity")))
	{
		// By day single rays that met the sun on a pipe's lip stood in the paint above it as white sparks, a frame long. The lamps in the wet road after sunset need the engine's own measure.
		Brightest->Set(Hour == EGlpHour::Night || Hour == EGlpHour::Dusk ? 40 : 12, ECVF_SetByCode);
	}
	GlpMist::Lay(*this, Look.Mist * Mists[FMath::Abs(SkyTurn) % UE_ARRAY_COUNT(Mists)], Look.MistColour);
	USkyAtmosphereComponent* Sky = nullptr;
	for (ASkyAtmosphere* SkyActor : TActorRange<ASkyAtmosphere>(World))
	{
		Sky = SkyActor->GetComponent();
		if (Sky)
		{
			if (!SkyFactor.IsSet())
			{
				SkyFactor = Sky->SkyAndAerialPerspectiveLuminanceFactor;
				SkyAir = Sky->AerialPespectiveViewDistanceScale;
			}
			Sky->SetSkyAndAerialPerspectiveLuminanceFactor(SkyFactor.GetValue() * Look.SkyFactor);
			Sky->SetAerialPespectiveViewDistanceScale(SkyAir.GetValue() * FarAir);
			// Where the fog stands in for the air it has the photograph's colour alone: the engine's own reddened sun in it made brown smog of the range at dusk (0.94).
			Sky->SetHeightFogContribution(Look.Haze > 0.f ? 0.15f : 1.f);
			break;
		}
	}
	float LightLux = 0.f;
	for (ADirectionalLight* Sun : TActorRange<ADirectionalLight>(World))
	{
		UDirectionalLightComponent* Light = Cast<UDirectionalLightComponent>(Sun->GetLightComponent());
		if (!Light)
		{
			continue;
		}
		if (SunLux < 0.f)
		{
			SunLux = Light->Intensity;
			SunContact = Light->ContactShadowLength;
			DayRotation = Sun->GetActorRotation();
			CloudShadows.Reset(Light->LightFunctionMaterial ? UMaterialInstanceDynamic::Create(Light->LightFunctionMaterial, this) : nullptr);
		}
		if (UMaterialInstanceDynamic* Shadows = Cast<UMaterialInstanceDynamic>(CloudShadows.Get()))
		{
			Shadows->SetVectorParameterValue(TEXT("Which"), DomeShadows);
			// Every game has another piece of sky over it: the turns through the hour's photographs count on, and each time round they take the next start. The pattern drifts with the material's
			// clock, which has run since the program began, so what it has drifted by now is taken back. Stepping through the cars on the title screen leaves the shadows where they are.
			if (const int32 Starts = DomeStarts.Num() / 2; Starts > 0 && CloudsLaid != SkyTurn)
			{
				const int32 Which = FMath::Abs(SkyTurn) / FMath::Max(Photographs.Num(), 1) % Starts;
				FLinearColor Wind = FLinearColor::Black;
				Shadows->GetVectorParameterValue(FHashedMaterialParameterInfo(TEXT("Wind")), Wind);
				const double Now = World->GetTimeSeconds();
				Shadows->SetVectorParameterValue(TEXT("Start"), FLinearColor(static_cast<float>(DomeStarts[2 * Which] + Wind.R * Now), static_cast<float>(DomeStarts[2 * Which + 1] + Wind.G * Now), 0.f, 0.f));
				CloudsLaid = SkyTurn;
			}
		}
		// The shadows of the clear day's photographed clouds (0.90, Scripts/world/dress.py cloud_shadows).
		Light->SetLightFunctionMaterial(Hour == EGlpHour::Day && !bOvercast ? CloudShadows.Get() : nullptr);
		// Godot's (x, y, z) is Unreal's (x, z, y) (GlpSpace); the light shines away from where it is.
		FVector Towards = FVector(Look.Towards.X, Look.Towards.Z, Look.Towards.Y).GetSafeNormal();
		if (!Look.bLevelSun && DomeSun.Num() == 2)
		{
			const double Up = FMath::DegreesToRadians(FMath::Max(DomeSun[1], static_cast<decltype(DomeSun[1] + 0)>(Look.LowestLight)));
			const FVector2D Flat = FVector2D(Towards.X, Towards.Y).GetSafeNormal() * FMath::Cos(Up);
			Towards = FVector(Flat.X, Flat.Y, FMath::Sin(Up));
		}
		Sun->SetActorRotation(Look.bLevelSun ? DayRotation.GetValue() : FRotationMatrix::MakeFromX(-Towards).Rotator());
		if (DomeSun.Num() == 2)
		{
			// The dome's picture runs once round from +X towards +Y (Scripts/world/sky_clouds.py dome). By day, at sunrise and at dusk every other round of the skies stands in the mirror, turned
			// about its sun: the clouds are lit as rightly there, and a sky comes back only after twice as many games (0.98). Not at night, whose stars are known.
			const FVector From = -Sun->GetActorForwardVector();
			const bool bMirrored = !bOvercast && Hour != EGlpHour::Night && FMath::Abs(SkyTurn) / FMath::Max(Photographs.Num(), 1) % 2 == 1;
			const double Way = bMirrored ? -1.0 : 1.0;
			const FVector Size = Dome->GetActorScale3D().GetAbs();
			Dome->SetActorScale3D(FVector(Size.X, Way * Size.Y, Size.Z));
			Dome->SetActorRotation(FRotator(0.0, FMath::RadiansToDegrees(FMath::Atan2(From.Y, From.X)) - Way * 360.0 * DomeSun[0], 0.0));
		}
		else if (Dome && !bOvercast && Hour == EGlpHour::Day)
		{
			// The clear day's domes have no GLP.SkySun: they stand as dress.py has turned them to the level's sun. The way into the mirror about that sun and the way back are the same step.
			const FVector Size = Dome->GetActorScale3D();
			if ((FMath::Abs(SkyTurn) / FMath::Max(Photographs.Num(), 1) % 2 == 1) != (Size.Y < 0.0))
			{
				const FVector From = -Sun->GetActorForwardVector();
				const double Yaw = 2.0 * FMath::RadiansToDegrees(FMath::Atan2(From.Y, From.X)) - Dome->GetActorRotation().Yaw;
				Dome->GetRootComponent()->SetMobility(EComponentMobility::Movable);
				Dome->SetActorScale3D(FVector(Size.X, -Size.Y, Size.Z));
				Dome->SetActorRotation(FRotator(0.0, Yaw, 0.0));
			}
		}
		// Where the light stands, for the haze it lays on the windscreen's dust (SyncWindscreen).
		LightTowards = -Sun->GetActorForwardVector();
		LightLux = SunLux * Look.SunShare;
		FLinearColor LightColour = Look.Colour;
		if (Look.GroundLux > 0.f)
		{
			// The moon's light is given on the ground, as an eye or a light meter would read it; the light's own value and colour are
			// those above the atmosphere, which a low light loses most of on its way down, and more of its blue than of its red.
			const FLinearColor Air = Sky ? Sky->GetAtmosphereTransmitanceOnGroundAtPlanetTop(Light) : FLinearColor::White;
			LightColour = FLinearColor(Look.Colour.R / FMath::Max(Air.R, 0.02f), Look.Colour.G / FMath::Max(Air.G, 0.02f), Look.Colour.B / FMath::Max(Air.B, 0.02f));
			LightColour *= 1.f / FMath::Max3(LightColour.R, LightColour.G, LightColour.B);
			LightColour.A = 1.f;
			LightLux = Look.GroundLux / FMath::Max((LightColour * Air).GetLuminance(), 0.01f);
		}
		Light->SetIntensity(LightLux);
		Light->SetLightColor(LightColour);
		Light->SetLightSourceAngle(Look.SourceAngle);
		// Under a deck glass and water mirror the photographed sky itself; the wide soft source that stands for it lay over every windscreen as a white disc, three times as bright (0.93).
		Light->SetSpecularScale(bOvercast && Dome ? 0.f : 1.f);
		// The last centimetres of shadow under blades and stones, traced in the picture's own depth (Scripts/world/dress.py look), are for the day's high sun. Under one
		// eight degrees up the ray of 14 cm stays within two centimetres of the asphalt, and from ten metres on the depth cannot tell the two apart: at dusk the road
		// ahead lay in a shade that nothing cast, with light tiles in it.
		Light->ContactShadowLength = Look.bLevelSun ? SunContact : 0.f;
		Light->MarkRenderStateDirty();
		// A sun behind the overcast at the day's height shows no disc through the deck's gaps (the day keeps its 0.76 sky).
		Light->SetAtmosphereSunDiskColorScale(Look.bDisc ? FLinearColor::White : FLinearColor::Black);
	}
	for (AExponentialHeightFog* FogActor : TActorRange<AExponentialHeightFog>(World))
	{
		UExponentialHeightFogComponent* Fog = FogActor->GetComponent();
		if (!Fog)
		{
			continue;
		}
		if (FogDensity < 0.f)
		{
			FogDensity = Fog->FogDensity;
			FogFalloff = Fog->FogHeightFalloff;
			FogColour = Fog->FogInscatteringLuminance;
			bLevelVolumetricFog = Fog->bEnableVolumetricFog;
		}
		// Under a closed deck the sky atmosphere, which only knows the sun, gives the far land no air: the fog stands in for it (0.90), as deep as the range is
		// high (half as thick every 5 km up), and gives back the light the photographed deck has at its horizon. A density of 1 takes a tenth a metre.
		const bool bDeckAir = Look.Haze > 0.f && !DomeHaze.IsAlmostBlack();
		Fog->SetFogDensity(bDeckAir ? Look.Haze * 10.f : FogDensity * Look.PlainFog);
		Fog->SetFogHeightFalloff(bDeckAir ? 0.002f : FogFalloff);
		Fog->SetFogInscatteringColor(bDeckAir ? DomeHaze : FogColour);
		// In each direction the light the photograph has there (0.95): a deck is twice as bright on one side as on the other, and with the colour of the range's own side
		// every hill of the dark sides stood paler than the sky behind it. The component keeps the cube.
		UTextureCube* Round = bDeckAir ? FGlpSkyMix::CubeOf(DomeRound, Dome->GetActorScale3D().Y < 0.0) : nullptr;
		Fog->SetInscatteringColorCubemap(Round);
		RoundFog.Reset();
		if (Round)
		{
			float Drift = 0.f;
			if (const UStaticMeshComponent* Mesh = Dome->FindComponentByClass<UStaticMeshComponent>(); Mesh && Mesh->GetMaterial(0))
			{
				Mesh->GetMaterial(0)->GetScalarParameterValue(FMaterialParameterInfo(TEXT("Drift")), Drift);
			}
			RoundFog = Fog;
			RoundDrift = Drift;
			RoundYaw = Dome->GetActorRotation().Yaw;
			TurnSkyRound(true);
			Fog->SetInscatteringTextureTint(DomeWhite);
			Fog->SetNonDirectionalInscatteringColorDistance(0.f);
			Fog->SetFullyDirectionalInscatteringColorDistance(100.f);
		}
		// Not over the photographed sky itself (0.92): its dome stands at 90 km round a track that reaches 1.5 km from its middle, and its photograph has its own air in it.
		// Until then the rain's haze laid one even grey card over the whole deck, for the puddles to mirror, and dusk lost its gold horizon. Not sooner either: the range's
		// corners stand behind 75 km and would come out of the rain clear and dark.
		Fog->SetFogCutoffDistance(bDeckAir ? 8700000.f : 0.f);
		// The rain's air at night (Godot's RainNightAir): volumetric fog, in which the beams' cones show (GlpLookFor's
		// AirExtinction and AirAnisotropy; -GlpRainAir for checks).
		Fog->SetVolumetricFog(Look.bVolumetricFog || bLevelVolumetricFog);
		if (Look.bVolumetricFog)
		{
			const FVector2f Air = RainAir.Get(FVector2f(Look.AirExtinction, Look.AirAnisotropy));
			Fog->SetVolumetricFogDistance(10000.f);
			Fog->SetVolumetricFogScatteringDistribution(Air.Y);
			Fog->SetVolumetricFogAlbedo(FColor::White);
			Fog->SetVolumetricFogExtinctionScale(Air.X);
			// The air starts past the bonnet and comes in over 1.5 m (0.77): inside the cabin the grid's cells took the
			// beams' light through the car, a lit veil over the dashboard and dark blocks at its edges.
			Fog->SetVolumetricFogStartDistance(250.f);
			Fog->SetVolumetricFogNearFadeInDistance(150.f);
		}
	}
	// Without a photograph for the hour the level's plain dome and the drawn clouds stand in (a level built before its domes were).
	for (AActor* Actor : TActorRange<AActor>(World))
	{
		if (Actor->ActorHasTag(TEXT("GLP.SkyPlain")))
		{
			Actor->SetActorHiddenInGame(Dome != nullptr);
		}
	}
	for (AVolumetricCloud* CloudActor : TActorRange<AVolumetricCloud>(World))
	{
		UVolumetricCloudComponent* Cloud = CloudActor->GetComponentByClass<UVolumetricCloudComponent>();
		if (!Cloud)
		{
			continue;
		}
		Cloud->SetVisibility(!Dome);
		if (!CloudMaterial)
		{
			CloudMaterial = Cloud->Material.LoadSynchronous();
			CloudLayer = FVector2f(Cloud->LayerBottomAltitude, Cloud->LayerHeight);
		}
		if (!CloudMaterial)
		{
			continue;
		}
		if (!bOvercast && Look.CloudOffset == 0.f)
		{
			Cloud->SetMaterial(CloudMaterial);
			Cloud->SetLayerBottomAltitude(CloudLayer.X);
			Cloud->SetLayerHeight(CloudLayer.Y);
			continue;
		}
		if (!CloudInstance)
		{
			CloudInstance = UMaterialInstanceDynamic::Create(CloudMaterial, this);
		}
		// The template's cloud material is closed over, or thinned, through whatever coverage parameter it has.
		TArray<FMaterialParameterInfo> Infos;
		TArray<FGuid> Ids;
		CloudMaterial->GetAllScalarParameterInfo(Infos, Ids);
		for (const FMaterialParameterInfo& Info : Infos)
		{
			const FString Name = Info.Name.ToString();
			float Value = 0.f;
			if (!CloudMaterial->GetScalarParameterValue(Info, Value))
			{
				continue;
			}
			if (Name.Contains(TEXT("overage")))
			{
				if (CloudCoverage < 0.f)
				{
					CloudCoverage = Value;
					UE_LOG(LogGlpGame, Log, TEXT("cloud coverage %s %.3f"), *Name, Value);
				}
				CloudInstance->SetScalarParameterValue(Info.Name, bOvercast ? 0.95f : Value + Look.CloudOffset);
			}
			else if (Name.Contains(TEXT("xtinction")) || Name.Contains(TEXT("ensity")))
			{
				CloudInstance->SetScalarParameterValue(Info.Name, bOvercast ? Value * 3.f : Value);
			}
		}
		Cloud->SetMaterial(CloudInstance);
		Cloud->SetLayerBottomAltitude(bOvercast ? 1.2f : CloudLayer.X);
		Cloud->SetLayerHeight(bOvercast ? 6.f : CloudLayer.Y);
	}
	const bool bMegaLights = LampsLit() && bMegaLightsAvailable;
	for (APostProcessVolume* Volume : TActorRange<APostProcessVolume>(World))
	{
		if (!Volume->bUnbound)
		{
			continue;
		}
		if (ExposureEv < 0.f)
		{
			ExposureEv = Volume->Settings.AutoExposureMinBrightness;
			DayBloom = Volume->Settings.BloomIntensity;
			DayFlare = Volume->Settings.LensFlareIntensity;
			DayGrain = Volume->Settings.FilmGrainIntensity;
			DayWhite = Volume->Settings.WhiteTemp;
			DayShutter = Volume->Settings.MotionBlurAmount;
		}
		// A grey day is two or three stops dimmer than a sunny one: the eye, and the camera, open up. The hours by their light (GlpLookFor).
		// The view has its say on top (ApplyViewLook, below).
		LookEv = ExposureEv + Look.EvOffset;
		// The lens's finish by the hour: at night a lamp's bloom and flare are the picture's brightest things, and a
		// daylight setting drowned the road in them.
		Volume->Settings.BloomIntensity = Look.Bloom >= 0.f ? Look.Bloom : DayBloom;
		Volume->Settings.LensFlareIntensity = Look.Flare >= 0.f ? Look.Flare : DayFlare;
		Volume->Settings.FilmGrainIntensity = Look.Grain >= 0.f ? Look.Grain : DayGrain;
		Volume->Settings.bOverride_ColorGainHighlights = true;
		Volume->Settings.ColorGainHighlights = FVector4(Look.Highlights, Look.Highlights, Look.Highlights, 1.0);
		LookContrast = Look.Contrast;
		LookShadowContrast = Look.ShadowContrast;
		LookOpenShadow = Look.OpenShadow;
		// The camera's white balance and shutter follow the light, as a photographer sets them.
		Volume->Settings.bOverride_WhiteTemp = true;
		Volume->Settings.WhiteTemp = Look.WhiteTemp > 0.f ? Look.WhiteTemp : DayWhite;
		Volume->Settings.bOverride_MotionBlurAmount = true;
		LookShutter = Look.Shutter >= 0.f ? Look.Shutter : DayShutter;
		Volume->Settings.MotionBlurAmount = LookShutter;
		// Only while the lamps are lit; the day keeps the project's lighting path.
		Volume->Settings.bOverride_bMegaLights = bMegaLights;
		Volume->Settings.bMegaLights = bMegaLights;
		// The stars on a clear night (0.77), added to the sky's pixels after the upscaler; the other hours keep the level's
		// blendables as they were.
		bStarsShown = NightStars && Hour == EGlpHour::Night && !bOvercast && !Dome;   // a photographed night has its own
		Volume->Settings.WeightedBlendables.Array.RemoveAll([this](const FWeightedBlendable& Blendable) { return Blendable.Object == NightStars; });
		if (bStarsShown)
		{
			Volume->Settings.WeightedBlendables.Array.Add(FWeightedBlendable(1.f, NightStars));
		}
	}
	ApplyViewLook();
	ShowNightLamps();
	const float Before = EvShown;
	if (bByClock)
	{
		// All of the above by the hour it is nearest to, for what the level has of its own; and over it the moment itself (0.101).
		ApplyMoment(true);
	}
	const FString Shown = FString::Printf(TEXT("%s, weather %d"), *HourText(), Weather);
	if (Shown != LookShown)
	{
		// The land and the cabin still hold the light of the hour before, and in an exposure twelve stops longer that is a white flash. So the change is a cut: black for the longer, the darker
		// the new hour is, and then its picture comes up. The menu is drawn over it and stays.
		if (!LookShown.IsEmpty())
		{
			LightCut = CutRise + 0.25f + 0.06f * FMath::Max(Before - LookEv, 0.f);
			ShowLightCut();
		}
		EvShown = LookEv;
		LookShown = Shown;
		LightHurry = 2.5f;
		// What the updates below cannot empty is a closed, light cabin, whose surfaces hand one another the old hour's light: six seconds into the night the Testarossa's seat still stood in
		// broad daylight (0.95). So the cached surfaces are thrown away and taken anew, some hundreds in a frame.
		if (IConsoleVariable* Afresh = IConsoleManager::Get().FindConsoleVariable(TEXT("r.LumenScene.SurfaceCache.Reset")))
		{
			Afresh->Set(0, ECVF_SetByCode);
			Afresh->Set(1, ECVF_SetByCode);
		}
		UE_LOG(LogGlpGame, Log, TEXT("light %s (choice %s), weather %d, light %.3g lux, EV100 %.1f, lamps %s, MegaLights %s, stars %s"),
			*HourText(), *LightName(), Weather, LightLux, LookEv, LampsLit() ? TEXT("lit") : TEXT("off"),
			bMegaLights ? TEXT("on") : bMegaLightsAvailable ? TEXT("off") : TEXT("not available"),
			bStarsShown ? TEXT("shown") : NightStars ? TEXT("hidden") : TEXT("missing (build the level again)"));
	}
	if (!Rain)
	{
		// Streaks on unit planes (FallRain): a third more than the Godot version's 3600, each half as wide.
		Rain = NewObject<UInstancedStaticMeshComponent>(this, TEXT("Rain"));
		Rain->SetStaticMesh(LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Plane.Plane")));
		if (UMaterialInterface* Streak = RainMaterial.IsNull() ? LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/GrudgeLap/Materials/M_Rain.M_Rain")) : RainMaterial.LoadSynchronous())
		{
			Rain->SetMaterial(0, Streak);
		}
		Rain->SetCastShadow(false);
		Rain->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Rain->TranslucencySortPriority = InCockpit() ? -1 : 1;
		Rain->bVisibleInRayTracing = false;
		Rain->bVisibleInRealTimeSkyCaptures = false;
		Rain->bVisibleInReflectionCaptures = false;
		Rain->bAffectDynamicIndirectLighting = false;
		Rain->bAffectDistanceFieldLighting = false;
		Rain->SetUsingAbsoluteLocation(true);
		Rain->SetUsingAbsoluteRotation(true);
		Rain->SetUsingAbsoluteScale(true);
		Rain->SetupAttachment(GetRootComponent());
		Rain->RegisterComponent();
		Rain->SetWorldTransform(FTransform::Identity);
		Drops.SetNum(9000);
		DropTransforms.Init(FTransform(FQuat::Identity, FVector::ZeroVector, FVector::ZeroVector), Drops.Num());
		Rain->AddInstances(DropTransforms, false, true);
		DropRandom.Initialize(1965);
	}
	if (!bRaining)
	{
		bDropsSeeded = false;
		bRainEyeKnown = false;
	}
	Rain->SetVisibility(bRaining);
	if (WeatherShown != Weather)
	{
		WeatherShown = Weather;
		UE_LOG(LogGlpGame, Log, TEXT("weather %d (wetness %.2f)"), Weather, Current.wetness);
	}
}

void AGlpGame::ShowLightCut()
{
	const APlayerController* Player = GetWorld() ? GetWorld()->GetFirstPlayerController() : nullptr;
	if (!Player || !Player->PlayerCameraManager)
	{
		return;
	}
	if (LightCut > 0.f)
	{
		Player->PlayerCameraManager->SetManualCameraFade(FMath::Min(LightCut / CutRise, 1.f), FLinearColor::Black, false);
	}
	else
	{
		Player->PlayerCameraManager->StopCameraFade();
	}
}

void AGlpGame::HurryLight(float DeltaSeconds)
{
	if (LightCut > 0.f)
	{
		LightCut -= FMath::Min(DeltaSeconds, 0.1f);
		ShowLightCut();
	}
	if (LightHurry <= 0.f)
	{
		return;
	}
	// For these seconds every cached surface and probe is lit anew each frame (a few milliseconds more), and the picture's histories, which had taken in the
	// old light, are dropped every quarter of a second of the first one, as at a cut in a film.
	const float Before = LightHurry;
	LightHurry -= FMath::Min(DeltaSeconds, 0.1f);
	for (const TCHAR* Name : { TEXT("r.LumenScene.Lighting.ForceLightingUpdate"), TEXT("r.Lumen.RadianceCache.ForceFullUpdate") })
	{
		if (IConsoleVariable* Switch = IConsoleManager::Get().FindConsoleVariable(Name))
		{
			Switch->Set(LightHurry > 0.f ? 1 : 0, ECVF_SetByCode);
		}
	}
	// The bounced light's own average keeps four fifths of the old value at every update, and a closed, light cabin gives much of it back to itself: three seconds
	// after sunrise had become night the seats still burned orange, for a night's exposure is twelve stops longer (0.92).
	if (IConsoleVariable* Average = IConsoleManager::Get().FindConsoleVariable(TEXT("r.LumenScene.Radiosity.Temporal")))
	{
		Average->Set(LightHurry > 0.f ? 0 : 1, ECVF_SetByCode);
	}
	const APlayerController* Player = GetWorld() ? GetWorld()->GetFirstPlayerController() : nullptr;
	if (Player && Player->PlayerCameraManager && LightHurry > 1.4f && FMath::FloorToInt(Before * 4.f) != FMath::FloorToInt(LightHurry * 4.f))
	{
		Player->PlayerCameraManager->SetGameCameraCutThisFrame();
	}
}

void AGlpGame::ApplyViewLook()
{
	// What the view asks of the picture (0.78). The exposure is held for the open road (EV100 14 on a clear day), and
	// from the driver's seat that left a cabin in the shade four or five stops under it: a black dashboard, black
	// pillars and a black wheel round a bright windscreen (the owner's report of 14 November 2026: "very dark from some
	// angles"). The eye sees both at once, so the seat gets local exposure, the engine's local tone mapping, which
	// scales the contrast below middle grey (the cabin comes up, the road stays), and its surfaces a light of their
	// own (CabinFill). The night keeps its exposure and gets a gentler lift: it lies far under middle grey as a whole, and the day's lift greys the dark; without any (until 0.91) a
	// third of the picture was pure black, the cabin above all.
	UWorld* World = GetWorld();
	if (!World)
	{
		return;
	}
	bViewLookInside = InCockpit();
	bViewLookFilm = Rig.View == EGlpView::Film;
	// By hour, for a moment of a passing day has something of two (0.101).
	const bool bInside = bViewLookInside;
	const float Lift = bInside ? 1.f - Moment.Of(EGlpHour::Night) : 0.f;
	for (APostProcessVolume* Volume : TActorRange<APostProcessVolume>(World))
	{
		if (!Volume->bUnbound)
		{
			continue;
		}
		FPostProcessSettings& Settings = Volume->Settings;
		const float Ev = LookEv - Lift * CabinEv;
		Settings.AutoExposureMinBrightness = Ev;
		Settings.AutoExposureMaxBrightness = Ev;
		Settings.bOverride_LocalExposureMethod = true;
		Settings.LocalExposureMethod = ELocalExposureMethod::Bilateral;
		Settings.bOverride_LocalExposureShadowContrastScale = true;
		Settings.LocalExposureShadowContrastScale = !bInside && LookOpenShadow > 0.f ? LookOpenShadow
			: Moment.Mix([this, bInside](EGlpHour Of) { return Of == EGlpHour::Night ? (bInside ? +NightCabinShadow : +NightOpenShadow) : bInside ? CabinShadow : +OpenShadow; });
		// The hour's contrast is found for the open road. In the cabin, whose shapes lie in the picture's darkest quarter, only a third of it is taken (0.98).
		const float Share = bViewLookInside ? 0.33f : 1.f;
		Settings.bOverride_ColorContrast = true;
		Settings.ColorContrast = FVector4(1.0, 1.0, 1.0, 1.f + Share * (LookContrast - 1.f));
		Settings.bOverride_ColorContrastShadows = true;
		Settings.ColorContrastShadows = FVector4(1.0, 1.0, 1.0, 1.f + Share * (LookShadowContrast - 1.f));
		Settings.bOverride_LocalExposureHighlightContrastScale = true;
		Settings.LocalExposureHighlightContrastScale = Moment.Mix([this, bInside](EGlpHour Of) { return Of == EGlpHour::Night ? 1.f : bInside ? CabinHighlight : Of == EGlpHour::Sunrise ? +SunriseHighlight : +OpenHighlight; });
		Settings.bOverride_LocalExposureDetailStrength = true;
		Settings.LocalExposureDetailStrength = 1.f + Lift * (CabinDetail - 1.f);
		Settings.bOverride_LocalExposureBlurredLuminanceBlend = true;
		Settings.LocalExposureBlurredLuminanceBlend = LocalBlend;
		Settings.MotionBlurAmount = bViewLookFilm ? FMath::Max(LookShutter, FilmShutter) : LookShutter;
		// From the seat no glass is traced or lit by the lamps on its own account. Until 0.93 the player's own panes were the front layer of glass, over half the picture, and took 5 ms of 28 by
		// day at 1920x1080 and 14 of 80 at 2560x2880 for a reflection of 0.6 %; at night the wheel's yellow button hung in the sky (0.92). They are not drawn now (InsideGlass), and what is
		// left are the windows of the cars ahead, which never had it from here.
		Settings.bOverride_LumenFrontLayerTranslucencyReflections = bViewLookInside;
		Settings.LumenFrontLayerTranslucencyReflections = false;
		Settings.bOverride_MegaLightsFrontLayerTranslucency = bViewLookInside;
		Settings.MegaLightsFrontLayerTranslucency = false;
	}
	if (UMaterialParameterCollection* Collection = LoadObject<UMaterialParameterCollection>(nullptr, TEXT("/Game/GrudgeLap/Materials/MPC_Weather.MPC_Weather")))
	{
		// The hour's light on what floats in the air (the rain, the wheels' spray, dust and smoke) and, by its fourth number, on the cabins' surfaces.
		const float Fill = Moment.Mix([this](EGlpHour Of) { return Of == EGlpHour::Night ? +NightCabinFill : Current.weather == GLP_WEATHER_DRY ? 1.f : Of == EGlpHour::Dusk ? +DuskCabinFill : Of == EGlpHour::Sunrise ? +SunriseCabinFill : 1.f; });
		UKismetMaterialLibrary::SetVectorParameterValue(World, Collection, TEXT("AirLight"), FLinearColor(AirLight.R, AirLight.G, AirLight.B, bInside ? CabinFill * Fill : ShutCabinFill));
	}
}

FGlpCockpit AGlpGame::Cockpit() const
{
	FGlpCockpit Seat = GlpCockpits::For(CarIndex);
	if (const FGlpCarView* Car = PlayerCar(); Car && Car->Root() && Car->Root()->ActorHasTag(TEXT("GLP.Remade")))
	{
		// A cabin made again for 0.90 has its eye, its wheel and its dials where they belong; its file may ask for another field of view.
		Seat = FGlpCockpit();
		for (const TPair<AActor*, FString>& Asked : Car->FindWith(TEXT("GLP.Seat=")))
		{
			Seat.Read(Asked.Value);
		}
	}
	if (const FGlpCockpit* Tried = CockpitFile.Find(CarIndex))
	{
		Seat = *Tried;
	}
	Seat.Read(CockpitText);
	return Seat;
}

void AGlpGame::StepView(int32 Direction)
{
	// EGlpView's order: the seat, behind the car, the film view.
	Rig.View = static_cast<EGlpView>((static_cast<int32>(Rig.View) + (Direction < 0 ? 2 : 1)) % 3);
	Rig.Reset();
	ViewShownFor = OnTitle() ? 3.5f : 0.f;   // the title shows what was chosen, then its own picture again
	SaveSettings();
}

FGlpLampState AGlpGame::LampState(int32 Catalogue, bool bPlayer) const
{
	// The Godot version's rule (WorldBuilder.LampsLit, CarLampsLit): the beams dusk to dawn, the lamps' glows also in the
	// rain at any hour. By day in the rain a beam's light would not show, and MegaLights stays off by day.
	FGlpLampState State;
	State.bBeams = LampsLit();
	State.bCards = State.bBeams || Current.weather == GLP_WEATHER_RAIN;
	State.bPlayer = bPlayer;
	State.BeamColour = BeamColour(Catalogue);
	State.Ev = LookEv;
	return State;
}

void AGlpGame::BuildNightLamps()
{
	// The train's headlamp (the Godot version's TrainView.Night): 3.8 m up and 5.95 m towards the cowcatcher (the
	// locomotive's local +Y, Godot's +Z), 2 degrees down, a narrow beam down the line; its glow on the lamp.
	const FLinearColor TrainWhite = FLinearColor::FromSRGBColor(FColor(255, 235, 191));   // sRGB 1, 0.92, 0.75
	if (AActor* Locomotive = TrainCars.IsEmpty() ? nullptr : TrainCars[0].Get())
	{
		if (Audio)
		{
			Audio->SetSteamTrain(!Locomotive->ActorHasTag(TEXT("GLP.Diesel")));
		}
		const FTransform At(FRotator(-2.f, 90.f, 0.f), GlpSpace::GodotLocalToUnreal(0.0, 3.8, 5.95));
		TrainLamp = GlpLamps::Spot(Locomotive, Locomotive->GetRootComponent(), At, 60000.f, TrainWhite, 6.f, 18.f, 20000.f, false, nullptr, false);
		TrainGlow = GlpLamps::Glow(Locomotive, Locomotive->GetRootComponent(), At, LampAssets, TrainWhite,
			GlpLamps::DiscLuminance(60000.f, 12.f), 12.f, GlpLamps::EGlow::Tail);
		if (USpotLightComponent* Lamp = TrainLamp.Get())
		{
			Lamp->SetVisibility(false);
		}
		if (UStaticMeshComponent* Glow = TrainGlow.Get())
		{
			Glow->SetVisibility(false);
		}
	}
	// The coaches' windows (M_TrainWindow, Scripts/build_scene.py rig_world): one dynamic instance for all, lit at night.
	int32 Windows = 0;
	for (AActor* Band : TActorRange<AActor>(GetWorld()))
	{
		if (!Band->ActorHasTag(TEXT("GLP.TrainWindows")))
		{
			continue;
		}
		TArray<UStaticMeshComponent*> Meshes;
		Band->GetComponents<UStaticMeshComponent>(Meshes);
		for (UStaticMeshComponent* Mesh : Meshes)
		{
			if (!TrainWindowLight && Mesh->GetMaterial(0))
			{
				TrainWindowLight = UMaterialInstanceDynamic::Create(Mesh->GetMaterial(0), this);
			}
			if (TrainWindowLight)
			{
				Mesh->SetMaterial(0, TrainWindowLight);
				Windows++;
			}
		}
	}
	// The farms' yard lamps (the Godot version's NightLamps.YardLamp): on the poles and barn walls of rural_lines.py (tag GLP.YardLamp, the
	// node's frame the Godot one's), a sodium dusk-to-dawn lamp under the head at 6.3 m, 1.05 m out on the arm: a 100 W
	// high-pressure sodium lamp's 750 cd straight down through a refractor's spread (about 19 lux under it, 1 lux 15 m
	// out), and its glow all round.
	const FLinearColor Sodium = FLinearColor::FromSRGBColor(FColor(255, 158, 71));   // sRGB 1, 0.62, 0.28
	for (AActor* Pole : TActorRange<AActor>(GetWorld()))
	{
		if (!Pole->ActorHasTag(TEXT("GLP.YardLamp")) || !Pole->GetRootComponent())
		{
			continue;
		}
		FYardLamp Lamp;
		Lamp.Light = GlpLamps::Spot(Pole, Pole->GetRootComponent(), FTransform(FRotator(-90.f, 0.f, 0.f), GlpSpace::GodotLocalToUnreal(0.0, 6.3, 1.05)),
			750.f, Sodium, 60.f, 80.f, 4500.f, false, nullptr);
		Lamp.Glow = GlpLamps::Glow(Pole, Pole->GetRootComponent(), FTransform(FRotator(-90.f, 0.f, 0.f), GlpSpace::GodotLocalToUnreal(0.0, 6.45, 1.05)),
			LampAssets, Sodium, 20000.f, 15.f, GlpLamps::EGlow::AllRound);
		if (UPointLightComponent* Light = Lamp.Light.Get())
		{
			Light->SetMaxDrawDistance(60000.f);
			Light->SetMaxDistanceFadeRange(10000.f);
			Light->SetVisibility(false);
		}
		if (UStaticMeshComponent* Glow = Lamp.Glow.Get())
		{
			Glow->SetVisibility(false);
		}
		YardLamps.Add(Lamp);
	}
	const int32 InYards = YardLamps.Num();
	// The lamps that the buildings have as things: buildings_lamps.py says where they are, one tag of the building's actor each,
	// "GLP.Lamp <kind> <x> <y> <z> [<x> <y> <z> it shines at]", metres in the building's own file. Bulbs of their time, a good deal weaker than
	// the yards' lamps: the night's picture is exposed for a road that headlamps light, and a brighter room would be a white hole in the wall.
	struct FKind { const TCHAR* Name; float Candela, Inner, Outer, Reach, Disc; };
	static const FKind Kinds[] = {
		{ TEXT("canopy"), 170.f, 46.f, 76.f, 2000.f, 7.f },   // an enamel shade over the forecourt
		{ TEXT("sign"), 55.f, 24.f, 56.f, 800.f, 5.f },       // a gooseneck over a sign or a door; at 130 the price sign's letters burned out under it
		{ TEXT("shop"), 42.f, 0.f, 0.f, 1300.f, 0.f },        // a shaded bulb under a ceiling
		{ TEXT("room"), 110.f, 0.f, 0.f, 900.f, 0.f } };      // the lamps by the window, a hundred watts together
	const FLinearColor Tungsten = FLinearColor::FromSRGBColor(FColor(255, 201, 142));
	for (AActor* Building : TActorRange<AActor>(GetWorld()))
	{
		for (const FName& Tag : Building->Tags)
		{
			FString Said = Tag.ToString();
			TArray<FString> Words;
			if (!Said.RemoveFromStart(TEXT("GLP.Lamp ")) || Said.ParseIntoArrayWS(Words) < 4 || !Building->GetRootComponent())
			{
				continue;
			}
			const FKind* Kind = Algo::FindBy(Kinds, Words[0], [](const FKind& One) { return FString(One.Name); });
			if (!Kind)
			{
				UE_LOG(LogGlpGame, Warning, TEXT("%s: no such lamp: %s"), *Building->GetName(), *Said);
				continue;
			}
			auto Point = [&Words](int32 First) { return GlpSpace::GodotLocalToUnreal(FCString::Atod(*Words[First]), FCString::Atod(*Words[First + 1]), FCString::Atod(*Words[First + 2])); };
			const FVector At = Point(1);
			FYardLamp Lamp;
			Lamp.bIndoors = Kind->Outer <= 0.f;
			if (Lamp.bIndoors)
			{
				Lamp.Light = GlpLamps::Bulb(Building, Building->GetRootComponent(), At, Kind->Candela, Tungsten, Kind->Reach);
			}
			else
			{
				const FRotator Way = Words.Num() >= 7 ? (Point(4) - At).Rotation() : FRotator(-90.f, 0.f, 0.f);
				Lamp.Light = GlpLamps::Spot(Building, Building->GetRootComponent(), FTransform(Way, At), Kind->Candela, Tungsten, Kind->Inner, Kind->Outer, Kind->Reach, false, nullptr, false);
				Lamp.Glow = GlpLamps::Glow(Building, Building->GetRootComponent(), FTransform(Way, At + Way.Vector() * 2.0), LampAssets, Tungsten,
					GlpLamps::DiscLuminance(Kind->Candela, Kind->Disc), Kind->Disc, GlpLamps::EGlow::Tail);
			}
			if (UPointLightComponent* Light = Lamp.Light.Get())
			{
				// Without MegaLights every room's shadows cost a map of their own: only near ones are lit there.
				const float Far = bMegaLightsAvailable ? 60000.f : 14000.f;
				Light->SetMaxDrawDistance(Far);
				Light->SetMaxDistanceFadeRange(0.2f * Far);
				Light->SetVisibility(false);
			}
			if (UStaticMeshComponent* Glow = Lamp.Glow.Get())
			{
				Glow->SetVisibility(false);
			}
			YardLamps.Add(Lamp);
		}
	}
	UE_LOG(LogGlpGame, Log, TEXT("night lamps: train %s, %d lit windows, %d yard lamps, %d in and on buildings"), TrainLamp.IsValid() ? TEXT("lamp made") : TEXT("no lamp"), Windows, InYards, YardLamps.Num() - InYards);
}

void AGlpGame::ShowNightLamps()
{
	// The yards' lamps and the train's windows dusk to dawn (WorldBuilder.LampsLit); the yards' shadows only through
	// MegaLights (the Godot version's cast none: a shadowed lamp each cost too much on the classic path). The train's lamp
	// casts none: it stands a few centimetres off the locomotive's front.
	const bool bLit = LampsLit();
	const bool bShadows = bLit && bMegaLightsAvailable;
	for (const FYardLamp& Lamp : YardLamps)
	{
		if (UPointLightComponent* Light = Lamp.Light.Get())
		{
			Light->SetVisibility(bLit);
			Light->SetCastShadows(bShadows || Lamp.bIndoors);
		}
		if (UStaticMeshComponent* Glow = Lamp.Glow.Get())
		{
			Glow->SetVisibility(bLit);
		}
	}
	if (TrainWindowLight)
	{
		TrainWindowLight->SetScalarParameterValue(TEXT("Lit"), bLit ? 1.f : 0.f);
	}
}

void AGlpGame::DipBeams(FGlpCarView& Car, float DeltaSeconds)
{
	if (!LampsLit() || !Car.Root())
	{
		return;
	}
	// In the rain a main beam lights the drops, not the road.
	bool bAlone = Current.weather != GLP_WEATHER_RAIN;
	const FTransform& Body = Car.Root()->GetActorTransform();
	const double Reach = MainBeam > 0.5f ? 25000.0 : 28000.0;
	for (const TUniquePtr<FGlpCarView>& Drone : TrafficCars)
	{
		if (const AActor* Other = Drone ? Drone->Root() : nullptr)
		{
			const FVector To = Other->GetActorLocation() - Body.GetLocation();
			bAlone &= To.SizeSquared() > FMath::Square(Reach) || FVector::DotProduct(To, -Body.GetUnitAxis(EAxis::Y)) < 0.7 * To.Size();
		}
	}
	MainBeam = FMath::FInterpConstantTo(MainBeam, bAlone ? 1.f : 0.f, DeltaSeconds, 5.f);
	Car.AimBeams(MainBeam);
}

void AGlpGame::SyncRetroreflection(const FGlpCarView* Car)
{
	// The marker posts' reflectors and the road paint's glass beads return the player's beams to them (M_Reflector,
	// M_RoadPaint): retroreflected light goes back to its source, so the drones' lamps return to the drones and only the
	// player's two count (in the showroom the two of the car on show). Written every frame while they are lit, once
	// when they go out.
	const USpotLightComponent* Left = Car ? Car->BeamLight(0) : nullptr;
	const USpotLightComponent* Right = Car ? Car->BeamLight(1) : nullptr;
	const bool bOn = Left && Right;
	if (!NightCollection || (!bOn && !bRetroShown))
	{
		return;
	}
	bRetroShown = bOn;
	UWorld* World = GetWorld();
	UKismetMaterialLibrary::SetScalarParameterValue(World, NightCollection, TEXT("LampOn"), bOn ? 1.f : 0.f);
	if (bOn)
	{
		auto Vector = [](const FVector& V) { return FLinearColor(static_cast<float>(V.X), static_cast<float>(V.Y), static_cast<float>(V.Z), 0.f); };
		UKismetMaterialLibrary::SetScalarParameterValue(World, NightCollection, TEXT("LampCandela"), Left->Intensity);
		UKismetMaterialLibrary::SetVectorParameterValue(World, NightCollection, TEXT("LampLeft"), Vector(Left->GetComponentLocation()));
		UKismetMaterialLibrary::SetVectorParameterValue(World, NightCollection, TEXT("LampRight"), Vector(Right->GetComponentLocation()));
		UKismetMaterialLibrary::SetVectorParameterValue(World, NightCollection, TEXT("LampForward"), Vector(Left->GetForwardVector()));
		UKismetMaterialLibrary::SetVectorParameterValue(World, NightCollection, TEXT("LampUp"), Vector(Left->GetUpVector()));
	}
}

void AGlpGame::TurnSkyRound(bool bAtOnce)
{
	UExponentialHeightFogComponent* Fog = RoundFog.Get();
	if (!Fog)
	{
		return;
	}
	const double Angle = FRotator::ClampAxis(RoundDrift * GetWorld()->GetTimeSeconds() - RoundYaw);
	// Every call sends the fog to the renderer anew: not each frame, but once in fifty seconds.
	if (bAtOnce || FMath::Abs(FRotator::NormalizeAxis(Angle - RoundShown)) > 1.0)
	{
		Fog->SetInscatteringColorCubemapAngle(static_cast<float>(Angle));
		RoundShown = Angle;
	}
}

void AGlpGame::LayPlants(const FGlpCarView* Car, float DeltaSeconds)
{
	const AActor* Root = Car ? Car->Root() : nullptr;
	if (!Root || !CarCollection)
	{
		return;
	}
	const FTransform& At = Root->GetActorTransform();
	const FBox& Box = Car->BodyBox();
	const FVector Middle = At.TransformPosition(FVector(Box.GetCenter().X, Box.GetCenter().Y, Car->GroundZ())), Up = At.GetUnitAxis(EAxis::Z);
	// A restart, a return to the road, a replay or another car leaves no trail across the country: no car drives 150 m/s.
	if (FVector::DistSquared(Middle, CarLast) > FMath::Square(100.0 + 15000.0 * DeltaSeconds))
	{
		CarWasAt = Middle;
	}
	CarLast = Middle;
	CarWasAt += (Middle - CarWasAt) * (1.0 - FMath::Exp(-DeltaSeconds / 0.8));
	auto Tell = [World = GetWorld(), Collection = CarCollection](const TCHAR* Name, const FVector& V, double W)
	{
		UKismetMaterialLibrary::SetVectorParameterValue(World, Collection, Name, FLinearColor(static_cast<float>(V.X), static_cast<float>(V.Y), static_cast<float>(V.Z), static_cast<float>(W)));
	};
	Tell(TEXT("CarAt"), Middle, 0.5 * Box.GetSize().Y);
	Tell(TEXT("CarAhead"), -At.GetUnitAxis(EAxis::Y), 0.5 * Box.GetSize().X - 6.0);   // the box has the mirrors in it
	Tell(TEXT("CarUp"), Up, 13.0);
	// Nothing lies down for a car on its side or on its roof: what is under its floor would then be pushed up into the air.
	Tell(TEXT("CarWake"), CarWasAt - Middle, FMath::Clamp((Up.Z - 0.4) / 0.3, 0.0, 1.0));
}

void AGlpGame::EndPlay(const EEndPlayReason::Type EndPlayReason)
{
	// The world is going away with every actor in it: only the simulation's session needs closing.
	CloseSession(false);
	Input.Detach();
	Updater.Shutdown();
	// The live gauges' pictures and the cloud shadows' material are held strongly and have this actor as their outer: kept, they would hold the whole world of a play session in the editor.
	Gauges.Reset();
	CloudShadows.Reset();
	ClockWork.Reset();
	DashLens.Reset();
	Birds.Reset();
	Roadside.Reset();
	Crash.Reset();
	if (TuneCatcher && GEngine && GEngine->GameViewport)
	{
		GEngine->GameViewport->RemoveViewportWidgetContent(TuneCatcher.ToSharedRef());
	}
	TuneCatcher.Reset();
	if (TuneJob.IsValid())
	{
		// The thread is let finish its files, but holds nobody up for a network that does not answer.
		TuneJob.WaitFor(FTimespan::FromSeconds(2.0));
	}
	if (LightHurry > 0.f)
	{
		// Ended while the light was still being hurried: the switches are the engine's, not this world's.
		LightHurry = KINDA_SMALL_NUMBER;
		HurryLight(1.f);
	}
	FrameGen.Close();
	if (bFrameCap && GEngine)
	{
		// Play in the editor: the editor gets its own frame rate back.
		GEngine->SetMaxFPS(FrameCapBefore);
	}
	Super::EndPlay(EndPlayReason);
}

void AGlpGame::CloseSession(bool bDestroyCopies)
{
	if (Crash)
	{
		Crash->End();
		Roadside->End();
	}
	TrafficCars.Reset();
	Ghost.Reset();
	if (Session && Library)
	{
		Library->Destroy(Session);
	}
	Session = 0;
	if (bDestroyCopies)
	{
		TArray<AActor*> Copies;
		for (AActor* Actor : TActorRange<AActor>(GetWorld()))
		{
			if (Actor->ActorHasTag(TEXT("GLP.Copy")))
			{
				Copies.Add(Actor);
			}
		}
		for (AActor* Copy : Copies)
		{
			Copy->Destroy();
		}
	}
}

void AGlpGame::ClearSkidMarks()
{
	if (Skids)
	{
		Skids->ClearInstances();
	}
	SkidNext = 0;
	for (int32 w = 0; w < 4; w++)
	{
		SkidLast[w].Reset();
		SkidStrength[w] = 0.f;
		SkidStrip[w] = INDEX_NONE;
	}
}

void AGlpGame::FallRain(float DeltaSeconds, const FVector& Eye, const FQuat& View)
{
	// The Godot version's rain (CameraRig.SetRain and LeadRain, 0.12, 0.53, 0.65): drops let go in a box 32 m across and
	// a metre deep, 10 m over the eye and 5 m ahead, at 9 to 11 m/s within 1.5 degrees of straight down, a little wind
	// pushing them on (0.7 m/s2 to Godot's +x) as they gain speed, each living 1.7 s. The box is led by where the eye
	// will be when the drops reach it: the camera's velocity, smoothed over a fifth of a second (a jump of the view is
	// not taken for one), times the 1.2 s a drop takes to fall below the eye; ahead of a car at 30 m/s there was
	// otherwise only fresh rain high up and the air before it looked dry. A streak is the drop's way past the eye while a
	// shutter stands open (0.90; until then all stood upright, 42 cm long and as wide as a finger): short and upright from
	// a standing car, long and coming at the eye from a fast one. The material fades it out within 1.2 to 4.5 m of the eye.
	if (!Rain || !Rain->IsVisible() || DeltaSeconds <= 0.f || Drops.IsEmpty())
	{
		return;
	}
	if (bRainEyeKnown)
	{
		const FVector Velocity = (Eye - RainEye) / DeltaSeconds;
		if (Velocity.SizeSquared() < FMath::Square(12000.0))
		{
			RainVelocity = FMath::Lerp(RainVelocity, Velocity, FMath::Min(DeltaSeconds / 0.2f, 1.f));
		}
	}
	RainEye = Eye;
	bRainEyeKnown = true;
	FVector Ahead = View.GetForwardVector();
	Ahead.Z = 0.0;
	Ahead = Ahead.GetSafeNormal(UE_SMALL_NUMBER, FVector::ForwardVector);
	const FVector Box = Eye + FVector(0.0, 0.0, 1000.0) + Ahead * 500.0 + RainVelocity * 1.2;
	static const FVector Push = GlpSpace::GodotLocalToUnreal(0.7, -1.5, 0.0);
	constexpr float Life = 1.7f;
	auto LetGo = [this, &Box](FDrop& Drop, float Age)
	{
		Drop.Position = Box + FVector(DropRandom.FRandRange(-1600.f, 1600.f), DropRandom.FRandRange(-1600.f, 1600.f), DropRandom.FRandRange(-50.f, 50.f));
		Drop.Velocity = DropRandom.VRandCone(-FVector::UpVector, FMath::DegreesToRadians(1.5f)) * DropRandom.FRandRange(900.f, 1100.f);
		Drop.Age = Age;
	};
	if (!bDropsSeeded)
	{
		// Start as if it had been raining: every drop somewhere in its fall.
		bDropsSeeded = true;
		for (FDrop& Drop : Drops)
		{
			const float Age = DropRandom.FRandRange(0.f, Life);
			LetGo(Drop, Age);
			Drop.Position += Drop.Velocity * Age + 0.5 * Push * Age * Age;
			Drop.Velocity += Push * Age;
		}
	}
	for (int32 i = 0; i < Drops.Num(); i++)
	{
		FDrop& Drop = Drops[i];
		Drop.Age += DeltaSeconds;
		if (Drop.Age >= Life)
		{
			LetGo(Drop, FMath::Fmod(Drop.Age, Life));
		}
		Drop.Velocity += Push * DeltaSeconds;
		Drop.Position += Drop.Velocity * DeltaSeconds;
		// The plane's Y along its way, its face (+Z) turned to the eye about it.
		const FVector Way = (RainVelocity - Drop.Velocity) * 0.022;   // cm in a forty-fifth of a second
		const FQuat Facing = FRotationMatrix::MakeFromYZ(Way.GetSafeNormal(UE_SMALL_NUMBER, FVector::UpVector),
			(Eye - Drop.Position).GetSafeNormal(UE_SMALL_NUMBER, FVector::ForwardVector)).ToQuat();
		DropTransforms[i] = FTransform(Facing, Drop.Position, FVector(0.007, FMath::Clamp(Way.Size() * 0.01, 0.1, 1.5), 1.0));
	}
	Rain->BatchUpdateInstancesTransforms(0, DropTransforms, true, false, true);
}

void AGlpGame::ClearPuffs()
{
	for (FPuff& Puff : PuffPool)
	{
		Puff.Life = 0.f;
	}
	for (int32 w = 0; w < 4; w++)
	{
		PuffLast[w].Reset();
		PuffDue[w][0] = PuffDue[w][1] = PuffDue[w][2] = 0.f;
	}
	TrafficSprayDue.Reset();
	TrafficSprayLast.Reset();
}

void AGlpGame::ThrowPuffs(float DeltaSeconds, const FVector& Eye)
{
	// As the Godot version's WheelDust: dust off the verge and the plain while a wheel runs there faster than 5 m/s, full
	// at 30; the pale smoke of rubber while a tyre slides hard on the road (its slip intensity, VehicleSim.SlipIntensity,
	// from 0.55, full at 0.95, less when the car barely moves); on a wet road a fine mist of spray from 8 m/s, full at
	// 33, by the road's wetness, behind the player's wheels and the traffic's rear wheels (0.62), and up to two and a half
	// times as much where the wheel runs through standing water (0.93, wheel_water). A kind's puffs per
	// emitter over a puff's life at full; each rising at 0.4 to 1.6 m/s within 70 degrees of up, slowed by 1.5 to
	// 3 m/s2 and carried downwind, growing and thinning out to nothing. None in the replay. -GlpPuffTest throws all
	// three from every wheel.
	// Spray is no smoke (0.95): it leaves the tyre over its whole lower half, a share of it is carried along in the car's wake and comes to rest within a second, so that it closes to one low veil behind the car
	// instead of two plumes, and its water has the sky's grey: with the sky light's own blue it was the smoke of rubber.
	// Still two balls of cotton behind the rear wheels above 90 km/h (0.96): most of it now comes up between them too (Across), lives longer, thinner and greyer, as a sheet that hangs behind the car.
	struct FKind
	{
		float Life, Start, End, Lift, Opacity, PerEmitter;
		FLinearColor Colour;
		float Wake = 0.f;     // the share of the wheel's own speed it is given
		float Spread = 0.f;   // the share of the puffs thrown between the wheel and the car's middle, and how far they scatter (metres)
	};
	static const FKind Dust{ 1.9f, 0.6f, 2.8f, 0.f, 0.42f, 84.f, FLinearColor(FColor(150, 131, 110)), 0.f, 0.5f };
	static const FKind Smoke{ 2.2f, 0.8f, 3.0f, 15.f, 0.9f, 48.f, FLinearColor(FColor(219, 219, 222)) };   // sRGB 0.86, 0.86, 0.87
	static const FKind Spray{ 1.5f, 0.55f, 2.9f, 12.f, 0.10f, 200.f, FLinearColor(FColor(168, 171, 175)), 0.5f, 0.65f };
	static const bool bTest = FParse::Param(FCommandLine::Get(), TEXT("GlpPuffTest"));
	// Owed puffs of a kind for an emitter that moved from From to To this frame, thrown spread along that path: at
	// speed a wheel covers half a metre between frames, and in one spot the puffs came out in clumps.
	auto Throw = [this, DeltaSeconds](const FKind& Kind, const FVector& From, const FVector& To, float Amount, float& Due, const FVector& Across = FVector::ZeroVector)
	{
		if (Amount <= 0.02f)
		{
			Due = 0.f;
			return;
		}
		const FVector Carried = Kind.Wake > 0.f ? (To - From) * (Kind.Wake / DeltaSeconds) : FVector::ZeroVector;
		for (Due += Amount * Kind.PerEmitter / Kind.Life * DeltaSeconds; Due >= 1.f; Due -= 1.f)
		{
			FPuff& Puff = PuffPool[PuffNext];
			PuffNext = (PuffNext + 1) % PuffPool.Num();
			Puff.Position = FMath::Lerp(From, To, PuffRandom.FRand()) + FVector(0.0, 0.0, Kind.Lift);
			Puff.Velocity = PuffRandom.VRandCone(FVector::UpVector, FMath::DegreesToRadians(70.f)) * PuffRandom.FRandRange(40.f, 160.f);
			Puff.Drag = 0.f;
			if (Kind.Spread > 0.f)
			{
				Puff.Position += PuffRandom.VRand() * FVector(25.0, 25.0, 0.0) * Kind.Spread + (PuffRandom.FRand() < Kind.Spread ? Across * PuffRandom.FRand() : FVector::ZeroVector);
			}
			if (Kind.Wake > 0.f)
			{
				// It is seen where it leaves the tread behind the tyre, never before the tyre: a wet tyre is the darkest thing in the picture, and from behind the car stood on legs of glass.
				Puff.Position += PuffRandom.VRand() * FVector(18.0, 18.0, 0.0) + FVector(0.0, 0.0, PuffRandom.FRandRange(0.f, 22.f)) - (To - From).GetSafeNormal() * PuffRandom.FRandRange(35.f, 70.f);
				Puff.Velocity = Puff.Velocity * 1.4 + Carried * PuffRandom.FRandRange(0.4f, 1.6f);
				Puff.Drag = 1.7f;
			}
			Puff.Age = 0.f;
			Puff.Life = Kind.Life;
			Puff.StartSize = Kind.Start;
			Puff.EndSize = Kind.End;
			Puff.Damping = PuffRandom.FRandRange(150.f, 300.f);
			Puff.Opacity = Kind.Opacity;
			Puff.Colour = Kind.Colour;
		}
	};
	FGlpCarView* Car = PlayerCar();
	const float Wet = FMath::Clamp(Current.wetness, 0.f, 1.f);
	if (Puffs && Car && Car->Root() && Current.phase == GLP_PHASE_DRIVING && DeltaSeconds > 0.f)
	{
		const float Speed = FVector(Current.velocity[0], Current.velocity[1], Current.velocity[2]).Size();
		const FVector Up = Car->Root()->GetActorUpVector();
		const FVector Track = (Car->WheelHub(3) - Car->WheelHub(2)) * 0.5;   // from the left rear wheel to the car's middle
		for (int32 w = 0; w < 4; w++)
		{
			const FVector Across = w == 2 ? Track : w == 3 ? -Track : FVector::ZeroVector;
			const FVector Contact = Car->WheelHub(w) - Up * (CarSpec.wheel_radius * 100.f);
			const FVector From = PuffLast[w].Get(Contact);
			PuffLast[w] = Contact;
			const float Slip = FMath::Clamp(FMath::Max(FMath::Abs(Current.wheel_slip_ratio[w]) * 2.5f, FMath::Abs(Current.wheel_slip_angle[w]) * 4.f) - 0.25f, 0.f, 1.f);
			const bool bRoad = Current.wheel_contact[w] != 0 && Current.wheel_surface[w] == GLP_SURFACE_ROAD;
			const bool bGrass = Current.wheel_contact[w] != 0 && Current.wheel_surface[w] == GLP_SURFACE_GRASS;
			Throw(Dust, From, Contact, bTest ? 1.f : bGrass ? FMath::Clamp((Speed - 5.f) / 25.f, 0.f, 1.f) : 0.f, PuffDue[w][0], Across);
			Throw(Smoke, From, Contact, bTest ? 1.f : bRoad ? FMath::Clamp((Slip - 0.55f) / 0.4f, 0.f, 1.f) * FMath::Clamp(Speed / 6.f + 0.3f, 0.f, 1.f) : 0.f, PuffDue[w][1]);
			const float Deep = FMath::Clamp((Current.wheel_water[w] - 0.5f) / 3.f, 0.f, 1.f);
			Throw(Spray, From, Contact, bTest ? 0.45f : bRoad ? Wet * FMath::Clamp((Speed - 8.f * (1.f - 0.6f * Deep)) / 25.f, 0.f, 1.f) * (0.45f + 0.7f * Deep) : 0.f, PuffDue[w][2], Across);
		}
		// The traffic's spray: behind each drone's rear wheels, 0.75 m out from its centre, 1.3 m back, at the road (its
		// Godot frame); the drones have no wheels in the simulation.
		// A truck and a bus (0.92) throw it from their own rear wheels, four tyres abreast: more of it, higher and longer in the air.
		static const FKind HeavySpray{ 1.8f, 0.8f, 3.8f, 20.f, 0.10f, 250.f, Spray.Colour, 0.5f, 0.65f };
		const int32 Drones = FMath::Min(TrafficCars.Num(), Bodies.Num());
		TrafficSprayDue.SetNum(Drones * 2);
		TrafficSprayLast.SetNum(Drones * 2);
		for (int32 i = 0; i < Drones; i++)
		{
			const AActor* Drone = TrafficCars[i] ? TrafficCars[i]->Root() : nullptr;
			const float Amount = Drone && (Wet > 0.f || bTest) ? FMath::Max(Wet, bTest ? 1.f : 0.f) * FMath::Clamp((FMath::Abs(Bodies[i].speed) - 8.f) / 25.f, 0.f, 1.f) * 0.45f : 0.f;
			const bool bHeavy = DroneBodies.IsValidIndex(i) && DroneBodies[i].kind != GLP_DRONE_CAR;
			for (int32 Side = 0; Side < 2; Side++)
			{
				const int32 e = i * 2 + Side;
				if (Amount <= 0.02f)
				{
					TrafficSprayLast[e].Reset();
					TrafficSprayDue[e] = 0.f;
					continue;
				}
				const FVector At = bHeavy ? TrafficCars[i]->WheelHub(2 + Side) - Drone->GetActorUpVector() * (DroneBodies[i].wheel_radius * 90.f)
					: Drone->GetActorTransform().TransformPosition(GlpSpace::GodotLocalToUnreal(Side ? 0.75 : -0.75, -0.5, 1.3));
				const FVector From = TrafficSprayLast[e].Get(At);
				TrafficSprayLast[e] = At;
				Throw(bHeavy ? HeavySpray : Spray, From, At, Amount, TrafficSprayDue[e], Drone->GetActorTransform().TransformVector(GlpSpace::GodotLocalToUnreal(Side ? -0.75 : 0.75, 0.0, 0.0)));
			}
		}
	}
	else
	{
		for (int32 w = 0; w < 4; w++)
		{
			PuffLast[w].Reset();
		}
		for (TOptional<FVector>& Last : TrafficSprayLast)
		{
			Last.Reset();
		}
	}
	if (!Puffs)
	{
		return;
	}
	// The Godot version's particle gravity, (-3.776, 0.25, -1.32) m/s2 in its world frame, downwind (to its -x and -z)
	// and a little up; Godot's (x, y, z) is Unreal's (x, z, y), not the simulation's mapping (SimToUnreal negates z).
	static const FVector Drift = GlpSpace::GodotLocalToUnreal(-3.776, 0.25, -1.32);
	bool bAny = false;
	for (int32 i = 0; i < PuffPool.Num(); i++)
	{
		FPuff& Puff = PuffPool[i];
		float* Data = &PuffData[i * 4];
		if (Puff.Life > 0.f)
		{
			Puff.Age += DeltaSeconds;
			if (Puff.Age >= Puff.Life)
			{
				Puff.Life = 0.f;
			}
		}
		if (Puff.Life <= 0.f)
		{
			PuffTransforms[i] = FTransform(FQuat::Identity, Eye, FVector::ZeroVector);
			Data[0] = 0.f;
			continue;
		}
		bAny = true;
		Puff.Velocity += Drift * DeltaSeconds;
		Puff.Velocity *= FMath::Exp(-Puff.Drag * DeltaSeconds);
		const double Speed = Puff.Velocity.Size();
		if (Speed > 0.0)
		{
			Puff.Velocity *= FMath::Max(Speed - Puff.Damping * DeltaSeconds, 0.0) / Speed;
		}
		Puff.Position += Puff.Velocity * DeltaSeconds;
		const float T = Puff.Age / Puff.Life;
		// The plane is a metre across; it faces the eye (its +Z towards it).
		const FVector ToEye = (Eye - Puff.Position).GetSafeNormal(UE_SMALL_NUMBER, FVector::UpVector);
		PuffTransforms[i] = FTransform(FRotationMatrix::MakeFromZ(ToEye).ToQuat(), Puff.Position, FVector(FMath::Lerp(Puff.StartSize, Puff.EndSize, T)));
		Data[0] = Puff.Opacity * (1.f - T) * (Puff.Drag > 0.f ? -FMath::Min(Puff.Age / 0.12f, 1.f) : 1.f);     // below nothing: water, which M_Puff draws finer
		Data[1] = Puff.Colour.R;
		Data[2] = Puff.Colour.G;
		Data[3] = Puff.Colour.B;
	}
	if (!bAny && !bPuffsShown)
	{
		return;
	}
	bPuffsShown = bAny;
	// The instance data manager sends the changed instances and their bounds at the end of the frame; marking the
	// render state dirty as well rebuilt the whole scene proxy every frame.
	Puffs->BatchUpdateInstancesTransforms(0, PuffTransforms, true, false, true);
	Puffs->SetCustomData(0, PuffPool.Num() - 1, PuffData, false);
}

void AGlpGame::LaySkidMarks()
{
	// As the Godot version's SkidMarks: a wheel on the road marks it from 0.32 of its slip intensity (the squeal's measure,
	// VehicleSim.SlipIntensity), so a tyre at the edge of its grip squeals before it marks; a strip from its last contact
	// to the present one, 1.5 cm over the road, 21 cm wide; 6000 strips, the oldest giving way. How dark it is follows the slip along the way and not at once: rubber comes off a tyre as it heats,
	// so a mark comes in over a metre or two, and it thins out where the tyre grips again.
	constexpr int32 Capacity = 6000;
	constexpr float Least = 0.03f;      // fainter than this a mark is over
	FGlpCarView* Car = PlayerCar();
	const bool bWreck = Crash && Crash->Wrecked();      // slides on on wheels that no longer turn
	if (!Skids || !Car || !Car->Root() || (Current.phase != GLP_PHASE_DRIVING && !bWreck))
	{
		for (int32 w = 0; w < 4; w++)
		{
			SkidLast[w].Reset();
			SkidStrength[w] = 0.f;
		}
		return;
	}
	const FVector Up = Car->Root()->GetActorUpVector();
	for (int32 w = 0; w < 4; w++)
	{
		const float Intensity = bWreck ? 1.f : FMath::Clamp(FMath::Max(FMath::Abs(Current.wheel_slip_ratio[w]) * 2.5f, FMath::Abs(Current.wheel_slip_angle[w]) * 4.f) - 0.25f, 0.f, 1.f);
		const bool bOnRoad = Current.wheel_contact[w] && Current.wheel_surface[w] == GLP_SURFACE_ROAD && !(bWreck && Crash->WheelGone(w));
		const float Wanted = FMath::SmoothStep(0.32f, 0.80f, Intensity);
		if (!bOnRoad || (Wanted <= 0.f && SkidStrength[w] < Least))
		{
			// A wheel that leaves the road in the middle of its mark: the last strip still thins out to its end.
			if (SkidStrength[w] >= Least && Skids->IsValidInstance(SkidStrip[w]))
			{
				Skids->SetCustomDataValue(SkidStrip[w], 1, 0.f);
			}
			SkidLast[w].Reset();
			SkidStrength[w] = 0.f;
			SkidStrip[w] = INDEX_NONE;
			continue;
		}
		const FVector Contact = Car->WheelHub(w) - Up * (CarSpec.wheel_radius * 100.f - 1.5f);
		if (!SkidLast[w].IsSet())
		{
			SkidLast[w] = Contact;
			continue;
		}
		const FVector From = SkidLast[w].GetValue();
		const FVector Along = Contact - From;
		const double Length = Along.Size();
		if (Length < 20.0)
		{
			continue;
		}
		if (Length < 300.0)
		{
			const float Before = SkidStrength[w], Metres = static_cast<float>(Length) * 0.01f;
			SkidStrength[w] = FMath::Lerp(Before, Wanted, 1.f - FMath::Exp(-Metres / (Wanted > Before ? 0.7f : 0.9f)));
			const float Ends[4] = { Before, SkidStrength[w], SkidRun[w], SkidRun[w] + Metres };
			SkidRun[w] = FMath::Fmod(Ends[3], 1000.f);
			const FTransform Strip(FRotationMatrix::MakeFromXZ(Along, Up).ToQuat(), (From + Contact) * 0.5, FVector(Length / 100.0, 0.21, 1.0));
			SkidStrip[w] = SkidNext;
			if (Skids->GetInstanceCount() < Capacity)
			{
				Skids->AddInstance(Strip, true);
			}
			else
			{
				// Teleported, and through the instance data manager rather than a rebuild of the 6000-strip proxy.
				Skids->UpdateInstanceTransform(SkidNext, Strip, true, false, true);
			}
			Skids->SetCustomData(SkidNext, MakeArrayView(Ends, 4));
			SkidNext = (SkidNext + 1) % Capacity;
		}
		SkidLast[w] = Contact;
	}
}

void AGlpGame::NewSession()
{
	Scores.Dismiss();
	bScoreOffered = false;
	DoneFor = 0.f;
	RoomCar = INDEX_NONE;
	CloseSession(true);
	SkyTurn += DriveTime > 10.f ? 1 : 0;   // a game was driven: the next has another sky; stepping through the cars on the title screen keeps it
	// The credit's weather: -GlpWeather for an automated run, otherwise the player's choice (clear by default; 4 has
	// the core draw one for every credit, as the Godot version's RANDOM does).
	const int32 Choice = FixedWeather >= 0 ? FixedWeather : WeatherChoice;
	const int32 WeatherFlags = Choice == 4 ? GLP_RANDOM_WEATHER : (FMath::Clamp(Choice, 0, 3) << GLP_WEATHER_SHIFT);
	const int32 HeavyFlag = Heavies[0] && Heavies[1] ? GLP_HEAVY_TRAFFIC : 0;
	const int32 TrafficFlags = Density() > 0 ? GLP_TRAFFIC | HeavyFlag | (Density() << GLP_TRAFFIC_SHIFT) : 0;
	Session = Library->Create(CarIndex, TrafficFlags | (bSpeedRoute ? GLP_SPEED_ROUTE : 0) | WeatherFlags);
	SessionTraffic = TrafficChoice;
	if (!Session)
	{
		UE_LOG(LogGlpGame, Error, TEXT("no session: %s"), *Library->LastError());
		return;
	}
	Library->CarSpec(CarIndex, &CarSpec);
	Input.WholeLock = CarSpec.whole_lock;
	CarNameText = CarNames[CarIndex];
	FrameGen.Hold(1.0);
	LoadBestLap();
	for (int32 i = 0; i < Cars.Num(); i++)
	{
		if (Cars[i])
		{
			Cars[i]->SetVisible(i == CarIndex);
			Cars[i]->SetInside(false);
		}
	}
	// Every car in its paint: a run's own paint (-GlpPaint) is the driven car's, whichever car that has become (a step
	// on the title screen, a tour's next car), and the one driven before is back in the paint its settings keep.
	SyncPaints();
	bInsideShown = false;
	// The glass's picture comes off with the cars' marks (SetInside above): the next frame from the seat puts both back,
	// on the car driven now (SyncWindscreen).
	if (bWindscreenShown)
	{
		Camera->PostProcessSettings.WeightedBlendables.Array.RemoveAll([this](const FWeightedBlendable& Blendable) { return Blendable.Object == Windscreen; });
		bWindscreenShown = false;
	}
	ClearSkidMarks();
	ClearPuffs();
	const FEyePoint& Eye = EyePoints[FMath::Clamp(CarSpec.style, 0, (int32)UE_ARRAY_COUNT(EyePoints) - 1)];
	Rig.Eye = FVector3f(-0.38f, Eye.Height - CarSpec.cg_height, Eye.Back);
	// A prepared model's own eye (GLP.Eye, build_scene.py), as CarView takes the model's Eye node (0.74): the cockpit
	// is then the model's own cabin seen from its driver's seat. The table above is the lofted cars'.
	if (const FGlpCarView* Car = PlayerCar(); Car && Car->Root())
	{
		if (const AActor* EyeActor = Car->Find(TEXT("GLP.Eye")))
		{
			// The car's Unreal frame in centimetres; Unreal's (x, y, z) there is Godot's (x, z, y) (GlpSpace).
			const FVector Local = Car->Root()->GetActorTransform().InverseTransformPosition(EyeActor->GetActorLocation()) / 100.0;
			Rig.Eye = FVector3f(static_cast<float>(Local.X), static_cast<float>(Local.Z), static_cast<float>(Local.Y));
		}
		// The windscreen's lower edge on the car's middle line (0.80, GLP.Cowl: prepare_model_car.py's Cowl), from which
		// the drops and the wipers are laid on the glass (SyncWindscreen). A car without one: 25 cm under the model's
		// eye and 60 cm ahead of it, where build_scene.py puts the cabin's sill for such a car.
		CowlLocal = FVector(0.0, (Rig.Eye.Z - 0.60) * 100.0, (Rig.Eye.Y - 0.25) * 100.0);
		if (const AActor* Cowl = Car->Find(TEXT("GLP.Cowl")))
		{
			const FVector Local = Car->Root()->GetActorTransform().InverseTransformPosition(Cowl->GetActorLocation());
			CowlLocal = FVector(0.0, Local.Y, Local.Z);
		}
	}
	// The seat as the game corrects it (0.78): the eye, the lens, and the dials and the wheel where they stood wrong.
	const FGlpCockpit Seat = Cockpit();
	Rig.Eye += Seat.Eye;
	Rig.CockpitFov = FixedFov > 0.f ? FixedFov : Seat.Fov > 0.f ? Seat.Fov : FGlpCameraRig::SeatFov;
	Rig.CockpitDrop = FixedDrop >= 0.f ? FixedDrop : Seat.Drop >= 0.f ? Seat.Drop : FGlpCameraRig::SeatDrop;
	if (FGlpCarView* Car = PlayerCar())
	{
		Car->SetCockpit(Seat);
	}
	Rig.CgHeight = CarSpec.cg_height;
	Rig.Reset();
	Input.Reset();
	DrivingTime = 0.f;
	RolledTime = 0.f;
	DriveTime = 0.f;
	Dash = 0.f;

	// Knocked signs stand up again for the new credit, as the simulation's do.
	if (Signs.IsEmpty())
	{
		MapProps();
	}
	Tipping.Reset();
	for (const TPair<int32, FSign>& Sign : Signs)
	{
		if (AActor* Actor = Sign.Value.Actor.Get())
		{
			Actor->SetActorRotation(Sign.Value.Rest);
		}
	}

	// The drones (0.74), as the Godot version's since 0.70 (Bootstrap.TrafficCars, CarView.TrafficPaints): every car with
	// a model in turn, the everyday ones between the sports cars, each in the next of the road's twelve colours, counting
	// on from the last credit's, so no two drones of a credit look alike; the Ferraris (the flat-twelve and the 458)
	// keep their own red. Until 0.73 only the three everyday saloons drove here, in the original's three paints.
	static const int32 Traffic[] = { 5, 2, 6, 8, 7, 13, 12, 4, 3, 0, 1 };
	static const FColor TrafficPaints[] = { FColor(224, 224, 217), FColor(15, 28, 77), FColor(158, 15, 15), FColor(158, 156, 158),
		FColor(18, 56, 33), FColor(194, 173, 133), FColor(9, 9, 10), FColor(107, 148, 189), FColor(84, 13, 18), FColor(204, 153, 41),
		FColor(84, 87, 89), FColor(71, 46, 28) };
	const int32 Drones = Library->Traffic(Session, nullptr, 0);
	TrafficModels.Reset();
	bRetroShown = true;   // written again on the first frame
	Bodies.SetNum(FMath::Max(Drones, 1));
	Library->Traffic(Session, Bodies.GetData(), Bodies.Num());
	DroneBodies.Init(glp_traffic_body{}, Bodies.Num());
	Library->TrafficBodies(Session, DroneBodies.GetData(), DroneBodies.Num());
	// The mirror's picture is drawn without shadows (RearMirror), and a truck close behind floated over the road in it: each drone carries the dark under its floor with it, for that picture alone (0.93).
	auto Shade = [this](const FGlpCarView& Drone)
	{
		UMaterialInterface* Dark = SkidMaterial.LoadSynchronous();
		if (!Drone.Root() || !Dark || !LampAssets.Plane)
		{
			return;
		}
		const FBox& Box = Drone.BodyBox();
		UStaticMeshComponent* Patch = NewObject<UStaticMeshComponent>(Drone.Root(), TEXT("MirrorShade"));
		Patch->SetMobility(EComponentMobility::Movable);
		Patch->SetStaticMesh(LampAssets.Plane);
		Patch->SetMaterial(0, Dark);
		Patch->SetCustomPrimitiveDataFloat(0, 1.f);   // M_SkidMark: a patch, not a strip
		Patch->SetCastShadow(false);
		Patch->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Patch->bVisibleInSceneCaptureOnly = true;
		Patch->bVisibleInRayTracing = false;
		Patch->bAffectDynamicIndirectLighting = false;
		Patch->TranslucencySortPriority = -2;
		Patch->SetupAttachment(Drone.Root()->GetRootComponent());
		Patch->SetRelativeLocation(FVector(Box.GetCenter().X, Box.GetCenter().Y, Drone.GroundZ() + 4.0));
		Patch->SetRelativeScale3D(FVector(Box.GetSize().X * 0.0116, Box.GetSize().Y * 0.0108, 1.0));   // the plane is a metre wide
		Patch->RegisterComponent();
	};
	for (int32 i = 0; i < Drones; i++)
	{
		if (const int32 Heavy = DroneBodies[i].kind - GLP_DRONE_TRUCK; Heavy >= 0 && Heavy < UE_ARRAY_COUNT(Heavies) && Heavies[Heavy])
		{
			// The truck and the bus (0.92) in their own paint, numbered after the catalogue's cars.
			if (TUniquePtr<FGlpCarView> Copy = Heavies[Heavy]->Clone(GetWorld(), FString::Printf(TEXT("Drone%d"), i), nullptr, nullptr))
			{
				Copy->Root()->Tags.Add(TEXT("GLP.Copy"));
				Shade(*Copy);
				TrafficCars.Add(MoveTemp(Copy));
				TrafficModels.Add(Cars.Num() + Heavy);
			}
			continue;
		}
		const int32 Serial = DroneSerial++ % (UE_ARRAY_COUNT(Traffic) * UE_ARRAY_COUNT(TrafficPaints));
		const int32 Index = Traffic[Serial % UE_ARRAY_COUNT(Traffic)];
		FGlpCarView* Source = Cars.IsValidIndex(Index) && Cars[Index] ? Cars[Index].Get() : Cars[0].Get();
		const FLinearColor Colour(TrafficPaints[Serial % UE_ARRAY_COUNT(TrafficPaints)]);
		const bool bOwnPaint = Index == 0 || Index == 8;
		if (TUniquePtr<FGlpCarView> Copy = Source->Clone(GetWorld(), FString::Printf(TEXT("Drone%d"), i), bOwnPaint ? nullptr : &Colour, nullptr))
		{
			Copy->Root()->Tags.Add(TEXT("GLP.Copy"));
			Shade(*Copy);
			TrafficCars.Add(MoveTemp(Copy));
			TrafficModels.Add(Index);
		}
	}
	Library->GetState(Session, &Current);
	// Where a credit starts, for the showroom (0.79): the cars it shows stand there without a session of their own, each
	// with its centre of gravity its own height over that road.
	FMemory::Memcpy(StartPosition, Current.position, sizeof(StartPosition));
	FMemory::Memcpy(StartOrientation, Current.orientation, sizeof(StartOrientation));
	StartGround = Current.position[1] - CarSpec.cg_height;
	bStartKnown = true;
	// The credit's hour (0.77), as the Godot version's: -GlpLight for an automated run, otherwise the player's choice (the
	// day by default; random draws one of the four for every credit).
	BeginClock();
	SessionWeather = WeatherChoice;
	SessionLight = LightChoice;
	ApplyWeather();
	if (Current.grudge_match)
	{
		BuildGhost();
	}
	FitOutCockpit();
	if (Crash)
	{
		Crash->Begin(Session, CarIndex, PlayerCar(), CarSpec);
		Roadside->Begin(Session);
	}
	if (Birds)
	{
		Birds->Begin(Awake(), Current.weather < GLP_WEATHER_WET);
	}
	if (Audio)
	{
		Audio->SetCar(CarSpec.style);
	}
	if (Instruments)
	{
		Instruments->ResetOdometer();
		Gauges->Reset();
	}
	if (bAttract)
	{
		Library->ChooseTransmission(Session, AttractGearbox);
	}
	Library->GetState(Session, &Current);
	MessageText = Library->Message(Session);
	UE_LOG(LogGlpGame, Log, TEXT("new session: %s, %d drones, %s, %s view"), *CarNameText, Drones,
		Current.grudge_match ? TEXT("ghost of the best lap") : TEXT("no ghost"), ViewTag());
}

void AGlpGame::BuildGhost()
{
	// The best lap's ghost: the player's car again, see-through and without a shadow (CarView.MakeGhost).
	if (Ghost || !PlayerCar())
	{
		return;
	}
	Ghost = PlayerCar()->Clone(GetWorld(), TEXT("Ghost"), nullptr, GhostMaterial.LoadSynchronous());
	if (Ghost)
	{
		Ghost->Root()->Tags.Add(TEXT("GLP.Copy"));
		Ghost->SetVisible(false);
	}
}

FGlpCarView* AGlpGame::PlayerCar() const
{
	return Cars.IsValidIndex(CarIndex) ? Cars[CarIndex].Get() : nullptr;
}

void AGlpGame::FitOutCockpit()
{
	FGlpCarView* Car = PlayerCar();
	if (!Car || !Car->Root())
	{
		return;
	}
	// What a cabin made again shows of itself: a gear in its own display needs none on the screen.
	bGearOnFace = false;
	for (const TPair<AActor*, FString>& Live : Car->FindWith(TEXT("GLP.Live.")))
	{
		bGearOnFace |= Live.Value.StartsWith(TEXT("gear")) || Live.Value.StartsWith(TEXT("lcd"));
	}
	bPanelFace = false;
	// The binnacle face shows the instrument panel (CarView.MountInstruments), lit from within.
	if (AActor* Dials = Car->Find(TEXT("GLP.Dials")); Dials && Instruments)
	{
		bPanelFace = true;
		if (UMaterialInterface* Base = InstrumentsMaterial.LoadSynchronous())
		{
			TArray<UStaticMeshComponent*> Meshes;
			Dials->GetComponents<UStaticMeshComponent>(Meshes);
			for (UStaticMeshComponent* Mesh : Meshes)
			{
				if (FGlpCarView::IsMark(Mesh))
				{
					continue;
				}
				UMaterialInstanceDynamic* Face = UMaterialInstanceDynamic::Create(Base, Mesh);
				Face->SetTextureParameterValue(TEXT("Panel"), Instruments->Texture());
				Mesh->SetMaterial(0, Face);
			}
		}
	}

	// A cabin made again for 0.90 has printed faces with needles of their own; what changes on a face is a small picture on a quad.
	for (const TPair<AActor*, FString>& Live : Car->FindWith(TEXT("GLP.Live.")))
	{
		TArray<UStaticMeshComponent*> Meshes;
		Live.Key->GetComponents<UStaticMeshComponent>(Meshes);
		for (UStaticMeshComponent* Mesh : Meshes)
		{
			if (!Gauges || FGlpCarView::IsMark(Mesh) || !Mesh->GetMaterial(0))
			{
				continue;
			}
			UMaterialInstanceDynamic* Face = Cast<UMaterialInstanceDynamic>(Mesh->GetMaterial(0));
			Face = Face ? Face : UMaterialInstanceDynamic::Create(Mesh->GetMaterial(0), Mesh);
			Face->SetTextureParameterValue(TEXT("Panel"), Gauges->Live(this, Live.Value));
			Mesh->SetMaterial(0, Face);
		}
	}

	// The rear-view mirror (RearMirror): a camera at the glass looking straight back along the car and a touch
	// down to the road, its picture on the glass flipped left to right by the material. It starts 2.7 m out,
	// past the car's own tail, so the cabin does not fill the glass; it renders without Lumen, which keeps a
	// second view of the world cheap at this size.
	AActor* Glass = Car->Find(TEXT("GLP.MirrorGlass"));
	UMaterialInterface* GlassBase = MirrorMaterial.LoadSynchronous();
	if (!Glass || !GlassBase || !Mirror)
	{
		return;
	}
	if (!Mirror->TextureTarget)
	{
		// The scene's light before exposure and tone mapping: the glass then shows it through the main view's own
		// camera settings, so the picture behind matches the one ahead.
		UTextureRenderTarget2D* Target = NewObject<UTextureRenderTarget2D>(this);
		Target->RenderTargetFormat = RTF_RGBA16f;
		Target->ClearColor = FLinearColor::Black;
		// Half as many pixels again as the glass has on the screen each way, and its smaller copies: a capture has no anti-aliasing of its own,
		// and drawn at the glass's own size (768 x 216 until 0.90) wires came out as rows of dots and leaves as single ones.
		if (MirrorSize == FIntPoint::ZeroValue)
		{
			MirrorSize = WindowSize().Y > 1500 ? FIntPoint(1536, 432) : FIntPoint(1152, 324);
		}
		Target->bAutoGenerateMips = true;
		Target->MipsSamplerFilter = TF_Bilinear;
		Target->InitAutoFormat(MirrorSize.X, MirrorSize.Y);
		Mirror->TextureTarget = Target;
		Mirror->CaptureSource = ESceneCaptureSource::SCS_SceneColorHDRNoAlpha;
		// 26 degrees vertical (the Godot mirror camera's Fov); M_MirrorView counts on both angles.
		Mirror->FOVAngle = FMath::RadiansToDegrees(2.f * FMath::Atan(FMath::Tan(FMath::DegreesToRadians(13.f)) * 768.f / 216.f));
		Mirror->bOverride_CustomNearClippingPlane = true;
		Mirror->CustomNearClippingPlane = 270.f;
		Mirror->PostProcessSettings.bOverride_DynamicGlobalIlluminationMethod = true;
		Mirror->PostProcessSettings.DynamicGlobalIlluminationMethod = EDynamicGlobalIlluminationMethod::None;
		Mirror->PostProcessSettings.bOverride_ReflectionMethod = true;
		Mirror->PostProcessSettings.ReflectionMethod = EReflectionMethod::None;
		Mirror->ShowFlags.SetMotionBlur(false);
		// A second view of the world is paid for in GPU time (the profile of a lap: 53 fps with it drawn in full
		// every frame). The small picture leaves out shadows, clouds and the screen-space effects, as the Godot version
		// gives its mirror a lighter environment, and is not always drawn every frame (TakeMirror).
		Mirror->ShowFlags.SetDynamicShadows(false);
		Mirror->ShowFlags.SetCloud(false);
		Mirror->ShowFlags.SetDistanceFieldAO(false);
		Mirror->ShowFlags.SetVolumetricFog(false);
		Mirror->ShowFlags.SetAmbientOcclusion(false);
		Mirror->ShowFlags.SetScreenSpaceReflections(false);
	}
	const AActor* Root = Car->Root();
	const FVector Back = Root->GetActorRightVector();   // the car's local +Y: its nose is -Y
	const FVector Up = Root->GetActorUpVector();
	const FVector Look = Back * FMath::Cos(0.03f) - Up * FMath::Sin(0.03f);
	Mirror->AttachToComponent(Root->GetRootComponent(), FAttachmentTransformRules::KeepRelativeTransform);
	Mirror->SetWorldLocationAndRotation(Glass->GetActorLocation(), FRotationMatrix::MakeFromXZ(Look, Up).ToQuat());
	// The outside mirrors borrow the same picture of the road behind, each its own part of it (M_MirrorView): in Lumen's
	// reflections their polished glass showed a dark, noisy smear from the seat, and a model's glass is turned as its maker
	// left it, not to the driver. Outside, where the picture is not kept current, all three keep their glass: a picture last
	// taken by day blazed in the car like a lamp when the next credit was a night's (0.91).
	ShowSideMirrors(false);
	SideMirrors.Reset();
	SideMirrorGlass.Reset();
	SideMirrorView = UMaterialInstanceDynamic::Create(GlassBase, this);
	SideMirrorView->SetTextureParameterValue(TEXT("View"), Mirror->TextureTarget);
	TArray<UStaticMeshComponent*> Meshes;
	Glass->GetComponents<UStaticMeshComponent>(Meshes);
	for (UStaticMeshComponent* Mesh : Meshes)
	{
		if (FGlpCarView::IsMark(Mesh))
		{
			continue;
		}
		SideMirrors.Add(Mesh);
		SideMirrorGlass.Add(Mesh->GetMaterial(0));
		Mesh->SetCustomPrimitiveDataFloat(0, 0.f);
	}
	for (AActor* Side : Car->FindAll(TEXT("GLP.SideMirror")))
	{
		TArray<UStaticMeshComponent*> SideMeshes;
		Side->GetComponents<UStaticMeshComponent>(SideMeshes);
		for (UStaticMeshComponent* Mesh : SideMeshes)
		{
			if (FGlpCarView::IsMark(Mesh))
			{
				continue;
			}
			SideMirrors.Add(Mesh);
			SideMirrorGlass.Add(Mesh->GetMaterial(0));
			const bool bLeft = Root->GetActorTransform().InverseTransformPosition(Mesh->Bounds.Origin).X < 0.;
			Mesh->SetCustomPrimitiveDataFloat(0, bLeft ? -1.f : 1.f);
		}
	}
}

void AGlpGame::TakeMirror(float DeltaSeconds)
{
	// One picture costs the card a sixth of its time for a frame. Taken every other frame the road behind runs at half the rate of the one ahead, and every second frame is 4 ms longer than its neighbour. So the
	// glass gets one every frame, except on a card that reaches the frame rate's cap only without it. The limits lie further apart than what that adds, or the rate would go to and fro.
	if (const float Cap = GEngine->GetMaxFPS(); !bMirrorFixed && Cap > 0.f)
	{
		CardMs = FMath::Lerp(CardMs, static_cast<float>(FPlatformTime::ToMilliseconds(RHIGetGPUFrameCycles())), FMath::Min(DeltaSeconds * 1.5f, 1.f));
		const float Load = CardMs * Cap / 1000.f;
		MirrorEvery = Load < (MirrorEvery == 1 ? 0.95f : 0.87f) || Load > 1.1f ? 1 : 2;
	}
	// The window has no size yet when the first session fits the cabin out (BeginPlay), and it may get another one later.
	if (const FIntPoint Wanted = WindowSize().Y > 1500 ? FIntPoint(1536, 432) : FIntPoint(1152, 324); !bMirrorFixed && Mirror->TextureTarget && Wanted != MirrorSize)
	{
		MirrorSize = Wanted;
		Mirror->TextureTarget->ResizeTarget(Wanted.X, Wanted.Y);
	}
	if (++MirrorFrame % MirrorEvery == 0)
	{
		// A picture without shadows knows nothing of the range's: there the plain went on burning in a sun that had left the road ahead (0.101).
		Mirror->ShowFlags.SetDirectionalLights(SunSeen > 0.5f);
		Mirror->CaptureSceneDeferred();
	}
}

void AGlpGame::ShowSideMirrors(bool bInside)
{
	// An outside mirror shows a strip of the car's own side (M_MirrorView) in the paint it wears now, the mesh's numbers 2 to 4; the car's own colour stands in the level (world/cars.py).
	const TOptional<FGlpPaint> Chosen = Worn.IsValidIndex(CarIndex) ? Worn[CarIndex].Paint() : TOptional<FGlpPaint>();
	for (int32 i = 0; i < SideMirrors.Num(); i++)
	{
		if (UStaticMeshComponent* Mesh = SideMirrors[i].Get())
		{
			Mesh->SetMaterial(0, bInside && SideMirrorView ? static_cast<UMaterialInterface*>(SideMirrorView) : SideMirrorGlass[i].Get());
			if (const TArray<float>& Own = Mesh->GetDefaultCustomPrimitiveData().Data; bInside && Own.Num() > 4)
			{
				const FLinearColor Paint = Chosen.IsSet() ? Chosen->Linear() : FLinearColor(Own[2], Own[3], Own[4]);
				Mesh->SetCustomPrimitiveDataVector3(2, FVector(Paint.R, Paint.G, Paint.B));
			}
		}
	}
}

bool AGlpGame::WantsGearOnScreen() const
{
	const FGlpCarView* Car = PlayerCar();
	return InCockpit() && !bGearOnFace && Car && Car->Root() && Car->Root()->ActorHasTag(TEXT("GLP.Remade"));
}

bool AGlpGame::InCockpit() const
{
	// The showroom looks at the car from outside whatever view the credit is driven in.
	return Rig.Cockpit() && (Current.phase != GLP_PHASE_REPLAY || (Crash && Crash->Wrecked())) && !Room.bOpen && !OnStage();
}

bool AGlpGame::OnStage() const
{
	return OnTitle() && !bAttract && !bHold && !Room.bOpen && bStartKnown && ViewShownFor <= 0.f && !FixedCamera && !Orbit && Stills.IsEmpty() && PlayerCar();
}

bool AGlpGame::InFilmView() const
{
	return Rig.View == EGlpView::Film && (Current.phase != GLP_PHASE_REPLAY || (Crash && Crash->Wrecked())) && !FixedCamera && !Orbit && !Room.bOpen && !OnTitle();
}

const UGlpInstruments* AGlpGame::InstrumentPanel() const
{
	return Instruments;
}

void AGlpGame::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	HurryLight(DeltaSeconds);
	if (!Session || !Library || !PlayerCar())
	{
		return;
	}
	Time += DeltaSeconds;
	TurnSkyRound(false);
	StepFrameGen();
	SuitCard(DeltaSeconds);
	if (bFrameCap && Time >= FrameCapCheck)
	{
		// The window may have lost the focus or moved to a screen with another refresh rate.
		FrameCapCheck = Time + 1.f;
		ApplyFrameCap();
		if (WindowSize() != UpscaledFor)
		{
			ApplyUpscaling();   // the upscaler's share goes by the picture's size
		}
	}
	APlayerController* Player = GetWorld()->GetFirstPlayerController();
	if (Player && Player->GetViewTarget() != this)
	{
		// A camera actor that activates itself for the player would otherwise win the view.
		Player->SetViewTarget(this);
	}
	Input.Update(Player, Time);
	const bool bAltEnter = Input.Pressed(EKeys::Enter) && Player && (Player->IsInputKeyDown(EKeys::LeftAlt) || Player->IsInputKeyDown(EKeys::RightAlt));
	if (bAltEnter || Input.Pressed(EKeys::F11))
	{
		// Here and not with the other keys: they work over the menu and in the showroom too. With Alt held, Enter is not the menu's or the starter's.
		Input.Take(EKeys::Enter);
		ToggleFullScreen();
	}
	Input.LookForPads(FPlatformTime::Seconds(), PauseMenu.bOpen || Room.bOpen || Current.phase == GLP_PHASE_SELECT_TRANSMISSION || Current.phase == GLP_PHASE_FINISHED);
	if (Input.LostPad() && !PauseMenu.bOpen && !Room.bOpen && !bAttract && (Current.phase == GLP_PHASE_START_ENGINE || Current.phase == GLP_PHASE_DRIVING))
	{
		// The pad was pulled out under way: the game waits where it is, as under the menu.
		UE_LOG(LogGlpGame, Log, TEXT("the pad has gone: the game waits"));
		OpenMenu();
		TurnPage(EGlpMenuPage::Lost);
	}
	RunUpdater();
	WatchForTune();
	if (GlpInstance::Summoned())
	{
		// The player started the game a second time: that copy has gone and this one comes to the front.
		GlpInstance::ComeForward();
	}
	if (Room.bOpen)
	{
		// The showroom holds the game as the menu does (0.79): the session is not stepped, the keys and the mouse are
		// its own, and what is drawn is the car on show with the camera on its way round it.
		RunShowroom(Player, DeltaSeconds);
		if (Session)
		{
			Automate(DeltaSeconds);
		}
		return;
	}
	const bool bMenuWasOpen = PauseMenu.bOpen;
	if (bMenuWasOpen)
	{
		RunMenu(Player);
	}
	else
	{
		HandleGlobalKeys();
	}
	if (!Session)
	{
		return;
	}
	if (Room.bOpen)
	{
		// The menu's CAR line opened it on this frame: its picture at once.
		SyncShowroom(0.f);
		Automate(DeltaSeconds);
		return;
	}
	if (bMenuWasOpen || PauseMenu.bOpen)
	{
		// The menu holds the game: the session is not stepped and nothing moves (the frame that opens or closes it
		// included, so that its key is not also the game's). A choice that changes the picture behind the menu, the
		// camera, the car or the title screen's weather, is shown at once.
		if (bRefreshViews)
		{
			bRefreshViews = false;
			Library->GetState(Session, &Current);
			if (Crash)
			{
				Crash->Carry(Current);
			}
			MessageText = Library->Message(Session);
			SyncViews(0.f);
		}
		Automate(DeltaSeconds);
		return;
	}

	glp_inputs Controls{};
	if (bAttract)
	{
		Library->ScriptedInputs(Session, &Controls);
		// Every car starts in the middle of the road, and from a standstill the driver cut into its lane with the wheel wound a third of a turn to and fro. In the first seconds, on the straight, it
		// eases over as a person does (0.96).
		Controls.steer *= FMath::SmoothStep(0.f, 7.f, DriveTime + 0.4f);
		// Automated runs may nudge the attract-mode driver with scripted keys: steering to put it into a sign, the
		// brake to hold it back until the train comes.
		if (Input.HasScript())
		{
			Controls.steer = FMath::Clamp(Controls.steer + Input.Drive(DeltaSeconds, FMath::Abs(Current.speed)).steer, -1.f, 1.f);
			if (Input.Down(EKeys::Down))
			{
				Controls.throttle = 0.f;
				Controls.brake = 1.f;
			}
		}
	}
	else
	{
		static const bool bPadDriver = FParse::Param(FCommandLine::Get(), TEXT("GlpPadDriver"));
		if (glp_inputs Wish{}; bPadDriver && Library->ScriptedInputs(Session, &Wish) == 0)
		{
			// The attract mode's driver at a pad (0.99): what it wants goes the long way, as readings of a wheel and two triggers, so that a whole lap can be driven through the profile that is chosen.
			Input.PlayDriver(Player, Wish);
		}
		Controls = Input.Drive(DeltaSeconds, FMath::Abs(Current.speed), Current.gear, Current.transmission == GLP_AUTOMATIC);
		// A key is all or nothing: the core eases a held key at the limit of grip, as the Godot version's keyboard
		// driver does (0.78: the Unreal version spun its wheels and locked its brakes under the same keys). A pad's
		// trigger is a position the player holds, and stays his.
		Library->FeatherInputs(Session, &Controls, Input.ThrottleFromKey() ? 1 : 0, Input.BrakeFromKey() ? 1 : 0);
		if (HandleMenu())
		{
			Controls.ignition = 1;
		}
		if (Room.bOpen)
		{
			// The title screen's Down opened the showroom on this frame: its picture at once.
			SyncShowroom(0.f);
			Automate(DeltaSeconds);
			return;
		}
	}
	if ((Input.Pressed(EKeys::SpaceBar) || Input.Pressed(EKeys::Gamepad_FaceButton_Right)) && (Current.phase == GLP_PHASE_REPLAY || (Current.phase == GLP_PHASE_DRIVING && Current.off_road)))
	{
		Library->Abort(Session);
	}
	if (Crash)
	{
		Crash->Drive(Controls, Current, DriveTime, Rig.View);
		if (Roadside->Drive(Controls, Current, DriveTime, Rig.View))
		{
			Rig.Reset();
		}
	}
	const bool bSettling = bHold && HeldSeconds < 2.5f;
	if (bSettling)
	{
		HeldSeconds += DeltaSeconds;
		Controls = {};
		Controls.brake = 1.f;
	}
	if ((!bHold || bSettling) && Library->Step(Session, &Controls, DeltaSeconds) != 0)
	{
		UE_LOG(LogGlpGame, Error, TEXT("step failed: %s"), *Library->LastError());
		return;
	}
	// The player's brake lamps follow the pedal (0.76), as the Godot version's CarView.Braking.
	if (FGlpCarView* Car = PlayerCar())
	{
		Car->SetBraking(Controls.brake > 0.05f ? 1.f : 0.f);
	}
	Library->GetState(Session, &Current);
	MessageText = Library->Message(Session);
	if (Crash)
	{
		Crash->Watch(Current, DeltaSeconds);
		Crash->Carry(Current);
		// In the recorder's time: in the step in which the replay begins the one on screen is its first moment again, and what gave way in it was lost.
		Roadside->Watch(Current, Crash->Recorded());
	}
	if (Current.phase == GLP_PHASE_FINISHED)
	{
		if (!bScoreOffered)
		{
			// The credit is over: a score that makes the table asks for initials (the attract mode's does not).
			bScoreOffered = true;
			if (!bAttract)
			{
				Scores.Offer(Current.score, Current.credit_best_lap, Current.credit_best_route, CarNameText);
			}
		}
		const int32 Direction = (Input.Down(EGlpNav::Up) ? 1 : 0) - (Input.Down(EGlpNav::Down) ? 1 : 0);
		const bool bConfirm = Input.Pressed(EKeys::Enter) || Input.Pressed(EKeys::SpaceBar) || Input.Pressed(EKeys::Gamepad_FaceButton_Bottom);
		if (Scores.Update(DeltaSeconds, Direction, Input.Pressed(EGlpNav::Left), Input.Pressed(EGlpNav::Right), bConfirm))
		{
			SaveScores();
		}
		DoneFor = Scores.Entering() ? 0.f : DoneFor + DeltaSeconds;
	}

	if (Event(Current, GLP_EVENT_NEW_BEST_LAP) && (!bAttract || bSaveBest))
	{
		SaveBestLap();
		BuildGhost();
	}
	if (Event(Current, GLP_EVENT_KNOCKED))
	{
		// The head is thrown towards what the car struck (the game's ShowKnock: Jolt(-push), push = -ToGodot(normal));
		// knock_normal is in the simulation's car frame (z forward), the rig's in Godot's (z back).
		Rig.AddJolt(FVector3f(Current.knock_normal[0], Current.knock_normal[1], -Current.knock_normal[2]), Current.knock_speed);
	}
	FVector3f Thrown;
	if (float ThrownAt = 0.f; Roadside && Roadside->TakeJolt(Thrown, ThrownAt))
	{
		Rig.AddJolt(Thrown, ThrownAt);
	}
	if (float ThrownAt = 0.f; Crash && Crash->TakeThrow(Thrown, ThrownAt))
	{
		// Held by the belt alone: three times what a knock does at most.
		for (int32 i = 0; i < 3; i++)
		{
			Rig.AddJolt(Thrown, ThrownAt);
		}
	}
	if (Current.events & ((1u << GLP_EVENT_SIGN_HIT) | (1u << GLP_EVENT_COW_HIT) | (1u << GLP_EVENT_CRASHED)))
	{
		UE_LOG(LogGlpGame, Log, TEXT("%s%s%s (prop %d, crash reason %d)"), Event(Current, GLP_EVENT_SIGN_HIT) ? TEXT("sign hit ") : TEXT(""),
			Event(Current, GLP_EVENT_COW_HIT) ? TEXT("cow hit ") : TEXT(""), Event(Current, GLP_EVENT_CRASHED) ? TEXT("crashed ") : TEXT(""),
			Current.last_soft_hit, Current.last_crash);
	}
	if (Event(Current, GLP_EVENT_SIGN_HIT) && Signs.Contains(Current.last_soft_hit))
	{
		// Knock the sign over: it tips away from the car over the next third of a second.
		if (const AActor* Sign = Signs[Current.last_soft_hit].Actor.Get())
		{
			FVector Away = Sign->GetActorLocation() - PlayerCar()->Root()->GetActorLocation();
			Away.Z = 0.0;
			// Up x away: turning about this axis leans the sign away from the car.
			const FVector Axis = FVector::CrossProduct(FVector::UpVector, Away.GetSafeNormal());
			if (Axis.SizeSquared() > 1e-4)
			{
				Tipping.Add({ Current.last_soft_hit, Time, Axis.GetSafeNormal() });
			}
		}
	}
	if (Current.phase == GLP_PHASE_DRIVING)
	{
		DrivingTime += DeltaSeconds;
		RolledTime += FVector(Current.velocity[0], Current.velocity[1], Current.velocity[2]).SizeSquared() > 9.0 ? DeltaSeconds : 0.f;
	}
	// The instrument cluster at the foot of the screen lags the lateral G and settles back (Hud.cs).
	// The 1989 cabinet slid its painted dashboard; here only the two dials under the chase view sway, by a hand's breadth of nothing (0.96): at six times this they swam 150 pixels across the road.
	Dash += (-Current.lateral_acceleration * 0.8f - Dash) * FMath::Clamp(DeltaSeconds * 5.f, 0.f, 1.f);

	PassTime(DeltaSeconds);
	SyncViews(DeltaSeconds);
	UpdateTipping();
	glp_state Heard = Current;
	if (Crash && Crash->TakeBang())
	{
		// The replay has come to the blow.
		Heard.events |= 1u << GLP_EVENT_CRASHED;
	}
	if (Roadside && Roadside->Silences(Current.last_soft_hit))
	{
		Heard.events &= ~(1u << GLP_EVENT_SIGN_HIT);
	}
	SyncSound(Heard, InCockpit(), DeltaSeconds);
	SyncStorm(DeltaSeconds);
	glp_state Shown = Current;
	if (const FGlpStill* Still = StillClock >= 0.f && !Stills.IsEmpty() ? &Stills[0] : nullptr; Still && Still->Drive)
	{
		const FVector4& Drive = Still->Drive.GetValue();
		Shown.engine_running = 1;
		Shown.speed = static_cast<float>(Drive.X) / GlpSpace::KmhPerMps;
		Shown.rpm = static_cast<float>(Drive.Y);
		Shown.gear = FMath::RoundToInt(Drive.Z);
		Shown.engine_torque = 100.f;
		if (FGlpCarView* Car = PlayerCar())
		{
			Car->TurnSteeringWheel(static_cast<float>(FMath::DegreesToRadians(Drive.W)));
		}
	}
	if (Instruments)
	{
		Instruments->Update(Shown, CarSpec, bKmh, DeltaSeconds, bPanelFace && InCockpit());
	}
	if (FGlpCarView* Car = PlayerCar(); Car && Gauges)
	{
		Gauges->Update(this, Shown, CarSpec, bKmh, DeltaSeconds);
		Car->TurnNeedles([this](const FString& Gauge) { return Gauge.StartsWith(TEXT("wiper_")) ? Wipers.Swept() : Gauges->Read(Gauge); });
	}
	Automate(DeltaSeconds);
}

FString AGlpGame::TuneLine() const
{
	return TuneJob.IsValid() ? FString(TEXT("replay music: reading the file"))
		: FPlatformTime::Seconds() < TuneNoticeUntil ? TuneNotice : FString(TEXT("replay music: drop a song here"));
}

void AGlpGame::TakeTune(const FString& File)
{
	if (TuneJob.IsValid())
	{
		return;
	}
	TuneFile = File;
	TuneJob = AsyncThread([File]()
	{
		FPlatformMisc::CoInitialize(ECOMModel::Multithreaded);
		const bool bMade = UGlpAudio::MakeTune(File);
		FPlatformMisc::CoUninitialize();
		return bMade;
	});
}

void AGlpGame::WatchForTune()
{
	if (!TuneCatcher)
	{
		return;
	}
	const bool bWanted = Current.phase == GLP_PHASE_SELECT_TRANSMISSION && !PauseMenu.bOpen && !Room.bOpen;
	if (const EVisibility Now = bWanted ? EVisibility::Visible : EVisibility::HitTestInvisible; TuneCatcher->GetVisibility() != Now)
	{
		TuneCatcher->SetVisibility(Now);
	}
	if (bWanted && TuneJob.IsValid() && TuneJob.IsReady())
	{
		const bool bTaken = TuneJob.Consume() && Audio;
		TuneNotice = bTaken ? FString::Printf(TEXT("replay music: %s"), *FPaths::GetBaseFilename(TuneFile).Left(26)) : TEXT("replay music: that file cannot be used");
		TuneNoticeUntil = FPlatformTime::Seconds() + 8.0;
		UE_LOG(LogGlpGame, Log, TEXT("%s"), *TuneNotice);
		if (bTaken)
		{
			Audio->ReloadTune();
			Audio->Chime();
		}
	}
	if (!DropTest.IsEmpty() && bWanted && Time > 4.f && !TuneJob.IsValid())
	{
		FString File;
		if (!DropTest.Split(TEXT(";"), &File, &DropTest))
		{
			File = MoveTemp(DropTest);
			DropTest.Reset();
		}
		const TSharedPtr<SWindow> Window = GEngine->GameViewport->GetWindow();
		if (const TSharedPtr<FGenericWindow> Native = Window ? Window->GetNativeWindow() : nullptr)
		{
			FSlateApplication& Slate = FSlateApplication::Get();
			FGenericApplicationMessageHandler& Events = Slate;
			const FVector2D Middle(Window->GetPositionInScreen() + Window->GetSizeInScreen() * 0.5f);
			Slate.SetCursorPos(Middle);
			Events.OnDragEnterFiles(Native.ToSharedRef(), { File });
			if (const TSharedPtr<ICursor> Pointer = Slate.GetPlatformCursor())
			{
				// As Windows moves it: Slate asks its widgets only when the pointer stands elsewhere than it knows, and SetCursorPos would tell it.
				Pointer->SetPosition(static_cast<int32>(Middle.X) + 8, static_cast<int32>(Middle.Y) + 8);
			}
			const EDropEffect::Type Over = Events.OnDragOver(Native.ToSharedRef());
			const EDropEffect::Type Dropped = Events.OnDragDrop(Native.ToSharedRef());
			UE_LOG(LogGlpGame, Log, TEXT("dropped %s: %s over the window, %s"), *File, Over == EDropEffect::None ? TEXT("refused") : TEXT("welcome"), Dropped == EDropEffect::None ? TEXT("not taken") : TEXT("taken"));
		}
	}
}

bool AGlpGame::HandleMenu()
{
	if (Current.phase != GLP_PHASE_SELECT_TRANSMISSION)
	{
		return false;
	}
	// Down (the key, S or the d-pad; not the brake trigger, which a resting foot would press) opens the showroom
	// (0.79, as in the Godot version since 0.25): the cars seen from outside and their paints, before one is taken.
	// Nor the left stick, which goes left and right between the cars here and is never pushed quite level.
	if (Input.Pressed(EGlpNav::Down) && !Input.Pressed(EKeys::Gamepad_LeftStick_Down))
	{
		OpenShowroom(false);
		if (Room.bOpen && Audio)
		{
			Audio->Chime();
		}
		return false;
	}
	// Left/right flips between the cars the level has; the session is rebuilt around the new one.
	const bool bLeft = Input.Pressed(EGlpNav::Left);
	if (bLeft || Input.Pressed(EGlpNav::Right))
	{
		StepCar(bLeft ? -1 : 1);
		if (Audio)
		{
			Audio->Chime();
		}
		return false;
	}
	// H steps the weather on the title screen (0.15): clear, overcast, wet road, rain, random; the session is rebuilt in it.
	if (Input.Pressed(EKeys::H))
	{
		WeatherChoice = (WeatherChoice + 1) % 5;
		SaveSettings();
		NewSession();
		if (Audio)
		{
			Audio->Chime();
		}
		return false;
	}
	// L steps the hour the same way (0.77, the Godot version's LIGHT): day, sunrise, dusk, night, random.
	if (Input.Pressed(EKeys::L))
	{
		LightChoice = GlpLook::NextChoice(LightChoice);
		ClockChoice = -1.f;
		FixedLight = -1;
		FixedClock = -1.f;
		SaveSettings();
		NewSession();
		if (Audio)
		{
			Audio->Chime();
		}
		return false;
	}
	// T steps how fast the day goes by (0.101).
	if (Input.Pressed(EKeys::T))
	{
		TakeMenuLine(EGlpMenuLine::Pace, 1);
		bRefreshViews = false;
		if (Audio)
		{
			Audio->Chime();
		}
		return false;
	}
	// M opens the folder for the player's own replay music (replay.wav, read when a car is chosen), made if missing.
	if (Input.Pressed(EKeys::M))
	{
		const FString Folder = UGlpAudio::MusicFolder();
		IFileManager::Get().MakeDirectory(*Folder, true);
		FPlatformProcess::ExploreFolder(*Folder);
		return false;
	}
	// The cabinet chimed at every choice.
	if (Input.Pressed(EKeys::One))
	{
		Transmission = GLP_AUTOMATIC;
		SaveSettings();
		if (Audio)
		{
			Audio->Chime();
		}
	}
	else if (Input.Pressed(EKeys::Two))
	{
		Transmission = GLP_MANUAL_AUTO_CLUTCH;
		SaveSettings();
		if (Audio)
		{
			Audio->Chime();
		}
	}
	else if (Input.Pressed(EKeys::Three))
	{
		Transmission = GLP_MANUAL_CLUTCH;
		SaveSettings();
		if (Audio)
		{
			Audio->Chime();
		}
	}
	else if (Input.Pressed(EKeys::E) || Input.Pressed(EKeys::PageUp) || Input.Pressed(EKeys::Gamepad_RightShoulder) || Input.Pressed(EKeys::Q) || Input.Pressed(EKeys::PageDown) || Input.Pressed(EKeys::Gamepad_LeftShoulder))
	{
		// The shoulders (or E/Q) step through the gearboxes: a pad has no number keys.
		const bool bForward = Input.Pressed(EKeys::E) || Input.Pressed(EKeys::PageUp) || Input.Pressed(EKeys::Gamepad_RightShoulder);
		Transmission = (Transmission + (bForward ? 1 : 2)) % 3;
		SaveSettings();
		if (Audio)
		{
			Audio->Chime();
		}
	}
	// One press goes from the title to a running engine: the choice and the key on the same frame.
	if (!Input.Pressed(EKeys::Enter) && !Input.Pressed(EKeys::SpaceBar) && !Input.Pressed(EKeys::Gamepad_FaceButton_Bottom) && !Input.Pressed(EKeys::Gamepad_Special_Right))
	{
		return false;
	}
	Library->ChooseTransmission(Session, Transmission);
	return true;
}

void AGlpGame::HandleGlobalKeys()
{
	if (Input.Pressed(EKeys::C) || Input.Pressed(EKeys::Gamepad_FaceButton_Top))
	{
		StepView();
	}
	if (Input.Pressed(EKeys::U))
	{
		bKmh = !bKmh;
		SaveSettings();
	}
	if (Input.Pressed(EKeys::F6))
	{
		bFrameRate = !bFrameRate;
		SaveSettings();
	}
	if (Input.Pressed(EKeys::F5))
	{
		NewSession();
	}
	if (Current.phase == GLP_PHASE_FINISHED && !bAttract && DoneFor > 1.f && (Input.Pressed(EKeys::Gamepad_FaceButton_Bottom) || Input.Pressed(EKeys::Gamepad_Special_Right)))
	{
		// The pad's way to a new game (0.99), which was F5's alone. The title screen that comes next would take the same press for the start.
		Input.Take(EKeys::Gamepad_FaceButton_Bottom);
		Input.Take(EKeys::Gamepad_Special_Right);
		NewSession();
	}
	if (Input.Pressed(EKeys::F9))
	{
		bAttract = !bAttract;
		if (bAttract && Current.phase == GLP_PHASE_SELECT_TRANSMISSION)
		{
			Library->ChooseTransmission(Session, AttractGearbox);
		}
	}
	// Esc or the pad's Back opens the menu (0.78, the Godot version's PauseMenu). From 0.74 to 0.77 Esc quit from the
	// title screen and went back to it from a credit; the pad's Back started a new game.
	if (Input.Pressed(EKeys::Escape) || Input.Pressed(EKeys::Gamepad_Special_Left))
	{
		OpenMenu();
	}
	// F10 looks for a newer release, as in the Godot version. With one known, or a download on its way, it opens the
	// menu at the updater's line instead: what happens next is the player's choice there. A failure the updater can do
	// no more about by itself (a version that did not install twice: the menu's line opens its page) is looked at
	// again too: a newer release may have come since, and nothing else in the session would ever find it.
	if (Input.Pressed(EKeys::F10))
	{
		const int32 Phase = Updater.Phase();
		const int32 Retry = Updater.State().can_retry;
		if (Updater.Running() && (Phase == GLP_UPDATE_IDLE || Phase == GLP_UPDATE_UP_TO_DATE
			|| (Phase == GLP_UPDATE_FAILED && (Retry == GLP_UPDATE_RETRY_CHECK || Retry == GLP_UPDATE_RETRY_NONE))))
		{
			Updater.Check();
		}
		else
		{
			OpenMenu(EGlpMenuLine::Update);
		}
	}
	if (Input.Pressed(EKeys::F12))
	{
		// The place in the stills' own form (GlpStills.cpp): a place somebody sends a picture of can be stood at again.
		FString Place;
		if (const APlayerController* Player = GetWorld()->GetFirstPlayerController(); Player && Player->PlayerCameraManager)
		{
			const FVector Eye = Player->PlayerCameraManager->GetCameraLocation() / 100.0, At = Eye + Player->PlayerCameraManager->GetCameraRotation().Vector() * 50.0;
			// A still's angle is the upright one of a 16:9 window; the camera's runs across the picture and is opened for a narrow window (SyncViews).
			const FVector2f Canvas = HudCanvas();
			const float Upright = GlpSpace::Opened(Player->PlayerCameraManager->GetFOVAngle(), 9.f / (16.f * (InFilmView() ? 1.f : GlpSpace::NarrowLens(Canvas.X, Canvas.Y))));
			Place = FString::Printf(TEXT(" eye=%.2f,%.2f,%.2f at=%.2f,%.2f,%.2f fov=%.1f"), Eye.X, Eye.Z, -Eye.Y, At.X, At.Z, -At.Y, Upright);
		}
		const FString File = FPaths::Combine(GlpInstance::PicturesDir(), FString::Printf(TEXT("grudgelap %s %s car%d %s %s sky%d weather%d%s.png"),
			*Version(), *FDateTime::Now().ToString(TEXT("%Y%m%d-%H%M%S")), CarIndex, ViewTag(), *HourText(), SkyTurn, Current.weather, *Place));
		IFileManager::Get().MakeDirectory(*GlpInstance::PicturesDir(), true);
		FScreenshotRequest::RequestScreenshot(File, true, false);
		PictureAt = FPlatformTime::Seconds();
		UE_LOG(LogGlpGame, Log, TEXT("picture: %s"), *File);
	}
}

float AGlpGame::ScreenRefresh() const
{
	// -GlpRefresh=<Hz>: the frame rate held as for a screen of that rate, whatever this one is (a remote session's says 60).
	static const float Asked = []
	{
		float Hertz = 0.f;
		FParse::Value(FCommandLine::Get(), TEXT("GlpRefresh="), Hertz);
		return Hertz;
	}();
	return Asked > 0.f ? Asked : static_cast<float>(FPlatformMisc::GetMaxRefreshRate());
}

void AGlpGame::StepFrameGen()
{
	if (TurnWindowIn > 0 && --TurnWindowIn == 0)
	{
		ToggleFullScreen();
		FrameGen.Hold(1.0);
	}
	const EGlpFrameGen Before = FrameGen.Running();
	const bool bRoad = bFrameCap && FApp::HasFocus() && TurnWindowIn == 0 && !PauseMenu.bOpen && !Room.bOpen && !OnTitle() && Current.phase != GLP_PHASE_FINISHED;
	FrameGen.Tick(bRoad, ScreenRefresh(), FPlatformTime::Seconds());
	if (FrameGen.Running() != Before)
	{
		// Each mode has its own cap: looked at on this frame.
		FrameCapCheck = 0.f;
	}
}

void AGlpGame::ApplyFrameCap()
{
	// The Godot version's Bootstrap.ApplyFrameCap: an even fraction of the screen's refresh rate, at most 90 (72 on a
	// 144 Hz panel), and 30 while the window is in the background. Uncapped, the development laptop's 144 Hz panel
	// kept its GPU (an RTX 5060 drawing for an Intel-driven panel) flat out, and the driver timed out within a
	// minute: a black screen and a lost device (28 October 2026). Vsync alone does not hold a hybrid laptop's
	// discrete GPU back; the engine's limiter does. The refresh rate is the primary display's.
	// With frame generation (0.92) the drawn and the generated pictures together make up that fraction: 4X draws 36 for 144 Hz.
	const float Refresh = ScreenRefresh();
	const bool bFocused = FApp::HasFocus();
	const int32 Cap = bFocused ? FGlpFrameGen::DrawnCap(Refresh, FrameGen.Running()) : 30;
	// Compared with the engine's own number too: whatever else in the engine sets the limit does not leave the card running flat out.
	if (Cap == FrameCap && FMath::IsNearlyEqual(GEngine->GetMaxFPS(), static_cast<float>(Cap)))
	{
		return;
	}
	FrameCap = Cap;
	GEngine->SetMaxFPS(static_cast<float>(Cap));
	// One line per change: a crash report then says what the game was asking of the GPU.
	UE_LOG(LogGlpGame, Log, TEXT("frame cap: %d fps on a %.0f Hz screen%s"), Cap, Refresh, bFocused ? TEXT("") : TEXT(" (in the background)"));
}

void AGlpGame::ShowInside(bool bInside)
{
	if (bInside != bInsideShown)
	{
		if (FGlpCarView* Car = PlayerCar())
		{
			Car->SetInside(bInside, InsideGlass);
		}
		if (Puffs)
		{
			// From the seat every puff is beyond the glass; from outside the young smoke is between the eye and the car.
			Puffs->SetTranslucentSortPriority(bInside ? -1 : 1);
		}
		if (Rain)
		{
			// The rain too: beyond the windscreen from the seat, between the eye and the car from outside.
			Rain->SetTranslucentSortPriority(bInside ? -1 : 1);
		}
		ShowSideMirrors(bInside);
		bInsideShown = bInside;
	}
	if (bInside != bViewLookInside || (Rig.View == EGlpView::Film) != bViewLookFilm)
	{
		ApplyViewLook();
	}
}

void AGlpGame::SyncLens()
{
	if (!DashLens)
	{
		return;
	}
	if (bDashcam != bDashLensShown)
	{
		// The mirror's camera has its own settings and stays without it: the dash camera films the glass, not what a second one would see in it.
		bDashLensShown = bDashcam;
		TArray<FWeightedBlendable>& Blendables = Camera->PostProcessSettings.WeightedBlendables.Array;
		Blendables.RemoveAll([this](const FWeightedBlendable& Blendable) { return Blendable.Object == DashLens.Get(); });
		if (bDashcam)
		{
			Blendables.Add(FWeightedBlendable(1.f, DashLens.Get()));
		}
	}
	if (bDashcam)
	{
		// Another noise thirty times a second, as often as such a camera takes a picture.
		DashLens->SetScalarParameterValue(TEXT("Seed"), static_cast<float>(FMath::Frac(FMath::FloorToDouble(GetWorld()->GetRealTimeSeconds() * 30.0) * 0.61803398875)));
		DashLens->SetVectorParameterValue(TEXT("Light"), Moment.Mix([this](EGlpHour Of) { return GlpLook::DashLight(Of, Current.weather, InCockpit()); }));
	}
}

float AGlpGame::LensOpened(float Fov) const
{
	return bDashLensShown ? GlpSpace::Opened(Fov, GlpLook::DashBarrel) : Fov;
}

void AGlpGame::SyncWindscreen(float DeltaSeconds)
{
	SyncLens();
	// The glass before the driver (0.80; the Godot version's Windscreen.Update): drawn in the seat's view only, and only
	// while it has something to show: rain, a wet day's spray, or the sun within 50 degrees of the view on its dust.
	const FGlpCarView* Car = PlayerCar();
	const AActor* Root = Car ? Car->Root() : nullptr;
	const bool bSeat = Windscreen && Root && bGlassPicture && InCockpit();
	const GlpWindscreen::FWater Water = GlpWindscreen::Water(Current.weather, Current.wetness);
	const FTransform& View = Camera->GetComponentTransform();
	// A direction in the camera's frame as the material reads it: x right, y up, z ahead.
	auto InView = [&View](const FVector& World)
	{
		return FVector3f(static_cast<float>(FVector::DotProduct(World, View.GetUnitAxis(EAxis::Y))), static_cast<float>(FVector::DotProduct(World, View.GetUnitAxis(EAxis::Z))),
			static_cast<float>(FVector::DotProduct(World, View.GetUnitAxis(EAxis::X))));
	};
	const FVector3f Sun = InView(LightTowards);
	// A sun that has gone down, or behind the range, dazzles nobody (0.101).
	const float Share = SunSeen * Moment.Mix([this](EGlpHour Of) { return GlpWindscreen::SunShare(Of, Current.weather); }) * (bByClock ? static_cast<float>(FMath::SmoothStep(-1.0, 2.5, Moment.SunUp)) : 1.f);
	// In the loop and under a bridge the dust is in the shade: lit as in the open it lay before the loop's dark steel like a fog.
	auto ToSim = [](const FVector& V) { return FVector3f(static_cast<float>(V.X), static_cast<float>(V.Z), static_cast<float>(-V.Y)); };
	SunOnGlass = FMath::FInterpTo(SunOnGlass, FGlpStructures::SunAt(ToSim(View.GetLocation() * 0.01), ToSim(LightTowards)), DeltaSeconds, 12.f);
	const float Glare = GlpWindscreen::Glare(Sun, Share * SunOnGlass);
	// Under a sun's share the picture is only ever drawn for the haze: the rain and a wet day have none.
	const bool bShow = bSeat && (Water.Any() || GlpWindscreen::Hazy(Sun, Share, bWindscreenShown) || GlassTune.Z > 0.f);
	// What the drops show is a small picture of its own, which M_Windscreen reads (M_GlassOutside, 0.98; found through the material it belongs to). The two go on and come off together: the reader without
	// it would find nothing, and the picture without its reader is drawn for nothing (a new game takes only the reader off, NewSession).
	UMaterialInterface* const Outside = Windscreen ? Windscreen->GetBaseMaterial()->GetNaniteOverride() : nullptr;
	TArray<FWeightedBlendable>& Blendables = Camera->PostProcessSettings.WeightedBlendables.Array;
	if (!bShow && Outside)
	{
		Blendables.RemoveAll([Outside](const FWeightedBlendable& Blendable) { return Blendable.Object == Outside; });
	}
	if (bShow != bWindscreenShown)
	{
		// On the camera's own blendables: the mirror's camera and the views from outside do not get it.
		bWindscreenShown = bShow;
		Blendables.RemoveAll([this, Outside](const FWeightedBlendable& Blendable) { return Blendable.Object == Windscreen || (Outside && Blendable.Object == Outside); });
		if (bShow)
		{
			if (Outside)
			{
				Blendables.Add(FWeightedBlendable(1.f, Outside));
			}
			Blendables.Add(FWeightedBlendable(1.f, Windscreen));
		}
		// The car says where its glass is only while the picture is drawn: the marks have the cabin drawn a second
		// time (the custom depth pass), which a dry day with the sun behind need not pay for.
		if (FGlpCarView* Marked = PlayerCar())
		{
			Marked->MarkGlass(bShow ? GlassPane.Get() : nullptr);
		}
	}
	// Wipers that are part of the car (0.92) are seen going from outside too; painted ones stand while the glass is not drawn, and go on from there back in the seat.
	const FGlpCarView* Wiped = PlayerCar();
	const bool bModelled = Wiped && Wiped->HasNeedle(TEXT("wiper_l"));
	if (bShow || bModelled)
	{
		Wipers.Step(Water.Rain, DeltaSeconds);
	}
	if (!bShow)
	{
		return;
	}
	auto Set = [this](const TCHAR* Name, const FVector3f& V, float W = 0.f)
	{
		Windscreen->SetVectorParameterValue(Name, FLinearColor(V.X, V.Y, V.Z, W));
	};
	Set(TEXT("Weather"), FVector3f(Water.Rain, Water.Wet, Water.Cover), Wipers.bOn ? 1.f : 0.f);
	// The clock within its period: the material needs no more, and there a float has its milliseconds however long it
	// rains (the clock itself is a double, FGlpWipers::Clock).
	Set(TEXT("Wiper"), FVector3f(Wipers.Phase(), FGlpWipers::Sweep, Wipers.Period), FMath::Abs(Current.speed));
	Set(TEXT("Light"), FVector3f(Glare, Moment.Mix(GlpWindscreen::Glint), GlassTune.X), GlassTune.Y);
	// The haze ends at the edge of the glass one sees, which is the scuttle's before it: so far above the glass's own foot, metres up the pane, by the car's number (GlpWindscreen::Blades counts the same).
	float Lift = 0.037f;
	switch (CarIndex)
	{
	case 0: case 2: case 6: Lift = 0.f; break;     // Testarossa, 205, R12: the glass's own foot shows
	case 1: Lift = 0.05f; break;                   // McLaren
	case 7: Lift = 0.016f; break;                  // E-class
	default: break;
	}
	Set(TEXT("SunView"), Sun, Lift);
	const TStaticArray<GlpWindscreen::FBlade, 2> Blades = GlpWindscreen::Blades(CarIndex, bModelled);
	Set(TEXT("BladeRests"), FVector3f(Blades[0].Rest, Blades[1].Rest, Blades[0].bPainted ? 1.f : 0.f), Blades[1].bPainted ? 1.f : 0.f);
	Set(TEXT("BladeLeft"), FVector3f(Blades[0].Pivot.X, Blades[0].Pivot.Y, Blades[0].Reach), Blades[0].Top);
	Set(TEXT("BladeRight"), FVector3f(Blades[1].Pivot.X, Blades[1].Pivot.Y, Blades[1].Reach), Blades[1].Top);
	Set(TEXT("BladeShapes"), FVector3f(Blades[0].Inner, Blades[1].Inner, Blades[0].Off), Blades[1].Off);
	// The car in the camera's frame: its right, its back (an imported car's nose is its local -Y, GlpSpace) and its roof,
	// and the windscreen's lower edge, cm from the eye. With them the material turns a point of the glass into a place on
	// the pane, so the drops and the blades stay on the car's glass when the head moves in the cabin.
	const FTransform& Body = Root->GetActorTransform();
	Set(TEXT("CarRight"), InView(Body.GetUnitAxis(EAxis::X)));
	Set(TEXT("CarBack"), InView(Body.GetUnitAxis(EAxis::Y)));
	Set(TEXT("CarUp"), InView(Body.GetUnitAxis(EAxis::Z)));
	Set(TEXT("Anchor"), InView(Body.TransformPosition(CowlLocal) - View.GetLocation()));
	// The windscreen's pattern is laid on a plane that rises 0.5 rad from the bonnet's line (a rake of some 60 degrees):
	// a pane a few degrees steeper or flatter stretches it by less than a hundredth.
	constexpr float Rise = 0.5f;
	Set(TEXT("Glasshouse"), FVector3f(FMath::Cos(Rise), FMath::Sin(Rise), 0.f), GlassTune.Z);
}

void AGlpGame::SyncViews(float DeltaSeconds)
{
	ViewShownFor = FMath::Max(0.f, ViewShownFor - DeltaSeconds);
	if (OnStage())
	{
		SyncStage(DeltaSeconds);
		return;
	}
	if (bStaged)
	{
		LeaveStage();
	}
	FGlpCarView* Car = PlayerCar();
	const bool bInside = InCockpit();
	const FGlpStill* Still = StillClock >= 0.f && !Stills.IsEmpty() ? &Stills[0] : nullptr;
	ShowInside(bInside);
	if (Mirror && bInside)
	{
		// From outside the glass keeps its last picture.
		TakeMirror(DeltaSeconds);
	}
	FGlpShot Shot;
	if (Crash && Crash->Replays())
	{
		// The recording (FGlpCrash), wheels and all.
		glp_state Then = Current;
		Crash->Fill(Then);
		Car->Ride(0.f, 0.f, 0.f, DeltaSeconds);
		Car->SetPose(Then.position, Then.orientation);
		Car->SetWheels(Then);
		Shot = Crash->Shot(Rig, Then);
	}
	else if (!Crash && Current.phase == GLP_PHASE_REPLAY)
	{
		Car->Ride(0.f, 0.f, 0.f, DeltaSeconds);
		Car->SetPose(Current.replay_position, Current.replay_orientation);
		Shot = Rig.Replay(FVector(Current.replay_position[0], Current.replay_position[1], Current.replay_position[2]), GlpSpace::SimForward(Current.replay_orientation));
	}
	else
	{
		bool bRough = false;
		for (int32 i = 0; i < 4; i++)
		{
			bRough |= Current.wheel_contact[i] && Current.wheel_surface[i] == GLP_SURFACE_GRASS;
		}
		// When the time has run out the car stands, but its state keeps the last speed: the camera's clock stands too, or the picture behind the table trembled on. The step of the event still moved the car.
		const bool bOver = Current.phase == GLP_PHASE_FINISHED && !Event(Current, GLP_EVENT_TIME_OUT);
		// From outside the body's swing on its springs needs twice as much to be seen; a dash camera on its foot shakes a little more than the head.
		const bool bFree = Current.airborne || (Crash && Crash->Wrecked());
		Car->Ride(Current.speed, bRough ? 1.f : 0.f, bFree ? 0.f : !bInside ? 2.f : bDashcam ? 1.5f : 1.f, bOver ? 0.f : DeltaSeconds);
		Car->SetPose(Current.position, Current.orientation);
		if (Still && Still->Turn != 0.f)
		{
			Car->Root()->AddActorWorldRotation(FRotator(0.0, Still->Turn, 0.0));
		}
		Car->SetWheels(Current);
		// The camera behind a wreck stays level, however that tumbles; the one behind a sound car does not swing with its body, or nobody would see that.
		const FTransform& Its = bInside || (Still && Still->Turn != 0.f) ? Car->Root()->GetActorTransform() : Car->Carried();
		Shot = Rig.Follow(Crash && Crash->Wrecked() && !bInside ? Crash->Followed(Its) : Its, GlpSpace::SimToUnreal(Current.velocity), FMath::Abs(Current.speed),
			FVector2f(Current.lateral_acceleration, Current.longitudinal_acceleration), bRough ? 1.f : 0.f, bOver ? 0.f : DeltaSeconds);
	}
	if (FixedCamera)
	{
		Shot = FixedCamera.GetValue();
	}
	else if (Orbit && Car->Root())
	{
		// The Godot version's orbit camera (CameraRig, Mode Orbit): round a point 0.6 m over the road under the centre of
		// gravity, yaw 0 from behind and 90 from the car's right, through a 40 degree lens.
		const FVector O = Orbit.GetValue();
		const double Yaw = FMath::DegreesToRadians(O.X);
		const double Pitch = FMath::DegreesToRadians(O.Y);
		const FTransform& Body = Car->Root()->GetActorTransform();
		const FVector Centre = Body.GetLocation() + FVector(0.0, 0.0, (0.6 - CarSpec.cg_height) * 100.0);
		const FVector Offset = Body.GetRotation().RotateVector(GlpSpace::GodotLocalToUnreal(FMath::Sin(Yaw) * FMath::Cos(Pitch), FMath::Sin(Pitch), FMath::Cos(Yaw) * FMath::Cos(Pitch)) * O.Z);
		Shot.Location = Centre + Offset;
		Shot.Rotation = FRotationMatrix::MakeFromXZ(Centre - Shot.Location, FVector::UpVector).ToQuat();
		Shot.HorizontalFov = GlpSpace::HorizontalFov(40.f);
	}
	else if (Still && bInside)
	{
		Shot.Location += Car->Root()->GetActorTransform().TransformVector(GlpSpace::GodotLocalToUnreal(Still->Lean.X, Still->Lean.Y, Still->Lean.Z));
		Shot.Rotation = Shot.Rotation * FRotator(Still->Look.Y, Still->Look.X, 0.0).Quaternion();
		Shot.HorizontalFov = Still->Fov > 0.f ? GlpSpace::HorizontalFov(Still->Fov) : Shot.HorizontalFov;
	}
	if (!InFilmView())   // whose long lens suits any window
	{
		const FVector2f Canvas = HudCanvas();
		const float Narrow = GlpSpace::NarrowLens(Canvas.X, Canvas.Y);
		Shot.HorizontalFov = GlpSpace::Opened(Shot.HorizontalFov, Narrow);
		if (bInside && !FixedCamera && !Orbit)
		{
			// A narrow window ends before the inner mirror and spends its other side on the door. There the driver looks a little towards the car's middle, by the seat's distance from it: five degrees
			// in a window of 8:9, none at 16:9 (0.97).
			constexpr float MostTurn = 13.f;
			Shot.Rotation = Shot.Rotation * FRotator(0.0, MostTurn * (Narrow - 1.f) * FMath::Clamp(-Rig.Eye.X / 0.3f, -1.f, 1.f), 0.0).Quaternion();
		}
		else if (Rig.View == EGlpView::Chase && !FixedCamera && !Orbit && !(Crash && Crash->Replays()) && Current.phase != GLP_PHASE_REPLAY)
		{
			// Behind the car a tall window spent its height on asphalt: the horizon stood above its middle and two fifths of it were streaked road under the lens. The camera looks higher there, as a
			// photographer frames upright: the car in the lower third, the height for the sky and the mountains. Eight degrees in a window of 8:9, none at 16:9, and none where the camera leans (0.98).
			constexpr float MostRise = 19.f;
			const float Level = FMath::SmoothStep(0.5f, 0.92f, static_cast<float>(Shot.Rotation.GetUpVector().Z));
			Shot.Rotation = Shot.Rotation * FRotator(MostRise * (Narrow - 1.f) * Level, 0.0, 0.0).Quaternion();
		}
	}
	Camera->SetWorldLocationAndRotation(Shot.Location, Shot.Rotation);
	Camera->SetFieldOfView(LensOpened(Shot.HorizontalFov));
	SyncWindscreen(DeltaSeconds);

	// The player's lamps (0.77), lit dusk to dawn, the glows also in the rain; the drones' in SyncTrafficAndTrain.
	FGlpLampState Lamps = LampState(CarIndex, true);
	if (Crash && Crash->LampsBroken())
	{
		Lamps.bCards = Lamps.bBeams = false;
	}
	Car->SetLamps(Lamps, LampAssets);
	SyncTrafficAndTrain(DeltaSeconds);
	DipBeams(*Car, DeltaSeconds);
	SyncRetroreflection(Car);
	LayPlants(Car, DeltaSeconds);
	LaySkidMarks();
	ThrowPuffs(DeltaSeconds, Shot.Location);
	if (Crash)
	{
		SyncCrash(DeltaSeconds, Shot);
		Roadside->Tick(DeltaSeconds * Crash->Pace(), Crash->Moment(), { Car->Root()->GetActorTransform(), Car->BodyBox(), CowlLocal, Crash->Replays() });
	}
	if (Birds)
	{
		Birds->Tick(DeltaSeconds * (Crash ? Crash->Pace() : 1.f), Car->Root()->GetActorLocation(), GlpSpace::SimToUnreal(Current.velocity), Shot.Location, Shot.Rotation.GetForwardVector(), Current.phase == GLP_PHASE_DRIVING);
	}
	FallRain(DeltaSeconds, Shot.Location, Shot.Rotation);
	if (Ghost)
	{
		const bool bVisible = Current.ghost_visible && Current.phase == GLP_PHASE_DRIVING;
		const FVector Now = GlpSpace::SimToUnreal(Current.ghost_position);
		if (bVisible)
		{
			Ghost->SetPose(Current.ghost_position, Current.ghost_orientation);
			Ghost->AdvanceWheels(static_cast<float>(FVector::Dist(Now, GhostLast)) / 100.f, Current.ghost_steer, CarSpec.wheel_radius);
		}
		GhostLast = Now;
		Ghost->SetVisible(bVisible);
	}
}

void AGlpGame::SyncCows(float DeltaSeconds)
{
	if (Cows.IsEmpty())
	{
		return;
	}
	int32 Count = 0;
	if (!Crash || !Crash->Others(FGlpCrash::Herd, CowBodies, Count))
	{
		Count = FMath::Min(Library->Cows(Session, CowBodies.GetData(), CowBodies.Num()), CowBodies.Num());
	}
	const FVector Player = GlpSpace::SimToUnreal(Current.position);
	for (FCow& Cow : Cows)
	{
		UStaticMeshComponent* Mesh = Cow.Mesh.Get();
		if (!Mesh || Cow.Body >= Count)
		{
			continue;
		}
		const glp_body& Body = CowBodies[Cow.Body];
		const FVector Where = GlpSpace::SimToUnreal(Body.position);
		const bool bMoves = Body.speed > 0.05f || !Where.Equals(Cow.Seen, 0.5);
		if (bMoves)
		{
			// Shoved, staggering or trotting off (the simulation's Herd); at rest the actor stands as the level set it.
			Mesh->GetOwner()->SetActorLocationAndRotation(Where + Cow.Offset, GlpSpace::SimRotation(Body.orientation));
			Cow.Seen = Where;
		}
		// A car near by has her look up from the grass, each at a distance of her own.
		const bool bLooks = bMoves || FVector::DistSquared2D(Where, Player) < FMath::Square(Cow.Alert * 100.f);
		const float Lift = FMath::FInterpTo(Cow.Lift, bLooks ? 1.f : Cow.Rest, DeltaSeconds, bMoves ? 5.f : 1.8f);
		const float Gait = FMath::FInterpTo(Cow.Gait, FMath::Clamp(Body.speed / 1.5f, 0.f, 1.f), DeltaSeconds, 6.f);
		if (FMath::Abs(Lift - Cow.Lift) > 1e-4f)
		{
			Mesh->SetCustomPrimitiveDataFloat(0, Lift);
			Cow.Lift = Lift;
		}
		if (Gait > 1e-3f || Cow.Gait > 1e-3f)
		{
			Cow.Stride = FMath::Fmod(Cow.Stride + Body.speed * DeltaSeconds * (UE_TWO_PI / 1.5f), UE_TWO_PI);   // 1.5 m a stride
			Cow.Gait = Gait;
			Mesh->SetCustomPrimitiveDataFloat(1, Cow.Stride);
			Mesh->SetCustomPrimitiveDataFloat(2, Gait);
		}
	}
}

void AGlpGame::SyncTrafficAndTrain(float DeltaSeconds)
{
	SyncCows(DeltaSeconds);
	int32 Drones = 0;
	if (!Crash || !Crash->Others(FGlpCrash::Drones, Bodies, Drones))
	{
		Drones = Library->Traffic(Session, Bodies.GetData(), Bodies.Num());
	}
	const bool bMoving = Current.phase == GLP_PHASE_DRIVING || Current.phase == GLP_PHASE_START_ENGINE || (Crash && Current.phase == GLP_PHASE_REPLAY);
	for (int32 i = 0; i < Drones && i < Bodies.Num() && i < TrafficCars.Num(); i++)
	{
		TrafficCars[i]->Ride(Bodies[i].speed, 0.f, Crash && Crash->DroneHit(i) ? 0.f : 2.f, bMoving ? DeltaSeconds : 0.f);
		TrafficCars[i]->SetPose(Bodies[i].position, Bodies[i].orientation);
		if (bMoving)
		{
			TrafficCars[i]->AdvanceWheels(Bodies[i].speed * DeltaSeconds, 0.f, DroneBodies.IsValidIndex(i) ? DroneBodies[i].wheel_radius : 0.33f);
		}
		// A drone's brake lamps while it slows faster than 1.2 m/s^2, held 0.4 s (the Godot version's 0.69 rule).
		DroneSpeeds.SetNum(Bodies.Num());
		DroneBraking.SetNum(Bodies.Num());
		if (bMoving && DeltaSeconds > 0.f)
		{
			const float Slowing = (DroneSpeeds[i] - Bodies[i].speed) / DeltaSeconds;
			// And while it stands (0.102): it waits for the train with a foot on the brake.
			DroneBraking[i] = Slowing > 1.2f || Bodies[i].speed < 0.3f ? 0.4f : FMath::Max(DroneBraking[i] - DeltaSeconds, 0.f);
		}
		DroneSpeeds[i] = Bodies[i].speed;
		TrafficCars[i]->SetBraking(DroneBraking[i] > 0.f ? 1.f : 0.f);
		FGlpLampState Lamps = LampState(TrafficModels.IsValidIndex(i) ? TrafficModels[i] : 0, false);
		if (Crash && Crash->DroneHit(i))
		{
			Lamps.bCards = Lamps.bBeams = false;
		}
		TrafficCars[i]->SetLamps(Lamps, LampAssets);
	}

	TrainDistance = 1e9f;
	if (TrainCars.IsEmpty())
	{
		return;
	}
	TrainBodies.SetNum(TrainCars.Num());
	int32 Count = 0;
	glp_state Then = Current;
	if (Crash)
	{
		Crash->Fill(Then);
	}
	if (!Crash || !Crash->Others(FGlpCrash::Wagons, TrainBodies, Count))
	{
		Count = Library->Train(Session, TrainBodies.GetData(), TrainBodies.Num());
	}
	const FVector Player(Current.position[0], Current.position[1], Current.position[2]);
	for (int32 i = 0; i < TrainCars.Num(); i++)
	{
		AActor* Car = TrainCars[i].Get();
		const bool bShown = Then.train_running && i < Count;
		if (Car)
		{
			// The train waits off the circuit between runs; it is only drawn while it runs (TrainView).
			HideTree(Car, !bShown);
			if (i == 0)
			{
				// Its lamp goes out with it: a hidden actor's light is told so itself (0.77).
				const bool bLit = bShown && LampsLit();
				if (USpotLightComponent* Lamp = TrainLamp.Get(); Lamp && Lamp->IsVisible() != bLit)
				{
					Lamp->SetVisibility(bLit);
				}
				if (UStaticMeshComponent* Glow = TrainGlow.Get(); Glow && Glow->IsVisible() != bLit)
				{
					Glow->SetVisibility(bLit);
				}
			}
			if (bShown)
			{
				// The locomotive's front, where its headlamp is, is the model's +z (local +Y), a car's back: it is set the other way round, or it would run backwards.
				const FQuat Along = GlpSpace::SimRotation(TrainBodies[i].orientation);
				Car->SetActorLocationAndRotation(GlpSpace::SimToUnreal(TrainBodies[i].position), i == 0 ? Along * FQuat(FVector::UpVector, UE_PI) : Along);
			}
		}
		if (bShown)
		{
			const FVector Where(TrainBodies[i].position[0], TrainBodies[i].position[1], TrainBodies[i].position[2]);
			TrainDistance = FMath::Min(TrainDistance, static_cast<float>(FVector::Dist(Where, Player)));
		}
	}
}

void AGlpGame::SyncCrash(float DeltaSeconds, const FGlpShot& Shot)
{
	FGlpCrashLight Light;
	Light.Towards = LightTowards;
	Light.Air = AirLight;
	Light.bSun = Current.weather == GLP_WEATHER_DRY && SunSeen > 0.5f;
	Light.Ev = Crash->Ev(LookEv);
	Light.Shutter = LookShutter;
	Crash->Tick(DeltaSeconds, Shot, InCockpit(), Light);
	// A fire at night: the camera's own exposure over the level's, for as long as it burns.
	const float Ev = Crash->Ev(LookEv);
	// Under a low sun a wreck often lies in the shade of the wood it ran into, two stops under the land the hour is exposed for. Whoever photographs it opens the lens: the engine's meter may do so by up to
	// a stop, and in the sun it finds no reason to.
	const bool bOpens = Crash->Stood() && Moment.Of(EGlpHour::Dusk) + Moment.Of(EGlpHour::Sunrise) > 0.5f;
	const bool bExposed = Ev > LookEv + 0.02f || bOpens;
	if (bExposed || bFireExposed)
	{
		FPostProcessSettings& Settings = Camera->PostProcessSettings;
		Settings.bOverride_AutoExposureMinBrightness = Settings.bOverride_AutoExposureMaxBrightness = bExposed;
		Settings.AutoExposureMinBrightness = Settings.AutoExposureMaxBrightness = Ev;
		if (bOpens)
		{
			Settings.AutoExposureMinBrightness = Ev - 1.f;
		}
		bFireExposed = bExposed;
	}
}

void AGlpGame::SyncStorm(float DeltaSeconds)
{
	if (!Storm)
	{
		Storm = MakeShared<FGlpStorm>();
		Storm->ReadSwitches();
	}
	FGlpStrike Stroke;
	float Seconds = 0.f;
	// Never on a stopped clock: a flash would stand for as long as the menu stays open.
	const bool bStorm = Audio && DeltaSeconds > 0.f && Audio->NextStroke(Stroke, Seconds);
	Storm->Update(GetWorld(), Camera->GetComponentTransform(), bStorm ? &Stroke : nullptr, Seconds, DeltaSeconds, Moment);
}

void AGlpGame::SyncSound(const glp_state& State, bool bInside, float DeltaSeconds)
{
	if (!Audio)
	{
		return;
	}
	auto ToSim = [](const FVector& V) { return FVector3f(V.X, V.Z, -V.Y); };   // the way back of GlpSpace::SimToUnreal
	if (!bPostsHeard)
	{
		// The marker posts are the level's own; the simulation, whose props the sound knows, has none.
		bPostsHeard = true;
		TArray<FVector3f> Posts;
		for (TActorIterator<AActor> It(GetWorld()); It; ++It)
		{
			It->ForEachComponent<UInstancedStaticMeshComponent>(false, [&](const UInstancedStaticMeshComponent* Rows)
			{
				if (!Rows->GetStaticMesh() || !Rows->GetStaticMesh()->GetName().StartsWith(TEXT("SM_Delineator")))
				{
					return;
				}
				for (int32 i = 0; i < Rows->GetInstanceCount(); i++)
				{
					FTransform At;
					Rows->GetInstanceTransform(i, At, true);
					Posts.Add(ToSim(At.GetLocation()) * 0.01f);
				}
			});
		}
		Audio->SetPosts(MoveTemp(Posts));
	}
	FGlpSoundScene Scene;
	Scene.Library = Library;
	Scene.Session = Session;
	Scene.Car = CarSpec;
	Scene.TrafficModels = &TrafficModels;
	const FTransform& Eye = Camera->GetComponentTransform();
	Scene.Eye = ToSim(Eye.GetLocation()) * 0.01f;
	Scene.EyeRight = ToSim(Eye.GetUnitAxis(EAxis::Y));
	Scene.EyeAhead = ToSim(Eye.GetUnitAxis(EAxis::X));
	FMemory::Memcpy(Scene.Hours, Moment.Share, sizeof(Scene.Hours));
	Scene.bInside = bInside;
	Scene.bWipers = bWindscreenShown && Wipers.bOn;
	Scene.WiperPhase = Wipers.Phase();
	Scene.bRain = State.weather == GLP_WEATHER_RAIN;
	FGlpCrashHeard Breaks;
	if (Crash)
	{
		Crash->TakeSound(Breaks);
		Roadside->TakeSound(Breaks);
		Scene.Wreck = &Breaks;
	}
	Audio->Update(State, Scene, DeltaSeconds);
}

void AGlpGame::UpdateTipping()
{
	for (int32 i = Tipping.Num() - 1; i >= 0; i--)
	{
		const FTip& Tip = Tipping[i];
		const float T = FMath::Clamp((Time - Tip.Start) / 0.35f, 0.f, 1.f);
		const float Angle = FMath::Lerp(0.f, 1.45f, 1.f - (1.f - T) * (1.f - T));
		if (const FSign* Sign = Signs.Find(Tip.Prop); Sign && Sign->Actor.IsValid())
		{
			// The sign keeps its heading and leans over about its base, away from the car.
			Sign->Actor->SetActorRotation(FQuat(Tip.Axis, Angle) * Sign->Rest);
		}
		if (T >= 1.f)
		{
			Tipping.RemoveAt(i);
		}
	}
}

void AGlpGame::MapProps()
{
	// The simulation's props by index, matched by position to the imported props that Scripts/build_scene.py
	// tagged GLP.Prop (the export names them Sign-..., Crossbuck-... but labels do not survive cooking). Only the
	// ones that tip over need an actor.
	TArray<glp_prop> Props;
	Props.SetNum(FMath::Max(Library->Props(Session, nullptr, 0), 1));
	const int32 Count = Library->Props(Session, Props.GetData(), Props.Num());
	TArray<AActor*> Candidates;
	for (AActor* Actor : TActorRange<AActor>(GetWorld()))
	{
		if (Actor->ActorHasTag(TEXT("GLP.Prop")))
		{
			Candidates.Add(Actor);
		}
	}
	for (int32 i = 0; i < Count && i < Props.Num(); i++)
	{
		if (Props[i].kind != GLP_PROP_SIGN && Props[i].kind != GLP_PROP_CROSSBUCK)
		{
			continue;
		}
		const FVector Where = GlpSpace::SimToUnreal(Props[i].position);
		AActor* Best = nullptr;
		double BestDistance = 250.0;   // cm
		for (AActor* Actor : Candidates)
		{
			const double Distance = FVector::Dist2D(Actor->GetActorLocation(), Where);
			if (Distance < BestDistance)
			{
				Best = Actor;
				BestDistance = Distance;
			}
		}
		if (Best)
		{
			Best->GetRootComponent()->SetMobility(EComponentMobility::Movable);
			Signs.Add(i, { Best, Best->GetActorQuat() });
			Candidates.Remove(Best);
		}
	}
	UE_LOG(LogGlpGame, Log, TEXT("%d props, %d of them can be knocked over"), Count, Signs.Num());

	// The herd: the level's cows (GLP.Cow) by the simulation's, nearest first.
	Cows.Reset();
	CowBodies.SetNum(FMath::Max(Library->Cows(Session, nullptr, 0), 0));
	const int32 Herd = FMath::Min(Library->Cows(Session, CowBodies.GetData(), CowBodies.Num()), CowBodies.Num());
	Candidates.Reset();
	for (AActor* Actor : TActorRange<AActor>(GetWorld()))
	{
		if (Actor->ActorHasTag(TEXT("GLP.Cow")))
		{
			Candidates.Add(Actor);
		}
	}
	for (int32 i = 0; i < Herd; i++)
	{
		const FVector Where = GlpSpace::SimToUnreal(CowBodies[i].position);
		AActor* Best = nullptr;
		double BestDistance = 150.0;   // cm
		for (AActor* Actor : Candidates)
		{
			const double Distance = FVector::Dist2D(Actor->GetActorLocation(), Where);
			if (Distance < BestDistance)
			{
				Best = Actor;
				BestDistance = Distance;
			}
		}
		UStaticMeshComponent* Mesh = Best ? Best->FindComponentByClass<UStaticMeshComponent>() : nullptr;
		if (Mesh)
		{
			Candidates.Remove(Best);
			FCow& Cow = Cows.AddDefaulted_GetRef();
			Cow.Mesh = Mesh;
			Cow.Body = i;
			Cow.Offset = Best->GetActorLocation() - Where;
			Cow.Seen = Where;
			const TArray<float>& Data = Mesh->GetDefaultCustomPrimitiveData().Data;
			Cow.Rest = Cow.Lift = Data.IsValidIndex(0) ? Data[0] : 0.f;
			Cow.Alert = 22.f + 40.f * (Data.IsValidIndex(3) ? Data[3] : 0.5f);
		}
	}
	UE_LOG(LogGlpGame, Log, TEXT("%d cows, %d of them in the level"), Herd, Cows.Num());
}

void AGlpGame::Automate(float DeltaSeconds)
{
	if (bClockFromStart || Current.phase == GLP_PHASE_DRIVING || DriveTime > 0.f)
	{
		DriveTime += DeltaSeconds;
	}
	LogTimer += DeltaSeconds;
	if (LogTimer >= 1.f)
	{
		LogTimer = 0.f;
		UE_LOG(LogGlpGame, Log, TEXT("t %.1f s (clock %.1f), phase %d, %.0f km/h, gear %d, %.0f rpm, at (%.1f, %.1f, %.1f), lap %d, score %lld, %s%s%s"),
			DriveTime, Time, Current.phase, Current.speed * 3.6f, Current.gear, Current.rpm, Current.position[0], Current.position[1], Current.position[2],
			Current.lap, static_cast<long long>(Current.score), Current.on_road ? TEXT("on road") : TEXT("off road"),
			Current.train_running ? *FString::Printf(TEXT(", train %.0f m away"), TrainDistance) : TEXT(""),
			MessageText.IsEmpty() ? TEXT("") : *(TEXT(", \"") + MessageText + TEXT("\"")));
	}
	if (NextShot < ShotTimes.Num() && DriveTime >= ShotTimes[NextShot])
	{
		const FString Directory = FPaths::Combine(FPaths::ProjectSavedDir(), TEXT("Screenshots"), TEXT("Glp"));
		IFileManager::Get().MakeDirectory(*Directory, true);
		// Several pictures within a second (a crash) are told apart by their hundredths.
		const float At = ShotTimes[NextShot];
		const FString File = FPaths::Combine(Directory, FMath::IsNearlyEqual(At, FMath::RoundToFloat(At), 0.004f) ? FString::Printf(TEXT("%s_%02d.png"), ViewTag(), FMath::RoundToInt(At)) : FString::Printf(TEXT("%s_%05.2f.png"), ViewTag(), At));
		FScreenshotRequest::RequestScreenshot(File, true, false);
		UE_LOG(LogGlpGame, Log, TEXT("screenshot requested: %s"), *File);
		NextShot++;
	}
	if (TourSeconds > 0.f)
	{
		// The tour (0.78): this car's picture TourSeconds into its credit, then the next car's credit, and out after the last.
		TourClock += DeltaSeconds;
		if (!bTourShot && TourClock >= TourSeconds)
		{
			const FString Directory = FPaths::Combine(FPaths::ProjectSavedDir(), TEXT("Screenshots"), TEXT("Glp"));
			IFileManager::Get().MakeDirectory(*Directory, true);
			const FString File = FPaths::Combine(Directory, FString::Printf(TEXT("tour_%02d_%s.png"), CarIndex, ViewTag()));
			FScreenshotRequest::RequestScreenshot(File, true, false);
			UE_LOG(LogGlpGame, Log, TEXT("tour: %s photographed: %s"), *CarNameText, *File);
			bTourShot = true;
		}
		else if (bTourShot && TourClock >= TourSeconds + 0.5f)
		{
			bTourShot = false;
			TourClock = 0.f;
			if (TourCars.IsEmpty())
			{
				UE_LOG(LogGlpGame, Log, TEXT("tour: done"));
				TourSeconds = 0.f;
				FPlatformMisc::RequestExit(false);
			}
			else
			{
				CarIndex = TourCars[0];
				TourCars.RemoveAt(0);
				NewSession();
			}
		}
	}
	RunStills(DeltaSeconds);
	if (QuitAfter > 0.f && DriveTime >= QuitAfter)
	{
		UE_LOG(LogGlpGame, Log, TEXT("quitting after %.1f s of driving"), DriveTime);
		FPlatformMisc::RequestExit(false);
		QuitAfter = 0.f;
	}
}

void AGlpGame::ShowStill()
{
	const FGlpStill& Still = Stills[0];
	const bool bClock = Still.Clock >= 0.f && Still.Clock != FixedClock;
	const bool bLight = Still.Light >= 0 && (Still.Light != FixedLight || FixedClock >= 0.f);
	const bool bWeather = Still.Weather >= 0 && Still.Weather != FixedWeather;
	const bool bCar = Still.Car >= 0 && Still.Car != CarIndex && Cars.IsValidIndex(Still.Car) && Cars[Still.Car];
	FixedLight = bLight ? Still.Light : FixedLight;
	FixedClock = bClock ? Still.Clock : bLight ? -1.f : FixedClock;
	FixedWeather = bWeather ? Still.Weather : FixedWeather;
	CarIndex = bCar ? Still.Car : CarIndex;
	FixedCamera = Still.Camera;
	Orbit = Still.Orbit;
	// A camera outside the car draws it whole, as the chase view does.
	Rig.View = Still.View.Get(FixedCamera || Orbit ? EGlpView::Chase : Rig.View);
	Rig.Reset();
	if (bLight || bClock || bWeather || bCar)
	{
		NewSession();
	}
	ApplyViewLook();
	for (const FString& Command : Still.Commands)
	{
		GEngine->Exec(GetWorld(), *Command);
	}
	if (Still.Commands.ContainsByPredicate([](const FString& Command) { return Command.StartsWith(TEXT("glp.Look")); }))
	{
		ApplyWeather();
	}
	StillClock = 0.f;
	bStillShot = false;
}

void AGlpGame::RunStills(float DeltaSeconds)
{
	if (Stills.IsEmpty())
	{
		return;
	}
	if (StillClock < 0.f)
	{
		ShowStill();
		return;
	}
#if WITH_EDITOR
	// In the editor's -game a new material shows the grey default until its shaders are compiled, a new texture a plain colour until it is built: the picture waits for both, ten minutes at most.
	if (((GShaderCompilingManager && GShaderCompilingManager->IsCompiling()) || FAssetCompilingManager::Get().GetNumRemainingAssets() > 0) && StillWaited < 600.f)
	{
		StillWaited += DeltaSeconds;
		StillClock = 0.f;
		return;
	}
#endif
	StillClock += DeltaSeconds;
	const float Settle = Stills[0].Settle >= 0.f ? Stills[0].Settle : StillSettle;
	if (!bStillShot && StillClock >= Settle)
	{
		IFileManager::Get().MakeDirectory(*StillsFolder, true);
		const FString File = FPaths::Combine(StillsFolder, Stills[0].Name + TEXT(".png"));
		FScreenshotRequest::RequestScreenshot(File, true, false);
		UE_LOG(LogGlpGame, Log, TEXT("still: %s"), *File);
		bStillShot = true;
	}
	else if (bStillShot && StillClock >= Settle + 0.2f)
	{
		// The picture is read back at the end of the frame it was asked for in; the cut waits a few frames.
		Stills.RemoveAt(0);
		if (Stills.IsEmpty())
		{
			UE_LOG(LogGlpGame, Log, TEXT("stills: done"));
			FPlatformMisc::RequestExit(false);
			return;
		}
		ShowStill();
	}
}

FString AGlpGame::SavedFile(const TCHAR* Name) const
{
	// The player's data folder (0.78, GlpInstance::DataDir): until 0.77 the game's own Saved/GrudgeLap.
	return FPaths::Combine(GlpInstance::DataDir(), Name);
}

void AGlpGame::LoadSettings()
{
	FString Text;
	if (!FFileHelper::LoadFileToString(Text, *SavedFile(TEXT("settings.ini"))))
	{
		return;
	}
	TArray<FString> Lines;
	Text.ParseIntoArrayLines(Lines);
	for (const FString& Line : Lines)
	{
		FString Key, Value;
		if (!Line.Split(TEXT("="), &Key, &Value))
		{
			continue;
		}
		if (Key == TEXT("car"))
		{
			CarIndex = FCString::Atoi(*Value);
		}
		else if (Key == TEXT("transmission"))
		{
			Transmission = FMath::Clamp(FCString::Atoi(*Value), 0, 2);
		}
		else if (Key == TEXT("weather"))
		{
			WeatherChoice = FMath::Clamp(FCString::Atoi(*Value), 0, 4);
		}
		else if (Key == TEXT("light"))
		{
			LightChoice = FMath::Clamp(FCString::Atoi(*Value), 0, 4);
		}
		else if (Key == TEXT("clock"))
		{
			ClockChoice = static_cast<float>(GlpDaylight::Parse(Value));
		}
		else if (Key == TEXT("pace"))
		{
			// By its times, which a later version's list may have elsewhere.
			const TConstArrayView<GlpDaylight::FPace> Paces = GlpDaylight::Paces();
			const float Times = FCString::Atof(*Value);
			PaceChoice = FMath::Max(Paces.IndexOfByPredicate([Times](const GlpDaylight::FPace& One) { return One.Times == Times; }), 0);
		}
		else if (Key == TEXT("traffic"))
		{
			TrafficChoice = TrafficOf(Value, TrafficChoice);
		}
		else if (Key == TEXT("view"))
		{
			// The camera's view is kept since 0.78 (the Godot version started every run in the seat).
			Rig.View = Value == TEXT("chase") ? EGlpView::Chase : Value == TEXT("film") ? EGlpView::Film : EGlpView::Cockpit;
		}
		else if (Key == TEXT("units"))
		{
			// Metric by default since 0.14: the old "kmh" key is left unread, so a copy that never chose gets km/h once.
			bKmh = !Value.Equals(TEXT("mph"), ESearchCase::IgnoreCase);
		}
		else if (Key == TEXT("upscaling"))
		{
			UpscaleChoice = UpscaleOf(Value, UpscaleChoice);
		}
		else if (Key == TEXT("graphics"))
		{
			Graphics = GlpGraphics::Named(Value, Graphics);
			bPictureChosen = Value != TEXT("auto");   // written until the first start has timed the card
		}
		else if (Key == TEXT("resolution"))
		{
			ResolutionShare = FMath::Clamp(FCString::Atoi(*Value), 50, 100);
		}
		else if (Key == TEXT("suited"))
		{
			// The window the card was measured with, or "own": the player's choice.
			FString Wide, High;
			SuitedFor = Value.Split(TEXT("x"), &Wide, &High) ? FIntPoint(FCString::Atoi(*Wide), FCString::Atoi(*High)) : FIntPoint(-1, -1);
		}
		else if (Key == TEXT("rr"))
		{
			bRayReconstruction = FCString::Atoi(*Value) != 0;
		}
		else if (Key == TEXT("framegen"))
		{
			FrameGen.Choose(FGlpFrameGen::Named(Value, FrameGen.Chosen()));
		}
		else if (Key == TEXT("fps"))
		{
			// The Godot version's key for its counter (settings.cfg: fps=1).
			bFrameRate = FCString::Atoi(*Value) != 0;
		}
		else if (Key == TEXT("hands"))
		{
			bHands = FCString::Atoi(*Value) != 0;
		}
		else if (Key == TEXT("lens"))
		{
			bDashcam = Value == TEXT("dashcam");
		}
		else if (Key == TEXT("controller"))
		{
			Input.Controller = Value == TEXT("set") ? EGlpController::WheelSet : Value == TEXT("wheel") ? EGlpController::MiniWheel : EGlpController::Pad;
		}
		else if (Input.Wheel.ReadLine(Key, Value) || Input.Rig.ReadLine(Key, Value))
		{
			// The little wheel's own lines (0.99), and a real set's, device by device (0.100).
		}
		else
		{
			// Each car's paint (0.79): paint.<car>, as the Godot version's settings name them.
			Paints.ReadLine(Key, Value);
		}
	}
}

void AGlpGame::SaveSettings() const
{
	// While the card is being measured the picture is a step's, not a choice: what is kept is the picture the measuring starts from.
	const GlpGraphics::FSuit& Base = GlpGraphics::Suit(GlpGraphics::SuitBase);
	const int32 Upscaling = bSuitUnfinished && !bSuitKeepsUpscaler ? Base.Upscaling : UpscaleChoice;
	const bool bReconstruct = bSuitUnfinished && !bSuitKeepsUpscaler ? Base.bRayReconstruction : bRayReconstruction;
	FString Text = FString::Printf(TEXT("car=%d\ntransmission=%d\nunits=%s\nweather=%d\nlight=%d\nview=%s\ngraphics=%s\nresolution=%d\nupscaling=%s\nrr=%d\nframegen=%s\nfps=%d\nhands=%d\n"), CarIndex, Transmission, bKmh ? TEXT("kmh") : TEXT("mph"),
		WeatherChoice, LightChoice, ViewTag(), bPictureChosen ? *FString(GlpGraphics::Name(Graphics)).ToLower() : TEXT("auto"), bSuitUnfinished ? 100 : ResolutionShare, UpscaleTags[FMath::Clamp(Upscaling, 0, 5)], bReconstruct ? 1 : 0, *FString(FGlpFrameGen::Name(FrameGen.Chosen())).ToLower(), bFrameRate ? 1 : 0, bHands ? 1 : 0);
	if (ClockChoice >= 0.f)
	{
		Text += FString::Printf(TEXT("clock=%s\n"), *GlpDaylight::Text(ClockChoice));
	}
	if (PaceChoice > 0)
	{
		Text += FString::Printf(TEXT("pace=%.0f\n"), GlpDaylight::Paces()[PaceChoice].Times);
	}
	Text += FString::Printf(TEXT("traffic=%s\n"), TrafficTags[TrafficChoice]);
	if (SuitedFor.X != 0)
	{
		Text += SuitedFor.X < 0 ? FString(TEXT("suited=own\n")) : FString::Printf(TEXT("suited=%dx%d\n"), SuitedFor.X, SuitedFor.Y);
	}
	Text += FString::Printf(TEXT("lens=%s\ncontroller=%s\n"), bDashcam ? TEXT("dashcam") : TEXT("natural"), Input.Controller == EGlpController::WheelSet ? TEXT("set") : Input.Controller == EGlpController::MiniWheel ? TEXT("wheel") : TEXT("pad")) + Input.Wheel.Lines() + Input.Rig.Lines();
	// The paints after the rest: one line for every car that is not in its own colour.
	FFileHelper::SaveStringToFile(Text + Paints.Lines(), *SavedFile(TEXT("settings.ini")));
}

void AGlpGame::OwnPicture()
{
	bPictureChosen = true;
	bSuitUnfinished = false;
	ResolutionShare = ShareNow();   // as it is seen now
	SuitedFor = FIntPoint(-1, -1);
	SuitNotice.Reset();   // it names the choice made for the player, which this one replaces
}

void AGlpGame::TakeSuit(int32 Step)
{
	const GlpGraphics::FSuit& Suit = GlpGraphics::Suit(Step);
	const FIntPoint Window = WindowSize();
	SuitStep = Step;
	SuitClock = 0.f;
	SuitRough = 0.f;
	SuitTimes.Reset();
	bSuitUnfinished = true;
	Graphics = Suit.Preset;
	GlpGraphics::Apply(Graphics);
	ResolutionShare = Suit.bFewerPixels ? GlpGraphics::FewerPixels(static_cast<int64>(Window.X) * Window.Y) : 100;
	if (!bSuitKeepsUpscaler)
	{
		UpscaleChoice = Suit.Upscaling;
		bRayReconstruction = Suit.bRayReconstruction;
	}
	ApplyUpscaling();
}

void AGlpGame::SuitCard(float DeltaSeconds)
{
	const FIntPoint Window = WindowSize();
	GlpGraphics::FCard Card;
	Card.Pixels = static_cast<int64>(Window.X) * Window.Y;
	Card.bDlss = bDlss;
	Card.bReconstructs = bDlssRR;
	if (Current.phase != GLP_PHASE_SELECT_TRANSMISSION || PauseMenu.bOpen || Room.bOpen || Window.X < 320)
	{
		if (SuitStep != INDEX_NONE && !bPictureChosen && !bSuitKeepsUpscaler && Window.X >= 320)
		{
			// Broken off, by a player who starts at once: until the next title screen, which measures from the start again, the picture is the step that the times so far point to. Without any,
			// a very large window counts as too much for the card. The first credit at 2560x2880 ran in the heaviest picture, at seventeen a second.
			const float Ms = SuitRough > 0.f ? SuitRough : GlpGraphics::FewerPixels(Card.Pixels) < 100 ? 60.f : 0.f;
			const int32 Step = Ms <= GlpGraphics::SuitEnoughMs ? INDEX_NONE : SuitStep == GlpGraphics::SuitBase ? GlpGraphics::Suiting(Ms, Card) : GlpGraphics::Lighter(SuitStep, Card);
			if (Step != INDEX_NONE && Step != SuitStep)
			{
				TakeSuit(Step);
			}
		}
		SuitStep = INDEX_NONE;   // an interrupted measuring begins again on the next title screen
		return;
	}
	if (bPictureChosen && SuitedFor.X >= 0 && !FApp::IsUnattended())
	{
		// Measured for a much smaller window; or by 0.92, which did not say for which and drew fewer pixels than the screen has where Windows scales it.
		const int64 Before = static_cast<int64>(SuitedFor.X) * SuitedFor.Y;
		if (Before > 0 ? Card.Pixels * 10 > Before * 13 : GEngine->GameViewport->GetDPIScale() > 1.05f)
		{
			bPictureChosen = false;
			UpscaleChoice = GlpGraphics::Suit(GlpGraphics::SuitBase).Upscaling;
		}
	}
	if (bPictureChosen)
	{
		return;
	}
	if (SuitStep == INDEX_NONE)
	{
		if (!bSuitUnfinished)
		{
			// A mode the player chose in an earlier version stays.
			bSuitKeepsUpscaler = UpscaleChoice != GlpGraphics::Suit(GlpGraphics::SuitBase).Upscaling;
		}
		SuitTooSlow = INDEX_NONE;
		TakeSuit(GlpGraphics::SuitBase);
	}
	// The first seconds go to what the level streams in and to the light's first look round, a later step's to the change of the picture.
	const bool bFirst = SuitStep == GlpGraphics::SuitBase;
	const float Settling = bFirst ? 4.f : 1.5f;
	const float Now = static_cast<float>(FPlatformTime::ToMilliseconds(RHIGetGPUFrameCycles()));
	SuitRough = SuitRough > 0.f ? FMath::Lerp(SuitRough, Now, 0.1f) : Now;
	SuitClock += DeltaSeconds;
	if (LightHurry > 0.f)
	{
		// The player changed the hour: while Lumen hurries after it a picture costs more than it will.
		SuitClock = FMath::Min(SuitClock, Settling - 0.5f);
		SuitTimes.Reset();
	}
	if (SuitClock < Settling)
	{
		return;
	}
	SuitTimes.Add(Now);
	if (SuitClock < Settling + (bFirst ? 2.5f : 1.2f) || SuitTimes.Num() < 16)
	{
		return;
	}
	SuitTimes.Sort();
	const float Ms = SuitTimes[SuitTimes.Num() / 2];
	UE_LOG(LogGlpGame, Log, TEXT("the card needs %.1f ms for the title screen at %s, %s, a picture of %dx%d, Ray Reconstruction %s"), Ms, GlpGraphics::Name(Graphics), *UpscalingLine(), PictureSize().X, PictureSize().Y,
		bDlssRR && bRayReconstruction && UpscaleChoice != 0 ? TEXT("on") : TEXT("off"));
	int32 Next = INDEX_NONE;
	if (Ms > GlpGraphics::SuitEnoughMs)
	{
		SuitTooSlow = FMath::Max(SuitTooSlow, SuitStep);
	}
	if (bFirst && !bSuitKeepsUpscaler)
	{
		Next = GlpGraphics::Suiting(Ms, Card);
		if (Next <= SuitTooSlow)
		{
			Next = INDEX_NONE;   // ULTRA has been tried and was too much
		}
	}
	else if (Ms > GlpGraphics::SuitEnoughMs)
	{
		// With the upscaler's mode the player's, only the steps that change the rest are any.
		Next = SuitStep;
		do
		{
			Next = GlpGraphics::Lighter(Next, Card);
		}
		while (bSuitKeepsUpscaler && Next != INDEX_NONE && GlpGraphics::Suit(Next).Preset == Graphics && (!GlpGraphics::Suit(Next).bFewerPixels || GlpGraphics::FewerPixels(Card.Pixels) == ResolutionShare));
	}
	else if (!bSuitKeepsUpscaler)
	{
		Next = GlpGraphics::Finer(Ms, SuitStep, SuitTooSlow, Card);
	}
	if (Next != INDEX_NONE && Next != SuitStep && Ms >= 0.5f)   // a card that tells no times keeps the game's own picture
	{
		TakeSuit(Next);
		return;
	}
	bPictureChosen = true;
	bSuitUnfinished = false;
	SuitedFor = Window;
	SuitNotice = FString::Printf(TEXT("the picture is set for this graphics card: %s, %d x %d, %s (the menu changes it)"), GlpGraphics::Name(Graphics), PictureSize().X, PictureSize().Y, *UpscalingLine());
	SaveSettings();
}

void AGlpGame::LoadScores()
{
	FString Text;
	if (FFileHelper::LoadFileToString(Text, *SavedFile(TEXT("scores.txt"))) && !Scores.Parse(Text))
	{
		UE_LOG(LogGlpGame, Warning, TEXT("high scores could not be read; the factory table stands"));
	}
}

void AGlpGame::SaveScores() const
{
	FFileHelper::SaveStringToFile(Scores.Serialize(), *SavedFile(TEXT("scores.txt")));
}

FString AGlpGame::BestLapFile() const
{
	// Each car its own best lap, as the Godot version keeps them since 0.73 (bestlap-<style>.bin): one file for every
	// car had the ghost of one car's lap race in the shape of another. The old best_lap.bin, of an unknown car, is left.
	return FString::Printf(TEXT("best_lap_%d.bin"), CarIndex);
}

void AGlpGame::SaveBestLap()
{
	const int32 Size = Library->BestLap(Session, nullptr, 0);
	if (Size <= 0)
	{
		return;
	}
	TArray<uint8> Bytes;
	Bytes.SetNum(Size);
	Library->BestLap(Session, Bytes.GetData(), Size);
	if (FFileHelper::SaveArrayToFile(Bytes, *SavedFile(*BestLapFile())))
	{
		UE_LOG(LogGlpGame, Log, TEXT("best lap saved: %.2f s"), Current.best_lap_time);
	}
}

bool AGlpGame::LoadBestLap()
{
	TArray<uint8> Bytes;
	if (!FFileHelper::LoadFileToArray(Bytes, *SavedFile(*BestLapFile()), FILEREAD_Silent))
	{
		return false;
	}
	if (Library->LoadBestLap(Session, Bytes.GetData(), Bytes.Num()) != 0)
	{
		UE_LOG(LogGlpGame, Warning, TEXT("best lap could not be loaded: %s"), *Library->LastError());
		return false;
	}
	return true;
}

void AGlpGame::StepCar(int32 Direction)
{
	for (int32 i = 1; i < Cars.Num(); i++)
	{
		const int32 Candidate = (CarIndex + (Direction < 0 ? -i : i) + Cars.Num() * i) % Cars.Num();
		if (Cars[Candidate] && IsDrivable(Candidate))
		{
			CarIndex = Candidate;
			break;
		}
	}
	SaveSettings();
	NewSession();
}

/** Whether the window fills the screen now; what the settings have kept can be another thing (a start with -windowed). */
static bool FillsScreen(const UGameUserSettings* Settings)
{
	const UGameViewportClient* Client = GEngine ? GEngine->GameViewport : nullptr;
	return Client && Client->Viewport ? Client->Viewport->IsFullscreen() : Settings && Settings->GetFullscreenMode() != EWindowMode::Windowed;
}

void AGlpGame::ToggleFullScreen()
{
	if (FrameGen.Running() != EGlpFrameGen::Off)
	{
		// NVIDIA asks for frame generation to be off before the window changes: StepFrameGen comes back here when the pictures on their way are out.
		TurnWindowIn = 6;
		return;
	}
	if (UGameUserSettings* Settings = GEngine ? GEngine->GetGameUserSettings() : nullptr)
	{
		// On the screen where the window stands, which is kept for the next start, as the engine's own handling of the key does it.
		const FViewport* View = GEngine->GameViewport ? GEngine->GameViewport->Viewport : nullptr;
		const int32 Screen = View ? View->GetCurrentMonitorIndex() : INDEX_NONE;
		if (const TArray<FMonitorInfo>& Screens = FSlateApplication::Get().GetCachedDisplayMetricsByRef().MonitorInfo; Screens.IsValidIndex(Screen))
		{
			Settings->SetDisplayProperties(Screens[Screen].ID, Screen);
		}
		// No size is asked for a window, so that the engine picks one that fits: one as large as the screen it leaves has its title bar above the screen's edge.
		EWindowMode::Type Mode = FillsScreen(Settings) ? EWindowMode::Windowed : EWindowMode::WindowedFullscreen;
		FIntPoint Size = Mode == EWindowMode::Windowed ? FIntPoint::ZeroValue : Settings->GetDesktopResolution();
		UGameEngine::DetermineGameWindowResolution(Size.X, Size.Y, Mode, true, Screen);
		Settings->SetScreenResolution(Size);
		Settings->SetFullscreenMode(Mode);
		// Not ApplySettings: it would put the frame limit and the graphics back to what they were when the engine started. Kept for the next start.
		Settings->ApplyResolutionSettings(false);
		Settings->ConfirmVideoMode();
		Settings->SaveSettings();
	}
}

void AGlpGame::OpenMenu(EGlpMenuLine At)
{
	// The Godot version's PauseMenu: Esc or the pad's Back, any time. The game holds still behind it.
	PauseMenu.bOpen = true;
	if (Storm)
	{
		// The storm does not run on behind the menu: a flash that is on would stand there for as long as it is open.
		Storm->Rest();
	}
	TurnPage(EGlpMenuPage::Main, At);
	Input.Reset();
	if (Audio)
	{
		Audio->SetHush(true);
	}
	if (APlayerController* Player = GetWorld()->GetFirstPlayerController())
	{
		// The mouse chooses too: its pointer shows while the menu is open, and the window lets go of it.
		FInputModeGameAndUI Mode;
		Mode.SetHideCursorDuringCapture(false);
		Mode.SetLockMouseToViewportBehavior(EMouseLockMode::DoNotLock);
		Player->SetInputMode(Mode);
		Player->SetShowMouseCursor(true);
	}
}

void AGlpGame::TurnPage(EGlpMenuPage Page, EGlpMenuLine At)
{
	PauseMenu.Page = Page;
	PauseMenu.Learning = EGlpShift::Count;
	PauseMenu.Cursor = 0;
	FillMenu();
	PauseMenu.Cursor = FMath::Max(PauseMenu.Find(At), 0);
	MenuMouse = FVector2f(-1.f, -1.f);
}

void AGlpGame::CloseMenu()
{
	PauseMenu.bOpen = false;
	Input.Reset();
	if (Audio)
	{
		Audio->SetHush(false);
	}
	if (APlayerController* Player = GetWorld()->GetFirstPlayerController())
	{
		Player->SetInputMode(FInputModeGameOnly());
		Player->SetShowMouseCursor(false);
	}
}

void AGlpGame::FillMenu()
{
	TArray<FGlpMenu::FLine>& Lines = PauseMenu.Lines;
	Lines.Reset();
	auto Add = [&Lines](EGlpMenuLine Kind, FString Text) { Lines.Add({ Kind, MoveTemp(Text) }); };
	PauseMenu.bAside = OnTitle() && !bAttract;
	PauseMenu.bNoteWarns = false;
	if (PauseMenu.Page == EGlpMenuPage::Picture)
	{
		FillPicturePage();
		return;
	}
	if (PauseMenu.Page == EGlpMenuPage::Controls)
	{
		FillControlsPage();
		return;
	}
	if (PauseMenu.ShowsDevices())
	{
		// One line to leave by; the rest of the page is the question and the devices (GlpHud).
		PauseMenu.DeviceCount = Input.Devices.All().Num();
		const bool bAsks = PauseMenu.Page == EGlpMenuPage::Assign;
		Add(EGlpMenuLine::Back, bAsks ? Input.Assignment.IsDone() ? TEXT("KEEP IT") : TEXT("LEAVE IT AS IT WAS") : TEXT("BACK"));
		PauseMenu.Cursor = 0;
		PauseMenu.bNoteWarns = Input.Devices.All().IsEmpty();
		PauseMenu.Note = Input.Devices.IsLooking() ? TEXT("looking for controllers...") : PauseMenu.bNoteWarns ? TEXT("Windows has no wheel or pedals: plug them in, with their own driver installed")
			: bAsks ? Input.Assignment.IsDone() ? TEXT("BACKSPACE: the last one again     ESC: leave it as it was") : TEXT("SPACE: there is none     BACKSPACE: the last one again     ESC: leave it as it was") : TEXT("each axis from -100 to 100, as the device reports it");
		return;
	}
	Add(EGlpMenuLine::Continue, TEXT("CONTINUE"));
	if (PauseMenu.Page == EGlpMenuPage::Lost)
	{
		Add(EGlpMenuLine::Controls, TEXT("CONTROLS"));
		PauseMenu.Cursor = FMath::Clamp(PauseMenu.Cursor, 0, Lines.Num() - 1);
		PauseMenu.bNoteWarns = !Input.HasPad();
		PauseMenu.Note = Input.HasPad() ? TEXT("the game goes on where it stood") : TEXT("plug it in again, or press ENTER for the keyboard");
		return;
	}
	Add(EGlpMenuLine::NewGame, TEXT("NEW GAME"));
	Add(EGlpMenuLine::Car, FString::Printf(TEXT("CAR: %s"), *CarNameText));
	Add(EGlpMenuLine::Paint, FString::Printf(TEXT("PAINT: %s"), *(RunPaint.IsSet() ? RunPaint->Name() : PaintName())));
	Add(EGlpMenuLine::Camera, FString::Printf(TEXT("CAMERA: %s"), ViewName()));
	// The weather and the hour are a credit's: chosen during one, they come with the next game.
	const bool bTitle = OnTitle();
	Add(EGlpMenuLine::Weather, FString::Printf(TEXT("WEATHER: %s%s"), WeatherName(), !bTitle && WeatherChoice != SessionWeather ? TEXT("   (NEXT GAME)") : TEXT("")));
	Add(EGlpMenuLine::Light, FString::Printf(TEXT("LIGHT: %s%s"), *LightName(), !bTitle && (LightChoice != SessionLight || ClockChoice != SessionClock) ? TEXT("   (NEXT GAME)") : TEXT("")));
	Add(EGlpMenuLine::Pace, FString::Printf(TEXT("TIME PASSES: %s"), GlpDaylight::Paces()[PaceChoice].Name));
	Add(EGlpMenuLine::Traffic, FString::Printf(TEXT("TRAFFIC: %s%s"), TrafficNames[Density()], !bTitle && TrafficChoice != SessionTraffic ? TEXT("   (NEXT GAME)") : TEXT("")));
	Add(EGlpMenuLine::Controls, FString::Printf(TEXT("CONTROLS: %s"), Input.Controller == EGlpController::WheelSet ? TEXT("STEERING WHEEL") : Input.Controller == EGlpController::MiniWheel ? TEXT("MINI WHEEL") : TEXT("KEYBOARD, GAMEPAD")));
	Add(EGlpMenuLine::Picture, TEXT("PICTURE AND SCREEN"));
	Add(EGlpMenuLine::Update, UpdateLine());
	Add(EGlpMenuLine::Quit, TEXT("QUIT GAME"));
	PauseMenu.Cursor = FMath::Clamp(PauseMenu.Cursor, 0, Lines.Num() - 1);

	// Under the lines: this copy's version and what its updater says.
	FString Says = Updater.Running() ? Updater.Status() : Updater.Why();
	if (Updater.Running() && Says.IsEmpty() && !Updater.Refusal().IsEmpty())
	{
		Says = Updater.Refusal();
	}
	PauseMenu.Note = Says.IsEmpty() ? FString::Printf(TEXT("GrudgeLap v%s"), *VersionText) : FString::Printf(TEXT("v%s   %s"), *VersionText, *Says);
	PauseMenu.bNoteWarns = Updater.Running() && Updater.Phase() == GLP_UPDATE_FAILED;
}

void AGlpGame::FillPicturePage()
{
	TArray<FGlpMenu::FLine>& Lines = PauseMenu.Lines;
	auto Add = [&Lines](EGlpMenuLine Kind, FString Text) { Lines.Add({ Kind, MoveTemp(Text) }); };
	Add(EGlpMenuLine::Graphics, FString::Printf(TEXT("GRAPHICS: %s"), GlpGraphics::Name(Graphics)));
	const FIntPoint Window = WindowSize();
	const FIntPoint Picture = PictureSize();
	Add(EGlpMenuLine::Resolution, FString::Printf(TEXT("RESOLUTION: %d X %d"), Picture.X, Picture.Y) + (Picture == Window ? FString() : FString::Printf(TEXT("   (%d %%)"), ShareNow())));
	Add(EGlpMenuLine::Upscaling, UpscalingLine());
	if (bDlssRR)
	{
		Add(EGlpMenuLine::RayReconstruction, FString::Printf(TEXT("DLSS RAY RECONSTRUCTION: %s"), UpscaleChoice == 0 ? TEXT("OFF (NEEDS DLSS)") : bRayReconstruction ? TEXT("ON") : TEXT("OFF")));
	}
	if (FrameGen.HasLine())
	{
		Add(EGlpMenuLine::FrameGeneration, FrameGen.Line());
	}
	if (DashLens)
	{
		Add(EGlpMenuLine::Lens, FString::Printf(TEXT("LENS: %s"), bDashcam ? TEXT("DASHCAM") : TEXT("NATURAL")));
	}
	Add(EGlpMenuLine::Hands, FString::Printf(TEXT("HANDS ON THE WHEEL: %s"), bHands ? TEXT("ON") : TEXT("OFF")));
	Add(EGlpMenuLine::Units, FString::Printf(TEXT("UNITS: %s"), bKmh ? TEXT("KM/H") : TEXT("MPH")));
	const UGameUserSettings* Settings = GEngine ? GEngine->GetGameUserSettings() : nullptr;
	Add(EGlpMenuLine::FullScreen, FString::Printf(TEXT("FULL SCREEN: %s"), Settings && Settings->GetFullscreenMode() != EWindowMode::Windowed ? TEXT("ON") : TEXT("OFF")));
	// The counter under the clock (0.81): the Godot version had only its key, F6, which a pad has not.
	Add(EGlpMenuLine::FrameRate, FString::Printf(TEXT("FRAME RATE: %s"), bFrameRate ? TEXT("SHOWN") : TEXT("HIDDEN")));
	Add(EGlpMenuLine::Back, TEXT("BACK"));
	PauseMenu.Cursor = FMath::Clamp(PauseMenu.Cursor, 0, Lines.Num() - 1);
	PauseMenu.Note.Reset();
	if (const FString Advice = FrameGen.Advice(); !Advice.IsEmpty() && Lines[PauseMenu.Cursor].Kind == EGlpMenuLine::FrameGeneration)
	{
		PauseMenu.Note = Advice;
		PauseMenu.bNoteWarns = true;
	}
}

void AGlpGame::FillControlsPage()
{
	TArray<FGlpMenu::FLine>& Lines = PauseMenu.Lines;
	auto Add = [&Lines](EGlpMenuLine Kind, FString Text) { Lines.Add({ Kind, MoveTemp(Text) }); };
	const bool bWheel = Input.Controller == EGlpController::MiniWheel;
	const FGlpWheelSetup& Wheel = Input.Wheel;
	const bool bSet = Input.Controller == EGlpController::WheelSet;
	Add(EGlpMenuLine::Controller, FString::Printf(TEXT("CONTROLLER: %s"), bSet ? TEXT("STEERING WHEEL") : bWheel ? TEXT("MINI WHEEL") : TEXT("GAMEPAD")));
	if (bSet)
	{
		const FGlpDeviceWork& Set = Input.Rig.Steering();
		Add(EGlpMenuLine::Assign, Input.Rig.IsAssigned() ? TEXT("ASSIGN THE WHEEL AND PEDALS AGAIN") : TEXT("ASSIGN THE WHEEL AND PEDALS"));
		if (Input.Rig.IsAssigned())
		{
			Add(EGlpMenuLine::Turn, FString::Printf(TEXT("THE WHEEL TURNS: %d DEGREES"), Set.Turn));
			Add(EGlpMenuLine::Ratio, FString::Printf(TEXT("STEERING RATIO: %d TO 1%s"), Set.Ratio, Set.Ratio == 12 ? TEXT("  (AS ON THE SCREEN)") : TEXT("")));
			Add(EGlpMenuLine::DeadZone, FString::Printf(TEXT("DEAD ZONE: %d %%"), Set.DeadZone));
		}
		Add(EGlpMenuLine::Readings, TEXT("WHAT THE DEVICES REPORT"));
		Add(EGlpMenuLine::Back, TEXT("BACK"));
		PauseMenu.Cursor = FMath::Clamp(PauseMenu.Cursor, 0, Lines.Num() - 1);
		const EGlpMenuLine On = Lines[PauseMenu.Cursor].Kind;
		PauseMenu.bNoteWarns = !Input.Devices.IsLooking() && !Input.HasPad();
		PauseMenu.Note = Input.Devices.IsLooking() ? TEXT("looking for controllers...") : Input.Devices.All().IsEmpty() ? TEXT("Windows has no wheel or pedals: plug them in, with their own driver installed")
			: !Input.Rig.IsAssigned() ? TEXT("the game does not know this set yet: take ASSIGN") : !Input.HasPad() ? TEXT("the wheel that was assigned is not plugged in")
			: On == EGlpMenuLine::Turn ? TEXT("from stop to stop, as it is set in the wheel's own program") : On == EGlpMenuLine::Ratio ? TEXT("less: the car turns more for the same turn of the wheel")
			: On == EGlpMenuLine::DeadZone ? TEXT("0 is right for most: more only if the car pulls to a side") : TEXT("turn and press: what the game hears stands above");
		return;
	}
	if (bWheel)
	{
		Add(EGlpMenuLine::Gain, FString::Printf(TEXT("SENSITIVITY: %d %%"), Wheel.Gain));
		Add(EGlpMenuLine::DeadZone, FString::Printf(TEXT("DEAD ZONE: %d %%"), Wheel.DeadZone));
		Add(EGlpMenuLine::Centre, FString::Printf(TEXT("SET THE MIDDLE: %+.1f %%"), Wheel.Centre * 100.f));
		const struct { EGlpMenuLine Kind; const TCHAR* Name; EGlpShift Does; } Shifts[] = { { EGlpMenuLine::ShiftUp, TEXT("SHIFT UP"), EGlpShift::Up }, { EGlpMenuLine::ShiftDown, TEXT("SHIFT DOWN"), EGlpShift::Down },
			{ EGlpMenuLine::Neutral, TEXT("NEUTRAL"), EGlpShift::Neutral }, { EGlpMenuLine::Reverse, TEXT("REVERSE"), EGlpShift::Reverse } };
		for (const auto& Shift : Shifts)
		{
			const bool bWaits = PauseMenu.Learning == Shift.Does;
			Add(Shift.Kind, FString::Printf(TEXT("%s: %s"), Shift.Name, bWaits ? TEXT("PRESS THE BUTTON...") : TEXT("")));
			Lines.Last().Button = bWaits ? FKey() : Wheel.Button(Shift.Does);
		}
		Add(EGlpMenuLine::Defaults, TEXT("RESET TO DEFAULTS"));
	}
	Add(EGlpMenuLine::Back, TEXT("BACK"));
	PauseMenu.Cursor = FMath::Clamp(PauseMenu.Cursor, 0, Lines.Num() - 1);
	const EGlpMenuLine At = Lines[PauseMenu.Cursor].Kind;
	PauseMenu.bNoteWarns = !Input.HasPad() || Input.HasSparePad();
	PauseMenu.Note = !Input.HasPad() ? TEXT("no controller found: plug it in")
		: Input.HasSparePad() ? TEXT("two controllers: the game hears the one plugged in first")
		: At == EGlpMenuLine::Controller && !bWheel ? TEXT("a little wheel in the left stick's place? press right")
		: At == EGlpMenuLine::Gain ? TEXT("more: less turning of the wheel for the same bend")
		: At == EGlpMenuLine::DeadZone ? TEXT("if the car pulls to a side on a straight, a little more")
		: At == EGlpMenuLine::Centre ? TEXT("let go of the wheel, then press A")
		: At >= EGlpMenuLine::ShiftUp && At <= EGlpMenuLine::Reverse ? TEXT("press A, then the button you want for it")
		: TEXT("turn and press: what the game hears stands above");
}

void AGlpGame::RunMenu(APlayerController* Player)
{
	auto Taken = [this, Player]()
	{
		// The one line of a page that shows devices, by the keyboard or the mouse.
		FVector2f Point = FVector2f::ZeroVector;
		bool bPress = false, bHeld = false;
		return Input.Pressed(EKeys::Enter) || (HudMouse(Player, Point, bPress, bHeld) && bPress && PauseMenu.LineAt(HudCanvas(), Point) != INDEX_NONE);
	};
	if (PauseMenu.Page == EGlpMenuPage::Readings)
	{
		// The buttons are there to be pressed and looked at: the set's own "back" and "yes" do not lead away from here.
		if (Taken() || Input.Pressed(EKeys::Escape) || Input.Pressed(EKeys::SpaceBar))
		{
			TurnPage(EGlpMenuPage::Controls, EGlpMenuLine::Readings);
			return;
		}
		FillMenu();
		return;
	}
	if (PauseMenu.Page == EGlpMenuPage::Assign && Input.Assignment.IsOn())
	{
		// The walk through a real set (0.100) has the keyboard: the set itself is what is being asked about.
		const bool bAnswered = Input.Assignment.Update(Input.Devices.All(), FApp::GetDeltaTime());
		const bool bTaken = Taken(), bDone = Input.Assignment.IsDone();
		const bool bLeave = Input.Pressed(EKeys::Escape) || (bTaken && !bDone);
		const bool bKeep = bDone && (bTaken || Input.Pressed(EKeys::SpaceBar));
		if (bAnswered && Audio)
		{
			Audio->Chime();
		}
		if (bKeep && Input.Assignment.Finish(Input.Rig))
		{
			SaveSettings();
		}
		if (bLeave || bKeep)
		{
			Input.Assignment.Drop();
			Input.Reset();
			TurnPage(EGlpMenuPage::Controls, bKeep ? EGlpMenuLine::Ratio : EGlpMenuLine::Assign);
			return;
		}
		if (Input.Pressed(EKeys::SpaceBar))
		{
			Input.Assignment.Skip();
		}
		else if (Input.Pressed(EKeys::BackSpace))
		{
			Input.Assignment.StepBack();
		}
		FillMenu();
		return;
	}
	FillMenu();
	const int32 Count = PauseMenu.Lines.Num();
	if (PauseMenu.Learning != EGlpShift::Count)
	{
		// The next button pressed gets the work; what gives a menu's way out leaves it as it was.
		const FKey Key = Input.PressedFree();
		if (Key.IsValid() || Input.Pressed(EGlpNav::Back) || Input.Pressed(EGlpNav::Take) || Input.Pressed(EKeys::SpaceBar))
		{
			if (Input.Wheel.Assign(PauseMenu.Learning, Key))
			{
				SaveSettings();
				if (Audio)
				{
					Audio->Chime();
				}
			}
			PauseMenu.Learning = EGlpShift::Count;
		}
		FillMenu();
		return;
	}
	// Back to the game: Esc, Space, the pad's B or its Back; from a page to the menu it was opened from.
	if (Input.Pressed(EGlpNav::Back) || Input.Pressed(EKeys::SpaceBar))
	{
		if (PauseMenu.Page == EGlpMenuPage::Picture || PauseMenu.Page == EGlpMenuPage::Controls)
		{
			TurnPage(EGlpMenuPage::Main, PauseMenu.Page == EGlpMenuPage::Picture ? EGlpMenuLine::Picture : EGlpMenuLine::Controls);
			return;
		}
		CloseMenu();
		return;
	}
	if (Input.Pressed(EGlpNav::Up))
	{
		PauseMenu.Cursor = (PauseMenu.Cursor + Count - 1) % Count;
	}
	if (Input.Pressed(EGlpNav::Down))
	{
		PauseMenu.Cursor = (PauseMenu.Cursor + 1) % Count;
	}
	// The mouse: the line under it once it has moved (a mouse lying still does not take the keys' line), a click takes it.
	bool bClicked = false;
	FVector2f Point = FVector2f::ZeroVector;
	if (bool bPress = false, bHeld = false; HudMouse(Player, Point, bPress, bHeld))
	{
		const int32 Line = PauseMenu.LineAt(HudCanvas(), Point);
		const bool bMoved = MenuMouse.X >= 0.f && !Point.Equals(MenuMouse, 0.5f);
		MenuMouse = Point;
		if (Line != INDEX_NONE && (bMoved || bPress))
		{
			PauseMenu.Cursor = Line;
			bClicked = bPress;
		}
	}
	const EGlpMenuLine Kind = PauseMenu.Lines[PauseMenu.Cursor].Kind;
	if (bClicked || Input.Pressed(EGlpNav::Take))
	{
		TakeMenuLine(Kind, 0);
	}
	else if (Input.Pressed(EGlpNav::Left))
	{
		TakeMenuLine(Kind, -1);
	}
	else if (Input.Pressed(EGlpNav::Right))
	{
		TakeMenuLine(Kind, 1);
	}
	if (PauseMenu.bOpen)
	{
		// The lines as they read after the choice.
		FillMenu();
	}
}

// ---- the showroom and the paints (0.79) --------------------------------------------------------------------

FVector2f AGlpGame::HudCanvas() const
{
	// The HUD's canvas: 1600 x 900 scaled to the window, wider or taller where the window is (GlpHud).
	FVector2D Viewport(0.0, 0.0);
	if (GEngine && GEngine->GameViewport)
	{
		GEngine->GameViewport->GetViewportSize(Viewport);
	}
	if (Viewport.X <= 0.0 || Viewport.Y <= 0.0)
	{
		return FVector2f(1600.f, 900.f);
	}
	const float Scale = static_cast<float>(FMath::Min(Viewport.X / 1600.0, Viewport.Y / 900.0));
	return FVector2f(static_cast<float>(Viewport.X) / Scale, static_cast<float>(Viewport.Y) / Scale);
}

bool AGlpGame::HudMouse(const APlayerController* Player, FVector2f& Point, bool& bPress, bool& bDown) const
{
	// A scripted run's mouse (-GlpMouse) stands in for the real one, which a hidden window never has.
	if (Input.ScriptedMouse(Point, bPress))
	{
		bDown = Input.ScriptedMouseHeld();
		return true;
	}
	FVector2D Viewport(0.0, 0.0);
	if (GEngine && GEngine->GameViewport)
	{
		GEngine->GameViewport->GetViewportSize(Viewport);
	}
	float X = 0.f, Y = 0.f;
	if (Viewport.X <= 0.0 || Viewport.Y <= 0.0 || !Player || !Player->GetMousePosition(X, Y))
	{
		return false;
	}
	const float Scale = static_cast<float>(FMath::Min(Viewport.X / 1600.0, Viewport.Y / 900.0));
	Point = FVector2f(X / Scale, Y / Scale);
	bPress = Player->WasInputKeyJustPressed(EKeys::LeftMouseButton);
	bDown = Player->IsInputKeyDown(EKeys::LeftMouseButton);
	return true;
}

bool AGlpGame::Place(int32 Car, int32& OutNumber, int32& OutCount) const
{
	OutNumber = 0;
	OutCount = 0;
	for (int32 i = 0; i < Cars.Num(); i++)
	{
		if (Cars[i] && IsDrivable(i))
		{
			OutCount++;
			OutNumber += i <= Car ? 1 : 0;
		}
	}
	return Cars.IsValidIndex(Car) && Cars[Car] && IsDrivable(Car);
}

const FString& AGlpGame::TitleFacts() const
{
	static const FString None;
	return Facts[2].IsValidIndex(CarIndex) ? Facts[2][CarIndex] : None;
}

const FString& AGlpGame::ShownFacts(int32 Line) const
{
	static const FString None;
	return Line >= 0 && Line < 2 && Facts[Line].IsValidIndex(Room.Index) ? Facts[Line][Room.Index] : None;
}

FString AGlpGame::ShownPlace() const
{
	int32 Number = 0, Count = 0;
	return Place(Room.Index, Number, Count) ? FString::Printf(TEXT("CAR %d OF %d"), Number, Count) : FString(TEXT("NOT IN THE LINE-UP"));
}

void AGlpGame::SyncPaints()
{
	for (int32 i = 0; i < Cars.Num(); i++)
	{
		if (!Cars[i])
		{
			continue;
		}
		// The showroom's choice while it is open, seen on the car as it is chosen; otherwise the settings', and for the
		// car driven a run's own (-GlpPaint).
		FGlpPaintChoice Wanted = Room.bOpen ? Room.ChoiceOf(i) : Paints.Of(i);
		if (!Room.bOpen && i == CarIndex && RunPaint.IsSet())
		{
			Wanted = RunPaint.GetValue();
		}
		if (Wanted != Worn[i])
		{
			const TOptional<FGlpPaint> Paint = Wanted.Paint();
			Cars[i]->Repaint(Paint.IsSet() ? &Paint.GetValue() : nullptr);
			Worn[i] = Wanted;
		}
	}
}

void AGlpGame::StepPaint(int32 Step)
{
	// The car's own colour, the presets, and the colour it was last mixed in when it has one (the Godot version's
	// PaintBook.Options): mixing is the showroom's, the menu steps through what there is.
	TArray<FGlpPaintChoice> Options;
	for (int32 i = 0; i < GlpPaint::PresetCount(); i++)
	{
		Options.Add(FGlpPaintChoice::OfPreset(i));
	}
	if (const TOptional<FGlpPaintChoice> Mixed = Paints.LastMixed(CarIndex); Mixed.IsSet())
	{
		Options.Add(Mixed.GetValue());
	}
	const int32 At = FMath::Max(Options.IndexOfByKey(Paints.Of(CarIndex)), 0);
	Paints.Set(CarIndex, Options[(At + Step + Options.Num()) % Options.Num()]);
	// A paint chosen here is the player's word over a run's (-GlpPaint).
	RunPaint.Reset();
	SaveSettings();
	SyncPaints();
	if (bInsideShown)
	{
		// From the seat the outside mirrors show the car's own side, in the new paint from here on.
		ShowSideMirrors(true);
	}
}

void AGlpGame::PutOnShow(int32 Car)
{
	Room.Show(Car);
	// The car's own colour, for the ORIGINAL swatch and the colour its picker starts from (a mid grey for a car whose
	// paint the level does not know).
	FLinearColor Own(0.5f, 0.5f, 0.5f);
	Cars[Car]->OwnColour(Own);
	Room.OwnSrgb = Own;
}

void AGlpGame::OpenShowroom(bool bFromMenu, int32 Step)
{
	if (Room.bOpen || !bStartKnown || !PlayerCar())
	{
		return;
	}
	if (Storm)
	{
		Storm->Rest();   // as in OpenMenu
	}
	// The first view is the front three-quarter from the driver's side; -GlpTurn holds the camera where a picture wants it.
	Room.Open(CarIndex, &Paints, bFromMenu, HeldTurn.Get(FGlpShowroom::StartBearing), HeldTurn.IsSet());
	PutOnShow(CarIndex);
	if (Step != 0)
	{
		StepShowroom(Step);
	}
	RoomCar = INDEX_NONE;
	Input.Reset();
	if (APlayerController* Player = GetWorld()->GetFirstPlayerController(); Player && !bFromMenu)
	{
		// The mouse turns the car and takes the swatches: its pointer shows, as under the menu (which has shown it already).
		FInputModeGameAndUI Mode;
		Mode.SetHideCursorDuringCapture(false);
		Mode.SetLockMouseToViewportBehavior(EMouseLockMode::DoNotLock);
		Player->SetInputMode(Mode);
		Player->SetShowMouseCursor(true);
	}
}

void AGlpGame::StepShowroom(int32 Direction)
{
	// The next car to drive, or the one before, round the line-up; a car out of it (-GlpShowroom=) steps into it.
	const int32 Count = Cars.Num();
	for (int32 i = 1; i <= Count; i++)
	{
		const int32 Candidate = ((Room.Index + (Direction < 0 ? -i : i)) % Count + Count) % Count;
		if (Cars[Candidate] && IsDrivable(Candidate))
		{
			PutOnShow(Candidate);
			return;
		}
	}
}

void AGlpGame::CloseShowroom(bool bTake)
{
	if (!Room.bOpen)
	{
		return;
	}
	const int32 Shown = Room.Index;
	// For a run's log: what the showroom was left with (a check reads the turn a scripted drag made here).
	UE_LOG(LogGlpGame, Log, TEXT("showroom %s: car %d, paint %s, the camera %.1f degrees round, zoom %.2f"), bTake ? TEXT("taken") : TEXT("left"),
		Shown, *Room.Choice().Format(), FMath::RadiansToDegrees(Room.Yaw), Room.Zoom);
	if (bTake)
	{
		// A colour still being mixed is the car's: Enter in the picker and Enter here both mean "this one". Every paint
		// chosen here is kept, a car's the player only looked at too (the Godot showroom's rule, which its note states).
		Room.ClosePicker(true);
		for (const TPair<int32, FGlpPaintChoice>& Edit : Room.Edits)
		{
			if (Edit.Value != Paints.Of(Edit.Key))
			{
				Paints.Set(Edit.Key, Edit.Value);
			}
		}
		// A colour mixed here and then left for a preset stays the car's mixed colour: its swatch has it next time.
		for (const TPair<int32, FGlpPaintChoice>& Mixed : Room.MixedHere)
		{
			Paints.Remember(Mixed.Key, Mixed.Value);
		}
	}
	Room.Close();
	RoomCar = INDEX_NONE;
	LightShowroom(false);
	FillShowroom(false);
	// A car out of the line-up can be looked at (-GlpShowroom=) but not driven: taking it keeps the car driven.
	const bool bAnother = bTake && Shown != CarIndex && Cars.IsValidIndex(Shown) && Cars[Shown] && IsDrivable(Shown);
	if (bAnother)
	{
		CarIndex = Shown;
	}
	if (bTake)
	{
		// The paint taken is the player's word over a run's (-GlpPaint).
		RunPaint.Reset();
		SaveSettings();
	}
	SyncPaints();
	// The cars and the traffic as the session has them again.
	for (int32 i = 0; i < Cars.Num(); i++)
	{
		if (Cars[i])
		{
			Cars[i]->SetVisible(i == CarIndex);
		}
	}
	for (const TUniquePtr<FGlpCarView>& Drone : TrafficCars)
	{
		Drone->SetVisible(true);
	}
	Input.Reset();
	if (bAnother)
	{
		// Another car is another credit: its title screen, the menu closed (as the Godot version's showroom).
		if (PauseMenu.bOpen)
		{
			CloseMenu();
		}
		NewSession();
	}
	if (APlayerController* Player = GetWorld()->GetFirstPlayerController(); Player && !PauseMenu.bOpen)
	{
		Player->SetInputMode(FInputModeGameOnly());
		Player->SetShowMouseCursor(false);
	}
	if (Session)
	{
		// The picture behind: the car where the session has it, the camera the view's own.
		Library->GetState(Session, &Current);
		MessageText = Library->Message(Session);
		Rig.Reset();
		SyncViews(0.f);
	}
	// Under the menu (the same car taken there) the sound is held: no chime to wait for the drive.
	if (bTake && Audio && !PauseMenu.bOpen)
	{
		Audio->Chime();
	}
}

void AGlpGame::RunShowroom(APlayerController* Player, float DeltaSeconds)
{
	const FVector2f Canvas = HudCanvas();
	const bool bLeft = Input.Pressed(EGlpNav::Left);
	const bool bRight = Input.Pressed(EGlpNav::Right);
	const bool bUp = Input.Pressed(EGlpNav::Up);
	const bool bDown = Input.Pressed(EGlpNav::Down);
	const bool bEscape = Input.Pressed(EGlpNav::Back);
	const bool bEnter = Input.Pressed(EGlpNav::Take);
	const bool bSpace = Input.Pressed(EKeys::SpaceBar);
	const bool bMix = Input.Pressed(EKeys::C) || Input.Pressed(EKeys::Gamepad_FaceButton_Top);
	bool bChime = false;
	bool bTake = false;
	bool bLeave = false;

	if (Room.Picker.IsSet())
	{
		// The colour picker's keys (the Godot version's HandlePicker): Esc, Back or B put the paint back as it was;
		// Enter, Space, A, C or Y keep the colour; up and down choose the row, left and right change it (a tap a step,
		// held faster and faster). Taking the car or leaving the showroom waits for the picker to close.
		if (bEscape)
		{
			Room.ClosePicker(false);
		}
		else if (bEnter || bSpace || bMix)
		{
			Room.ClosePicker(true);
			bChime = true;
		}
		else
		{
			if (bUp || bDown)
			{
				Room.Picker->MoveFocus(bUp ? -1 : 1);
			}
			const int32 Held = (Input.Down(EGlpNav::Right) ? 1 : 0) - (Input.Down(EGlpNav::Left) ? 1 : 0);
			if (Room.Picker->Nudge(Held, (bRight ? 1 : 0) - (bLeft ? 1 : 0), DeltaSeconds))
			{
				Room.ApplyPicker();
			}
		}
	}
	else if (bMix)
	{
		Room.OpenPicker();
		bChime = true;
	}
	else if (bEscape || (bSpace && Room.bFromMenu))
	{
		// Space goes back over the menu, whose foot says so, and takes over the title screen, where it starts the game.
		bLeave = true;
	}
	else if (bEnter || bSpace)
	{
		bTake = true;
	}
	else if (bLeft || bRight)
	{
		StepShowroom(bLeft ? -1 : 1);
		bChime = true;
	}
	else if (bUp || bDown)
	{
		Room.CyclePaint(bUp ? -1 : 1);
		bChime = true;
	}

	// The mouse (the Godot version's HandleShowroomMouse): a press takes a chevron, a swatch or a button, or what the
	// picker has under it; a press on the stage starts a drag that turns the view; the wheel brings the car closer.
	FVector2f Point = FVector2f::ZeroVector;
	bool bPress = false, bHeld = false;
	const bool bMouse = HudMouse(Player, Point, bPress, bHeld);
	int32 Wheel = Input.ScriptedWheel();
	if (Player)
	{
		Wheel += (Player->WasInputKeyJustPressed(EKeys::MouseScrollUp) ? 1 : 0) - (Player->WasInputKeyJustPressed(EKeys::MouseScrollDown) ? 1 : 0);
	}
	if (Wheel != 0)
	{
		Room.ZoomBy(Wheel);
	}
	// The button. A pointer dragged out of the window to the left or over the top has no place the engine will give (a
	// captured mouse reports on with coordinates under zero, which GetMousePosition refuses): the button is asked for
	// itself then, so the drag is held there and goes on from where the pointer comes back, not dropped at the edge.
	const bool bButton = bMouse ? bHeld : Player && Player->IsInputKeyDown(EKeys::LeftMouseButton);
	if (!bMouse)
	{
		// Nowhere this frame: nothing turns, and the turn takes up from where the pointer is found again.
		Room.Mouse = FVector2f(-1.f, -1.f);
	}
	if (bMouse && !bTake && !bLeave)
	{
		bool bPickerTook = false;
		if (Room.Picker.IsSet())
		{
			FGlpColourPicker& Picker = Room.Picker.GetValue();
			if (bPress)
			{
				EGlpFinish Finish = Picker.Finish;
				const FGlpColourPicker::EHit Hit = FGlpColourPicker::HitTest(Canvas, Point, Finish);
				bPickerTook = Hit != FGlpColourPicker::EHit::Nothing;
				switch (Hit)
				{
				case FGlpColourPicker::EHit::Square:
				case FGlpColourPicker::EHit::HueBar:
					Picker.Dragging = Hit;
					Picker.Pick(Canvas, Hit, Point);
					Room.ApplyPicker();
					break;
				case FGlpColourPicker::EHit::Finish:
					Picker.SetFinish(Finish);
					Room.ApplyPicker();
					break;
				case FGlpColourPicker::EHit::Done:
					Room.ClosePicker(true);
					bChime = true;
					break;
				case FGlpColourPicker::EHit::Cancel:
					Room.ClosePicker(false);
					break;
				default:
					// The panel takes a press on it; one outside it is the showroom's (below).
					break;
				}
			}
			else if (Picker.Dragging != FGlpColourPicker::EHit::Nothing)
			{
				// Held, or let go on this frame: the value is where the button came up, the drag's last step with it.
				Picker.Pick(Canvas, Picker.Dragging, Point);
				Room.ApplyPicker();
			}
		}
		if (bPress && !bPickerTook)
		{
			int32 Slot = 0;
			switch (FGlpShowroom::HitTest(Canvas, Point, Slot))
			{
			case FGlpShowroom::EHit::Left:
				StepShowroom(-1);
				bChime = true;
				break;
			case FGlpShowroom::EHit::Right:
				StepShowroom(1);
				bChime = true;
				break;
			case FGlpShowroom::EHit::Take:
				// TAKE IT and BACK wait for the picker to close: they are drawn dimmed while it is open.
				bTake = !Room.Picker.IsSet();
				break;
			case FGlpShowroom::EHit::Back:
				bLeave = !Room.Picker.IsSet();
				break;
			case FGlpShowroom::EHit::Swatch:
				if (Slot == FGlpShowroom::CustomSlot())
				{
					// The mixed colour's swatch opens the picker on it.
					Room.OpenPicker();
					bChime = true;
				}
				else if (Slot != Room.PaintSlot())
				{
					Room.ChooseSlot(Slot);
					bChime = true;
				}
				break;
			default:
				// The stage between the bar and the panel: the car is taken hold of.
				Room.bDragging = Point.Y > 64.f && Point.Y < FGlpShowroom::Panel(Canvas).Y;
				break;
			}
		}
		else if (Room.bDragging && Room.Mouse.X >= 0.f)
		{
			// Held, or let go on this frame: the way to where the button came up counts (a drag was a frame short).
			Room.Drag(Point.X - Room.Mouse.X);
		}
		Room.Mouse = Point;
	}
	if (!bButton)
	{
		Room.bDragging = false;
		if (Room.Picker.IsSet())
		{
			Room.Picker->Dragging = FGlpColourPicker::EHit::Nothing;
		}
	}

	if (bTake || bLeave)
	{
		CloseShowroom(bTake);
		return;
	}
	// No chime under the menu, which holds the sound: it would wait there and sound when the drive went on.
	if (bChime && Audio && !PauseMenu.bOpen)
	{
		Audio->Chime();
	}
	SyncShowroom(DeltaSeconds);
	// Over the title screen the sound goes on (the menu holds it; under the menu it is held already): the day's air,
	// and the chime of a step. The state is the title's last, without its events: they have sounded.
	if (!PauseMenu.bOpen)
	{
		glp_state Still = Current;
		Still.events = 0;
		SyncSound(Still, false, DeltaSeconds);
	}
}

void AGlpGame::LightShowroom(bool bOn, const FVector& Foot, const FVector& Nose, const FVector& Right, double MiddleCm)
{
	// The key light ahead of the nose on the driver's side and the fill behind on the other side, each 45 degrees off
	// the car's length, so that the nose and one flank face the key and the tail and the other flank the fill: 4.6 m
	// out along and across and 3.6 m up, about 7 m from the car's middle and 24 degrees over it, where a photographer's
	// two lamps on stands would be, and out of the picture from every place on the camera's circle. The night's
	// exposure (EV100 0, GlpLook) draws a white card in 3 lux as white: the key's 410 cd are 8.2 lux square on and 5.2
	// on a flank, most of a stop over that, the lit side of a night picture; the fill's 290 cd two thirds of it, so the
	// car is easy to see from all round and still has a lit and a darker side. A daylight lamp's white, a little warm.
	struct FStand
	{
		double Along;    // m ahead of the car's middle
		double Across;   // m to its right
		double Up;       // m over the road
		float Candela;
	};
	static const FStand Stands[2] = { { 4.6, -4.6, 3.6, 410.f }, { -4.6, 4.6, 3.6, 290.f } };
	static const FLinearColor White = FLinearColor::FromSRGBColor(FColor(255, 244, 229));
	for (int32 i = 0; i < 2; i++)
	{
		USpotLightComponent* Light = RoomLights[i].Get();
		if (!Light)
		{
			if (!bOn)
			{
				continue;
			}
			// No light on the rain's streaks or in the night rain's fog: a cone of lit air between the lamp and the car
			// would hide the paint the lamp is there to show. Their shadows stand the car on the road.
			Light = GlpLamps::Spot(this, GetRootComponent(), FTransform::Identity, Stands[i].Candela, White, 22.f, 38.f, 2500.f, true, nullptr, false);
			if (!Light)
			{
				continue;
			}
			Light->SetUsingAbsoluteLocation(true);
			Light->SetUsingAbsoluteRotation(true);
			Light->SetVolumetricScatteringIntensity(0.f);
			// A lamp behind a diffuser, 90 cm across: its highlight on the paint is a soft patch, not a point.
			Light->SetSourceRadius(45.f);
			RoomLights[i] = Light;
		}
		if (bOn)
		{
			const FVector At = Foot + Nose * (Stands[i].Along * 100.0) + Right * (Stands[i].Across * 100.0) + FVector::UpVector * (Stands[i].Up * 100.0);
			const FVector Target = Foot + FVector::UpVector * MiddleCm;
			Light->SetWorldLocationAndRotation(At, FRotationMatrix::MakeFromX(Target - At).ToQuat());
		}
		if (Light->IsVisible() != bOn)
		{
			Light->SetVisibility(bOn);
		}
	}
}

void AGlpGame::FillShowroom(bool bOn, const FVector& Foot, double MiddleCm)
{
	USpotLightComponent* Light = RoomFill.Get();
	if (!Light)
	{
		if (!bOn)
		{
			return;
		}
		// A quarter of the sun on the flank it does not reach, as wide as a sheet held up beside the car. No shadow and no patch of its own in the paint; the road and Lumen's
		// bounce know nothing of it.
		Light = GlpLamps::Spot(this, GetRootComponent(), FTransform::Identity, 1.f, FLinearColor::FromSRGBColor(FColor(255, 250, 242)), 30.f, 45.f, 3000.f, false, nullptr, false);
		if (!Light)
		{
			return;
		}
		Light->SetUsingAbsoluteLocation(true);
		Light->SetUsingAbsoluteRotation(true);
		Light->SetVolumetricScatteringIntensity(0.f);
		Light->SetIndirectLightingIntensity(0.f);
		Light->SetSourceRadius(150.f);
		Light->SetSpecularScale(0.12f);
		Light->SetLightingChannels(false, true, false);
		RoomFill = Light;
	}
	if (bOn)
	{
		const FVector Away = -FVector(LightTowards.X, LightTowards.Y, 0.0).GetSafeNormal();
		const FVector At = Foot + Away * 700.0 + FVector::UpVector * 260.0;
		Light->SetWorldLocationAndRotation(At, FRotationMatrix::MakeFromX(Foot + FVector::UpVector * MiddleCm - At).ToQuat());
		// The low suns' hours are exposed for a tenth of the day's light.
		Light->SetIntensity(1.05e6f * FMath::Pow(2.f, LookEv - 14.f));
	}
	if (Light->IsVisible() != bOn)
	{
		Light->SetVisibility(bOn);
	}
}

FGlpCarView* AGlpGame::StandOnShow(int32 Index, FGlpStand& Stand)
{
	FGlpCarView* Car = Cars.IsValidIndex(Index) ? Cars[Index].Get() : nullptr;
	if (!Car || !Car->Root() || !Specs.IsValidIndex(Index))
	{
		return nullptr;
	}
	ShowInside(false);
	SyncWindscreen(0.f);
	if (bFireExposed)
	{
		// The camera stopped down before a crash's fire (SyncCrash), which neither the stage nor the showroom comes past: at night their picture stayed black.
		Camera->PostProcessSettings.bOverride_AutoExposureMinBrightness = Camera->PostProcessSettings.bOverride_AutoExposureMaxBrightness = false;
		bFireExposed = false;
	}
	if (Crash)
	{
		Crash->Body().Rest();
	}
	if (RoomCar != Index)
	{
		// Only the car on show is drawn, with the traffic and the ghost out of the picture: a drone the menu holds at the
		// start line would stand in it. The car stands where a credit starts, on its own springs.
		for (int32 i = 0; i < Cars.Num(); i++)
		{
			if (Cars[i])
			{
				Cars[i]->SetVisible(i == Index);
			}
		}
		for (const TUniquePtr<FGlpCarView>& Drone : TrafficCars)
		{
			Drone->SetVisible(false);
		}
		if (Ghost)
		{
			Ghost->SetVisible(false);
		}
		// Some way on from where a credit starts, whose gantry stood out of the car's roof (0.91): here the first of the title's places has the range's highest peak behind the car.
		// The nose follows the road under the wheels.
		static const float Onward = [] { float Metres = 52.f; FParse::Value(FCommandLine::Get(), TEXT("GlpSpot="), Metres); return Metres; }();   // the switch: to try another place on the road
		constexpr float Reach = 1.3f;
		const FQuat4f Start(StartOrientation[0], StartOrientation[1], StartOrientation[2], StartOrientation[3]);
		const FVector3f Ahead = Start.RotateVector(FVector3f(0.f, 0.f, 1.f));   // the simulation's forward axis (GlpSpace::SimForward)
		auto Under = [this, &Ahead](float Along)
		{
			float Height = StartGround;
			const bool bKnown = Session && Library && Library->GroundHeight(Session, StartPosition[0] + Ahead.X * Along, StartPosition[2] + Ahead.Z * Along, &Height) == 0;
			return bKnown ? Height : StartGround;
		};
		const float Fore = Under(Onward + Reach), Aft = Under(Onward - Reach);
		// About the car's right, x, a positive turn takes z, ahead, down.
		const FQuat4f Nod(Start.RotateVector(FVector3f(1.f, 0.f, 0.f)), FMath::Asin(FMath::Clamp(Ahead.Y, -1.f, 1.f)) - FMath::Atan2(Fore - Aft, 2.f * Reach));
		const FQuat4f Stands = Nod * Start;
		const float Position[3] = { StartPosition[0] + Ahead.X * Onward, 0.5f * (Fore + Aft) + Specs[Index].cg_height, StartPosition[2] + Ahead.Z * Onward };
		const float Orientation[4] = { Stands.X, Stands.Y, Stands.Z, Stands.W };
		Car->Ride(0.f, 0.f, 0.f, 1.f);   // at rest at once: it would keep the lean of the moment in which the drive was left, wheels and all
		Car->SetPose(Position, Orientation);
		Car->SetWheelsAtRest(Specs[Index]);
		Car->SetBraking(0.f);
		RoomCar = Index;
		// Into the fill's own channel beside the world's (FillShowroom).
		TArray<AActor*> Parts = { Car->Root() };
		Car->Root()->GetAttachedActors(Parts, false, true);
		for (const AActor* Part : Parts)
		{
			TInlineComponentArray<UStaticMeshComponent*> Meshes(Part);
			for (UStaticMeshComponent* Mesh : Meshes)
			{
				Mesh->SetLightingChannels(true, true, false);
			}
		}
	}
	// The car's lamps as the hour and the weather light them, but out at night, when the showroom's floodlights light
	// the car (see RoomLights).
	const bool bFloodlit = Moment.bLamps && Moment.Of(EGlpHour::Night) > 0.5f;
	FGlpLampState Lamps = LampState(Index, true);
	if (bFloodlit)
	{
		Lamps.bBeams = false;
		Lamps.bCards = false;
	}
	Car->SetLamps(Lamps, LampAssets);
	SyncPaints();

	// The car's measures, from its body's box over the ground under its wheels. The nose is the root's -Y, the right its +X.
	const FBox& Box = Car->BodyBox();
	Stand.Length = static_cast<float>(Box.GetSize().Y) / 100.f;
	Stand.Width = static_cast<float>(Box.GetSize().X) / 100.f;
	Stand.Height = (static_cast<float>(Box.Max.Z) - Car->GroundZ()) / 100.f;
	const FTransform& Body = Car->Root()->GetActorTransform();
	Stand.Foot = Body.TransformPosition(FVector(Box.GetCenter().X, Box.GetCenter().Y, Car->GroundZ()));
	Stand.Nose = (-Body.GetUnitAxis(EAxis::Y)).GetSafeNormal2D();
	Stand.Right = Body.GetUnitAxis(EAxis::X).GetSafeNormal2D();
	LightShowroom(bFloodlit, Stand.Foot, Stand.Nose, Stand.Right, Stand.Height * 50.0);
	FillShowroom(!bFloodlit && Current.weather == GLP_WEATHER_DRY, Stand.Foot, Stand.Height * 50.0);
	return Car;
}

void AGlpGame::Focus(double Distance)
{
	FPostProcessSettings& Lens = Camera->PostProcessSettings;
	const bool bOn = Distance > 0.0;
	Lens.bOverride_DepthOfFieldFocalDistance = Lens.bOverride_DepthOfFieldFstop = Lens.bOverride_DepthOfFieldSensorWidth = bOn;
	Lens.DepthOfFieldFocalDistance = static_cast<float>(FMath::Max(Distance, 0.0));
	Lens.DepthOfFieldFstop = 2.f;
	Lens.DepthOfFieldSensorWidth = 36.f;
}

void AGlpGame::LeaveStage()
{
	bStaged = false;
	StagePlace = INDEX_NONE;
	StageDark = 0.f;
	RoomCar = INDEX_NONE;
	Focus(0.0);
	LightShowroom(false);
	FillShowroom(false);
	for (int32 i = 0; i < Cars.Num(); i++)
	{
		if (Cars[i])
		{
			Cars[i]->SetVisible(i == CarIndex);
		}
	}
	for (const TUniquePtr<FGlpCarView>& Drone : TrafficCars)
	{
		Drone->SetVisible(true);
	}
	Rig.Reset();
	if (const APlayerController* Player = GetWorld()->GetFirstPlayerController(); Player && Player->PlayerCameraManager)
	{
		Player->PlayerCameraManager->SetGameCameraCutThisFrame();
	}
}

void AGlpGame::SyncStage(float DeltaSeconds)
{
	FGlpStand Stand;
	const FGlpCarView* Car = StandOnShow(CarIndex, Stand);
	if (!Car)
	{
		return;
	}
	// A photographer's places round the car, one after the other, each a slow walk of a dozen degrees through a long lens: From and To in degrees from the nose towards the side in the sun.
	struct FPlace { float From, To, Height, Lens, Seconds; };   // the eye's height as a share of the car's, the lens upright in degrees
	static constexpr FPlace Places[] = { { 152.f, 138.f, 1.02f, 27.f, 17.f }, { 27.f, 13.f, 0.70f, 25.f, 17.f }, { 104.f, 86.f, 0.62f, 24.f, 15.f }, { 174.f, 162.f, 0.78f, 25.f, 15.f }, { 15.f, 28.f, 1.15f, 24.f, 15.f } };
	constexpr float Dip = 0.45f;   // seconds in which the picture goes dark before a cut and comes back after it
	static const float Rush = [] { float Times = 1.f; FParse::Value(FCommandLine::Get(), TEXT("GlpRush="), Times); return Times; }();   // to photograph all the places in one short run
	StageClock += DeltaSeconds * Rush;
	if (StagePlace == INDEX_NONE || StageClock >= Places[StagePlace].Seconds)
	{
		StagePlace = (StagePlace + 1) % UE_ARRAY_COUNT(Places);
		StageClock = 0.f;
		if (const APlayerController* Player = GetWorld()->GetFirstPlayerController(); Player && Player->PlayerCameraManager)
		{
			Player->PlayerCameraManager->SetGameCameraCutThisFrame();
		}
	}
	const FPlace& Place = Places[StagePlace];
	StageDark = 1.f - FMath::SmoothStep(0.f, Dip, FMath::Min(StageClock, Place.Seconds - StageClock));
	bStaged = true;

	const float Side = FVector::DotProduct(Stand.Right, FVector(LightTowards.X, LightTowards.Y, 0.0)) >= 0.0 ? 1.f : -1.f;
	float Sin = 0.f, Cos = 1.f;
	FMath::SinCos(&Sin, &Cos, FMath::DegreesToRadians(FMath::Lerp(Place.From, Place.To, StageClock / Place.Seconds)));
	const FVector Away = Stand.Nose * Cos + Stand.Right * (Sin * Side);
	// As far away as the car's outline from there needs to fill its part of the picture.
	const FVector2f Canvas = HudCanvas();
	const FGlpTitle Title(Canvas);
	const float TanUp = FMath::Tan(FMath::DegreesToRadians(Place.Lens * 0.5f)) * GlpSpace::NarrowLens(Canvas.X, Canvas.Y);
	const float TanAcross = TanUp * Canvas.X / Canvas.Y;
	const float Outline = 0.5f * (Stand.Length * FMath::Abs(Sin) + Stand.Width * FMath::Abs(Cos));
	// In a flat window (21:9) and in a square one it is the car's height that has to fit: the wheels were cut off.
	const float Upright = 0.5f * Stand.Height * 1.25f / ((1.f - FMath::Abs(Title.Middle().Y)) * 0.88f * TanUp);
	const float Distance = FMath::Max(Outline / (Title.Reach() * TanAcross), Upright) + 0.5f * (Stand.Length * FMath::Abs(Cos) + Stand.Width * FMath::Abs(Sin));
	const FVector Middle = Stand.Foot + FVector::UpVector * (Stand.Height * 50.0);
	FVector Eye = Stand.Foot + Away * (Distance * 100.0) + FVector::UpVector * (Stand.Height * Place.Height * 100.0);
	if (Rig.Ground)
	{
		// The verge may rise beside the road, and its grass with it.
		if (const TOptional<double> Under = Rig.Ground(Eye); Under.IsSet())
		{
			Eye.Z = FMath::Max(Eye.Z, Under.GetValue() + 75.0);
		}
	}
	// Aimed past the car, so that it stands beside the type.
	const FVector2f At = Title.Middle();
	const FQuat Look = FRotationMatrix::MakeFromXZ(Middle - Eye, FVector::UpVector).ToQuat()
		* FRotator(-FMath::RadiansToDegrees(FMath::Atan(At.Y * TanUp)), -FMath::RadiansToDegrees(FMath::Atan(At.X * TanAcross)), 0.f).Quaternion();
	Camera->SetWorldLocationAndRotation(Eye, Look);
	Camera->SetFieldOfView(LensOpened(GlpSpace::Opened(GlpSpace::HorizontalFov(Place.Lens), GlpSpace::NarrowLens(Canvas.X, Canvas.Y))));
	Focus(FVector::Dist(Eye, Middle));
	SyncRetroreflection(Car);
	LayPlants(Car, DeltaSeconds);
	FallRain(DeltaSeconds, Eye, Look);
}

void AGlpGame::SyncShowroom(float DeltaSeconds)
{
	FGlpStand Stand;
	const FGlpCarView* Car = StandOnShow(Room.Index, Stand);
	if (!Car)
	{
		return;
	}
	Focus(0.0);
	// The radius the car sweeps as the camera goes round it (half the diagonal of its plan, or five quarters of its height for a short, tall one) and its middle.
	const FVector2f Canvas = HudCanvas();
	const float Middle = Stand.Height * 0.5f;
	Room.Advance(DeltaSeconds, Canvas, FMath::Max(0.5f * FMath::Sqrt(FMath::Square(Stand.Length) + FMath::Square(Stand.Width)), Stand.Height * 1.25f), Middle);

	// The camera on a level circle round the car's middle, FGlpShowroom::CameraPitch over it and aimed a little under
	// it, so the car stands in the stage between the bar and the panel.
	const FVector Foot = Stand.Foot, Nose = Stand.Nose, Right = Stand.Right;
	float SinYaw = 0.f, CosYaw = 1.f, SinPitch = 0.f, CosPitch = 1.f;
	FMath::SinCos(&SinYaw, &CosYaw, Room.Yaw);
	FMath::SinCos(&SinPitch, &CosPitch, FMath::DegreesToRadians(FGlpShowroom::CameraPitch));
	const FVector Away = Nose * CosYaw + Right * SinYaw;
	const double Distance = Room.Distance * 100.0;
	// With the picker open the camera steps aside, to its right, and the car stands in the stage left of the panel.
	const FVector Aside = FVector::CrossProduct(FVector::UpVector, -Away) * (Room.Shift * 100.0);
	const FVector Aim = Foot + FVector::UpVector * (Middle * 100.0 - FGlpShowroom::Drop(Canvas) * Distance) + Aside;
	FVector Eye = Aim + (Away * CosPitch + FVector::UpVector * SinPitch) * Distance;
	if (Rig.Ground)
	{
		// The verge may rise beside the road: the camera stays over it, as the game's other cameras outside the car do.
		if (const TOptional<double> Under = Rig.Ground(Eye); Under.IsSet())
		{
			Eye.Z = FMath::Max(Eye.Z, Under.GetValue() + 45.0);
		}
	}
	const FQuat Look = FRotationMatrix::MakeFromXZ(Aim - Eye, FVector::UpVector).ToQuat();
	Camera->SetWorldLocationAndRotation(Eye, Look);
	Camera->SetFieldOfView(LensOpened(GlpSpace::Opened(GlpSpace::HorizontalFov(FGlpShowroom::CameraFov), GlpSpace::NarrowLens(Canvas.X, Canvas.Y))));

	SyncRetroreflection(Car);
	LayPlants(Car, DeltaSeconds);
	// The weather goes on round the car: the rain falls in the showroom's picture too.
	FallRain(DeltaSeconds, Eye, Look);
}

void AGlpGame::ShowHands()
{
	for (const TUniquePtr<FGlpCarView>& View : Cars)
	{
		if (View)
		{
			View->SetHands(bHands);
		}
	}
}

void AGlpGame::TakeMenuLine(EGlpMenuLine Line, int32 Direction)
{
	// Enter steps a choice on as right does; a line that is a button takes Enter only.
	const int32 Step = Direction < 0 ? -1 : 1;
	switch (Line)
	{
	case EGlpMenuLine::Continue:
		if (Direction == 0)
		{
			CloseMenu();
		}
		break;
	case EGlpMenuLine::NewGame:
		if (Direction == 0)
		{
			CloseMenu();
			NewSession();
		}
		break;
	case EGlpMenuLine::Car:
		// The showroom (0.79, as the Godot version's CAR line since 0.25) over the paused credit; left and right go
		// straight on to the next car there. Until 0.78 the line stepped the car and rebuilt the session at once.
		OpenShowroom(true, Direction);
		break;
	case EGlpMenuLine::Paint:
		StepPaint(Step);
		ViewShownFor = 0.f;   // from the seat, where CAMERA may have left the title's picture, no paint is seen
		bRefreshViews = true;
		break;
	case EGlpMenuLine::Camera:
		StepView(Step);
		bRefreshViews = true;
		break;
	case EGlpMenuLine::Graphics:
		OwnPicture();
		Graphics = static_cast<EGlpGraphics>((static_cast<int32>(Graphics) + GlpGraphics::Count + Step) % GlpGraphics::Count);
		GlpGraphics::Apply(Graphics);
		SaveSettings();
		break;
	case EGlpMenuLine::Resolution:
		OwnPicture();
		ResolutionShare = GlpGraphics::NextResolution(ResolutionShare, Step);
		ApplyUpscaling();
		SaveSettings();
		break;
	case EGlpMenuLine::Upscaling:
		StepUpscaling(Step);
		break;
	case EGlpMenuLine::RayReconstruction:
		OwnPicture();
		bRayReconstruction = !bRayReconstruction;
		ApplyUpscaling();
		SaveSettings();
		break;
	case EGlpMenuLine::FrameGeneration:
		FrameGen.Step(Step);
		SaveSettings();
		break;
	case EGlpMenuLine::Weather:
		WeatherChoice = (WeatherChoice + 5 + Step) % 5;
		SaveSettings();
		if (OnTitle())
		{
			NewSession();
			bRefreshViews = true;
		}
		break;
	case EGlpMenuLine::Light:
		if (Direction == 0)
		{
			// Enter: the next of the named hours, as L on the title screen.
			LightChoice = GlpLook::NextChoice(LightChoice);
			ClockChoice = -1.f;
		}
		else
		{
			// Left and right go round the clock, an hour at a time, with the named hours in their places (0.101).
			GlpDaylight::Step(LightChoice, ClockChoice, Step);
		}
		FixedLight = -1;
		FixedClock = -1.f;
		SaveSettings();
		if (OnTitle())
		{
			NewSession();
			bRefreshViews = true;
		}
		break;
	case EGlpMenuLine::Pace:
		PaceChoice = (PaceChoice + GlpDaylight::Paces().Num() + Step) % GlpDaylight::Paces().Num();
		FixedPace = -1.f;
		SaveSettings();
		if (OnTitle())
		{
			NewSession();
			bRefreshViews = true;
		}
		else
		{
			ChangePace();
		}
		break;
	case EGlpMenuLine::Traffic:
		TrafficChoice = (Density() + UE_ARRAY_COUNT(TrafficNames) + Step) % UE_ARRAY_COUNT(TrafficNames);
		FixedTraffic = -1;
		SaveSettings();
		if (OnTitle())
		{
			NewSession();
			bRefreshViews = true;
		}
		break;
	case EGlpMenuLine::Units:
		bKmh = !bKmh;
		SaveSettings();
		break;
	case EGlpMenuLine::FullScreen:
		ToggleFullScreen();
		break;
	case EGlpMenuLine::FrameRate:
		bFrameRate = !bFrameRate;
		SaveSettings();
		break;
	case EGlpMenuLine::Hands:
		bHands = !bHands;
		ShowHands();
		SaveSettings();
		break;
	case EGlpMenuLine::Lens:
		bDashcam = !bDashcam;
		SyncLens();
		SaveSettings();
		break;
	case EGlpMenuLine::Update:
		if (Direction == 0)
		{
			TakeUpdateLine();
		}
		break;
	case EGlpMenuLine::Quit:
		if (Direction == 0)
		{
			SaveSettings();
			FPlatformMisc::RequestExit(false);
		}
		break;
	case EGlpMenuLine::Controls:
	case EGlpMenuLine::Picture:
		if (Direction >= 0)
		{
			TurnPage(Line == EGlpMenuLine::Picture ? EGlpMenuPage::Picture : EGlpMenuPage::Controls);
		}
		break;
	case EGlpMenuLine::Back:
		if (Direction <= 0)
		{
			TurnPage(EGlpMenuPage::Main, PauseMenu.Page == EGlpMenuPage::Picture ? EGlpMenuLine::Picture : EGlpMenuLine::Controls);
		}
		break;
	case EGlpMenuLine::Controller:
		Input.Controller = static_cast<EGlpController>((static_cast<int32>(Input.Controller) + 3 + Step) % 3);
		Input.Reset();
		SaveSettings();
		break;
	case EGlpMenuLine::Gain:
		Input.Wheel.Gain = FMath::Clamp(Input.Wheel.Gain + Step * 10, FGlpWheelSetup::LeastGain, FGlpWheelSetup::MostGain);
		SaveSettings();
		break;
	case EGlpMenuLine::DeadZone:
		if (Input.Controller == EGlpController::WheelSet)
		{
			Input.Rig.Steering().DeadZone = FMath::Clamp(Input.Rig.Steering().DeadZone + Step, 0, FGlpDeviceWork::MostDeadZone);
		}
		else
		{
			Input.Wheel.DeadZone = FMath::Clamp(Input.Wheel.DeadZone + Step, 0, FGlpWheelSetup::MostDeadZone);
		}
		SaveSettings();
		break;
	case EGlpMenuLine::Centre:
		if (Direction == 0)
		{
			// Further off than a wheel lets go to is a wheel that is being held.
			Input.Wheel.Centre = FMath::Abs(Input.RawSteer()) <= 0.3f ? Input.RawSteer() : Input.Wheel.Centre;
			SaveSettings();
		}
		break;
	case EGlpMenuLine::ShiftUp:
	case EGlpMenuLine::ShiftDown:
	case EGlpMenuLine::Neutral:
	case EGlpMenuLine::Reverse:
		if (const EGlpShift Does = static_cast<EGlpShift>(static_cast<int32>(Line) - static_cast<int32>(EGlpMenuLine::ShiftUp)); Direction == 0)
		{
			PauseMenu.Learning = Does;
		}
		else
		{
			const TConstArrayView<FKey> Free = FGlpWheelSetup::Free();
			Input.Wheel.Assign(Does, Free[(Free.Find(Input.Wheel.Button(Does)) + Free.Num() + Step) % Free.Num()]);
			SaveSettings();
		}
		break;
	case EGlpMenuLine::Assign:
		if (Direction == 0)
		{
			TurnPage(EGlpMenuPage::Assign);
			Input.Assignment.Begin(Input.Rig);
		}
		break;
	case EGlpMenuLine::Readings:
		if (Direction >= 0)
		{
			TurnPage(EGlpMenuPage::Readings);
		}
		break;
	case EGlpMenuLine::Turn:
		Input.Rig.Steering().Turn = FMath::Clamp(Input.Rig.Steering().Turn + Step * 90, FGlpDeviceWork::LeastTurn, FGlpDeviceWork::MostTurn);
		SaveSettings();
		break;
	case EGlpMenuLine::Ratio:
		Input.Rig.Steering().Ratio = FMath::Clamp(Input.Rig.Steering().Ratio + Step, FGlpDeviceWork::LeastRatio, FGlpDeviceWork::MostRatio);
		SaveSettings();
		break;
	case EGlpMenuLine::Defaults:
		if (Direction == 0)
		{
			Input.Wheel = FGlpWheelSetup();
			SaveSettings();
		}
		break;
	}
}

FString AGlpGame::UpdateLine() const
{
	if (!Updater.Running())
	{
		return TEXT("CHECK FOR UPDATES");
	}
	const glp_update_state& U = Updater.State();
	const FString Version = Updater.Latest().IsEmpty() ? FString(TEXT("THE UPDATE")) : TEXT("v") + Updater.Latest();
	switch (U.phase)
	{
	case GLP_UPDATE_CHECKING:
		return TEXT("CHECKING FOR UPDATES...   (ENTER: STOP)");
	case GLP_UPDATE_UP_TO_DATE:
		return TEXT("CHECK FOR UPDATES AGAIN");
	case GLP_UPDATE_AVAILABLE:
		return U.package_size > 0 ? FString::Printf(TEXT("DOWNLOAD AND INSTALL %s   (%lld MB)"), *Version, static_cast<long long>(U.package_size >> 20))
			: FString::Printf(TEXT("DOWNLOAD AND INSTALL %s"), *Version);
	case GLP_UPDATE_DOWNLOADING:
		return U.bytes_total > 0 ? FString::Printf(TEXT("DOWNLOADING %s   %lld %%   (ENTER: STOP)"), *Version, static_cast<long long>(U.bytes_done * 100 / U.bytes_total))
			: FString::Printf(TEXT("DOWNLOADING %s...   (ENTER: STOP)"), *Version);
	case GLP_UPDATE_VERIFYING:
		return FString::Printf(TEXT("CHECKING THE DOWNLOAD OF %s..."), *Version);
	case GLP_UPDATE_READY:
		return FString::Printf(TEXT("INSTALL %s NOW"), *Version);
	case GLP_UPDATE_STARTING:
	case GLP_UPDATE_QUIT_NOW:
		return FString::Printf(TEXT("INSTALLING %s..."), *Version);
	case GLP_UPDATE_FAILED:
		switch (U.can_retry)
		{
		case GLP_UPDATE_RETRY_DOWNLOAD:
			return TEXT("TRY THE DOWNLOAD AGAIN");
		case GLP_UPDATE_RETRY_APPLY:
			return TEXT("TRY TO INSTALL AGAIN");
		case GLP_UPDATE_RETRY_CHECK:
			return TEXT("CHECK FOR UPDATES AGAIN");
		default:
			return U.has_page ? TEXT("OPEN THE DOWNLOAD PAGE") : TEXT("CHECK FOR UPDATES AGAIN");
		}
	default:
		return TEXT("CHECK FOR UPDATES");
	}
}

void AGlpGame::TakeUpdateLine()
{
	if (!Updater.Running())
	{
		return;
	}
	const glp_update_state& U = Updater.State();
	switch (U.phase)
	{
	case GLP_UPDATE_IDLE:
	case GLP_UPDATE_UP_TO_DATE:
		Updater.Check();
		break;
	case GLP_UPDATE_CHECKING:
	case GLP_UPDATE_DOWNLOADING:
	case GLP_UPDATE_VERIFYING:
		// The player backs out; what has come of a download stays on disk for a later try.
		Updater.Cancel();
		bInstallAsked = false;
		break;
	case GLP_UPDATE_AVAILABLE:
		// The one press the owner asked for: the download, its check and the hand-over to the installer follow.
		bInstallAsked = Updater.Download();
		break;
	case GLP_UPDATE_READY:
		Updater.Apply();
		break;
	case GLP_UPDATE_FAILED:
		if (U.can_retry == GLP_UPDATE_RETRY_DOWNLOAD)
		{
			bInstallAsked = Updater.Download();
		}
		else if (U.can_retry == GLP_UPDATE_RETRY_APPLY)
		{
			Updater.Apply();
		}
		else if (U.can_retry == GLP_UPDATE_RETRY_NONE && U.has_page)
		{
			// The updater can do no more by itself: the release's page, in the player's browser.
			FPlatformProcess::LaunchURL(*Updater.Page(), nullptr, nullptr);
		}
		else
		{
			Updater.Check();
		}
		break;
	default:
		break;
	}
}

void AGlpGame::RunUpdater()
{
	if (!Updater.Running())
	{
		return;
	}
	Updater.Poll();
	const int32 Phase = Updater.Phase();
	if (Phase == GLP_UPDATE_QUIT_NOW)
	{
		// The installer runs and waits for the game to go: out through the normal way, with the choices saved.
		if (!bQuitForUpdate)
		{
			bQuitForUpdate = true;
			SaveSettings();
			UE_LOG(LogGlpGame, Log, TEXT("quitting for the update to v%s"), *Updater.Latest());
			FPlatformMisc::RequestExit(false);
		}
		return;
	}
	if (Phase == GLP_UPDATE_FAILED || Phase == GLP_UPDATE_IDLE || Phase == GLP_UPDATE_UP_TO_DATE)
	{
		bInstallAsked = false;
	}
	// The verified package is handed over without another press, but never in the middle of a drive: with the menu
	// open, on the title screen or at the credit's end.
	if (bInstallAsked && Phase == GLP_UPDATE_READY && (PauseMenu.bOpen || Current.phase == GLP_PHASE_SELECT_TRANSMISSION || Current.phase == GLP_PHASE_FINISHED))
	{
		bInstallAsked = false;
		Updater.Apply();
	}
}

FString AGlpGame::UpdateNotice() const
{
	if (!Updater.Running())
	{
		return FString();
	}
	switch (Updater.Phase())
	{
	case GLP_UPDATE_AVAILABLE:
		return FString::Printf(TEXT("v%s is available: ESC, then DOWNLOAD AND INSTALL"), *Updater.Latest());
	case GLP_UPDATE_READY:
		return FString::Printf(TEXT("v%s is ready: ESC to install it"), *Updater.Latest());
	default:
		return Updater.Status();
	}
}
