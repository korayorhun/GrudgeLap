#include "GlpRoadside.h"

#include "Algo/Count.h"
#include "Components/InstancedStaticMeshComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Containers/Ticker.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/Actor.h"
#include "GlpCrash.h"
#include "GlpLibrary.h"
#include "GlpSpace.h"
#include "HAL/FileManager.h"
#include "Materials/MaterialInterface.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "ProfilingDebugging/CsvProfiler.h"
#include "UnrealClient.h"

DEFINE_LOG_CATEGORY_STATIC(LogGlpRoadside, Log, All);
CSV_DEFINE_CATEGORY(GlpRoadside, true);

namespace GlpRoadsideTune
{
	constexpr int32 Tree = GLP_ROADSIDE_TREE;
	constexpr double Step = 1.0 / 240.0;              // s
	constexpr double LongestFrame = 0.5;              // s: a longer one is slow motion, not hundreds of steps
	constexpr double Gravity = 981.0;                 // cm/s2
	constexpr double Sunk = 1.0;                      // cm: what lies on grass and gravel lies in it
	constexpr double Shared = 60.0;                   // cm: two ends nearer than that are one post, as the simulation has it
	constexpr double BayLong = 300.0;                 // cm of a fence's mesh from post to post (Scripts/world/rural_fences.py)
	constexpr double RunUp = 1200.0, Nose = 230.0;    // cm of a test's way to the thing, and from the car's middle to its front
	constexpr float Stands = 1.2f;                    // s before it is let go: the renderer needs a moment to take in another place, and the run-up is over in half a second
	/** The places of a buck fence's rails at their middle, across the fence and up, cm (rural_fences.py, buck_panel), and the variant that lacks each; below zero: every one does. */
	struct FRail { double Across, Up; int32 Without; };
	constexpr FRail Rails[] = { { 0.1, 121.3, 0 }, { -48.0, 35.0, 0 }, { -34.0, 59.0, 0 }, { -18.5, 84.5, 0 }, { 40.0, 48.0, -1 } };
	/** Wood that has been dry inside for forty years, and a sawhorse's paint: linear. */
	const FLinearColor Fresh(0.52f, 0.36f, 0.20f), Paint(0.62f, 0.60f, 0.55f);

	bool Happened(const glp_state& State, int32 Event) { return (State.events & (1u << Event)) != 0; }
	/** A place of the level as the simulation and the ear have it, m. */
	FVector3f Told(const FVector& V) { return FVector3f(FVector(V.X, V.Z, -V.Y) * 0.01); }
	/** How much of a blow something feels that stands so far from the touch, cm over the ground: its own post all of it, the next one an eighth. */
	double Felt(double Off) { return 0.12 + 0.88 * FMath::Exp(-FMath::Square(Off / 95.0)); }
	bool Fence(int32 Kind) { return Kind == GLP_ROADSIDE_WIRE_FENCE || Kind == GLP_ROADSIDE_RAIL_FENCE; }
}

FGlpRoadside::FGlpRoadside(AActor* InOwner, const FGlpLibrary* InLibrary)
	: Owner(InOwner), Library(InLibrary)
{
	ReadTests();
}

FGlpRoadside::~FGlpRoadside()
{
	End();
	for (FSlot& Slot : Pool)
	{
		if (UStaticMeshComponent* Mesh = Slot.Mesh.Get(); Mesh && !Mesh->IsBeingDestroyed())
		{
			Mesh->DestroyComponent();
		}
	}
}

void FGlpRoadside::ReadTests()
{
	const TCHAR* Line = FCommandLine::Get();
	if (FString Text; FParse::Value(Line, TEXT("GlpRoadsidePlan="), Text, false))
	{
		static const TPair<const TCHAR*, int32> Names[] = { { TEXT("marker"), GLP_ROADSIDE_MARKER }, { TEXT("box"), GLP_ROADSIDE_MAILBOX }, { TEXT("wire"), GLP_ROADSIDE_WIRE_FENCE }, { TEXT("rail"), GLP_ROADSIDE_RAIL_FENCE },
			{ TEXT("gate"), GLP_ROADSIDE_GATE }, { TEXT("pole"), GLP_ROADSIDE_POLE }, { TEXT("tree"), GlpRoadsideTune::Tree }, { TEXT("sawhorse"), Sawhorse }, { TEXT("sign"), RoadSign }, { TEXT("look"), Aftermath } };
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
			if (Said.Num() < 2)
			{
				continue;
			}
			Test.At = FCString::Atof(*Said[0]);
			FString Kind = Said[1], Fast;
			if (Said[1].Split(TEXT("@"), &Kind, &Fast))
			{
				Test.Speed = FCString::Atof(*Fast) / GlpSpace::KmhPerMps;
			}
			Test.Askew = Said.IsValidIndex(2) ? FCString::Atof(*Said[2]) : 0.f;
			for (const TPair<const TCHAR*, int32>& Name : Names)
			{
				Test.Kind = Kind == Name.Key ? Name.Value : Test.Kind;
			}
			Tests.Add(Test);
		}
	}
	if (FString Text; FParse::Value(Line, TEXT("GlpRoadsideShots="), Text, false))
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

// ---- what the level has -------------------------------------------------------------------------------------

/** Looks through the level's actors for what stands beside the road, in their order, and for what its pieces are made of. Once: none of it moves. */
void FGlpRoadside::Gather()
{
	using namespace GlpRoadsideTune;
	bGathered = true;
	UWorld* World = Owner.IsValid() ? Owner->GetWorld() : nullptr;
	if (!World)
	{
		return;
	}
	static const TPair<const TCHAR*, int32> Kinds[] = { { TEXT("Marker"), GLP_ROADSIDE_MARKER }, { TEXT("Mailbox"), GLP_ROADSIDE_MAILBOX }, { TEXT("WireFence"), GLP_ROADSIDE_WIRE_FENCE }, { TEXT("RailFence"), GLP_ROADSIDE_RAIL_FENCE },
		{ TEXT("Gate"), GLP_ROADSIDE_GATE }, { TEXT("Pole"), GLP_ROADSIDE_POLE }, { TEXT("Tree"), Tree } };
	TArray<FThing> Trees;
	TMap<FString, UInstancedStaticMeshComponent*> Strands;     // the lines of the fences' wires, by the name of the bay's mesh
	for (TActorIterator<AActor> It(World); It; ++It)
	{
		FString Kind, Part;
		FTransform Stood = FTransform::Identity;
		double Mass = 0.0;
		for (const FName& Tag : It->Tags)
		{
			FString Text = Tag.ToString();
			if (Text.RemoveFromStart(TEXT("GLP.Roadside.")))
			{
				Kind = Text;
			}
			else if (Text.RemoveFromStart(TEXT("GLP.PartStood=")))
			{
				if (const TArray<double> N = GlpSpace::Numbers(Text); N.Num() == 7)
				{
					Stood = FTransform(FQuat(N[3], N[4], N[5], N[6]).GetNormalized(), FVector(N[0], N[1], N[2]));
				}
			}
			else if (Text.RemoveFromStart(TEXT("GLP.PartMass=")))
			{
				Mass = FCString::Atod(*Text);
			}
			else if (Text.RemoveFromStart(TEXT("GLP.Part.")))
			{
				Part = Text;
			}
			else if (Text.RemoveFromStart(TEXT("GLP.FenceLines.")))
			{
				Strands.Add(Text, It->FindComponentByClass<UInstancedStaticMeshComponent>());
			}
		}
		if (!Part.IsEmpty())
		{
			if (const UStaticMeshComponent* Like = It->FindComponentByClass<UStaticMeshComponent>(); Like && Like->GetStaticMesh())
			{
				FPart& Made = Parts.AddDefaulted_GetRef();
				Made.Name = Part;
				Made.Mesh.Reset(Like->GetStaticMesh());
				Made.Fit = Like->GetComponentScale();
				Made.Stood = Stood;
				const FBox Box = Like->GetStaticMesh()->GetBoundingBox();
				Made.Box = FBox(Box.Min * Made.Fit, Box.Max * Made.Fit);
				// Without a word about it: dry wood, 450 kg to the cubic metre, in half of its box.
				Made.Mass = Mass > 0.0 ? Mass : FMath::Max(Made.Box.GetVolume() * 0.00045 * 0.5, 0.005);
				Made.bOneWay = Part.StartsWith(TEXT("box_loose_")) || Part.StartsWith(TEXT("gate_loose_")) || Part.StartsWith(TEXT("wire_loose_")) || Part == TEXT("sawhorse_leg");
				for (int32 Slot = 0; Slot < Like->GetNumMaterials(); Slot++)
				{
					Made.Materials.Emplace(Like->GetMaterial(Slot));
				}
				int32 Last = Part.Len();
				while (Last > 0 && FChar::IsDigit(Part[Last - 1]))
				{
					Last--;
				}
				Groups.FindOrAdd(Part.Left(Last)).Add(Parts.Num() - 1);
			}
			continue;
		}
		if (Kind == TEXT("Sawhorse"))
		{
			HorseActors.Add(*It);
			continue;
		}
		const bool bEnd = Kind.RemoveFromEnd(TEXT("End"));
		int32 What = INDEX_NONE;
		for (const TPair<const TCHAR*, int32>& Known : Kinds)
		{
			What = Kind == Known.Key ? Known.Value : What;
		}
		if (What == INDEX_NONE)
		{
			continue;
		}
		TArray<FThing>& Into = bEnd ? Ends : What == Tree ? Trees : Things;
		It->ForEachComponent<UStaticMeshComponent>(false, [&](UStaticMeshComponent* Mesh)
		{
			if (!Mesh->GetStaticMesh())
			{
				return;
			}
			const UInstancedStaticMeshComponent* Many = Cast<UInstancedStaticMeshComponent>(Mesh);
			const FString Name = Mesh->GetStaticMesh()->GetName();
			FRows& Row = Rows.AddDefaulted_GetRef();
			Row.Mesh = Mesh;
			Row.bRows = Many != nullptr;
			Row.Look = !Name.IsEmpty() && FChar::IsDigit(Name[Name.Len() - 1]) ? Name[Name.Len() - 1] - TEXT('0') : 0;
			Row.bWhite = Name.Contains(TEXT("White"));
			Row.bSign = Name.Contains(TEXT("Way_"));
			// The second and the fourth of the wire fences stand on steel posts (rural_fences.py, WIRES).
			Row.bSteel = What == GLP_ROADSIDE_WIRE_FENCE ? Row.Look == 2 || Row.Look == 4 : Name.Contains(TEXT("steel"));
			Row.Box = Mesh->GetStaticMesh()->GetBoundingBox();
			for (int32 i = 0; i < (Many ? Many->GetInstanceCount() : 1); i++)
			{
				FTransform At = Mesh->GetComponentTransform();
				if (Many)
				{
					Many->GetInstanceTransform(i, At, true);
				}
				FThing& Thing = Into.AddDefaulted_GetRef();
				Thing.Kind = What;
				Thing.Rows = Rows.Num() - 1;
				Thing.Index = i;
				Thing.Foot = Thing.Far = At.GetLocation();
				if (Fence(What))
				{
					Thing.Far = At.TransformPosition(FVector(BayLong, 0.0, 0.0));
				}
				else if (What == GLP_ROADSIDE_GATE)
				{
					// The box holds the earth round both posts, as wide at one end as at the other: up to its edge the latch post was sought a foot beyond where it stands.
					const double Long = Row.Box.Max.X + Row.Box.Min.X;
					Thing.Far = At.TransformPosition(FVector(Long > 100.0 ? Long : Row.Box.Max.X, 0.0, 0.0));
				}
				else if (What == GLP_ROADSIDE_MAILBOX && Row.Look == 2)
				{
					// The one with two boxes on a plank between two posts.
					Thing.Foot = At.TransformPosition(FVector(-60.0, 0.0, 0.0));
					Thing.Far = At.TransformPosition(FVector(60.0, 0.0, 0.0));
				}
			}
		});
	}
	for (FRows& Row : Rows)
	{
		const UStaticMeshComponent* Bays = Row.Mesh.Get();
		Row.Lines = Row.bRows && Bays && Bays->GetStaticMesh() ? Strands.FindRef(Bays->GetStaticMesh()->GetName()) : nullptr;
	}
	// Last in the list, so that a simulation that knows no trees can be told the rest.
	Things.Append(Trees);
}

/** Which bays share a post, and which end piece a line of them ends with. */
void FGlpRoadside::Join()
{
	using namespace GlpRoadsideTune;
	auto Cell = [](const FVector& At) { return FIntPoint(FMath::FloorToInt32(At.X * 0.01), FMath::FloorToInt32(At.Y * 0.01)); };
	TMultiMap<FIntPoint, int32> Feet, Fars;
	for (int32 i = 0; i < Things.Num(); i++)
	{
		if (Fence(Things[i].Kind))
		{
			Feet.Add(Cell(Things[i].Foot), i);
			Fars.Add(Cell(Things[i].Far), i);
		}
	}
	auto Nearest = [&](const TMultiMap<FIntPoint, int32>& Map, const FVector& At, bool bFar, int32 Not)
	{
		int32 Best = INDEX_NONE;
		double Least = Shared;
		const FIntPoint Middle = Cell(At);
		for (int32 k = 0; k < 9; k++)
		{
			for (auto Found = Map.CreateConstKeyIterator(Middle + FIntPoint(k % 3 - 1, k / 3 - 1)); Found; ++Found)
			{
				const FThing& Other = Things[Found.Value()];
				const double Off = FVector::Dist2D(At, bFar ? Other.Far : Other.Foot);
				if (Found.Value() != Not && Off < Least)
				{
					Least = Off;
					Best = Found.Value();
				}
			}
		}
		return Best;
	};
	for (int32 i = 0; i < Things.Num(); i++)
	{
		if (Fence(Things[i].Kind))
		{
			Things[i].Before = Nearest(Fars, Things[i].Foot, true, i);
			Things[i].After = Nearest(Feet, Things[i].Far, false, i);
		}
	}
	for (int32 e = 0; e < Ends.Num(); e++)
	{
		if (const int32 Bay = Nearest(Feet, Ends[e].Foot, false, INDEX_NONE); Bay != INDEX_NONE)
		{
			Things[Bay].Ends[0] = e;
		}
		if (const int32 Bay = Nearest(Fars, Ends[e].Foot, true, INDEX_NONE); Bay != INDEX_NONE)
		{
			Things[Bay].Ends[1] = e;
		}
	}
}

/** The level's sawhorses by the simulation's props, which are the same for every session. */
void FGlpRoadside::FindHorses()
{
	TArray<glp_prop> Props;
	Props.SetNum(FMath::Max(Library->Props(Session, nullptr, 0), 1));
	const int32 Count = FMath::Min(Library->Props(Session, Props.GetData(), Props.Num()), Props.Num());
	for (int32 i = 0; i < Count; i++)
	{
		if (Props[i].kind != GLP_PROP_BARRIER)
		{
			continue;
		}
		const FVector Where = GlpSpace::SimToUnreal(Props[i].position);
		double Least = 250.0;
		for (const TWeakObjectPtr<AActor>& Horse : HorseActors)
		{
			if (const AActor* Actor = Horse.Get(); Actor && FVector::Dist2D(Actor->GetActorLocation(), Where) < Least)
			{
				Least = FVector::Dist2D(Actor->GetActorLocation(), Where);
				Horses.Add(i, Horse);
			}
		}
	}
}

