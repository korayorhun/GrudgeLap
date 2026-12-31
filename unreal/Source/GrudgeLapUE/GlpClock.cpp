#include "GlpGame.h"

#include "Components/DirectionalLightComponent.h"
#include "Components/ExponentialHeightFogComponent.h"
#include "Components/SkyAtmosphereComponent.h"
#include "Components/SkyLightComponent.h"
#include "Engine/DirectionalLight.h"
#include "Engine/ExponentialHeightFog.h"
#include "Engine/PostProcessVolume.h"
#include "Engine/SkyLight.h"
#include "Engine/TextureCube.h"
#include "EngineUtils.h"
#include "GlpBirds.h"
#include "GlpCarShade.h"
#include "GlpInstruments.h"
#include "GlpMist.h"
#include "GlpSkyMix.h"
#include "GlpStorm.h"
#include "HAL/IConsoleManager.h"
#include "Kismet/KismetMaterialLibrary.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Materials/MaterialParameterCollection.h"
#include "Rendering/SkyAtmosphereCommonData.h"

DEFINE_LOG_CATEGORY_STATIC(LogGlpClock, Log, All);

/**
 * The day that passes (0.101): ApplyWeather gives a credit the light of one of the four hours, found for it once and standing still; this goes on from there. The moment (GlpDaylight.h) says where the sun
 * stands and what of which hour the look has, FGlpDaylight what that gives the land, FGlpSkyMix paints the sky, and here all of it goes to the level's one light, its sky, its fog and its camera, as often as
 * the clock has moved.
 */
namespace
{
	/** From this pace on the sun moves with every picture; slower, in steps nobody sees: a light that moves has all of its shadows drawn anew. */
	constexpr float SmoothPace = 12.f;
	constexpr double SunStep = 0.05;   // degrees

	/** Clock hours after which there is something new to see. */
	constexpr double LeastStep = 0.2 / 3600.0;

	/** The clouds' shadows as the level's light function has them (Scripts/world/dress.py, cloud_shadows). */
	const FLinearColor ShadowDepth(0.62f, 0.92f, 60.f, 300.f);

	bool Differs(float A, float B, float Share)
	{
		return FMath::Abs(A - B) > Share * FMath::Max(FMath::Abs(A), FMath::Abs(B));
	}

	bool Differs(const FLinearColor& A, const FLinearColor& B, float Share)
	{
		return Differs(A.R, B.R, Share) || Differs(A.G, B.G, Share) || Differs(A.B, B.B, Share);
	}

	/** A switch of the engine's that has another value for a while, and its own again afterwards. */
	class FHeldSwitch
	{
	public:
		FHeldSwitch(const TCHAR* InName, float InValue)
			: Name(InName), Value(InValue)
		{
		}
		~FHeldSwitch() { Hold(false); }
		void Hold(bool bHold)
		{
			IConsoleVariable* const Switch = bHold == bHeld ? nullptr : IConsoleManager::Get().FindConsoleVariable(Name);
			if (Switch && bHold)
			{
				Switch->Set(Value, ECVF_SetByCode);
			}
			else if (Switch)
			{
				Switch->Unset(ECVF_SetByCode);   // the picture quality chosen in the menu speaks again
			}
			bHeld = bHold;
		}

	private:
		const TCHAR* Name;
		float Value;
		bool bHeld = false;
	};

	template <typename ActorType>
	ActorType* First(UWorld* World)
	{
		for (ActorType* Actor : TActorRange<ActorType>(World))
		{
			return Actor;
		}
		return nullptr;
	}
}

/** glp.Day: the light of the whole day in the log, a line a quarter of an hour. */
static FAutoConsoleCommandWithWorld TellTheDay(TEXT("glp.Day"), TEXT("The light of the whole day, every quarter of an hour, in the log"), FConsoleCommandWithWorldDelegate::CreateLambda([](UWorld* World)
{
	for (const AGlpGame* Game : TActorRange<AGlpGame>(World))
	{
		Game->TellDay();
	}
}));

