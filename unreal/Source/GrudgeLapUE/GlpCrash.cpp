#include "GlpCrash.h"

#include "Components/InstancedStaticMeshComponent.h"
#include "Components/PointLightComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "GameFramework/Actor.h"
#include "GlpCarView.h"
#include "GlpLibrary.h"
#include "GlpSpace.h"
#include "Kismet/KismetMaterialLibrary.h"
#include "Materials/MaterialInterface.h"
#include "Materials/MaterialParameterCollection.h"
#include "Misc/App.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"

DEFINE_LOG_CATEGORY_STATIC(LogGlpCrash, Log, All);

namespace
{
	constexpr double WreckSeconds = 2.0;          // the simulation's: the wreck slides on, then the replay
	constexpr double SlowRate = 0.35;             // of the first second after the blow
	constexpr double SlowSeconds = 1.0;
	constexpr double After = 2.0;                 // s of the recording after the blow that the replay shows
	constexpr float Gravity = 981.f;              // cm/s2
	constexpr int32 RingSize = 2400;              // a quarter of a minute at 150 frames a second
	constexpr int32 CardCount = 56;
	constexpr int32 SparkCount = 420;
	constexpr int32 ShardCount = 220;
	constexpr int32 CrumbCount = 420;
	// The wind the wheels' dust drifts in (AGlpGame::ThrowPuffs), as a speed smoke has taken on: cm/s.
	const FVector Wind(-150.0, -55.0, 0.0);

	bool Happened(const glp_state& State, int32 Event)
	{
		return (State.events & (1u << Event)) != 0;
	}

	FQuat SimQuat(const float Q[4]) { return FQuat(Q[0], Q[1], Q[2], Q[3]); }
	FVector SimVector(const float V[3]) { return FVector(V[0], V[1], V[2]); }
	/** The simulation's car frame (x right, y up, z forward) in the car's Unreal frame (x right, y back, z up). */
	FVector3f CarFrame(const FVector& V) { return FVector3f(static_cast<float>(V.X), static_cast<float>(-V.Z), static_cast<float>(V.Y)); }

	FTransform PoseOf(const FVector& Position, const FQuat& Turn)
	{
		const float Q[4] = { static_cast<float>(Turn.X), static_cast<float>(Turn.Y), static_cast<float>(Turn.Z), static_cast<float>(Turn.W) };
		return FTransform(GlpSpace::SimRotation(Q), GlpSpace::SimToUnreal(Position));
	}

	/** A glowing piece's luminance (cd/m2, Wien's law fitted between 1500 and 2400 K) and colour (linear, its strongest part 1). */
	float Glow(float Kelvin) { return 8.95e10f * FMath::Exp(-24347.f / FMath::Max(Kelvin, 600.f)); }
	FLinearColor GlowColour(float Kelvin)
	{
		const float T = FMath::Clamp((Kelvin - 1200.f) / 1200.f, 0.f, 1.f);
		return FLinearColor(1.f, FMath::Lerp(0.10f, 0.42f, T), FMath::Lerp(0.f, 0.06f, T * T));
	}

	bool Solid(int32 Kind)
	{
		return Kind == GLP_PROP_BARN || Kind == GLP_PROP_HOUSE || Kind == GLP_PROP_SHOP || Kind == GLP_PROP_HUT || Kind == GLP_PROP_TREE || Kind == GLP_PROP_TOWER || Kind == GLP_PROP_PUMP
			|| Kind == GLP_PROP_BARRIER || Kind == GLP_PROP_PIER || Kind == GLP_PROP_GATE;
	}

	UInstancedStaticMeshComponent* Swarm(AActor* Owner, const TCHAR* Name, UStaticMesh* Mesh, UMaterialInterface* Material, int32 Count, int32 Floats, bool bLit)
	{
		UInstancedStaticMeshComponent* Made = NewObject<UInstancedStaticMeshComponent>(Owner, Name);
		Made->SetStaticMesh(Mesh);
		if (Material)
		{
			Made->SetMaterial(0, Material);
		}
		Made->SetCastShadow(bLit);
		Made->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Made->bVisibleInRayTracing = false;
		Made->bVisibleInRealTimeSkyCaptures = false;
		Made->bVisibleInReflectionCaptures = false;
		Made->bAffectDynamicIndirectLighting = false;
		Made->bAffectDistanceFieldLighting = false;
		Made->SetUsingAbsoluteLocation(true);
		Made->SetUsingAbsoluteRotation(true);
		Made->SetUsingAbsoluteScale(true);
		Made->SetNumCustomDataFloats(Floats);
		Made->SetupAttachment(Owner->GetRootComponent());
		Made->RegisterComponent();
		Made->SetWorldTransform(FTransform::Identity);
		TArray<FTransform> None;
		None.Init(FTransform(FQuat::Identity, FVector::ZeroVector, FVector::ZeroVector), Count);
		Made->AddInstances(None, false, true);
		Made->SetVisibility(false);
		return Made;
	}
}

bool GlpCrashScene::On()
{
	static const bool bAsked = FParse::Param(FCommandLine::Get(), TEXT("GlpCrashScene"));
	return Ready || bAsked;
}

FGlpCrash::FGlpCrash(AActor* InOwner, const FGlpLibrary* InLibrary)
	: Owner(InOwner), Library(InLibrary)
{
	const TCHAR* Line = FCommandLine::Get();
	FParse::Value(Line, TEXT("GlpCrashAt="), CrashAt);
	FParse::Value(Line, TEXT("GlpKnockAt="), KnockAt);
	if (FString Text; FParse::Value(Line, TEXT("GlpBlow="), Text))
	{
		TArray<FString> Said;
		Text.ParseIntoArray(Said, TEXT(":"));
		const FString Kind = Said.IsEmpty() ? FString() : Said[0].ToLower();
		BlowKind = Kind == TEXT("wall") ? EGlpStruck::Wall : Kind == TEXT("car") ? EGlpStruck::Car : Kind == TEXT("corner") ? EGlpStruck::Corner : EGlpStruck::Trunk;
		BlowSpeed = Said.IsValidIndex(1) ? FCString::Atof(*Said[1]) : 20.f;
		BlowBearing = Said.IsValidIndex(2) ? FCString::Atof(*Said[2]) : 0.f;
	}
	Chance.Initialize(1989);
	Ring.SetNum(RingSize);
	LoadSheets();
}

FGlpCrash::~FGlpCrash()
{
	Metal.Leave();
}

void FGlpCrash::LoadSheets()
{
	AActor* Game = Owner.Get();
	if (!Game)
	{
		return;
	}
	auto Material = [](const TCHAR* Name) { return LoadObject<UMaterialInterface>(nullptr, *FString::Printf(TEXT("/Game/World/Crash/Materials/%s.%s"), Name, Name), nullptr, LOAD_NoWarn | LOAD_Quiet); };
	static const TCHAR* const SheetNames[Sheets] = { TEXT("MI_Crash_burst"), TEXT("MI_Crash_engine"), TEXT("MI_Crash_puff"), TEXT("MI_Crash_dirt"), TEXT("MI_Crash_steam") };
	int32 Found = 0;
	for (int32 i = 0; i < Sheets; i++)
	{
		FSheet& Sheet = Pictures[i];
		Sheet.Material.Reset(Material(SheetNames[i]));
		if (const UMaterialInterface* Made = Sheet.Material.Get())
		{
			auto Number = [Made](const TCHAR* Name, float Otherwise)
			{
				float Value = Otherwise;
				return Made->GetScalarParameterValue(FHashedMaterialParameterInfo(Name), Value) ? Value : Otherwise;
			};
			Sheet.Pictures = FMath::RoundToInt(Number(TEXT("Pictures"), 64.f));
			Sheet.Rate = Number(TEXT("Rate"), 30.f);
			Sheet.Wide = Number(TEXT("Wide"), 3.f);
			Sheet.Tall = Number(TEXT("Tall"), 3.f);
			Found++;
		}
	}
	bSheets = Found == Sheets;
	Collection.Reset(LoadObject<UMaterialParameterCollection>(nullptr, TEXT("/Game/World/Crash/Materials/MPC_Crash.MPC_Crash"), nullptr, LOAD_NoWarn | LOAD_Quiet));
	UStaticMesh* Plane = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Plane.Plane"));
	UStaticMesh* Cube = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cube.Cube"));
	UStaticMesh* Shard = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/World/Crash/Meshes/crash_bits/StaticMeshes/shard.shard"), nullptr, LOAD_NoWarn | LOAD_Quiet);
	SparkMesh.Reset(Swarm(Game, TEXT("CrashSparks"), Plane, Material(TEXT("M_CrashSpark")), SparkCount, 4, false));
	ShardMesh.Reset(Swarm(Game, TEXT("CrashShards"), Shard ? Shard : Cube, Material(TEXT("M_CrashBit")), ShardCount, 4, true));
	CrumbMesh.Reset(Swarm(Game, TEXT("CrashCrumbs"), Cube, Material(TEXT("M_CrashBit")), CrumbCount, 4, false));
	for (int32 i = 0; bSheets && i < CardCount; i++)
	{
		UStaticMeshComponent* Card = NewObject<UStaticMeshComponent>(Game, *FString::Printf(TEXT("CrashCard%d"), i));
		Card->SetStaticMesh(Plane);
		Card->SetCastShadow(false);
		Card->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Card->bVisibleInRayTracing = false;
		Card->bVisibleInRealTimeSkyCaptures = false;
		Card->bVisibleInReflectionCaptures = false;
		Card->bAffectDynamicIndirectLighting = false;
		Card->bAffectDistanceFieldLighting = false;
		Card->SetUsingAbsoluteLocation(true);
		Card->SetUsingAbsoluteRotation(true);
		Card->SetUsingAbsoluteScale(true);
		Card->SetVisibility(false);
		Card->SetupAttachment(Game->GetRootComponent());
		Card->RegisterComponent();
		Cards.Emplace(Card);
	}
	UPointLightComponent* Light = NewObject<UPointLightComponent>(Game, TEXT("CrashFire"));
	Light->SetIntensityUnits(ELightUnits::Candelas);
	Light->SetIntensity(0.f);
	Light->SetLightColor(FLinearColor(1.f, 0.40f, 0.10f));
	Light->SetAttenuationRadius(2600.f);
	Light->SetSourceRadius(35.f);
	Light->SetCastShadows(true);
	Light->SetVisibility(false);
	Light->SetUsingAbsoluteLocation(true);
	Light->SetupAttachment(Game->GetRootComponent());
	Light->RegisterComponent();
	FireLight.Reset(Light);
	UE_LOG(LogGlpCrash, Log, TEXT("%d of %d sheets of fire, smoke and dust%s"), Found, static_cast<int32>(Sheets), bSheets ? TEXT("") : TEXT(": this level's crash has none (Scripts/world/crash.py)"));
}