void FGlpRoadside::Begin(glp_session InSession)
{
	using namespace GlpRoadsideTune;
	Session = InSession;
	const bool bFirst = !bGathered;
	const double From = FPlatformTime::Seconds();
	if (bFirst)
	{
		Gather();
		Join();
	}
	StandAll();
	if (!Session)
	{
		return;
	}
	if (Horses.IsEmpty() && !HorseActors.IsEmpty())
	{
		FindHorses();
	}
	if (Things.IsEmpty())
	{
		if (bFirst)
		{
			UE_LOG(LogGlpRoadside, Log, TEXT("nothing beside the road gives way: the level has no tags for it (Scripts/world/built.py)"));
		}
		return;
	}
	TArray<glp_roadside_thing> List;
	List.Reserve(Things.Num());
	for (const FThing& Thing : Things)
	{
		glp_roadside_thing& One = List.AddZeroed_GetRef();
		// A letter box is one post to the simulation; the one on two is as wide as a short bay, and holds as much.
		One.kind = Thing.Kind == GLP_ROADSIDE_MAILBOX && Thing.Far != Thing.Foot ? static_cast<int32>(GLP_ROADSIDE_WIRE_FENCE) : Thing.Kind;
		// The prop of a buck fence's last buck reaches 0.7 m beyond it at a bumper's height, and goes with its bay: it holds a car as the bay does.
		const bool bPropped = Thing.Kind == GLP_ROADSIDE_RAIL_FENCE && Thing.Ends[1] != INDEX_NONE;
		const FVector3f Foot = Told(Thing.Foot), Far = Told(Thing.Far + (bPropped ? (Thing.Far - Thing.Foot).GetSafeNormal() * 70.0 : FVector::ZeroVector));
		for (int32 k = 0; k < 3; k++)
		{
			One.start[k] = Foot[k];
			One.end[k] = Far[k];
		}
	}
	int32 Handed = List.Num();
	if (Library->SetRoadside(Session, List.GetData(), Handed) != 0)
	{
		const FString Why = Library->LastError();
		Handed = List.IndexOfByPredicate([](const glp_roadside_thing& One) { return One.kind == Tree; });
		Handed = Handed == INDEX_NONE || Library->SetRoadside(Session, List.GetData(), Handed) != 0 ? 0 : Handed;
		if (bFirst)
		{
			UE_LOG(LogGlpRoadside, Warning, TEXT("the simulation has taken %d of %d things beside the road: %s"), Handed, List.Num(), *Why);
		}
	}
	if (!bFirst)
	{
		return;
	}
	int32 Counts[Tree + 1] = {};
	double Sum = 0.0, Most = 0.0;
	for (const FThing& Thing : Things)
	{
		Counts[FMath::Clamp(Thing.Kind, 0, static_cast<int32>(Tree))]++;
		const double Lift = LiftAt(Thing.Foot);
		Sum += Lift;
		Most = FMath::Max(Most, FMath::Abs(Lift));
	}
	// Ready before the first blow asks for them: made in the frame of a blow they would be felt in it.
	const TPair<const TCHAR*, int32> Ready[] = { { TEXT("splinter_"), 12 }, { TEXT("rail_"), 3 }, { TEXT("rail_half_"), 3 }, { TEXT("buck_"), 2 }, { TEXT("wire_loose_"), 4 }, { TEXT("wire_post_"), 2 }, { TEXT("wire_stub_"), 2 } };
	for (int32 Part = 0; Part < Parts.Num(); Part++)
	{
		int32 Count = 1;
		for (const TPair<const TCHAR*, int32>& Known : Ready)
		{
			const TArray<int32>* Kin = Groups.Find(Known.Key);
			Count = Kin && Kin->Contains(Part) ? Known.Value : Count;
		}
		for (int32 i = 0; i < Count && Pool.Num() < MostPieces; i++)
		{
			FSlot& Slot = Pool.AddDefaulted_GetRef();
			Slot.Part = Part;
			Slot.Mesh.Reset(Make(Part));
		}
	}
	UE_LOG(LogGlpRoadside, Log, TEXT("%d things beside the road (%d marker posts, %d letter boxes, %d wire and %d rail bays, %d gates, %d poles, %d trees), %d fence ends, %d sawhorses, %d kinds of pieces; their feet %.1f cm over the simulation's ground, at most %.1f; %.0f ms"),
		Handed, Counts[GLP_ROADSIDE_MARKER], Counts[GLP_ROADSIDE_MAILBOX], Counts[GLP_ROADSIDE_WIRE_FENCE], Counts[GLP_ROADSIDE_RAIL_FENCE], Counts[GLP_ROADSIDE_GATE], Counts[GLP_ROADSIDE_POLE], Counts[Tree], Ends.Num(), Horses.Num(), Parts.Num(),
		Sum / Things.Num(), Most, (FPlatformTime::Seconds() - From) * 1000.0);
}

void FGlpRoadside::End()
{
	StandAll();
	Session = 0;
}

/** Everything as the level has it, and nothing in the air. */
void FGlpRoadside::StandAll()
{
	for (const FBroken& One : Broken)
	{
		if (Things.IsValidIndex(One.Thing))
		{
			Show(Things[One.Thing], INDEX_NONE);
		}
		else
		{
			ShowHorse(One.Horse, true);
		}
	}
	for (FThing& End : Ends)
	{
		Show(End, INDEX_NONE);
	}
	for (FPiece& Piece : Pieces)
	{
		LeaveSlot(Piece);
	}
	Broken.Reset();
	Due.Reset();
	Pieces.Reset();
	Kept.Reset();
	KeptEnds.Reset();
	Sounds.Reset();
	bMoving = bReplays = bCarKnown = false;
	Again = 0;
	Owed = 0.0;
	JoltSpeed = 0.f;
}

/** Where a thing stands, or stood before it broke. */
FTransform FGlpRoadside::Whole(const FThing& Thing) const
{
	const UStaticMeshComponent* Mesh = Rows[Thing.Rows].Mesh.Get();
	if (!Mesh)
	{
		return FTransform(Thing.Foot);
	}
	if (!Rows[Thing.Rows].bRows)
	{
		return Mesh->GetComponentTransform();
	}
	FTransform At = Thing.Rest;
	if (Thing.By == INDEX_NONE)
	{
		CastChecked<UInstancedStaticMeshComponent>(Mesh)->GetInstanceTransform(Thing.Index, At, false);
	}
	return At * Mesh->GetComponentTransform();
}

/** By: what broke it; none: it stands. An instance goes by having no size, in its place, so that the engine need not sort the rows anew. */
void FGlpRoadside::Show(FThing& Thing, int32 By)
{
	const bool bShow = By == INDEX_NONE, bShown = Thing.By == INDEX_NONE;
	UStaticMeshComponent* Mesh = Rows[Thing.Rows].Mesh.Get();
	if (Mesh && bShow != bShown)
	{
		if (UInstancedStaticMeshComponent* Many = Rows[Thing.Rows].bRows ? Cast<UInstancedStaticMeshComponent>(Mesh) : nullptr)
		{
			if (!bShow)
			{
				Many->GetInstanceTransform(Thing.Index, Thing.Rest, false);
			}
			FTransform At = Thing.Rest;
			if (!bShow)
			{
				At.SetScale3D(FVector::ZeroVector);
			}
			Many->UpdateInstanceTransform(Thing.Index, At, false, false, true);
			if (UInstancedStaticMeshComponent* Lines = Rows[Thing.Rows].Lines.Get())
			{
				// Their material widens a line along its normals, which a line of no size has not: they wait three hundred metres below, where none is drawn.
				const int32 Each = Lines->GetInstanceCount() / FMath::Max(Many->GetInstanceCount(), 1);
				for (int32 i = Thing.Index * Each; i < (Thing.Index + 1) * Each; i++)
				{
					FTransform Line;
					Lines->GetInstanceTransform(i, Line, false);
					Line.AddToTranslation(FVector(0.0, 0.0, bShow ? 30000.0 : -30000.0));
					Lines->UpdateInstanceTransform(i, Line, false, false, true);
				}
			}
		}
		else
		{
			Mesh->SetVisibility(bShow);
		}
	}
	Thing.By = By;
}

void FGlpRoadside::ShowHorse(int32 Prop, bool bShow)
{
	if (const TWeakObjectPtr<AActor>* Horse = Horses.Find(Prop); Horse && Horse->IsValid())
	{
		(*Horse)->SetActorHiddenInGame(!bShow);
	}
}

bool FGlpRoadside::Holds(const FVector& Here, bool bTree, FVector& Foot) const
{
	const FVector At = GlpSpace::SimToUnreal(Here);
	double Least = 800.0;
	for (const FThing& Thing : Things)
	{
		if (Thing.Kind != (bTree ? GlpRoadsideTune::Tree : static_cast<int32>(GLP_ROADSIDE_POLE)))
		{
			continue;
		}
		if (const double Off = FVector::Dist2D(At, Thing.Foot); Off < Least)
		{
			Least = Off;
			Foot = FVector(GlpRoadsideTune::Told(Thing.Foot));
		}
	}
	return Least < 800.0;
}

void FGlpRoadside::Fences(const FVector& Centre, double Radius, TArray<FGlpFence>& Out) const
{
	for (const FThing& Thing : Things)
	{
		if (const bool bRails = Thing.Kind == GLP_ROADSIDE_RAIL_FENCE; Thing.By == INDEX_NONE && (bRails || Thing.Kind == GLP_ROADSIDE_WIRE_FENCE || Thing.Kind == GLP_ROADSIDE_GATE)
			&& FVector::Dist2D(Thing.Foot, Centre) < Radius)
		{
			Out.Add({ Thing.Foot, Thing.Far, FMath::Clamp(Rows.IsValidIndex(Thing.Rows) ? Rows[Thing.Rows].Box.Max.Z : 130.0, 90.0, 160.0), bRails });
		}
	}
}

double FGlpRoadside::FreeWay(const FVector& Place, const FVector& Way, double Wide) const
{
	const FVector2D From(Place.X, Place.Z), Along(Way.X, Way.Z), Aside(-Way.Z, Way.X);
	double Free = 1e3;
	for (const FThing& Thing : Things)
	{
		if (Thing.By != INDEX_NONE || Thing.Kind == GLP_ROADSIDE_MARKER)
		{
			continue;
		}
		const FVector3f Foot = GlpRoadsideTune::Told(Thing.Foot), Far = GlpRoadsideTune::Told(Thing.Far);
		const FVector2D A = FVector2D(Foot.X, Foot.Z) - From, B = FVector2D(Far.X, Far.Z) - From;
		// The part of it that lies in the way; of a post all or nothing.
		const double Off = A | Aside, Runs = (B | Aside) - Off;
		double First = 0.0, Last = 1.0;
		if (FMath::Abs(Runs) < 0.01)
		{
			Last = FMath::Abs(Off) < Wide + (Thing.Foot == Thing.Far ? 0.25 : 0.0) ? 1.0 : -1.0;
		}
		else
		{
			const double One = (-Wide - Off) / Runs, Other = (Wide - Off) / Runs;
			First = FMath::Max(First, FMath::Min(One, Other));
			Last = FMath::Min(Last, FMath::Max(One, Other));
		}
		if (First > Last)
		{
			continue;
		}
		// What is nearer than the car's own nose it stands in, or beside: nothing is to be gained by stopping for it.
		const double Onward = A | Along, Goes = (B | Along) - Onward;
		if (const double Before = FMath::Min(Onward + Goes * First, Onward + Goes * Last); Before > 1.2)
		{
			Free = FMath::Min(Free, Before);
		}
	}
	return Free;
}

// ---- the tests ----------------------------------------------------------------------------------------------

/** Puts the car before the nearest thing of the test's kind that it can run up to: level ground, and nothing else in the way. */
bool FGlpRoadside::PlaceCar(const FTest& Test, const glp_state& State, float Speed)
{
	using namespace GlpRoadsideTune;
	if (Test.Kind == Aftermath)
	{
		const float Way = FMath::DegreesToRadians(RunUpFrom.Z);
		return TestNow > 0 && Library->Place(Session, RunUpFrom.X + Test.Askew * FMath::Sin(Way), RunUpFrom.Y + Test.Askew * FMath::Cos(Way), RunUpFrom.Z, 0.f) == 0;
	}
	struct FGoal { FVector At, Square; int32 Thing; double Off; };
	const FVector Here = GlpSpace::SimToUnreal(State.position), Ahead = -GlpSpace::SimRotation(State.orientation).GetAxisY();
	TArray<FGoal> Goals;
	if (Test.Kind == Sawhorse)
	{
		for (const TPair<int32, TWeakObjectPtr<AActor>>& Horse : Horses)
		{
			if (const AActor* Actor = Horse.Value.Get(); Actor && !Actor->IsHidden())
			{
				Goals.Add({ Actor->GetActorLocation(), FVector::ZeroVector, INDEX_NONE, FVector::Dist2D(Actor->GetActorLocation(), Here) });
			}
		}
	}
	for (int32 i = 0; i < Things.Num(); i++)
	{
		if (const FThing& Thing = Things[i]; (Test.Kind == RoadSign ? Rows[Thing.Rows].bSign : Thing.Kind == Test.Kind) && Thing.By == INDEX_NONE)
		{
			const FVector At = 0.5 * (Thing.Foot + Thing.Far), Along = Thing.Far - Thing.Foot;
			Goals.Add({ At, FVector(-Along.Y, Along.X, 0.0).GetSafeNormal(), i, FVector::Dist2D(At, Here) });
		}
	}
	Goals.Sort([](const FGoal& A, const FGoal& B) { return A.Off < B.Off; });
	TArray<glp_prop> Props;
	Props.SetNum(FMath::Max(Library->Props(Session, nullptr, 0), 1));
	Props.SetNum(FMath::Min(Library->Props(Session, Props.GetData(), Props.Num()), Props.Num()));
	auto Off = [](const FVector& Point, const FVector& A, const FVector& B) { return FMath::PointDistToSegment(FVector(Point.X, Point.Y, 0.0), FVector(A.X, A.Y, 0.0), FVector(B.X, B.Y, 0.0)); };
	auto Clear = [&](const FVector& Start, const FVector& Way, int32 Goal)
	{
		double Last = Floor(Start.X - Way.X * Nose, Start.Y - Way.Y * Nose);
		for (double Gone = -Nose + 100.0; Gone < RunUp + Nose + 500.0; Gone += 100.0)
		{
			const double Next = Floor(Start.X + Way.X * Gone, Start.Y + Way.Y * Gone);
			if (FMath::Abs(Next - Last) > 18.0)
			{
				return false;
			}
			Last = Next;
		}
		const FVector Before = Start - Way * Nose, Short = Start + Way * (RunUp + Nose - 420.0), Beyond = Start + Way * (RunUp + Nose + 1600.0);
		for (int32 i = 0; i < Things.Num(); i++)
		{
			// Off square it runs along the fence that it is to strike.
			if (const FThing& Thing = Things[i]; i != Goal && !(Test.Askew != 0.f && Thing.Kind == Test.Kind))
			{
				const FVector& Until = Thing.Kind >= GLP_ROADSIDE_POLE ? Beyond : Short;
				if (FMath::Min3(Off(Thing.Foot, Before, Until), Off(Thing.Far, Before, Until), Off(0.5 * (Thing.Foot + Thing.Far), Before, Until)) < 230.0)
				{
					return false;
				}
			}
		}
		for (const glp_prop& Prop : Props)
		{
			if (Prop.kind != GLP_PROP_BARRIER && Prop.kind != GLP_PROP_COW && Off(GlpSpace::SimToUnreal(Prop.position), Before, Beyond) < 230.0 + 50.0 * FMath::Max(Prop.size[0], Prop.size[2]))
			{
				return false;
			}
		}
		return true;
	};
	for (const FGoal& Goal : Goals)
	{
		TArray<FVector> Ways;
		if (Goal.Square.IsNearlyZero())
		{
			// Whichever way is nearest to the car's own: along the road, for what stands beside it.
			for (int32 i = 0; i < 24; i++)
			{
				Ways.Add(Ahead.RotateAngleAxis(15.0 * i, FVector::UpVector).GetSafeNormal2D());
			}
			Ways.Sort([&Ahead](const FVector& A, const FVector& B) { return (A | Ahead) > (B | Ahead); });
		}
		else
		{
			const FVector Square = (((Goal.At - Here) | Goal.Square) < 0.0 ? -Goal.Square : Goal.Square).RotateAngleAxis(Test.Askew, FVector::UpVector);
			Ways = { Square, -Square };
		}
		for (const FVector& Way : Ways)
		{
			// A post is met with half of the nose, as it mostly is.
			const FVector Aside = Goal.Square.IsNearlyZero() ? FVector(-Way.Y, Way.X, 0.0) * 35.0 : FVector::ZeroVector;
			const FVector Start = Goal.At - Way * (RunUp + Nose) + Aside;
			if (!Clear(Start, Way, Goal.Thing))
			{
				continue;
			}
			RunUpFrom = FVector3f(static_cast<float>(Start.X * 0.01), static_cast<float>(-Start.Y * 0.01), static_cast<float>(FMath::RadiansToDegrees(FMath::Atan2(Way.X, -Way.Y))));
			if (Library->Place(Session, RunUpFrom.X, RunUpFrom.Y, RunUpFrom.Z, Speed) != 0)
			{
				return false;
			}
			UE_LOG(LogGlpRoadside, Log, TEXT("the test puts the car at (%.1f, %.1f) m, %.0f degrees, for %.0f km/h, before thing %d of kind %d"), RunUpFrom.X, RunUpFrom.Y, RunUpFrom.Z, Test.Speed * GlpSpace::KmhPerMps, Goal.Thing, Test.Kind);
			return true;
		}
	}
	return false;
}