/** What the clock moves, found once; and what of it was given last, where giving it again would cost. */
struct FGlpClockWork
{
	TWeakObjectPtr<ADirectionalLight> Sun;
	TWeakObjectPtr<ASkyLight> Vault;
	TWeakObjectPtr<USkyAtmosphereComponent> Air;
	TWeakObjectPtr<UExponentialHeightFogComponent> Fog;
	TArray<TWeakObjectPtr<APostProcessVolume>> Looks;
	FGlpSkyMix Sky;
	TUniquePtr<FGlpDaylight> Day;
	double Shown = -1.0;          // the clock of the picture that is seen
	double Said = -1.0;           // and of the last line in the log
	double MistClock = -1.0;      // and of the mist's light
	float Mist = -1.f;
	float MistSun = -1.f;
	float SkyShare = -1.f;
	float LeafLight = -1.f;
	bool bLamps = false;
	bool bBirds = false;
	bool bFar = false;            // the clock has gone on since the last cut
	/** How fine the shadows of a sun that moves are (the engine goes over to it while it does): at the still sun's -1.5, drawn anew for every picture, they took 5 ms of a frame of 25, at this 1.2. */
	FHeldSwitch MovingShadows{ TEXT("r.Shadow.Virtual.ResolutionLodBiasDirectionalMoving"), 0.5f };
	/**
	 * The whole valley's shadows in a few coarse sheets (levels 15 to 18), which the engine keeps for volumetric fog and for what is lit as a volume: here the dust and smoke round the car. A still sun's are
	 * drawn once; those of a low one that moves were 3 ms of every frame. The nearest of them reaches as far as the dust does.
	 */
	FHeldSwitch ValleyShadows{ TEXT("r.Shadow.Virtual.Clipmap.LastCoarseLevel"), 15.f };
	/**
	 * What the engine spreads over its frames, for a light that does not wait. The sky's light on the land is taken in twelve of them and shown after that: in the fastest twilight, which has 1.2 stops a
	 * second, the land stood half a stop to a whole one brighter than its sky, and went down in steps. And what a surface shines by itself (a cabin's fill) comes into the bounced light when it is
	 * photographed anew, every few seconds: the pillars glowed on after the land had gone dark. Taken whole, and four times as often, they cost 0.4 ms of a frame of 27.
	 */
	FHeldSwitch SkyInParts{ TEXT("r.SkyLight.RealTimeReflectionCapture.TimeSlice"), 0.f };
	FHeldSwitch SurfacesAnew{ TEXT("r.LumenScene.SurfaceCache.CardCaptureRefreshFraction"), 0.5f };
};

void AGlpGame::TellDay() const
{
	if (!ClockWork || !ClockWork->Day)
	{
		return;
	}
	for (int32 Quarter = 0; Quarter < 96; Quarter++)
	{
		const FGlpMoment At = GlpDaylight::At(0.25 * Quarter, Current.weather);
		const FGlpMomentLight Given = ClockWork->Day->At(At);
		UE_LOG(LogGlpClock, Log, TEXT("day %s: sun %6.2f up %5.1f round; %s %.2f %s; metered %.4g lux, sky %.4g, light (%.4g %.4g %.4g); EV %.2f; hours %.2f %.2f %.2f %.2f%s"), *GlpDaylight::Text(At.Clock), At.SunUp, At.SunBearing, At.Sky, At.SkyShare, At.NextSky,
			Given.Ground, Given.Sky, Given.Arrives.R, Given.Arrives.G, Given.Arrives.B, ExposureEv + Given.EvOffset, At.Share[0], At.Share[1], At.Share[2], At.Share[3], At.bLamps ? TEXT(" lamps") : TEXT(""));
	}
}

void AGlpGame::BeginClock()
{
	// -GlpClock, -GlpLight and -GlpPace for an automated run, otherwise the player's choices. A named hour whose clock stands still is the picture that was made for it (ApplyWeather).
	const float Asked = FixedLight >= 0 || FixedClock >= 0.f ? FixedClock : ClockChoice;
	Hour = GlpLook::HourOf(FixedLight >= 0 ? FixedLight : LightChoice);
	Pace = FixedPace >= 0.f ? FixedPace : GlpDaylight::Paces()[PaceChoice].Times;
	Clock = Asked >= 0.f ? Asked : GlpLook::ClockAt(Hour);
	bByClock = (Asked >= 0.f || Pace > 0.f) && FindClock();
	Moment = bByClock ? GlpDaylight::At(Clock, Current.weather) : FGlpMoment::Named(Hour, Current.weather);
	Hour = Moment.Nearest();
	SessionClock = ClockChoice;
}