void FGlpCrash::Begin(glp_session InSession, int32 Car, FGlpCarView* InView, const glp_car_spec& InSpec)
{
	Session = InSession;
	View = InView;
	Spec = InSpec;
	Clear(true);
	Blows.Reset();
	Next = Held = 0;
	Clock = 0.0;
	Struck = -1.0;
	Replayed = 0;
	bWrecked = bReplays = bWasReplay = false;
	Gauge = KnockFlash = Dark = LastDamage = 0.f;
	Stand.Reset();
	Metal.TakeCar(View);
}

void FGlpCrash::End()
{
	Session = 0;
	bWrecked = bReplays = bWasReplay = false;
	Clear(true);
}

/** Takes what flies and burns out of the picture; bAll: the fire on the car and the broken lamps too. */
void FGlpCrash::Clear(bool bAll)
{
	Clouds.Reset();
	Sparks.Reset();
	Bits.Reset();
	for (const FPart& Part : Parts)
	{
		if (UStaticMeshComponent* Mesh = Part.Mesh.Get())
		{
			Mesh->DestroyComponent();
		}
	}
	Parts.Reset();
	FireAge = -1.f;
	Fire = FireLit = 0.f;
	SmokeDue = SteamDue = ScrapeDue = 0.f;
	if (bAll)
	{
		bLamps = false;
		bThrow = false;
	}
}

// ---- the recording ------------------------------------------------------------------------------------------

void FGlpCrash::Record(const glp_state& State, float DeltaSeconds)
{
	Clock += DeltaSeconds;
	if (Held > 0 && Clock - Ring[(Next + RingSize - 1) % RingSize].Time < 1.0 / 155.0 && !Happened(State, GLP_EVENT_CRASHED))
	{
		return;
	}
	FRecord& Frame = Ring[Next];
	Next = (Next + 1) % RingSize;
	Held = FMath::Min(Held + 1, RingSize);
	Frame.Time = Clock;
	Frame.Position = SimVector(State.position);
	Frame.Turn = SimQuat(State.orientation);
	Frame.Velocity = SimVector(State.velocity);
	Frame.Speed = State.speed;
	Frame.Steer = State.steer_angle;
	Frame.Damage = State.damage;
	Frame.Rpm = State.rpm;
	FMemory::Memcpy(Frame.Spin, State.wheel_spin, sizeof(Frame.Spin));
	FMemory::Memcpy(Frame.Travel, State.wheel_compression, sizeof(Frame.Travel));
	FMemory::Memcpy(Frame.Contact, State.wheel_contact, sizeof(Frame.Contact));
	Frame.bTrain = State.train_running != 0;
	auto Copy = [this, &Frame](int32 Kind, decltype(&glp_traffic) Ask)
	{
		TArray<glp_body>& Bodies = Frame.Bodies[Kind];
		Bodies.SetNum(FMath::Max(Bodies.Max(), 16), EAllowShrinking::No);
		int32 Count = Ask(Session, Bodies.GetData(), Bodies.Num());
		if (Count > Bodies.Num())
		{
			Bodies.SetNum(Count);
			Count = Ask(Session, Bodies.GetData(), Bodies.Num());
		}
		Bodies.SetNum(FMath::Max(Count, 0), EAllowShrinking::No);
	};
	Copy(Drones, Library->Traffic);
	Copy(Wagons, Library->Train);
	Copy(Herd, Library->Cows);
}

const FGlpCrash::FRecord* FGlpCrash::At(double Time, FRecord& Between) const
{
	if (Held == 0)
	{
		return nullptr;
	}
	auto Frame = [this](int32 Back) -> const FRecord& { return Ring[(Next + RingSize - 1 - Back) % RingSize]; };
	int32 Low = 0, High = Held - 1;       // back in time: Frame(Low) is later than Frame(High)
	if (Time >= Frame(0).Time)
	{
		Between = Frame(0);
		return &Between;
	}
	if (Time <= Frame(High).Time)
	{
		Between = Frame(High);
		return &Between;
	}
	while (High - Low > 1)
	{
		const int32 Middle = (Low + High) / 2;
		(Frame(Middle).Time > Time ? Low : High) = Middle;
	}
	const FRecord& A = Frame(High);
	const FRecord& B = Frame(Low);
	const double T = B.Time > A.Time ? (Time - A.Time) / (B.Time - A.Time) : 0.0;
	const float F = static_cast<float>(T);
	Between = A;
	Between.Time = Time;
	Between.Position = FMath::Lerp(A.Position, B.Position, T);
	Between.Turn = FQuat::Slerp(A.Turn, B.Turn, T);
	Between.Velocity = FMath::Lerp(A.Velocity, B.Velocity, T);
	Between.Speed = FMath::Lerp(A.Speed, B.Speed, F);
	Between.Steer = FMath::Lerp(A.Steer, B.Steer, F);
	Between.Rpm = FMath::Lerp(A.Rpm, B.Rpm, F);
	for (int32 i = 0; i < 4; i++)
	{
		Between.Spin[i] = FMath::Lerp(A.Spin[i], B.Spin[i], F);
		Between.Travel[i] = FMath::Lerp(A.Travel[i], B.Travel[i], F);
	}
	for (int32 Kind = 0; Kind < Kinds; Kind++)
	{
		for (int32 i = 0; i < Between.Bodies[Kind].Num() && i < B.Bodies[Kind].Num(); i++)
		{
			glp_body& Body = Between.Bodies[Kind][i];
			const glp_body& Later = B.Bodies[Kind][i];
			const FVector P = SimVector(Body.position), Q = SimVector(Later.position);
			if (FVector::DistSquared(P, Q) > 25.0)
			{
				continue;     // set down somewhere else between the two frames
			}
			const FVector R = FMath::Lerp(P, Q, T);
			const FQuat Turn = FQuat::Slerp(SimQuat(Body.orientation), SimQuat(Later.orientation), T);
			for (int32 Axis = 0; Axis < 3; Axis++)
			{
				Body.position[Axis] = static_cast<float>(R[Axis]);
			}
			Body.orientation[0] = static_cast<float>(Turn.X);
			Body.orientation[1] = static_cast<float>(Turn.Y);
			Body.orientation[2] = static_cast<float>(Turn.Z);
			Body.orientation[3] = static_cast<float>(Turn.W);
			Body.speed = FMath::Lerp(Body.speed, Later.speed, F);
		}
	}
	return &Between;
}

/** The recording's moment for the simulation's replay clock: Lead seconds up to the blow, the second after it slowly, then on. */
double FGlpCrash::Recorded(float ReplayTime) const
{
	const double P = FMath::Max(static_cast<double>(ReplayTime) - WreckSeconds, 0.0);
	const double First = Lead, Slow = SlowSeconds / SlowRate;
	return Struck + (P < First ? P - First : P < First + Slow ? (P - First) * SlowRate : FMath::Min(SlowSeconds + P - First - Slow, After));
}

void FGlpCrash::Fill(glp_state& State) const
{
	if (!bReplays || Held == 0)
	{
		return;
	}
	for (int32 i = 0; i < 3; i++)
	{
		State.position[i] = static_cast<float>(Now.Position[i]);
		State.velocity[i] = static_cast<float>(Now.Velocity[i]);
	}
	State.orientation[0] = static_cast<float>(Now.Turn.X);
	State.orientation[1] = static_cast<float>(Now.Turn.Y);
	State.orientation[2] = static_cast<float>(Now.Turn.Z);
	State.orientation[3] = static_cast<float>(Now.Turn.W);
	State.speed = Now.Speed;
	State.steer_angle = Now.Steer;
	State.rpm = Now.Rpm;
	State.damage = Now.Damage;
	State.train_running = Now.bTrain ? 1 : 0;
	FMemory::Memcpy(State.wheel_spin, Now.Spin, sizeof(Now.Spin));
	FMemory::Memcpy(State.wheel_compression, Now.Travel, sizeof(Now.Travel));
	FMemory::Memcpy(State.wheel_contact, Now.Contact, sizeof(Now.Contact));
}

bool FGlpCrash::Others(int32 Kind, TArray<glp_body>& Out, int32& Count) const
{
	if (!bReplays || Held == 0)
	{
		return false;
	}
	const TArray<glp_body>& Bodies = Now.Bodies[Kind];
	Count = Bodies.Num();
	Out.SetNum(FMath::Max(Out.Num(), Count));
	for (int32 i = 0; i < Count; i++)
	{
		Out[i] = Bodies[i];
	}
	return true;
}

FTransform FGlpCrash::CarNow() const
{
	return PoseOf(Now.Position, Now.Turn);
}

// ---- the blow -----------------------------------------------------------------------------------------------

