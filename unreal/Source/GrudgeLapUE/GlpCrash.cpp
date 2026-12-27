#include "GlpCrash.h"

#include "Components/DecalComponent.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Components/PointLightComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Containers/Ticker.h"
#include "Engine/StaticMesh.h"
#include "Engine/StreamableManager.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/Actor.h"
#include "GlpCarView.h"
#include "GlpLibrary.h"
#include "GlpSpace.h"
#include "HAL/FileManager.h"
#include "Kismet/KismetMaterialLibrary.h"
#include "Materials/MaterialInterface.h"
#include "Materials/MaterialParameterCollection.h"
#include "Misc/App.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "ProfilingDebugging/CsvProfiler.h"
#include "UnrealClient.h"

DEFINE_LOG_CATEGORY_STATIC(LogGlpCrash, Log, All);
CSV_DEFINE_CATEGORY(GlpCrash, true);

namespace
{
	constexpr double WreckSeconds = 2.0;          // the simulation's: the wreck slides on, then the replay
	constexpr double SlowRate = 0.35;             // of the first second after the blow
	constexpr double SlowSeconds = 1.0;
	constexpr double After = 3.6;                 // s after the blow that the replay shows: the recording ends with the wreck window, the wreck stands and burns on
	constexpr float GlpBefore = 11.857f - static_cast<float>(SlowSeconds / SlowRate + After - SlowSeconds);   // s before it: what the simulation's playback leaves
	constexpr float Gravity = 981.f;              // cm/s2
	constexpr double AxleApart = 2.45;            // m between the axles, near enough for every car in the garage
	constexpr int32 RingSize = 2400;              // a quarter of a minute at 150 frames a second
	constexpr int32 CardCount = 72;
	constexpr int32 SparkCount = 420;
	constexpr int32 ShardCount = 220;
	constexpr int32 CrumbCount = 420;
	constexpr int32 SplinterCount = 160;          // of the two together, a fence's
	constexpr double LowPlant = 22.0;             // cm: shorter than the car's floor is high, nothing needs to be done about it
	constexpr float TreeTall = 280.f;             // and this one is a tree
	constexpr float YoungTall = 620.f;            // but a young one, which a photographer has cleared away with the bushes
	// Soot is black: what a petrol fire's smoke sends back of the light on it, against the white smoke the sheets are lit as.
	const FLinearColor Soot(0.35f, 0.33f, 0.31f);
	// The wind the wheels' dust drifts in (AGlpGame::ThrowPuffs), as a speed smoke has taken on: cm/s.
	const FVector Wind(-150.0, -55.0, 0.0);

	/**
	 * The low limbs and further stems of a broadleaved tree, as its row tells them (Scripts/world/crash_prepare.py, limbs): square cells round its foot, in each as a hex digit the root of the share that
	 * its wood takes of a look through the cell at a car's height.
	 */
	struct FLimbs
	{
		static constexpr int32 Across = 24;
		static constexpr double Wide = 40.0;      // cm, a cell
		FString Cells;
		FTransform Tree;

		/** Takes them from a row of trees; false when it has none to tell of. The place of the tree is the caller's to set. */
		bool Read(const UInstancedStaticMeshComponent* Rows)
		{
			const AActor* Teller = Rows && Rows->GetStaticMesh() ? Rows->GetOwner() : nullptr;
			const FString Named = Teller ? FString::Printf(TEXT("GLP.Limbs=%s:"), *Rows->GetStaticMesh()->GetName()) : FString();
			for (const FName& Tag : Teller ? Teller->Tags : TArray<FName>())
			{
				if (FString Told = Tag.ToString(); Told.RemoveFromStart(Named) && Told.Len() == Across * Across)
				{
					Cells = MoveTemp(Told);
					return true;
				}
			}
			return false;
		}

		/** How much of a look from one place to another is lost in them: 0 nothing, 1 all of it. */
		double Lost(const FVector& From, const FVector& To) const
		{
			const FVector2D A(Tree.InverseTransformPosition(From)), B(Tree.InverseTransformPosition(To));
			const int32 Parts = Cells.IsEmpty() ? 0 : FMath::Clamp(FMath::CeilToInt32(FVector2D::Distance(A, B) / (0.5 * Wide)), 1, 100);
			double Sum = 0.0;
			for (int32 i = 0; i < Parts; i++)
			{
				const FVector2D Cell = FMath::Lerp(A, B, (i + 0.5) / Parts) / Wide + 0.5 * Across;
				if (Cell.X >= 0.0 && Cell.Y >= 0.0 && Cell.X < Across && Cell.Y < Across)
				{
					Sum += 0.5 * FMath::Square(FParse::HexDigit(Cells[static_cast<int32>(Cell.X) * Across + static_cast<int32>(Cell.Y)]) / 15.0);
				}
			}
			return Sum;
		}
	};

	bool Happened(const glp_state& State, int32 Event)
	{
		return (State.events & (1u << Event)) != 0;
	}

	FQuat SimQuat(const float Q[4]) { return FQuat(Q[0], Q[1], Q[2], Q[3]); }
	FVector SimVector(const float V[3]) { return FVector(V[0], V[1], V[2]); }
	/** A place of the level as the sound has it: the simulation's, m. */
	FVector3f HeardPlace(const FVector& V) { return FVector3f(FVector(V.X, V.Z, -V.Y) * 0.01); }
	/** The simulation's car frame (x right, y up, z forward) in the car's Unreal frame (x right, y back, z up). */
	FVector3f CarFrame(const FVector& V) { return FVector3f(static_cast<float>(V.X), static_cast<float>(-V.Z), static_cast<float>(V.Y)); }

	FTransform PoseOf(const FVector& Position, const FQuat& Turn)
	{
		const float Q[4] = { static_cast<float>(Turn.X), static_cast<float>(Turn.Y), static_cast<float>(Turn.Z), static_cast<float>(Turn.W) };
		return FTransform(GlpSpace::SimRotation(Q), GlpSpace::SimToUnreal(Position));
	}

	/** How much of a full front's push two get that caught each other with this share of their width: a corner tears off and lets go. */
	double Grip(double Caught) { return FMath::GetMappedRangeValueClamped(FVector2D(0.2, 0.5), FVector2D(0.4, 1.0), Caught); }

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
		Made->bReceivesDecals = false;      // what lies on the splinters' decal is not painted over by it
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
	ReadTests();
	Chance.Initialize(1989);
	Ring.SetNum(RingSize);
	LoadSheets();
}

void FGlpCrash::ReadTests()
{
	const TCHAR* Line = FCommandLine::Get();
	auto Blow = [](FTest& Test, const TArray<FString>& Said, int32 From)
	{
		const FString Kind = Said.IsValidIndex(From) ? Said[From].ToLower() : FString();
		Test.Kind = Kind == TEXT("wall") ? EGlpStruck::Wall : Kind == TEXT("car") ? EGlpStruck::Car : Kind == TEXT("corner") ? EGlpStruck::Corner : EGlpStruck::Trunk;
		Test.Speed = Said.IsValidIndex(From + 1) ? FCString::Atof(*Said[From + 1]) : 20.f;
		Test.Bearing = Said.IsValidIndex(From + 2) ? FCString::Atof(*Said[From + 2]) : 0.f;
	};
	FTest One;
	One.bCrash = FParse::Value(Line, TEXT("GlpCrashAt="), One.At);
	if (One.bCrash || FParse::Value(Line, TEXT("GlpKnockAt="), One.At))
	{
		if (FString Text; FParse::Value(Line, TEXT("GlpBlow="), Text))
		{
			TArray<FString> Said;
			Text.ParseIntoArray(Said, TEXT(":"));
			Blow(One, Said, 0);
		}
		if (FString Text; FParse::Value(Line, TEXT("GlpCrashInto="), Text))
		{
			One.bIntoCar = Text.ToLower() == TEXT("car");
		}
		Tests.Add(One);
	}
	if (FString Text; FParse::Value(Line, TEXT("GlpCrashPlan="), Text, false))
	{
		TArray<FString> Steps;
		Text.ParseIntoArray(Steps, TEXT("+"));
		for (const FString& Step : Steps)
		{
			FTest Test;
			FString What = Step, Seen;
			if (Step.Split(TEXT("/"), &What, &Seen))
			{
				Test.View = Seen == TEXT("chase") ? EGlpView::Chase : Seen == TEXT("film") ? EGlpView::Film : EGlpView::Cockpit;
			}
			TArray<FString> Said;
			What.ParseIntoArray(Said, TEXT(":"));
			Test.At = Said.IsEmpty() ? 0.f : FCString::Atof(*Said[0]);
			const FString Kind = Said.IsValidIndex(1) ? Said[1].ToLower() : FString(TEXT("solid"));
			Test.bHeavy = Kind == TEXT("truck");
			Test.bIntoCar = Test.bHeavy || Kind == TEXT("traffic");
			Test.bCrash = Test.bIntoCar || Kind == TEXT("solid");
			if (!Test.bCrash && Kind != TEXT("graze"))
			{
				Blow(Test, Said, 1);
			}
			Tests.Add(Test);
		}
	}
	FParse::Value(Line, TEXT("GlpDamaged="), TestDamage);
	if (FString Text; FParse::Value(Line, TEXT("GlpCrashShots="), Text, false))
	{
		TArray<FString> Said;
		Text.ParseIntoArray(Said, TEXT("+"));
		for (const FString& Seconds : Said)
		{
			Shots.Add(FCString::Atof(*Seconds));
		}
		Shots.Sort();
	}
}

FGlpCrash::~FGlpCrash()
{
	RaisePlants(true);
	Metal.Leave();
	Theirs.Leave();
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
			Sheet.Glow = Number(TEXT("Glow"), 60000.f);
			UTexture* Flames = nullptr;
			Sheet.bFine = Made->GetTextureParameterValue(FHashedMaterialParameterInfo(TEXT("Flames")), Flames) && Flames;
			Found++;
		}
	}
	bSheets = Found == Sheets;
	Collection.Reset(LoadObject<UMaterialParameterCollection>(nullptr, TEXT("/Game/World/Crash/Materials/MPC_Crash.MPC_Crash"), nullptr, LOAD_NoWarn | LOAD_Quiet));
	UStaticMesh* Plane = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Plane.Plane"));
	UStaticMesh* Cube = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cube.Cube"));
	UStaticMesh* Shard = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/World/Crash/Meshes/crash_bits/crash_bits/StaticMeshes/crash_bits.crash_bits"), nullptr, LOAD_NoWarn | LOAD_Quiet);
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
		// Every sheet's material is worn from the start: its shaders are then ready before the first crash asks for them.
		Card->SetMaterial(0, Pictures[i % Sheets].Material.Get());
		Card->RegisterComponent();
		Cards.Emplace(Card);
	}
	UPointLightComponent* Light = NewObject<UPointLightComponent>(Game, TEXT("CrashFire"));
	Light->SetIntensityUnits(ELightUnits::Candelas);
	Light->SetIntensity(0.f);
	Light->SetLightColor(FLinearColor(1.f, 0.33f, 0.02f));      // glowing soot, 2000 K: with a tenth of blue in it a blue bonnet stood lilac before the driver
	Light->SetAttenuationRadius(2600.f);
	Light->SetSourceRadius(35.f);
	Light->SetSpecularScale(0.f);        // even at a twelfth a clear coat showed the lamp's round disc, not a flame: beige blots on a dark bonnet at night
	Light->SetCastShadows(true);
	Light->SetVisibility(false);
	Light->SetUsingAbsoluteLocation(true);
	Light->SetupAttachment(Game->GetRootComponent());
	Light->RegisterComponent();
	FireLight.Reset(Light);
	static const TCHAR* const MarkNames[Marks] = { TEXT("MI_Crash_litter"), TEXT("MI_Crash_spill"), TEXT("MI_Crash_rubber"), TEXT("MI_Crash_rubber"), TEXT("MI_Crash_scored"), TEXT("MI_Crash_scar") };
	for (int32 i = 0; i < Marks; i++)
	{
		UMaterialInterface* Look = Material(MarkNames[i]);
		if (!Look)
		{
			continue;
		}
		UDecalComponent* Card = NewObject<UDecalComponent>(Game, *FString::Printf(TEXT("CrashMark%d"), i));
		Card->SetDecalMaterial(Look);
		Card->DecalSize = FVector(100.0);      // half its size: the rest is the component's scale, which moves without a new proxy
		Card->SetFadeScreenSize(0.f);
		Card->SetSortOrder(i == Litter ? 1 : 0);      // splinters lie on the wet, not under it
		Card->SetUsingAbsoluteLocation(true);
		Card->SetUsingAbsoluteRotation(true);
		Card->SetUsingAbsoluteScale(true);
		Card->SetVisibility(false);
		Card->SetupAttachment(Game->GetRootComponent());
		Card->RegisterComponent();
		MarkCards[i].Reset(Card);
	}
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
	Now = FRecord();      // the title records nothing: the last wreck's pose and speed would go on scraping there (Listen)
	Clock = 0.0;
	Struck = -1.0;
	Replayed = 0;
	bWrecked = bReplays = bWasReplay = bWasOver = false;
	Wreck = FWreck();
	Stopper = FStopper();
	Nod = 0.0;
	Gauge = KnockFlash = Dark = LastDamage = 0.f;
	Stand.Reset();
	Lost = INDEX_NONE;
	LeaveDrone();
	RaisePlants(true);
	FindRows();
	Metal.TakeCar(View);
}

void FGlpCrash::End()
{
	Session = 0;
	bWrecked = bReplays = bWasReplay = bWasOver = false;
	Lost = INDEX_NONE;
	LeaveDrone();
	RaisePlants(true);
	Clear(true);
}

/** The drone that was struck is itself again. */
void FGlpCrash::LeaveDrone()
{
	Theirs.Leave();
	PushWheels(Theirs, Hit.Car, INDEX_NONE);
	Hit = FStruckCar();
}

/** Takes what flies and burns out of the picture; bAll: the fire on the car and the broken lamps too. */
void FGlpCrash::Clear(bool bAll)
{
	Clouds.Reset();
	Sparks.Reset();
	Bits.Reset();
	// Hidden at once: the title's stage does not come past Tick, and flames, smoke and the fire's light stood there frozen.
	for (const TStrongObjectPtr<UStaticMeshComponent>& Card : Cards)
	{
		if (Card && Card->GetVisibleFlag())
		{
			Card->SetVisibility(false);
		}
	}
	if (FireLight && FireLight->GetVisibleFlag())
	{
		FireLight->SetVisibility(false);
	}
	WipeTraces();
	if (bSparksShown)
	{
		bSparksShown = false;
		SparkMesh->SetVisibility(false);
	}
	if (bShardsShown)
	{
		bShardsShown = false;
		ShardMesh->SetVisibility(false);
		CrumbMesh->SetVisibility(false);
	}
	for (const FPart& Part : Parts)
	{
		if (UStaticMeshComponent* Mesh = Part.Mesh.Get())
		{
			Mesh->DestroyComponent();
		}
	}
	Parts.Reset();
	Roller = FRoller();
	FireAge = -1.f;
	Fire = FireLit = 0.f;
	SmokeDue = SteamDue = ScrapeDue = DustDue = 0.f;
	Sound = FGlpCrashHeard();
	Sound.bCut = true;
	Clears = 1e3;
	if (bAll)
	{
		bLamps = false;
		bThrow = false;
	}
}

// ---- the ground's plants ------------------------------------------------------------------------------------

/** The level's rows of plants. When a credit begins: the search through the level's actors has no place in the frame of a crash. */
void FGlpCrash::FindRows()
{
	UWorld* World = Owner.IsValid() ? Owner->GetWorld() : nullptr;
	if (!World || bRowsKnown)
	{
		return;
	}
	bRowsKnown = true;
	for (TActorIterator<AActor> It(World); It; ++It)
	{
		It->ForEachComponent<UStaticMeshComponent>(false, [this](UStaticMeshComponent* Mesh)
		{
			// A level slab about as wide as it is long; a piece of the road is long, and the land's tiles lie under the land's own height.
			const FBox Box = Mesh->Bounds.GetBox();
			const FVector Size = Box.GetSize();
			if (Mesh->IsVisible() && !Mesh->IsA<UInstancedStaticMeshComponent>() && Size.Z > 2.0 && Size.Z < 14.0 && Size.GetMin() == Size.Z && FMath::Min(Size.X, Size.Y) > 600.0 && FMath::Max(Size.X, Size.Y) < 1.5 * FMath::Min(Size.X, Size.Y))
			{
				Slabs.Add(Box);
			}
		});
		It->ForEachComponent<UInstancedStaticMeshComponent>(false, [this](UInstancedStaticMeshComponent* Rows)
		{
			// Scripts/world/dress.py, plants: trees and bushes are Woody's and Conifers', grass and flowers Cover's; the patches that stand in for them far off begin some way from the eye.
			// The marker posts along the road (built.py, steel) are no plants, but go down under a wreck like one, and stand before a camera.
			const FString Path = Rows->GetStaticMesh() ? Rows->GetStaticMesh()->GetPathName() : FString();
			if ((Path.Contains(TEXT("/World/Woody/")) || Path.Contains(TEXT("/World/Conifer")) || Path.Contains(TEXT("/World/Cover/")) || Path.Contains(TEXT("Delineator"))) && Rows->InstanceMinDrawDistance <= 0)
			{
				PlantRows.Add(Rows);
			}
		});
	}
}

/** Every plant within reach of the wreck's way (cm), looked for in the background: the meadow has some hundred thousand. */
void FGlpCrash::FindPlants(const FVector& From, const FVector& To)
{
	RaisePlants(true);
	FindRows();
	FBox2D Reach(ForceInit);
	Reach += FVector2D(From);
	Reach += FVector2D(To);
	Reach = Reach.ExpandBy(1300.0);
	struct FRow { TWeakObjectPtr<UInstancedStaticMeshComponent> Rows; const TArray<FInstancedStaticMeshInstanceData>* Data; FTransform At; double High, Wide, Low; uint32 Kind; bool bHolds, bPatch; };
	struct FWhole { FVector2f Size = FVector2f::ZeroVector; float Hangs = 1e6f; bool bHolds = false; };
	TArray<FRow> Search;
	for (const TWeakObjectPtr<UInstancedStaticMeshComponent>& Rows : PlantRows)
	{
		if (const UInstancedStaticMeshComponent* Seen = Rows.Get(); Seen && Seen->GetStaticMesh())
		{
			const FBox Box = Seen->GetStaticMesh()->GetBoundingBox();
			const FString Path = Seen->GetStaticMesh()->GetPathName();
			// Scripts/world/dress.py: the two rows of a plant are named alike but for the ending, and what is solid for a car has a tag.
			Search.Add({ Rows, &Seen->PerInstanceSMData, Seen->GetComponentTransform(), Box.Max.Z, 0.25 * (Box.GetSize().X + Box.GetSize().Y), Path.Contains(TEXT("_wood")) ? 1e6 : FMath::Max(Box.Min.Z, 0.0), GetTypeHash(Path.Replace(TEXT("_leaf"), TEXT("")).Replace(TEXT("_wood"), TEXT(""))),
				Seen->GetOwner() && Seen->GetOwner()->ActorHasTag(TEXT("GLP.Roadside.Tree")), Path.Contains(TEXT("/World/Cover/")) });
		}
	}
	PlantTask = UE::Tasks::Launch(UE_SOURCE_LOCATION, [Search = MoveTemp(Search), Reach]()
	{
		TArray<FPlant> Found;
		TArray<TTuple<uint32, FIntVector>> Which;
		TMap<TTuple<uint32, FIntVector>, FWhole> Whole;
		for (const FRow& Row : Search)
		{
			for (int32 i = 0; i < Row.Data->Num(); i++)
			{
				const FMatrix& Its = (*Row.Data)[i].Transform;
				const FVector Foot = Row.At.TransformPosition(Its.GetOrigin());
				if (!Reach.IsInside(FVector2D(Foot)))
				{
					continue;
				}
				const FVector Scale = Its.GetScaleVector();
				const double Tall = Row.High * Scale.Z;
				if (Tall > LowPlant)
				{
					const FVector2f Size(static_cast<float>(Tall), static_cast<float>(Row.Wide * Scale.X));
					FPlant& One = Found.Add_GetRef({ Row.Rows, i, FTransform(Its), Foot, Size.X, Size.Y });
					One.bHolds = Row.bHolds;
					One.bPatch = Row.bPatch;
					Which.Add(MakeTuple(Row.Kind, FIntVector(FMath::RoundToInt32(Foot.X), FMath::RoundToInt32(Foot.Y), FMath::RoundToInt32(Foot.Z))));
					FWhole& All = Whole.FindOrAdd(Which.Last());
					All.Size = FVector2f::Max(All.Size, Size);
					All.Hangs = FMath::Min(All.Hangs, static_cast<float>(Row.Low * Scale.Z));
					All.bHolds |= Row.bHolds;
				}
			}
		}
		for (int32 i = 0; i < Found.Num(); i++)
		{
			const FWhole& All = Whole[Which[i]];
			Found[i].Top = All.Size.X;
			Found[i].Spread = All.Size.Y;
			Found[i].Hangs = All.Hangs < 1e5f ? All.Hangs : 0.f;
			Found[i].bTree = All.bHolds;
		}
		Found.Sort([](const FPlant& A, const FPlant& B) { return A.Tall > B.Tall; });
		return Found;
	});
}

void FGlpCrash::PressPlants()
{
	if (PlantTask.IsValid() && PlantTask.IsCompleted())
	{
		Plants = MoveTemp(PlantTask.GetResult());
		PlantTask = {};
		// The struck conifer's bare mesh is on its way before the cut that shows it.
		TArray<FSoftObjectPath> Wanted;
		for (const FPlant& Plant : Plants)
		{
			const UInstancedStaticMeshComponent* Rows = Plant.Rows.Get();
			if (const FString Bare = Rows && Plant.Top > YoungTall && Met(Plant) ? BareOf(Rows->GetStaticMesh()) : FString(); !Bare.IsEmpty())
			{
				Wanted.AddUnique(FSoftObjectPath(Bare));
			}
		}
		if (!Wanted.IsEmpty())
		{
			static FStreamableManager Manager;
			BareFetched = Manager.RequestAsyncLoad(Wanted, FStreamableDelegate());
		}
	}
	if (bReplays && Stand && !bCleared && !Plants.IsEmpty())
	{
		ClearView();
	}
	if (Plants.IsEmpty() || Struck < 0.0 || !(bWrecked || (bReplays && Shown > Struck - 0.4)))
	{
		return;
	}
	const FTransform Car = CarNow();
	const FBox3f Body = Metal.Body();
	for (FPlant& Plant : Plants)
	{
		if (Plant.bPressed || Plant.Index < 0 || Plant.bHolds || Plant.Top > TreeTall)
		{
			continue;
		}
		const FVector At = Car.InverseTransformPosition(Plant.Foot);
		UInstancedStaticMeshComponent* Rows = Plant.Rows.Get();
		if (!Rows || FMath::Abs(At.X) > Body.Max.X + 10.0 || At.Y < Body.Min.Y + 25.0 || At.Y > Body.Max.Y + 10.0 || FMath::Abs(At.Z) > 200.0)
		{
			continue;
		}
		if (LayPost && LayPost(Rows, Plant.Index, CarVelocity))
		{
			Plant.Index = INDEX_NONE;      // the roadside's from now on, in the replay too
			continue;
		}
		// As low as the car's floor, and spread; in its place, so that the engine need not sort the rows anew.
		Plant.bPressed = Plant.bChanged = true;
		FTransform Low = Plant.Rest;
		Low.SetScale3D(Low.GetScale3D() * FVector(1.15, 1.15, 13.0 / Plant.Tall));
		Rows->UpdateInstanceTransform(Plant.Index, Low, false, false, true);
	}
}