bool FGlpRoadside::Drive(glp_inputs& Controls, const glp_state& State, float Driven, EGlpView& Seen)
{
	if (!Tests.IsValidIndex(TestNow) || !Session)
	{
		return false;
	}
	const FTest& Test = Tests[TestNow];
	if (Test.View && Driven >= Test.At - 1.5f)
	{
		Seen = Test.View.GetValue();
	}
	if (Driven < Test.At || State.phase != GLP_PHASE_DRIVING)
	{
		return false;
	}
	bool bPut = false;
	if (!bPlaced)
	{
		bPlaced = bPut = PlaceCar(Test, State, 0.f);
		bOff = false;
		SinceTouch = -1.f;
		if (!bPlaced)
		{
			UE_LOG(LogGlpRoadside, Warning, TEXT("the test finds no thing of kind %d that the car can run up to"), Test.Kind);
			NextTest();
			return false;
		}
		SincePlaced = 0.f;
	}
	else if (!bOff && SincePlaced > GlpRoadsideTune::Stands && Test.Kind != Aftermath)
	{
		bOff = true;
		bPut = Library->Place(Session, RunUpFrom.X, RunUpFrom.Y, RunUpFrom.Z, Test.Speed) == 0;
	}
	Controls = {};
	Controls.gear = GLP_NO_GEAR_CHANGE;
	Controls.brake = bOff ? 0.f : 1.f;
	Controls.throttle = bOff && SinceTouch < 0.f ? 0.3f : 0.f;
	return bPut;
}

/** The plan's next step; after its last one a run that has taken its pictures is over. */
void FGlpRoadside::NextTest()
{
	bPlaced = false;
	SinceTouch = -1.f;
	TestNow++;
	if (!Tests.IsValidIndex(TestNow) && !Shots.IsEmpty())
	{
		FTSTicker::GetCoreTicker().AddTicker(TEXT("GlpRoadsideShots"), 0.2f, [](float) { FPlatformMisc::RequestExit(false); return false; });
	}
}

/** The test's pictures, and on to its next step. */
void FGlpRoadside::Photograph(float Passes)
{
	if (!bPlaced)
	{
		return;
	}
	SincePlaced += Passes;
	if (SinceTouch < 0.f && Tests[TestNow].Kind == Aftermath && SincePlaced > GlpRoadsideTune::Stands)
	{
		SinceTouch = 0.f;
		ShotsDue.Reset();
		if (!Shots.IsEmpty())
		{
			ShotsDue.Add(Shots.Last());
		}
	}
	if (SinceTouch < 0.f)
	{
		if (SincePlaced > 7.f)
		{
			UE_LOG(LogGlpRoadside, Warning, TEXT("the test's car has struck nothing in six seconds"));
			NextTest();
		}
		return;
	}
	SinceTouch += Passes;
	if (!ShotsDue.IsEmpty() && SinceTouch >= ShotsDue[0])
	{
		const FString Directory = FPaths::Combine(FPaths::ProjectSavedDir(), TEXT("Screenshots"), TEXT("Glp"));
		IFileManager::Get().MakeDirectory(*Directory, true);
		const FString Step = Tests.Num() > 1 ? FString::Printf(TEXT("%02d_"), TestNow + 1) : FString();
		FScreenshotRequest::RequestScreenshot(FPaths::Combine(Directory, FString::Printf(TEXT("roadside_%s%05.2f.png"), *Step, ShotsDue[0])), true, false);
		ShotsDue.RemoveAt(0);
	}
	if (ShotsDue.IsEmpty() && SinceTouch > (Shots.IsEmpty() ? 3.f : Shots.Last() + 0.3f))
	{
		NextTest();
	}
}

// ---- what gives way -----------------------------------------------------------------------------------------

void FGlpRoadside::Watch(const glp_state& State, double Moment)
{
	using namespace GlpRoadsideTune;
	if (!Session || State.phase == GLP_PHASE_FINISHED)
	{
		return;
	}
	auto Feel = [&](const FVector& Velocity, float Speed)
	{
		// The belt holds the driver, not the head: it goes on the way the car went.
		const FVector Way = FQuat(State.orientation[0], State.orientation[1], State.orientation[2], State.orientation[3]).UnrotateVector(FVector(Told(Velocity)));
		const float Throw = Speed * FMath::Clamp(static_cast<float>(Velocity.Size()) / 2200.f, 0.35f, 1.6f);
		if (Throw > JoltSpeed)
		{
			JoltSpeed = Throw;
			JoltPush = FVector3f(static_cast<float>(Way.X), static_cast<float>(Way.Y), static_cast<float>(-Way.Z)).GetSafeNormal();
		}
	};
	if (Happened(State, GLP_EVENT_ROADSIDE_HIT))
	{
		glp_roadside_hit Hits[48];
		const int32 Count = FMath::Min(Library->RoadsideHits(Session, Hits, UE_ARRAY_COUNT(Hits)), static_cast<int32>(UE_ARRAY_COUNT(Hits)));
		for (int32 i = 0; i < Count; i++)
		{
			if (!Things.IsValidIndex(Hits[i].index) || Things[Hits[i].index].By != INDEX_NONE)
			{
				continue;
			}
			FBroken One;
			One.Thing = Hits[i].index;
			One.At = GlpSpace::SimToUnreal(Hits[i].point);
			One.Velocity = GlpSpace::SimToUnreal(Hits[i].velocity);
			One.Time = Moment;
			One.Seed = 7919u * (Broken.Num() + 1) + One.Thing;
			Due.Add(Broken.Add(One));
			static constexpr float Throws[] = { 0.6f, 1.6f, 2.2f, 4.2f, 3.4f, 5.f, 5.f };      // by kind, m/s of a knock that would be felt as hard at 80 km/h
			Feel(One.Velocity, Throws[FMath::Clamp(Things[One.Thing].Kind, 0, static_cast<int32>(Tree))]);
		}
	}
	if (const TWeakObjectPtr<AActor>* Horse = Happened(State, GLP_EVENT_SIGN_HIT) ? Horses.Find(State.last_soft_hit) : nullptr; Horse && Horse->IsValid()
		&& !Broken.ContainsByPredicate([&State](const FBroken& Old) { return Old.Horse == State.last_soft_hit; }))
	{
		FBroken One;
		One.Horse = State.last_soft_hit;
		One.Velocity = GlpSpace::SimToUnreal(State.velocity);
		One.At = FVector((*Horse)->GetActorLocation().X, (*Horse)->GetActorLocation().Y, State.position[1] * 100.0);
		One.Time = Moment;
		One.Seed = 7919u * (Broken.Num() + 1) + One.Horse;
		Due.Add(Broken.Add(One));
		Feel(One.Velocity, 1.8f);
	}
	if (bPlaced && SinceTouch < 0.f && (!Due.IsEmpty() || Happened(State, GLP_EVENT_CRASHED) || Happened(State, GLP_EVENT_KNOCKED)))
	{
		SinceTouch = 0.f;
		ShotsDue = Shots;
	}
}

bool FGlpRoadside::Press(const UStaticMeshComponent* Mesh, int32 Index, const FVector& Goes, double Moment)
{
	const int32 Post = Things.IndexOfByPredicate([&](const FThing& Thing) { return Thing.Kind == GLP_ROADSIDE_MARKER && Thing.Index == Index && Rows[Thing.Rows].Mesh == Mesh; });
	// One that the wreck reaches only in the replay, which goes on for longer than the two seconds behind the blow, is pressed down with the plants, and stands up again with them.
	if (Post == INDEX_NONE || (bReplays && !Broken.ContainsByPredicate([Post](const FBroken& Old) { return Old.Thing == Post; })))
	{
		return false;
	}
	if (!bReplays && Things[Post].By == INDEX_NONE && !Broken.ContainsByPredicate([Post](const FBroken& Old) { return Old.Thing == Post; }))
	{
		FBroken One;
		One.Thing = Post;
		One.At = Things[Post].Foot + FVector(0.0, 0.0, 40.0);
		One.Velocity = Goes;
		One.Time = Moment;
		One.Seed = 7919u * (Broken.Num() + 1) + Post;
		One.bPressed = true;
		Due.Add(Broken.Add(One));
	}
	return true;
}

bool FGlpRoadside::TakeJolt(FVector3f& Push, float& Speed)
{
	if (JoltSpeed <= 0.f)
	{
		return false;
	}
	Push = JoltPush;
	Speed = JoltSpeed;
	JoltSpeed = 0.f;
	return true;
}

void FGlpRoadside::TakeSound(FGlpCrashHeard& Out)
{
	for (const FHeard& One : Sounds)
	{
		Out.Add(One.What, One.At, One.Hard);
	}
	Sounds.Reset();
}

/** One sound. Along a fence the bays go off faster than an ear tells them apart, and six of them in a second at their full level would overload the mix. */
void FGlpRoadside::Hear(FGlpCrashHeard::EOnce What, const FVector& At, double Speed)
{
	const double Since = Clock - LastHeard;
	if (Since < 0.045)
	{
		return;
	}
	LastHeard = Clock;
	const float Hard = static_cast<float>(FMath::Clamp(Speed / 33.0, 0.08, 1.0));
	Sounds.Add({ What, GlpRoadsideTune::Told(At), Since < 0.35 ? 0.6f * Hard : Hard });
}

int32 FGlpRoadside::Named(const FString& Name) const
{
	return Parts.IndexOfByPredicate([&Name](const FPart& Part) { return Part.Name == Name; });
}

/** The part of that number, or the first of its kind. */
int32 FGlpRoadside::PartOf(const TCHAR* Prefix, int32 Number) const
{
	const int32 Exact = Named(FString::Printf(TEXT("%s%d"), Prefix, Number));
	const TArray<int32>* Kin = Groups.Find(Prefix);
	return Exact != INDEX_NONE || !Kin ? Exact : (*Kin)[0];
}

int32 FGlpRoadside::AnyOf(const TCHAR* Prefix)
{
	const TArray<int32>* Kin = Groups.Find(Prefix);
	return Kin ? (*Kin)[Chance.RandRange(0, Kin->Num() - 1)] : INDEX_NONE;
}

UStaticMeshComponent* FGlpRoadside::Make(int32 Part)
{
	AActor* Game = Owner.Get();
	if (!Game)
	{
		return nullptr;
	}
	UStaticMeshComponent* Mesh = NewObject<UStaticMeshComponent>(Game);
	Mesh->SetStaticMesh(Parts[Part].Mesh.Get());
	for (int32 Slot = 0; Slot < Parts[Part].Materials.Num(); Slot++)
	{
		Mesh->SetMaterial(Slot, Parts[Part].Materials[Slot].Get());
	}
	Mesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Mesh->bVisibleInRayTracing = false;
	Mesh->bAffectDynamicIndirectLighting = false;
	Mesh->bAffectDistanceFieldLighting = false;
	Mesh->SetUsingAbsoluteLocation(true);
	Mesh->SetUsingAbsoluteRotation(true);
	Mesh->SetUsingAbsoluteScale(true);
	Mesh->SetVisibility(false);
	Mesh->SetupAttachment(Game->GetRootComponent());
	Mesh->RegisterComponent();
	return Mesh;
}

/** A component for one more piece: a free one that wears its mesh already, a new one, or the one that has lain longest. */
int32 FGlpRoadside::TakeSlot(int32 Part)
{
	int32 Slot = INDEX_NONE;
	for (int32 i = 0; i < Pool.Num(); i++)
	{
		if (!Pool[i].bUsed && Pool[i].Part == Part && Pool[i].Mesh)
		{
			Pool[i].bUsed = true;
			return i;
		}
		Slot = Pool[i].bUsed ? Slot : i;
	}
	if (Pool.Num() < MostPieces)
	{
		Slot = Pool.AddDefaulted();
	}
	else if (Slot == INDEX_NONE)
	{
		// The first in the list are the oldest. What a standing neighbour leans on goes last.
		for (int32 Pass = 0; Pass < 3 && Slot == INDEX_NONE; Pass++)
		{
			for (FPiece& Old : Pieces)
			{
				if (Old.Slot != INDEX_NONE && (Pass > 1 || (Old.Way != EWay::Stands && (Pass > 0 || Old.bRests))))
				{
					Slot = Old.Slot;
					Old.Slot = INDEX_NONE;
					break;
				}
			}
		}
		if (!bFull)
		{
			bFull = true;
			UE_LOG(LogGlpRoadside, Log, TEXT("%d pieces lie about: from now on the oldest are taken again"), MostPieces);
		}
	}
	if (!Pool.IsValidIndex(Slot))
	{
		return INDEX_NONE;
	}
	// A component of its own, not another mesh in the old one: the renderer keeps where that was last and would smear the new piece from there.
	if (UStaticMeshComponent* Old = Pool[Slot].Mesh.Get())
	{
		Old->DestroyComponent();
	}
	Pool[Slot].Mesh.Reset(Make(Part));
	Pool[Slot].Part = Part;
	Pool[Slot].bUsed = Pool[Slot].Mesh.IsValid();
	return Pool[Slot].bUsed ? Slot : INDEX_NONE;
}

void FGlpRoadside::LeaveSlot(FPiece& Piece)
{
	if (Pool.IsValidIndex(Piece.Slot))
	{
		Pool[Piece.Slot].bUsed = false;
		if (UStaticMeshComponent* Mesh = Pool[Piece.Slot].Mesh.Get())
		{
			Mesh->SetVisibility(false);
		}
	}
	Piece.Slot = INDEX_NONE;
}