/** Where the crash struck and which way it pushed: the simulation says only what kind of crash it was, but the car's velocity before and after it is known, and what stood there. */
FGlpBlow FGlpCrash::FindBlow(const glp_state& State) const
{
	const FRecord& Before = Held > 0 ? Ring[(Next + RingSize - 1) % RingSize] : Now;
	const FBox3f Body = Metal.Body().IsValid ? Metal.Body() : FBox3f(FVector3f(-85.f, -200.f, -40.f), FVector3f(85.f, 200.f, 90.f));
	const FQuat Turn = SimQuat(State.orientation);
	const FVector3f Way = CarFrame(Turn.UnrotateVector(Before.Velocity));
	const FVector3f Change = CarFrame(Turn.UnrotateVector(SimVector(State.velocity) - Before.Velocity));
	const float Fast = Way.Size();
	FGlpBlow Blow;
	Blow.bCrash = true;
	Blow.Seed = static_cast<uint32>(Clock * 1000.0) * 7u + 13u;
	Blow.Push = Change.Size() > 3.f ? Change.GetSafeNormal() : -Way.GetSafeNormal(UE_SMALL_NUMBER, FVector3f(0.f, -1.f, 0.f));
	Blow.Speed = FMath::Max(-(Way | Blow.Push), Change.Size() * 0.7f);
	float Across = 0.f;                  // where on the struck side
	bool bKnown = false;
	const FVector Here = SimVector(State.position);
	auto Local = [&](const FVector& Sim) { return CarFrame(Turn.UnrotateVector(Sim - Here)) * 100.f; };
	switch (State.last_crash)
	{
	case GLP_CRASH_HIT_TREE:
	case GLP_CRASH_HIT_BUILDING:
	{
		const bool bTree = State.last_crash == GLP_CRASH_HIT_TREE;
		TArray<glp_prop> Props;
		Props.SetNum(FMath::Max(Library->Props(Session, nullptr, 0), 1));
		const int32 Count = FMath::Min(Library->Props(Session, Props.GetData(), Props.Num()), Props.Num());
		double Best = 1e9;
		FVector Near = Here;
		for (int32 i = 0; i < Count; i++)
		{
			const glp_prop& Prop = Props[i];
			if (!Solid(Prop.kind) || (Prop.kind == GLP_PROP_TREE) != bTree)
			{
				continue;
			}
			// The nearest point of its box (a tree's trunk is its middle).
			const FVector Middle = SimVector(Prop.position);
			FVector Point = Middle;
			if (!bTree)
			{
				const FQuat Yaw(FVector::YAxisVector, FMath::DegreesToRadians(Prop.yaw_degrees));
				FVector Off = Yaw.UnrotateVector(Here - Middle);
				Off.X = FMath::Clamp(Off.X, -0.5 * Prop.size[0], 0.5 * Prop.size[0]);
				Off.Z = FMath::Clamp(Off.Z, -0.5 * Prop.size[2], 0.5 * Prop.size[2]);
				Point = Middle + Yaw.RotateVector(FVector(Off.X, 0.0, Off.Z));
			}
			const double Distance = FVector::Dist2D(FVector(Point.X, Point.Z, 0.0), FVector(Here.X, Here.Z, 0.0));
			if (Distance < Best)
			{
				Best = Distance;
				Near = Point;
			}
		}
		Blow.Struck = bTree ? EGlpStruck::Trunk : FMath::Abs(Blow.Push.X) < 0.45f || FMath::Abs(Blow.Push.Y) < 0.45f ? EGlpStruck::Wall : EGlpStruck::Corner;
		Blow.Depth = bTree ? FMath::Clamp(Blow.Speed * 2.3f, 12.f, 64.f) : FMath::Clamp(Blow.Speed * 1.7f, 8.f, 46.f);
		if (Best < 8.0)
		{
			const FVector3f At = Local(Near);
			Across = FMath::Abs(Blow.Push.Y) >= FMath::Abs(Blow.Push.X) ? At.X : At.Y;
			bKnown = bTree;
		}
		break;
	}
	case GLP_CRASH_HIT_TRAIN:
		Blow.Struck = EGlpStruck::Wall;
		Blow.Depth = 60.f;
		break;
	case GLP_CRASH_HIT_TRAFFIC:
	case GLP_CRASH_HIT_COW:
	{
		const bool bCow = State.last_crash == GLP_CRASH_HIT_COW;
		TArray<glp_body> Bodies;
		Bodies.SetNum(64);
		const int32 Count = FMath::Min((bCow ? Library->Cows : Library->Traffic)(Session, Bodies.GetData(), Bodies.Num()), Bodies.Num());
		double Best = 1e9;
		FVector3f At = FVector3f::ZeroVector;
		for (int32 i = 0; i < Count; i++)
		{
			if (const double Distance = FVector::Dist(SimVector(Bodies[i].position), Here); Distance < Best)
			{
				Best = Distance;
				At = Local(SimVector(Bodies[i].position));
			}
		}
		Blow.Struck = bCow ? EGlpStruck::Cow : EGlpStruck::Car;
		Blow.Depth = bCow ? FMath::Clamp(Blow.Speed * 1.1f, 6.f, 30.f) : FMath::Clamp(Blow.Speed * 1.7f, 8.f, 46.f);
		if (Best < 7.0)
		{
			// Half way between the two cars' middles: where they overlap.
			Across = 0.5f * (FMath::Abs(Blow.Push.Y) >= FMath::Abs(Blow.Push.X) ? At.X : At.Y);
			bKnown = true;
		}
		break;
	}
	case GLP_CRASH_ROLLED_OVER:
		Blow.Push = FVector3f(0.f, 0.12f, -1.f).GetSafeNormal();
		Blow.Point = FVector3f(0.f, 20.f, Body.Max.Z);
		Blow.Struck = EGlpStruck::Wall;
		Blow.Depth = 18.f;
		Blow.Speed = FMath::Max(Blow.Speed, 8.f);
		return Blow;
	default:
	{
		// Down on its nose (a jump, a bridge): the front corner takes it, pushed up and back.
		const float Fall = FMath::Max(-static_cast<float>(Before.Velocity.Y), Fast * 0.4f);
		Blow.Push = FVector3f(0.f, 1.f, 0.42f).GetSafeNormal();
		Blow.Point = FVector3f(0.f, Body.Min.Y, Body.Min.Z + 22.f);
		Blow.Struck = EGlpStruck::Wall;
		Blow.Depth = FMath::Clamp(Fall * 1.6f, 10.f, 40.f);
		Blow.Speed = Fall;
		return Blow;
	}
	}
	// A blow comes level: the ground's own push and the car's bounce are not part of it.
	Blow.Push.Z = 0.f;
	Blow.Push = Blow.Push.GetSafeNormal(UE_SMALL_NUMBER, FVector3f(0.f, 1.f, 0.f));
	const float Bumper = Body.Min.Z + 0.38f * (Body.Max.Z - Body.Min.Z);
	if (FMath::Abs(Blow.Push.Y) >= FMath::Abs(Blow.Push.X))
	{
		const float Side = bKnown ? Across : Blow.Push.X > 0.25f ? -45.f : Blow.Push.X < -0.25f ? 45.f : 0.f;
		Blow.Point = FVector3f(FMath::Clamp(Side, Body.Min.X * 0.8f, Body.Max.X * 0.8f), Blow.Push.Y > 0.f ? Body.Min.Y : Body.Max.Y, Bumper);
	}
	else
	{
		Blow.Point = FVector3f(Blow.Push.X > 0.f ? Body.Min.X : Body.Max.X, FMath::Clamp(Across, Body.Min.Y * 0.8f, Body.Max.Y * 0.8f), Bumper);
	}
	return Blow;
}

void FGlpCrash::Drive(glp_inputs& Controls, const glp_state& State, float InDriven)
{
	Driven = InDriven;
	const bool bCrash = CrashAt >= 0.f && Driven >= CrashAt;
	const bool bKnock = !bCrash && KnockAt >= 0.f && Driven >= KnockAt;
	if ((!bCrash && !bKnock) || BlowSpeed > 0.f || State.phase != GLP_PHASE_DRIVING)
	{
		return;
	}
	TArray<glp_prop> Props;
	Props.SetNum(FMath::Max(Library->Props(Session, nullptr, 0), 1));
	const int32 Count = FMath::Min(Library->Props(Session, Props.GetData(), Props.Num()), Props.Num());
	const FQuat Turn = SimQuat(State.orientation);
	const FVector Here = SimVector(State.position);
	double Best = 1e9, Angle = 0.0, Far = 0.0;
	int32 Kind = -1;
	for (int32 i = 0; i < Count; i++)
	{
		if (!Solid(Props[i].kind))
		{
			continue;
		}
		const FVector Off = Turn.UnrotateVector(SimVector(Props[i].position) - Here);
		const double Bearing = FMath::Atan2(Off.X, Off.Z), Distance = FMath::Sqrt(Off.X * Off.X + Off.Z * Off.Z);
		if (Off.Z < 4.0 || Distance > 260.0 || FMath::Abs(Off.Y) > 6.0 || FMath::Abs(Bearing) > 0.9)
		{
			continue;
		}
		if (const double Cost = Distance * (1.0 + 2.5 * FMath::Abs(Bearing)); Cost < Best)
		{
			Best = Cost;
			Angle = Bearing;
			Far = Distance;
			Kind = Props[i].kind;
		}
	}
	if (Kind < 0)
	{
		return;
	}
	if (!bTestTold)
	{
		bTestTold = true;
		UE_LOG(LogGlpCrash, Log, TEXT("the test takes the wheel at %.1f s: a prop of kind %d, %.0f m off, %.0f degrees to the right, at %.0f km/h"), Driven, Kind, Far, FMath::RadiansToDegrees(Angle), State.speed * 3.6f);
	}
	Controls.steer = FMath::Clamp(static_cast<float>(Angle) * 3.5f, -1.f, 1.f);
	const float Wanted = bCrash ? 24.f : 9.f;
	Controls.throttle = State.speed < Wanted ? 1.f : 0.f;
	Controls.brake = State.speed > Wanted + 4.f ? 0.8f : 0.f;
}