/**
 * Whoever photographs a wreck in the sagebrush treads down what stands in his way, and steps round a tree. The bushes and the trees between the replay's camera and the car are gone in the frame of the cut
 * to that camera, which has shown nothing of them yet, and stand again when the replay is over (RaisePlants). They are not pressed flat: a bush laid out before the lens is seen to be one.
 * The meadow is patches four metres wide: one that was taken away left a bare square with sharp edges, up to the tyres. They are shorter instead, up to the line of sight.
 *
 * The tree that was run into stays, it is what the picture is about. A broadleaved one keeps its leaves: few hang so low, and bare in summer it is seen to be. A conifer whose boughs come down to the car
 * hid the wreck behind its needles; without them it was a hat stand of long smooth rods, and its boughs hung through the windscreen (0.97). It is shown bare: grey dead boughs broken off short, a mesh of
 * its own in its place (ShowBare).
 */
void FGlpCrash::ClearView()
{
	bCleared = true;
	const FVector Eye = Stand.GetValue();
	const FBox3f Body = Metal.Body();
	const FVector2D From(Eye);
	struct FSight { FVector2D Ends[3]; double Low = 0.0, Far = 1.0; };
	TArray<FSight, TInlineAllocator<2>> Sights;
	for (const double Moment : { SeesFrom, SeesTo })
	{
		FRecord Then;
		if (!Body.IsValid || !At(Moment, Then))
		{
			continue;
		}
		const FTransform Car = PoseOf(Then.Position, Then.Turn);
		// From an arm's length behind the car to what its nose has met.
		const FVector Ahead = Car.TransformPosition(FVector(0.0, Body.Min.Y - 120.0, 0.0)), Back = Car.TransformPosition(FVector(0.0, Body.Max.Y + 40.0, 0.0));
		const double Low = Floor(Car.GetLocation()) + 32.0;      // grass before the tyres is as it should be
		Sights.Add({ { From, FVector2D(Ahead), FVector2D(Back) }, Low, FMath::Max(FMath::PointDistToSegment(FVector(From, 0.0), FVector(FVector2D(Ahead), 0.0), FVector(FVector2D(Back), 0.0)), 1.0) });
	}
	int32 Count = 0, Bared = 0;
	for (FPlant& Plant : Plants)
	{
		// A tree's leaves and its wood are two rows (leaf_wood.py) and must be judged alike, or one of them is left standing: only by what they share, the foot, the height, the spread and the kind.
		UInstancedStaticMeshComponent* Rows = Plant.Rows.Get();
		const UStaticMesh* Mesh = Rows ? Rows->GetStaticMesh().Get() : nullptr;
		const bool bTall = Plant.Top > YoungTall || (Plant.bTree && Plant.Top > TreeTall), bMet = Plant.Top > TreeTall && Met(Plant);
		const bool bConifer = Mesh && Mesh->GetName().StartsWith(TEXT("conifer_"));
		// A stump stays, as does a struck tree that is not to be shown bare.
		if (!Mesh || Plant.bPressed || Plant.Index < 0 || Plant.Spread < 12.f || (Plant.bTree && !bTall) || (bMet && !(bConifer && Plant.Top > YoungTall && Plant.Hangs < 160.f)))
		{
			continue;
		}
		if (bMet && Mesh->GetName().EndsWith(TEXT("_wood")) && !ShowBare(Plant))
		{
			continue;
		}
		// How far aside of the line of sight it is still in the picture's way: a conifer's boughs, a broadleaved tree's low limbs.
		const double Reach = !bTall ? 0.8 * Plant.Spread : bConifer ? 0.6 * Plant.Spread : FMath::Min(0.6 * Plant.Spread, 250.0);
		bool bBefore = bMet;
		const FVector2D Foot(Plant.Foot);
		double Free = UE_BIG_NUMBER;      // how tall it may be, cm
		for (const FSight& Sight : Sights)
		{
			double Off = 1e9, Turns[3];
			for (int32 i = 0; i < 3; i++)
			{
				const FVector2D& A = Sight.Ends[i];
				const FVector2D& B = Sight.Ends[(i + 1) % 3];
				Off = FMath::Min(Off, FMath::PointDistToSegment(FVector(Foot, 0.0), FVector(A, 0.0), FVector(B, 0.0)));
				Turns[i] = (B - A) ^ (Foot - A);
			}
			const bool bWithin = (Turns[0] > 0.0) == (Turns[1] > 0.0) && (Turns[1] > 0.0) == (Turns[2] > 0.0);
			if (bWithin || Off < Reach)
			{
				bBefore = true;      // behind the car too: its boughs reach over the nose
				// The line of sight comes down towards the car: over a patch it is lowest at the far edge.
				const double Out = FVector2D::Distance(From, Foot) + (Plant.bPatch ? 0.7 * Plant.Spread : 0.0);
				Free = FMath::Min(Free, FMath::Lerp(Eye.Z, Sight.Low, FMath::Min(Out / Sight.Far, 1.0)) - Plant.Foot.Z);
			}
		}
		if (bTall ? !bBefore : 0.95 * Plant.Top < Free)
		{
			continue;
		}
		// Of no size, in its place in the rows (FGlpRoadside::Show): a plant that is moved has the engine sort its whole row anew, tens of thousands of them, in the frame of the cut.
		FTransform Placed = Plant.Rest;
		Placed.SetScale3D(Plant.bPatch ? Placed.GetScale3D() * FVector(1.0, 1.0, FMath::Clamp(Free / Plant.Tall, 0.12, 1.0)) : FVector::ZeroVector);
		Plant.bPressed = !Plant.bPatch;
		Plant.bChanged = true;
		Rows->UpdateInstanceTransform(Plant.Index, Placed, false, false, true);
		(Plant.Top > TreeTall ? Bared : Count)++;
	}
	FRecord Then;
	At(SeesFrom - 0.1, Then);
	const FVector Looks = Eye - GlpSpace::SimToUnreal(Then.Position), Went = GlpSpace::SimToUnreal(Then.Velocity, 1.0);
	UE_LOG(LogGlpCrash, Log, TEXT("the replay is seen from %.1f m, %.0f degrees off the way it went, %.1f m over the ground; %d of %d plants are out of its way, and %d rows of trees; %d struck tree(s) bare"), Looks.Size2D() * 0.01,
		FMath::RadiansToDegrees(FMath::Acos(FMath::Clamp(Looks.GetSafeNormal2D() | Went.GetSafeNormal2D(), -1.0, 1.0))), (Eye.Z - Floor(Eye)) * 0.01, Count, Plants.Num(), Bared, BareTrees.Num());
}

FString FGlpCrash::BareOf(const UStaticMesh* Wood)
{
	const FString Name = Wood ? Wood->GetName() : FString();
	return Name.StartsWith(TEXT("conifer_")) && Name.EndsWith(TEXT("_wood")) ? FString::Printf(TEXT("/Game/World/Crash/Meshes/crash_trees/crash_trees/StaticMeshes/%s_bare.%s_bare"), *Name, *Name) : FString();
}

/** The struck conifer's bare mesh in the place of its wood; the caller takes the wood away. False when the level has none: the wood stays then. */
bool FGlpCrash::ShowBare(const FPlant& Plant)
{
	const UInstancedStaticMeshComponent* Rows = Plant.Rows.Get();
	AActor* Game = Owner.Get();
	const FString Name = Rows ? BareOf(Rows->GetStaticMesh()) : FString();
	UStaticMesh* Mesh = Name.IsEmpty() || !Game ? nullptr : LoadObject<UStaticMesh>(nullptr, *Name, nullptr, LOAD_NoWarn | LOAD_Quiet);
	if (!Mesh)
	{
		return false;
	}
	UStaticMeshComponent* Tree = NewObject<UStaticMeshComponent>(Game);
	Tree->SetStaticMesh(Mesh);
	Tree->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Tree->bVisibleInRayTracing = false;
	Tree->SetUsingAbsoluteLocation(true);
	Tree->SetUsingAbsoluteRotation(true);
	Tree->SetUsingAbsoluteScale(true);
	Tree->SetupAttachment(Game->GetRootComponent());
	Tree->SetWorldTransform(Plant.Rest * Rows->GetComponentTransform());
	Tree->RegisterComponent();
	BareTrees.Add(Tree);
	return true;
}

/**
 * The side windows that the boughs of the tree in the car's way have come in through, as bits (FGlpBlow::Boughs). From the seat they came in over the door past a whole pane. How far a tree's lower boughs
 * reach is its spread, for a conifer that carries them down to the windows' height; a broadleaved tree's row tells where its limbs are. The window is the line from the windscreen's foot to the driver's
 * shoulder.
 */
uint8 FGlpCrash::BoughsIn(const FGlpBlow& Blow)
{
	const FBox3f Body = Metal.Body();
	if (Blow.Struck != EGlpStruck::Trunk || !Stopper.bKnown || Stopper.bMoves || !Body.IsValid)
	{
		return 0;
	}
	FindRows();
	double Reach = 0.0;
	FLimbs Limbs;
	for (const TWeakObjectPtr<UInstancedStaticMeshComponent>& Row : PlantRows)
	{
		const UInstancedStaticMeshComponent* Seen = Row.Get();
		const UStaticMesh* Mesh = Seen ? Seen->GetStaticMesh().Get() : nullptr;
		FLimbs Its;
		const bool bLimbs = Its.Read(Seen);
		if (!Mesh || !(bLimbs || (Mesh->GetName().StartsWith(TEXT("conifer_")) && Mesh->GetName().EndsWith(TEXT("_leaf")))))
		{
			continue;
		}
		const FBox Box = Mesh->GetBoundingBox();
		const FTransform At = Seen->GetComponentTransform();
		for (const FInstancedStaticMeshInstanceData& One : Seen->PerInstanceSMData)
		{
			if (FVector::DistSquared2D(At.TransformPosition(One.Transform.GetOrigin()), Stopper.Foot) < FMath::Square(60.0))
			{
				if (bLimbs)
				{
					Limbs = Its;
					Limbs.Tree = FTransform(One.Transform) * At;
					continue;
				}
				const FVector Scale = One.Transform.GetScaleVector();
				Reach = FMath::Max(Reach, Box.Min.Z * Scale.Z < 120.0 ? 0.25 * (Box.GetSize().X + Box.GetSize().Y) * Scale.X : 0.0);
			}
		}
	}
	const FVector Foot = CarNow().InverseTransformPosition(Stopper.Foot);
	uint8 In = 0;
	for (int32 Side = 0; Side < 2; Side++)
	{
		const double X = (Side ? 0.80 : -0.80) * Body.Max.X, Front = FMath::Lerp(Body.Min.Y, Body.Max.Y, 0.38), Back = FMath::Lerp(Body.Min.Y, Body.Max.Y, 0.58);
		if (FMath::PointDistToSegment(FVector(Foot.X, Foot.Y, 0.0), FVector(X, Front, 0.0), FVector(X, Back, 0.0)) < 0.75 * Reach ||
			Limbs.Lost(CarNow().TransformPosition(FVector(X, Front, 0.0)), CarNow().TransformPosition(FVector(X, Back, 0.0))) > 0.03)
		{
			In |= Side ? 2 : 1;
		}
	}
	return In;
}

/** How much of what stands at a place the plants keep from an eye: 0 nothing, more for a tree's branches, much for a trunk. A bush costs next to nothing, it is taken away (ClearView); a stump stays. */
double FGlpCrash::Hidden(const FVector& Eye, const FVector& Seen, const TArray<FGlpFence>& Fences) const
{
	const FVector2D From(Eye), Way = FVector2D(Seen) - From;
	const double Long = FMath::Max(Way.SizeSquared(), 1.0);
	double Sum = 0.0;
	for (const FGlpFence& Fence : Fences)
	{
		const FVector2D To = FVector2D(Fence.From) - From, Along = FVector2D(Fence.To) - FVector2D(Fence.From);
		if (const double Cross = Way ^ Along; FMath::Abs(Cross) > 1.0)
		{
			const double Share = (To ^ Along) / Cross, There = (To ^ Way) / Cross;
			if (Share > 0.0 && Share < 1.0 && There > -0.05 && There < 1.05 && FMath::Lerp(Eye.Z, Seen.Z, Share) < FMath::Lerp(Fence.From.Z, Fence.To.Z, There) + Fence.Top + 10.0)
			{
				Sum += Fence.bRails ? 1.6 : 0.5;
			}
		}
		if (FMath::PointDistToSegment(FVector(From, 0.0), FVector(Fence.From.X, Fence.From.Y, 0.0), FVector(Fence.To.X, Fence.To.Y, 0.0)) < 130.0)
		{
			Sum += 2.5;      // the lens among the rails
		}
	}
	for (const FPlant& Plant : Plants)
	{
		if (Plant.Tall < 75.f)
		{
			break;      // the tallest come first; the rest stands below the line of sight
		}
		const FVector2D To = FVector2D(Plant.Foot) - From;
		const double Share = (To | Way) / Long;
		const bool bTree = Plant.Top > (Plant.bTree ? TreeTall : YoungTall), bPost = Plant.Spread < 12.f;      // a young one costs what a bush costs
		if (To.Size() < 0.6 * Plant.Wide + 40.0 && Plant.Foot.Z + 0.8 * Plant.Tall > Eye.Z - 50.0)
		{
			Sum += bTree && !Met(Plant) ? 0.6 : bTree || bPost || Plant.bHolds ? 5.0 : 0.2;      // in the bush itself, or in a tree that goes with it
			continue;
		}
		if (bTree && !Met(Plant))
		{
			// It is taken out of the picture (ClearView). A place that needs none of that is a little better, no more: the one from which nothing had to go looked at the wreck's sound end.
			Sum += Share > 0.0 && Share < 1.0 && (To - Way * Share).Size() < 0.5 * Plant.Wide ? 0.25 : 0.0;
			continue;
		}
		if (bTree)
		{
			const double Full = FMath::Sqrt(Long), Aside = FMath::Abs(Way ^ To) / Full, Boughs = 0.45 * Plant.Wide;
			Sum += Share > 0.0 && Share < 1.0 && Aside < 45.0 ? 15.0 : Share > 0.0 && Share < 0.8 && Aside < 0.7 * Plant.Wide ? 3.0 * (1.0 - Aside / (0.7 * Plant.Wide)) : 0.0;
			// A car that has run into it stands under its boughs, whichever side of the car the foot is on from here: what counts is how much of the way goes through them. (Asked only for trees before the
			// car, the search found the places best from where the struck one stood a hand's breadth behind it, and those are beside the car or at its tail.)
			// Every tree is asked twice here: its leaves and its wood are two rows (leaf_wood.py).
			const double Half = FMath::Sqrt(FMath::Max(Boughs * Boughs - Aside * Aside, 0.0));
			Sum += 0.0011 * FMath::Max(FMath::Min(Share * Full + Half, Full) - FMath::Max(Share * Full - Half, 0.0), 0.0);
			// Farther out they hang down to where cattle browse: one sees in under them only.
			for (double Part = 0.1; Part < 0.95; Part += 0.2)
			{
				Sum += (To - Way * Part).Size() < 0.9 * Plant.Wide && FMath::Lerp(Eye.Z, Seen.Z, Part) > Plant.Foot.Z + 125.0 ? 0.5 : 0.0;
			}
			continue;
		}
		if (Share < 0.0 || Share > 1.0)
		{
			continue;
		}
		const double Off = (To - Way * Share).Size();
		if (bPost)
		{
			// A post hides nothing from afar; a metre before the lens it stood across a third of the picture.
			const double Near = To.Size();
			Sum += Near < 280.0 && Off < 0.6 * Near ? 1.0 + 4.0 * (1.0 - Near / 280.0) : 0.0;
			continue;
		}
		Sum += Off < 0.75 * Plant.Wide ? (Plant.bHolds ? 1.2 : 0.12) * FMath::Clamp((Plant.Foot.Z + 0.9 * Plant.Tall - FMath::Lerp(Eye.Z, Seen.Z, Share)) / 35.0, 0.0, 1.0) : 0.0;
	}
	return Sum;
}

