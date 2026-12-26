#include "GlpBirds.h"

#include "Components/InstancedStaticMeshComponent.h"
#include "Components/StaticMeshComponent.h"
#include "EngineUtils.h"
#include "GameFramework/Actor.h"
#include "Misc/App.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"

DEFINE_LOG_CATEGORY_STATIC(LogGlpBirds, Log, All);

namespace
{
	const TCHAR* const KindNames[] = { TEXT("swallow"), TEXT("blackbird"), TEXT("raven"), TEXT("hawk") };
	/** The speed they fly at, cm/s, and the beats a second. */
	constexpr float Speeds[] = { 1050.f, 1150.f, 1100.f, 950.f }, Beats[] = { 7.2f, 6.6f, 4.1f, 2.9f };
	/** How far the arm and the hand swing, radians. */
	constexpr float ArmSwing[] = { 0.80f, 0.74f, 0.58f, 0.42f }, HandSwing[] = { 0.45f, 0.46f, 0.42f, 0.30f };
	/** How the wings are held in a glide: the arm, the hand, the hand drawn back. */
	const FVector3f Held[] = { FVector3f(0.06f, -0.12f, 0.30f), FVector3f(0.02f, -0.10f, 0.75f), FVector3f(0.10f, -0.06f, 0.16f), FVector3f(0.13f, 0.04f, 0.04f) };
	constexpr double FlockWide = 1500.0;   // cm: places nearer to a flock's first one than this belong to it
}

FGlpBirds::FGlpBirds(AActor* InOwner)
	: Random(FApp::IsUnattended() ? 97 : static_cast<int32>(FPlatformTime::Cycles()))
{
	// An automated run has the same birds at the same places every time, as it has the same puffs and the same rain: its pictures are laid beside another run's. -GlpBirds=<number>: others.
	if (int32 Seed = 0; FParse::Value(FCommandLine::Get(), TEXT("GlpBirds="), Seed))
	{
		Random.Initialize(Seed);
	}
	for (TActorIterator<AActor> Actor(InOwner->GetWorld()); Actor; ++Actor)
	{
		for (int32 Kind = 0; Kind < Kinds; Kind++)
		{
			if (Actor->ActorHasTag(*FString::Printf(TEXT("GLP.Perch.%s"), KindNames[Kind])))
			{
				Perches[Kind].Rows = Actor->FindComponentByClass<UInstancedStaticMeshComponent>();
			}
			else if (Actor->ActorHasTag(*FString::Printf(TEXT("GLP.Bird.%s"), KindNames[Kind])))
			{
				FFlyer& Bird = Flyers[Kind].AddDefaulted_GetRef();
				Bird.Actor = *Actor;
				Bird.Mesh = Actor->FindComponentByClass<UStaticMeshComponent>();
				Actor->SetActorHiddenInGame(true);
			}
		}
	}
	for (FPerch& Perch : Perches)
	{
		const UInstancedStaticMeshComponent* Rows = Perch.Rows.Get();
		for (int32 i = 0; Rows && i < Rows->GetInstanceCount(); i++)
		{
			FSeat& Seat = Perch.Seats.AddDefaulted_GetRef();
			Rows->GetInstanceTransform(i, Seat.Rest);
			const FVector Place = Seat.Rest.GetLocation();
			if (Perch.Flocks.IsEmpty() || FVector::Dist(Perch.Flocks.Last().Middle, Place) > FlockWide)
			{
				Perch.Flocks.AddDefaulted_GetRef().Middle = Place;
				Perch.Flocks.Last().First = i;
			}
			Seat.Flock = Perch.Flocks.Num() - 1;
			Perch.Flocks.Last().Count++;
		}
	}
	UE_LOG(LogGlpBirds, Log, TEXT("birds: places for %d swallows in %d flocks, %d blackbirds in %d, %d ravens in %d; %d hawks"), Perches[Swallow].Seats.Num(), Perches[Swallow].Flocks.Num(),
		Perches[Blackbird].Seats.Num(), Perches[Blackbird].Flocks.Num(), Perches[Raven].Seats.Num(), Perches[Raven].Flocks.Num(), Flyers[Hawk].Num());
}