bool AGlpGame::FindClock()
{
	ClockWork = ClockWork ? ClockWork : MakeShared<FGlpClockWork>();
	if (ClockWork->Sky.Find(GetWorld()))
	{
		return true;
	}
	UE_LOG(LogGlpClock, Warning, TEXT("a level without photographed skies: the hour stands still"));
	return false;
}

void AGlpGame::ChangePace()
{
	Pace = GlpDaylight::Paces()[PaceChoice].Times;
	if (bByClock || Pace <= 0.f || !FindClock())
	{
		return;
	}
	// One of the four hours begins to pass: its own moment by the clock looks as it does, so this is no cut (ApplyWeather).
	bByClock = true;
	Clock = GlpLook::ClockAt(Hour);
	Moment = GlpDaylight::At(Clock, Current.weather);
	LookShown = FString::Printf(TEXT("%s, weather %d"), *HourText(), Current.weather);
	ApplyWeather();
}

FString AGlpGame::LightName() const
{
	const float Asked = FixedLight >= 0 || FixedClock >= 0.f ? FixedClock : ClockChoice;
	return Asked >= 0.f ? GlpDaylight::Text(Asked) : FString(GlpLook::ChoiceName(FixedLight >= 0 ? FixedLight : LightChoice));
}

FString AGlpGame::PaceName() const
{
	return GlpDaylight::Paces()[PaceChoice].Name;
}

FString AGlpGame::ClockText() const
{
	return bByClock ? GlpDaylight::Text(Clock) : FString();
}

FString AGlpGame::HourText() const
{
	return bByClock ? TEXT("clock") + GlpDaylight::Text(Clock).Replace(TEXT(":"), TEXT("")) : FString(GlpLook::HourName(Hour));
}

void AGlpGame::PassTime(float DeltaSeconds)
{
	if (!ClockWork)
	{
		return;
	}
	// The clock goes while the game is driven: a replay, the title and the menu are moments that stand still.
	const bool bPasses = bByClock && Pace > 0.f && Current.phase == GLP_PHASE_DRIVING;
	const bool bFast = bPasses && Pace >= SmoothPace;
	const bool bSunMoves = bFast && Current.weather == GLP_WEATHER_DRY;   // under a deck the light stands where it stood
	ClockWork->MovingShadows.Hold(bSunMoves);
	ClockWork->ValleyShadows.Hold(bSunMoves);
	ClockWork->SkyInParts.Hold(bFast);
	ClockWork->SurfacesAnew.Hold(bFast);
	if (bPasses)
	{
		Clock = GlpDaylight::Wrapped(Clock + static_cast<double>(Pace) * DeltaSeconds / 3600.0);
	}
	if (bByClock && FMath::Abs(Clock - ClockWork->Shown) >= LeastStep)
	{
		ApplyMoment(false);
	}
}

void AGlpGame::LeaveClock()
{
	// What ApplyWeather does not know of.
	if (!ClockWork || ClockWork->Shown < 0.0)
	{
		return;
	}
	ClockWork->Shown = -1.0;
	SunSeen = 1.f;
	ClockWork->Sky.Hide();
	if (UExponentialHeightFogComponent* Fog = ClockWork->Fog.Get())
	{
		FExponentialHeightFogData None;
		None.FogDensity = 0.f;
		Fog->SetSecondFogData(None);
	}
	if (UMaterialInstanceDynamic* Shadows = Cast<UMaterialInstanceDynamic>(CloudShadows.Get()); Shadows && DayRotation.IsSet())
	{
		const FVector Towards = -DayRotation->Vector();
		Shadows->SetVectorParameterValue(TEXT("Towards"), FLinearColor(static_cast<float>(Towards.X), static_cast<float>(Towards.Y), static_cast<float>(Towards.Z), 0.f));
		Shadows->SetVectorParameterValue(TEXT("Depth"), ShadowDepth);
	}
}

