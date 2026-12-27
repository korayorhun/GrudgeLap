#include "GlpCarShade.h"

#include "Components/DecalComponent.h"
#include "Engine/DecalActor.h"
#include "EngineUtils.h"
#include "GameFramework/Actor.h"
#include "Materials/MaterialInstanceDynamic.h"

namespace
{
	/** Metres round the car's box in which the shade runs out, and above and below the ground it still lies on. */
	constexpr float ShadeMargin = 1.5f;
	constexpr float ShadeDepth = 0.45f;

	/** The cars' materials, for the hour's share of the sky; those of a level that has gone fall out by themselves. */
	TArray<TWeakObjectPtr<UMaterialInstanceDynamic>> ShadeMaterials;
	float ShadeSkyShare = 1.f;
}

void FGlpCarShade::Lay(AActor& Root, const FBox& Body, float Ground, TConstArrayView<FTransform> Hubs)
{
	UMaterialInterface* const Material = LoadObject<UMaterialInterface>(nullptr, TEXT("/Game/World/CarShade/Materials/M_CarShade.M_CarShade"), nullptr, LOAD_NoWarn | LOAD_Quiet);
	if (!Material || Hubs.Num() != 4 || Card.IsValid())
	{
		return;
	}
	const FVector Middle = Body.GetCenter();
	const float HalfLength = static_cast<float>(Body.GetExtent().Y) * 0.01f;
	const float Track = static_cast<float>(FMath::Abs(Hubs[1].GetLocation().X - Hubs[0].GetLocation().X)) * 0.005f;
	// The box has the door mirrors in it: the body is as wide as its tyres stand.
	const float HalfWidth = FMath::Min(Track + 0.14f, static_cast<float>(Body.GetExtent().X) * 0.01f);
	const float Low = FMath::Clamp((static_cast<float>(Body.Min.Z) - Ground) * 0.01f + 0.02f, 0.10f, 0.32f);
	const float High = (static_cast<float>(Body.Max.Z) - Ground) * 0.0065f;
	const float Radius = FMath::Clamp((static_cast<float>(Hubs[2].GetLocation().Z) - Ground) * 0.01f, 0.24f, 0.45f);
	const auto Ahead = [&Middle, Hubs](int32 A, int32 B) { return static_cast<float>(Middle.Y - (Hubs[A].GetLocation().Y + Hubs[B].GetLocation().Y) * 0.5) * 0.01f; };

	UMaterialInstanceDynamic* const Own = UMaterialInstanceDynamic::Create(Material, &Root);
	Own->SetVectorParameterValue(TEXT("Box"), FLinearColor(HalfLength + ShadeMargin, HalfWidth + ShadeMargin, 0.f, 0.f));
	Own->SetVectorParameterValue(TEXT("Body"), FLinearColor(HalfWidth, HalfLength, Low, FMath::Max(High, Low + 0.2f)));
	Own->SetVectorParameterValue(TEXT("Axles"), FLinearColor(Track, Ahead(0, 1), Ahead(2, 3), Radius));
	Own->SetScalarParameterValue(TEXT("Strength"), ShadeSkyShare);
	ShadeMaterials.RemoveAll([](const TWeakObjectPtr<UMaterialInstanceDynamic>& Old) { return !Old.IsValid(); });
	ShadeMaterials.Add(Own);

	UDecalComponent* const Made = NewObject<UDecalComponent>(&Root, TEXT("GlpCarShade"));
	Made->SetDecalMaterial(Own);
	Made->DecalSize = FVector(ShadeDepth, HalfWidth + ShadeMargin, HalfLength + ShadeMargin) * 100.0;
	Made->SetFadeScreenSize(0.f);
	Made->SetSortOrder(-10);      // under the splinters, the oil and the lettering of the road's own decals
	Made->SetupAttachment(Root.GetRootComponent());
	// It looks down, with its own Z towards the nose and its Y to the right.
	Made->SetRelativeLocationAndRotation(FVector(Middle.X, Middle.Y, Ground), FRotationMatrix::MakeFromXZ(FVector(0.0, 0.0, -1.0), FVector(0.0, -1.0, 0.0)).ToQuat());
	Root.AddInstanceComponent(Made);
	Made->RegisterComponent();
	Card = Made;
	bShown = true;
}

void FGlpCarShade::Adopt(UWorld& World)
{
	for (TActorIterator<ADecalActor> It(&World); It; ++It)
	{
		if (UDecalComponent* const Parked = It->ActorHasTag(TEXT("GLP.CarShade")) ? It->GetDecal() : nullptr)
		{
			if (UMaterialInstanceDynamic* const Own = Parked->CreateDynamicMaterialInstance())
			{
				Own->SetScalarParameterValue(TEXT("Strength"), ShadeSkyShare);
				ShadeMaterials.Add(Own);
			}
		}
	}
}

void FGlpCarShade::Show(bool bStands)
{
	if (bStands != bShown && Card.IsValid())
	{
		bShown = bStands;
		Card->SetVisibility(bStands);
	}
}

void FGlpCarShade::SetSkyShare(float Share)
{
	ShadeSkyShare = Share;
	for (const TWeakObjectPtr<UMaterialInstanceDynamic>& Own : ShadeMaterials)
	{
		if (Own.IsValid())
		{
			Own->SetScalarParameterValue(TEXT("Strength"), Share);
		}
	}
}