void FGlpCrash::Watch(const glp_state& State, float DeltaSeconds)
{
	if (!Session)
	{
		return;
	}
	const bool bReplay = State.phase == GLP_PHASE_REPLAY;
	KnockFlash = FMath::Max(KnockFlash - DeltaSeconds / 0.35f, 0.f);
	bWrecked = bReplay && State.replay_time < WreckSeconds;
	bReplays = bReplay && !bWrecked;
	const bool bStruckNow = Happened(State, GLP_EVENT_CRASHED);
	FGlpBlow Crash;
	if (bStruckNow)
	{
		Crash = FindBlow(State);
	}
	if (!bReplays && State.phase != GLP_PHASE_FINISHED && State.phase != GLP_PHASE_SELECT_TRANSMISSION)
	{
		Record(State, DeltaSeconds);
		At(Clock, Now);
	}
	CarVelocity = GlpSpace::SimToUnreal(Now.Velocity);
	if (bStruckNow)
	{
		Struck = Clock;
		Crash.Time = Clock;
		Lead = FMath::Min(8.f, static_cast<float>(Clock - Ring[(Next + RingSize - Held) % RingSize].Time));
		UE_LOG(LogGlpCrash, Log, TEXT("crash (reason %d) at %.1f m/s: struck at (%.0f, %.0f, %.0f) cm, pushed (%.2f, %.2f, %.2f), %.0f cm deep"), State.last_crash, Crash.Speed, Crash.Point.X, Crash.Point.Y, Crash.Point.Z,
			Crash.Push.X, Crash.Push.Y, Crash.Push.Z, Crash.Depth);
		CrashAt = -1.f;
		bThrow = true;
		ThrowPush = FVector3f(-Crash.Push.X, -Crash.Push.Z, -Crash.Push.Y);   // the head goes on as the car is held: Godot's frame, right, up, back
		ThrowSpeed = FMath::Max(Crash.Speed, 16.f);
		Blows.Add(Crash);
		Take(Crash, false);
	}
	else if (Happened(State, GLP_EVENT_KNOCKED) && !bReplay)
	{
		FGlpBlow Knock;
		Knock.Time = Clock;
		Knock.Point = CarFrame(SimVector(State.knock_point)) * 100.f;
		Knock.Push = -CarFrame(SimVector(State.knock_normal)).GetSafeNormal(UE_SMALL_NUMBER, FVector3f(0.f, -1.f, 0.f));
		Knock.Speed = State.knock_speed;
		Knock.Seed = static_cast<uint32>(Clock * 1000.0) * 7u + 5u;
		Knock.Struck = State.knock_kind == GLP_KNOCK_DRONE ? EGlpStruck::Car : State.knock_kind == GLP_KNOCK_COW ? EGlpStruck::Cow : EGlpStruck::Wall;
		if (State.knock_kind == GLP_KNOCK_SOLID && State.knock_index >= 0)
		{
			TArray<glp_prop> Props;
			Props.SetNum(FMath::Max(Library->Props(Session, nullptr, 0), 1));
			if (Library->Props(Session, Props.GetData(), Props.Num()) > State.knock_index)
			{
				const int32 Kind = Props[State.knock_index].kind;
				Knock.Struck = Kind == GLP_PROP_TREE ? EGlpStruck::Trunk : Kind == GLP_PROP_SIGNPOST || Kind == GLP_PROP_GATE || Kind == GLP_PROP_PIER ? EGlpStruck::Post : EGlpStruck::Wall;
			}
		}
		// A landing is the springs' and the sump's: nothing of it shows on the body.
		Knock.Depth = State.knock_kind == GLP_KNOCK_LANDING ? 0.f : FMath::Clamp(Knock.Speed * 1.15f, 1.f, 15.f);
		KnockFlash = FMath::Clamp(Knock.Speed / 10.f, 0.25f, 1.f);
		KnockAt = -1.f;
		UE_LOG(LogGlpCrash, Log, TEXT("knock (kind %d) at %.1f m/s, damage %.2f: struck at (%.0f, %.0f, %.0f) cm, pushed (%.2f, %.2f, %.2f)"), State.knock_kind, Knock.Speed, State.damage, Knock.Point.X, Knock.Point.Y, Knock.Point.Z,
			Knock.Push.X, Knock.Push.Y, Knock.Push.Z);
		// Along a rail the simulation knocks many times a second: a new dent now and then, sparks all the while.
		const FGlpBlow* Last = Blows.IsEmpty() ? nullptr : &Blows.Last();
		if (Knock.Depth < 1.5f || (Last && Clock - Last->Time < 0.35 && Knock.Speed < Last->Speed * 1.5f) || Blows.Num() > 40)
		{
			Knock.Depth = 0.f;
		}
		Blows.Add(Knock);
		Take(Knock, false);
	}
	if (const float At = CrashAt >= 0.f ? CrashAt : KnockAt; BlowSpeed > 0.f && !bBlowDone && At >= 0.f && Driven >= At && Metal.Ready())
	{
		// The test's own blow, the same every time.
		bBlowDone = true;
		const FBox3f Body = Metal.Body();
		const float Angle = FMath::DegreesToRadians(BlowBearing);
		FGlpBlow Test;
		Test.Time = Clock;
		Test.Seed = 4242u;
		Test.bCrash = CrashAt >= 0.f;
		Test.Speed = BlowSpeed;
		Test.Struck = BlowKind;
		Test.Push = FVector3f(-FMath::Sin(Angle), FMath::Cos(Angle), 0.f);
		const float Reach = FMath::Min(FMath::Abs(Test.Push.X) > 1e-3f ? Body.Max.X / FMath::Abs(Test.Push.X) : 1e9f, FMath::Abs(Test.Push.Y) > 1e-3f ? (Test.Push.Y > 0.f ? -Body.Min.Y : Body.Max.Y) / FMath::Abs(Test.Push.Y) : 1e9f);
		Test.Point = -Test.Push * Reach + FVector3f(0.f, 0.f, Body.Min.Z + 0.38f * (Body.Max.Z - Body.Min.Z));
		if (FMath::Abs(Test.Push.Y) > 0.9f)
		{
			Test.Point.X = 18.f;
		}
		Test.Depth = Test.bCrash ? FMath::Clamp(BlowSpeed * (BlowKind == EGlpStruck::Trunk ? 2.3f : 1.7f), 8.f, 64.f) : FMath::Clamp(BlowSpeed * 1.15f, 1.f, 15.f);
		Blows.Add(Test);
		Take(Test, false);
	}
	if (bReplays && Struck >= 0.0)
	{
		const double To = Recorded(State.replay_time);
		if (!bWasReplay || Shown > To + 0.5)
		{
			// The cut: the car as it was then, and nothing in the air.
			Clear(true);
			Shown = Struck - Lead;
			TArray<FGlpBlow> Old = Blows.FilterByPredicate([this](const FGlpBlow& Blow) { return Blow.Time <= Shown && Blow.Depth > 0.f; });
			Replayed = 0;
			while (Replayed < Blows.Num() && Blows[Replayed].Time <= Shown)
			{
				Replayed++;
			}
			Metal.Stand(MoveTemp(Old));
			Stand.Reset();
			bWatched = false;
		}
		Shown = To;
		At(Shown, Now);
		CarVelocity = GlpSpace::SimToUnreal(Now.Velocity);
		while (Replayed < Blows.Num() && Blows[Replayed].Time <= Shown)
		{
			Take(Blows[Replayed++], true);
		}
	}
	if (bWasReplay && !bReplay)
	{
		// Repaired and back on the road.
		Metal.Stand({});
		Clear(true);
		Blows.Reset();
		Next = Held = 0;
		Struck = -1.0;
		Replayed = 0;
		Stand.Reset();
	}
	// The cuts go through black, as a film's: a quarter of a second out, a quarter in.
	const float End = static_cast<float>(WreckSeconds + Lead + SlowSeconds / SlowRate + After - SlowSeconds);
	const float Cut = bWrecked ? static_cast<float>(WreckSeconds) - State.replay_time : bReplays ? FMath::Min(State.replay_time - static_cast<float>(WreckSeconds), FMath::Max(End - State.replay_time, 0.f)) : 1.f;
	Dark = bReplay ? 1.f - FMath::SmoothStep(0.f, 0.22f, Cut) : FMath::Max((bWasReplay ? 1.f : Dark) - DeltaSeconds / 0.3f, 0.f);
	bWasReplay = bReplay && (bReplays || bWasReplay);
	Gauge = State.damage;
	LastDamage = bReplays ? Now.Damage : State.damage;
}

void FGlpCrash::Take(const FGlpBlow& Blow, bool bAgain)
{
	Site = CarNow().TransformPosition(FVector(Blow.Point));
	const float Ground = View ? View->GroundZ() : -60.f;
	const FVector Foot = CarNow().TransformPosition(FVector(0.0, 0.0, Ground));
	DeckHeight = Foot.Z;
	if (Blow.Depth > 0.f)
	{
		// Fifteen metres a second stopped over half a metre of folding steel: seven hundredths of a second.
		Metal.Strike(Blow, Blow.bCrash ? 0.075f : 0.04f);
	}
	Play(Blow);
}

float FGlpCrash::Ev(float Hours) const
{
	// By a fire three metres high the ground has a few thousand lux: a night's exposure would show it white. The camera stops down within half a second, as an eye does.
	return FMath::Lerp(Hours, FMath::Max(Hours, 6.3f), FMath::SmoothStep(0.f, 1.f, FireLit));
}

bool FGlpCrash::TakeThrow(FVector3f& Push, float& Speed)
{
	if (!bThrow)
	{
		return false;
	}
	bThrow = false;
	Push = ThrowPush;
	Speed = ThrowSpeed;
	return true;
}

double FGlpCrash::Floor(const FVector& Point) const
{
	float Height = 0.f;
	double Ground = -1e9;
	if (Session && Library->GroundHeight(Session, static_cast<float>(Point.X * 0.01), static_cast<float>(-Point.Y * 0.01), &Height) == 0)
	{
		Ground = Height * 100.0;
	}
	// The ground's height is the land's: on a bridge the deck the car stood on is the floor, near it.
	if (DeckHeight > Ground + 100.0 && FVector::DistSquared2D(Point, Site) < FMath::Square(1200.0))
	{
		return DeckHeight;
	}
	return Ground;
}

// ---- what flies ---------------------------------------------------------------------------------------------