void AGlpGame::ApplyMoment(bool bAtOnce)
{
	UWorld* World = GetWorld();
	if (!World || !ClockWork || (!bAtOnce && Storm && Storm->Holds()))
	{
		return;   // for a third of a second a stroke of lightning has the light
	}
	FGlpClockWork& Work = *ClockWork;
	const int32 Weather = Current.weather;
	const bool bClear = Weather == GLP_WEATHER_DRY;
	Moment = GlpDaylight::At(Clock, Weather);
	Hour = Moment.Nearest();
	if (bAtOnce)
	{
		Work.Sun = First<ADirectionalLight>(World);
		Work.Vault = First<ASkyLight>(World);
		const ASkyAtmosphere* Atmosphere = First<ASkyAtmosphere>(World);
		Work.Air = Atmosphere ? Atmosphere->GetComponent() : nullptr;
		const AExponentialHeightFog* Haze = First<AExponentialHeightFog>(World);
		Work.Fog = Haze ? Haze->GetComponent() : nullptr;
		Work.Looks.Reset();
		for (APostProcessVolume* Volume : TActorRange<APostProcessVolume>(World))
		{
			if (Volume->bUnbound)
			{
				Work.Looks.Add(Volume);
			}
		}
		// The four hours' looks with the level's own values where they have none, and this game's air and mist (ApplyWeather).
		static const float Airs[] = { 1.f, 0.75f, 1.5f, 1.2f, 1.9f, 0.6f, 2.6f, 1.4f };
		static const float Mists[] = { 1.f, 0.5f, 0.f, 1.4f, 0.8f, 1.7f, 0.25f, 1.1f };
		FGlpLook Looks[4];
		for (int32 i = 0; i < 4; i++)
		{
			FGlpLook& Look = Looks[i];
			const bool bNight = static_cast<EGlpHour>(i) == EGlpHour::Night;
			Look = GlpLookFor(static_cast<EGlpHour>(i), Weather);
			Look.Bloom = Look.Bloom >= 0.f ? Look.Bloom : DayBloom;
			Look.Flare = Look.Flare >= 0.f ? Look.Flare : DayFlare;
			Look.Grain = Look.Grain >= 0.f ? Look.Grain : DayGrain;
			Look.WhiteTemp = Look.WhiteTemp > 0.f ? Look.WhiteTemp : DayWhite;
			Look.Shutter = Look.Shutter >= 0.f ? Look.Shutter : DayShutter;
			Look.OpenShadow = Look.OpenShadow > 0.f ? Look.OpenShadow : bNight ? NightOpenShadow : OpenShadow;
			Look.Air *= !bClear || bNight ? 1.f : Airs[FMath::Abs(SkyTurn) % UE_ARRAY_COUNT(Airs)];
			Look.Haze *= Look.Air;
			Look.Mist *= Mists[FMath::Abs(SkyTurn) % UE_ARRAY_COUNT(Mists)];
		}
		TFunction<FLinearColor(double)> Through = [](double) { return FLinearColor::White; };
		if (Work.Air.IsValid())
		{
			// The engine's own reckoning, by which it dims and reddens the light.
			Through = [Setup = FAtmosphereSetup(*Work.Air)](double Up) { return Setup.GetTransmittanceAtGroundLevel(GlpDaylight::Towards(Up, 0.0)); };
		}
		Work.Day = MakeUnique<FGlpDaylight>(Weather, Looks, MoveTemp(Through), SunLux);
		Work.bFar = false;
	}
	const FGlpMomentLight Given = Work.Day->At(Moment);
	SunSeen = Given.Seen;

	FGlpSkyMix::FAsked Asked;
	Asked.From = Moment.Sky;
	Asked.To = Moment.NextSky;
	Asked.Share = Moment.SkyShare;
	Asked.FromGain = Given.SkyGain;
	Asked.ToGain = Given.NextSkyGain;
	Asked.SunUp = Moment.SunUp;
	Asked.SunBearing = Moment.SunBearing;
	Asked.MoonUp = Moment.MoonUp;
	Asked.MoonBearing = Moment.MoonBearing;
	Asked.Turn = SkyTurn;
	Work.Sky.Show(World, Asked, bAtOnce);
	Work.Sky.Prepare(GlpDaylight::After(Moment, Weather), SkyTurn);
	const float Open = Work.Sky.OpenSky();

	FGlpLook Look = Work.Day->Look(Moment, Open);
	Look.EvOffset = Given.EvOffset;
	GlpTryLook(Look, IConsoleManager::Get().FindConsoleVariable(TEXT("glp.Look"))->GetString());

	// The sky's light on the land.
	const FLinearColor Fill = Look.SkyFill * Work.Sky.Fill();
	if (USkyLightComponent* Vault = Work.Vault.IsValid() ? Work.Vault->GetLightComponent() : nullptr)
	{
		const float Most = FMath::Max(Fill.GetMax(), 1.0e-3f);
		Vault->SetIntensity(SkyIntensity * Look.SkyLightGain * Most);
		Vault->SetLightColor(FLinearColor(Fill.R / Most, Fill.G / Most, Fill.B / Most));
	}

	// The sun, or the moon.
	if (UDirectionalLightComponent* Light = Work.Sun.IsValid() ? Cast<UDirectionalLightComponent>(Work.Sun->GetLightComponent()) : nullptr)
	{
		const FRotator Stands = bClear ? FRotationMatrix::MakeFromX(-Given.Towards).Rotator() : DayRotation.Get(Light->GetComponentRotation());
		const double Off = FMath::RadiansToDegrees(FMath::Acos(FMath::Clamp(FVector::DotProduct(Stands.Vector(), Work.Sun->GetActorForwardVector()), -1.0, 1.0)));
		if (bAtOnce || (Pace >= SmoothPace ? Off > 1.0e-5 : Off > SunStep))
		{
			Work.Sun->SetActorRotation(Stands);
		}
		LightTowards = -Work.Sun->GetActorForwardVector();
		// What arrives is given; the light's own colour and strength are those above the air (ApplyWeather's GroundLux).
		const FLinearColor Air = Work.Day->Through(FMath::RadiansToDegrees(FMath::Asin(LightTowards.Z)));
		const FLinearColor Own(Given.Arrives.R / FMath::Max(Air.R, 0.02f), Given.Arrives.G / FMath::Max(Air.G, 0.02f), Given.Arrives.B / FMath::Max(Air.B, 0.02f));
		const float Lux = Own.GetMax();
		Light->SetIntensity(Lux);
		if (Lux > 0.f)
		{
			Light->SetLightColor(FLinearColor(Own.R / Lux, Own.G / Lux, Own.B / Lux));
		}
		Light->SetLightSourceAngle(Look.SourceAngle);
		Light->SetSpecularScale(bClear ? 1.f : 0.f);
		// The engine draws the sun's disc into its own sky: only where the day's clouds leave that to be seen, or it stood as a white hole in the photograph beside the photograph's.
		Light->SetAtmosphereSunDiskColorScale(FLinearColor::White * (bClear ? FMath::SmoothStep(0.9f, 1.f, Open) : 0.f));
		if (const float Contact = !bClear || Moment.SunUp > 25.0 ? SunContact : 0.f; Light->ContactShadowLength != Contact)
		{
			Light->ContactShadowLength = Contact;
			Light->MarkRenderStateDirty();
		}
		UMaterialInstanceDynamic* Shadows = Cast<UMaterialInstanceDynamic>(CloudShadows.Get());
		Light->SetLightFunctionMaterial(Open > 0.f ? CloudShadows.Get() : nullptr);
		if (Open > 0.f && Shadows)
		{
			// They come and go with the clouds that cast them.
			Shadows->SetVectorParameterValue(TEXT("Which"), Work.Sky.Shadows());
			Shadows->SetVectorParameterValue(TEXT("Towards"), FLinearColor(static_cast<float>(LightTowards.X), static_cast<float>(LightTowards.Y), static_cast<float>(LightTowards.Z), 0.f));
			Shadows->SetVectorParameterValue(TEXT("Depth"), FLinearColor(ShadowDepth.R * Open, ShadowDepth.G * Open, ShadowDepth.B, ShadowDepth.A));
		}
	}

	// The air. Every change makes the engine's sky reckon its tables anew: in steps nobody sees.
	if (USkyAtmosphereComponent* Air = Work.Air.Get(); Air && SkyFactor.IsSet())
	{
		const FLinearColor Factor = SkyFactor.GetValue() * Look.SkyFactor;
		const float Scale = SkyAir.GetValue() * Look.Air, Share = FMath::Lerp(0.15f, 1.f, Open);
		if (bAtOnce || Differs(Factor, Air->SkyAndAerialPerspectiveLuminanceFactor, 0.015f) || Differs(Scale, Air->AerialPespectiveViewDistanceScale, 0.015f) || Differs(Share, Air->HeightFogContribution, 0.015f))
		{
			Air->SetSkyAndAerialPerspectiveLuminanceFactor(Factor);
			Air->SetAerialPespectiveViewDistanceScale(Scale);
			Air->SetHeightFogContribution(Share);
		}
	}
	if (UExponentialHeightFogComponent* Fog = Work.Fog.Get())
	{
		// Before a photograph the fog stands in for the far land's air, with the photograph's light in it in every direction; before the engine's own sky it is the level's thin one on the ground. Between the
		// two both are there, each in its share (ApplyWeather has the reasons for the numbers).
		const float Photographs = 1.f - Open;
		FExponentialHeightFogData Second;
		Second.FogDensity = Open > 0.f && Open < 1.f ? Look.Haze * 10.f * Photographs : 0.f;
		Second.FogHeightFalloff = 0.002f;
		Second.FogHeightOffset = 0.f;
		Fog->SetFogDensity(Open > 0.f ? FogDensity * Look.PlainFog * Open : Look.Haze * 10.f);
		Fog->SetFogHeightFalloff(Open > 0.f ? FogFalloff : 0.002f);
		Fog->SetSecondFogData(Second);
		UTextureCube* Round = Open < 1.f ? Work.Sky.Round() : nullptr;
		Fog->SetInscatteringColorCubemap(Round);
		RoundFog.Reset();
		if (Round)
		{
			RoundFog = Fog;
			RoundDrift = static_cast<float>(Work.Sky.RoundDrift());
			RoundYaw = -Work.Sky.RoundAngle();
			TurnSkyRound(true);
			Fog->SetInscatteringTextureTint(Work.Sky.RoundWhite() * (1.f - FMath::Pow(Open, 4.f)));
			Fog->SetNonDirectionalInscatteringColorDistance(0.f);
			Fog->SetFullyDirectionalInscatteringColorDistance(100.f);
		}
		Fog->SetFogInscatteringColor(Open < 1.f ? Work.Sky.Haze() : FogColour);
		Fog->SetFogCutoffDistance(Open < 1.f ? 8700000.f : 0.f);
		Fog->SetVolumetricFog(Look.bVolumetricFog || bLevelVolumetricFog);
		if (Look.bVolumetricFog)
		{
			const FVector2f Lit = RainAir.Get(FVector2f(Look.AirExtinction, Look.AirAnisotropy));
			Fog->SetVolumetricFogDistance(10000.f);
			Fog->SetVolumetricFogScatteringDistribution(Lit.Y);
			Fog->SetVolumetricFogAlbedo(FColor::White);
			Fog->SetVolumetricFogExtinctionScale(Lit.X);
			Fog->SetVolumetricFogStartDistance(250.f);
			Fog->SetVolumetricFogNearFadeInDistance(150.f);
		}
	}
	// The banks lie in the hills' shadow until the sun is over the ridge, and have the sky's light alone: the engine, which gives them the sun's without asking, had them glowing red on a field that was still blue.
	const bool bMistMoves = FMath::Abs(Look.Mist - Work.Mist) > 0.03f || FMath::Abs(Given.Seen - Work.MistSun) > 0.03f || (Given.Seen < 1.f && FMath::Abs(Clock - Work.MistClock) > 0.02);
	if (bAtOnce || (Look.Mist > 0.f && bMistMoves) || (Look.Mist <= 0.f && Work.Mist > 0.f))
	{
		Work.Mist = Look.Mist;
		Work.MistSun = Given.Seen;
		Work.MistClock = Clock;
		const FLinearColor Shade = Look.MistColour * Fill * (Given.Sky * SkyIntensity * Look.SkyLightGain * (1.f - Given.Seen) / UE_PI);
		GlpMist::Lay(*this, Look.Mist, Look.MistColour * Given.Seen, Shade);
	}

	// What stands in the light.
	AirLight = bClear ? Given.AirLight : Work.Sky.Mean();
	if (bAtOnce || FMath::Abs(Look.SkyOnGround - Work.SkyShare) > 0.004f)
	{
		Work.SkyShare = Look.SkyOnGround;
		FGlpCarShade::SetSkyShare(Look.SkyOnGround);
	}
	if (const float Leaves = LeafLightTry >= 0.f ? LeafLightTry : Look.LeafLight; bAtOnce || FMath::Abs(Leaves - Work.LeafLight) > 0.003f)
	{
		Work.LeafLight = Leaves;
		if (UMaterialParameterCollection* Collection = LoadObject<UMaterialParameterCollection>(nullptr, TEXT("/Game/GrudgeLap/Materials/MPC_Weather.MPC_Weather")))
		{
			UKismetMaterialLibrary::SetScalarParameterValue(World, Collection, TEXT("LeafLight"), Leaves);
		}
	}
	if (Gauges)
	{
		Gauges->SetClock(static_cast<float>(Clock));
	}

	// The camera.
	LookEv = ExposureEv + Look.EvOffset;
	LookContrast = Look.Contrast;
	LookShadowContrast = Look.ShadowContrast;
	LookOpenShadow = Look.OpenShadow;
	LookShutter = Look.Shutter;
	const bool bMegaLights = LampsLit() && bMegaLightsAvailable;
	for (const TWeakObjectPtr<APostProcessVolume>& Volume : Work.Looks)
	{
		if (!Volume.IsValid())
		{
			continue;
		}
		FPostProcessSettings& Settings = Volume->Settings;
		Settings.BloomIntensity = Look.Bloom;
		Settings.LensFlareIntensity = Look.Flare;
		Settings.FilmGrainIntensity = Look.Grain;
		Settings.ColorGainHighlights = FVector4(Look.Highlights, Look.Highlights, Look.Highlights, 1.0);
		Settings.WhiteTemp = Look.WhiteTemp;
		Settings.MotionBlurAmount = LookShutter;
		Settings.bMegaLights = Settings.bOverride_bMegaLights = bMegaLights;
	}
	ApplyViewLook();

	// Lamps and birds: these come and go.
	if (bAtOnce || Work.bLamps != Moment.bLamps)
	{
		Work.bLamps = Moment.bLamps;
		ShowNightLamps();
		if (IConsoleVariable* Brightest = IConsoleManager::Get().FindConsoleVariable(TEXT("r.Lumen.Reflections.MaxRayIntensity")))
		{
			Brightest->Set(Moment.bLamps ? 40 : 12, ECVF_SetByCode);   // ApplyWeather
		}
	}
	const bool bBirds = Awake();
	if (!bAtOnce && Birds && Work.bBirds != bBirds)
	{
		Birds->Begin(bBirds, Weather < GLP_WEATHER_WET);
	}
	Work.bBirds = bBirds;

	Work.Shown = Clock;
	if (!bAtOnce && !Work.bFar)
	{
		// The next game begins at its own hour again, and that is a cut (ApplyWeather).
		Work.bFar = true;
		LookShown = TEXT("by the clock");
	}
	EvShown = LookEv;
	if (bAtOnce || FMath::Abs(Clock - Work.Said) >= 0.25)
	{
		Work.Said = Clock;
		UE_LOG(LogGlpClock, Log, TEXT("clock %s, pace %.0f: sun %.1f up, bearing %.1f; %.4g lux by the meter, the sky's %.4g; sky %s %.2f %s; EV100 %.2f; lamps %s"), *GlpDaylight::Text(Clock), Pace, Moment.SunUp, Moment.SunBearing,
			Given.Ground, Given.Sky, Moment.Sky, Moment.SkyShare, Moment.NextSky, LookEv, Moment.bLamps ? TEXT("lit") : TEXT("off"));
	}
}
