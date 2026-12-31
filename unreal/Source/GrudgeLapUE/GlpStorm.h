#pragma once

#include "CoreMinimal.h"
#include "GlpDaylight.h"

struct FGlpStrike;
class UDirectionalLightComponent;
class UExponentialHeightFogComponent;
class UInstancedStaticMeshComponent;
class USkyAtmosphereComponent;
class USkyLightComponent;

/**
 * What the eye has of the thunderstorm (ISTERLER T12): a stroke's channel from the deck to the ground, its light on the land with shadows of its own, and the deck lit from within
 * about it. When and where a stroke falls is the sound's to say (FGlpWorldSound::NextStroke), so the flash and its thunder belong together.
 *
 * For a third of a second the stroke borrows the hour's directional light, which under a deck of rain casts no shadow anybody misses: a second shadowed light would want its own shadow
 * maps and shaders, and the first flash of a run would stall on them. The light it gave, a tenth of the land's by day and a third of it by night, comes from the sky's light meanwhile.
 */
class FGlpStorm
{
public:
	/** Stroke: the storm's present or next one, null without a storm or on a stopped clock. Seconds: until it falls, below nought since it fell. */
	void Update(UWorld* World, const FTransform& Eye, const FGlpStrike* Stroke, float Seconds, float DeltaSeconds, const FGlpMoment& Moment);

	/** Gives back what was borrowed and puts the channel out: before the hour's look is set, and when the storm is over. */
	void Rest();

	/** The hour's light is a stroke's for the moment. */
	bool Holds() const { return Borrowed.IsSet(); }

	/** -GlpStroke=<metres>,<degrees right of the view>,<s since it fell>: one stroke held at that instant, for pictures. */
	void ReadSwitches();

private:
	struct FReturn { float At, Power; };
	struct FBorrowed
	{
		FRotator Rotation = FRotator::ZeroRotator;
		float Intensity = 0.f, SourceAngle = 0.f, SkyIntensity = 0.f, BeamShare = 1.f;
		FLinearColor Colour = FLinearColor::White, AirFactor = FLinearColor::White, FogShare = FLinearColor::White;
		TWeakObjectPtr<USkyAtmosphereComponent> Air;
		TWeakObjectPtr<UExponentialHeightFogComponent> Fog;
	};

	void Lay(const FGlpStrike& Stroke, const FVector& Eye);
	/** The stroke's light from one instant to another, seconds since it fell: 1 is the first return stroke's peak. */
	float Mean(float From, float To) const;
	void Find(UWorld* World);

	TWeakObjectPtr<UInstancedStaticMeshComponent> Channel;
	TWeakObjectPtr<UDirectionalLightComponent> Light;
	TWeakObjectPtr<USkyLightComponent> SkyLight;
	TWeakObjectPtr<AActor> Dome;
	TOptional<FBorrowed> Borrowed;
	float AirGain = 1.f;             // what the light needs above its lux on the land, for the air it does not come through
	TArray<FReturn> Returns;
	TArray<float> Shares;            // each piece's share of the channel's light
	int32 Trunk = 0;                 // the first pieces are the trunk's, the rest its branches'
	bool bBranchesOut = false;
	float Ends = 0.f;                // s after it fell that it is over
	double Laid = -1.0;              // the stroke whose channel is laid: its time
	FVector Middle = FVector::ZeroVector;
	TOptional<FVector> Held;
	TOptional<float> HeldAzimuth;
};