void FGlpCrash::Play(const FGlpBlow& Blow)
{
	Chance.Initialize(static_cast<int32>(Blow.Seed * 31u + 7u));
	const FTransform Car = CarNow();
	const FVector At = Car.TransformPosition(FVector(Blow.Point));
	const FVector Push = Car.TransformVectorNoScale(FVector(Blow.Push));
	// What flies goes on as the car did before the blow, not as it does after it.
	FRecord Before;
	const FVector Fast = this->At(Blow.Time - 0.03, Before) ? GlpSpace::SimToUnreal(Before.Velocity) : CarVelocity;
	const FVector Up = FVector::UpVector;
	if (!Blow.bCrash)
	{
		const bool bMetal = Blow.Struck != EGlpStruck::Cow;
		if (bMetal)
		{
			// Along what it scraped: the part of the car's way that lies in the struck face.
			const FVector Along = Fast - Push * (Fast | Push);
			ThrowSparks(At, Along * 0.5 - Push * 120.0, 160.f + Blow.Speed * 28.f, FMath::RoundToInt(FMath::GetMappedRangeValueClamped(FVector2f(2.f, 12.f), FVector2f(10.f, 90.f), Blow.Speed)), 0.55f);
		}
		if (Blow.Depth > 0.f)
		{
			const FVector3f Spread(14.f, 14.f, 10.f);
			ThrowBits(At, Spread, Fast * 0.6 - Push * 120.0, 220.f, FMath::RoundToInt(Blow.Speed * 1.4f), 0);
			ThrowParts(Blow, Car, Fast);
			if (Blow.Speed > 5.f)
			{
				FCloud Dust;
				Dust.Sheet = Dirt;
				Dust.Foot = FVector(At.X, At.Y, Floor(At));
				Dust.Velocity = Fast * 0.25;
				Dust.Drift = Wind * 0.5;
				Dust.Size = 0.22f + 0.02f * Blow.Speed;
				Dust.Life = 1.8f;
				Dust.Opacity = 0.5f;
				Dust.Tint = FLinearColor(0.42f, 0.36f, 0.28f);
				Dust.bFlip = Chance.FRand() < 0.5f;
				AddCloud(Dust);
			}
		}
		return;
	}
	const float Hard = FMath::Clamp(Blow.Speed / 25.f, 0.35f, 1.3f);
	const FVector Foot(At.X, At.Y, Floor(At));
	bLamps |= Blow.Push.Y > 0.5f;
	FireSeat = Metal.Moved(FVector3f(Blow.Point.X * 0.5f, Blow.Point.Y + Blow.Push.Y * 45.f, FMath::Max(Blow.Point.Z + 26.f, 14.f)));
	// Dust and soil thrown out low, away from the blow and to its sides.
	const FVector Side = FVector::CrossProduct(Up, Push).GetSafeNormal();
	for (int32 i = 0; i < 4; i++)
	{
		FCloud Dust;
		Dust.Sheet = Dirt;
		Dust.Foot = Foot + Side * Chance.FRandRange(-120.f, 120.f) + Push * Chance.FRandRange(-60.f, 160.f);
		Dust.Velocity = Fast * Chance.FRandRange(0.12f, 0.35f) + Side * Chance.FRandRange(-220.f, 220.f);
		Dust.Drift = Wind * 0.6;
		Dust.Size = (0.55f + 0.22f * i * Chance.FRand()) * (0.6f + 0.4f * Hard);
		Dust.Grow = 0.10f;
		Dust.Wait = 0.015f * i;
		Dust.Pace = Chance.FRandRange(0.85f, 1.1f);
		Dust.Life = 2.1f;
		Dust.Away = 0.9f;
		Dust.Opacity = 0.85f;
		Dust.Tint = FLinearColor(0.40f, 0.33f, 0.25f) * Chance.FRandRange(0.8f, 1.15f);
		Dust.bFlip = i & 1;
		AddCloud(Dust);
	}
	// The petrol from the torn lines goes off at once: a ball of fire that is smoke a second later.
	FCloud Ball;
	Ball.Sheet = Burst;
	Ball.Foot = Car.TransformPosition(FVector(FireSeat)) - Up * 60.0;
	Ball.Velocity = Fast * 0.45;
	Ball.Halt = 0.35f;
	Ball.Drift = Wind;
	Ball.Size = 0.62f + 0.28f * Hard;
	Ball.Wait = 0.05f;
	Ball.Life = 2.4f;
	Ball.Away = 0.7f;
	Ball.In = 0.02f;
	Ball.bFlip = Chance.FRand() < 0.5f;
	AddCloud(Ball);
	FCloud Second = Ball;
	Second.Foot += Side * Chance.FRandRange(-70.f, 70.f) + Push * 60.0;
	Second.Size *= 0.6f;
	Second.Wait = 0.17f;
	Second.Pace = 1.15f;
	Second.bFlip = !Ball.bFlip;
	AddCloud(Second);
	FireAge = 0.f;
	Fire = 0.f;
	ThrowSparks(At, Fast * 0.45 - Push * 260.0 + Up * 180.0, 700.f, FMath::RoundToInt(150.f * Hard), 0.9f);
	const FVector3f Spread(FMath::Lerp(60.f, 20.f, FMath::Abs(Blow.Push.X)), FMath::Lerp(20.f, 60.f, FMath::Abs(Blow.Push.X)), 22.f);
	ThrowBits(At, Spread, Fast * 0.55 - Push * 200.0 + Up * 220.0, 520.f, FMath::RoundToInt(70.f * Hard), 0);     // plastic and paint
	ThrowBits(At, Spread, Fast * 0.60 - Push * 160.0 + Up * 150.0, 420.f, FMath::RoundToInt(90.f * Hard), 1);     // the lamps' glass
	ThrowBits(Foot + Up * 25.0, Spread, Fast * 0.40 + Up * 260.0, 380.f, FMath::RoundToInt(45.f * Hard), 2);      // soil from the arches
	ThrowParts(Blow, Car, Fast);
	for (const FGlpDamage::FPane& Pane : Metal.TakePanes())
	{
		if (Pane.Kind != TEXT("screen"))
		{
			const FVector Middle = Car.TransformPosition(FVector(Pane.Box.GetCenter()));
			ThrowBits(Middle, Pane.Box.GetExtent(), Fast * 0.75, 160.f, 130, 1);
		}
	}
}

void FGlpCrash::ThrowSparks(const FVector& From, const FVector& Along, float Speed, int32 Count, float Spread)
{
	for (int32 i = 0; i < Count && Sparks.Num() < SparkCount; i++)
	{
		FSpark Spark;
		Spark.Position = From + Chance.VRand() * Chance.FRandRange(0.f, 14.f);
		Spark.Velocity = Along * Chance.FRandRange(0.4f, 1.3f) + (Chance.VRand() + FVector(0.0, 0.0, 0.35)) * Speed * Spread * FMath::Pow(Chance.FRand(), 0.6f);
		Spark.Life = Chance.FRandRange(0.25f, 0.6f) * (Chance.FRand() < 0.2f ? 2.2f : 1.f);
		Spark.Heat = Chance.FRandRange(1750.f, 2350.f);
		Spark.Wide = Chance.FRandRange(0.04f, 0.14f);
		Sparks.Add(Spark);
	}
}

/** Kind 0: plastic, trim and flakes of paint; 1: glass; 2: soil. Spread: half the size of where they come from, in the car's frame. */
void FGlpCrash::ThrowBits(const FVector& From, const FVector3f& Spread, const FVector& Along, float Speed, int32 Count, int32 Kind)
{
	FLinearColor Paint(0.35f, 0.02f, 0.02f);
	if (FLinearColor Own; View && View->OwnColour(Own))
	{
		Paint = FLinearColor(FMath::Pow(Own.R, 2.2f), FMath::Pow(Own.G, 2.2f), FMath::Pow(Own.B, 2.2f));
	}
	const FQuat Turn = CarNow().GetRotation();
	for (int32 i = 0; i < Count && Bits.Num() < ShardCount + CrumbCount; i++)
	{
		FBit Bit;
		const FVector Off(Chance.FRandRange(-1.f, 1.f) * Spread.X, Chance.FRandRange(-1.f, 1.f) * Spread.Y, Chance.FRandRange(-1.f, 1.f) * Spread.Z);
		Bit.Position = From + Turn.RotateVector(Off);
		Bit.Velocity = Along * Chance.FRandRange(0.35f, 1.25f) + (Chance.VRand() + FVector(0.0, 0.0, 0.25)) * Speed * FMath::Pow(Chance.FRand(), 0.7f);
		Bit.Turn = FQuat(Chance.VRand(), Chance.FRandRange(0.f, UE_TWO_PI));
		Bit.Spin = Chance.VRand() * Chance.FRandRange(4.f, 40.f);
		if (Kind == 1)
		{
			const float S = Chance.FRandRange(0.35f, 0.9f);
			Bit.Size = FVector(S, S * Chance.FRandRange(0.7f, 1.2f), 0.4);
			Bit.Colour = FLinearColor(0.42f, 0.52f, 0.49f) * Chance.FRandRange(0.6f, 1.3f);
			Bit.Rough = 0.08f;
			Bit.Bounce = 0.35f;
		}
		else if (Kind == 2)
		{
			const float S = Chance.FRandRange(0.6f, 3.2f);
			Bit.Size = FVector(S, S * Chance.FRandRange(0.6f, 1.1f), S * Chance.FRandRange(0.5f, 0.9f));
			Bit.Colour = FLinearColor(0.085f, 0.058f, 0.036f) * Chance.FRandRange(0.6f, 1.2f);
			Bit.Rough = 1.f;
			Bit.Bounce = 0.08f;
		}
		else
		{
			const float S = 1.2f + 11.f * FMath::Pow(Chance.FRand(), 2.6f);
			const bool bPaint = Chance.FRand() < 0.35f;
			Bit.Size = FVector(S, S * Chance.FRandRange(0.35f, 0.9f), Chance.FRandRange(0.12f, 0.4f));
			Bit.Colour = bPaint ? Paint * 0.9f : FLinearColor(0.022f, 0.022f, 0.023f) * Chance.FRandRange(0.8f, 2.4f);
			Bit.Rough = bPaint ? 0.25f : 0.55f;
		}
		Bits.Add(Bit);
	}
}

void FGlpCrash::ThrowParts(const FGlpBlow& Blow, const FTransform& Car, const FVector& Velocity)
{
	AActor* Game = Owner.Get();
	for (const FGlpDamage::FLoose& Loose : Metal.TakeLoose())
	{
		const UStaticMeshComponent* Like = Loose.Like.Get();
		if (!Like || !Game)
		{
			continue;
		}
		UStaticMeshComponent* Mesh = NewObject<UStaticMeshComponent>(Game);
		Mesh->SetStaticMesh(Like->GetStaticMesh());
		for (int32 Slot = 0; Slot < Like->GetNumMaterials(); Slot++)
		{
			Mesh->SetMaterial(Slot, Like->GetMaterial(Slot));
		}
		Mesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Mesh->bVisibleInRayTracing = false;
		Mesh->BoundsScale = 1.5f;
		Mesh->SetUsingAbsoluteLocation(true);
		Mesh->SetUsingAbsoluteRotation(true);
		Mesh->SetUsingAbsoluteScale(true);
		Mesh->SetupAttachment(Game->GetRootComponent());
		Mesh->RegisterComponent();
		FPart Part;
		Part.Mesh = Mesh;
		Part.Middle = FVector(Loose.Centre);
		Part.Half = FVector(Loose.Size) * 0.5;
		Part.Turn = Car.GetRotation();
		Part.Centre = Car.TransformPosition(Part.Middle);
		const FVector Out = Car.TransformVectorNoScale(FVector(Loose.Centre.X * 0.02, Loose.Centre.Y * 0.006, 0.6)).GetSafeNormal();
		Part.Velocity = Velocity * Chance.FRandRange(0.45f, 0.8f) + Out * Chance.FRandRange(80.f, 320.f) + FVector(0.0, 0.0, Chance.FRandRange(60.f, 260.f));
		Part.Spin = Chance.VRand() * Chance.FRandRange(2.f, 12.f) * (Part.Half.GetMax() > 40.0 ? 0.35f : 1.f);
		Mesh->SetWorldTransform(FTransform(Part.Turn, Part.Centre - Part.Turn.RotateVector(Part.Middle)));
		Parts.Add(Part);
	}
}