void FGlpBirds::Seat(FPerch& Perch, int32 Index, bool bThere) const
{
	if (UInstancedStaticMeshComponent* Rows = Perch.Rows.Get())
	{
		FTransform Rest = Perch.Seats[Index].Rest;
		if (!bThere)
		{
			Rest.SetScale3D(FVector::ZeroVector);
		}
		Rows->UpdateInstanceTransform(Index, Rest, false, true, true);
	}
}

void FGlpBirds::Begin(bool bDay, bool bDry)
{
	if (FApp::IsUnattended())
	{
		// The hawks draw from the stream by the clock: without this a run's second game has other birds than the same game of another run.
		Random.Reset();
	}
	bAwake = bDay;
	bSoars = bDay && bDry;
	bPlaced = false;
	CrossIn = Random.FRandRange(6.f, 25.f);
	for (TArray<FFlyer>& Kind : Flyers)
	{
		for (FFlyer& Bird : Kind)
		{
			Hide(Bird);
		}
	}
	for (int32 Kind = 0; Kind < Kinds; Kind++)
	{
		FPerch& Perch = Perches[Kind];
		for (FFlock& Flock : Perch.Flocks)
		{
			Flock.bHere = bDay && Random.FRand() < (Kind == Raven ? 0.50f : 0.70f);
			Flock.bUp = false;
			Flock.Nerve = Random.FRandRange(0.75f, 1.35f);
		}
		for (int32 i = 0; i < Perch.Seats.Num(); i++)
		{
			FSeat& Place = Perch.Seats[i];
			Place.Due = -1.f;
			Place.bTaken = Perch.Flocks[Place.Flock].bHere && (Kind == Raven || Random.FRand() < 0.80f);
			Seat(Perch, i, Place.bTaken);
		}
	}
}

FGlpBirds::FFlyer* FGlpBirds::Free(EKind Kind)
{
	FFlyer* Oldest = nullptr;
	for (FFlyer& Bird : Flyers[Kind])
	{
		if (!Bird.bUp)
		{
			return &Bird;
		}
		if (!Oldest || Bird.Age > Oldest->Age)
		{
			Oldest = &Bird;
		}
	}
	return Oldest;
}

void FGlpBirds::Hide(FFlyer& Bird)
{
	Bird.bUp = false;
	if (AActor* Actor = Bird.Actor.Get())
	{
		Actor->SetActorHiddenInGame(true);
	}
}

void FGlpBirds::Launch(EKind Kind, const FVector& From, const FVector& Car, float Swirl)
{
	FFlyer* Bird = Free(Kind);
	if (!Bird)
	{
		return;
	}
	// Up, and away from the car, each by its own way.
	const FVector Away = (From - Car).GetSafeNormal2D();
	Bird->Heading = static_cast<float>(FMath::Atan2(Away.Y, Away.X)) + Random.FRandRange(-0.9f, 0.9f);
	Bird->Place = From;
	Bird->Speed = Speeds[Kind] * Random.FRandRange(0.85f, 1.2f);
	Bird->Velocity = FVector(FMath::Cos(Bird->Heading), FMath::Sin(Bird->Heading), 0.9) * 0.35 * Bird->Speed;
	Bird->Beat = Random.FRandRange(0.f, UE_TWO_PI);
	Bird->Rate = Beats[Kind] * Random.FRandRange(0.9f, 1.15f);
	Bird->Effort = 1.f;
	Bird->bBeats = true;
	Bird->Turn = Random.FRandRange(1.2f, 2.2f);
	Bird->Age = Bird->Bank = 0.f;
	Bird->Swirl = Swirl * Random.FRandRange(0.7f, 1.3f);
	Bird->Level = static_cast<float>(From.Z) + Random.FRandRange(250.f, Kind == Raven ? 1100.f : 1700.f);
	Bird->bCrosses = false;
	Bird->bUp = true;
}