/** One more piece: Part's mesh where At puts it. Null when there is no such part. The next Add may move what the last one returned. */
FGlpRoadside::FPiece* FGlpRoadside::Add(int32 Part, int32 Cause, const FTransform& At, EWay Way, float Waits, double Lift)
{
	if (!Parts.IsValidIndex(Part))
	{
		return nullptr;
	}
	const int32 Slot = TakeSlot(Part);
	if (Slot == INDEX_NONE)
	{
		return nullptr;
	}
	FPiece& Piece = Pieces.AddDefaulted_GetRef();
	const FPart& Made = Parts[Part];
	const FVector Size = At.GetScale3D().GetAbs();
	Piece.Part = Part;
	Piece.Slot = Slot;
	Piece.Cause = Cause;
	Piece.Way = Way;
	Piece.Waits = Waits;
	Piece.Lift = Lift;
	Piece.Scale = Made.Fit * Size;
	Piece.Low = Made.Box.Min * Size;
	Piece.High = Made.Box.Max * Size;
	Piece.Centre = Piece.From = At.GetLocation();
	Piece.Turn = At.GetRotation();
	const FVector Half = 0.5 * (Piece.High - Piece.Low), Square = Half * Half;
	Piece.Ease = FVector(3.0 / FMath::Max(Square.Y + Square.Z, 9.0), 3.0 / FMath::Max(Square.X + Square.Z, 9.0), 3.0 / FMath::Max(Square.X + Square.Y, 9.0));
	// Half the air's density times the drag of something with edges, by the side it shows on the average, six tenths of which are solid.
	Piece.Drag = 4e-7 * 2.0 * (Half.X * Half.Y + Half.Y * Half.Z + Half.X * Half.Z) / FMath::Max(Made.Mass, 0.005);
	AskGround(Piece);
	Draw(Piece, 0.0);
	bMoving = true;
	return &Piece;
}

/** Lets a piece go as the blow sets it moving: every place of it by how near it was to the touch, the nearest with a share of the car's speed that is the smaller the heavier it is. Rise: how much of that goes upwards too. */
void FGlpRoadside::Fling(FPiece& Piece, const FBroken& By, double Rise)
{
	using namespace GlpRoadsideTune;
	const double Share = (0.35 + 0.6 * FMath::Exp(-Parts[Piece.Part].Mass / 25.0)) * Chance.FRandRange(0.88f, 1.08f);
	const FVector Along = Piece.Turn.GetAxisX();
	// The rigid motion nearest to what seven places along it would do each for itself.
	double Mean = 0.0, Middle = 0.0, Shares[7], Places[7];
	for (int32 i = 0; i < 7; i++)
	{
		Places[i] = FMath::Lerp(Piece.Low.X, Piece.High.X, i / 6.0);
		Shares[i] = Felt(FVector::Dist2D(Piece.Centre + Along * Places[i], By.At));
		Mean += Shares[i] / 7.0;
		Middle += Places[i] / 7.0;
	}
	double Slope = 0.0, Square = 1.0;
	for (int32 i = 0; i < 7; i++)
	{
		Slope += (Shares[i] - Mean) * (Places[i] - Middle);
		Square += FMath::Square(Places[i] - Middle);
	}
	Slope /= Square;
	const double Fast = By.Velocity.Size();
	const FVector Goes = By.Velocity * Share;
	Piece.Velocity = Goes * (Mean - Slope * Middle) + FVector(Chance.VRand()) * Fast * 0.05;
	Piece.Velocity.Z += Fast * Share * Rise * Chance.FRandRange(0.6f, 1.4f) * FMath::Min(1.5 * Mean, 1.0) + 40.0;
	Piece.Spin = FVector::CrossProduct(Along, Goes * Slope) + Along * Chance.FRandRange(-5.f, 5.f) + FVector(Chance.VRand()) * Chance.FRandRange(0.f, 1.2f) * FMath::Min(Fast / 1500.0, 1.5);
}

/** Fresh wood that comes off where a timber tears. */
void FGlpRoadside::Splinter(const FVector& At, int32 Count, int32 Cause, float Waits, double Lift)
{
	const FVector Goes = Broken[Cause].Velocity;
	const double Fast = Goes.Size();
	for (int32 i = 0; i < Count; i++)
	{
		const int32 Part = AnyOf(TEXT("splinter_"));
		const FQuat Turn(FVector(Chance.VRand()), Chance.FRandRange(0.f, UE_TWO_PI));
		const FTransform Where(Turn, At + FVector(Chance.VRand()) * Chance.FRandRange(2.f, 14.f), FVector(Chance.FRandRange(0.7f, 1.25f)));
		if (FPiece* Piece = Add(Part, Cause, Where, EWay::Flies, Waits, Lift))
		{
			Piece->Velocity = Goes * Chance.FRandRange(0.35f, 1.05f) + FVector(Chance.VRand()) * Fast * Chance.FRandRange(0.05f, 0.22f) + FVector(0.0, 0.0, Chance.FRandRange(120.f, 420.f));
			Piece->Spin = FVector(Chance.VRand()) * Chance.FRandRange(6.f, 32.f);
		}
	}
}

/** The post at a bay's foot: it stays while the bay before still leans on it. */
void FGlpRoadside::StandPost(int32 Bay, int32 Cause, float Waits, bool bStays)
{
	const FThing& Thing = Things[Bay];
	const FTransform At = Whole(Thing);
	const double Lift = LiftAt(Thing.Foot);
	const FBroken By = Broken[Cause];
	const bool bRails = Thing.Kind == GLP_ROADSIDE_RAIL_FENCE;
	if (const int32 Bent = Rows[Thing.Rows].bSteel && !bRails && !bStays ? Named(TEXT("wire_tpost_1")) : INDEX_NONE; Bent != INDEX_NONE)
	{
		LayFlat(Bent, Cause, At, Waits);
		return;
	}
	// A neighbour of steel posts that still stands leans on a wooden one, as every few of them do.
	const int32 Post = PartOf(bRails ? TEXT("buck_") : TEXT("wire_post_"), 1 + Bay % 2), Stub = bRails ? INDEX_NONE : PartOf(TEXT("wire_stub_"), 1 + Bay % 2);
	if (Stub != INDEX_NONE)
	{
		Add(Stub, Cause, Parts[Stub].Stood * At, EWay::Stands, 0.f, Lift);
	}
	if (Post == INDEX_NONE)
	{
		return;
	}
	if (FPiece* Piece = Add(Post, Cause, Parts[Post].Stood * At, bStays ? EWay::Stands : EWay::Flies, Waits, Lift))
	{
		Piece->Bay = bStays ? Bay : INDEX_NONE;
		if (!bStays)
		{
			Fling(*Piece, By, 0.12);
		}
	}
}

/** A fence's end piece goes with the last bay that leaned on it: nothing solid stands there any more. */
void FGlpRoadside::TakeEnd(int32 End, int32 Cause, float Waits)
{
	if (!Ends.IsValidIndex(End) || Ends[End].By != INDEX_NONE)
	{
		return;
	}
	FThing& Thing = Ends[End];
	const FTransform At = Whole(Thing);
	const FBroken By = Broken[Cause];
	const double Lift = LiftAt(Thing.Foot);
	Show(Thing, Cause);
	TArray<TPair<int32, double>> Left;      // what it leaves, and how far along it
	if (Thing.Kind == GLP_ROADSIDE_RAIL_FENCE)
	{
		Left = { { PartOf(TEXT("buck_"), 2), 0.0 }, { PartOf(TEXT("rail_half_"), 3), 40.0 } };
	}
	else
	{
		Left = { { PartOf(TEXT("wire_post_"), 1), 0.0 }, { PartOf(TEXT("wire_post_"), 2), 210.0 }, { PartOf(TEXT("wire_stub_"), 1), 0.0 }, { PartOf(TEXT("wire_stub_"), 2), 210.0 } };
	}
	for (const TPair<int32, double>& One : Left)
	{
		if (One.Key == INDEX_NONE)
		{
			continue;
		}
		const bool bStub = Parts[One.Key].Name.StartsWith(TEXT("wire_stub"));
		if (FPiece* Piece = Add(One.Key, Cause, Parts[One.Key].Stood * FTransform(FVector(One.Value, 0.0, 0.0)) * At, bStub ? EWay::Stands : EWay::Flies, bStub ? 0.f : Waits, Lift); Piece && !bStub)
		{
			Fling(*Piece, By, 0.12);
		}
	}
}

void FGlpRoadside::BreakFence(int32 Cause, float Waits, bool bRails)
{
	using namespace GlpRoadsideTune;
	const FBroken One = Broken[Cause];
	const FThing Bay = Things[One.Thing];
	const FRows& Row = Rows[Bay.Rows];
	const FTransform At = Whole(Bay);
	const double Lift = LiftAt(Bay.Foot), Fast = One.Velocity.Size() * 0.01;
	for (int32 Torn = 0; bRails && Torn < 2; Torn++)
	{
		const TArray<int32>* Kin = Groups.Find(Torn ? TEXT("rail_half_") : TEXT("rail_"));
		for (int32 k = 0; Kin && k < Kin->Num(); k++)
		{
			const int32 Part = (*Kin)[k];
			const FTransform Stood = Parts[Part].Stood;
			// Which of the five places it has; the fences leave some of them empty.
			double Least = 1e9;
			int32 Without = 0;
			for (const FRail& Rail : Rails)
			{
				if (const double Off = FMath::Square(Stood.GetLocation().Y - Rail.Across) + FMath::Square(Stood.GetLocation().Z - Rail.Up); Off < Least)
				{
					Least = Off;
					Without = Rail.Without;
				}
			}
			if (Without < 0 || (Without > 0 && Without == Row.Look))
			{
				continue;
			}
			FPiece* Piece = Add(Part, Cause, Stood * At, EWay::Flies, Waits, Lift);
			if (!Piece)
			{
				continue;
			}
			Fling(*Piece, One, Chance.FRandRange(0.06f, 0.24f));
			if (Torn)
			{
				// The end that was in the middle of the bay is the torn one.
				const FVector A = Piece->Centre + Piece->Turn.GetAxisX() * Piece->Low.X, B = Piece->Centre + Piece->Turn.GetAxisX() * Piece->High.X, Middle = 0.5 * (Bay.Foot + Bay.Far);
				Splinter(FVector::Dist2D(A, Middle) < FVector::Dist2D(B, Middle) ? A : B, Fast > 8.0 ? 2 : 1, Cause, Waits, Lift);
			}
		}
	}
	if (const int32 Wire = bRails ? INDEX_NONE : AnyOf(TEXT("wire_loose_")); Wire != INDEX_NONE)
	{
		if (FPiece* Piece = Add(Wire, Cause, Parts[Wire].Stood * At, EWay::Slackens, Waits, Lift))
		{
			// It hangs at the height of the fence's middle strands at first; what the car drags along of it is soon let go.
			Piece->Swing = Piece->Angle = FMath::Clamp(85.0 / FMath::Max(Piece->High.Z, 4.0) - 1.0, 0.0, 12.0);
			Piece->Velocity = FVector(One.Velocity.X, One.Velocity.Y, 0.0) * Chance.FRandRange(0.15f, 0.32f);
			Piece->Spin = FVector(0.0, 0.0, Chance.FRandRange(-1.4f, 1.4f));
			Draw(*Piece, 0.0);
		}
		if (const int32 Whip = Fast > 6.0 ? AnyOf(TEXT("wire_loose_")) : INDEX_NONE; Whip != INDEX_NONE)
		{
			// The upper strands snap before the nose and come over the bonnet, curled as they were on their reel. The box round such a tangle is nearly all air: its drag is that of twelve metres of wire.
			if (FPiece* Piece = Add(Whip, Cause, Parts[Whip].Stood * FTransform(FVector(0.0, 0.0, 78.0)) * At, EWay::Flies, Waits, Lift))
			{
				Piece->Drag = 1.8e-4;
				Fling(*Piece, One, Chance.FRandRange(0.10f, 0.24f));
				Piece->Spin *= 0.45;
			}
		}
		if (!Row.bSteel && FVector::Dist2D(Bay.Foot, One.At) < 120.0)
		{
			Splinter(Bay.Foot + FVector(0.0, 0.0, 22.0), 3, Cause, Waits, Lift);
		}
	}
	StandPost(One.Thing, Cause, Waits, Bay.Before != INDEX_NONE && Things[Bay.Before].By == INDEX_NONE);
	if (Bay.After != INDEX_NONE && Things[Bay.After].By != INDEX_NONE)
	{
		// The post at this bay's far end was left standing for its sake alone.
		if (const int32 Leaned = Pieces.IndexOfByPredicate([&Bay](const FPiece& Old) { return Old.Way == EWay::Stands && Old.Bay == Bay.After && Old.Left == INDEX_NONE; }); Leaned != INDEX_NONE)
		{
			FPiece Goes = Pieces[Leaned];
			Pieces[Leaned].Slot = INDEX_NONE;
			Pieces[Leaned].Left = Cause;
			Goes.Bay = INDEX_NONE;
			Goes.Cause = Cause;
			Goes.Way = EWay::Flies;
			Goes.Waits = Waits;
			Goes.Age = Goes.Still = 0.f;
			Goes.bRests = false;
			Fling(Goes, One, 0.12);
			Pieces.Add(Goes);
			bMoving = true;
		}
	}
	for (const int32 End : Bay.Ends)
	{
		// Shared with a bay that still stands, as in a corner, it stays for that one.
		if (End != INDEX_NONE && !Things.ContainsByPredicate([End](const FThing& Other) { return Other.By == INDEX_NONE && (Other.Ends[0] == End || Other.Ends[1] == End); }))
		{
			TakeEnd(End, Cause, Waits);
		}
	}
}

void FGlpRoadside::BreakGate(int32 Cause, float Waits)
{
	const FBroken One = Broken[Cause];
	const FThing Gate = Things[One.Thing];
	const bool bSteel = Rows[Gate.Rows].bSteel;
	const FTransform At = Whole(Gate);
	const double Lift = LiftAt(Gate.Foot);
	const int32 Leaf = Named(bSteel ? TEXT("gate_loose_steel") : TEXT("gate_loose_wood")), Posts = Named(bSteel ? TEXT("gate_posts_steel") : TEXT("gate_posts_wood"));
	if (Leaf != INDEX_NONE)
	{
		if (FPiece* Piece = Add(Leaf, Cause, Parts[Leaf].Stood * At, EWay::Flies, Waits, Lift))
		{
			Fling(*Piece, One, 0.10);
		}
		if (!bSteel)
		{
			Splinter(One.At, 4, Cause, Waits, Lift);
		}
	}
	// Struck in its middle it leaves its posts; a post that the car has met goes, and the other one stays.
	const double Reach = FMath::Max(Hulls[0].Half.X, 80.0);
	const bool bFirst = FVector::Dist2D(Gate.Foot, One.At) < Reach, bLast = FVector::Dist2D(Gate.Far, One.At) < Reach;
	if (!bFirst && !bLast)
	{
		if (Posts != INDEX_NONE)
		{
			Add(Posts, Cause, Parts[Posts].Stood * At, EWay::Stands, 0.f, Lift);
		}
		return;
	}
	const int32 Post = PartOf(TEXT("wire_post_"), 1), Stub = PartOf(TEXT("wire_stub_"), 1);
	for (int32 k = 0; k < 2 && Post != INDEX_NONE && Stub != INDEX_NONE; k++)
	{
		const bool bGoes = k == 0 ? bFirst : bLast;
		FTransform There = At;
		There.SetLocation(k == 0 ? Gate.Foot : Gate.Far);
		There.SetScale3D(FVector(1.2));      // a gate's posts are taller and thicker than a fence's
		Add(Stub, Cause, Parts[Stub].Stood * There, EWay::Stands, 0.f, Lift);
		if (FPiece* Piece = Add(Post, Cause, Parts[Post].Stood * There, bGoes ? EWay::Flies : EWay::Stands, bGoes ? Waits : 0.f, Lift); Piece && bGoes)
		{
			Fling(*Piece, One, 0.12);
		}
	}
}

