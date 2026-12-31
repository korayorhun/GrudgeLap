#include "GlpMist.h"

#include "Components/LocalFogVolumeComponent.h"
#include "GameFramework/Actor.h"

namespace
{
	/** Metres: the middle to the east and to the south, the ground there, the ball's radius, how far up a third of the mist is left; and the mist's thickness at the ground, a metre. */
	struct FGlpMistBank
	{
		float East;
		float South;
		float Ground;
		float Radius;
		float Depth;
		float Thickness;
	};

	/** Printed by Scripts/world/mist.py, which knows the plan of the land. */
	constexpr FGlpMistBank MistBanks[] = {
		{ -836.f, -285.f, -0.48f, 130.f, 2.2f, 0.016f },
		{ -800.f, -70.f, -0.68f, 135.f, 2.0f, 0.015f },
		{ -790.f, 140.f, -0.04f, 140.f, 2.4f, 0.017f },
		{ -735.f, 350.f, 0.76f, 135.f, 2.0f, 0.015f },
		{ -640.f, 575.f, 0.82f, 150.f, 2.6f, 0.017f },
		{ -430.f, 665.f, 0.44f, 150.f, 2.2f, 0.006f },
		{ -160.f, 655.f, -0.25f, 145.f, 2.0f, 0.015f },
		{ 60.f, 650.f, 0.45f, 135.f, 2.4f, 0.016f },
		{ 300.f, 630.f, 0.20f, 150.f, 2.2f, 0.016f },
		{ 560.f, 610.f, 0.16f, 150.f, 2.0f, 0.015f },
		{ 705.f, -30.f, 0.39f, 125.f, 1.3f, 0.017f },
		{ 640.f, 120.f, 0.40f, 105.f, 1.0f, 0.003f },
		{ -420.f, 105.f, -0.24f, 120.f, 0.9f, 0.006f },
		{ 430.f, -150.f, 0.12f, 105.f, 0.9f, 0.014f },
		{ -35.f, -185.f, 0.49f, 95.f, 0.8f, 0.013f },
		{ -425.f, -225.f, -0.04f, 115.f, 1.1f, 0.016f },
		{ 60.f, -610.f, 1.99f, 125.f, 1.5f, 0.016f },
		{ -330.f, -690.f, 5.02f, 140.f, 1.4f, 0.015f },
		{ 180.f, 190.f, -0.13f, 110.f, 0.8f, 0.008f },
		{ -60.f, 420.f, -0.31f, 120.f, 1.1f, 0.006f },
	};

	/** The ball's own density: only so much that its rim is soft and everything within it is the height's mist. */
	constexpr float MistRim = 8.f;

	/** None within this many centimetres of the eye: a car that drives through a bank would carry a grey pane before it. */
	constexpr float MistStart = 2500.f;

	/** Water drops throw most of the light onwards: against the low sun the mist is gold, with the sun behind only a little paler than the field. */
	constexpr float MistOnwards = 0.55f;
}

void GlpMist::Lay(AActor& Keeper, float Thickness, const FLinearColor& Colour, const FLinearColor& Own)
{
	TArray<ULocalFogVolumeComponent*> Laid;
	Keeper.GetComponents(Laid);
	if (Laid.IsEmpty() && Thickness > 0.f)
	{
		for (const FGlpMistBank& Bank : MistBanks)
		{
			ULocalFogVolumeComponent* const Fog = NewObject<ULocalFogVolumeComponent>(&Keeper);
			Fog->SetUsingAbsoluteLocation(true);
			Fog->SetUsingAbsoluteRotation(true);
			Fog->SetUsingAbsoluteScale(true);
			Fog->SetWorldLocation(FVector(Bank.East, Bank.South, Bank.Ground) * 100.0);
			Fog->SetWorldScale3D(FVector(Bank.Radius * 100.0 / ULocalFogVolumeComponent::GetBaseVolumeSize()));
			Fog->RadialFogExtinction = MistRim;
			Fog->HeightFogFalloff = 100.f * Bank.Radius / Bank.Depth;   // a hundredth of this is what the renderer takes, over the ball's radius
			Fog->FogPhaseG = MistOnwards;
			Fog->FogStartDistance = MistStart;
			// The keeper's instance components are what the garbage collector sees.
			Keeper.AddInstanceComponent(Fog);
			Laid.Add(Fog);
		}
	}
	for (int32 i = 0; i < Laid.Num() && i < UE_ARRAY_COUNT(MistBanks); i++)
	{
		Laid[i]->HeightFogExtinction = MistBanks[i].Thickness * Thickness;
		Laid[i]->FogAlbedo = Colour;
		Laid[i]->FogEmissive = Own;
		Laid[i]->SetVisibility(Thickness > 0.f);
		if (!Laid[i]->IsRegistered())
		{
			Laid[i]->RegisterComponent();
		}
		else
		{
			Laid[i]->MarkRenderStateDirty();
		}
	}
}
