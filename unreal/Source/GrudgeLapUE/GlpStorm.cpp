#include "GlpStorm.h"

#include "Components/DirectionalLightComponent.h"
#include "Components/ExponentialHeightFogComponent.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Components/SkyAtmosphereComponent.h"
#include "Components/SkyLightComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/DirectionalLight.h"
#include "Engine/ExponentialHeightFog.h"
#include "Engine/SkyLight.h"
#include "EngineUtils.h"
#include "GlpSpace.h"
#include "GlpWorldSound.h"
#include "Materials/MaterialInstanceDynamic.h"

namespace
{
	/** By EGlpHour (day, sunrise, night, dusk): the peak's light on the land in lux, on the deck in times its own light, and the channel's own in cd/m2: some hundred times the
	 *  hour's white. By day a real stroke hardly lights the land, by night a near one makes it day; these keep the first to be seen and the second to be borne. Lent: what the hour's
	 *  directional light gives the land when no stroke has borrowed it, as a share of the sky's light: the night's follows from GlpLook.h, GroundLux by the sine of its height over the deck's 0.35 lux by
	 *  SkyGain and SkyLightGain. */
	struct FHourLight { float Land, Deck, Channel, Lent; };
	constexpr FHourLight HourLights[] = { { 5200.f, 1.1f, 250000.f, 0.15f }, { 1700.f, 2.6f, 77000.f, 0.15f }, { 4.5f, 6.f, 90.f, 0.53f }, { 1200.f, 3.2f, 89000.f, 0.15f } };

	/** Between two hours, by the logarithm: they are a thousand times apart. */
	FHourLight LightOf(const FGlpMoment& Moment)
	{
		const EGlpHour Nearest = Moment.Nearest();
		if (Moment.Of(Nearest) >= 1.f)
		{
			return HourLights[static_cast<int32>(Nearest)];
		}
		const auto Between = [&Moment](float FHourLight::* Number)
		{
			return FMath::Exp(Moment.Mix([Number](EGlpHour Of) { return FMath::Loge(HourLights[static_cast<int32>(Of)].*Number); }));
		};
		return { Between(&FHourLight::Land), Between(&FHourLight::Deck), Between(&FHourLight::Channel), Between(&FHourLight::Lent) };
	}

	constexpr float ReturnFade = 0.026f;                  // s, one return stroke's light
	constexpr float GlowPower = 0.14f, GlowFade = 0.10f;  // the current that goes on between and after them
	constexpr float DeckHeight = 1250.f;                  // m, where the channel comes out of the cloud

	/** How much of the channel is seen at a height above its foot, m: the cloud hides its top. (The engine's SmoothStep takes its edges in rising order only; falling ones gave nought
	 *  everywhere, and no channel was ever laid.) */
	float OutOfCloud(float Up)
	{
		return 1.f - FMath::SmoothStep(DeckHeight - 160.f, DeckHeight + 330.f, Up);
	}
}

void FGlpStorm::ReadSwitches()
{
	if (FString Text; FParse::Value(FCommandLine::Get(), TEXT("GlpStroke="), Text, false))
	{
		if (const TArray<double> V = GlpSpace::Numbers(Text); V.Num() == 3)
		{
			Held = FVector(V[0], V[1], V[2]);
		}
	}
}

void FGlpStorm::Find(UWorld* World)
{
	if (!Channel.IsValid())
	{
		for (AActor* Actor : TActorRange<AActor>(World))
		{
			if (Actor->ActorHasTag(TEXT("GLP.Bolt")))
			{
				Channel = Actor->FindComponentByClass<UInstancedStaticMeshComponent>();
				break;
			}
		}
	}
	if (!Light.IsValid())
	{
		for (ADirectionalLight* Sun : TActorRange<ADirectionalLight>(World))
		{
			Light = Cast<UDirectionalLightComponent>(Sun->GetLightComponent());
			break;
		}
	}
	if (!SkyLight.IsValid())
	{
		for (ASkyLight* Sky : TActorRange<ASkyLight>(World))
		{
			SkyLight = Sky->GetLightComponent();
			break;
		}
	}
	Dome.Reset();
	for (AActor* Actor : TActorRange<AActor>(World))
	{
		if (Actor->ActorHasTag(TEXT("GLP.Sky")) && !Actor->IsHidden())
		{
			Dome = Actor;
		}
	}
}