void FGlpRoadside::BreakBox(int32 Cause, float Waits)
{
	const FBroken One = Broken[Cause];
	const FThing Box = Things[One.Thing];
	const int32 Look = Rows[Box.Rows].Look;
	const FTransform At = Whole(Box);
	const double Lift = LiftAt(Box.Foot);
	if (const int32 Part = PartOf(TEXT("box_loose_"), Look); Part != INDEX_NONE)
	{
		if (FPiece* Piece = Add(Part, Cause, Parts[Part].Stood * At, EWay::Flies, Waits, Lift))
		{
			// Sheet metal on a stick: it goes nearly as fast as the car, and end over end.
			Fling(*Piece, One, Chance.FRandRange(0.16f, 0.3f));
			Piece->Spin += FVector::CrossProduct(FVector::UpVector, One.Velocity).GetSafeNormal() * Chance.FRandRange(-9.f, -3.f);
		}
	}
	// The third stood in a milk can and goes with it: it leaves nothing.
	if (const int32 Stub = Named(Look > 1 ? FString::Printf(TEXT("box_stub_%d"), Look) : FString(TEXT("box_stub"))); Stub != INDEX_NONE)
	{
		Add(Stub, Cause, Parts[Stub].Stood * At, EWay::Stands, 0.f, Lift);
		Splinter(Box.Foot + FVector(0.0, 0.0, 28.0), 2, Cause, Waits, Lift);
	}
}

/** A post of plastic or of steel, which bends over at the ground and stays: the bent one in the standing one's place, pressed down the way the car went. */
void FGlpRoadside::LayFlat(int32 Part, int32 Cause, const FTransform& Post, float Waits)
{
	const FBroken One = Broken[Cause];
	const FVector Foot = Post.GetLocation(), Way = FVector(One.Velocity.X, One.Velocity.Y, 0.0).GetSafeNormal(UE_SMALL_NUMBER, FVector::ForwardVector).RotateAngleAxis(Chance.FRandRange(-14.f, 14.f), FVector::UpVector);
	if (FPiece* Piece = Add(Part, Cause, FTransform(FRotationMatrix::MakeFromXZ(Way, FVector::UpVector).ToQuat(), Foot, Post.GetScale3D()), EWay::Falls, Waits, LiftAt(Foot)))
	{
		Piece->Turn = FRotationMatrix::MakeFromZX(Piece->Normal, Way).ToQuat();
		Piece->Angle = 1.15;
		Piece->Swing = -FMath::Max(One.Velocity.Size() / 105.0, 5.0);
		Draw(*Piece, 0.0);
	}
}

void FGlpRoadside::BreakHorse(int32 Cause, float Waits)
{
	const FBroken One = Broken[Cause];
	const TWeakObjectPtr<AActor>* Horse = Horses.Find(One.Horse);
	const UStaticMeshComponent* Mesh = Horse && Horse->IsValid() ? (*Horse)->FindComponentByClass<UStaticMeshComponent>() : nullptr;
	if (!Mesh)
	{
		return;
	}
	// Which of the five it is, and how many sandbags lie on its feet (Scripts/world/steel_signs.py, everything).
	const FString Name = Mesh->GetStaticMesh() ? Mesh->GetStaticMesh()->GetName() : FString();
	const int32 Look = Name.IsEmpty() ? 0 : FMath::Clamp(Name[Name.Len() - 1] - TEXT('A'), 0, 4);
	static constexpr int32 Bags[] = { 1, 2, 0, 1, 2 };
	const FTransform At = Mesh->GetComponentTransform(), Opposite(FQuat(FVector::UpVector, UE_DOUBLE_PI));
	const double Lift = LiftAt(At.GetLocation());
	const int32 Leg = Named(TEXT("sawhorse_leg")), Bag = Named(TEXT("sawhorse_bag"));
	const TPair<int32, bool> Made[] = { { PartOf(TEXT("sawhorse_board_"), 1 + Look % 2), false }, { Named(TEXT("sawhorse_rail")), false }, { Leg, false }, { Leg, true }, { Bags[Look] > 0 ? Bag : INDEX_NONE, false }, { Bags[Look] > 1 ? Bag : INDEX_NONE, true } };
	for (const TPair<int32, bool>& Each : Made)
	{
		// A bag's own place is not told: it lies on the lower brace of its pair of legs.
		const FTransform Its = Each.Key == INDEX_NONE ? FTransform::Identity : Each.Key == Bag && Leg != INDEX_NONE ? FTransform(FVector(0.95 * Parts[Leg].Stood.GetLocation().X, 0.0, 20.0 - Parts[Bag].Box.Min.Z)) : Parts[Each.Key].Stood;
		if (FPiece* Piece = Add(Each.Key, Cause, (Each.Value ? Its * Opposite : Its) * At, EWay::Flies, Waits, Lift))
		{
			// The bags lie under the bumper: they are shoved aside, not thrown.
			Fling(*Piece, One, Each.Key == Bag ? 0.02 : Chance.FRandRange(0.10f, 0.32f));
			Piece->Velocity *= Each.Key == Bag ? 0.4 : 1.0;
		}
	}
}

/** Something breaks on the picture: whole it goes, in pieces it comes. Waits: s until they are let go, from where the pieces' time stands. */
void FGlpRoadside::Strike(int32 Cause, float Waits)
{
	using namespace GlpRoadsideTune;
	const FBroken One = Broken[Cause];
	const double Fast = One.Velocity.Size() * 0.01;      // m/s
	Chance.Initialize(static_cast<int32>(One.Seed));
	FGlpCrashHeard::EOnce What = FGlpCrashHeard::Planks;
	float Dust = 0.15f, Deep = 1.6f;      // Deep: cm of a dent at 80 km/h
	int32 Chips = 10, Kind = Sawhorse;
	FLinearColor Colour = Paint;
	if (One.Thing == INDEX_NONE)
	{
		ShowHorse(One.Horse, false);
		BreakHorse(Cause, Waits);
	}
	else
	{
		FThing& Thing = Things[One.Thing];
		Kind = Thing.Kind;
		const bool bSteel = Rows[Thing.Rows].bSteel;
		Show(Thing, Cause);
		Colour = Fresh;
		switch (Kind)
		{
		case GLP_ROADSIDE_MARKER:
			if (UInstancedStaticMeshComponent* Many = Rows[Thing.Rows].bRows && Rows[Thing.Rows].bSign ? Cast<UInstancedStaticMeshComponent>(Rows[Thing.Rows].Mesh.Get()) : nullptr)
			{
				// A road sign (built.py, Steel-Way-*) has no bent piece of its own: it lies down itself, the way the car went, on the ground's slope, its plate a hand over the grass. Show() stands it up again from Rest.
				const FVector Way = FVector(One.Velocity.X, One.Velocity.Y, 0.0).GetSafeNormal(UE_SMALL_NUMBER, FVector::ForwardVector);
				FTransform Lies = Thing.Rest;
				Lies.SetRotation(FQuat(FVector::CrossProduct(FVector::UpVector, Way), 1.5) * Lies.GetRotation());
				Many->UpdateInstanceTransform(Thing.Index, Lies, false, false, true);
			}
			else
			{
				LayFlat(AnyOf(Rows[Thing.Rows].bWhite ? TEXT("marker_flat_white_") : TEXT("marker_flat_amber_")), Cause, Whole(Thing), Waits);
			}
			What = FGlpCrashHeard::Post;
			Dust = 0.18f;
			Deep = 0.f;
			Chips = 0;
			break;
		case GLP_ROADSIDE_MAILBOX:
			BreakBox(Cause, Waits);
			What = FGlpCrashHeard::Box;
			Dust = 0.25f;
			Chips = 6;
			break;
		case GLP_ROADSIDE_WIRE_FENCE:
			BreakFence(Cause, Waits, false);
			What = FGlpCrashHeard::Wire;
			Dust = 0.55f;
			Chips = bSteel ? 0 : 10;
			break;
		case GLP_ROADSIDE_RAIL_FENCE:
			BreakFence(Cause, Waits, true);
			What = FGlpCrashHeard::Wood;
			Dust = 0.75f;
			Deep = 2.8f;
			Chips = 30;
			break;
		case GLP_ROADSIDE_GATE:
			BreakGate(Cause, Waits);
			What = FGlpCrashHeard::Gate;
			Dust = 0.5f;
			Deep = 2.8f;
			Chips = bSteel ? 0 : 20;
			break;
		default:
			return;
		}
	}
	// What the pool has taken back for these is gone for good.
	Pieces.RemoveAll([](const FPiece& Piece) { return Piece.Slot == INDEX_NONE && Piece.Left == INDEX_NONE; });
	if (!One.bPressed)
	{
		Hear(What, One.At, Fast);
		if (Burst)
		{
			const float Share = static_cast<float>(FMath::Clamp(Fast / 22.0, 0.25, 1.3));
			Burst(One.At, One.Velocity, Dust * Share, FMath::RoundToInt(Chips * Share), Colour);
			if (Fence(Kind))
			{
				// The ground gives where its feet stood too, to both sides of the car's own dust; once for two bays that share a post.
				const FThing& Bay = Things[One.Thing];
				for (const TPair<int32, FVector>& Side : { TPair<int32, FVector>(Bay.Before, Bay.Foot), TPair<int32, FVector>(Bay.After, Bay.Far) })
				{
					if (Side.Key == INDEX_NONE || Things[Side.Key].By == INDEX_NONE)
					{
						Burst(Side.Value, One.Velocity * 0.5, 0.6f * Dust * Share, 0, Colour);
					}
				}
			}
		}
		if (Dent && Deep > 0.f && !bReplays)
		{
			Dent(One.At, One.Velocity, Deep * static_cast<float>(FMath::Clamp(Fast / 22.0, 0.5, 1.5)));
		}
	}
	UE_LOG(LogGlpRoadside, Log, TEXT("%d of kind %d gives way at %.1f m/s at (%.1f, %.1f) m: %d pieces, %d of %d components in use"), One.Thing == INDEX_NONE ? One.Horse : One.Thing, Kind, Fast, One.At.X * 0.01, -One.At.Y * 0.01,
		Algo::CountIf(Pieces, [Cause](const FPiece& Piece) { return Piece.Cause == Cause; }), Algo::CountIf(Pool, [](const FSlot& Slot) { return Slot.bUsed; }), Pool.Num());
}

// ---- how it moves -------------------------------------------------------------------------------------------

double FGlpRoadside::Floor(double X, double Y) const
{
	float Height = 0.f;
	return Session && Library->GroundHeight(Session, static_cast<float>(X * 0.01), static_cast<float>(-Y * 0.01), &Height) == 0 ? Height * 100.0 : -1e6;
}

double FGlpRoadside::LiftAt(const FVector& Foot) const
{
	return FMath::Clamp(Foot.Z - Floor(Foot.X, Foot.Y), -40.0, 40.0);
}

/** The ground's plane under a piece: its height under the middle, and its slope along the piece's length and across it. */
void FGlpRoadside::AskGround(FPiece& Piece)
{
	const FVector Long = Piece.Turn.GetAxisX() * 0.5 * (Piece.High.X - Piece.Low.X);
	const FVector2D Level(Long.X, Long.Y);
	const double Reach = FMath::Max(Level.Size() * 0.85, 40.0);
	const FVector2D Along = Level.Size() > 1.0 ? Level.GetSafeNormal() : FVector2D(1.0, 0.0), Aside(-Along.Y, Along.X);
	const double X = Piece.Centre.X, Y = Piece.Centre.Y;
	const double Middle = Floor(X, Y), Ahead = Floor(X + Along.X * Reach, Y + Along.Y * Reach), Behind = Floor(X - Along.X * Reach, Y - Along.Y * Reach);
	const double Left = Floor(X + Aside.X * 40.0, Y + Aside.Y * 40.0), Right = Floor(X - Aside.X * 40.0, Y - Aside.Y * 40.0);
	const FVector2D Slope = Along * ((Ahead - Behind) / (2.0 * Reach)) + Aside * ((Left - Right) / 80.0);
	Piece.Normal = FVector(-Slope.X, -Slope.Y, 1.0).GetSafeNormal();
	// Where it stood the ground is known as it is drawn; away from there only as the simulation has it.
	Piece.Ground = 0.5 * Middle + 0.25 * (Ahead + Behind) + Piece.Lift * (1.0 - FMath::SmoothStep(250.0, 900.0, FVector::Dist2D(Piece.Centre, Piece.From)));
	Piece.Asked = Piece.Centre;
	Piece.AskedAlong = Along;
}

/** Something comes against a place of the piece (Arm: from its middle) that itself moves with Other: the piece gives way along Normal and is dragged along by it. */
void FGlpRoadside::Hit(FPiece& Piece, const FVector& Arm, const FVector& Normal, const FVector& Other, double Bounce, double Grip)
{
	const FVector Speed = Piece.Velocity + FVector::CrossProduct(Piece.Spin, Arm) - Other;
	const double Into = Speed | Normal;
	if (Into >= 0.0)
	{
		return;
	}
	auto Yield = [&Piece, &Arm](const FVector& Way) { return Piece.Turn.RotateVector(Piece.Turn.UnrotateVector(FVector::CrossProduct(Arm, Way)) * Piece.Ease); };
	const FVector Turns = Yield(Normal);
	const double Push = -(1.0 + Bounce) * Into / (1.0 + (FVector::CrossProduct(Turns, Arm) | Normal));
	Piece.Velocity += Normal * Push;
	Piece.Spin += Turns * Push;
	const FVector Slide = Speed - Normal * Into;
	if (const double Sliding = Slide.Size(); Sliding > 1.0)
	{
		const FVector Way = -Slide / Sliding, Twists = Yield(Way);
		const double Hold = FMath::Min(Grip * Push, Sliding / (1.0 + (FVector::CrossProduct(Twists, Arm) | Way)));
		Piece.Velocity += Way * Hold;
		Piece.Spin += Twists * Hold;
	}
}

/** The corners of its box against the ground under it. True when it touches. */
bool FGlpRoadside::MeetGround(FPiece& Piece)
{
	const double Over = Piece.Centre.Z - Piece.Ground;
	if (Over > (Piece.High - Piece.Low).GetMax() + 30.0)
	{
		return false;
	}
	const FVector X = Piece.Turn.GetAxisX(), Y = Piece.Turn.GetAxisY(), Z = Piece.Turn.GetAxisZ(), Under(0.0, 0.0, -Over - GlpRoadsideTune::Sunk);
	double Deepest = 0.0;
	for (int32 Corner = 0; Corner < 8; Corner++)
	{
		const FVector Arm = X * (Corner & 1 ? Piece.High.X : Piece.Low.X) + Y * (Corner & 2 ? Piece.High.Y : Piece.Low.Y) + Z * (Corner & 4 ? Piece.High.Z : Piece.Low.Z);
		const double Deep = (Under - Arm) | Piece.Normal;
		if (Deep <= 0.0)
		{
			continue;
		}
		Deepest = FMath::Max(Deepest, Deep);
		// Wood on earth: it bounces when it comes down hard, once or twice, and slides on without rolling far.
		const double Lands = -((Piece.Velocity + FVector::CrossProduct(Piece.Spin, Arm)) | Piece.Normal);
		Hit(Piece, Arm, Piece.Normal, FVector::ZeroVector, Lands > 90.0 ? 0.3 : 0.0, 0.62);
	}
	Piece.Centre += Piece.Normal * (Deepest * 0.5);
	return Deepest > 0.0;
}