void FGlpBirds::Show(EKind Kind, FFlyer& Bird, const FVector& Side) const
{
	AActor* Actor = Bird.Actor.Get();
	UStaticMeshComponent* Mesh = Bird.Mesh.Get();
	if (!Actor || !Mesh)
	{
		return;
	}
	const float Phase = static_cast<float>(FMath::Fmod(Bird.Beat, static_cast<double>(UE_TWO_PI)));
	const float Rising = 0.5f + 0.5f * FMath::Cos(Phase);   // the wings go up: the hand is drawn in
	Mesh->SetCustomPrimitiveDataFloat(0, Held[Kind].X + Bird.Effort * (0.10f + ArmSwing[Kind] * FMath::Sin(Phase)));
	Mesh->SetCustomPrimitiveDataFloat(1, Held[Kind].Y + Bird.Effort * HandSwing[Kind] * FMath::Sin(Phase - 1.15f));
	Mesh->SetCustomPrimitiveDataFloat(2, Held[Kind].Z + Bird.Effort * 0.42f * Rising);
	const FVector Up = FVector::UpVector * FMath::Cos(Bird.Bank) + Side * FMath::Sin(Bird.Bank);
	Actor->SetActorLocationAndRotation(Bird.Place, FRotationMatrix::MakeFromXZ(Bird.Velocity.GetSafeNormal(), Up).ToQuat(), false, nullptr, ETeleportType::None);
	if (Actor->IsHidden())
	{
		Actor->SetActorHiddenInGame(false);
	}
}

void FGlpBirds::Fly(EKind Kind, FFlyer& Bird, float DeltaSeconds, const FVector& Eye, const FVector& Look)
{
	Bird.Age += DeltaSeconds;
	Bird.Turn -= DeltaSeconds;
	if (Bird.Turn <= 0.f)
	{
		// Swallows shoot along between short runs of beats, blackbirds fall a little with closed wings; a raven rows on and rarely rests.
		Bird.bBeats = !Bird.bBeats;
		Bird.Turn = Kind != Raven ? (Bird.bBeats ? Random.FRandRange(0.35f, 1.1f) : Random.FRandRange(0.2f, Kind == Swallow ? 0.75f : 0.35f)) : (Bird.bBeats ? Random.FRandRange(2.5f, 7.f) : Random.FRandRange(0.4f, 1.1f));
	}
	Bird.Effort = FMath::FInterpTo(Bird.Effort, Bird.bBeats ? 1.f : 0.f, DeltaSeconds, 9.f);
	Bird.Beat += UE_TWO_PI * Bird.Rate * DeltaSeconds;

	// After the first fright they come round together; one that crosses the land holds its way.
	const float Together = Bird.bCrosses ? 0.f : Bird.Swirl * FMath::SmoothStep(1.0f, 3.0f, Bird.Age);
	const float Wander = (Bird.bCrosses ? 0.10f : 0.55f) * FMath::Sin(Bird.Age * 1.3f + Bird.Rate * 9.f) + (Bird.bCrosses ? 0.f : 0.35f) * FMath::Sin(Bird.Age * 2.9f + Bird.Rate * 23.f);
	const float Turning = Together + Wander;
	Bird.Heading += Turning * DeltaSeconds;
	const float Rise = FMath::Clamp((Bird.Level - static_cast<float>(Bird.Place.Z)) / 600.f, -0.45f, 0.85f) + (Kind != Raven ? 0.16f * FMath::Sin(Bird.Age * 2.1f + Bird.Rate * 5.f) : 0.03f * FMath::Sin(Bird.Age * 0.9f));
	const FVector Wish = FVector(FMath::Cos(Bird.Heading), FMath::Sin(Bird.Heading), Rise) * Bird.Speed;
	Bird.Velocity += (Wish - Bird.Velocity) * (1.0 - FMath::Exp(-DeltaSeconds * 2.4f));
	Bird.Place += Bird.Velocity * DeltaSeconds;
	Bird.Bank = FMath::FInterpTo(Bird.Bank, FMath::Clamp(FMath::Atan(Turning * Bird.Speed / 981.f), -1.1f, 1.1f), DeltaSeconds, 5.f);

	const FVector To = Bird.Place - Eye;
	const double Far = To.Size();
	const bool bSeen = (To | Look) > 0.55 * Far;
	if (Bird.Age > (bSeen ? 40.f : 6.f) || Far > (Kind == Swallow ? 16000.0 : Kind == Blackbird ? 22000.0 : 52000.0) && Bird.Age > 6.f)
	{
		Hide(Bird);
		return;
	}
	Show(Kind, Bird, FVector(-Bird.Velocity.Y, Bird.Velocity.X, 0.0).GetSafeNormal());
}

