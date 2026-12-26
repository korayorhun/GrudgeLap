#pragma once

#include "CoreMinimal.h"
#include "Math/RandomStream.h"

class AActor;
class UInstancedStaticMeshComponent;
class UStaticMeshComponent;

/**
 * The birds (Scripts/world/birds.py): swallows and blackbirds in rows on the power line, ravens on its poles and beside the road, which go up when the car comes near and sit there again when it is
 * long gone; now and then a raven or two that cross the road ahead; hawks that circle over the plain.
 *
 * Nothing of the simulation knows of them and nothing hits them: they are seen, small, against the sky and the land. The level holds them: what sits as the instances of the actors tagged
 * GLP.Perch.<kind>, what flies as hidden actors tagged GLP.Bird.<kind>, whose wings the material beats (shaders/bird.hlsl) by three numbers of the component. A level without them is a level without birds.
 */
class FGlpBirds
{
public:
	explicit FGlpBirds(AActor* InOwner);

	/** A new credit: some of the flocks sit there today, others are elsewhere, and nobody flies. By night all of them sleep; hawks want a dry day. */
	void Begin(bool bDay, bool bDry);

	/** The car's place and velocity (cm, cm/s), the camera's place and view. bStartle: whether the car is really there, not a recording of it. */
	void Tick(float DeltaSeconds, const FVector& Car, const FVector& Velocity, const FVector& Eye, const FVector& Look, bool bStartle);

private:
	enum EKind : uint8 { Swallow, Blackbird, Raven, Hawk, Kinds };

	struct FSeat
	{
		FTransform Rest;               // the instance, in its component's frame, which is the world's
		int32 Flock = 0;
		bool bTaken = false;
		float Due = -1.f;              // seconds until it sets off; below nothing: it does not
	};
	struct FFlock
	{
		FVector Middle = FVector::ZeroVector;
		int32 First = 0, Count = 0;
		bool bHere = false, bUp = false;
		float Since = 0.f;             // since it went up
		float Nerve = 1.f, Swirl = 0.f;
	};
	struct FPerch
	{
		TWeakObjectPtr<UInstancedStaticMeshComponent> Rows;
		TArray<FSeat> Seats;
		TArray<FFlock> Flocks;
	};
	struct FFlyer
	{
		TWeakObjectPtr<AActor> Actor;
		TWeakObjectPtr<UStaticMeshComponent> Mesh;
		bool bUp = false;
		FVector Place = FVector::ZeroVector, Velocity = FVector::ZeroVector;
		double Beat = 0.0;             // the wings' phase
		float Rate = 7.f;              // beats a second
		float Effort = 1.f;            // 1 beating, 0 gliding, eased
		bool bBeats = true;
		float Turn = 0.f;              // seconds until it changes between the two
		float Age = 0.f, Bank = 0.f;
		float Heading = 0.f, Swirl = 0.f, Climb = 0.f, Level = 0.f, Speed = 0.f;
		bool bCrosses = false;
	};

	void Seat(FPerch& Perch, int32 Index, bool bThere) const;
	FFlyer* Free(EKind Kind);
	void Launch(EKind Kind, const FVector& From, const FVector& Car, float Swirl);
	void Fly(EKind Kind, FFlyer& Bird, float DeltaSeconds, const FVector& Eye, const FVector& Look);
	void Soar(FFlyer& Bird, int32 Index, float DeltaSeconds, const FVector& Eye, const FVector& Look);
	void Show(EKind Kind, FFlyer& Bird, const FVector& Side) const;
	static void Hide(FFlyer& Bird);

	FPerch Perches[Kinds];
	TArray<FFlyer> Flyers[Kinds];
	FRandomStream Random;
	bool bAwake = false, bSoars = false;
	float CrossIn = 20.f;              // seconds until a raven crosses the road
	FVector Thermal = FVector::ZeroVector;
	double Round = 0.0;                // the hawks' way round it, radians
	bool bPlaced = false;
};