void FGlpCrash::MoveParts(float DeltaSeconds)
{
	for (FPart& Part : Parts)
	{
		UStaticMeshComponent* Mesh = Part.Mesh.Get();
		if (!Mesh || Part.Still > 0.4f)
		{
			continue;
		}
		// A box with its weight spread evenly, against the ground under each of its corners.
		const FVector Square = Part.Half * Part.Half;
		const FVector Inverse(3.0 / FMath::Max(Square.Y + Square.Z, 9.0), 3.0 / FMath::Max(Square.X + Square.Z, 9.0), 3.0 / FMath::Max(Square.X + Square.Y, 9.0));   // of a unit mass
		const double Ground = Floor(Part.Centre);
		const FVector Normal = [&]
		{
			const double X = Floor(Part.Centre + FVector(40.0, 0.0, 0.0)) - Ground, Y = Floor(Part.Centre + FVector(0.0, 40.0, 0.0)) - Ground;
			return FVector(-X, -Y, 40.0).GetSafeNormal();
		}();
		auto Yield = [&](const FVector& Arm, const FVector& Way)
		{
			const FVector Turned = Part.Turn.UnrotateVector(FVector::CrossProduct(Arm, Way));
			return Part.Turn.RotateVector(Turned * Inverse);
		};
		bool bTouches = false;
		for (float Left = DeltaSeconds; Left > 0.f; Left -= 1.f / 240.f)
		{
			const float H = FMath::Min(Left, 1.f / 240.f);
			Part.Velocity.Z -= Gravity * H;
			Part.Velocity *= FMath::Exp(-0.15f * H);
			Part.Centre += Part.Velocity * H;
			const double Angle = Part.Spin.Size() * H;
			if (Angle > 1e-6)
			{
				Part.Turn = (FQuat(Part.Spin.GetSafeNormal(), Angle) * Part.Turn).GetNormalized();
			}
			for (int32 Corner = 0; Corner < 8; Corner++)
			{
				const FVector Arm = Part.Turn.RotateVector(FVector(Corner & 1 ? Part.Half.X : -Part.Half.X, Corner & 2 ? Part.Half.Y : -Part.Half.Y, Corner & 4 ? Part.Half.Z : -Part.Half.Z));
				const FVector Point = Part.Centre + Arm;
				const double Deep = (FVector(Part.Centre.X, Part.Centre.Y, Ground) - Point) | Normal;
				if (Deep <= 0.0)
				{
					continue;
				}
				bTouches = true;
				Part.Centre += Normal * Deep * 0.3;
				const FVector Speed = Part.Velocity + FVector::CrossProduct(Part.Spin, Arm);
				const double Into = Speed | Normal;
				if (Into >= 0.0)
				{
					continue;
				}
				const double Push = -(Into < -60.0 ? 1.28 : 1.0) * Into / (1.0 + (FVector::CrossProduct(Yield(Arm, Normal), Arm) | Normal));
				Part.Velocity += Normal * Push;
				Part.Spin += Yield(Arm, Normal) * Push;
				const FVector Slide = Speed - Normal * Into;
				const double Sliding = Slide.Size();
				if (Sliding > 1.0)
				{
					const FVector Way = -Slide / Sliding;
					const double Hold = FMath::Min(0.62 * Push, Sliding / (1.0 + (FVector::CrossProduct(Yield(Arm, Way), Arm) | Way)));
					Part.Velocity += Way * Hold;
					Part.Spin += Yield(Arm, Way) * Hold;
				}
			}
		}
		Part.Still = bTouches && Part.Velocity.SizeSquared() < 120.0 && Part.Spin.SizeSquared() < 0.3 ? Part.Still + DeltaSeconds : 0.f;
		Mesh->SetWorldTransform(FTransform(Part.Turn, Part.Centre - Part.Turn.RotateVector(Part.Middle)));
	}
}

void FGlpCrash::MoveBits(float DeltaSeconds)
{
	if (Bits.IsEmpty())
	{
		if (bShardsShown)
		{
			bShardsShown = false;
			ShardMesh->SetVisibility(false);
			CrumbMesh->SetVisibility(false);
		}
		return;
	}
	TArray<FTransform> Shards, Crumbs;
	TArray<float> ShardData, CrumbData;
	Shards.Reserve(ShardCount);
	Crumbs.Reserve(CrumbCount);
	const bool bPlate = ShardMesh->GetStaticMesh() && ShardMesh->GetStaticMesh()->GetName() == TEXT("shard");
	for (FBit& Bit : Bits)
	{
		if (!Bit.bRests)
		{
			Bit.Age += DeltaSeconds;
			const double Drag = 0.0009 / FMath::Max(Bit.Size.GetMax(), 0.5);        // light things stop in the air
			Bit.Velocity -= Bit.Velocity * FMath::Min(Bit.Velocity.Size() * Drag * DeltaSeconds, 0.5);
			Bit.Velocity.Z -= Gravity * DeltaSeconds;
			Bit.Position += Bit.Velocity * DeltaSeconds;
			const double Angle = Bit.Spin.Size() * DeltaSeconds;
			if (Angle > 1e-6)
			{
				Bit.Turn = (FQuat(Bit.Spin.GetSafeNormal(), Angle) * Bit.Turn).GetNormalized();
			}
			const double Ground = Floor(Bit.Position) + Bit.Size.Z * 0.5;
			if (Bit.Position.Z < Ground)
			{
				Bit.Position.Z = Ground;
				if (Bit.Velocity.Z < -45.0 && Bit.Bounce > 0.1f)
				{
					Bit.Velocity = FVector(Bit.Velocity.X * 0.62, Bit.Velocity.Y * 0.62, -Bit.Velocity.Z * Bit.Bounce);
					Bit.Spin *= 0.6;
				}
				else
				{
					// Sliding to a stop, flat on the ground.
					Bit.Velocity.Z = 0.0;
					Bit.Velocity *= FMath::Max(1.0 - 9.0 * DeltaSeconds, 0.0);
					Bit.Spin = FVector::ZeroVector;
					const FVector Flat = Bit.Turn.GetUpVector();
					Bit.Turn = FQuat::Slerp(Bit.Turn, FQuat::FindBetweenNormals(Flat, Flat.Z < 0.0 ? -FVector::UpVector : FVector::UpVector) * Bit.Turn, FMath::Min(14.0 * DeltaSeconds, 1.0));
					Bit.bRests = Bit.Velocity.SizeSquared2D() < 16.0;
				}
			}
		}
		const bool bCrumb = Bit.Size.GetMax() < 3.4;
		TArray<FTransform>& Where = bCrumb ? Crumbs : Shards;
		if (Where.Num() < (bCrumb ? CrumbCount : ShardCount))
		{
			Where.Emplace(Bit.Turn, Bit.Position, (!bCrumb && bPlate ? Bit.Size : Bit.Size * 0.01));
			(bCrumb ? CrumbData : ShardData).Append({ Bit.Colour.R, Bit.Colour.G, Bit.Colour.B, Bit.Rough });
		}
	}
	auto Send = [](UInstancedStaticMeshComponent* Mesh, TArray<FTransform>& Where, TArray<float>& Data, int32 Count)
	{
		Data.SetNumZeroed(Count * 4);
		const FVector Rest = Where.IsEmpty() ? FVector::ZeroVector : Where[0].GetLocation();
		while (Where.Num() < Count)
		{
			Where.Emplace(FQuat::Identity, Rest, FVector::ZeroVector);
		}
		Mesh->BatchUpdateInstancesTransforms(0, Where, true, false, true);
		Mesh->SetCustomData(0, Count - 1, Data, false);
	};
	Send(ShardMesh.Get(), Shards, ShardData, ShardCount);
	Send(CrumbMesh.Get(), Crumbs, CrumbData, CrumbCount);
	if (!bShardsShown)
	{
		bShardsShown = true;
		ShardMesh->SetVisibility(true);
		CrumbMesh->SetVisibility(true);
	}
}