void FGlpBirds::Soar(FFlyer& Bird, int32 Index, float DeltaSeconds, const FVector& Eye, const FVector& Look)
{
	constexpr double Wide[] = { 3900.0, 3200.0 };
	Bird.Age += DeltaSeconds;
	Bird.Turn -= DeltaSeconds;
	if (Bird.Turn <= 0.f)
	{
		Bird.bBeats = !Bird.bBeats;
		Bird.Turn = Bird.bBeats ? Random.FRandRange(0.9f, 1.6f) : Random.FRandRange(9.f, 26.f);
	}
	Bird.Effort = FMath::FInterpTo(Bird.Effort, Bird.bBeats ? 1.f : 0.f, DeltaSeconds, 4.f);
	Bird.Beat += UE_TWO_PI * Bird.Rate * DeltaSeconds;
	const double Radius = Wide[Index % UE_ARRAY_COUNT(Wide)] * (1.0 + 0.10 * FMath::Sin(Bird.Age * 0.13f + Index));
	const double Angle = Round * (Index % 2 ? 1.17 : 1.0) + Index * 2.6;
	Bird.Place = Thermal + FVector(FMath::Cos(Angle) * Radius, FMath::Sin(Angle) * Radius, Index * 1400.0 + 260.0 * FMath::Sin(Bird.Age * 0.09f + Index * 2.f));
	Bird.Velocity = FVector(-FMath::Sin(Angle), FMath::Cos(Angle), 0.02 + 0.03 * FMath::Sin(Bird.Age * 0.4f)) * Speeds[Hawk];
	// It feels its way round: the bank is never quite still.
	Bird.Bank = 0.24f + 0.07f * FMath::Sin(Bird.Age * 0.77f + Index) + 0.03f * FMath::Sin(Bird.Age * 2.3f);
	Bird.bUp = true;
	Show(Hawk, Bird, FVector(-FMath::Cos(Angle), -FMath::Sin(Angle), 0.0));
}