float FGlpStorm::Mean(float From, float To) const
{
	// The frame is longer than a return stroke is bright: its light is what falls into the frame, not what the frame's end finds left of it.
	From = FMath::Max(From, 0.f);
	To = FMath::Max(To, From + 1.e-4f);
	auto Sum = [From, To](float At, float Power, float Fade)
	{
		const float A = FMath::Max(From, At), B = To;
		return B <= A ? 0.f : Power * Fade * (FMath::Exp(-(A - At) / Fade) - FMath::Exp(-(B - At) / Fade)) / (To - From);
	};
	float Total = Sum(0.f, GlowPower, GlowFade);
	for (const FReturn& Return : Returns)
	{
		Total += Sum(Return.At, Return.Power, ReturnFade);
	}
	return Total;
}

void FGlpStorm::Lay(const FGlpStrike& Stroke, const FVector& Eye)
{
	Laid = Stroke.Time;
	bBranchesOut = false;
	FRandomStream Random(static_cast<int32>(FMath::Fmod(Stroke.Time * 977.0 + Stroke.Distance * 13.0, 2.0e9)));
	Returns.Reset();
	float At = 0.f;
	for (int32 i = 0, Count = Random.RandRange(2, 5); i < Count; i++)
	{
		Returns.Add({ At, i == 0 ? 1.f : static_cast<float>(Random.FRandRange(0.35f, 0.9f)) });
		Ends = At + 0.14f;
		At += Random.FRandRange(0.045f, 0.115f);
	}

	// Metres about the eye, up from its height; the foot stands below any hill between.
	const FVector Towards(FMath::Sin(Stroke.Azimuth), -FMath::Cos(Stroke.Azimuth), 0.0);
	const FVector Across(-Towards.Y, Towards.X, 0.0);
	const FVector Foot = Towards * Stroke.Distance + FVector(0.0, 0.0, -80.0);
	const FVector Top = Foot + Across * (Stroke.Distance * Random.FRandRange(-0.10f, 0.10f) + Random.FRandRange(-260.f, 260.f)) + Towards * Random.FRandRange(-200.f, 200.f)
		+ FVector(0.0, 0.0, DeckHeight + Random.FRandRange(150.f, 420.f));
	Middle = 0.35 * Top + 0.65 * Foot;

	struct FPiece { FVector A, B; float Width, Share; };
	TArray<FPiece> Pieces;
	auto Crooked = [&Random](const FVector& From, const FVector& To, int32 Halvings, float Bend)
	{
		TArray<FVector> Points = { From, To };
		for (int32 h = 0; h < Halvings; h++)
		{
			TArray<FVector> Finer;
			for (int32 i = 0; i + 1 < Points.Num(); i++)
			{
				const FVector Along = Points[i + 1] - Points[i];
				const FVector Any = Random.VRand();
				const FVector Off = (Any - Along * (FVector::DotProduct(Any, Along) / FMath::Max(Along.SizeSquared(), 1.e-6))).GetSafeNormal();
				// The great bends are gentle and the small ones sharp: a channel looks the same from near and from far.
				Finer.Add(Points[i]);
				Finer.Add(0.5 * (Points[i] + Points[i + 1]) + Off * (Along.Size() * Bend * Random.FRandRange(0.35f, 1.f)));
			}
			Finer.Add(Points.Last());
			Points = MoveTemp(Finer);
		}
		return Points;
	};
	// At least a pixel and a half wide in the picture, or the upscaler loses it.
	const float Width = FMath::Max(1.1f, Stroke.Distance * 0.0013f);
	const TArray<FVector> Main = Crooked(Top, Foot, 7, 0.15f);
	for (int32 i = 0; i + 1 < Main.Num(); i++)
	{
		const float Up = static_cast<float>(Main[i].Z - Foot.Z);
		Pieces.Add({ Main[i], Main[i + 1], Width, OutOfCloud(Up) });
	}
	Trunk = Pieces.Num();
	for (int32 b = 0, Count = Random.RandRange(5, 11); b < Count; b++)
	{
		const int32 Root = Random.RandRange(Main.Num() / 8, Main.Num() * 3 / 4);
		const FVector Down = (Main[FMath::Min(Root + 6, Main.Num() - 1)] - Main[Root]).GetSafeNormal();
		const FVector Side = (Across * Random.FRandRange(-1.f, 1.f) + Towards * Random.FRandRange(-0.5f, 0.5f)).GetSafeNormal();
		const double Length = FMath::Min<double>(Random.FRandRange(110.f, 520.f), (Main[Root].Z - Foot.Z) * 0.8);
		const FVector End = Main[Root] + (Down + Side * Random.FRandRange(0.5f, 1.1f)).GetSafeNormal() * Length;
		const TArray<FVector> Branch = Crooked(Main[Root], End, 5, 0.17f);
		const float Of = Random.FRandRange(0.12f, 0.4f);
		for (int32 i = 0; i + 1 < Branch.Num(); i++)
		{
			const float Out = static_cast<float>(i) / (Branch.Num() - 1);
			const float Up = static_cast<float>(Branch[i].Z - Foot.Z);
			Pieces.Add({ Branch[i], Branch[i + 1], Width * FMath::Lerp(0.75f, 0.5f, Out), Of * (1.f - 0.85f * Out) * OutOfCloud(Up) });
		}
	}

	UInstancedStaticMeshComponent* Rods = Channel.Get();
	if (!Rods)
	{
		return;
	}
	Rods->ClearInstances();
	Rods->SetNumCustomDataFloats(1);
	TArray<FTransform> Placed;
	Shares.Reset();
	for (const FPiece& Piece : Pieces)
	{
		const FVector Along = Piece.B - Piece.A;
		const double Length = Along.Size();
		if (Length < 0.01 || Piece.Share < 0.002f)
		{
			continue;
		}
		// The rod is a metre long along its own up axis; a little overlap closes the bends.
		Placed.Add(FTransform(FRotationMatrix::MakeFromZ(Along).ToQuat(), Eye + Piece.A * 100.0, FVector(Piece.Width, Piece.Width, Length + 0.4 * Piece.Width)));
		// To the third power (0.92): the channel is a hundred times the hour's white, and a branch of a quarter of it, or a top half hidden in the cloud, was still white to its end.
		Shares.Add(Piece.Share * Piece.Share * Piece.Share);
	}
	Rods->AddInstances(Placed, false, true);
	for (int32 i = 0; i < Shares.Num(); i++)
	{
		Rods->SetCustomDataValue(i, 0, Shares[i]);
	}
	// A render state made anew keeps the bounds it finds, and those are still the resting rod's, five kilometres under the land: the whole channel was culled by them.
	Rods->UpdateBounds();
	Rods->MarkRenderStateDirty();
	UE_LOG(LogTemp, Log, TEXT("lightning: %.0f m off, %d return strokes, %d of %d pieces laid, %.0f m wide, %s"), Stroke.Distance, Returns.Num(), Placed.Num(), Pieces.Num(), Width,
		*Rods->Bounds.GetBox().ToString());
}