/** Whether a place in the car's frame is in one of its two rounded boxes, made wider by Thick; the way out and how far it is. */
bool FGlpRoadside::Inside(const FVector& Local, double Thick, int32 Hull, FVector* Normal, double* Deep) const
{
	const FVector Half = Hulls[Hull].Half + FVector(Thick), Q = (Local - Hulls[Hull].Middle) / Half, A = Q.GetAbs();
	if (A.X >= 1.0 || A.Y >= 1.0 || A.Z >= 1.0)
	{
		return false;
	}
	// The body is a box with round edges, the cabin rounder: its glass leans on all sides.
	const FVector Square = Q * Q;
	const double Full = Hull == 0 ? Square.X * Square.X + Square.Y * Square.Y + Square.Z * Square.Z : Square.X * A.X + Square.Y * A.Y + Square.Z * A.Z;
	if (Full >= 1.0)
	{
		return false;
	}
	if (Normal)
	{
		const FVector Out = (Hull == 0 ? Square * Q * 4.0 : A * Q * 3.0) / Half;
		const double Steep = Out.Size();
		*Normal = Steep > 1e-9 ? Out / Steep : FVector::UpVector;
		*Deep = Steep > 1e-9 ? FMath::Min((1.0 - Full) / Steep, 45.0) : 45.0;
	}
	return true;
}

/**
 * The car against places spread over the piece, so that a long one that lies across the bonnet meets it with its middle. True when it touches. bLies: the piece is on the ground, where the bumper's lower
 * edge pushes it along for a moment and then goes over it: a car would shove every rail before it for as long as it drives.
 */
bool FGlpRoadside::MeetCar(FPiece& Piece, bool bLies, const FTransform& Car, const FVector& Going, const FVector& Turning)
{
	const FVector Size = Piece.High - Piece.Low, To = Car.InverseTransformPositionNoScale(Piece.Centre);
	if (FVector::DistSquared(To, Hulls[0].Middle) > FMath::Square(Hulls[0].Half.Y + 120.0 + 0.6 * Size.X))
	{
		return false;
	}
	const double Over = bLies ? FMath::Min(Piece.Carried / 0.25, 1.0) : 0.0;
	const bool bFlat = Size.Y > 3.0 * Size.Z && Size.Y > 30.0;
	const double Thick = 0.5 * (bFlat ? Size.Z : FMath::Min(Size.Y, Size.Z));
	const int32 Long = Size.X < 15.0 ? 1 : FMath::Clamp(FMath::CeilToInt32(Size.X / 24.0) + 1, 2, 16), Wide = bFlat ? FMath::Clamp(FMath::CeilToInt32(Size.Y / 28.0) + 1, 2, 6) : 1;
	const FQuat Its = Car.GetRotation(), Turn = Its.Inverse() * Piece.Turn;
	const FVector X = Turn.GetAxisX(), Y = Turn.GetAxisY(), Base = To + Turn.GetAxisZ() * (0.5 * (Piece.Low.Z + Piece.High.Z));
	double Deepest = 0.0;
	FVector Out = FVector::ZeroVector;
	for (int32 i = 0; i < Long * Wide; i++)
	{
		const double Along = Long > 1 ? FMath::Lerp(Piece.Low.X, Piece.High.X, (i % Long) / (Long - 1.0)) : 0.5 * (Piece.Low.X + Piece.High.X);
		const double Across = Wide > 1 ? FMath::Lerp(Piece.Low.Y, Piece.High.Y, (i / Long) / (Wide - 1.0)) : 0.5 * (Piece.Low.Y + Piece.High.Y);
		const FVector Local = Base + X * Along + Y * Across;
		for (int32 Hull = 0; Hull < 2; Hull++)
		{
			FVector Normal;
			double Deep = 0.0;
			if (!Inside(Local, Thick, Hull, &Normal, &Deep))
			{
				continue;
			}
			if (Normal.Z < 0.0 || (Over > 0.0 && Hull == 0 && Local.Z < Hulls[0].Middle.Z + 0.3 * Hulls[0].Half.Z))
			{
				Normal.Z = 0.0;
				const double Level = Normal.Size();
				if (Level < 0.35)
				{
					continue;      // right under the floor nobody sees it
				}
				Normal = (Normal / Level * (1.0 - Over) - FVector(0.0, 0.0, Over)).GetSafeNormal();
			}
			const FVector World = Its.RotateVector(Normal), Arm = Its.RotateVector(Local - To);
			Hit(Piece, Arm, World, Going + FVector::CrossProduct(Turning, Its.RotateVector(Local)), 0.12, 0.3);
			if (Deep > Deepest)
			{
				Deepest = Deep;
				Out = World;
			}
		}
	}
	Piece.Centre += Out * (Deepest * 0.6);
	return Deepest > 0.0;
}

/**
 * A letter box on its post or a gate with its chain lies truly on one side alone, the one it was modelled lying on: on the other its box touches the ground and it does not. A little more or less spin
 * in the air, which nobody misses, has it come down with that side below.
 */
void FGlpRoadside::Steer(FPiece& Piece, double H)
{
	const double Over = FMath::Max(Piece.Centre.Z - Piece.Ground, 0.0), Rises = Piece.Velocity.Z;
	const double Until = (Rises + FMath::Sqrt(FMath::Max(FMath::Square(Rises) + 2.0 * GlpRoadsideTune::Gravity * Over, 0.0))) / GlpRoadsideTune::Gravity;
	if (Until < 0.06)
	{
		return;
	}
	const double Turns = Piece.Spin.Size();
	const FVector Up = (Turns > 1e-4 ? FQuat(Piece.Spin / Turns, Turns * Until) * Piece.Turn : Piece.Turn).GetAxisZ();
	const FVector Across = FVector::CrossProduct(Up, Piece.Normal);
	const double Wrong = FMath::Atan2(Across.Size(), Up | Piece.Normal);
	Piece.Spin += Across.GetSafeNormal(UE_SMALL_NUMBER, Piece.Turn.GetAxisX()) * (Wrong / Until * FMath::Min(H / 0.05, 1.0));
}

void FGlpRoadside::Move(FPiece& Piece, double H, const FTransform& Car, const FVector& Going, const FVector& Turning)
{
	using namespace GlpRoadsideTune;
	if (Piece.Waits > 0.f)
	{
		Piece.Waits -= static_cast<float>(H);
		return;
	}
	Piece.Age += static_cast<float>(H);
	if (Piece.Way == EWay::Stands)
	{
		Piece.bRests = true;
		return;
	}
	if (Piece.Way == EWay::Falls)
	{
		// The bumper takes it down as fast as the car goes. Bent plastic springs up a little behind it.
		Piece.Swing -= 55.0 * H;
		Piece.Angle += Piece.Swing * H;
		if (Piece.Angle <= 0.0)
		{
			Piece.Angle = 0.0;
			Piece.Swing = Piece.Swing < -1.6 ? FMath::Min(-0.22 * Piece.Swing, 4.2) : 0.0;
			Piece.bRests = Piece.Swing == 0.0;
		}
		return;
	}
	if (Piece.Way == EWay::Slackens)
	{
		constexpr double Drops = 0.42;      // s from the height of the strands
		Piece.Angle = Piece.Swing * FMath::Max(1.0 - FMath::Square(Piece.Age / Drops), 0.0);
		Piece.Velocity *= FMath::Exp(-H / 0.22);
		Piece.Spin *= FMath::Exp(-H / 0.3);
		Piece.Centre += Piece.Velocity * H;
		Piece.Turn = FQuat(FVector::UpVector, Piece.Spin.Z * H) * Piece.Turn;
		if (FVector::DistSquared2D(Piece.Centre, Piece.Asked) > FMath::Square(25.0))
		{
			AskGround(Piece);
		}
		Piece.Centre.Z = Piece.Ground - Sunk;
		Piece.bRests = Piece.Age > 1.f;
		return;
	}
	Piece.Velocity.Z -= Gravity * H;
	Piece.Velocity *= 1.0 / (1.0 + Piece.Drag * Piece.Velocity.Size() * H);
	Piece.Centre += Piece.Velocity * H;
	const double Turns = Piece.Spin.Size();
	if (Turns > 1e-4)
	{
		Piece.Turn = (FQuat(Piece.Spin / Turns, Turns * H) * Piece.Turn).GetNormalized();
	}
	Piece.Spin *= 1.0 / (1.0 + (0.12 + 0.35 * Piece.Drag * Turns * (Piece.High.X - Piece.Low.X)) * H);
	const FVector Long = Piece.Turn.GetAxisX();
	// High up the ground's shape is of no matter yet.
	const double Far = Piece.Centre.Z - Piece.Ground > 250.0 ? 150.0 : 25.0;
	if (FVector::DistSquared2D(Piece.Centre, Piece.Asked) > Far * Far || (Piece.High.X > 40.0 && FMath::Abs(Long.X * Piece.AskedAlong.X + Long.Y * Piece.AskedAlong.Y) < 0.94 * FVector2D(Long.X, Long.Y).Size()))
	{
		AskGround(Piece);
	}
	const bool bLies = MeetGround(Piece);
	// What the bumper shoves along hops over the ground and touches it now and then only: low is enough.
	const bool bLow = bLies || Piece.Centre.Z - Piece.Ground < 40.0;
	if (MeetCar(Piece, bLow, Car, Going, Turning))
	{
		Piece.Touched = Piece.Age;
	}
	if (Piece.Touched >= 0.f && Piece.Age - Piece.Touched < 0.15f)
	{
		// What stands trembling on the bonnet is off it in every other step, and with the car all the same. Not all of them go at once.
		Piece.Carried += static_cast<float>(H);
		if (const float Bears = (Parts[Piece.Part].Mass < 15.0 ? 0.35f : 0.5f) * (0.8f + 0.1f * (Piece.Part % 5)); Piece.Carried > Bears && !bLow)
		{
			// Long enough on the bonnet or the roof: the wind gets under it, a letter box sooner than a rail, and it goes off behind, to the side it lies on. If it comes down on the car once more, it stays there for less.
			const FVector Aside = Car.GetRotation().GetAxisX(), Behind = Car.GetRotation().GetAxisY();
			Piece.Velocity += Aside * (((Piece.Centre - Car.GetLocation()) | Aside) < 0.0 ? -220.0 : 220.0) + Behind * (0.3 * Going.Size()) + FVector(0.0, 0.0, 320.0);
			Piece.Carried = 0.6f * Bears;
			Piece.Touched = -1.f;
		}
	}
	else if (!bLies && Parts[Piece.Part].bOneWay)
	{
		Steer(Piece, H);
	}
	// By the speed of its ends: a turn that is nothing to a splinter swings a rail's by a metre a second.
	const FVector Rolls = Piece.Turn.UnrotateVector(Piece.Spin).GetAbs(), Half = 0.5 * (Piece.High - Piece.Low);
	const double Tips = Rolls.X * FMath::Max(Half.Y, Half.Z) + Rolls.Y * FMath::Max(Half.X, Half.Z) + Rolls.Z * FMath::Max(Half.X, Half.Y);
	Piece.Still = bLies && Piece.Velocity.SizeSquared() < 150.0 && Tips < 20.0 ? Piece.Still + static_cast<float>(H) : 0.f;
	// Something that rocks for ever, on a slope or against the car, is stopped: it would be paid for until the credit ends.
	Piece.bRests = Piece.Still > 0.3f || Piece.Age > 15.f;
}

/** Where the renderer has it: Ahead s further on than its own time stands. */
void FGlpRoadside::Draw(FPiece& Piece, double Ahead)
{
	UStaticMeshComponent* Mesh = Pool.IsValidIndex(Piece.Slot) ? Pool[Piece.Slot].Mesh.Get() : nullptr;
	if (!Mesh)
	{
		return;
	}
	FTransform At(Piece.Turn, Piece.Centre, Piece.Scale);
	if (Piece.Way == EWay::Flies && !Piece.bRests && Piece.Waits <= 0.f)
	{
		At.SetLocation(Piece.Centre + Piece.Velocity * Ahead);
		if (const double Turns = Piece.Spin.Size(); Turns > 1e-4)
		{
			At.SetRotation(FQuat(Piece.Spin / Turns, Turns * Ahead) * Piece.Turn);
		}
	}
	else if (Piece.Way == EWay::Falls)
	{
		At.SetRotation(FQuat(FVector::CrossProduct(Piece.Turn.GetAxisX(), Piece.Turn.GetAxisZ()), Piece.Angle) * Piece.Turn);
	}
	else if (Piece.Way == EWay::Slackens)
	{
		At.SetScale3D(Piece.Scale * FVector(1.0, 1.0, 1.0 + Piece.Angle));
	}
	Mesh->SetWorldTransform(At);
	if (!Mesh->GetVisibleFlag())
	{
		Mesh->SetVisibility(true);
	}
}

/** When in the frame the car came to the thing, as a share of it: the simulation says only that it did, and a frame at speed is a metre long. */
float FGlpRoadside::TouchedAt(const FBroken& One, const FTransform& Was, const FTransform& Now) const
{
	const FHull& Body = Hulls[0];
	for (int32 i = 0; i <= 12; i++)
	{
		const float Share = i / 12.f;
		const FTransform At(FQuat::Slerp(Was.GetRotation(), Now.GetRotation(), Share), FMath::Lerp(Was.GetLocation(), Now.GetLocation(), static_cast<double>(Share)));
		const FVector Local = At.InverseTransformPositionNoScale(One.At) - Body.Middle;
		if (FMath::Abs(Local.X) < Body.Half.X + 15.0 && FMath::Abs(Local.Y) < Body.Half.Y + 5.0)
		{
			return Share;
		}
	}
	return 0.5f;
}

void FGlpRoadside::Tick(float Passes, double Moment, const FCar& Car)
{
	using namespace GlpRoadsideTune;
	CSV_SCOPED_TIMING_STAT(GlpRoadside, Tick);
	Photograph(Passes);
	const bool bLong = Passes > LongestFrame;
	Passes = FMath::Min(Passes, static_cast<float>(LongestFrame));
	Clock += Passes;
	if (Car.bReplays && (!bReplays || Moment < ReplayAt - 0.5))
	{
		if (bReplays)
		{
			EndReplay();
		}
		BeginReplay(Moment);
	}
	else if (!Car.bReplays && bReplays)
	{
		EndReplay();
	}
	ReplayAt = Moment;
	while (bReplays && Broken.IsValidIndex(Again) && Broken[Again].Time <= Moment)
	{
		Due.Add(Again++);
	}
	const FTransform Now(Car.Pose.GetRotation(), Car.Pose.GetLocation());
	// Put somewhere else, or after a frame that was cut short, it has not driven here: at the speed that would take it would bat everything into the sky.
	const bool bKnown = bCarKnown && !bLong && FVector::DistSquared(Now.GetLocation(), CarWas.GetLocation()) < FMath::Square(FMath::Max(400.0, 12000.0 * Passes));
	const FTransform Was = bKnown ? CarWas : Now;
	CarWas = Now;
	bCarKnown = true;
	if (Car.Body.IsValid)
	{
		// The lower half up to the windscreen's foot, and the cabin over it from there to shortly before the tail. Always: a crash asks for them too (InCar, InCabin).
		const FBox& Body = Car.Body;
		const double Wide = 0.5 * Body.GetSize().X, Long = Body.GetSize().Y;
		Hulls[0].Half = FVector(0.98 * Wide, 0.5 * Long, 0.5 * (Car.Cowl.Z + 8.0 - Body.Min.Z));
		Hulls[0].Middle = FVector(Body.GetCenter().X, Body.GetCenter().Y, Body.Min.Z + Hulls[0].Half.Z);
		const double Front = Car.Cowl.Y - 22.0, Back = Body.Max.Y - 0.10 * Long, Foot = Car.Cowl.Z - 45.0;
		Hulls[1].Half = FVector(0.86 * Wide, 0.5 * (Back - Front), 0.5 * (Body.Max.Z + 4.0 - Foot));
		Hulls[1].Middle = FVector(Body.GetCenter().X, 0.5 * (Front + Back), Foot + Hulls[1].Half.Z);
	}
	if (!bMoving && Due.IsEmpty())
	{
		Owed = 0.0;
		CSV_CUSTOM_STAT(GlpRoadside, Flying, 0, ECsvCustomStatOp::Set);
		return;
	}
	const TArray<int32> Blows = MoveTemp(Due);
	Due.Reset();
	for (const int32 Cause : Blows)
	{
		const float Share = TouchedAt(Broken[Cause], Was, Now);
		if (!bReplays)
		{
			Broken[Cause].Time -= (1.f - Share) * Passes;
		}
		Strike(Cause, static_cast<float>(Owed) + Share * Passes);
	}
	if (Passes <= 0.f)
	{
		return;
	}
	const FVector Going = (Now.GetLocation() - Was.GetLocation()) / Passes;
	FQuat Turned = Now.GetRotation() * Was.GetRotation().Inverse();
	Turned.EnforceShortestArcWith(FQuat::Identity);
	const FVector Turning = Turned.ToRotationVector() / Passes;
	double Gone = -Owed;      // of this frame, where the pieces' time stands
	Owed += Passes;
	while (Owed >= Step)
	{
		Owed -= Step;
		Gone += Step;
		const double Share = FMath::Clamp(Gone / Passes, 0.0, 1.0);
		const FTransform At(FQuat::Slerp(Was.GetRotation(), Now.GetRotation(), Share), FMath::Lerp(Was.GetLocation(), Now.GetLocation(), Share));
		for (FPiece& Piece : Pieces)
		{
			if (!Piece.bRests && Piece.Slot != INDEX_NONE)
			{
				Move(Piece, Step, At, Going, Turning);
				if (Piece.bRests)
				{
					Draw(Piece, 0.0);
				}
			}
		}
	}
	int32 Flying = 0;
	for (FPiece& Piece : Pieces)
	{
		if (!Piece.bRests && Piece.Slot != INDEX_NONE)
		{
			Flying++;
			Draw(Piece, Owed);
		}
	}
	bMoving = Flying > 0;
	CSV_CUSTOM_STAT(GlpRoadside, Flying, Flying, ECsvCustomStatOp::Set);
}