void FGlpCrash::MoveSparks(float DeltaSeconds, const FGlpShot& Eye, const FGlpCrashLight& Light)
{
	for (int32 i = Sparks.Num() - 1; i >= 0; i--)
	{
		FSpark& Spark = Sparks[i];
		Spark.Age += DeltaSeconds;
		if (Spark.Age >= Spark.Life)
		{
			Sparks.RemoveAtSwap(i, EAllowShrinking::No);
			continue;
		}
		Spark.Velocity -= Spark.Velocity * FMath::Min(1.6 * DeltaSeconds, 0.5);
		Spark.Velocity.Z -= Gravity * DeltaSeconds;
		Spark.Position += Spark.Velocity * DeltaSeconds;
		if (const double Ground = Floor(Spark.Position); Spark.Position.Z < Ground)
		{
			Spark.Position.Z = Ground + 0.2;
			Spark.Velocity = FVector(Spark.Velocity.X * 0.7, Spark.Velocity.Y * 0.7, FMath::Abs(Spark.Velocity.Z) * 0.45);
			if (Spark.Velocity.Z > 60.0 && Sparks.Num() < SparkCount && Chance.FRand() < 0.4f)
			{
				// It bursts on the road.
				FSpark Half = Spark;
				Half.Velocity += Chance.VRand() * 90.0;
				Half.Wide *= 0.7f;
				Sparks.Add(Half);
			}
		}
	}
	if (Sparks.IsEmpty() && !bSparksShown)
	{
		return;
	}
	const bool bShow = !Sparks.IsEmpty();
	if (bShow != bSparksShown)
	{
		bSparksShown = bShow;
		SparkMesh->SetVisibility(bShow);
	}
	TArray<FTransform> Where;
	TArray<float> Data;
	Where.Init(FTransform(FQuat::Identity, Eye.Location, FVector::ZeroVector), SparkCount);
	Data.SetNumZeroed(SparkCount * 4);
	// A pixel's width at a metre, for a picture 1440 lines high.
	const float Pixel = 2.f * FMath::Tan(FMath::DegreesToRadians(Eye.HorizontalFov) * 0.5f) / 2560.f;
	const float Open = FMath::Clamp(Light.Shutter, 0.05f, 1.f) / 30.f;
	for (int32 i = 0; i < Sparks.Num() && i < SparkCount; i++)
	{
		const FSpark& Spark = Sparks[i];
		const FVector Way = Spark.Velocity * Open;
		const FVector ToEye = Eye.Location - Spark.Position;
		const float Far = static_cast<float>(ToEye.Size());
		const float Length = static_cast<float>(Way.Size()) + Spark.Wide;
		const float Wide = FMath::Max(Spark.Wide, Far * Pixel * 1.3f);
		// The shutter spreads its light over the streak, and a streak finer than a pixel over the pixel.
		const float Kelvin = Spark.Heat * (1.f - 0.42f * FMath::Square(Spark.Age / Spark.Life));
		const float Share = Spark.Wide / Length * (Spark.Wide / Wide);
		const FLinearColor Colour = GlowColour(Kelvin) * (Glow(Kelvin) * Share * 2.5f);
		Where[i] = FTransform(FRotationMatrix::MakeFromYZ(Way.GetSafeNormal(UE_SMALL_NUMBER, FVector::UpVector), ToEye.GetSafeNormal(UE_SMALL_NUMBER, FVector::ForwardVector)).ToQuat(), Spark.Position - Way * 0.5,
			FVector(Wide * 0.01, Length * 0.01, 1.0));
		Data[i * 4] = Colour.R;
		Data[i * 4 + 1] = Colour.G;
		Data[i * 4 + 2] = Colour.B;
		Data[i * 4 + 3] = 1.f;
	}
	SparkMesh->BatchUpdateInstancesTransforms(0, Where, true, false, true);
	SparkMesh->SetCustomData(0, SparkCount - 1, Data, false);
}

/** What the car itself gives off: the fire and its smoke after a crash, steam from the radiator, sparks from what drags on the road. */
void FGlpCrash::Smoulder(float DeltaSeconds, const FGlpCrashLight& Light)
{
	const FTransform Car = CarNow();
	const FVector Going = CarVelocity;
	const FVector Up = FVector::UpVector;
	if (FireAge >= 0.f)
	{
		const float Was = FireAge;
		FireAge += DeltaSeconds;
		Fire = FMath::SmoothStep(0.25f, 1.1f, FireAge);
		FirePlace = Car.TransformPosition(FVector(FireSeat));
		if (Was < 0.2f && FireAge >= 0.2f)
		{
			// Three fires side by side along the torn edge, each at another moment of the same film.
			for (int32 i = 0; i < 3; i++)
			{
				FCloud Flame;
				Flame.Sheet = Engine;
				Flame.bOnCar = true;
				Flame.bLoops = true;
				Flame.Seat = FireSeat + FVector3f((i - 1) * 34.f + Chance.FRandRange(-8.f, 8.f), i == 1 ? 0.f : Chance.FRandRange(6.f, 24.f), i == 1 ? -10.f : -16.f);
				Flame.Start = i * 1.07f;
				Flame.Size = i == 1 ? 0.62f : Chance.FRandRange(0.36f, 0.48f);
				Flame.Life = 1e6f;
				Flame.In = 0.7f;
				Flame.bFlip = i & 1;
				Flame.Wait = 0.09f * i;
				AddCloud(Flame);
			}
		}
		for (SmokeDue += DeltaSeconds * 5.f * Fire; SmokeDue >= 1.f; SmokeDue -= 1.f)
		{
			FCloud Smoke;
			Smoke.Sheet = Puff;
			Smoke.Foot = FirePlace + Up * Chance.FRandRange(150.f, 230.f) + Chance.VRand() * 25.0 - Going * 0.18;
			Smoke.Velocity = Going * 0.25;
			Smoke.Drift = Wind + Up * Chance.FRandRange(170.f, 260.f);
			Smoke.Size = Chance.FRandRange(0.45f, 0.65f);
			Smoke.Grow = 0.38f;
			Smoke.Life = Chance.FRandRange(2.6f, 3.6f);
			Smoke.In = 0.35f;
			Smoke.Away = 1.6f;
			Smoke.Pace = 0.8f;
			Smoke.Opacity = 0.55f;
			Smoke.Tint = FLinearColor(0.055f, 0.052f, 0.05f);
			Smoke.bFlip = Chance.FRand() < 0.5f;
			AddCloud(Smoke);
		}
		Metal.Char(0.9f * FMath::SmoothStep(0.f, 2.4f, FireAge), FireSeat);
	}
	// Water on a hot engine: from three fifths of the damage on while it drives, and out of the torn front in the first seconds after a crash.
	const float Boils = FireAge >= 0.f ? 1.1f * (1.f - FMath::SmoothStep(1.6f, 3.2f, FireAge)) : FMath::GetMappedRangeValueClamped(FVector2f(0.58f, 0.95f), FVector2f(0.f, 1.f), LastDamage);
	if (Boils > 0.02f && bSheets)
	{
		const FBox3f Body = Metal.Body();
		for (SteamDue += DeltaSeconds * (6.f + 10.f * Boils) * FMath::Min(Boils * 2.f, 1.f); SteamDue >= 1.f; SteamDue -= 1.f)
		{
			const FVector3f Vent = Metal.Moved(FVector3f(Chance.FRandRange(-38.f, 38.f), Body.Min.Y + Chance.FRandRange(22.f, 55.f), Body.Min.Z + 0.55f * (Body.Max.Z - Body.Min.Z)));
			FCloud Vapour;
			Vapour.Sheet = Chance.FRand() < 0.35f && Going.Size() < 500.0 ? Steam : Puff;
			Vapour.Foot = Car.TransformPosition(FVector(Vent)) - Up * (Vapour.Sheet == Puff ? 18.0 : 4.0);
			Vapour.Velocity = Going * 0.85 + Up * Chance.FRandRange(60.f, 140.f);
			Vapour.Halt = 0.22f;
			Vapour.Drift = Wind + Up * 70.0;
			Vapour.Size = Vapour.Sheet == Puff ? Chance.FRandRange(0.16f, 0.26f) : Chance.FRandRange(0.35f, 0.6f);
			Vapour.Grow = 0.42f;
			Vapour.Life = Chance.FRandRange(0.8f, 1.5f);
			Vapour.In = 0.08f;
			Vapour.Away = 0.8f;
			Vapour.Pace = 1.3f;
			Vapour.Opacity = 0.34f * Boils;
			Vapour.Tint = FLinearColor(0.93f, 0.94f, 0.95f);
			Vapour.bFlip = Chance.FRand() < 0.5f;
			AddCloud(Vapour);
		}
	}
	// The wreck drags its undertray, its exhaust and what hangs down over the road.
	const float Sliding = static_cast<float>(Going.Size2D());
	const bool bAfter = Struck >= 0.0 && (bWrecked || (bReplays && Shown > Struck));
	if (bAfter && Sliding > 250.f)
	{
		const float Ground = View ? View->GroundZ() : -60.f;
		const FBox3f Body = Metal.Body();
		for (ScrapeDue += DeltaSeconds * FMath::Min(Sliding * 0.11f, 170.f); ScrapeDue >= 1.f; ScrapeDue -= 1.f)
		{
			const FVector From = Car.TransformPosition(FVector(Chance.FRandRange(-45.f, 45.f), Body.Min.Y + Chance.FRandRange(20.f, 90.f), Ground + 1.0));
			ThrowSparks(From, Going * 0.62 + Up * 60.0, 240.f, 1, 0.5f);
		}
	}
}