void FGlpStorm::Update(UWorld* World, const FTransform& Eye, const FGlpStrike* Stroke, float Seconds, float DeltaSeconds, const FGlpMoment& Moment)
{
	FGlpStrike Still;
	if (Held.IsSet())
	{
		if (!HeldAzimuth.IsSet())
		{
			const FVector Ahead = Eye.GetUnitAxis(EAxis::X);
			HeldAzimuth = static_cast<float>(FMath::Atan2(Ahead.X, -Ahead.Y) + FMath::DegreesToRadians(Held->Y));
		}
		Still.Time = 1.0;
		Still.Distance = static_cast<float>(Held->X);
		Still.Azimuth = HeldAzimuth.GetValue();
		Still.Strength = FMath::Clamp(2500.f / Still.Distance, 0.25f, 1.6f);
		Stroke = &Still;
		Seconds = -static_cast<float>(Held->Z);
		DeltaSeconds = 1.f / 60.f;
	}
	const float Age = Stroke ? -Seconds : -1.f;
	if (Age < 0.f || (Laid == Stroke->Time && Age > Ends + DeltaSeconds))
	{
		Rest();
		return;
	}
	if (Laid != Stroke->Time)
	{
		Find(World);
		Lay(*Stroke, Eye.GetLocation());
	}
	const FHourLight Of = LightOf(Moment);
	const float Now = Mean(Age - DeltaSeconds, Age) * Stroke->Strength;
	if (UInstancedStaticMeshComponent* Rods = Channel.Get())
	{
		Rods->GetOwner()->SetActorHiddenInGame(false);
		if (!bBranchesOut && Returns.Num() > 1 && Age > Returns[1].At)
		{
			// Only the first return stroke runs through the branches.
			bBranchesOut = true;
			for (int32 i = Trunk; i < Shares.Num(); i++)
			{
				Rods->SetCustomDataValue(i, 0, Shares[i] * 0.08f);
			}
			Rods->MarkRenderStateDirty();
		}
		UMaterialInstanceDynamic* Glow = Cast<UMaterialInstanceDynamic>(Rods->GetMaterial(0));
		Glow = Glow ? Glow : Rods->CreateAndSetMaterialInstanceDynamic(0);
		if (Glow)
		{
			Glow->SetScalarParameterValue(TEXT("Light"), Of.Channel * FMath::Min(Now / Stroke->Strength, 1.f));
		}
	}
	if (AActor* Sky = Dome.Get())
	{
		UStaticMeshComponent* Ball = Sky->FindComponentByClass<UStaticMeshComponent>();
		if (UMaterialInstanceDynamic* Shown = Ball ? Cast<UMaterialInstanceDynamic>(Ball->GetMaterial(0)) : nullptr)
		{
			const FVector To = FVector(Middle.X, Middle.Y, DeckHeight).GetSafeNormal();
			Shown->SetVectorParameterValue(TEXT("Flash"), FLinearColor(static_cast<float>(To.X), static_cast<float>(To.Y), static_cast<float>(To.Z), Of.Deck * Now));
		}
	}
	UDirectionalLightComponent* Sun = Light.Get();
	if (!Sun)
	{
		return;
	}
	if (!Borrowed.IsSet())
	{
		FBorrowed Had;
		Had.Rotation = Sun->GetOwner()->GetActorRotation();
		Had.Intensity = Sun->Intensity;
		Had.SourceAngle = Sun->LightSourceAngle;
		Had.BeamShare = Sun->VolumetricScatteringIntensity;
		Had.Colour = Sun->GetLightColor();
		Had.SkyIntensity = SkyLight.IsValid() ? SkyLight->Intensity : 0.f;
		Borrowed = Had;
		Sun->GetOwner()->SetActorRotation(FRotationMatrix::MakeFromX(-Middle).Rotator());
		Sun->SetLightSourceAngle(1.5f);
		// The engine takes the light for a sun beyond the air, which at a stroke's height would redden it and take half of it: both are given back.
		FLinearColor Air = FLinearColor::White;
		for (ASkyAtmosphere* Sky : TActorRange<ASkyAtmosphere>(World))
		{
			Borrowed->Air = Sky->GetComponent();
			Borrowed->AirFactor = Sky->GetComponent()->SkyAndAerialPerspectiveLuminanceFactor;
			Air = Sky->GetComponent()->GetAtmosphereTransmitanceOnGroundAtPlanetTop(Sun);
			break;
		}
		for (AExponentialHeightFog* Haze : TActorRange<AExponentialHeightFog>(World))
		{
			Borrowed->Fog = Haze->GetComponent();
			Borrowed->FogShare = Haze->GetComponent()->SkyAtmosphereAmbientContributionColorScale;
			break;
		}
		FLinearColor Colour(0.70f / FMath::Max(Air.R, 0.02f), 0.82f / FMath::Max(Air.G, 0.02f), 1.f / FMath::Max(Air.B, 0.02f));
		Colour *= 1.f / FMath::Max3(Colour.R, Colour.G, Colour.B);
		Colour.A = 1.f;
		AirGain = 1.f / FMath::Max((Colour * Air).GetLuminance(), 0.01f);
		Sun->SetLightColor(Colour);
	}
	Sun->SetIntensity(FMath::Max(Of.Land * AirGain * Now, 0.01f * Borrowed->Intensity));
	if (Sun->Intensity > 0.f)
	{
		// For the same reason the ten kilometres of air before the range took the stroke for a sun, and so did the sky's share of the fog and the rain's lit air: they lie over
		// the mountains, not over the photographed deck behind them, and by night the range stood as a pale wall under dark clouds.
		const float Keeps = FMath::Min(Borrowed->Intensity / Sun->Intensity, 1.f);
		Sun->SetVolumetricScatteringIntensity(Borrowed->BeamShare * Keeps);
		if (USkyAtmosphereComponent* Far = Borrowed->Air.Get())
		{
			Far->SetSkyAndAerialPerspectiveLuminanceFactor(Borrowed->AirFactor * Keeps);
		}
		if (UExponentialHeightFogComponent* Haze = Borrowed->Fog.Get())
		{
			Haze->SetSkyAtmosphereAmbientContributionColorScale(Borrowed->FogShare * Keeps);
		}
	}
	if (USkyLightComponent* Sky = SkyLight.Get())
	{
		// The deck's own light on the land and in the wet road; its new picture of the sky would come some frames late. With it what the borrowed light gave: by night a third of the land's.
		Sky->SetIntensity(Borrowed->SkyIntensity * (1.f + Of.Lent + 0.10f * Of.Deck * Now));
	}
}