// ---- the replay ---------------------------------------------------------------------------------------------

/** The road as it was when the replay begins: what broke later stands again, and only what had broken by then lies about. */
void FGlpRoadside::BeginReplay(double From)
{
	bReplays = true;
	auto When = [this](int32 Cause) { return Broken.IsValidIndex(Cause) ? Broken[Cause].Time : 1e18; };
	Kept.Reset();
	KeptEnds.Reset();
	for (const FThing& End : Ends)
	{
		KeptEnds.Add(End.By);
	}
	TArray<FPiece> Then;
	for (FPiece& Piece : Pieces)
	{
		LeaveSlot(Piece);
		Kept.Add(Piece);
		if (When(Piece.Cause) <= From && When(Piece.Left) > From)
		{
			Then.Add(Piece);
		}
	}
	Pieces = MoveTemp(Then);
	for (FPiece& Piece : Pieces)
	{
		Piece.Left = INDEX_NONE;
		Piece.Slot = TakeSlot(Piece.Part);
		Draw(Piece, 0.0);
	}
	for (int32 i = 0; i < Broken.Num(); i++)
	{
		if (Broken[i].Time <= From)
		{
			continue;
		}
		if (Things.IsValidIndex(Broken[i].Thing))
		{
			Show(Things[Broken[i].Thing], INDEX_NONE);
		}
		else
		{
			ShowHorse(Broken[i].Horse, true);
		}
	}
	for (FThing& End : Ends)
	{
		if (End.By != INDEX_NONE && When(End.By) > From)
		{
			Show(End, INDEX_NONE);
		}
	}
	Again = 0;
	while (Broken.IsValidIndex(Again) && Broken[Again].Time <= From)
	{
		Again++;
	}
	Due.Reset();
}

/** The road as the replay found it, whether it was watched to its end or not. */
void FGlpRoadside::EndReplay()
{
	bReplays = false;
	for (FPiece& Piece : Pieces)
	{
		LeaveSlot(Piece);
	}
	Pieces = MoveTemp(Kept);
	Kept.Reset();
	bMoving = false;
	for (FPiece& Piece : Pieces)
	{
		if (Piece.Left == INDEX_NONE)
		{
			Piece.Slot = TakeSlot(Piece.Part);
			Draw(Piece, 0.0);
			bMoving |= !Piece.bRests;
		}
	}
	for (int32 i = 0; i < Broken.Num(); i++)
	{
		if (Things.IsValidIndex(Broken[i].Thing))
		{
			Show(Things[Broken[i].Thing], i);
		}
		else
		{
			ShowHorse(Broken[i].Horse, false);
		}
	}
	for (int32 e = 0; e < Ends.Num() && e < KeptEnds.Num(); e++)
	{
		Show(Ends[e], KeptEnds[e]);
	}
	Due.Reset();
}

// ---- its own checks -----------------------------------------------------------------------------------------

/**
 * On a fence of forty bays, some posts and pieces of plain boxes, set up on level ground away from everything else for as long as the test takes; with the level's own things and pieces beside them
 * where it has any.
 */