void FGlpCrash::MoveClouds(float DeltaSeconds, const FGlpShot& Eye, bool bInside, const FGlpCrashLight& Light)
{
	const FTransform Car = CarNow();
	int32 Used = 0;
	for (int32 i = Clouds.Num() - 1; i >= 0; i--)
	{
		FCloud& Cloud = Clouds[i];
		if (Cloud.Wait > 0.f)
		{
			Cloud.Wait -= DeltaSeconds;
			continue;
		}
		Cloud.Age += DeltaSeconds;
		const FSheet& Sheet = Pictures[Cloud.Sheet];
		const float Run = (Cloud.Start + Cloud.Age * Cloud.Pace) * Sheet.Rate;
		if (Cloud.Age >= Cloud.Life || (!Cloud.bLoops && Run >= Sheet.Pictures - 1))
		{
			Clouds.RemoveAt(i, EAllowShrinking::No);
			continue;
		}
		if (Cloud.bOnCar)
		{
			Cloud.Foot = Car.TransformPosition(FVector(Cloud.Seat));
			// Hot gas rises at some four metres a second: over a wreck that still slides it lies back.
			Cloud.Lean = (FVector::UpVector * 420.0 - CarVelocity * 0.8 + Wind * 0.5).GetSafeNormal();
		}
		else
		{
			Cloud.Velocity *= FMath::Exp(-DeltaSeconds / FMath::Max(Cloud.Halt, 0.02f));
			Cloud.Foot += (Cloud.Velocity + Cloud.Drift * FMath::Min(Cloud.Age / FMath::Max(Cloud.Halt, 0.02f), 1.f)) * DeltaSeconds;
		}
		if (!Cards.IsValidIndex(Used))
		{
			continue;
		}
		UStaticMeshComponent* Card = Cards[Used++].Get();
		const float Size = Cloud.Size + Cloud.Grow * Cloud.Age;
		const float Tall = Sheet.Tall * Size * 100.f, Wide = Sheet.Wide * Size * 100.f;
		const FVector Middle = Cloud.Foot + Cloud.Lean * (Tall * 0.5);
		FVector Face = Eye.Location - Middle;
		// The card stands along the way the smoke rises and turns to the eye about it; seen from above it leans back a little.
		Face -= Cloud.Lean * (Face | Cloud.Lean) * 0.72;
		Face = Face.GetSafeNormal(UE_SMALL_NUMBER, FVector::ForwardVector);
		const FVector Rise = (Cloud.Lean - Face * (Cloud.Lean | Face)).GetSafeNormal(UE_SMALL_NUMBER, FVector::UpVector);
		const FVector Right = FVector::CrossProduct(Face, Rise);
		Card->SetWorldTransform(FTransform(FMatrix(Right, -Rise, Face, FVector::ZeroVector).ToQuat(), Cloud.Foot + Rise * (Tall * 0.5), FVector(Wide * 0.01, Tall * 0.01, 1.0)));
		if (Card->GetMaterial(0) != Sheet.Material.Get())
		{
			Card->SetMaterial(0, Sheet.Material.Get());
		}
		const float Flip = Cloud.bFlip ? -1.f : 1.f;
		const float Seen = Cloud.Opacity * FMath::SmoothStep(0.f, Cloud.In, Cloud.Age) * (1.f - FMath::SmoothStep(Cloud.Life - Cloud.Away, Cloud.Life, Cloud.Age));
		const FVector Near = Middle - FirePlace;
		const float Lit = FireLit * Flicker / (1.f + static_cast<float>(Near.SizeSquared()) / 40000.f);
		Card->SetCustomPrimitiveDataVector4(0, FVector4(FMath::Fmod(Run, static_cast<float>(Sheet.Pictures)), Flip, Seen, Cloud.Heat));
		Card->SetCustomPrimitiveDataVector4(4, FVector4(Cloud.Tint.R, Cloud.Tint.G, Cloud.Tint.B, FMath::Clamp(Wide * 0.12f, 12.f, 60.f)));
		Card->SetCustomPrimitiveDataVector4(8, FVector4((Light.Towards | Right) * Flip, Light.Towards | Rise, Light.Towards | Face, Cloud.Sheet == Burst || Cloud.Sheet == Engine ? Lit * 0.4f : Lit));
		// Beyond the glass from the seat, between the eye and the car's glass from outside.
		Card->SetTranslucentSortPriority(bInside ? -1 : 1);
		if (!Card->GetVisibleFlag())
		{
			Card->SetVisibility(true);
		}
	}
	for (int32 i = Used; i < Cards.Num(); i++)
	{
		if (UStaticMeshComponent* Card = Cards[i].Get(); Card->GetVisibleFlag())
		{
			Card->SetVisibility(false);
		}
	}
	// Cracked glass, bare sparks and shards read the hour's light from here too, not only the smoke.
	if ((Used > 0 || Metal.Bent() || Sparks.Num() > 0 || Bits.Num() > 0) && Collection && Owner.IsValid())
	{
		// White matter's luminance under this hour's light: a sunlit cloud is half in its own shade, so its light is the hour's for things in the air (GlpLook.h) and as much again.
		const FLinearColor Sun = Light.Air * (Light.bSun ? 1.65f : 0.15f), Sky = Light.Air * (Light.bSun ? 0.36f : 0.95f);
		auto Tell = [this](const TCHAR* Name, const FLinearColor& Value) { UKismetMaterialLibrary::SetVectorParameterValue(Owner->GetWorld(), Collection.Get(), Name, Value); };
		const float Bright = FMath::Pow(2.f, Light.Ev) * 1.2f;
		Tell(TEXT("Sun"), FLinearColor(Sun.R, Sun.G, Sun.B, 60.f * Bright));                 // alpha: the brightest anything is drawn, a hundred times the picture's white
		Tell(TEXT("Sky"), FLinearColor(Sky.R * 0.92f, Sky.G, Sky.B * 1.12f, 1.f));
		Tell(TEXT("Ground"), FLinearColor(Sky.R * 0.42f + Sun.R * 0.07f, Sky.G * 0.40f + Sun.G * 0.065f, Sky.B * 0.32f + Sun.B * 0.05f, 1.f));
		Tell(TEXT("Fire"), FLinearColor(3600.f, 1300.f, 260.f, 1.f));
	}
}

void FGlpCrash::Shine(float DeltaSeconds, const FGlpCrashLight& Light)
{
	// The ball's light for its second, then the engine's fire: some ten thousand candela a square metre of flame.
	const float Ball = FireAge < 0.f ? 0.f : 2.2f * FMath::SmoothStep(0.05f, 0.16f, FireAge) * (1.f - FMath::SmoothStep(0.35f, 1.1f, FireAge));
	const float Wanted = FireAge < 0.f ? 0.f : FMath::Max(Ball, 0.75f * Fire);
	FireLit = FMath::FInterpTo(FireLit, FMath::Min(Wanted, 1.f), DeltaSeconds, 12.f);
	UPointLightComponent* Lamp = FireLight.Get();
	const bool bLit = Wanted > 0.01f;
	if (Lamp->GetVisibleFlag() != bLit)
	{
		Lamp->SetVisibility(bLit);
	}
	if (!bLit)
	{
		return;
	}
	// A pool fire flickers at a few cycles a second, unevenly.
	const float T = FireAge;
	Flicker = 1.f + 0.16f * FMath::Sin(T * 21.f + 1.3f * FMath::Sin(T * 7.f)) + 0.10f * FMath::Sin(T * 47.f + 2.f) + 0.08f * FMath::Sin(T * 83.f);
	Lamp->SetIntensity(17000.f * Wanted * Flicker);
	Lamp->SetWorldLocation(FirePlace + FVector(12.0 * FMath::Sin(T * 13.f), 12.0 * FMath::Cos(T * 17.f), 75.0 + 14.0 * FMath::Sin(T * 23.f)));
}

void FGlpCrash::Tick(float DeltaSeconds, const FGlpShot& Eye, bool bInside, const FGlpCrashLight& Light)
{
	// The replay's slow second is slow for everything that flies.
	const bool bSlow = bReplays && Shown > Struck && Shown < Struck + SlowSeconds;
	const float Passes = bReplays && Held == 0 ? 0.f : DeltaSeconds * (bSlow ? static_cast<float>(SlowRate) : 1.f);
	Metal.Tick(Passes, bInside);
	Shine(Passes, Light);
	Smoulder(Passes, Light);
	MoveParts(Passes);
	MoveBits(Passes);
	MoveSparks(Passes, Eye, Light);
	MoveClouds(Passes, Eye, bInside, Light);
}

// ---- the replay's camera ------------------------------------------------------------------------------------

FGlpShot FGlpCrash::Shot(const FGlpCameraRig& Rig, const glp_state& State)
{
	const FVector Middle = GlpSpace::SimToUnreal(Now.Position);
	if (Shown < Struck - 1.15 || Struck < 0.0)
	{
		return Rig.Replay(Now.Position, Now.Turn.RotateVector(FVector::ZAxisVector));
	}
	if (!Stand)
	{
		// Somebody stood by the road with a camera: eight metres from where it happens, ahead of the car and to one side, with nothing in between and the light behind them where that can be had.
		FRecord Then;
		At(Struck, Then);
		const FVector There = GlpSpace::SimToUnreal(Then.Position);
		FVector Way = GlpSpace::SimToUnreal(Then.Velocity, 1.0);
		FRecord Earlier;
		if (At(Struck - 0.1, Earlier))
		{
			Way = GlpSpace::SimToUnreal(Earlier.Velocity, 1.0);
		}
		Way.Z = 0.0;
		Way = Way.GetSafeNormal(UE_SMALL_NUMBER, FVector::ForwardVector);
		TArray<glp_prop> Props;
		Props.SetNum(FMath::Max(Library->Props(Session, nullptr, 0), 1));
		const int32 Count = FMath::Min(Library->Props(Session, Props.GetData(), Props.Num()), Props.Num());
		double Best = -1e9;
		for (const double Angle : { 52.0, -52.0, 74.0, -74.0, 98.0, -98.0, 125.0, -125.0, 35.0, -35.0 })
		{
			for (const double Far : { 780.0, 1050.0 })
			{
				FVector Place = There + Way.RotateAngleAxis(Angle, FVector::UpVector) * Far;
				Place.Z = Floor(Place) + 118.0;
				double Score = -FMath::Abs(FMath::Abs(Angle) - 62.0) * 0.02 - (Far > 900.0 ? 0.3 : 0.0) - FMath::Abs(Place.Z - There.Z) * 0.004;
				for (int32 i = 0; i < Count; i++)
				{
					const FVector Prop = GlpSpace::SimToUnreal(Props[i].position);
					const double Round = Props[i].kind == GLP_PROP_TREE ? 130.0 : 50.0 * FMath::Max(Props[i].size[0], Props[i].size[2]) + 60.0;
					if (FVector::DistSquared2D(Prop, There) < FMath::Square(Round + 260.0))
					{
						// What was struck: only the camera itself must not stand in it.
						Score -= FVector::Dist2D(Prop, Place) < Round + 100.0 ? 50.0 : 0.0;
						continue;
					}
					if (FMath::PointDistToSegment(FVector(Prop.X, Prop.Y, 0.0), FVector(Place.X, Place.Y, 0.0), FVector(There.X, There.Y, 0.0)) < Round)
					{
						Score -= 20.0;
					}
				}
				if (Score > Best)
				{
					Best = Score;
					Stand = Place;
				}
			}
		}
	}
	FGlpShot Made;
	Made.Location = Stand.GetValue();
	const FVector Aim = Middle + FVector(0.0, 0.0, 25.0);
	// The camera is panned by hand: it follows, a little late.
	Watched = bWatched ? FMath::VInterpTo(Watched, Aim, FMath::Max(FApp::GetDeltaTime(), 1e-4), 9.f) : Aim;
	bWatched = true;
	const double Far = FVector::Dist(Made.Location, Watched);
	Made.Rotation = FRotationMatrix::MakeFromXZ(Watched - Made.Location, FVector::UpVector).ToQuat();
	const float Since = static_cast<float>(Shown - Struck);
	if (Since > 0.f)
	{
		// The ground shakes under it for a moment.
		const float Shake = 0.35f * FMath::Exp(-Since * 5.f);
		Made.Rotation = Made.Rotation * FRotator(Shake * FMath::Sin(Since * 95.f), Shake * FMath::Cos(Since * 77.f), 0.0).Quaternion();
	}
	Made.HorizontalFov = FMath::Clamp(FMath::RadiansToDegrees(2.f * FMath::Atan(static_cast<float>(430.0 / FMath::Max(Far, 100.0)))), 32.f, 74.f);
	return Made;
}