void FGlpStorm::Rest()
{
	if (UInstancedStaticMeshComponent* Rods = Channel.Get(); Rods && Rods->GetOwner() && !Rods->GetOwner()->IsHidden())
	{
		Rods->GetOwner()->SetActorHiddenInGame(true);
	}
	if (!Borrowed.IsSet())
	{
		return;
	}
	if (AActor* Sky = Dome.Get())
	{
		UStaticMeshComponent* Ball = Sky->FindComponentByClass<UStaticMeshComponent>();
		if (UMaterialInstanceDynamic* Shown = Ball ? Cast<UMaterialInstanceDynamic>(Ball->GetMaterial(0)) : nullptr)
		{
			Shown->SetVectorParameterValue(TEXT("Flash"), FLinearColor(0.f, 0.f, 1.f, 0.f));
		}
	}
	if (UDirectionalLightComponent* Sun = Light.Get())
	{
		Sun->GetOwner()->SetActorRotation(Borrowed->Rotation);
		Sun->SetIntensity(Borrowed->Intensity);
		Sun->SetLightSourceAngle(Borrowed->SourceAngle);
		Sun->SetVolumetricScatteringIntensity(Borrowed->BeamShare);
		Sun->SetLightColor(Borrowed->Colour);
	}
	if (USkyAtmosphereComponent* Far = Borrowed->Air.Get())
	{
		Far->SetSkyAndAerialPerspectiveLuminanceFactor(Borrowed->AirFactor);
	}
	if (UExponentialHeightFogComponent* Haze = Borrowed->Fog.Get())
	{
		Haze->SetSkyAtmosphereAmbientContributionColorScale(Borrowed->FogShare);
	}
	if (USkyLightComponent* Sky = SkyLight.Get())
	{
		Sky->SetIntensity(Borrowed->SkyIntensity);
	}
	Borrowed.Reset();
}