void FGlpBirds::Tick(float DeltaSeconds, const FVector& Car, const FVector& Velocity, const FVector& Eye, const FVector& Look, bool bStartle)
{
	if (!bAwake || DeltaSeconds <= 0.f)
	{
		return;
	}
	DeltaSeconds = FMath::Min(DeltaSeconds, 0.1f);
	for (int32 Kind = 0; Kind < Kinds; Kind++)
	{
		FPerch& Perch = Perches[Kind];
		for (FFlock& Flock : Perch.Flocks)
		{
			if (!Flock.bHere)
			{
				continue;
			}
			const double Far = FVector::Dist2D(Flock.Middle, Car);
			if (!Flock.bUp)
			{
				// They bear a car that stands; before one that comes on they leave a good second, on the wire at the last moment.
				const double Closing = FMath::Max(Velocity | (Flock.Middle - Car).GetSafeNormal2D(), 0.0);
				if (!bStartle || (Far > 700.0 && (Closing < 300.0 || Far > (Kind == Raven ? 1200.0 + Closing * 1.25 : 1500.0 + Closing * 0.75) * Flock.Nerve)))
				{
					continue;
				}
				Flock.bUp = true;
				Flock.Since = 0.f;
				Flock.Swirl = (Random.FRand() < 0.5f ? -1.f : 1.f) * Random.FRandRange(0.35f, 0.75f);
				UE_LOG(LogGlpBirds, Log, TEXT("%ss go up at (%.0f, %.0f), %.0f m from the car"), KindNames[Kind], Flock.Middle.X / 100.0, -Flock.Middle.Y / 100.0, Far / 100.0);
				const float First = Random.FRandRange(0.f, 1.f);
				for (int32 i = Flock.First; i < Flock.First + Flock.Count; i++)
				{
					// The fright runs along the wire from where it began.
					const float Along = FMath::Abs(static_cast<float>(i - Flock.First) / FMath::Max(Flock.Count - 1, 1) - First);
					Perch.Seats[i].Due = Perch.Seats[i].bTaken ? 0.55f * Along + Random.FRandRange(0.f, 0.35f) : -1.f;
				}
			}
			Flock.Since += DeltaSeconds;
			for (int32 i = Flock.First; Flock.Since < 3.f && i < Flock.First + Flock.Count; i++)
			{
				FSeat& Place = Perch.Seats[i];
				if (Place.Due >= 0.f && (Place.Due -= DeltaSeconds) < 0.f)
				{
					Seat(Perch, i, false);
					Launch(static_cast<EKind>(Kind), Place.Rest.GetLocation(), Car, Flock.Swirl);
				}
			}
			if (Flock.Since > 25.f && Far > 30000.0)
			{
				Flock.bUp = false;
				for (int32 i = Flock.First; i < Flock.First + Flock.Count; i++)
				{
					Seat(Perch, i, Perch.Seats[i].bTaken);
				}
			}
		}
	}

	const FVector Ahead = Look.GetSafeNormal2D();
	if (bStartle && (CrossIn -= DeltaSeconds) < 0.f)
	{
		// One or two ravens from one side of the picture to the other, well ahead.
		CrossIn = Random.FRandRange(35.f, 75.f);
		const FVector Side = FVector(-Ahead.Y, Ahead.X, 0.0) * (Random.FRand() < 0.5f ? 1.0 : -1.0);
		const FVector From = Eye + Ahead * Random.FRandRange(13000.f, 19000.f) - Side * Random.FRandRange(15000.f, 19000.f);
		const float Heading = static_cast<float>(FMath::Atan2(Side.Y, Side.X)) + Random.FRandRange(-0.35f, 0.35f);
		for (int32 k = Random.RandRange(1, 2); k > 0; k--)
		{
			if (FFlyer* Bird = Free(Raven); Bird && !Bird->bUp)
			{
				Launch(Raven, From + FVector(Random.FRandRange(-600.f, 600.f), Random.FRandRange(-600.f, 600.f), Random.FRandRange(900.f, 1900.f)), Car, 0.f);
				Bird->Heading = Heading;
				Bird->Velocity = FVector(FMath::Cos(Heading), FMath::Sin(Heading), 0.0) * Bird->Speed;
				Bird->Level = static_cast<float>(Bird->Place.Z);
				Bird->bCrosses = true;
			}
		}
	}
	for (int32 Kind = 0; Kind < Hawk; Kind++)
	{
		for (FFlyer& Bird : Flyers[Kind])
		{
			if (Bird.bUp)
			{
				Fly(static_cast<EKind>(Kind), Bird, DeltaSeconds, Eye, Look);
			}
		}
	}
	if (bSoars && !Flyers[Hawk].IsEmpty())
	{
		// The rising air stands ahead of the car, off the road; left behind, it is found anew so far ahead that nobody sees the birds appear.
		const FVector To = Thermal - Eye;
		if (!bPlaced || (To.Size2D() > 45000.0 && (To | Look) < 0.3 * To.Size()))
		{
			const FVector Way = Ahead.RotateAngleAxis(Random.FRandRange(10.f, 30.f) * (Random.FRand() < 0.5f ? 1.f : -1.f), FVector::UpVector);
			Thermal = Eye + Way * (bPlaced ? Random.FRandRange(38000.f, 52000.f) : Random.FRandRange(16000.f, 30000.f)) + FVector(0.0, 0.0, Random.FRandRange(4500.f, 9000.f));
			Round = Random.FRandRange(0.f, UE_TWO_PI);
			bPlaced = true;
		}
		Thermal += FVector(70.0, 45.0, 0.0) * DeltaSeconds;
		Round += Speeds[Hawk] / 3700.0 * DeltaSeconds;
		for (int32 i = 0; i < Flyers[Hawk].Num(); i++)
		{
			Soar(Flyers[Hawk][i], i, DeltaSeconds, Eye, Look);
		}
	}
}