int32 FGlpRoadside::SelfTest(AActor* Owner, const FGlpLibrary* Library, TArray<FString>& Failures)
{
	using namespace GlpRoadsideTune;
	int32 Checks = 0;
	auto Check = [&Checks, &Failures](bool bHolds, const FString& What)
	{
		Checks++;
		if (!bHolds)
		{
			Failures.Add(TEXT("roadside: ") + What);
		}
	};
	UWorld* World = Owner ? Owner->GetWorld() : nullptr;
	UStaticMesh* Cube = LoadObject<UStaticMesh>(nullptr, TEXT("/Engine/BasicShapes/Cube.Cube"));
	const glp_session Race = Library ? Library->Create(0, 0) : 0;
	Check(World && Cube && Race, TEXT("a world, a mesh and a session to test in"));
	if (!World || !Cube || !Race)
	{
		return Checks;
	}
	glp_state State{};
	auto Go = [&](float Seconds)
	{
		glp_inputs Hands{};
		Hands.gear = GLP_NO_GEAR_CHANGE;
		Hands.ignition = State.phase == GLP_PHASE_START_ENGINE ? 1 : 0;
		Library->Step(Race, &Hands, Seconds);
		Library->GetState(Race, &State);
	};
	Library->ChooseTransmission(Race, GLP_AUTOMATIC);
	for (int32 i = 0; i < 900 && State.phase != GLP_PHASE_DRIVING; i++)
	{
		Go(1.f / 60.f);
	}
	Check(State.phase == GLP_PHASE_DRIVING, TEXT("a car that drives"));

	// Level ground, 130 m by 80, with nothing on it.
	FGlpRoadside Level(Owner, Library);
	Level.Session = Race;
	Level.Gather();
	TArray<FVector> Taken;
	for (const FThing& Thing : Level.Things)
	{
		Taken.Add(Thing.Foot);
	}
	TArray<glp_prop> Props;
	Props.SetNum(FMath::Max(Library->Props(Race, nullptr, 0), 1));
	Props.SetNum(FMath::Min(Library->Props(Race, Props.GetData(), Props.Num()), Props.Num()));
	int32 Barrier = INDEX_NONE;
	for (int32 i = 0; i < Props.Num(); i++)
	{
		Taken.Add(GlpSpace::SimToUnreal(Props[i].position));
		Barrier = Props[i].kind == GLP_PROP_BARRIER ? i : Barrier;
	}
	constexpr int32 Bays = 40;
	FVector Place = FVector::ZeroVector;
	double Flattest = 1e9;
	for (int32 i = 0; i < 24 * 24; i++)
	{
		const FVector At((i % 24 - 12) * 9000.0, (i / 24 - 12) * 9000.0, 0.0);
		double Steepest = 0.0;
		for (int32 k = 0; k < 27 * 9 && Steepest < Flattest; k++)
		{
			const double X = At.X + (k % 27) * 500.0, Y = At.Y + (k / 27 - 4) * 1000.0;
			Steepest = FMath::Max(Steepest, FMath::Abs(Level.Floor(X + 500.0, Y) - Level.Floor(X, Y)));
		}
		if (Steepest < Flattest && !Taken.ContainsByPredicate([&At](const FVector& Other) { return Other.X > At.X - 3500.0 && Other.X < At.X + 16500.0 && FMath::Abs(Other.Y - At.Y) < 5000.0; }))
		{
			Flattest = Steepest;
			Place = At;
		}
	}
	Check(Flattest < 60.0, FString::Printf(TEXT("level ground to test on (%.0f cm in five metres)"), Flattest));
	auto Ground = [&Level](double X, double Y) { return FVector(X, Y, Level.Floor(X, Y)); };

	TArray<AActor*> Made;
	auto Stand = [&](const TCHAR* Tag, const TArray<FTransform>& Where)
	{
		AActor* Actor = World->SpawnActor<AActor>();
		UInstancedStaticMeshComponent* Many = NewObject<UInstancedStaticMeshComponent>(Actor);
		Many->SetStaticMesh(Cube);
		Actor->SetRootComponent(Many);
		Many->RegisterComponent();
		Many->AddInstances(Where, false, true);
		Actor->Tags.Add(Tag);
		Made.Add(Actor);
		return Many;
	};
	TArray<FTransform> Line, Posts;
	for (int32 i = 0; i < Bays; i++)
	{
		Line.Emplace(FQuat::Identity, Ground(Place.X + i * BayLong, Place.Y));
	}
	for (int32 i = 0; i < 5; i++)
	{
		Posts.Emplace(FQuat::Identity, Ground(Place.X + i * 2000.0, Place.Y + 3000.0));
	}
	const UInstancedStaticMeshComponent* Fence = Stand(TEXT("GLP.Roadside.RailFence"), Line);
	const UInstancedStaticMeshComponent* Markers = Stand(TEXT("GLP.Roadside.Marker"), Posts);
	Stand(TEXT("GLP.Roadside.RailFenceEnd"), { FTransform(Ground(Place.X + Bays * BayLong, Place.Y)) });
	Stand(TEXT("GLP.Roadside.WireFence"), { FTransform(Ground(Place.X, Place.Y - 2500.0)), FTransform(Ground(Place.X + BayLong, Place.Y - 2500.0)) });
	Stand(TEXT("GLP.Roadside.Mailbox"), { FTransform(Ground(Place.X + 4000.0, Place.Y - 2500.0)) });
	Stand(TEXT("GLP.Roadside.Gate"), { FTransform(Ground(Place.X + 7000.0, Place.Y - 2500.0)) });
	if (Barrier != INDEX_NONE)
	{
		Stand(TEXT("GLP.Roadside.Sawhorse"), { FTransform::Identity })->GetOwner()->SetActorLocation(GlpSpace::SimToUnreal(Props[Barrier].position));
	}
	if (Level.Parts.IsEmpty())
	{
		struct FBoard { const TCHAR* Name; FVector Size, Stood; bool bUpright; };
		const FBoard Boards[] = { { TEXT("rail_1"), { 320.0, 12.0, 10.0 }, { 150.0, 0.0, 121.0 }, false }, { TEXT("rail_2"), { 320.0, 12.0, 10.0 }, { 150.0, -48.0, 35.0 }, false }, { TEXT("rail_3"), { 320.0, 12.0, 10.0 }, { 150.0, 40.0, 48.0 }, false },
			{ TEXT("rail_half_1"), { 160.0, 12.0, 10.0 }, { 70.0, -34.0, 59.0 }, false }, { TEXT("rail_half_2"), { 160.0, 12.0, 10.0 }, { 230.0, -34.0, 59.0 }, false }, { TEXT("rail_half_3"), { 160.0, 12.0, 10.0 }, { 70.0, -18.5, 84.5 }, false },
			{ TEXT("rail_half_4"), { 160.0, 12.0, 10.0 }, { 230.0, -18.5, 84.5 }, false }, { TEXT("buck_1"), { 150.0, 110.0, 12.0 }, { 0.0, 0.0, 72.0 }, true }, { TEXT("splinter_1"), { 22.0, 3.0, 1.2 }, FVector::ZeroVector, false },
			{ TEXT("splinter_2"), { 14.0, 2.0, 1.0 }, FVector::ZeroVector, false }, { TEXT("wire_post_1"), { 120.0, 11.0, 11.0 }, { 0.0, 0.0, 75.0 }, true }, { TEXT("wire_stub_1"), { 11.0, 11.0, 24.0 }, FVector::ZeroVector, false },
			{ TEXT("wire_loose_1"), { 300.0, 80.0, 8.0 }, { 150.0, 0.0, 0.0 }, false }, { TEXT("marker_flat_white_1"), { 120.0, 10.0, 6.0 }, FVector::ZeroVector, false }, { TEXT("marker_flat_amber_1"), { 120.0, 10.0, 6.0 }, FVector::ZeroVector, false },
			{ TEXT("box_loose_1"), { 130.0, 24.0, 20.0 }, { 0.0, 0.0, 85.0 }, true }, { TEXT("box_stub"), { 10.0, 10.0, 30.0 }, FVector::ZeroVector, false }, { TEXT("gate_loose_wood"), { 330.0, 120.0, 6.0 }, { 165.0, 0.0, 75.0 }, true },
			{ TEXT("sawhorse_rail"), { 220.0, 9.0, 2.0 }, { 0.0, 0.0, 43.0 }, false }, { TEXT("sawhorse_board_1"), { 240.0, 20.0, 3.0 }, { 0.0, 0.0, 90.0 }, false }, { TEXT("sawhorse_leg"), { 110.0, 60.0, 5.0 }, { 100.0, 0.0, 55.0 }, true } };
		for (const FBoard& Board : Boards)
		{
			AActor* Actor = World->SpawnActor<AActor>();
			UStaticMeshComponent* Mesh = NewObject<UStaticMeshComponent>(Actor);
			Mesh->SetStaticMesh(Cube);
			Mesh->SetMobility(EComponentMobility::Movable);
			Actor->SetRootComponent(Mesh);
			Mesh->SetRelativeScale3D(Board.Size * 0.01);
			Mesh->RegisterComponent();
			Actor->SetActorHiddenInGame(true);
			const double Turned = Board.bUpright ? UE_HALF_SQRT_2 : 0.0;
			Actor->Tags = { *(FString(TEXT("GLP.Part.")) + Board.Name), *FString::Printf(TEXT("GLP.PartStood=%.2f,%.2f,%.2f,0,%.6f,0,%.6f"), Board.Stood.X, Board.Stood.Y, Board.Stood.Z, -Turned, Board.bUpright ? Turned : 1.0) };
			Made.Add(Actor);
		}
	}
	{
		FGlpRoadside Test(Owner, Library);
		Test.Begin(Race);
		auto Mine = [&Test](const UStaticMeshComponent* Mesh, int32 Index) { return Test.Things.IndexOfByPredicate([&](const FThing& Thing) { return Test.Rows[Thing.Rows].Mesh == Mesh && Thing.Index == Index; }); };
		auto Shown = [&Test](const FThing& Thing)
		{
			const UStaticMeshComponent* Mesh = Test.Rows[Thing.Rows].Mesh.Get();
			FTransform At;
			return Test.Rows[Thing.Rows].bRows ? CastChecked<UInstancedStaticMeshComponent>(Mesh)->GetInstanceTransform(Thing.Index, At) && At.GetScale3D().GetMin() > 0.0 : Mesh->GetVisibleFlag();
		};
		auto Standing = [&Test, &Shown]() { return Algo::CountIf(Test.Things, [&Shown](const FThing& Thing) { return Shown(Thing); }); };
		auto Used = [&Test]() { return static_cast<int32>(Algo::CountIf(Test.Pool, [](const FSlot& Slot) { return Slot.bUsed; })); };
		const int32 All = Test.Things.Num();
		Check(All >= Bays + 9 && Library->Roadside(Race, nullptr, 0) == All, FString::Printf(TEXT("%d things found, %d in the simulation"), All, Library->Roadside(Race, nullptr, 0)));
		Check(Standing() == All && Test.Pieces.IsEmpty(), TEXT("everything stands at the start of a credit"));
		const int32 Bay = Mine(Fence, Bays / 2), Last = Mine(Fence, Bays - 1);
		Check(Bay != INDEX_NONE && Test.Things[Bay].Before == Mine(Fence, Bays / 2 - 1) && Test.Things[Bay].After == Mine(Fence, Bays / 2 + 1), TEXT("a bay knows its neighbours"));
		Check(Last != INDEX_NONE && Test.Things[Last].After == INDEX_NONE && Test.Things[Last].Ends[1] != INDEX_NONE, TEXT("a fence's last bay knows its end piece"));

		FCar Car;
		Car.Body = FBox(FVector(-88.0, -215.0, -48.0), FVector(88.0, 205.0, 82.0));
		Car.Cowl = FVector(0.0, -55.0, 42.0);
		double Moment = 0.0;
		auto Drive = [&](float Seconds, float Frame, TFunctionRef<bool()> Until)
		{
			for (float Gone = 0.f; Gone < Seconds && !Until(); Gone += Frame)
			{
				Go(Frame);
				Moment += Frame;
				Test.Watch(State, Moment);
				Car.Pose = FTransform(GlpSpace::SimRotation(State.orientation), GlpSpace::SimToUnreal(State.position));
				Test.Tick(Frame, Moment, Car);
			}
		};

		// Driven into with the simulation's own car.
		FTest Plan;
		Check(Test.PlaceCar(Plan, State, Plan.Speed), TEXT("the car is put before a fence that it can run up to"));
		Library->GetState(Race, &State);
		Check(FMath::Abs(State.speed - Plan.Speed) < 1.f, FString::Printf(TEXT("it rolls at %.1f m/s"), State.speed));
		Drive(3.f, 1.f / 60.f, [&Test]() { return !Test.Broken.IsEmpty(); });
		const int32 Gone = Test.Broken.Num();
		Check(Gone > 0 && Gone < 4 && Standing() == All - Gone && Test.Broken[0].Thing != INDEX_NONE && !Shown(Test.Things[Test.Broken[0].Thing]), FString::Printf(TEXT("the bays that were struck are gone, and no others: %d struck, %d of %d stand"), Gone, Standing(), All));
		const int32 Freed = Test.Pieces.Num();
		Check(Freed >= 6 && Used() == Freed, FString::Printf(TEXT("their pieces are let go: %d, %d shown"), Freed, Used()));
		FGlpCrashHeard Heard;
		Test.TakeSound(Heard);
		FVector3f Push = FVector3f::ZeroVector;
		float Throw = 0.f;
		Check(Heard.Count > 0 && Heard.Once[0].What == FGlpCrashHeard::Wood && Test.TakeJolt(Push, Throw) && Push.Z < -0.8f && !Test.TakeJolt(Push, Throw), FString::Printf(TEXT("it is heard once and thrown forward once (%d sounds, the head towards %.2f)"), Heard.Count, Push.Z));
		// A splinter may start in the body, when the nose has passed the break before the picture shows it: what counts is that nothing stays in there.
		TArray<int32> Within;
		int32 Longest = 0;
		Drive(16.f, 1.f / 60.f, [&]()
		{
			Within.SetNumZeroed(Test.Pieces.Num());
			for (int32 i = 0; i < Test.Pieces.Num(); i++)
			{
				const FPiece& Piece = Test.Pieces[i];
				FVector Way;
				double Deep = 0.0;
				const bool bDeep = Piece.Way == EWay::Flies && !Piece.bRests && Test.Inside(Car.Pose.InverseTransformPositionNoScale(Piece.Centre), 0.0, 0, &Way, &Deep) && Deep > 25.0;
				Within[i] = bDeep ? Within[i] + 1 : 0;
				Longest = FMath::Max(Longest, Within[i]);
			}
			return !Test.bMoving;
		});
		Check(Longest < 7, FString::Printf(TEXT("no piece's middle stays deeper than a hand's length in the car (%d pictures)"), Longest));
		Check(!Test.bMoving, TEXT("in sixteen seconds all of it lies still"));
		double Low = 1e9, High = -1e9;
		for (const FPiece& Piece : Test.Pieces)
		{
			if (Piece.Way != EWay::Flies)
			{
				continue;
			}
			double Lowest = 1e9;
			for (int32 Corner = 0; Corner < 8; Corner++)
			{
				const FVector At = Piece.Centre + Piece.Turn.RotateVector(FVector(Corner & 1 ? Piece.High.X : Piece.Low.X, Corner & 2 ? Piece.High.Y : Piece.Low.Y, Corner & 4 ? Piece.High.Z : Piece.Low.Z));
				Lowest = FMath::Min(Lowest, (At - FVector(Piece.Centre.X, Piece.Centre.Y, Piece.Ground)) | Piece.Normal);
			}
			Low = FMath::Min(Low, Lowest);
			High = FMath::Max(High, Lowest);
		}
		Check(Low > -4.0 && High < 1.0, FString::Printf(TEXT("they lie on the ground: their lowest corners between %.1f and %.1f cm over it"), Low, High));

		// The same blow from a car on rails, at different rates.
		const FVector Struck = 0.5 * (Test.Things[Bay].Foot + Test.Things[Bay].Far) + FVector(0.0, 0.0, 55.0), Goes(0.0, 2200.0, 0.0);
		double Farthest = 0.0;
		auto Staged = [&](float Frame, float Seconds)
		{
			Test.StandAll();
			FBroken One;
			One.Thing = Bay;
			One.At = Struck;
			One.Velocity = Goes;
			One.Time = 0.2;
			One.Seed = 77;
			for (double Time = Frame; Time < Seconds; Time += Frame)
			{
				if (Time >= 0.2 && Test.Broken.IsEmpty())
				{
					One.Time = Time;
					Test.Due.Add(Test.Broken.Add(One));
				}
				Car.Pose = FTransform(FQuat(FVector::UpVector, UE_DOUBLE_PI), Struck + Goes * (Time - 0.2) - FVector(0.0, 215.0, 0.0));
				Test.Tick(Frame, Time, Car);
			}
			double Far = 0.0;
			for (const FPiece& Piece : Test.Pieces)
			{
				const double Flown = FVector::Dist2D(Piece.Centre, Piece.From) * 0.01;
				Far += Flown / FMath::Max(Test.Pieces.Num(), 1);
				Farthest = FMath::Max(Farthest, Flown);
			}
			return Far;
		};
		const double Slow = Staged(1.f / 20.f, 12.f);
		const int32 SlowPieces = Test.Pieces.Num();
		const double Fast = Staged(1.f / 120.f, 12.f);
		Check(SlowPieces == Test.Pieces.Num() && Slow > 1.0 && FMath::Abs(Slow - Fast) < 0.15 * Fast, FString::Printf(TEXT("the same flight at 20 and at 120 pictures a second: %d pieces %.1f m far, %d pieces %.1f m"), SlowPieces, Slow, Test.Pieces.Num(), Fast));

		Check(Farthest < 70.0 && !Test.bMoving, FString::Printf(TEXT("a car that drives on leaves the pieces behind (one is %.0f m away)"), Farthest));

		// What lies truly on one side alone comes to lie on it.
		const int32 Box = Test.Things.IndexOfByPredicate([](const FThing& Thing) { return Thing.Kind == GLP_ROADSIDE_MAILBOX; }), Gate = Test.Things.IndexOfByPredicate([](const FThing& Thing) { return Thing.Kind == GLP_ROADSIDE_GATE; });
		int32 Lying = 0, Right = 0;
		for (int32 i = 0; i < 40; i++)
		{
			Test.StandAll();
			FBroken One;
			One.Thing = i % 2 ? Box : Gate;
			One.At = 0.5 * (Test.Things[One.Thing].Foot + Test.Things[One.Thing].Far) + FVector(0.0, 0.0, 55.0);
			One.Velocity = Goes * (0.6 + 0.02 * i);
			One.Seed = 1000 + i;
			Test.Due.Add(Test.Broken.Add(One));
			for (double Time = 0.0; Time < 10.0 && (Time == 0.0 || Test.bMoving); Time += 1.0 / 30.0)
			{
				Car.Pose = FTransform(FQuat(FVector::UpVector, UE_DOUBLE_PI), One.At + One.Velocity * Time - FVector(0.0, 215.0, 0.0));
				Test.Tick(1.f / 30.f, Time, Car);
			}
			for (const FPiece& Piece : Test.Pieces)
			{
				if (Test.Parts[Piece.Part].bOneWay)
				{
					Lying++;
					Right += (Piece.Turn.GetAxisZ() | Piece.Normal) > 0.9 ? 1 : 0;
				}
			}
		}
		Check(Lying == 40 && Right >= 32, FString::Printf(TEXT("letter boxes and gates come to lie on the side they were made for: %d of %d"), Right, Lying));
		Staged(1.f / 120.f, 12.f);

		// The replay: it stands again, breaks at its moment, and afterwards lies as it lay.
		const TArray<FPiece> Lay = Test.Pieces;
		Car.bReplays = true;
		Test.Tick(1.f / 60.f, 0.05, Car);
		const bool bStoodAgain = Standing() == All && Test.Pieces.IsEmpty() && Used() == 0;
		for (int32 i = 0; i < 30; i++)
		{
			const double Time = 0.05 + i / 60.0;
			Car.Pose = FTransform(FQuat(FVector::UpVector, UE_DOUBLE_PI), Struck + Goes * (Time - 0.2) - FVector(0.0, 215.0, 0.0));
			Test.Tick(1.f / 60.f, Time, Car);
		}
		Check(bStoodAgain && Standing() == All - 1 && Test.Pieces.Num() == Lay.Num(), TEXT("in the replay it stands, and breaks again"));
		Car.bReplays = false;
		Test.Tick(1.f / 60.f, 12.0, Car);
		double Moved = 0.0;
		for (int32 i = 0; i < FMath::Min(Lay.Num(), Test.Pieces.Num()); i++)
		{
			Moved = FMath::Max(Moved, FVector::Dist(Test.Pieces[i].Centre, Lay[i].Centre) + (Test.Pool.IsValidIndex(Test.Pieces[i].Slot) ? 0.0 : 1e6));
		}
		Check(Test.Pieces.Num() == Lay.Num() && Standing() == All - 1 && Moved < 0.1, FString::Printf(TEXT("after the replay its pieces lie where they lay: %d of %d, %.1f cm off, %d of %d stand"), Test.Pieces.Num(), Lay.Num(), Moved, Standing(), All));

		// The whole fence at once.
		Test.StandAll();
		const double From = FPlatformTime::Seconds();
		int32 Frames = 0, Most = 0;
		for (int32 i = 0; i < 100; i++)
		{
			if (i < Bays)
			{
				FBroken One;
				One.Thing = Mine(Fence, i);
				One.At = Test.Things[One.Thing].Foot + FVector(150.0, 0.0, 55.0);
				One.Velocity = Goes;
				One.Seed = i + 1;
				Test.Due.Add(Test.Broken.Add(One));
			}
			Test.Tick(1.f / 60.f, i / 60.0, Car);
			Frames++;
			Most = FMath::Max(Most, Used());
		}
		const double Cost = (FPlatformTime::Seconds() - From) * 1000.0 / Frames;
		Check(Most <= MostPieces && Test.Pool.Num() <= MostPieces && Most > 100 && Standing() == All - Bays, FString::Printf(TEXT("forty bays broken in a row share %d components"), Most));
		Check(!Shown(Test.Ends[Test.Things[Last].Ends[1]]), TEXT("a fence's end goes with its last bay"));
		{
			// The way of a wreck that the view leads: it ends at a standing bay, not at a broken one nor beside the car.
			const int32 Upright = Test.Things.IndexOfByPredicate([](const FThing& Thing) { return Thing.Kind == GLP_ROADSIDE_WIRE_FENCE && Thing.By == INDEX_NONE; });
			if (Upright != INDEX_NONE)
			{
				const FVector Middle = FVector(GlpRoadsideTune::Told(0.5 * (Test.Things[Upright].Foot + Test.Things[Upright].Far)));
				const FVector Spans = FVector(GlpRoadsideTune::Told(Test.Things[Upright].Far - Test.Things[Upright].Foot)), Lengthwise = FVector(Spans.X, 0.0, Spans.Z).GetSafeNormal(), Square(-Lengthwise.Z, 0.0, Lengthwise.X);
				Check(FMath::Abs(Test.FreeWay(Middle - Square * 9.0, Square, 0.85) - 9.0) < 0.05, TEXT("a wreck's way ends at a standing bay"));
				Check(Test.FreeWay(Middle - Square * 0.95 - Lengthwise * 6.0, Lengthwise, 0.65) > 12.0, TEXT("a bay along its flank is not in a wreck's way"));
				const int32 Was = Test.Things[Upright].By;
				Test.Things[Upright].By = 0;
				Check(FMath::Abs(Test.FreeWay(Middle - Square * 9.0, Square, 0.85) - 9.0) > 0.05, TEXT("a broken bay is not in a wreck's way"));
				Test.Things[Upright].By = Was;
			}
		}
		UE_LOG(LogGlpRoadside, Log, TEXT("self test: forty bays in a row, %d pieces at once, %.2f ms a frame of 1/60 s; a bay's pieces fly %.1f m, at 20 pictures a second %.1f, the farthest %.1f; %d of %d boxes and gates lie the right way up"), Most, Cost, Fast, Slow, Farthest, Right, Lying);

		// A marker post under a wreck, a sawhorse.
		Test.StandAll();
		Check(Test.Press(Markers, 2, Goes, 1.0) && !Test.Press(Fence, 2, Goes, 1.0), TEXT("a wreck lays marker posts flat, and nothing else"));
		for (int32 i = 0; i < 90; i++)
		{
			Test.Tick(1.f / 60.f, 1.0 + i / 60.0, Car);
		}
		Check(Test.Pieces.Num() == 1 && Test.Pieces[0].bRests && Test.Pieces[0].Angle == 0.0 && (Test.Pieces[0].Turn.GetAxisX() | FVector::YAxisVector) > 0.9 && !Shown(Test.Things[Mine(Markers, 2)]), TEXT("the post lies along the blow"));
		if (Barrier != INDEX_NONE)
		{
			glp_state Hit = State;
			Hit.events = 1u << GLP_EVENT_SIGN_HIT;
			Hit.last_soft_hit = Barrier;
			Test.Watch(Hit, 2.6);
			Test.Tick(1.f / 60.f, 2.6, Car);
			Check(Test.Silences(Barrier) && Test.Horses[Barrier]->IsHidden() && Test.Pieces.Num() > 2, TEXT("a sawhorse flies apart"));
		}

		Test.Begin(Race);
		Check(Standing() == All && Test.Pieces.IsEmpty() && Used() == 0 && Test.Broken.IsEmpty() && (Barrier == INDEX_NONE || !Test.Horses[Barrier]->IsHidden()), TEXT("a new credit stands everything up again"));
		TArray<glp_roadside_thing> Told;
		Told.SetNumZeroed(All);
		Library->Roadside(Race, Told.GetData(), All);
		Check(!Told.ContainsByPredicate([](const glp_roadside_thing& One) { return One.broken != 0; }), TEXT("and in the simulation"));
	}
	Library->Destroy(Race);
	for (AActor* Actor : Made)
	{
		Actor->Destroy();
	}
	return Checks;
}