void FGlpCrash::RaisePlants(bool bForget)
{
	if (bForget && PlantTask.IsValid())
	{
		PlantTask.Wait();
		PlantTask = {};
	}
	for (FPlant& Plant : Plants)
	{
		if (UInstancedStaticMeshComponent* Rows = Plant.Rows.Get(); Rows && Plant.bChanged)
		{
			Rows->UpdateInstanceTransform(Plant.Index, Plant.Rest, false, false, true);
		}
		Plant.bPressed = Plant.bChanged = false;
	}
	for (const TWeakObjectPtr<UStaticMeshComponent>& Bare : BareTrees)
	{
		if (UStaticMeshComponent* Tree = Bare.Get())
		{
			Tree->DestroyComponent();
		}
	}
	BareTrees.Reset();
	if (bForget)
	{
		Plants.Reset();
		BareFetched.Reset();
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
	Frame.Soil = 0;
	for (int32 i = 0; i < 4; i++)
	{
		Frame.Soil += State.wheel_contact[i] != 0 && State.wheel_surface[i] == GLP_SURFACE_GRASS ? 1 : 0;
	}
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
	MoveStruck(Frame, true);
	if (Wreck.Way != FWreck::Simulated && Struck >= 0.0)
	{
		// After the others: the wreck leans on one of them.
		MoveWreck(Clock - Wreck.Moved);
		Frame.Position = Wreck.Place;
		Frame.Turn = Wreck.Turn;
		Frame.Velocity = Wreck.Speed;
		Frame.Speed = static_cast<float>(Wreck.Speed | Wreck.Turn.RotateVector(FVector::ZAxisVector));
		Settle(Frame.Travel, 1.0 - FMath::Exp((Struck - Clock) / 0.1));
		// The ground of the blow, not what the simulation's own car, which nobody sees, has skidded on to: the wreck on the asphalt raised a meadow's dust and scraped without sparks.
		Frame.Soil = Ring[(Next + RingSize - 2) % RingSize].Soil;
	}
	Frame.Plain = Frame.Position;
	Frame.PlainTurn = Frame.Turn;
	Thrown(Clock, Frame.Position, Frame.Turn, Frame.Travel);
}

/** The land's height, m. */
double FGlpCrash::Land(const FVector& Place, double Otherwise) const
{
	float Height = 0.f;
	return Session && Library->GroundHeight(Session, static_cast<float>(Place.X), static_cast<float>(Place.Z), &Height) == 0 ? static_cast<double>(Height) : Otherwise;
}

/**
 * What a car stands on at a place: the land's height, m, and its normal. The simulation answers with the height of the road's nearest frame, and from frame to frame that is a stair on every slope, up to a hand's
 * breadth high: nine heights over a car's length take it out. Where they lie further apart the land has an edge there, and the place's own height holds.
 */
double FGlpCrash::Under(const FVector& Place, double Otherwise, FVector& Normal) const
{
	constexpr double Apart = 1.5;
	const double Here = Land(Place, Otherwise);
	double Sum = 0.0, East = 0.0, North = 0.0;
	for (int32 i = 0; i < 9; i++)
	{
		const double X = i % 3 - 1, Z = i / 3 - 1, Height = i == 4 ? Here : Land(Place + FVector(X * Apart, 0.0, Z * Apart), Here);
		Sum += Height;
		East += X * Height;
		North += Z * Height;
	}
	Normal = FVector(-East, 6.0 * Apart, -North).GetSafeNormal(UE_SMALL_NUMBER, FVector::YAxisVector);
	return FMath::Abs(Sum / 9.0 - Here) < 0.12 ? Sum / 9.0 : Here;
}

FVector FGlpCrash::SlopeAt(const FVector& Place) const
{
	FVector Normal;
	Under(Place, 0.0, Normal);
	return Normal;
}

/** How much higher than the land what a car stands on lies, m, by where its centre of gravity was and how far its springs were pressed: over a crest they lift it by as much as a road does. */
double FGlpCrash::OverLand(const FVector& Place, const float Travel[4]) const
{
	FVector Normal;
	const double Rise = View ? -View->GroundZ() * 0.01 : 0.6, Rests = Spec.suspension_rest + Spec.wheel_radius - Spec.hub_height - Spec.cg_height;
	return Place.Y - Under(Place, Place.Y - Rise, Normal) - Rise + 0.25 * (Travel[0] + Travel[1] + Travel[2] + Travel[3]) - Rests;
}

/** The springs of a wreck that is moved here: they settle under its weight, or hang where it does not stand on them. */
void FGlpCrash::Settle(float Travel[4], double Share) const
{
	const float Upright = static_cast<float>(FMath::SmoothStep(0.3, 0.9, Wreck.Turn.RotateVector(FVector::YAxisVector).Y)), Rests = Upright * FMath::Max(Spec.suspension_rest + Spec.wheel_radius - Spec.hub_height - Spec.cg_height, 0.f);
	for (int32 i = 0; i < 4; i++)
	{
		Travel[i] = FMath::Lerp(Travel[i], Rests, static_cast<float>(Share));
	}
}

/** The height of what the wreck is on, where it is now. */
double FGlpCrash::Lies() const
{
	return Wreck.Laid.Y - (Wreck.Level.X * (Wreck.Place.X - Wreck.Laid.X) + Wreck.Level.Z * (Wreck.Place.Z - Wreck.Laid.Z)) / FMath::Max(Wreck.Level.Y, 0.2) + Wreck.Lift;
}

/** On tyres that no longer turn, or on its sills, a wreck slows at some seven tenths of gravity; before something solid it stops sooner. */
double FGlpCrash::BrakeFor(const FVector& Place, const FVector& Speed) const
{
	double Free = 1e3;
	const FVector Way = FVector(Speed.X, 0.0, Speed.Z).GetSafeNormal();
	TArray<glp_prop> Props;
	Props.SetNum(FMath::Max(Library->Props(Session, nullptr, 0), 1));
	const int32 Count = FMath::Min(Library->Props(Session, Props.GetData(), Props.Num()), Props.Num());
	for (int32 i = 0; i < Count; i++)
	{
		const FVector Off = SimVector(Props[i].position) - Place;
		const double Half = Props[i].kind == GLP_PROP_TREE ? 0.3 : 0.5 * FMath::Max(Props[i].size[0], Props[i].size[2]), Along = Off | Way;
		if (Solid(Props[i].kind) && Along > 0.0 && (FVector(Off.X, 0.0, Off.Z) - Way * Along).Size() < Half + 1.0)
		{
			Free = FMath::Min(Free, FMath::Max(Along - Half - 2.2, 0.05));
		}
	}
	// The fences, poles and trunks beside the road too: the simulation, which would have broken them, has done with the wreck by then.
	if (AskFreeWay)
	{
		Free = FMath::Min(Free, FMath::Max(AskFreeWay(Place, Way, 0.85) - 2.4, 0.05));
	}
	return FMath::Max(7.0, 0.5 * (Speed.X * Speed.X + Speed.Z * Speed.Z) / Free);
}

/** Half the drawn body's width, height and length (m), and how far its middle lies ahead of the centre of gravity. */
FVector FGlpCrash::Outline(double& Forward) const
{
	const FBox3f Body = Metal.Body().IsValid ? Metal.Body() : FBox3f(FVector3f(-85.f, -200.f, -40.f), FVector3f(85.f, 200.f, 90.f));
	Forward = -0.005 * (Body.Min.Y + Body.Max.Y);
	return FVector(Body.Max.X - Body.Min.X, Body.Max.Z - Body.Min.Z, Body.Max.Y - Body.Min.Y) * 0.005;
}

/**
 * After a blow between two that move: whether the wreck is moved here, and how it leaves the blow. Both keep what the impulse leaves them, as two lumps that crush and hardly bounce.
 * Was: the car's velocity before it.
 */
void FGlpCrash::TakeWreck(const FGlpBlow& Blow, const glp_state& State, const FVector& Was)
{
	Wreck = FWreck();
	if (Hit.Drone == INDEX_NONE || (!Hit.bHeavy && (SimVector(State.velocity) - Was).Size() > 3.0))
	{
		return;
	}
	constexpr double Own = 1200.0;              // kg, as in HitDrone
	Wreck.Way = FWreck::Slides;
	Wreck.Moved = Clock;
	Wreck.Place = SimVector(State.position);
	Wreck.Turn = SimQuat(State.orientation);
	Wreck.Slope = SlopeAt(Wreck.Place);
	const double Over = OverLand(Wreck.Place, State.wheel_compression);
	Wreck.bDeck = Over > 0.4;
	Wreck.Lift = FMath::Clamp(Over, -0.1, 0.2);
	FVector Push = Wreck.Turn.RotateVector(FVector(Blow.Push.X, Blow.Push.Z, -Blow.Push.Y));      // out of the other, into the car
	const double Share = Grip(Caught);
	const FVector Past = Wreck.Turn.RotateVector(FVector::XAxisVector) * GoesBy;
	double Impulse = Share * 1.1 * Blow.Speed / (1.0 / Own + 1.0 / 1250.0);
	Wreck.Speed = Was + Past * (4.0 * (1.0 - Share));
	if (Hit.bHeavy)
	{
		// Of the two ways in which they lie side by side it is the one they came together along last whose face was struck.
		double Forward = 0.0;
		const FVector Half = Outline(Forward), Along = Wreck.Turn.RotateVector(FVector::ZAxisVector), Off = Hit.Turn.UnrotateVector(Wreck.Place + Along * Forward - Hit.Position), Came = Hit.Turn.UnrotateVector(Was - Hit.Velocity);
		const FVector Right = Hit.Turn.UnrotateVector(Wreck.Turn.RotateVector(FVector::XAxisVector)), Ahead = Hit.Turn.UnrotateVector(Along);
		const double OverX = Hit.Half.X + FMath::Abs(Right.X) * Half.X + FMath::Abs(Ahead.X) * Half.Z - FMath::Abs(Off.X), OverZ = Hit.Half.Z + FMath::Abs(Right.Z) * Half.X + FMath::Abs(Ahead.Z) * Half.Z - FMath::Abs(Off.Z);
		Hit.Face = FMath::Max(OverX, 0.0) / FMath::Max(FMath::Abs(Came.X), 0.1) < FMath::Max(OverZ, 0.0) / FMath::Max(FMath::Abs(Came.Z), 0.1) ? 0 : 2;
		Push = Hit.Turn.RotateVector((Hit.Face == 0 ? FVector::XAxisVector : FVector::ZAxisVector) * (Off[Hit.Face] < 0.0 ? -1.0 : 1.0));
		const FVector Relative = Was - Hit.Velocity;
		const double Closing = FMath::Max(-(Relative | Push), 0.0), Mass = 11000.0;
		Impulse = Share * 1.05 * Closing / (1.0 / Own + 1.0 / Mass);
		const FVector Slides = Relative + Push * Closing;
		Wreck.Speed -= Slides.GetClampedToMaxSize(FMath::Min(0.5 * Impulse / Own, 0.6 * Slides.Size()));
		Hit.Pace = FMath::Max(Hit.Pace - (Push | Hit.Turn.RotateVector(FVector::ZAxisVector)) * Impulse / Mass, 0.0);
		Hit.Velocity = Hit.Turn.RotateVector(FVector::ZAxisVector) * Hit.Pace;
		Surge = -Push * (Blow.Depth * 0.01 * 0.92 * Share);
		if (Hit.Face == 2 && Caught < 0.3)
		{
			// A clipped corner: it gets past, along the flank.
			Hit.Face = 0;
		}
		else if (Hit.bBends)
		{
			// The struck face stands back by what it gave, or the wreck would be pushed along by the air before a dent.
			Hit.Half[Hit.Face] -= 0.006 * Hit.Blow.Depth;
		}
	}
	Wreck.Speed += Push * (Impulse / Own);
	Wreck.Speed.Y = FMath::Min(Wreck.Speed.Y, 0.0);
	// The crush zone spreads a blow over the whole face, so it turns the car by a third of what one at the touch would; a corner's turns it more.
	const FVector Arm = Wreck.Turn.RotateVector(FVector(Blow.Point.X, 0.0, -Blow.Point.Y) * 0.01);
	Wreck.Spin = FVector(0.0, FMath::Clamp((0.7 - 0.4 * Share) * FVector::CrossProduct(Arm, Push * Impulse).Y / (Own * 1.75), -4.0 + 1.5 * Share, 4.0 - 1.5 * Share), 0.0);
	Wreck.Brake = Hit.bHeavy ? 7.0 : BrakeFor(Wreck.Place, Wreck.Speed);
	FRecord& Frame = Ring[(Next + RingSize - 1) % RingSize];
	Frame.Velocity = Now.Velocity = Wreck.Speed;       // what flies off goes with the car as it is thrown, not as it came
}

/** How much higher than the land's own height the road lies at a place, up to a hand's breadth for some twenty metres where two roads part: the car has driven there itself just before, or near by, and that is recorded. */
double FGlpCrash::LiftAt(const FVector& Place, double Otherwise) const
{
	double Best = 144.0;
	const FRecord* Near = nullptr;
	for (int32 Back = 0; Back < Held; Back += 2)
	{
		const FRecord& Frame = Ring[(Next + RingSize - 1 - Back) % RingSize];
		if (Frame.Time >= Struck || Frame.Time < Struck - 3.0 || !(Frame.Contact[0] || Frame.Contact[1]) || !(Frame.Contact[2] || Frame.Contact[3]))
		{
			continue;
		}
		if (const double Far = FMath::Square(Frame.Plain.X - Place.X) + FMath::Square(Frame.Plain.Z - Place.Z); Far < Best)
		{
			Best = Far;
			Near = &Frame;
		}
	}
	return Near ? FMath::Clamp(OverLand(Near->Plain, Near->Travel), -0.1, 0.2) : Otherwise;
}

void FGlpCrash::MoveWreck(double Seconds)
{
	if (FMath::Square(Wreck.Place.X - Wreck.Laid.X) + FMath::Square(Wreck.Place.Z - Wreck.Laid.Z) > 0.04)
	{
		Wreck.Lift = Wreck.bDeck ? 0.0 : LiftAt(Wreck.Place, Wreck.Lift);
		Wreck.Laid = Wreck.Place;
		Wreck.Laid.Y = Under(Wreck.Place, Wreck.Place.Y - (View ? -View->GroundZ() * 0.01 : 0.6), Wreck.Level);
	}
	for (double Left = Seconds; Left > 1e-6; Left -= 1.0 / 240.0)
	{
		const double H = FMath::Min(Left, 1.0 / 240.0);
		if (Wreck.Way == FWreck::Tumbles)
		{
			Tumble(H);
		}
		else
		{
			Slide(H);
		}
	}
	HoldOff();
	Wreck.Moved = Clock;
}

/** On its wheels or its sills over the ground, turning about its own up. */
void FGlpCrash::Slide(double H)
{
	const double Rise = View ? -View->GroundZ() * 0.01 : 0.6;
	const double Fast = FMath::Sqrt(Wreck.Speed.X * Wreck.Speed.X + Wreck.Speed.Z * Wreck.Speed.Z), Height = Lies() + Rise;
	if (!Wreck.bDeck && Wreck.Place.Y > Height + 0.08)
	{
		Wreck.Speed.Y -= 9.81 * H;
		Wreck.Place += Wreck.Speed * H;
		Wreck.Place.Y = FMath::Max(Wreck.Place.Y, Height);
	}
	else
	{
		const double Slower = Fast > 1e-3 ? FMath::Max(1.0 - Wreck.Brake * H / Fast, 0.0) : 0.0;
		Wreck.Speed = FVector(Wreck.Speed.X * Slower, 0.0, Wreck.Speed.Z * Slower);
		Wreck.Place += Wreck.Speed * H;
		Wreck.Spin = FVector(0.0, FMath::Sign(Wreck.Spin.Y) * FMath::Max(FMath::Abs(Wreck.Spin.Y) - 4.0 * H, 0.0), 0.0);
		if (!Wreck.bDeck)
		{
			Wreck.Place.Y = FMath::Lerp(Wreck.Place.Y, Lies() + Rise, 1.0 - FMath::Exp(-14.0 * H));
			const FVector Level = FMath::Lerp(Wreck.Slope, Wreck.Level, 1.0 - FMath::Exp(-14.0 * H)).GetSafeNormal(UE_SMALL_NUMBER, FVector::YAxisVector);
			Wreck.Turn = FQuat::FindBetweenNormals(Wreck.Slope, Level) * Wreck.Turn;
			Wreck.Slope = Level;
		}
	}
	Wreck.Turn = (FQuat(FVector::YAxisVector, Wreck.Spin.Y * H) * Wreck.Turn).GetNormalized();
}

/** End over end or on its roof: a rigid car, its weight spread over its box, on its wheels, its bumpers' corners and its roof's. */
void FGlpCrash::Tumble(double H)
{
	double Forward = 0.0;
	const FVector Half = Outline(Forward);
	const FBox3f Body = Metal.Body().IsValid ? Metal.Body() : FBox3f(FVector3f(-85.f, -200.f, -40.f), FVector3f(85.f, 200.f, 90.f));
	const double Rise = View ? -View->GroundZ() * 0.01 : 0.6, Top = Body.Max.Z * 0.01, Belt = (Body.Min.Z + 0.35 * (Body.Max.Z - Body.Min.Z)) * 0.01;
	const double Fore = Forward + 0.96 * Half.Z, Aft = Forward - 0.96 * Half.Z;
	const FVector Points[] = {
		{ -0.82 * Half.X, -Rise, Fore - 0.38 * Half.Z }, { 0.82 * Half.X, -Rise, Fore - 0.38 * Half.Z }, { -0.82 * Half.X, -Rise, Aft + 0.38 * Half.Z }, { 0.82 * Half.X, -Rise, Aft + 0.38 * Half.Z },
		{ -0.93 * Half.X, Belt, Fore }, { 0.93 * Half.X, Belt, Fore }, { -0.93 * Half.X, Belt, Aft }, { 0.93 * Half.X, Belt, Aft },
		{ -0.66 * Half.X, Top, Forward + 0.12 * Half.Z }, { 0.66 * Half.X, Top, Forward + 0.12 * Half.Z }, { -0.66 * Half.X, Top, Forward - 0.68 * Half.Z }, { 0.66 * Half.X, Top, Forward - 0.68 * Half.Z } };
	const FVector Square = Half * Half;
	const FVector Inverse(2.4 / (Square.Y + Square.Z), 2.4 / (Square.X + Square.Z), 2.4 / (Square.X + Square.Y));      // of a unit mass, a quarter more than a solid box's
	auto Yield = [this, &Inverse](const FVector& Arm, const FVector& Way) { return Wreck.Turn.RotateVector(Wreck.Turn.UnrotateVector(FVector::CrossProduct(Arm, Way)) * Inverse); };
	const FVector Foot(Wreck.Place.X, Wreck.bDeck ? Wreck.Deck : Lies(), Wreck.Place.Z);
	const FVector Level = Wreck.bDeck ? FVector::YAxisVector : Wreck.Level;
	Wreck.Speed.Y -= 9.81 * H;
	Wreck.Place += Wreck.Speed * H;
	if (const double Angle = Wreck.Spin.Size() * H; Angle > 1e-7)
	{
		Wreck.Turn = (FQuat(Wreck.Spin.GetSafeNormal(), Angle) * Wreck.Turn).GetNormalized();
	}
	double Deepest = 0.0;
	for (const FVector& Point : Points)
	{
		const FVector Arm = Wreck.Turn.RotateVector(Point);
		const double Deep = (Foot - Wreck.Place - Arm) | Level;
		if (Deep <= 0.0)
		{
			continue;
		}
		Deepest = FMath::Max(Deepest, Deep);
		const FVector Moves = Wreck.Speed + FVector::CrossProduct(Wreck.Spin, Arm);
		const double Into = Moves | Level;
		if (Into >= 0.0)
		{
			continue;
		}
		const double Push = -(Into < -1.5 ? 1.15 : 1.0) * Into / (1.0 + (FVector::CrossProduct(Yield(Arm, Level), Arm) | Level));
		Wreck.Speed += Level * Push;
		Wreck.Spin += Yield(Arm, Level) * Push;
		const FVector Rubs = Moves - Level * Into;
		if (const double Rubbing = Rubs.Size(); Rubbing > 0.01)
		{
			const FVector Way = -Rubs / Rubbing;
			const double Hold = FMath::Min(0.6 * Push, Rubbing / (1.0 + (FVector::CrossProduct(Yield(Arm, Way), Arm) | Way)));
			Wreck.Speed += Way * Hold;
			Wreck.Spin += Yield(Arm, Way) * Hold;
		}
	}
	// Out of the ground at walking pace: what the simulation left in it does not jump.
	Wreck.Place += Level * FMath::Min(0.2 * Deepest, 1.5 * H);
	if (Deepest > 0.0)
	{
		Wreck.Spin *= FMath::Exp(-0.8 * H);      // sheet metal and earth take some of it
	}
}

/** A truck's face keeps the wreck out and takes it along: the wreck's locked wheels slow it more than the truck's brakes do the truck. */
void FGlpCrash::HoldOff()
{
	if (!Hit.bHeavy)
	{
		return;
	}
	double Forward = 0.0;
	const FVector Half = Outline(Forward), Along = Wreck.Turn.RotateVector(FVector::ZAxisVector);
	const FVector Off = Hit.Turn.UnrotateVector(Wreck.Place + Along * Forward - Hit.Position), Right = Hit.Turn.UnrotateVector(Wreck.Turn.RotateVector(FVector::XAxisVector)), Ahead = Hit.Turn.UnrotateVector(Along);
	const FVector Over(Hit.Half.X + FMath::Abs(Right.X) * Half.X + FMath::Abs(Ahead.X) * Half.Z - FMath::Abs(Off.X), 0.0, Hit.Half.Z + FMath::Abs(Right.Z) * Half.X + FMath::Abs(Ahead.Z) * Half.Z - FMath::Abs(Off.Z));
	if (Over.X <= 0.0 || Over.Z <= 0.0 || FMath::Abs(Off.Y) > 3.0)
	{
		return;
	}
	const FVector Out = Hit.Turn.RotateVector((Hit.Face == 0 ? FVector::XAxisVector : FVector::ZAxisVector) * (Off[Hit.Face] < 0.0 ? -1.0 : 1.0));
	Wreck.Place += Out * Over[Hit.Face];
	if (const double Into = (Wreck.Speed - Hit.Velocity) | Out; Into < 0.0)
	{
		Wreck.Speed -= Out * Into;
		const FVector Relative = Wreck.Speed - Hit.Velocity;
		Wreck.Speed -= (Relative - Out * (Relative | Out)).GetClampedToMaxSize(-0.5 * Into);
	}
}

/**
 * The simulation gives a wreck two seconds, and one that was struck a glancing blow at speed still slides at their end: it and everybody else would stand still at once for the rest of the
 * replay. So the recording goes on here for as long as the replay shows: the wreck slides to a stop, the others go on as they went.
 */
void FGlpCrash::GoOn()
{
	const double Until = Struck + After, Step = 1.0 / 60.0, Back = 0.2;
	if (Held < 8 || Struck < 0.0 || Clock >= Until || !Session)
	{
		return;
	}
	const FRecord Last = Ring[(Next + RingSize - 1) % RingSize];
	FRecord Before, Just;
	At(Clock - Back, Before);
	At(Clock - 0.05, Just);
	auto TurnRate = [Back](const FQuat& Was, const FQuat& Is)
	{
		const FVector A = Was.RotateVector(FVector::ZAxisVector), B = Is.RotateVector(FVector::ZAxisVector);
		return FMath::FindDeltaAngleRadians(FMath::Atan2(A.X, A.Z), FMath::Atan2(B.X, B.Z)) / Back;
	};
	if (Wreck.Way == FWreck::Simulated)
	{
		Wreck.Place = Last.Plain;
		Wreck.Turn = Last.PlainTurn;
		Wreck.Speed = Last.Velocity;
		Wreck.Slope = SlopeAt(Last.Plain);
		FQuat Turned = Last.PlainTurn * Just.PlainTurn.Inverse();
		Turned.EnforceShortestArcWith(FQuat::Identity);
		Wreck.Spin = (Turned.ToRotationVector() / FMath::Max(Clock - Just.Time, 0.01)).GetClampedToMaxSize(9.0);
		const double Rise = View ? -View->GroundZ() * 0.01 : 0.6, Over = OverLand(Wreck.Place, Last.Travel);
		const bool bStands = Last.Contact[0] || Last.Contact[1] || Last.Contact[2] || Last.Contact[3];
		Wreck.bDeck = Over > 0.4 && bStands;
		Wreck.Lift = bStands ? FMath::Clamp(Over, -0.1, 0.2) : 0.0;
		// One that lies or rolls over goes on doing so.
		const FVector Up = Wreck.Turn.RotateVector(FVector::YAxisVector);
		Wreck.Way = (Up | Wreck.Slope) < 0.93 || (Wreck.Spin - Up * (Wreck.Spin | Up)).Size() > 0.8 ? FWreck::Tumbles : FWreck::Slides;
		Wreck.Brake = BrakeFor(Wreck.Place, Wreck.Speed);
		Wreck.Deck = Wreck.Place.Y - Rise;
	}
	Wreck.Moved = Clock;
	float Travel[4];
	FMemory::Memcpy(Travel, Last.Travel, sizeof(Travel));
	struct FGoes { FVector Speed = FVector::ZeroVector; double Rate = 0.0, Height = 0.0; bool bGround = false; };
	TArray<FGoes> Goes[Kinds];
	for (int32 Kind = 0; Kind < Kinds; Kind++)
	{
		Goes[Kind].SetNum(Last.Bodies[Kind].Num());
		for (int32 i = 0; i < Goes[Kind].Num() && i < Before.Bodies[Kind].Num(); i++)
		{
			const glp_body& Is = Last.Bodies[Kind][i];
			const glp_body& Was = Before.Bodies[Kind][i];
			FGoes& Its = Goes[Kind][i];
			Its.Speed = (SimVector(Is.position) - SimVector(Was.position)) / Back;
			if (Its.Speed.SizeSquared() > 4900.0)
			{
				Its.Speed = FVector::ZeroVector;      // set down somewhere else in between
				continue;
			}
			Its.Rate = FMath::Clamp(TurnRate(SimQuat(Was.orientation), SimQuat(Is.orientation)), -1.5, 1.5);
			Its.Height = Is.position[1] - Land(SimVector(Is.position), -1e6);
			Its.bGround = Kind != Wagons && Its.Height > -0.2 && Its.Height < 1.3;
		}
	}
	FRecord Frame = Last;
	while (Clock < Until)
	{
		Clock += Step;
		Frame.Time = Clock;
		for (int32 Kind = 0; Kind < Kinds; Kind++)
		{
			for (int32 i = 0; i < Goes[Kind].Num(); i++)
			{
				glp_body& Body = Frame.Bodies[Kind][i];
				FGoes& Its = Goes[Kind][i];
				const FQuat Bend(FVector::YAxisVector, Its.Rate * Step);
				Its.Speed = Bend.RotateVector(Its.Speed);
				FVector Where = SimVector(Body.position) + Its.Speed * Step;
				Where.Y = Its.bGround ? Land(Where, Where.Y - Its.Height) + Its.Height : Where.Y;
				const FQuat Round = Bend * SimQuat(Body.orientation);
				for (int32 Axis = 0; Axis < 3; Axis++)
				{
					Body.position[Axis] = static_cast<float>(Where[Axis]);
				}
				Body.orientation[0] = static_cast<float>(Round.X);
				Body.orientation[1] = static_cast<float>(Round.Y);
				Body.orientation[2] = static_cast<float>(Round.Z);
				Body.orientation[3] = static_cast<float>(Round.W);
			}
		}
		MoveStruck(Frame, false);
		MoveWreck(Step);
		Frame.Position = Frame.Plain = Wreck.Place;
		Frame.Turn = Frame.PlainTurn = Wreck.Turn;
		Frame.Velocity = Wreck.Speed;
		Frame.Speed = static_cast<float>(Wreck.Speed | Wreck.Turn.RotateVector(FVector::ZAxisVector));
		Settle(Travel, 1.0 - FMath::Exp(-Step / 0.15));
		FMemory::Memcpy(Frame.Travel, Travel, sizeof(Frame.Travel));
		FRecord& Kept = Ring[Next];
		Next = (Next + 1) % RingSize;
		Held = FMath::Min(Held + 1, RingSize);
		Kept = Frame;
		Thrown(Clock, Kept.Position, Kept.Turn, Kept.Travel);
	}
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
	Between.Plain = FMath::Lerp(A.Plain, B.Plain, T);
	Between.PlainTurn = FQuat::Slerp(A.PlainTurn, B.PlainTurn, T);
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

/** Braked evenly over the crush, so fast at first. */
double FGlpCrash::SurgeShare(double Time) const
{
	if (Struck < 0.0 || Time <= Struck)
	{
		return 0.0;
	}
	return 1.0 - FMath::Square(1.0 - FMath::Min((Time - Struck) / FMath::Max(SurgeSeconds, 0.01f), 1.0));
}

/** The end that was not struck comes up in a throw, falls, and rocks on its springs until it is still. */
double FGlpCrash::Nodded(double Time) const
{
	const double Since = Time - Struck - 0.015;
	if (Nod == 0.0 || Struck < 0.0 || Since <= 0.0)
	{
		return 0.0;
	}
	const double Up = FMath::Sqrt(2.0 * AxleApart * FMath::Abs(FMath::Sin(Nod)) / 9.81);
	if (Since < 2.0 * Up)
	{
		return Nod * (1.0 - FMath::Square((Since - Up) / Up));
	}
	const double Down = Since - 2.0 * Up;
	return -0.24 * Nod * FMath::Sin(12.5 * Down) * FMath::Exp(-4.5 * Down);
}

/** A pose of the simulation's, and its wheels' travel, as the blow leaves them at that time. */
void FGlpCrash::Thrown(double Time, FVector& Position, FQuat& Turn, float Travel[4]) const
{
	Position += Surge * SurgeShare(Time);
	if (const double Angle = Nodded(Time); Angle != 0.0)
	{
		// About the line that the wheels of the struck end stand on.
		const bool bTail = Nod > 0.0;
		const FVector Foot(0.0, View ? View->GroundZ() * 0.01 : -0.55, (bTail ? 0.5 : -0.5) * AxleApart);
		const FQuat Tilt(FVector::XAxisVector, Angle);
		Position += Turn.RotateVector(Foot - Tilt.RotateVector(Foot));
		Turn = Turn * Tilt;
		// The free wheels hang down as far as they go, and are pressed up when that end comes down.
		const float Lift = static_cast<float>(FMath::Sin(FMath::Abs(Angle)) * AxleApart * (Angle * Nod > 0.0 ? 1.0 : -1.0));
		for (int32 i = bTail ? 2 : 0; i < (bTail ? 4 : 2); i++)
		{
			Travel[i] = FMath::Max(Travel[i] - Lift, 0.f);
		}
	}
	if (Lost != INDEX_NONE && View && Time > Struck)
	{
		// Without a wheel that corner comes down on its brake disc, and the one across from it rises as far as its spring lets it.
		const FVector Home = View->WheelHome(Lost) * 0.01;
		const double Down = 0.17 * FMath::SmoothStep(0.08, 0.38, Time - Struck);
		const FVector Way(-Down / (2.0 * Home.Y), 0.0, -Down / (2.0 * Home.X));
		if (const double Angle = Way.Size(); Angle > 1e-6)
		{
			Turn = Turn * FQuat(Way / Angle, Angle);
			Travel[Lost ^ 3] = FMath::Max(Travel[Lost ^ 3] - static_cast<float>(Down), 0.f);
		}
	}
}

void FGlpCrash::Carry(glp_state& State) const
{
	if (!bWrecked)
	{
		return;
	}
	FVector Position = SimVector(State.position);
	FQuat Turn = SimQuat(State.orientation);
	if (Wreck.Way != FWreck::Simulated)
	{
		Position = Wreck.Place + Wreck.Speed * (Clock - Wreck.Moved);
		Turn = Wreck.Turn;
		for (int32 i = 0; i < 3; i++)
		{
			State.velocity[i] = static_cast<float>(Wreck.Speed[i]);
		}
		State.speed = static_cast<float>(Wreck.Speed | Turn.RotateVector(FVector::ZAxisVector));
		Settle(State.wheel_compression, 1.0 - FMath::Exp((Struck - Clock) / 0.1));
	}
	auto Foot = [this, &Position, &Turn, &State](int32 i)
	{
		return (Position + Turn.RotateVector(FVector(i % 2 ? Spec.half_track : -Spec.half_track, State.hub_height - State.suspension_rest + State.wheel_compression[i] - Spec.wheel_radius, i < 2 ? Spec.front_axle : -Spec.rear_axle))).Y;
	};
	double Stood[4];
	for (int32 i = 0; i < 4; i++)
	{
		Stood[i] = Wreck.Way != FWreck::Tumbles ? Foot(i) : Wreck.bDeck ? Wreck.Deck : Lies();
	}
	Thrown(Clock, Position, Turn, State.wheel_compression);
	for (int32 i = 0; i < 4; i++)
	{
		// A wheel that the blow has thrown up, or that a rolling wreck turns to the sky, lays no rubber: the simulation still has it on the road.
		State.wheel_contact[i] = Foot(i) > Stood[i] + 0.06 ? 0 : State.wheel_contact[i];
	}
	for (int32 i = 0; i < 3; i++)
	{
		State.position[i] = static_cast<float>(Position[i]);
	}
	State.orientation[0] = static_cast<float>(Turn.X);
	State.orientation[1] = static_cast<float>(Turn.Y);
	State.orientation[2] = static_cast<float>(Turn.Z);
	State.orientation[3] = static_cast<float>(Turn.W);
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
	// While the wreck slides on the simulation is asked, but for the drone it struck, which is moved here.
	if (Held == 0 || !(bReplays || (bWrecked && Kind == Drones && Hit.Drone != INDEX_NONE)))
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
FGlpBlow FGlpCrash::FindBlow(const glp_state& State, int32& Drone)
{
	Drone = INDEX_NONE;
	Caught = 1.0;
	GoesBy = 0.0;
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
		// A pole beside the road is a building to the simulation, and a tree's trunk to the car.
		bool bTrunk = bTree;
		if (FVector Foot; AskTrunk && AskTrunk(Here, bTree, Foot))
		{
			if (const double Distance = FVector::Dist2D(FVector(Foot.X, Foot.Z, 0.0), FVector(Here.X, Here.Z, 0.0)); Distance < Best)
			{
				Best = Distance;
				Near = Foot;
				bTrunk = true;
			}
		}
		Blow.Struck = bTrunk ? EGlpStruck::Trunk : FMath::Abs(Blow.Push.X) < 0.45f || FMath::Abs(Blow.Push.Y) < 0.45f ? EGlpStruck::Wall : EGlpStruck::Corner;
		Blow.Depth = bTrunk ? FMath::Clamp(Blow.Speed * 2.3f, 12.f, 64.f) : FMath::Clamp(Blow.Speed * 1.7f, 8.f, 46.f);
		if (Best < 8.0)
		{
			const FVector3f At = Local(Near);
			Across = FMath::Abs(Blow.Push.Y) >= FMath::Abs(Blow.Push.X) ? At.X : At.Y;
			bKnown = bTrunk;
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
		TArray<glp_traffic_body> Sizes;
		Sizes.Init(glp_traffic_body{}, Bodies.Num());
		if (!bCow)
		{
			Library->TrafficBodies(Session, Sizes.GetData(), Sizes.Num());
		}
		double Best = 1e9;
		FVector3f At = FVector3f::ZeroVector;
		for (int32 i = 0; i < Count; i++)
		{
			// Of a truck or a bus (0.92) the piece as long as a car that is nearest.
			FVector Middle = SimVector(Bodies[i].position);
			if (const double Reach = Sizes[i].half_length - 2.15; Reach > 0.0)
			{
				const FVector Along = SimQuat(Bodies[i].orientation).RotateVector(FVector(0.0, 0.0, 1.0));
				Middle += Along * FMath::Clamp((Here - Middle) | Along, -Reach, Reach);
			}
			if (const double Distance = FVector::Dist(Middle, Here); Distance < Best)
			{
				Best = Distance;
				At = Local(Middle);
				Drone = i;
			}
		}
		if (bCow || Best >= 7.0)
		{
			Drone = INDEX_NONE;
		}
		if (Before.Bodies[Drones].IsValidIndex(Drone))
		{
			// What counts is how fast the two came together, and a drone's speed was another before the blow. Two that meet at such a speed that the simulation did not push the car at all
			// (it calls that a crash without a blow) are pushed straight apart.
			const glp_body& Other = Before.Bodies[Drones][Drone];
			const FVector3f Closing = Way - CarFrame(Turn.UnrotateVector(SimQuat(Other.orientation).RotateVector(FVector::ZAxisVector) * Other.speed));
			if (Change.Size() <= 3.f)
			{
				Blow.Push = -Closing.GetSafeNormal(UE_SMALL_NUMBER, FVector3f(0.f, -1.f, 0.f));
			}
			Blow.Speed = FMath::Max(-(Closing | Blow.Push), 5.f);
		}
		// A truck's tail and a bus's are a wall to a car.
		Blow.Struck = bCow ? EGlpStruck::Cow : Drone != INDEX_NONE && Sizes[Drone].height > 2.f ? EGlpStruck::Wall : EGlpStruck::Car;
		Blow.Depth = bCow ? FMath::Clamp(Blow.Speed * 1.1f, 6.f, 30.f) : FMath::Clamp(Blow.Speed * 1.7f, 8.f, 54.f);
		if (Best < 7.0)
		{
			// Half way between the two cars' middles: where they overlap.
			const bool bAlong = FMath::Abs(Blow.Push.Y) >= FMath::Abs(Blow.Push.X);
			Across = 0.5f * (bAlong ? At.X : At.Y);
			bKnown = true;
			if (bAlong && !bCow && Drone != INDEX_NONE)
			{
				const float Mine = 0.5f * (Body.Max.X - Body.Min.X), Its = Sizes[Drone].half_width * 100.f, Met = FMath::Clamp(Mine + Its - FMath::Abs(At.X), 1.f, 2.f * Mine);
				Caught = Met / (2.f * Mine);
				GoesBy = At.X > 0.f ? -1.0 : 1.0;
				if (Caught < 0.45)
				{
					// One corner took it.
					Blow.Struck = EGlpStruck::Corner;
					Across = (At.X > 0.f ? 1.f : -1.f) * (Mine - 0.5f * Met);
				}
			}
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

/** A blow as it meets the other one: the same place, pushed the other way, on that one's box and in its frame. High: cm, how far up it struck there. */
static FGlpBlow Returned(const FGlpBlow& Blow, const FTransform& Mine, const FTransform& Other, const FBox3f& Box, float High)
{
	FGlpBlow Made = Blow;
	Made.Seed = Blow.Seed * 5u + 3u;
	Made.Push = FVector3f(Other.InverseTransformVectorNoScale(-Mine.TransformVectorNoScale(FVector(Blow.Push))));
	Made.Push.Z = 0.f;
	Made.Push = Made.Push.GetSafeNormal(UE_SMALL_NUMBER, FVector3f(0.f, -1.f, 0.f));
	const FVector3f Place = FVector3f(Other.InverseTransformPosition(Mine.TransformPosition(FVector(Blow.Point))));
	if (FMath::Abs(Made.Push.Y) >= FMath::Abs(Made.Push.X))
	{
		Made.Point = FVector3f(FMath::Clamp(Place.X, Box.Min.X * 0.8f, Box.Max.X * 0.8f), Made.Push.Y > 0.f ? Box.Min.Y : Box.Max.Y, High);
	}
	else
	{
		Made.Point = FVector3f(Made.Push.X > 0.f ? Box.Min.X : Box.Max.X, FMath::Clamp(Place.Y, Box.Min.Y * 0.8f, Box.Max.Y * 0.8f), High);
	}
	return Made;
}

/** The struck drone's own share of a crash: the blow in its frame, and the motion it leaves with. After the frame of the blow is recorded. */
void FGlpCrash::HitDrone(FGlpBlow& Blow, const glp_state& State, int32 Drone)
{
	LeaveDrone();
	FGlpCarView* Like = nullptr;
	FGlpCarView* Car = Drone != INDEX_NONE && AskDrone ? AskDrone(Drone, Like) : nullptr;
	if (!Now.Bodies[Drones].IsValidIndex(Drone))
	{
		return;
	}
	const glp_body& Body = Now.Bodies[Drones][Drone];
	FRecord Before;
	At(Clock - 0.03, Before);
	const float Speed = Before.Bodies[Drones].IsValidIndex(Drone) ? Before.Bodies[Drones][Drone].speed : Body.speed;
	Hit.Drone = Drone;
	Hit.Position = SimVector(Body.position);
	Hit.Turn = SimQuat(Body.orientation);
	Hit.Up = Hit.Turn.RotateVector(FVector::YAxisVector);
	Hit.Velocity = Hit.Turn.RotateVector(FVector::ZAxisVector) * Speed;
	Hit.Moved = Clock;
	if (!Car)
	{
		TArray<glp_traffic_body> Sizes;
		Sizes.Init(glp_traffic_body{}, Now.Bodies[Drones].Num());
		Library->TrafficBodies(Session, Sizes.GetData(), Sizes.Num());
		Hit.bHeavy = true;
		Hit.Half = FVector(Sizes[Drone].half_width, Sizes[Drone].height, Sizes[Drone].half_length);
		Hit.Pace = Speed;
		Hit.Lane.Emplace(0.0, FTransform(Hit.Turn, Hit.Position));
		// Eleven tons of it hardly feel a car, but its bumper, its grille or the sheet of its flank do: a third of what the car lost in length, struck between a car's bumper and its bonnet.
		Car = AskHeavy ? AskHeavy(Drone, Like) : nullptr;
		if (Car)
		{
			const FBox3f Box = FBox3f(Car->BodyBox());
			Hit.Blow = Returned(Blow, CarNow(), PoseOf(Hit.Position, Hit.Turn), Box, Box.Min.Z + 60.f);
			Hit.Blow.Struck = EGlpStruck::Car;
			Hit.Blow.Depth = FMath::Clamp(Blow.Depth * 0.6f, 8.f, 36.f);
			Theirs.TakeCar(Car, Like);
			Hit.bBends = Theirs.HasFile();
		}
		return;
	}
	float Ground = 0.f;
	Hit.Height = Library->GroundHeight(Session, Body.position[0], Body.position[2], &Ground) == 0 ? Body.position[1] - Ground : 0.0;
	Hit.bGround = Hit.Height > 0.2 && Hit.Height < 1.1;
	// The blow as it meets the other car: the same place, pushed the other way.
	const FTransform Mine = CarNow(), Other = PoseOf(Hit.Position, Hit.Turn);
	const FBox3f Box = FBox3f(Car->BodyBox());
	Hit.Blow = Returned(Blow, Mine, Other, Box, Box.Min.Z + 0.40f * (Box.Max.Z - Box.Min.Z));
	Hit.Blow.Depth = Blow.Depth * 0.9f;
	// The blow's impulse as the simulation has it (RaceSession.Knock: a tenth of the closing speed comes back), and the turn it gives, a car being a slab four metres by two.
	constexpr double Mass = 1250.0;
	constexpr double Own = 1200.0;              // the library does not say what the player's car weighs; the garage lies between 850 and 1500 kg
	const FVector Push = SimQuat(State.orientation).RotateVector(FVector(-Blow.Push.X, -Blow.Push.Z, Blow.Push.Y));    // from the player's car into the other
	const double Impulse = Grip(Caught) * 1.1 * Blow.Speed / (1.0 / Own + 1.0 / Mass);
	const FVector3f Off = Hit.Blow.Point - FVector3f(0.f, 0.f, Hit.Blow.Point.Z);
	const FVector Arm = Hit.Turn.RotateVector(FVector(Off.X, 0.0, -Off.Y) * 0.01);
	Hit.Velocity += Push * (Impulse / Mass) - SimQuat(State.orientation).RotateVector(FVector::XAxisVector) * (GoesBy * 4.0 * (1.0 - Grip(Caught)));
	Hit.Spin = FMath::Clamp((FVector::CrossProduct(Arm, Push * Impulse) | Hit.Up) / (Mass * 1.75), -5.0, 5.0);
	Hit.bBends = Like != View;                 // of the player's own kind: the meshes are taken
	Hit.Into = Hit.bBends ? -Push * (Hit.Blow.Depth * 0.01 * 0.85) : FVector::ZeroVector;
	Hit.bShown = true;
	Hit.Car = Car;
	if (Hit.bBends)
	{
		Theirs.TakeCar(Car, Like);
	}
}

/** A truck or a bus goes on in its lane, which the simulation shows, but its driver brakes a quarter of a second after the bang as hard as the brakes can. */
void FGlpCrash::MoveHeavy(FRecord& Frame, bool bSimulated)
{
	glp_body& Body = Frame.Bodies[Drones][Hit.Drone];
	if (bSimulated)
	{
		const FTransform Its(SimQuat(Body.orientation), SimVector(Body.position));
		if (const double Far = FVector::Dist(Its.GetLocation(), Hit.Lane.Last().Value.GetLocation()); Far > 0.02 && Far < 6.0)
		{
			Hit.Lane.Emplace(Hit.Lane.Last().Key + Far, Its);
		}
	}
	const double H = Clock - Hit.Moved, Was = Hit.Pace;
	Hit.Moved = Clock;
	Hit.Pace = FMath::Max(Was - 5.0 * FMath::Clamp(Clock - Struck - 0.25, 0.0, H), 0.0);
	Hit.Gone += 0.5 * (Was + Hit.Pace) * H;
	int32 To = 1;
	while (To < Hit.Lane.Num() - 1 && Hit.Lane[To].Key < Hit.Gone)
	{
		To++;
	}
	if (Hit.Lane.IsValidIndex(To))
	{
		// Past what the simulation has shown of it, straight on.
		const TPair<double, FTransform>& A = Hit.Lane[To - 1];
		const TPair<double, FTransform>& B = Hit.Lane[To];
		const double T = (Hit.Gone - A.Key) / FMath::Max(B.Key - A.Key, 1e-3);
		Hit.Position = FMath::Lerp(A.Value.GetLocation(), B.Value.GetLocation(), T);
		Hit.Turn = FQuat::Slerp(A.Value.GetRotation(), B.Value.GetRotation(), FMath::Clamp(T, 0.0, 1.0));
	}
	else
	{
		Hit.Position += Hit.Velocity * H;
	}
	Hit.Velocity = Hit.Turn.RotateVector(FVector::ZAxisVector) * Hit.Pace;
	for (int32 i = 0; i < 3; i++)
	{
		Body.position[i] = static_cast<float>(Hit.Position[i]);
	}
	Body.orientation[0] = static_cast<float>(Hit.Turn.X);
	Body.orientation[1] = static_cast<float>(Hit.Turn.Y);
	Body.orientation[2] = static_cast<float>(Hit.Turn.Z);
	Body.orientation[3] = static_cast<float>(Hit.Turn.W);
	Body.speed = static_cast<float>(Hit.Pace);
}

/** The struck drone goes on for as long as the recording has passed, and stands in the frame where it is now. bSimulated: the frame has just come from the simulation. */
void FGlpCrash::MoveStruck(FRecord& Frame, bool bSimulated)
{
	if (Hit.Drone == INDEX_NONE || Struck < 0.0 || !Frame.Bodies[Drones].IsValidIndex(Hit.Drone))
	{
		return;
	}
	if (Hit.bHeavy)
	{
		MoveHeavy(Frame, bSimulated);
		return;
	}
	for (double Left = Clock - Hit.Moved; Left > 1e-6; Left -= 1.0 / 120.0)
	{
		const double H = FMath::Min(Left, 1.0 / 120.0);
		// Its driver stands on the brakes: along its wheels it slows at some seven tenths of gravity, and across them too, for it slides; the turn is rubbed away by the same tyres.
		const double Fast = Hit.Velocity.Size();
		Hit.Velocity *= Fast > 1e-3 ? FMath::Max(1.0 - 6.2 * H / Fast, 0.0) : 0.0;
		Hit.Spin = FMath::Sign(Hit.Spin) * FMath::Max(FMath::Abs(Hit.Spin) - 4.4 * H, 0.0);
		Hit.Yaw += Hit.Spin * H;
		Hit.Position += Hit.Velocity * H;
		if (float Ground = 0.f; Hit.bGround && Library->GroundHeight(Session, static_cast<float>(Hit.Position.X), static_cast<float>(Hit.Position.Z), &Ground) == 0)
		{
			Hit.Position.Y = FMath::Lerp(Hit.Position.Y, Ground + Hit.Height, 1.0 - FMath::Exp(-14.0 * H));
		}
	}
	Hit.Moved = Clock;
	glp_body& Body = Frame.Bodies[Drones][Hit.Drone];
	const FVector Place = Hit.Position + Hit.Into * SurgeShare(Clock);
	const FQuat Turn = FQuat(Hit.Up, Hit.Yaw) * Hit.Turn;
	for (int32 i = 0; i < 3; i++)
	{
		Body.position[i] = static_cast<float>(Place[i]);
	}
	Body.orientation[0] = static_cast<float>(Turn.X);
	Body.orientation[1] = static_cast<float>(Turn.Y);
	Body.orientation[2] = static_cast<float>(Turn.Z);
	Body.orientation[3] = static_cast<float>(Turn.W);
	Body.speed = static_cast<float>(Hit.Velocity | Turn.RotateVector(FVector::ZAxisVector));
}

/** Where the struck drone is on screen, and how fast it goes there (cm/s). */
bool FGlpCrash::StruckPose(FTransform& Pose, FVector& Velocity) const
{
	if (Hit.Drone == INDEX_NONE || (Hit.bHeavy && !Hit.bBends) || !Now.Bodies[Drones].IsValidIndex(Hit.Drone))
	{
		return false;
	}
	const glp_body& Body = Now.Bodies[Drones][Hit.Drone];
	Pose = PoseOf(SimVector(Body.position), SimQuat(Body.orientation));
	Velocity = Pose.TransformVectorNoScale(FVector(0.0, -100.0 * Body.speed, 0.0));
	return true;
}

void FGlpCrash::Drive(glp_inputs& Controls, const glp_state& State, float InDriven, EGlpView& Seen)
{
	Driven = InDriven;
	if (!Tests.IsValidIndex(TestNow) || State.phase != GLP_PHASE_DRIVING)
	{
		return;
	}
	const FTest& Test = Tests[TestNow];
	if (Test.View && Driven >= Test.At - 1.5f)
	{
		Seen = Test.View.GetValue();
	}
	if (Driven < Test.At || Test.Speed > 0.f)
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
	auto Consider = [&](const FVector& Place, int32 What, double Reach)
	{
		const FVector Off = Turn.UnrotateVector(Place - Here);
		const double Bearing = FMath::Atan2(Off.X, Off.Z), Distance = FMath::Sqrt(Off.X * Off.X + Off.Z * Off.Z);
		if (Off.Z < Reach || Distance > 260.0 || FMath::Abs(Off.Y) > 6.0 || FMath::Abs(Bearing) > 0.9)
		{
			return;
		}
		if (const double Cost = Distance * (1.0 + 2.5 * FMath::Abs(Bearing)); Cost < Best)
		{
			Best = Cost;
			Angle = Bearing;
			Far = Distance;
			Kind = What;
		}
	};
	if (Test.bIntoCar)
	{
		// Where each of the others will be when the two meet.
		TArray<glp_body> Others;
		Others.SetNum(64);
		const int32 Cars = FMath::Min(Library->Traffic(Session, Others.GetData(), Others.Num()), Others.Num());
		for (int32 i = 0; i < Cars; i++)
		{
			if (FGlpCarView* Like = nullptr; !AskDrone || (AskDrone(i, Like) == nullptr) != Test.bHeavy)
			{
				continue;
			}
			const FVector Going = SimQuat(Others[i].orientation).RotateVector(FVector::ZAxisVector) * Others[i].speed, Off = SimVector(Others[i].position) - Here;
			Consider(Here + Off + Going * (Off.Size() / FMath::Max((SimVector(State.velocity) - Going).Size(), 5.0)), 100 + i, 1.0);
		}
	}
	else
	{
		for (int32 i = 0; i < Count; i++)
		{
			if (Solid(Props[i].kind))
			{
				Consider(SimVector(Props[i].position), Props[i].kind, 4.0);
			}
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
	const float Wanted = Test.bIntoCar ? 60.f : Test.bCrash ? 24.f : 9.f;
	Controls.throttle = State.speed < Wanted ? 1.f : 0.f;
	Controls.brake = State.speed > Wanted + 4.f ? 0.8f : 0.f;
}

void FGlpCrash::Watch(const glp_state& State, float DeltaSeconds)
{
	if (!Session)
	{
		return;
	}
	CSV_SCOPED_TIMING_STAT(GlpCrash, Watch);
	const bool bReplay = State.phase == GLP_PHASE_REPLAY;
	KnockFlash = FMath::Max(KnockFlash - DeltaSeconds / 0.35f, 0.f);
	bWrecked = bReplay && State.replay_time < WreckSeconds;
	bReplays = bReplay && !bWrecked;
	const bool bStruckNow = Happened(State, GLP_EVENT_CRASHED);
	FGlpBlow Crash;
	int32 Drone = INDEX_NONE;
	FVector Was = SimVector(State.velocity);
	if (bStruckNow)
	{
		Crash = FindBlow(State, Drone);
		Was = Held > 0 ? Ring[(Next + RingSize - 1) % RingSize].Velocity : Was;
		const FVector Ahead = -PoseOf(SimVector(State.position), SimQuat(State.orientation)).GetUnitAxis(EAxis::Y);
		Heading = FVector2D(Ahead).SizeSquared() > 0.04 ? FRotationMatrix::MakeFromYZ(-FVector(Ahead.X, Ahead.Y, 0.0), FVector::UpVector).ToQuat() : Heading;
	}
	if (!bReplays && State.phase != GLP_PHASE_FINISHED && State.phase != GLP_PHASE_SELECT_TRANSMISSION)
	{
		Record(State, DeltaSeconds);
		At(Clock, Now);
	}
	CarVelocity = GlpSpace::SimToUnreal(Now.Velocity);
	if (bStruckNow)
	{
		HitDrone(Crash, State, Drone);
		Struck = Clock;
		Crash.Time = Clock;
		Lead = FMath::Min(GlpBefore, static_cast<float>(Clock - Ring[(Next + RingSize - Held) % RingSize].Time));
		UE_LOG(LogGlpCrash, Log, TEXT("crash (reason %d) at %.1f m/s: struck at (%.0f, %.0f, %.0f) cm, pushed (%.2f, %.2f, %.2f), %.0f cm deep; the car at (%.0f, %.0f) m"), State.last_crash, Crash.Speed, Crash.Point.X, Crash.Point.Y, Crash.Point.Z,
			Crash.Push.X, Crash.Push.Y, Crash.Push.Z, Crash.Depth, State.position[0], State.position[2]);
		bThrow = true;
		ThrowPush = FVector3f(-Crash.Push.X, -Crash.Push.Z, -Crash.Push.Y);   // the head goes on as the car is held: Godot's frame, right, up, back
		ThrowSpeed = FMath::Max(Crash.Speed, 16.f);
		const bool bStands = Crash.Struck == EGlpStruck::Trunk || Crash.Struck == EGlpStruck::Corner || Crash.Struck == EGlpStruck::Wall;
		const float Share = State.last_crash == GLP_CRASH_HIT_TREE || State.last_crash == GLP_CRASH_HIT_BUILDING || State.last_crash == GLP_CRASH_HIT_TRAFFIC ? (bStands ? 0.92f : 0.85f) : 0.f;
		Surge = SimQuat(State.orientation).RotateVector(FVector(-Crash.Push.X, -Crash.Push.Z, Crash.Push.Y)) * (Crash.Depth * 0.01 * Share);
		SurgeSeconds = FMath::Clamp(0.02f * Crash.Depth / FMath::Max(Crash.Speed, 5.f), 0.045f, 0.10f);
		TakeWreck(Crash, State, Was);
		FindStopper(Crash, State);
		static const bool bRolls = FParse::Param(FCommandLine::Get(), TEXT("GlpRoll"));
		if (bRolls)
		{
			Wreck.Way = FWreck::Tumbles;
			Wreck.Moved = Clock;
			Wreck.Place = SimVector(State.position);
			Wreck.Turn = SimQuat(State.orientation);
			Wreck.Speed = Was * 0.6 + FVector::YAxisVector * 4.5;
			Wreck.Spin = Wreck.Turn.RotateVector(FVector::ZAxisVector) * 5.5;
		}
		CarVelocity = GlpSpace::SimToUnreal(Now.Velocity);
		Nod = Share <= 0.f ? 0.0 : FMath::Clamp(Crash.Speed * 0.0062, 0.0, 0.15) * (bStands ? 1.0 : 0.5) * (Crash.Push.Y > 0.6f ? 1.0 : Crash.Push.Y < -0.6f ? -0.4 : 0.0);
		Lost = WheelLost(Crash);
		Crash.Boughs = BoughsIn(Crash);
		Blows.Add(Crash);
		Take(Crash, false);
		FindPlants(Site, Site + CarVelocity * 1.6);
	}
	else if (Happened(State, GLP_EVENT_KNOCKED) && !bReplay)
	{
		FGlpBlow Knock;
		Knock.Time = Clock;
		Knock.Point = CarFrame(SimVector(State.knock_point)) * 100.f;
		if (const FBox3f Body = Metal.Body(); Body.IsValid)
		{
			// A bridge's rail is said to be struck where it stands, metres from the car: it is the car's side that touched it.
			Knock.Point = Body.GetClosestPointTo(Knock.Point);
		}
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
		else if (State.knock_kind == GLP_KNOCK_ROADSIDE && AskRoadside)
		{
			const int32 Kind = AskRoadside(State.knock_index);
			Knock.Struck = Kind == GLP_ROADSIDE_TREE || Kind == GLP_ROADSIDE_POLE ? EGlpStruck::Trunk : EGlpStruck::Rail;   // of wood: no sparks, no screech of steel
		}
		// A landing is the springs' and the sump's: nothing of it shows on the body.
		Knock.Depth = State.knock_kind == GLP_KNOCK_LANDING ? 0.f : FMath::Clamp(Knock.Speed * 1.15f, 1.f, 15.f);
		KnockFlash = FMath::Clamp(Knock.Speed / 10.f, 0.25f, 1.f);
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
	if (Tests.IsValidIndex(TestNow) && Tests[TestNow].Speed > 0.f && Driven >= Tests[TestNow].At && !bReplay && Metal.Ready())
	{
		// The test's own blow, the same every time.
		const FTest Asked = Tests[TestNow];
		const FBox3f Body = Metal.Body();
		const float Angle = FMath::DegreesToRadians(Asked.Bearing);
		FGlpBlow Test;
		Test.Time = Clock;
		Test.Seed = 4242u + TestNow;
		Test.bCrash = Asked.bCrash;
		Test.Speed = Asked.Speed;
		Test.Struck = Asked.Kind;
		Test.Push = FVector3f(-FMath::Sin(Angle), FMath::Cos(Angle), 0.f);
		const float Reach = FMath::Min(FMath::Abs(Test.Push.X) > 1e-3f ? Body.Max.X / FMath::Abs(Test.Push.X) : 1e9f, FMath::Abs(Test.Push.Y) > 1e-3f ? (Test.Push.Y > 0.f ? -Body.Min.Y : Body.Max.Y) / FMath::Abs(Test.Push.Y) : 1e9f);
		Test.Point = -Test.Push * Reach + FVector3f(0.f, 0.f, Body.Min.Z + 0.38f * (Body.Max.Z - Body.Min.Z));
		if (FMath::Abs(Test.Push.Y) > 0.9f)
		{
			Test.Point.X = 18.f;
		}
		Test.Depth = Test.bCrash ? FMath::Clamp(Asked.Speed * (Asked.Kind == EGlpStruck::Trunk ? 2.3f : 1.7f), 8.f, 64.f) : FMath::Clamp(Asked.Speed * 1.15f, 1.f, 15.f);
		Blows.Add(Test);
		Take(Test, false);
	}
	if (bReplays && Struck >= 0.0)
	{
		const double To = Recorded(State.replay_time);
		if (!bWasReplay || Shown > To + 0.5)
		{
			// The cut: the car as it was then, and nothing in the air.
			GoOn();
			FRecord There, Rest;
			At(Struck, There);
			At(Struck + After, Rest);
			bSlides = FVector::Dist2D(GlpSpace::SimToUnreal(There.Position), GlpSpace::SimToUnreal(Rest.Position)) > 1400.0;
			Clear(true);
			Shown = Struck - Lead;
			TArray<FGlpBlow> Old = Blows.FilterByPredicate([this](const FGlpBlow& Blow) { return Blow.Time <= Shown && Blow.Depth > 0.f; });
			Replayed = 0;
			while (Replayed < Blows.Num() && Blows[Replayed].Time <= Shown)
			{
				Replayed++;
			}
			Metal.Stand(MoveTemp(Old));
			if (bSlides)
			{
				FindPlants(GlpSpace::SimToUnreal(There.Position), GlpSpace::SimToUnreal(Rest.Position));
			}
			else
			{
				RaisePlants(false);
			}
			Theirs.Stand({});
			Hit.bShown = Hit.bDark = false;
			Stand.Reset();
			bWatched = bSecond = false;
		}
		Shown = To;
		At(Shown, Now);
		CarVelocity = GlpSpace::SimToUnreal(Now.Velocity);
		while (Replayed < Blows.Num() && Blows[Replayed].Time <= Shown)
		{
			Take(Blows[Replayed++], true);
		}
	}
	if (bWasOver && !bReplay)
	{
		// Repaired and back on the road, at the replay's end or skipped at any moment, the wreck's two seconds too.
		Metal.Stand({});
		Lost = INDEX_NONE;
		LeaveDrone();
		RaisePlants(true);
		Clear(true);
		Blows.Reset();
		Next = Held = 0;
		Struck = -1.0;
		Wreck = FWreck();
		Stopper = FStopper();
		Replayed = 0;
		Stand.Reset();
	}
	// The cuts go through black, as a film's: a quarter of a second out, a quarter in.
	// The simulation's playback lasts as long when little was recorded before the blow: the wreck burns on until then, where the picture was black.
	const float End = static_cast<float>(WreckSeconds) + 11.857f;
	const float Cut = bWrecked ? static_cast<float>(WreckSeconds) - State.replay_time : bReplays ? FMath::Min(State.replay_time - static_cast<float>(WreckSeconds), FMath::Max(End - State.replay_time, 0.f)) : 1.f;
	Dark = bReplay ? 1.f - FMath::SmoothStep(0.f, 0.22f, Cut) : FMath::Max((bWasOver ? 1.f : Dark) - DeltaSeconds / 0.3f, 0.f);
	bWasReplay = bReplays;
	bWasOver = bReplay;
	Gauge = FMath::Max(State.damage, TestDamage);
	LastDamage = FMath::Max(bReplays ? Now.Damage : State.damage, TestDamage);
}

/** A blow that a step of the test's plan has waited for, or the first one of a run without a plan. */
void FGlpCrash::Tested(const FGlpBlow& Blow)
{
	if (Tests.IsEmpty() ? SinceBlow >= 0.f : !(Tests.IsValidIndex(TestNow) && Driven >= Tests[TestNow].At && Blow.bCrash == Tests[TestNow].bCrash))
	{
		return;
	}
	TestNow++;
	bTestTold = false;
	SinceBlow = 0.f;
	ShotsDue = Shots;
}

/** The test's pictures. */
void FGlpCrash::Photograph(float DeltaSeconds)
{
	if (SinceBlow < 0.f || ShotsDue.IsEmpty())
	{
		return;
	}
	SinceBlow += DeltaSeconds;
	if (SinceBlow >= ShotsDue[0])
	{
		const FString Directory = FPaths::Combine(FPaths::ProjectSavedDir(), TEXT("Screenshots"), TEXT("Glp"));
		IFileManager::Get().MakeDirectory(*Directory, true);
		const FString Step = Tests.Num() > 1 ? FString::Printf(TEXT("%d_"), TestNow) : FString();
		FScreenshotRequest::RequestScreenshot(FPaths::Combine(Directory, FString::Printf(TEXT("crash_%s%06.2f.png"), *Step, ShotsDue[0])), true, false);
		ShotsDue.RemoveAt(0);
		if (ShotsDue.IsEmpty() && TestNow >= Tests.Num())
		{
			FTSTicker::GetCoreTicker().AddTicker(TEXT("GlpCrashShots"), 0.5f, [](float) { FPlatformMisc::RequestExit(false); return false; });
		}
	}
}

void FGlpCrash::Take(const FGlpBlow& Blow, bool bAgain)
{
	if (!bAgain)
	{
		Tested(Blow);
	}
	bBang = bAgain && Blow.bCrash;
	Site = CarNow().TransformPosition(FVector(Blow.Point));
	const float Ground = View ? View->GroundZ() : -60.f;
	const FVector Foot = CarNow().TransformPosition(FVector(0.0, 0.0, Ground));
	// Only a car that stood on its wheels, clearly over the land, tells where a deck is: beside a falling verge, on its roof or in the air what flies came to rest on nothing.
	const bool bStood = Now.Contact[0] || Now.Contact[1] || Now.Contact[2] || Now.Contact[3];
	DeckHeight = bStood && Foot.Z > Land(Now.Position, 1e6) * 100.0 + 60.0 ? Foot.Z : -1e9;
	// The road lies some centimetres over the land's own height, by which Floor goes: whatever came down there came to rest under it, and a second after every crash the road was swept. The wheels
	// tell how high; a centimetre more, for a splinter is thinner than they are exact.
	Raised = 0.0;
	if (bStood && DeckHeight < -1e8)
	{
		Raised = FMath::Clamp(100.0 * (Blow.bCrash ? LiftAt(Now.Position, 0.0) : OverLand(Now.Position, Now.Travel)), 0.0, 15.0) + 1.0;
		// The skid pad round the water tower is a disc whose top is drawn six centimetres over what the simulation drives on: there the wheels know nothing of it.
		const double Low = Land(Now.Position, 0.0) * 100.0;
		for (const FBox& Slab : Slabs)
		{
			const FVector Half = Slab.GetExtent(), Off = Site - Slab.GetCenter();
			if (const double Top = Slab.Max.Z - Low; Top > Raised && Top < 15.0 && FMath::Square(Off.X / Half.X) + FMath::Square(Off.Y / Half.Y) < 1.0)
			{
				Raised = Top + 0.3;
			}
		}
	}
	if (Blow.bCrash && !bAgain)
	{
		UE_LOG(LogGlpCrash, Log, TEXT("what flies comes down %.1f cm over the land; %s, the car goes on %.0f cm to it"), Raised,
			!Stopper.bKnown ? TEXT("nothing stands there") : Stopper.bMoves ? TEXT("a truck or a bus stops it") : Stopper.bRound ? TEXT("something round stops it") : TEXT("a wall stops it"), FVector::Dist2D(Site, Stopper.bKnown ? Stopper.Face : Site));
	}
	if (Blow.Depth > 0.f)
	{
		// Fifteen metres a second stopped over half a metre of folding steel: seven hundredths of a second.
		Metal.Strike(Blow, Blow.bCrash ? SurgeSeconds : 0.04f);
	}
	if (Blow.bCrash && Hit.Drone != INDEX_NONE)
	{
		Hit.bShown = !Hit.bHeavy;
		// Lit, a bus's lamps stood a metre and a half before the windscreen and made white plaster of the wheel and the pillars, by a fire that looked dull beside them.
		Hit.bDark = Hit.bHeavy && Hit.Blow.Push.Y > 0.5f;
		if (Hit.bBends)
		{
			Theirs.Strike(Hit.Blow, SurgeSeconds);
		}
	}
	PlaceStopper();
	Play(Blow);
}

float FGlpCrash::Ev(float Hours) const
{
	// By a fire three metres high the ground has a few thousand lux: a night's exposure would show it white. The camera stops down as the light comes up, before the ball stands at its height: a
	// tenth of a second later the whole cabin was a white sheet for a third of one. But by no more than two stops and a half: eight of them put out the sky, the meadow and the bus's lamps, and left
	// a black country round one mustard fire. What the camera does not stop down the fire gives up (Dimmed).
	return FMath::Lerp(Hours, FMath::Max(Hours, FMath::Min(FullEv(), Hours + 2.5f)), FireAge < 0.f ? 0.f : FMath::SmoothStep(0.f, 0.12f, FireAge));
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

bool FGlpCrash::TakeBang()
{
	const bool bNow = bBang;
	bBang = false;
	return bNow;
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
	return FVector::DistSquared2D(Point, Site) < FMath::Square(4000.0) ? Ground + Raised : Ground;
}

// ---- what flies ---------------------------------------------------------------------------------------------

void FGlpCrash::AddCloud(FCloud Cloud)
{
	if (!Cloud.bLoops)
	{
		// It is gone when its film ends, not cut off by it.
		const FSheet& Sheet = Pictures[Cloud.Sheet];
		Cloud.Life = FMath::Min(Cloud.Life, FMath::Max((Sheet.Pictures - 1.5f) / Sheet.Rate - Cloud.Start, 0.1f) / Cloud.Pace);
		Cloud.Away = FMath::Min(Cloud.Away, 0.8f * Cloud.Life);
	}
	Clouds.Add(Cloud);
}

void FGlpCrash::Play(const FGlpBlow& Blow)
{
	Chance.Initialize(static_cast<int32>(Blow.Seed * 31u + 7u));
	const FTransform Car = CarNow();
	const FVector At = Car.TransformPosition(FVector(Blow.Point));
	const FVector Push = Car.TransformVectorNoScale(FVector(Blow.Push));
	// What flies goes on as the car did before the blow, not as it does after it.
	FRecord Before;
	const FVector Fast = this->At(Blow.Time - 0.03, Before) ? GlpSpace::SimToUnreal(Before.Velocity) : CarVelocity;
	const FVector Goes = this->At(Blow.Time + 0.02, Before) ? GlpSpace::SimToUnreal(Before.Velocity) : CarVelocity;
	const FVector Up = FVector::UpVector;
	if (!Blow.bCrash)
	{
		const bool bMetal = Blow.Struck != EGlpStruck::Cow && Blow.Struck != EGlpStruck::Rail;
		if (bMetal)
		{
			// Along what it scraped: the part of the car's way that lies in the struck face.
			const FVector Along = Fast - Push * (Fast | Push);
			ThrowSparks(At, Along * 0.5 - Push * 120.0, 160.f + Blow.Speed * 28.f, FMath::RoundToInt(FMath::GetMappedRangeValueClamped(FVector2f(2.f, 12.f), FVector2f(10.f, 90.f), Blow.Speed)), 0.55f);
			Sound.Graze = FMath::GetMappedRangeValueClamped(FVector2f(0.5f, 6.f), FVector2f(0.35f, 1.f), Blow.Speed);
			Sound.Rub = static_cast<float>(Along.Size()) * 0.01f;
			Sound.GrazeAt = HeardPlace(At);
		}
		if (Blow.Depth > 0.f)
		{
			const FVector3f Spread(14.f, 14.f, 10.f);
			// A car or a cow is knocked away and what breaks goes on after it; what stands takes that part of the speed, and the pieces come off its face.
			const bool bGives = Blow.Struck == EGlpStruck::Car || Blow.Struck == EGlpStruck::Cow;
			const FVector Kept = bGives ? Fast : Fast - Push * FMath::Min(Fast | Push, 0.0);
			ThrowBits(At, Spread, Kept * 0.6 - Push * (bGives ? 120.0 : -60.0), 220.f, FMath::RoundToInt(Blow.Speed * 1.4f), 0);
			ThrowParts(Metal, Car, Goes, Kept);
			if (Blow.Speed > 5.f)
			{
				FCloud Dust;
				Dust.Sheet = Dirt;
				Dust.Foot = FVector(At.X, At.Y, Floor(At));
				Dust.Velocity = Fast * 0.25;
				Dust.Drift = Wind * 0.5;
				Dust.Size = 0.22f + 0.02f * Blow.Speed;
				Dust.Start = 0.12f;
				Dust.In = 0.10f;
				Dust.Life = 1.8f;
				Dust.Opacity = 0.4f;
				Dust.Tint = FLinearColor(0.38f, 0.30f, 0.21f);
				Dust.bFlip = Chance.FRand() < 0.5f;
				AddCloud(Dust);
			}
		}
		return;
	}
	const float Hard = FMath::Clamp(Blow.Speed / 25.f, 0.35f, 1.3f);
	const FVector Foot(At.X, At.Y, Floor(At));
	// What stands takes the speed out of all that is thrown at it: what is left of that runs along its face, and most of what breaks comes down before it and beside it.
	bHeld = Stopper.bKnown;
	const FVector Slips = bHeld ? Fast - Stopper.Out * FMath::Min((Fast - Stopper.Velocity) | Stopper.Out, 0.0) : Fast;
	Stopper.Back = Stopper.bMoves ? FMath::Min(Goes | Stopper.Out, Stopper.Velocity | Stopper.Out) : 0.0;
	bLamps |= Blow.Push.Y > 0.5f;
	FireSeat = Metal.Hearth(Blow);
	// Dust and soil thrown out low, away from the blow and to its sides.
	const FVector Side = FVector::CrossProduct(Up, Push).GetSafeNormal();
	for (int32 i = 0; i < 3; i++)
	{
		FCloud Dust;
		Dust.Sheet = Dirt;
		Dust.Foot = Foot + Side * Chance.FRandRange(-120.f, 120.f) + Push * Chance.FRandRange(-60.f, 160.f);
		Dust.Velocity = Slips * Chance.FRandRange(0.12f, 0.35f) + Side * Chance.FRandRange(-220.f, 220.f);
		Dust.Drift = Wind * 0.6;
		Dust.Size = (0.34f + 0.12f * i * Chance.FRand()) * (0.6f + 0.4f * Hard);
		Dust.Grow = 0.10f;
		Dust.Wait = 0.015f * i;
		Dust.Pace = Chance.FRandRange(0.85f, 1.1f);
		Dust.Start = 0.12f;      // the sheet's first moments are round balls close to the ground
		Dust.In = 0.10f;
		Dust.Life = Chance.FRandRange(1.1f, 1.7f);
		Dust.Away = 0.9f;
		Dust.Opacity = Chance.FRandRange(0.28f, 0.5f);
		Dust.Tint = FLinearColor(0.36f, 0.27f, 0.18f) * Chance.FRandRange(0.8f, 1.15f);
		Dust.bFlip = i & 1;
		AddCloud(Dust);
	}
	// The petrol from the torn lines goes off at once: a ball of fire that is smoke a second later. It goes with the bonnet it came out of, on the hot engine, not on with the car's old
	// speed; the air stops it soon. A smaller fire of the same shape is a faster one (its time goes by the root of its size). Its first third of a second is left out: round balloons, the gas not yet torn
	// up. A spray that burns is torn up from the start, so the ball swells out of the later pictures.
	FCloud Ball;
	Ball.Sheet = Burst;
	Ball.Foot = Car.TransformPosition(FVector(FireSeat)) - Up * 45.0 + (bHeld ? FVector(Stopper.Face.X - At.X, Stopper.Face.Y - At.Y, 0.0) : FVector::ZeroVector);
	Ball.Velocity = Goes * 0.9 + Fast * 0.04;
	Ball.Halt = 0.40f;
	Ball.Drift = Wind;
	Ball.Size = 0.42f + 0.18f * Hard;
	Ball.Pace = 1.f / FMath::Sqrt(Ball.Size);
	Ball.Start = 0.36f;
	Ball.Swell = 0.42f;
	Ball.Flash = 3.f;      // overexposed for its first tenth of a second; dimmer, the finer flames' dark places made a leopard's skin of the small ball
	Ball.Wait = 0.04f;
	Ball.Life = 1.6f;
	Ball.Away = 0.8f;
	Ball.In = 0.04f;
	Ball.Heat = 0.28f;
	Ball.Tint = Soot;
	Ball.bFlip = Chance.FRand() < 0.5f;
	Ball.Seat = FireSeat - FVector3f(0.f, 0.f, 45.f);
	if (Goes.SizeSquared() > FMath::Square(700.0))
	{
		// On a car that goes on it streams back over the roof; left to itself it would hang in the road, and the car drive through it.
		Ball.bOnCar = true;
		Ball.Life = 1.1f;
		Ball.Away = 0.6f;
	}
	AddCloud(Ball);
	FCloud Second = Ball;
	Second.Foot += Side * Chance.FRandRange(-50.f, 50.f) + Push * 25.0;
	Second.Seat += FVector3f(Chance.FRandRange(-40.f, 40.f), 0.f, 0.f);
	Second.Size *= 0.62f;
	Second.Pace = 1.f / FMath::Sqrt(Second.Size);
	Second.Start = 0.42f;
	Second.Swell = 0.5f;
	Second.Wait = 0.13f;
	Second.bFlip = !Ball.bFlip;
	AddCloud(Second);
	Sound.Add(FGlpCrashHeard::Blaze, HeardPlace(Ball.Foot + Up * 90.0), Hard);
	FireAge = 0.f;
	Fire = 0.f;
	const FVector3f Spread(FMath::Lerp(60.f, 20.f, FMath::Abs(Blow.Push.X)), FMath::Lerp(20.f, 60.f, FMath::Abs(Blow.Push.X)), 22.f);
	// Kinds 0 plastic and paint, 1 the lamps' glass, 2 soil from the arches.
	if (bHeld)
	{
		// One piece in four has kept some of its speed: it goes past what stands there, or against it and down.
		const FVector From = Stopper.Face + Stopper.Out * 18.0, Low(From.X, From.Y, Foot.Z + 25.0), Off = Stopper.Out * 90.0, On = Slips * 0.5 + (Fast - Slips) * 0.45;
		ThrowSparks(From, Slips * 0.45 + Stopper.Out * 110.0 + Up * 180.0, 700.f, FMath::RoundToInt(150.f * Hard), 0.9f);
		ThrowBits(From, Spread, Slips * 0.5 + Off + Up * 220.0, 520.f, FMath::RoundToInt(90.f * Hard), 0);
		ThrowBits(From, Spread, On + Up * 220.0, 520.f, FMath::RoundToInt(30.f * Hard), 0);
		ThrowBits(From, Spread, Slips * 0.5 + Off + Up * 150.0, 420.f, FMath::RoundToInt(100.f * Hard), 1);
		ThrowBits(From, Spread, On + Up * 150.0, 420.f, FMath::RoundToInt(30.f * Hard), 1);
		ThrowBits(Low, Spread, Slips * 0.4 + Off + Up * 260.0, 380.f, FMath::RoundToInt(45.f * Hard), 2);
	}
	else
	{
		ThrowSparks(At, Fast * 0.45 - Push * 260.0 + Up * 180.0, 700.f, FMath::RoundToInt(150.f * Hard), 0.9f);
		ThrowBits(At, Spread, Fast * 0.55 - Push * 200.0 + Up * 220.0, 520.f, FMath::RoundToInt(70.f * Hard), 0);
		ThrowBits(At, Spread, Fast * 0.60 - Push * 160.0 + Up * 150.0, 420.f, FMath::RoundToInt(90.f * Hard), 1);
		ThrowBits(Foot + Up * 25.0, Spread, Fast * 0.40 + Up * 260.0, 380.f, FMath::RoundToInt(45.f * Hard), 2);
	}
	ThrowParts(Metal, Car, Goes, Slips + (Fast - Slips) * 0.12);
	ThrowPanes(Metal, Car, Slips + (Fast - Slips) * 0.30);
	LetWheelGo(Car, Slips + (Fast - Slips) * 0.25);
	bHeld = false;
	LeaveTraces(Blow, Car);
}

/** Toughened glass falls out of its frame in crumbs that go on as the car did. */
void FGlpCrash::ThrowPanes(FGlpDamage& From, const FTransform& Car, const FVector& Velocity)
{
	for (const FGlpDamage::FPane& Pane : From.TakePanes())
	{
		const FVector Middle = Car.TransformPosition(FVector(Pane.Box.GetCenter()));
		Sound.Add(Pane.Kind == TEXT("screen") ? FGlpCrashHeard::Screen : FGlpCrashHeard::Pane, HeardPlace(Middle), Pane.Kind == TEXT("lamp") ? 0.f : 1.f);
		if (Pane.Kind != TEXT("screen"))
		{
			const int32 First = Bits.Num();
			ThrowBits(Middle, Pane.Box.GetExtent(), Velocity * 0.75, 160.f, Pane.Kind == TEXT("lamp") ? 45 : 130, Pane.bRed ? 3 : 1);
			for (int32 i = First; i < Bits.Num(); i++)
			{
				Bits[i].bOutside = Pane.Kind == TEXT("lamp");      // a side window falls into the cabin as well
			}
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

/** The colour of the player's car's paint. */
FLinearColor FGlpCrash::PaintNow() const
{
	if (FLinearColor Own; View && View->OwnColour(Own))
	{
		return FLinearColor(FMath::Pow(Own.R, 2.2f), FMath::Pow(Own.G, 2.2f), FMath::Pow(Own.B, 2.2f));
	}
	return FLinearColor(0.35f, 0.02f, 0.02f);
}

/** What breaks off a car that was stopped spreads along the face that stopped it, and comes down before the car's middle, a metre and a half from that face: the higher it is thrown the slower it flies back. */
FVector FGlpCrash::OffFace(const FVector& Velocity) const
{
	const FVector Side(-Stopper.Out.Y, Stopper.Out.X, 0.0);
	const double Flies = (Velocity.Z + FMath::Sqrt(FMath::Square(Velocity.Z) + 2.0 * Gravity * 50.0)) / Gravity;      // s until it is half a metre lower than it began
	const double Most = Stopper.Back + FMath::Min(230.0, 150.0 / FMath::Max(Flies, 0.1));
	return Velocity + Side * ((Velocity - Stopper.Velocity) | Side) * 0.35 - Stopper.Out * FMath::Max((Velocity | Stopper.Out) - Most, 0.0);
}

/** Kind 0: plastic, trim and flakes of paint; 1: glass; 2: soil; 3: the red of a tail lamp. Spread: half the size of where they come from, in the car's frame. */
void FGlpCrash::ThrowBits(const FVector& From, const FVector3f& Spread, const FVector& Along, float Speed, int32 Count, int32 Kind)
{
	const FLinearColor Paint = PaintNow();
	const FQuat Turn = CarNow().GetRotation();
	for (int32 i = 0; i < Count && Bits.Num() < ShardCount + CrumbCount; i++)
	{
		FBit Bit;
		const FVector Off(Chance.FRandRange(-1.f, 1.f) * Spread.X, Chance.FRandRange(-1.f, 1.f) * Spread.Y, Chance.FRandRange(-1.f, 1.f) * Spread.Z);
		Bit.Position = From + Turn.RotateVector(Off);
		Bit.Velocity = Along * Chance.FRandRange(0.35f, 1.25f) + (Chance.VRand() + FVector(0.0, 0.0, 0.25)) * Speed * FMath::Pow(Chance.FRand(), 0.7f);
		Bit.Velocity = bHeld ? OffFace(Bit.Velocity) : Bit.Velocity;
		Bit.Turn = FQuat(Chance.VRand(), Chance.FRandRange(0.f, UE_TWO_PI));
		Bit.Spin = Chance.VRand() * Chance.FRandRange(4.f, 40.f);
		if (Kind == 1)
		{
			const float S = Chance.FRandRange(0.35f, 0.9f);
			Bit.Size = FVector(S, S * Chance.FRandRange(0.7f, 1.2f), 0.4);
			Bit.Colour = FLinearColor(0.42f, 0.52f, 0.49f) * Chance.FRandRange(0.6f, 1.3f);
			Bit.Rough = 0.08f;
			Bit.Bounce = 0.35f;
			Bit.bGlass = true;
		}
		else if (Kind == 3)
		{
			const float S = 0.6f + 2.6f * FMath::Square(Chance.FRand());
			Bit.Size = FVector(S, S * Chance.FRandRange(0.4f, 0.9f), 0.25);
			Bit.Colour = FLinearColor(0.42f, 0.012f, 0.010f) * Chance.FRandRange(0.6f, 1.1f);
			Bit.Rough = 0.12f;
			Bit.bGlass = true;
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
			// A bumper or a grille that is crushed against something breaks to larger pieces than one that is struck off.
			const float S = bHeld ? 1.5f + 16.f * FMath::Pow(Chance.FRand(), 2.2f) : 1.2f + 11.f * FMath::Pow(Chance.FRand(), 2.6f);
			const bool bPaint = Chance.FRand() < 0.35f;
			Bit.Size = FVector(S, S * Chance.FRandRange(0.35f, 0.9f), Chance.FRandRange(0.12f, 0.4f));
			Bit.Colour = bPaint ? Paint * 0.9f : FLinearColor(0.022f, 0.022f, 0.023f) * Chance.FRandRange(0.8f, 2.4f);
			Bit.Rough = bPaint ? 0.25f : 0.55f;
		}
		Bits.Add(Bit);
	}
}

void FGlpCrash::Scuff(const FVector& At, const FVector& Velocity, float Depth)
{
	const FBox3f Body = Metal.Body();
	// Along a fence the bays break faster than the metal can be bent for each: one dent stands for three.
	if (!Session || bReplays || bWrecked || !Body.IsValid || Blows.Num() > 40 || (!Blows.IsEmpty() && Clock - Blows.Last().Time < 0.35))
	{
		return;
	}
	const FTransform Car = CarNow();
	FVector3f Way(Car.InverseTransformVectorNoScale(Velocity));
	Way.Z = 0.f;
	Way = Way.GetSafeNormal(UE_SMALL_NUMBER, FVector3f(0.f, -1.f, 0.f));
	const FVector3f Here(Car.InverseTransformPositionNoScale(At));
	const float Bumper = Body.Min.Z + 0.38f * (Body.Max.Z - Body.Min.Z);
	const bool bEnd = FMath::Abs(Way.Y) >= FMath::Abs(Way.X);
	FGlpBlow Blow;
	Blow.Time = Clock;
	Blow.Seed = static_cast<uint32>(Clock * 1000.0) * 7u + 3u;
	Blow.Push = -Way;
	Blow.Struck = EGlpStruck::Rail;
	Blow.Depth = Depth;
	Blow.Speed = 5.f;      // of a knock that leaves such a mark; the car's own would shed its bumper
	Blow.Point = bEnd ? FVector3f(FMath::Clamp(Here.X, 0.8f * Body.Min.X, 0.8f * Body.Max.X), Way.Y < 0.f ? Body.Min.Y : Body.Max.Y, Bumper)
		: FVector3f(Way.X < 0.f ? Body.Min.X : Body.Max.X, FMath::Clamp(Here.Y, 0.8f * Body.Min.Y, 0.8f * Body.Max.Y), Bumper);
	KnockFlash = FMath::Max(KnockFlash, 0.3f);
	Blows.Add(Blow);
	Take(Blow, false);
}

void FGlpCrash::Shatter(const FVector& At, const FVector& Goes, float Dust, int32 Count, const FLinearColor& Colour)
{
	if (Dust > 0.f)
	{
		FCloud Cloud;
		Cloud.Sheet = Dirt;
		Cloud.Foot = FVector(At.X, At.Y, Floor(At));
		Cloud.Velocity = Goes * 0.25;
		Cloud.Drift = Wind * 0.5;
		Cloud.Size = 0.20f + 0.40f * Dust;
		Cloud.Start = 0.12f;
		Cloud.In = 0.10f;
		Cloud.Life = 1.8f;
		Cloud.Opacity = 0.18f + 0.30f * Dust;
		Cloud.Tint = FLinearColor(0.38f, 0.30f, 0.21f);
		Cloud.bFlip = Chance.FRand() < 0.5f;
		AddCloud(Cloud);
	}
	int32 TooMany = Count - SplinterCount;
	for (const FBit& Bit : Bits)
	{
		TooMany += Bit.bSplinter ? 1 : 0;
	}
	Bits.RemoveAll([&TooMany](const FBit& Bit) { return Bit.bSplinter && TooMany-- > 0; });
	const double Fast = Goes.Size();
	for (int32 i = 0; i < Count && Bits.Num() < ShardCount + CrumbCount; i++)
	{
		// Split along the grain: long and thin, and lighter than soil, so that the air has it soon.
		FBit Bit;
		const double Long = 1.0 + 9.0 * FMath::Pow(Chance.FRand(), 2.2f);
		Bit.Position = At + Chance.VRand() * Chance.FRandRange(0.f, 30.f);
		Bit.Velocity = Goes * Chance.FRandRange(0.3f, 1.05f) + (Chance.VRand() + FVector(0.0, 0.0, 0.5)) * (120.0 + 0.16 * Fast) * FMath::Pow(Chance.FRand(), 0.7f);
		Bit.Turn = FQuat(Chance.VRand(), Chance.FRandRange(0.f, UE_TWO_PI));
		Bit.Spin = Chance.VRand() * Chance.FRandRange(4.f, 40.f);
		Bit.Size = FVector(Long, Long * Chance.FRandRange(0.12f, 0.3f) + 0.2, 0.25 + 0.06 * Long);
		Bit.Colour = Colour * Chance.FRandRange(0.6f, 1.15f);
		Bit.Rough = 0.9f;
		Bit.Bounce = 0.2f;
		Bit.bSplinter = true;
		Bits.Add(Bit);
	}
}

/** What has come off goes on between the car's speed before the blow and the one after it: ahead of the car, not back through it. */
void FGlpCrash::ThrowParts(FGlpDamage& From, const FTransform& Car, const FVector& Goes, const FVector& Went)
{
	AActor* Game = Owner.Get();
	for (const FGlpDamage::FLoose& Loose : From.TakeLoose())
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
		Mesh->bReceivesDecals = false;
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
		Part.Velocity = FMath::Lerp(Goes, Went, static_cast<double>(Chance.FRandRange(0.45f, 0.85f))) + Out * Chance.FRandRange(80.f, 320.f) + FVector(0.0, 0.0, Chance.FRandRange(60.f, 260.f));
		Part.Velocity = bHeld ? OffFace(Part.Velocity) : Part.Velocity;
		Part.Spin = Chance.VRand() * Chance.FRandRange(2.f, 12.f) * (Part.Half.GetMax() > 40.0 ? 0.35f : 1.f);
		Mesh->SetWorldTransform(FTransform(Part.Turn, Part.Centre - Part.Turn.RotateVector(Part.Middle)));
		Parts.Add(Part);
	}
}

// ---- what stopped it ----------------------------------------------------------------------------------------

/** What the crash ran into. Its place is looked for among the level's solid things; what is none of them is a pole or a tree by the road. */
void FGlpCrash::FindStopper(const FGlpBlow& Blow, const glp_state& State)
{
	Stopper = FStopper();
	const FTransform Car = CarNow();
	const FVector At = Car.TransformPosition(FVector(Blow.Point)), Push = Car.TransformVectorNoScale(FVector(Blow.Push));
	const FVector Out = FVector(Push.X, Push.Y, 0.0).GetSafeNormal();
	const bool bTree = State.last_crash == GLP_CRASH_HIT_TREE;
	if (Out.IsZero() || !(Hit.bHeavy || bTree || State.last_crash == GLP_CRASH_HIT_BUILDING))
	{
		return;
	}
	Stopper.bKnown = true;
	Stopper.Out = Out;
	Stopper.Face = At;
	if (Hit.bHeavy)
	{
		Stopper.bMoves = true;
		Stopper.Half = FVector(Hit.Half.X, Hit.Half.Z, Hit.Half.Y) * 100.0;
		Stopper.Clear = 45.0;
		PlaceStopper();
		return;
	}
	Stopper.bRound = true;
	Stopper.Radius = 16.0;
	Stopper.Half.Z = 600.0;
	Stopper.Foot = At - Out * Stopper.Radius;
	TArray<glp_prop> Props;
	Props.SetNum(FMath::Max(Library->Props(Session, nullptr, 0), 1));
	const int32 Count = FMath::Min(Library->Props(Session, Props.GetData(), Props.Num()), Props.Num());
	bool bTower = false;
	double Best = 130.0;
	for (int32 i = 0; i < Count; i++)
	{
		const glp_prop& Prop = Props[i];
		if (!Solid(Prop.kind) || (Prop.kind == GLP_PROP_TREE) != bTree)
		{
			continue;
		}
		const FTransform Stands = PoseOf(SimVector(Prop.position), FQuat(FVector::YAxisVector, FMath::DegreesToRadians(Prop.yaw_degrees)));
		const FVector Half = bTree ? FVector(16.0, 16.0, 600.0) : FVector(Prop.size[0] * 50.0, Prop.size[2] * 50.0, Prop.size[1] * 100.0), Off = Stands.GetRotation().UnrotateVector(At - Stands.GetLocation());
		const double Far = FVector2D(FMath::Max(FMath::Abs(Off.X) - Half.X, 0.0), FMath::Max(FMath::Abs(Off.Y) - Half.Y, 0.0)).Size();
		if (Far >= Best)
		{
			continue;
		}
		Best = Far;
		bTower = Prop.kind == GLP_PROP_TOWER;
		Stopper.Foot = Stands.GetLocation();
		Stopper.Turn = Stands.GetRotation();
		Stopper.Half = Half;
		Stopper.bRound = bTree || bTower;
		// The water tower is seen as a round column that widens to its foot (Scripts/world, 0.86 m and 1.42 m on the ground), inside the simulation's square one of 3 m.
		Stopper.Radius = bTower ? Prop.size[0] * 28.7 : 16.0;
		Stopper.Flare = bTower ? Prop.size[0] * 18.7 : 0.0;
		Stopper.FlareTall = 380.0;
	}
	Stopper.Foot.Z = Floor(Stopper.Foot);
	if (!bTower)
	{
		return;
	}
	// The simulation stops the car at the square: before the corner of it the nose stood three quarters of a metre from the column that it was said to have struck. It goes on as far as that.
	const FVector Off(At.X - Stopper.Foot.X, At.Y - Stopper.Foot.Y, 0.0);
	const double Along = Off | Out, Root = Along * Along - Off.SizeSquared2D() + FMath::Square(StopperRadius(At.Z - Stopper.Foot.Z));
	const double Gap = Root > 0.0 ? FMath::Clamp(Along - FMath::Sqrt(Root), 0.0, 100.0) : 0.0;
	Stopper.Face -= Out * Gap;
	Surge += FVector(-Out.X, 0.0, Out.Y) * (Gap * 0.01);
	SurgeSeconds += static_cast<float>(Gap * 0.01) / FMath::Max(Blow.Speed, 5.f);
}

/** A truck or a bus goes on: where it is now. */
void FGlpCrash::PlaceStopper()
{
	if (!Stopper.bMoves || !Now.Bodies[Drones].IsValidIndex(Hit.Drone))
	{
		return;
	}
	const glp_body& Body = Now.Bodies[Drones][Hit.Drone];
	const FTransform Pose = PoseOf(SimVector(Body.position), SimQuat(Body.orientation));
	Stopper.Foot = Pose.GetLocation();
	Stopper.Foot.Z = Floor(Stopper.Foot);
	Stopper.Turn = Pose.GetRotation();
	Stopper.Velocity = Pose.TransformVectorNoScale(FVector(0.0, -100.0 * Body.speed, 0.0));
}

double FGlpCrash::StopperRadius(double Height) const
{
	return Stopper.Radius + Stopper.Flare * FMath::Pow(1.0 - FMath::Clamp(Height / Stopper.FlareTall, 0.0, 1.0), 2.3);
}

/** Sets a flying thing back to the face of what stopped the car and takes the speed out of it that went in there. */
bool FGlpCrash::StoppedBy(FVector& Place, FVector& Velocity, double Thick, double Bounce) const
{
	if (!Stopper.bKnown)
	{
		return false;
	}
	const FVector Off = Stopper.Turn.UnrotateVector(Place - Stopper.Foot);
	if (Off.Z < Stopper.Clear || Off.Z > Stopper.Half.Z)
	{
		return false;
	}
	FVector Out;
	double Deep;
	if (Stopper.bRound)
	{
		const double Far = Off.Size2D();
		Deep = StopperRadius(Off.Z) + Thick - Far;
		Out = Far > 1.0 ? FVector(Off.X / Far, Off.Y / Far, 0.0) : FVector::XAxisVector;
	}
	else
	{
		const double X = Stopper.Half.X + Thick - FMath::Abs(Off.X), Y = Stopper.Half.Y + Thick - FMath::Abs(Off.Y);
		Deep = FMath::Min(X, Y);
		Out = X < Y ? FVector(Off.X < 0.0 ? -1.0 : 1.0, 0.0, 0.0) : FVector(0.0, Off.Y < 0.0 ? -1.0 : 1.0, 0.0);
	}
	if (Deep <= 0.0)
	{
		return false;
	}
	Out = Stopper.Turn.RotateVector(Out);
	Place += Out * Deep;
	const FVector Going = Velocity - Stopper.Velocity;
	if (const double Into = Going | Out; Into < 0.0)
	{
		Velocity = Stopper.Velocity + (Going - Out * Into) * 0.8 - Out * (Into * Bounce);
	}
	return true;
}

// ---- what it leaves behind ----------------------------------------------------------------------------------

void FGlpCrash::WipeTraces()
{
	Traces = FTraces();
	for (const TStrongObjectPtr<UDecalComponent>& Card : MarkCards)
	{
		if (Card && Card->GetVisibleFlag())
		{
			Card->SetVisibility(false);
		}
	}
}

/** From this blow on its traces are on the road: MoveTraces lays them. */
void FGlpCrash::LeaveTraces(const FGlpBlow& Blow, const FTransform& Car)
{
	const FVector At = Car.TransformPosition(FVector(Blow.Point)), Push = Car.TransformVectorNoScale(FVector(Blow.Push)), Under = Car.TransformPosition(FVector(0.0, 0.0, View ? View->GroundZ() : -60.0));
	WipeTraces();
	Traces.Away = FVector(Push.X, Push.Y, 0.0).GetSafeNormal();
	// Not of a car that comes down on its nose or its roof, nor of one struck in the air.
	Traces.bLaid = Blow.Struck != EGlpStruck::Cow && FMath::Abs(Push.Z) < 0.4 && !Traces.Away.IsZero() && Car.GetUnitAxis(EAxis::Z).Z > 0.7 && FMath::Abs(Under.Z - Floor(Under)) < 60.0;
	Traces.bNose = Blow.Push.Y > 0.5f;
	Traces.Side = (Blow.Seed >> 3) & 1 ? 1.0 : -1.0;
	Traces.Much = FMath::GetMappedRangeValueClamped(FVector2f(8.f, 22.f), FVector2f(0.45f, 1.f), Blow.Speed);
	Traces.Car = Car;
	Traces.Place = (Stopper.bKnown ? Stopper.Face : At) + Traces.Away * 55.0;
	Traces.Paint = PaintNow();
}

void FGlpCrash::MoveTraces(float Passes)
{
	if (!Traces.bLaid)
	{
		return;
	}
	Traces.Age += Passes;
	const FTransform Car = CarNow();
	const FBox3f Body = Metal.Body().IsValid ? Metal.Body() : FBox3f(FVector3f(-85.f, -200.f, -40.f), FVector3f(85.f, 200.f, 90.f));
	const double Ground = View ? View->GroundZ() : -60.0;
	const bool bUpright = Car.GetUnitAxis(EAxis::Z).Z > 0.85, bRoad = Now.Soil < 2;
	if (Traces.Told[Litter] < Traces.Much - 0.02f)
	{
		LayMark(Litter, Traces.Place, Traces.Away, 220.0, 220.0, Traces.Much * FMath::SmoothStep(0.04f, 0.9f, Traces.Age));
	}
	// From where it stood at the blow to the farthest it has come: the front tyres over what little road the crushed nose left them, the metal under it over all that the wreck slides.
	auto Drawn = [&](EMark Which, int32 Slot, const FVector& Foot, double Least, double Most, double HalfWide)
	{
		const FVector First = Traces.Car.TransformPosition(Foot), Last = Car.TransformPosition(Foot);
		const double Long = FVector::Dist2D(First, Last);
		if (bUpright && bRoad && Long > Least && Long < Most && Long > Traces.Long[Slot] + 1.0)
		{
			Traces.Long[Slot] = Long;
			LayMark(Which, (First + Last) * 0.5, Last - First, HalfWide, 0.5 * Long + 9.0, Traces.Much);
		}
	};
	if (Traces.bNose && Stopper.bKnown && View)
	{
		Drawn(RubberLeft, 0, FVector(View->WheelHome(0).X, View->WheelHome(0).Y, Ground), 14.0, 260.0, 10.5);
		Drawn(RubberRight, 1, FVector(View->WheelHome(1).X, View->WheelHome(1).Y, Ground), 14.0, 260.0, 10.5);
	}
	if (Traces.bNose)
	{
		const FVector3f Torn = Metal.Moved(FVector3f(0.f, Body.Min.Y + 25.f, FMath::Lerp(Body.Min.Z, Body.Max.Z, 0.3f)));
		Drawn(Scored, 2, FVector(0.0, Torn.Y, Ground), 110.0, 1400.0, 60.0);
		// Water and oil run out of the torn front once the wreck stands, down the road if it falls, else off to one side.
		if (Traces.Rests <= 0.f && Traces.Age > 0.25f && bUpright && CarVelocity.Size() < 70.0)
		{
			Traces.Spring = Car.TransformPosition(FVector(Torn.X, Torn.Y + 12.0, Ground));
			const FVector Falls(Floor(Traces.Spring - FVector(150.0, 0.0, 0.0)) - Floor(Traces.Spring + FVector(150.0, 0.0, 0.0)), Floor(Traces.Spring - FVector(0.0, 150.0, 0.0)) - Floor(Traces.Spring + FVector(0.0, 150.0, 0.0)), 0.0);
			const FVector Side = Car.GetUnitAxis(EAxis::X) * Traces.Side;
			Traces.Runs = (Falls.Size() > 2.4 ? Falls : FVector(Side.X, Side.Y, 0.0) + Traces.Away * 0.35).GetSafeNormal();
			Traces.Rests = UE_KINDA_SMALL_NUMBER;
		}
		if (Traces.Rests > 0.f)
		{
			Traces.Rests += Passes;
			LayMark(Spill, Traces.Spring + Traces.Runs * 57.0, Traces.Runs, 150.0, 150.0, Traces.Much * (1.f - FMath::Exp(-Traces.Rests / 1.3f)));
		}
	}
	// The car's paint on what it struck: on the tower or a wall, not on a trunk, whose bark comes off, nor on a truck, which drives on with it.
	if (Stopper.bKnown && !Stopper.bMoves && (!Stopper.bRound || Stopper.Flare > 0.0))
	{
		const FVector Off = Stopper.Turn.UnrotateVector(Stopper.Face - Stopper.Foot), Across = Stopper.Turn.UnrotateVector(Stopper.Out);
		const FVector Out = Stopper.Turn.RotateVector(Stopper.bRound ? FVector(Off.X, Off.Y, 0.0).GetSafeNormal() : FMath::Abs(Across.X) > FMath::Abs(Across.Y) ? FVector(FMath::Sign(Across.X), 0.0, 0.0) : FVector(0.0, FMath::Sign(Across.Y), 0.0));
		ShowMark(Scar, FTransform(FRotationMatrix::MakeFromXY(-Out, -FVector::UpVector).ToQuat(), Stopper.Face, FVector(0.60, 0.40, 1.0)), Traces.Much * FMath::SmoothStep(0.f, 0.06f, Traces.Age));
	}
}

/** Lays a mark flat on the ground round Middle; Along: the way its picture runs down. */
void FGlpCrash::LayMark(EMark Which, const FVector& Middle, const FVector& Along, double HalfWide, double HalfLong, float Amount)
{
	const FVector Ahead = FVector(Along.X, Along.Y, 0.0).GetSafeNormal(UE_SMALL_NUMBER, FVector::XAxisVector) * (0.7 * HalfLong), Side = FVector(-Ahead.Y, Ahead.X, 0.0).GetSafeNormal() * (0.7 * HalfWide);
	const double Fore = Floor(Middle + Ahead), Aft = Floor(Middle - Ahead), Right = Floor(Middle + Side), Left = Floor(Middle - Side);
	const FVector Slope = Ahead * 2.0 + FVector::UpVector * (Fore - Aft), Up = FVector::CrossProduct(Slope, Side * 2.0 + FVector::UpVector * (Right - Left)).GetSafeNormal(UE_SMALL_NUMBER, FVector::UpVector);
	// Ten centimetres up and down: what the road lies off the ground's height, and no wheel or tuft painted over more than its foot.
	ShowMark(Which, FTransform(FRotationMatrix::MakeFromXY(-Up, Slope).ToQuat(), FVector(Middle.X, Middle.Y, 0.25 * (Fore + Aft + Right + Left)), FVector(0.10, HalfLong * 0.01, HalfWide * 0.01)), Amount);
}

/** Where: along its X the way it is projected, its picture down along Y and to the right along Z, its scale half its size in metres. */
void FGlpCrash::ShowMark(EMark Which, const FTransform& Where, float Amount)
{
	UDecalComponent* Card = MarkCards[Which].Get();
	if (!Card || Amount < 0.01f)
	{
		return;
	}
	if (!Card->GetComponentTransform().Equals(Where, 0.001))
	{
		Card->SetWorldTransform(Where);
	}
	if (!Card->GetVisibleFlag() || FMath::Abs(Amount - Traces.Told[Which]) > 0.012f)
	{
		// Each telling makes the decal anew: only when it shows. Always before it is seen, or it would come up whole, as the last crash left it.
		Traces.Told[Which] = Amount;
		Card->SetDecalColor(FLinearColor(Traces.Paint.R, Traces.Paint.G, Traces.Paint.B, Amount));
	}
	if (!Card->GetVisibleFlag())
	{
		Card->SetVisibility(true);
	}
}

/** The wheels at the struck end go back with the metal they hang on and stand askew: a blow bends the arms and the track rods long before it hurts the wheel. */
void FGlpCrash::PushWheels(const FGlpDamage& Bent, FGlpCarView* Car, int32 Lost)
{
	for (int32 i = 0; Car && i < 4; i++)
	{
		const FVector Hub = Car->WheelHome(i);
		FVector3f Push = Bent.Bent() ? Bent.Shift(FVector3f(Hub)) : FVector3f::ZeroVector;
		double Turned = 0.0, Swings = 0.0;
		if (i < 2 && Bent.Bent() && Bent.Drawn())
		{
			// The arch before a front wheel is pressed against its tyre, and with the tyre go the arm and the track rod: it stands farther askew than its hub has gone back, and splayed, turned about its
			// rear edge. (About its middle that edge went in through the wall behind it, which then stood before the rim.)
			Swings = 24.0;
			if (const FVector3f Arch = Bent.Shift(FVector3f(Hub) - FVector3f(0.f, 32.f, 0.f)); Arch.Y > 2.f && 0.6f * Arch.Y > Push.Y)
			{
				Push.Y = 0.6f * Arch.Y;
				Turned = FMath::Min(0.4 * Arch.Y, 5.0);
			}
		}
		if (i == Lost)
		{
			continue;
		}
		if (Push.SizeSquared() < 2.f)
		{
			Car->PushWheel(i, FVector::ZeroVector, FQuat::Identity);
			continue;
		}
		const double Side = Hub.X > 0.0 ? 1.0 : -1.0, Hard = FMath::Min(Push.Size(), 24.f);
		const double Toe = FMath::DegreesToRadians((i == 0 ? 1.25 : 0.8) * Hard + Turned);
		const FQuat Askew = FQuat(FVector::ZAxisVector, Side * Toe) * FQuat(FVector::YAxisVector, FMath::DegreesToRadians(-Side * 0.42 * Hard));
		Car->PushWheel(i, FVector(FMath::Clamp(Push.X * 0.6f, -7.f, 7.f) + Side * Swings * FMath::Sin(Toe), FMath::Clamp(Push.Y * 1.1f, -21.f, 21.f), 0.0), Askew);
	}
}

/** A hard blow beside the car's middle takes the wheel there with it, three times out of four. */
int32 FGlpCrash::WheelLost(const FGlpBlow& Blow) const
{
	static const bool bAsked = FParse::Param(FCommandLine::Get(), TEXT("GlpWheelOff"));
	const bool bLevel = FMath::Abs(Blow.Push.Z) < 0.3f && Blow.Struck != EGlpStruck::Cow;
	const bool bBeside = Blow.Struck != EGlpStruck::Wall && (FMath::Abs(Blow.Push.X) > 0.6f || FMath::Abs(Blow.Point.X) > 38.f);
	if (!View || !bLevel || (!bAsked && !(bBeside && Blow.Speed > 25.f && (Blow.Seed >> 2) % 4 != 0)))
	{
		return INDEX_NONE;
	}
	int32 Nearest = INDEX_NONE;
	double Best = bAsked ? 400.0 : 125.0;
	for (int32 i = 0; i < 4; i++)
	{
		if (const double Far = FVector::Dist2D(View->WheelHome(i), FVector(Blow.Point)); Far < Best)
		{
			Best = Far;
			Nearest = i;
		}
	}
	return Nearest;
}

void FGlpCrash::LetWheelGo(const FTransform& Car, const FVector& Velocity)
{
	if (Lost == INDEX_NONE || !View)
	{
		return;
	}
	const FVector Out = Car.TransformVectorNoScale(FVector(View->WheelHome(Lost).X > 0.0 ? 1.0 : -1.0, 0.0, 0.0));
	Roller = FRoller();
	Roller.Index = Lost;
	Roller.Radius = FMath::Max(Spec.wheel_radius * 100.0, 20.0);
	Roller.Hub = Car.TransformPosition(FVector(View->WheelHome(Lost).X, View->WheelHome(Lost).Y, View->GroundZ() + Roller.Radius + 4.0));
	Roller.Velocity = Velocity * Chance.FRandRange(0.62f, 0.8f) + Out * Chance.FRandRange(220.f, 380.f) + FVector(0.0, 0.0, Chance.FRandRange(230.f, 360.f));
	const FVector Ahead = -Car.TransformVectorNoScale(FVector::YAxisVector);
	Roller.Heading = FMath::Atan2(Ahead.X, -Ahead.Y);
	Roller.Lean = 0.1 * Chance.FRandRange(-1.f, 1.f);
	Roller.Falls = Chance.FRandRange(-1.6f, 1.6f);
	Roller.Spin = Velocity.Size2D() / Roller.Radius;
}

void FGlpCrash::MoveWheel(float DeltaSeconds)
{
	if (Roller.Index == INDEX_NONE || !View)
	{
		return;
	}
	const double Ground = Floor(Roller.Hub), Half = 10.0;      // half a tyre's width
	for (double Left = DeltaSeconds; Left > 1e-6; Left -= 1.0 / 240.0)
	{
		const double H = FMath::Min(Left, 1.0 / 240.0);
		Roller.Velocity.Z -= Gravity * H;
		Roller.Hub += Roller.Velocity * H;
		StoppedBy(Roller.Hub, Roller.Velocity, Roller.Radius * 0.6, 0.35);
		Roller.Lean += Roller.Falls * H;
		const double Fast = Roller.Velocity.Size2D();
		const double Foot = Ground + Roller.Radius * FMath::Abs(FMath::Cos(Roller.Lean)) + Half * FMath::Abs(FMath::Sin(Roller.Lean));
		if (Roller.Hub.Z <= Foot)
		{
			Roller.Hub.Z = Foot;
			if (Roller.Velocity.Z < 0.0)
			{
				const double Hard = -Roller.Velocity.Z;
				Roller.Velocity.Z = Hard > 55.0 ? 0.46 * Hard : 0.0;
				Roller.Falls = Roller.Falls * 0.5 + (Hard > 55.0 ? Chance.FRandRange(-1.f, 1.f) * 0.0022 * Hard : 0.0);
			}
			// Its tyre holds it to the way it points; the way it points follows its lean, as a coin's does.
			const double Grip = 1.0 - FMath::Exp(-9.0 * H), Wanted = FMath::Atan2(Roller.Velocity.X, -Roller.Velocity.Y);
			Roller.Heading += FMath::FindDeltaAngleRadians(Roller.Heading, Wanted) * Grip;
			const FVector Along(FMath::Sin(Roller.Heading), -FMath::Cos(Roller.Heading), 0.0);
			const FVector Aside = FVector(Roller.Velocity.X, Roller.Velocity.Y, 0.0) - Along * (Roller.Velocity | Along);
			Roller.Velocity -= Aside * Grip;
			const bool bDown = FMath::Abs(Roller.Lean) > 1.3;
			const double Slower = FMath::Max(1.0 - (bDown ? 520.0 : 130.0) * H / FMath::Max(Fast, 1.0), 0.0);
			Roller.Velocity.X *= Slower;
			Roller.Velocity.Y *= Slower;
			const double Turns = bDown ? 0.0 : FMath::Clamp(Gravity * FMath::Tan(FMath::Clamp(Roller.Lean, -1.0, 1.0)) / FMath::Max(Fast, 150.0), -3.0, 3.0) * H;
			Roller.Velocity = Roller.Velocity.RotateAngleAxisRad(Turns, FVector::UpVector);
			Roller.Heading += Turns;
			Roller.Spin = FMath::Lerp(Roller.Spin, bDown ? 0.0 : Fast / Roller.Radius, 1.0 - FMath::Exp(-14.0 * H));
			// It stands while it is fast, and falls over once it is not.
			const double Stands = FMath::Clamp((Fast - 160.0) / 260.0, 0.0, 1.0);
			Roller.Falls += (FMath::Lerp(1.1 * Gravity / Roller.Radius * FMath::Sin(Roller.Lean), -22.0 * Roller.Lean - 2.2 * Roller.Falls, Stands)) * H;
			if (FMath::Abs(Roller.Lean) >= UE_DOUBLE_HALF_PI)
			{
				Roller.Lean = FMath::Sign(Roller.Lean) * UE_DOUBLE_HALF_PI;
				Roller.Falls = 0.0;
			}
		}
		Roller.Rolled += Roller.Spin * H;
	}
	const FQuat Turn = FQuat(FVector::ZAxisVector, Roller.Heading) * FQuat(FVector::YAxisVector, Roller.Lean);
	View->PlaceWheel(Roller.Index, Roller.Hub, Turn, static_cast<float>(FMath::Fmod(Roller.Rolled, UE_DOUBLE_TWO_PI)));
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
		double Lands = 0.0;      // cm/s
		for (float Left = DeltaSeconds; Left > 0.f; Left -= 1.f / 240.f)
		{
			const float H = FMath::Min(Left, 1.f / 240.f);
			Part.Velocity.Z -= Gravity * H;
			Part.Velocity *= FMath::Exp(-0.15f * H);
			Part.Centre += Part.Velocity * H;
			StoppedBy(Part.Centre, Part.Velocity, 0.5 * Part.Half.GetMin() + 0.2 * Part.Half.GetMax(), 0.12);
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
				Lands = FMath::Max(Lands, -Into);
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
		Part.Rang += DeltaSeconds;
		if (Lands > 90.0 && Part.Rang > 0.08f)
		{
			// A bumper of a metre and a half is heard over a mirror.
			Part.Rang = 0.f;
			Sound.Add(FGlpCrashHeard::Part, HeardPlace(Part.Centre), static_cast<float>(FMath::Min(Lands / 550.0, 1.0) * (0.35 + 0.65 * FMath::Min(Part.Half.GetMax() / 65.0, 1.0))));
		}
		Part.Still = bTouches && Part.Velocity.SizeSquared() < 120.0 && Part.Spin.SizeSquared() < 0.3 ? Part.Still + DeltaSeconds : 0.f;
		Mesh->SetWorldTransform(FTransform(Part.Turn, Part.Centre - Part.Turn.RotateVector(Part.Middle)));
	}
}

void FGlpCrash::OffCabin(FVector& Position, FVector& Velocity) const
{
	const FTransform Car = CarNow();
	FVector Out;
	double Deep = 0.0;
	if (AskInCabin && AskInCabin(Car.InverseTransformPositionNoScale(Position), Out, Deep))
	{
		Out = Car.TransformVectorNoScale(Out);
		Position += Out * Deep;
		Velocity -= Out * (1.25 * FMath::Min((Velocity - CarVelocity) | Out, 0.0));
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
	if (bShardsShown && !Bits.ContainsByPredicate([](const FBit& Bit) { return !Bit.bRests; }))
	{
		return;      // all of it lies still, for the rest of the drive after a knock
	}
	TArray<FTransform> Shards, Crumbs;
	TArray<float> ShardData, CrumbData;
	Shards.Reserve(ShardCount);
	Crumbs.Reserve(CrumbCount);
	const bool bPlate = ShardMesh->GetStaticMesh() && ShardMesh->GetStaticMesh()->GetName() != TEXT("Cube");
	for (FBit& Bit : Bits)
	{
		if (!Bit.bRests)
		{
			Bit.Age += DeltaSeconds;
			const double Drag = 0.0009 / FMath::Max(Bit.Size.GetMax(), 0.5);        // light things stop in the air
			Bit.Velocity -= Bit.Velocity * FMath::Min(Bit.Velocity.Size() * Drag * DeltaSeconds, 0.5);
			Bit.Velocity.Z -= Gravity * DeltaSeconds;
			Bit.Position += Bit.Velocity * DeltaSeconds;
			StoppedBy(Bit.Position, Bit.Velocity, 0.25 * Bit.Size.GetMax(), 0.12);
			if (Bit.bOutside && !Bit.bSplinter)
			{
				// Since 0.95 the pieces come off the face of what was struck, which is where the car's nose, or its flank, stands: some flew through the windscreen into the dashboard.
				OffCabin(Bit.Position, Bit.Velocity);
			}
			if (Bit.bSplinter && AskInCar && AskInCar(CarNow().InverseTransformPositionNoScale(Bit.Position)))
			{
				Bit.Size = FVector::ZeroVector;
				Bit.bRests = true;
				continue;
			}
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
					if (Bit.bGlass && Sound.Count < 6)
					{
						Sound.Add(FGlpCrashHeard::Crumb, HeardPlace(Bit.Position), static_cast<float>(-Bit.Velocity.Z / 400.0));
					}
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
	Bits.RemoveAll([](const FBit& Bit) { return Bit.Size.IsZero(); });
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
		StoppedBy(Spark.Position, Spark.Velocity, 0.5, 0.4);
		OffCabin(Spark.Position, Spark.Velocity);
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
	// What a picture shows of a spark is its way past the eye, and the eye goes along with the wreck. The engine smears a thing without a velocity of its own by that of what lies behind it: a streak
	// before the country rushing past became a lozenge. So the sparks are drawn after that blur (M_CrashSpark), with the eye's way and its turning in their own shape. A cut is no way.
	const double Part = DeltaSeconds > 1e-4f ? Open / DeltaSeconds : 0.0;
	FVector Went = (Eye.Location - SparkEye) * Part;
	FVector Axis;
	double Angle;
	FQuat Swing = Eye.Rotation * SparkEyeTurn.Inverse();
	Swing.EnforceShortestArcWith(FQuat::Identity);
	Swing.ToAxisAndAngle(Axis, Angle);
	Angle *= Part;
	if (Went.Size() > 9000.0 * Open || FMath::Abs(Angle) > 12.0 * Open)
	{
		Went = FVector::ZeroVector;
		Angle = 0.0;
	}
	const FQuat Turned(Axis, Angle);
	SparkEye = Eye.Location;
	SparkEyeTurn = Eye.Rotation;
	for (int32 i = 0; i < Sparks.Num() && i < SparkCount; i++)
	{
		const FSpark& Spark = Sparks[i];
		const FVector ToEye = Eye.Location - Spark.Position;
		const FVector Way = Spark.Position - (Eye.Location + Turned.RotateVector(Spark.Position - Spark.Velocity * Open - Eye.Location + Went));
		const float Far = static_cast<float>(ToEye.Size());
		const float Length = static_cast<float>(Way.Size()) + Spark.Wide;
		const float Wide = FMath::Max(Spark.Wide, Far * Pixel * 3.4f);      // two of the drawn picture's pixels, which are larger than the shown one's: nothing smooths what comes this late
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
				Flame.Seat = FireSeat + FVector3f((i - 1) * 32.f + Chance.FRandRange(-8.f, 8.f), i == 1 ? 0.f : Chance.FRandRange(-3.f, 10.f), i == 1 ? -4.f : -12.f);
				Flame.Start = i * 1.07f;
				Flame.Size = i == 1 ? 0.62f : Chance.FRandRange(0.36f, 0.48f);
				Flame.Life = 1e6f;
				Flame.In = 0.15f;
				Flame.Swell = 1.1f;
				Flame.bFlip = i & 1;
				Flame.Wait = 0.09f * i;
				Flame.Heat = 0.80f;
				Flame.Tint = Soot;
				AddCloud(Flame);
			}
		}
		// Many thin puffs, each past its first pictures (a ball with an edge), make one plume; a few thick ones are seen one by one.
		for (SmokeDue += DeltaSeconds * 8.f * Fire; SmokeDue >= 1.f; SmokeDue -= 1.f)
		{
			FCloud Smoke;
			Smoke.Sheet = Puff;
			Smoke.Foot = FirePlace + Up * Chance.FRandRange(110.f, 200.f) + Chance.VRand() * 22.0 - Going * 0.18;
			Smoke.Velocity = Going * 0.25;
			Smoke.Drift = Wind + Up * Chance.FRandRange(190.f, 270.f);
			Smoke.Size = Chance.FRandRange(0.45f, 0.70f);
			Smoke.Grow = 0.42f;
			Smoke.Start = 0.45f;
			Smoke.Life = Chance.FRandRange(2.2f, 3.0f);
			Smoke.In = 0.5f;
			Smoke.Away = 1.6f;
			Smoke.Pace = 0.8f;
			Smoke.Opacity = bSeat ? 0.26f : 0.40f;      // it stands between the driver and the flames
			Smoke.Tint = FLinearColor(0.055f, 0.052f, 0.05f);
			Smoke.bFlip = Chance.FRand() < 0.5f;
			AddCloud(Smoke);
		}
		Metal.Char(0.55f * FMath::SmoothStep(0.3f, 3.f, FireAge), FireSeat);
	}
	// Water on a hot engine: from three fifths of the damage on while it drives, and out of the torn front in the first seconds after a crash.
	const float Boils = FireAge >= 0.f ? 0.8f * (1.f - FMath::SmoothStep(0.9f, 2.6f, FireAge)) : FMath::GetMappedRangeValueClamped(FVector2f(0.58f, 0.95f), FVector2f(0.f, 1.f), LastDamage);
	Sound.Steam = Boils > 0.02f ? Boils : 0.f;
	if (Boils > 0.02f && bSheets)
	{
		const FBox3f Body = Metal.Body();
		// The faster the car, the farther apart its puffs would hang, and from the seat each is past in a tenth of a second.
		const float Often = 1.f + FMath::Min(static_cast<float>(Going.Size()) / 1500.f, 1.2f);
		for (SteamDue += DeltaSeconds * (6.f + 10.f * Boils) * FMath::Min(Boils * 2.f, 1.f) * Often; SteamDue >= 1.f; SteamDue -= 1.f)
		{
			const FVector3f Vent = Metal.Moved(FVector3f(Chance.FRandRange(-38.f, 38.f), Body.Min.Y + Chance.FRandRange(22.f, 55.f), Body.Min.Z + 0.55f * (Body.Max.Z - Body.Min.Z)));
			FCloud Vapour;
			Vapour.Sheet = Chance.FRand() < 0.35f && Going.Size() < 500.0 ? Steam : Puff;
			Vapour.Foot = Car.TransformPosition(FVector(Vent)) - Up * (Vapour.Sheet == Puff ? 18.0 : 4.0);
			Vapour.Velocity = Going * 0.85 + Up * Chance.FRandRange(60.f, 140.f);
			Vapour.Halt = 0.22f;
			Vapour.Drift = Wind + Up * 70.0;
			Vapour.Size = Vapour.Sheet == Puff ? Chance.FRandRange(0.20f, 0.34f) : Chance.FRandRange(0.35f, 0.6f);
			Vapour.Grow = 0.55f;
			Vapour.Start = Vapour.Sheet == Puff ? 0.45f : 0.f;
			Vapour.Life = Chance.FRandRange(0.8f, 1.5f);
			Vapour.In = 0.16f;
			Vapour.Away = 0.8f;
			Vapour.Pace = 1.3f;
			Vapour.Opacity = (FireAge >= 0.f ? 0.15f : 0.32f) * Boils;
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
			// From under the bumper, or from the brake disc the car now lies on.
			const FVector Corner = Lost != INDEX_NONE && View && Chance.FRand() < 0.7f ? View->WheelHome(Lost) : FVector(Chance.FRandRange(-45.f, 45.f), Body.Min.Y + Chance.FRandRange(20.f, 90.f), 0.0);
			const FVector From = Car.TransformPosition(FVector(Corner.X, Corner.Y, Ground + 1.0));
			if (Now.Soil < 3)
			{
				ThrowSparks(From, Going * 0.62 + Up * 60.0, 240.f, 1, 0.5f);
			}
		}
	}
	// The dust of the plain behind the car, which the game's own puffs leave out once the drive is over; a wreck throws more of it, with all of its underside.
	if ((bWrecked || bReplays) && Now.Soil > 0 && Sliding > 400.f && bSheets)
	{
		const float Ground = View ? View->GroundZ() : -60.f;
		for (DustDue += DeltaSeconds * (bAfter ? 16.f : 9.f) * FMath::Min(Sliding / 2000.f, 1.f) * FMath::Min(Now.Soil * 0.5f, 1.f); DustDue >= 1.f; DustDue -= 1.f)
		{
			const float Side = Chance.FRand() < 0.5f ? -62.f : 62.f;
			FCloud Dust;
			Dust.Sheet = Puff;
			Dust.Foot = Car.TransformPosition(FVector(Side + Chance.FRandRange(-20.f, 20.f), bAfter ? Chance.FRandRange(-120.f, 130.f) : 128.f, Ground)) - Going * DeltaSeconds * Chance.FRand();
			Dust.Velocity = Going * 0.22 + Up * Chance.FRandRange(20.f, 70.f);
			Dust.Halt = 0.35f;
			Dust.Drift = Wind * 0.7 + Up * 25.0;
			Dust.Size = Chance.FRandRange(0.18f, 0.28f);
			Dust.Grow = 0.75f;
			Dust.Start = 0.35f;
			Dust.Life = Chance.FRandRange(1.2f, 1.9f);
			Dust.In = 0.10f;
			Dust.Away = 1.1f;
			Dust.Opacity = bAfter ? 0.34f : 0.22f;
			Dust.Tint = FLinearColor(0.42f, 0.34f, 0.25f) * Chance.FRandRange(0.85f, 1.1f);
			Dust.bFlip = Chance.FRand() < 0.5f;
			AddCloud(Dust);
		}
	}
}

void FGlpCrash::MoveClouds(float DeltaSeconds, const FGlpShot& Eye, bool bInside, const FGlpCrashLight& Light)
{
	const FTransform Car = CarNow();
	// A truck's or a bus's face stands little more than a metre before the driver in the first moments, higher than they sit. The fire comes up out of the gap before it: inside it nobody saw any.
	FTransform Against;
	FVector Going;
	const FBox3f Front = Theirs.Body();
	const bool bAgainst = bInside && Hit.bHeavy && Front.IsValid && StruckPose(Against, Going);
	auto Room = [&](const FVector& Way)
	{
		const FVector From = Against.InverseTransformPositionNoScale(Eye.Location), Along = Against.InverseTransformVectorNoScale(Way);
		double Enters = 0.0, Leaves = 1e9;
		for (int32 Axis = 0; Axis < 2; Axis++)
		{
			const double Slope = FMath::Abs(Along[Axis]) < 1e-4 ? 1e-4 : Along[Axis];
			const double A = (Front.Min[Axis] - From[Axis]) / Slope, B = (Front.Max[Axis] - From[Axis]) / Slope;
			Enters = FMath::Max(Enters, FMath::Min(A, B));
			Leaves = FMath::Min(Leaves, FMath::Max(A, B));
		}
		return Enters < Leaves ? Enters : 1e9;
	};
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
			// Hot gas rises at some four metres a second: over a wreck that still slides it lies back, though not so far that the card would lie in the cabin. From the seat it leans less:
			// a card thins out close before the eye, and a thin ball of fire before the blue sky was a violet veil.
			Cloud.Lean = (FVector::UpVector * 420.0 + (Wind * 0.5 - FVector(CarVelocity.X, CarVelocity.Y, 0.0) * 0.8).GetClampedToMaxSize(bInside ? 150.0 : 460.0)).GetSafeNormal();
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
		// A fire grows from a lick to its full height; it does not fade in.
		const float Swollen = Cloud.Swell > 0.f ? FMath::Lerp(0.22f, 1.f, 1.f - FMath::Square(1.f - FMath::Min(Cloud.Age / Cloud.Swell, 1.f))) : 1.f;
		const float Size = (Cloud.Size + Cloud.Grow * Cloud.Age) * Swollen;
		const float Tall = Sheet.Tall * Size * 100.f, Wide = Sheet.Wide * Size * 100.f;
		// From the seat what burns stands a little farther off, beyond the bonnet that has come up: a flat card through its fold would tint half of it.
		// A short bonnet's fire stands a metre and a half away all the same.
		const FVector Ahead(Cloud.Foot.X - Eye.Location.X, Cloud.Foot.Y - Eye.Location.Y, 0.0);
		// From outside too: the flames come up from behind the fold, which hides their foot, not out of a slot in the paint before it.
		const double Off = Ahead.Size();
		double Push = !bInside ? (Cloud.bOnCar ? 60.0 : 0.0) : Cloud.bOnCar ? FMath::Max(30.0, 150.0 - Off) : 30.0;
		if (bAgainst && Cloud.bOnCar)
		{
			// Not nearer than the bonnet's fold, though, or it burns this side of it.
			Push = FMath::Min(Push, FMath::Max(Room(Ahead.GetSafeNormal()) - 12.0, 105.0) - Off);
		}
		const FVector Foot = Cloud.Foot + Ahead.GetSafeNormal() * Push;
		const FVector Middle = Foot + Cloud.Lean * (Tall * 0.5);
		FVector Face = Eye.Location - Middle;
		// The card stands along the way the smoke rises and turns to the eye about it; seen from above it leans back a little.
		Face -= Cloud.Lean * (Face | Cloud.Lean) * 0.72;
		Face = Face.GetSafeNormal(UE_SMALL_NUMBER, FVector::ForwardVector);
		const FVector Rise = (Cloud.Lean - Face * (Cloud.Lean | Face)).GetSafeNormal(UE_SMALL_NUMBER, FVector::UpVector);
		const FVector Right = FVector::CrossProduct(Face, Rise);
		Card->SetWorldTransform(FTransform(FMatrix(Right, -Rise, Face, FVector::ZeroVector).ToQuat(), Foot + Rise * (Tall * 0.5), FVector(Wide * 0.01, Tall * 0.01, 1.0)));
		if (Card->GetMaterial(0) != Sheet.Material.Get())
		{
			Card->SetMaterial(0, Sheet.Material.Get());
		}
		const float Flip = Cloud.bFlip ? -1.f : 1.f;
		// How much of it has come, or is still there: the material thins it out by that (crash.py), an older one only dims it.
		const float Thick = FMath::SmoothStep(0.f, Cloud.In, Cloud.Age) * (1.f - FMath::SmoothStep(Cloud.Life - Cloud.Away, Cloud.Life, Cloud.Age));
		const FVector Near = Middle - FirePlace;
		// Steam sends back nearly all of a fire's light, smoke a twentieth. Lit in full it stood brighter than the flames it comes from, a yellow sheet as high as the wreck.
		const float Lit = FireLit * Flicker / (1.f + static_cast<float>(Near.SizeSquared()) / 40000.f) * (Cloud.Tint.R > 0.5f ? 0.08f : 1.f);
		// From the seat the ball stands before the eyes a few times as large as from the road, its finest tongues a hand wide: as bright as out there it was one even orange wall. The engine's
		// flames, seen past the bonnet's edge and through smoke, need more. And at night, when all of a flame is a hundred times white, it is held to where it still has a middle and an edge.
		// Finer flames are dark between their tongues, and stand a good deal more light: the ball from the seat too.
		const bool bFlames = Sheet.bFine && (Cloud.Sheet == Burst || Cloud.Sheet == Engine);
		const float Daylight = FMath::Clamp((Light.Ev - 8.f) / 4.f, 0.f, 1.f);
		const float Stands = bFlames ? (!bInside ? 1.3f : Cloud.Sheet == Engine ? 1.95f : 1.1f) * (1.f + 0.6f * Daylight) : !bInside ? 1.f : Cloud.Sheet == Engine ? 1.5f : 0.65f;
		const float Burns = Cloud.Heat * (1.f + Cloud.Flash * FMath::Exp(-Cloud.Age / 0.13f)) * Stands;
		// By day it stands before clouds as bright as itself, and what of it is dim there is only a dirty haze.
		const float Most = (!bInside ? 30.f : Cloud.Sheet == Engine ? 8.f : 3.5f) * (1.f + 1.2f * Daylight) * FMath::Pow(2.f, Light.Ev) * 1.2f / FMath::Max(Sheet.Glow, 1.f);
		Card->SetCustomPrimitiveDataVector4(0, FVector4(FMath::Fmod(Run, static_cast<float>(Sheet.Pictures)), Flip * (Sheet.bFine ? FMath::Max(Thick, 0.004f) : 1.f), Cloud.Opacity * (Sheet.bFine ? 1.f : Thick),
			FMath::Min(Burns, Most)));
		Card->SetCustomPrimitiveDataVector4(4, FVector4(Cloud.Tint.R, Cloud.Tint.G, Cloud.Tint.B, FMath::Clamp(Wide * 0.12f, 12.f, 60.f)));
		Card->SetCustomPrimitiveDataVector4(8, FVector4((Light.Towards | Right) * Flip, Light.Towards | Rise, Light.Towards | Face, Cloud.Sheet == Burst || Cloud.Sheet == Engine ? Lit * 0.4f : Lit));
		// The pattern of the finer flames, and of the rims of smoke, grows with the card, so it goes by the size the cloud comes to; every fire begins at a place of its own in it.
		// The flash of petrol vapour is one bright body before it tears into tongues: with the whole of the pattern at once the small ball was a net of fire.
		const float Torn = Cloud.Sheet == Burst ? FMath::Lerp(0.45f, 1.f, FMath::SmoothStep(0.08f, 0.4f, Cloud.Age)) : 1.f;
		Card->SetCustomPrimitiveDataVector4(12, FVector4(Sheet.Wide * Cloud.Size, Sheet.Tall * Cloud.Size, bFlames ? (bInside ? 1.f : 0.8f) * Torn : 0.f, Cloud.Start));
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
		Tell(TEXT("Sun"), FLinearColor(Sun.R, Sun.G, Sun.B, Bright));                        // alpha: what comes out white in the picture
		// Their alphas: the way to the sun.
		Tell(TEXT("Sky"), FLinearColor(Sky.R * 0.92f, Sky.G, Sky.B * 1.12f, Light.Towards.X));
		Tell(TEXT("Ground"), FLinearColor(Sky.R * 0.42f + Sun.R * 0.07f, Sky.G * 0.40f + Sun.G * 0.065f, Sky.B * 0.32f + Sun.B * 0.05f, Light.Towards.Y));
		const float Dim = Dimmed(Light.Ev);
		Tell(TEXT("Fire"), FLinearColor(3600.f * Dim, 1200.f * Dim, 110.f * Dim, Light.Towards.Z));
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
	// In the middle of the flames, a metre and a half up: nearer to the sheet they come out of it burnt a hole into the picture there. From the seat, which sees that sheet from half a metre, less of it.
	// By night a stop less again: at full strength the red of the road before it ran over, and orange turned to mustard.
	const float Dim = Dimmed(Light.Ev), Day = FMath::Clamp((Light.Ev - 8.f) / 4.f, 0.f, 1.f);
	// Once the ball is gone the engine's own flames are half as high: by day, seen from outside, a lamp left up there made an ember of the trunk or the wall over them.
	const float Low = bSeat ? 0.f : Day * FMath::SmoothStep(1.0f, 1.8f, FireAge);
	Lamp->SetIntensity(17000.f * (bSeat ? 0.6f * FMath::Min(Wanted, 1.2f) : Wanted * (1.f - 0.45f * Low)) * Flicker * Dim * FMath::Lerp(0.5f, 1.f, Day));
	FVector Above(12.0 * FMath::Sin(T * 13.f), 12.0 * FMath::Cos(T * 17.f), 150.0 - 65.0 * Low + 14.0 * FMath::Sin(T * 23.f));
	// A car that comes down on its nose has its cabin over the engine: there the lamp stood inside, and wheel, dashboard and pillars were one flat amber. It is kept before the windscreen.
	const FTransform Car = CarNow();
	if (const double Back = Above | Car.GetUnitAxis(EAxis::Y); Back > 0.0)
	{
		Above += (Car.GetUnitAxis(EAxis::Z) - Car.GetUnitAxis(EAxis::Y)) * Back;
	}
	Lamp->SetWorldLocation(FirePlace + Above);
}

void FGlpCrash::Tick(float DeltaSeconds, const FGlpShot& Eye, bool bInside, const FGlpCrashLight& Light)
{
	CSV_SCOPED_TIMING_STAT(GlpCrash, Tick);
	// 0 the drive, 1 the wreck, 2 the replay before the blow, 3 after it: what a profile is read by.
	CSV_CUSTOM_STAT(GlpCrash, Stage, bWrecked ? 1 : !bReplays ? 0 : Shown < Struck ? 2 : 3, ECsvCustomStatOp::Set);
	CSV_CUSTOM_STAT(GlpCrash, Clouds, Clouds.Num(), ECsvCustomStatOp::Set);
	bSeat = bInside;
	Photograph(DeltaSeconds);
	const float Slowed = Pace(), Passes = DeltaSeconds * Slowed;
	Metal.Tick(Passes, bInside);
	PushWheels(Metal, View, Roller.Index);
	MoveWheel(Passes);
	Theirs.Tick(Passes, false);
	if (Hit.bBends)
	{
		PushWheels(Theirs, Hit.Car, INDEX_NONE);
	}
	PressPlants();
	FTransform Pose;
	if (FVector Going; StruckPose(Pose, Going))
	{
		// Its crash file is fetched at the blow: what comes off it may come a moment later.
		ThrowParts(Theirs, Pose, Going, Going);
		ThrowPanes(Theirs, Pose, Going);
	}
	PlaceStopper();
	Shine(Passes, Light);
	Smoulder(Passes, Light);
	MoveTraces(Passes);
	MoveParts(Passes);
	MoveBits(Passes);
	MoveSparks(Passes, Eye, Light);
	MoveClouds(Passes, Eye, bInside, Light);
	Listen(Passes, Slowed > 0.f ? Slowed : 1.f);
}

float FGlpCrash::Pace() const
{
	// The replay's slow second is slow for everything that flies.
	const bool bSlow = bReplays && Shown > Struck && Shown < Struck + SlowSeconds;
	return bReplays && Held == 0 ? 0.f : bSlow ? static_cast<float>(SlowRate) : 1.f;
}

/** The frame for the ear, out of what the picture has of it: nothing here moves anything. */
void FGlpCrash::Listen(float Passes, float Pace)
{
	const FTransform Car = CarNow();
	const FBox3f Body = Metal.Body().IsValid ? Metal.Body() : FBox3f(FVector3f(-85.f, -200.f, -40.f), FVector3f(85.f, 200.f, 90.f));
	const double Ground = View ? View->GroundZ() : -60.0;
	Sound.Pace = Pace;
	Sound.Seen = 1.f - Dark;
	Sound.Burns = FireAge;
	Sound.Fire = Fire;
	Sound.FireAt = HeardPlace(FirePlace + FVector::UpVector * 40.0);
	Sound.SteamAt = HeardPlace(Car.TransformPosition(FVector(0.0, Body.Min.Y + 30.0, 0.0)));
	Sound.Velocity = HeardPlace(CarVelocity);
	Sound.Speed = static_cast<float>(CarVelocity.Size2D()) * 0.01f;
	const int32 Stands = (Now.Contact[0] != 0) + (Now.Contact[1] != 0) + (Now.Contact[2] != 0) + (Now.Contact[3] != 0);
	SoilHeard = Stands > 0 ? static_cast<float>(Now.Soil) / Stands : SoilHeard;
	Sound.Soil = SoilHeard;
	Sound.Drag = 0.f;
	SinceSlam += Passes;
	const bool bAfter = Struck >= 0.0 && (bWrecked || (bReplays && Shown > Struck));
	if (const double Upright = Car.GetUnitAxis(EAxis::Z).Z; Upright < 0.62 && Session)
	{
		// On its side, on its roof or on the way there: the corners of its flanks and of its roof, as the tumbling wreck has them (Tumble), against the ground.
		const double Belt = Body.Min.Z + 0.35 * (Body.Max.Z - Body.Min.Z), Middle = 0.5 * (Body.Min.Y + Body.Max.Y), Long = 0.5 * (Body.Max.Y - Body.Min.Y);
		double Lowest = 1e3;
		FVector Where = Car.GetLocation();
		for (int32 i = 0; i < 8; i++)
		{
			const bool bRoof = i >= 4, bBack = (i & 2) != 0;
			const FVector Point = Car.TransformPosition(FVector((i & 1 ? 1.0 : -1.0) * (bRoof ? 0.66 : 0.93) * Body.Max.X, Middle + Long * (bRoof ? (bBack ? 0.68 : -0.12) : (bBack ? 0.96 : -0.96)), bRoof ? Body.Max.Z : Belt));
			if (const double Over = Point.Z - Floor(Point); Over < Lowest)
			{
				Lowest = Over;
				Where = Point;
			}
		}
		const double Comes = Passes > 1e-4f ? (Clears - Lowest) / Passes : 0.0;      // cm/s
		if (Clears < 900.0 && Clears > 9.0 && Lowest <= 9.0 && Comes > 110.0 && SinceSlam > 0.11f)
		{
			SinceSlam = 0.f;
			Sound.Add(FGlpCrashHeard::Slam, HeardPlace(Where), static_cast<float>(FMath::Min(Comes / 480.0, 1.0)));
		}
		Clears = Lowest;
		Sound.Drag = 1.f - static_cast<float>(FMath::SmoothStep(5.0, 18.0, Lowest));
		Sound.DragAt = HeardPlace(Where);
	}
	else
	{
		Clears = 1e3;
		if (bAfter && (Stands > 0 || Wreck.Way == FWreck::Slides))
		{
			// On its wheels: what hangs down under the torn nose, or the brake disc that stands in for a wheel; where the sparks come from (Smoulder).
			Sound.Drag = Lost != INDEX_NONE ? 0.8f : 0.45f;
			const FVector Corner = Lost != INDEX_NONE && View ? View->WheelHome(Lost) : FVector(0.0, Body.Min.Y + 50.0, 0.0);
			Sound.DragAt = HeardPlace(Car.TransformPosition(FVector(Corner.X, Corner.Y, Ground)));
		}
	}
}

void FGlpCrash::TakeSound(FGlpCrashHeard& Out)
{
	Out = Sound;
	Sound.bCut = false;
	Sound.Count = 0;
	Sound.Graze = 0.f;
}

// ---- the replay's camera ------------------------------------------------------------------------------------

/**
 * Somebody stood by the road with a camera: some eight metres from where it happens, ahead of the car and to one side, with nothing in between. Where bushes stand in the way they had
 * climbed on something. What is seen from there lies between two moments of the recording; bEnd: it is the later one that counts (the second camera, where a wreck that slid on comes to rest).
 */
FVector FGlpCrash::ChooseStand(double First, double Final, bool bEnd) const
{
	FRecord Then, Earlier, Rest;
	At(First, Then);
	const FVector There = GlpSpace::SimToUnreal(Then.Position);
	FVector Way = GlpSpace::SimToUnreal(At(First - 0.1, Earlier) ? Earlier.Velocity : Then.Velocity, 1.0);
	Way.Z = 0.0;
	Way = Way.GetSafeNormal(UE_SMALL_NUMBER, FVector::ForwardVector);
	// Where the wreck is then, and the way its struck end points there: that is what one wants to see.
	At(Final, Rest);
	const FVector Last = GlpSpace::SimToUnreal(Rest.Position), Centre = bEnd ? Last : There;
	const FVector3f Hurt = Blows.IsEmpty() ? FVector3f(0.f, 1.f, 0.f) : Blows.Last().Push;
	FVector Face = PoseOf(Rest.Position, Rest.Turn).TransformVectorNoScale(FVector(-Hurt));
	Face.Z = 0.0;
	Face = Face.GetSafeNormal(UE_SMALL_NUMBER, Way);
	TArray<glp_prop> Props;
	Props.SetNum(FMath::Max(Library->Props(Session, nullptr, 0), 1));
	const int32 Count = FMath::Min(Library->Props(Session, Props.GetData(), Props.Num()), Props.Num());
	const FVector Middle = Last + FVector(0.0, 0.0, 20.0), Nose = Middle + Face * 150.0, Tail = Middle - Face * 160.0;
	// A truck or a bus is as good as a house, and it moves: where it is while this camera looks, and the car then.
	struct FWall { FTransform At; FVector Seen; };
	TArray<FWall> Walls;
	for (double Share = 0.0; Hit.bHeavy && Share < 1.01; Share += 0.2)
	{
		FRecord Moment;
		if (At(FMath::Lerp(First - 0.25, Final, Share), Moment); Moment.Bodies[Drones].IsValidIndex(Hit.Drone))
		{
			const glp_body& Its = Moment.Bodies[Drones][Hit.Drone];
			const FTransform Car = PoseOf(Moment.Position, Moment.Turn);
			Walls.Add({ PoseOf(SimVector(Its.position), SimQuat(Its.orientation)), Car.TransformPosition(FVector(-Hurt.X * 60.0, -Hurt.Y * 110.0, 10.0)) });
		}
	}
	const FBox Truck(FVector(-Hit.Half.X, -Hit.Half.Z, -1.5) * 100.0, FVector(Hit.Half.X, Hit.Half.Z, 3.0) * 100.0);
	TArray<FGlpFence> Fences;
	if (AskFences)
	{
		AskFences(Centre, 2200.0, Fences);
	}
	// Low limbs and a second stem of the very tree that was run into: it stays in the picture, and seen from the wrong side they lie across the whole car.
	FLimbs Limbs;
	for (const FPlant& Plant : Plants)
	{
		if (const UInstancedStaticMeshComponent* Rows = Plant.Top > TreeTall && Met(Plant) ? Plant.Rows.Get() : nullptr; Limbs.Read(Rows))
		{
			Limbs.Tree = Plant.Rest * Rows->GetComponentTransform();
		}
	}
	double Best = -1e9, Obscured = 0.0;
	FVector Chosen = There;
	for (int32 Step = 0; Step < 24; Step++)
	{
		const double Angle = Step * 15.0;      // from the way the car came
		for (const double Far : { 620.0, 780.0, 1050.0 })
		{
			FVector Place = Centre + Way.RotateAngleAxis(Angle, FVector::UpVector) * Far;
			const double Ground = Floor(Place);
			const FVector From = (Place - Last).GetSafeNormal2D();
			double Score = -FMath::Abs(FMath::Abs(FRotator::NormalizeAxis(Angle)) - (bEnd ? 48.0 : 62.0)) * 0.012 - (Far > 900.0 ? 0.3 : Far < 700.0 ? 0.2 : 0.0) + 1.6 * FMath::Min(From | Face, 0.8);
			Score -= FMath::Max(420.0 - FMath::PointDistToSegment(FVector(Place.X, Place.Y, 0.0), FVector(There.X, There.Y, 0.0), FVector(Last.X, Last.Y, 0.0)), 0.0) * 0.02;      // not run over by it
			for (int32 i = 0; i < Count; i++)
			{
				const FVector Prop = GlpSpace::SimToUnreal(Props[i].position);
				const double Round = Props[i].kind == GLP_PROP_TREE ? 90.0 : 50.0 * FMath::Max(Props[i].size[0], Props[i].size[2]) + 60.0;
				const FVector Flat(Prop.X, Prop.Y, 0.0), Eye(Place.X, Place.Y, 0.0);
				const bool bStruck = FVector::DistSquared2D(Prop, There) < FMath::Square(Round + 300.0);
				// A tree that nothing has run into is taken out of the picture (ClearView).
				const bool bGoes = Props[i].kind == GLP_PROP_TREE && !(Stopper.bKnown && !Stopper.bMoves && FVector::DistSquared2D(Prop, Stopper.Foot) < FMath::Square(60.0));
				if (FVector::Dist2D(Prop, Place) < Round + 100.0)
				{
					Score -= 50.0;
				}
				else if (FMath::PointDistToSegment(Flat, Eye, FVector(Last.X, Last.Y, 0.0)) < Round || (!bStruck && FMath::PointDistToSegment(Flat, Eye, FVector(There.X, There.Y, 0.0)) < Round))
				{
					// Something stands before the car. What it struck may do so for the moment of the blow, not after it.
					Score -= bGoes ? 0.4 : 20.0;
				}
			}
			for (const FWall& Wall : Walls)
			{
				const FVector Eye = Wall.At.InverseTransformPosition(FVector(Place.X, Place.Y, Wall.Seen.Z)), To = Wall.At.InverseTransformPosition(Wall.Seen);
				if (Truck.ExpandBy(140.0).IsInside(Eye))
				{
					Score -= 30.0;
				}
				else if (FMath::LineBoxIntersection(Truck.ExpandBy(FVector(-15.0, -45.0, 0.0)), Eye, To, To - Eye))
				{
					Score -= 6.0;
				}
			}
			for (const double High : { 118.0, 185.0, 270.0 })
			{
				Place.Z = Ground + High;
				const double All = Score - (High - 118.0) * 0.004 - FMath::Abs(Place.Z - There.Z - 100.0) * 0.003 - 1.1 * Hidden(Place, Nose, Fences) - 0.8 * Hidden(Place, Middle, Fences) - 0.6 * Hidden(Place, Tail, Fences);
				if (All <= Best)
				{
					continue;
				}
				const double Behind = Limbs.Lost(Place, Nose) + Limbs.Lost(Place, Middle) + Limbs.Lost(Place, Tail);
				if (All - 6.0 * Behind > Best)
				{
					Best = All - 6.0 * Behind;
					Obscured = Behind;
					Chosen = Place;
				}
			}
		}
	}
	if (!Limbs.Cells.IsEmpty())
	{
		UE_LOG(LogGlpCrash, Log, TEXT("the tree has low limbs: %.2f of the three looks at the car are lost in them from there"), Obscured);
	}
	return Chosen;
}

FGlpShot FGlpCrash::Shot(const FGlpCameraRig& Rig, const glp_state& State)
{
	const FVector Middle = GlpSpace::SimToUnreal(Now.Position);
	if (Shown < Struck - 1.15 || Struck < 0.0)
	{
		return Rig.Replay(Now.Position, Now.Turn.RotateVector(FVector::ZAxisVector));
	}
	if (!Stand)
	{
		SeesFrom = Struck;
		SeesTo = Struck + (bSlides ? 0.5 : WreckSeconds);
		bCleared = false;
		Stand = ChooseStand(SeesFrom, SeesTo, false);
	}
	else if (bSlides && !bSecond && Shown > Struck + SlowSeconds)
	{
		// It has gone out of that camera's sight: a cut to one where it ends.
		bSecond = true;
		bWatched = false;
		SeesFrom = Struck + SlowSeconds + 0.8;
		SeesTo = Struck + After;
		bCleared = false;
		Stand = ChooseStand(SeesFrom, SeesTo, true);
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
	Made.HorizontalFov = FMath::Clamp(FMath::RadiansToDegrees(2.f * FMath::Atan(static_cast<float>(430.0 / FMath::Max(Far, 100.0)))), 24.f, 74.f);
	return Made;
}
