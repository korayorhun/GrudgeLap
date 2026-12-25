#include "GlpDamage.h"

#include "Async/ParallelFor.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/StaticMesh.h"
#include "Engine/StreamableManager.h"
#include "GameFramework/Actor.h"
#include "GlpCarView.h"
#include "Materials/Material.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "PackedNormal.h"
#include "RenderingThread.h"
#include "RHICommandList.h"
#include "StaticMeshResources.h"

#include <atomic>

DEFINE_LOG_CATEGORY_STATIC(LogGlpDamage, Log, All);

namespace
{
	const FName CrashBodyTag(TEXT("GLP.CrashBody"));
	// The walkers of a car's meshes (a copy for the ghost, the dials, the glass's marks) leave a component with this tag out (FGlpCarView::IsMark).
	const FName CrashMarkTag(TEXT("GLP.Mark"));

	/** 0 at whole numbers, 1 halfway: its corners are the creases. */
	FORCEINLINE float Tri(float X)
	{
		const float F = X - FMath::FloorToFloat(X);
		return 1.f - FMath::Abs(2.f * F - 1.f);
	}

	/** How near Tri is to one of its corners, 1 on it. */
	FORCEINLINE float AtCrease(float X, float Width)
	{
		const float F = X - FMath::FloorToFloat(X);
		return FMath::Max(1.f - FMath::Min3(F, 1.f - F, FMath::Abs(F - 0.5f)) / Width, 0.f);
	}

	FORCEINLINE float Hash(int32 X, int32 Y, int32 Z, uint32 Seed)
	{
		uint32 H = static_cast<uint32>(X) * 374761393u + static_cast<uint32>(Y) * 668265263u + static_cast<uint32>(Z) * 2246822519u + Seed * 3266489917u;
		H = (H ^ (H >> 13)) * 1274126177u;
		H = (H ^ (H >> 16)) * 2654435761u;
		return static_cast<float>(H >> 8) * (1.f / 16777215.f);
	}

	/** Smooth value noise, -1 to 1. */
	FORCEINLINE float CrumpleNoise(const FVector3f& P, uint32 Seed)
	{
		const int32 X = FMath::FloorToInt32(P.X), Y = FMath::FloorToInt32(P.Y), Z = FMath::FloorToInt32(P.Z);
		float A = P.X - X, B = P.Y - Y, C = P.Z - Z;
		A = A * A * (3.f - 2.f * A);
		B = B * B * (3.f - 2.f * B);
		C = C * C * (3.f - 2.f * C);
		auto Row = [X, A, Seed](int32 J, int32 K) { return FMath::Lerp(Hash(X, J, K, Seed), Hash(X + 1, J, K, Seed), A); };
		return FMath::Lerp(FMath::Lerp(Row(Y, Z), Row(Y + 1, Z), B), FMath::Lerp(Row(Y, Z + 1), Row(Y + 1, Z + 1), B), C) * 2.f - 1.f;
	}

	/** The field is worked out in metres, x right, y up, z back; the meshes are in centimetres, x right, y back, z up. */
	FORCEINLINE FVector3f In(const FVector3f& Unreal) { return FVector3f(Unreal.X, Unreal.Z, Unreal.Y) * 0.01f; }
	FORCEINLINE FVector3f Out(const FVector3f& Metres) { return FVector3f(Metres.X, Metres.Z, Metres.Y) * 100.f; }
	FORCEINLINE FVector3f Swapped(const FVector3f& V) { return FVector3f(V.X, V.Z, V.Y); }
}

struct FGlpDamage::FFrame
{
	FVector3f Point, Push, Side, Middle, Half;
	float Depth = 0.f, Wide = 0.f, Drawn = 0.f, Zone = 0.f, Slant = 1.f, Shift = 0.f, Fold = 1.f;
	uint32 Seed = 1;
	EGlpStruck Struck = EGlpStruck::Wall;
};

struct FGlpDamage::FWork
{
	bool bGrows = false;
	float Seconds = 0.f;
};

FGlpDamage::~FGlpDamage()
{
	Leave();
}

FGlpDamage::FFrame FGlpDamage::Frame(const FGlpBlow& Blow, const FBox3f& Body)
{
	FFrame B;
	B.Point = In(Blow.Point);
	B.Push = Swapped(Blow.Push).GetSafeNormal(UE_SMALL_NUMBER, FVector3f(0.f, 0.f, 1.f));
	B.Side = FVector3f::CrossProduct(FVector3f(0.f, 1.f, 0.f), B.Push);
	B.Side = B.Side.SizeSquared() < 0.05f ? FVector3f(1.f, 0.f, 0.f) : B.Side.GetSafeNormal();
	B.Depth = Blow.Depth * 0.01f;
	B.Struck = Blow.Struck;
	B.Seed = Blow.Seed;
	// Half the width of what struck, and how far beside it the sheet is drawn along.
	switch (Blow.Struck)
	{
	case EGlpStruck::Trunk: B.Wide = 0.17f; B.Drawn = 0.42f; break;
	case EGlpStruck::Corner: B.Wide = 0.10f; B.Drawn = 0.30f; break;
	case EGlpStruck::Post: B.Wide = 0.08f; B.Drawn = 0.30f; break;
	case EGlpStruck::Car: B.Wide = 0.80f; B.Drawn = 0.40f; break;
	case EGlpStruck::Cow: B.Wide = 0.35f; B.Drawn = 0.45f; break;
	default: B.Wide = 3.0f; B.Drawn = 0.50f; break;
	}
	if (!Blow.bCrash)
	{
		// A knock marks what it touched, not the whole front.
		B.Wide = FMath::Min(B.Wide, 0.12f + Blow.Speed * 0.02f);
		B.Drawn = FMath::Min(B.Drawn, 0.24f + Blow.Speed * 0.012f);
	}
	B.Zone = FMath::Clamp(1.9f * B.Depth + 0.35f, 0.40f, 1.35f);
	B.Fold = FMath::Clamp(B.Depth / 0.15f, 0.2f, 1.f);
	B.Slant = Blow.Seed & 1 ? 0.9f : -0.9f;
	B.Shift = Hash(static_cast<int32>(Blow.Seed), 5, 9, 77u);
	const FVector3f Low = In(Body.Min), High = In(Body.Max);
	B.Middle = FVector3f(0.f, (Low.Y + High.Y) * 0.5f - 0.12f, (Low.Z + High.Z) * 0.5f);
	B.Half = (High - Low) * 0.5f;
	return B;
}

/**
 * What a blow does to a place of the car (metres): how it moves, how sharply the sheet is creased there and whether what struck scraped it. False where the blow does not reach.
 * The metal before what struck goes along with it, less and less to its sides; behind, it is squeezed over a zone as deep as the blow was hard; and the length lost there goes
 * out of the surface in folds, one large one over the bonnet, hand-wide ones and small facets on them. The folds are triangle waves: sheet steel buckles in flat facets that
 * meet in sharp creases, not in waves.
 */
bool FGlpDamage::Give(const FFrame& B, const FVector3f& P, FVector3f& Move, float* Crease, float* Contact, float* Strain)
{
	Move = FVector3f::ZeroVector;
	const FVector3f D = P - B.Point;
	const float S = D | B.Push, H = D | B.Side, V = D.Y, A = FMath::Abs(H);
	const float Beyond = FMath::Max(A - B.Wide, 0.f) / B.Drawn;
	if (S >= B.Zone || Beyond >= 2.6f)
	{
		return false;
	}
	const float Wob = CrumpleNoise(FVector3f(P.X * 3.1f, P.Y * 2.3f, P.Z * 3.1f) + FVector3f(B.Shift * 31.f), B.Seed);
	float Round = 0.f;
	if (B.Struck == EGlpStruck::Trunk || B.Struck == EGlpStruck::Corner || B.Struck == EGlpStruck::Post)
	{
		Round = A < B.Wide ? B.Wide - FMath::Sqrt(FMath::Max(B.Wide * B.Wide - A * A, 0.f)) : B.Wide;
	}
	const float Beside = FMath::Exp(-FMath::Pow(Beyond, 1.35f)) * (1.f - FMath::SmoothStep(2.0f, 2.6f, Beyond));
	float Tall = 1.f;
	if (B.Struck == EGlpStruck::Car)
	{
		Tall = FMath::Exp(-FMath::Square(FMath::Max(V - 0.28f, 0.f) / 0.30f)) * FMath::Exp(-FMath::Square(FMath::Max(-V - 0.32f, 0.f) / 0.20f));
	}
	else if (B.Struck == EGlpStruck::Cow)
	{
		Tall = FMath::Exp(-FMath::Square(V / 0.6f));
	}
	const float Depth = FMath::Max(B.Depth * Beside * Tall * (1.f + 0.10f * Wob) - FMath::Min(Round, B.Depth) * 0.8f, 0.f);
	const float T = FMath::Clamp(S / B.Zone, 0.f, 1.f);
	const float Left = 1.f - T;
	const float Lost = FMath::Clamp(Depth * 1.5f * FMath::Sqrt(Left) / B.Zone, 0.f, 0.92f);
	const float Ways = FMath::Sqrt(Lost / (1.f - Lost * 0.8f));
	// The way a panel buckles: out of a rounded box, so that nothing jumps at an edge, and square to the push.
	const FVector3f Q = (P - B.Middle) / B.Half;
	auto Fifth = [](float X) { return X * X * X * X * X; };
	FVector3f Way(Fifth(Q.X) / B.Half.X, Fifth(Q.Y) / B.Half.Y, 0.35f * Fifth(Q.Z) / B.Half.Z);
	Way = Way.GetSafeNormal(1e-20f, FVector3f(0.f, 1.f, 0.f));
	Way -= B.Push * (Way | B.Push);
	const float Second = CrumpleNoise(P * 2.2f + FVector3f(11.3f), B.Seed + 3u);
	const float Large = Tri(S / (B.Zone * 0.98f) + 0.10f + 0.16f * A + 0.13f * Wob);
	const float Phase = S / 0.27f + B.Slant * H + 0.35f * Wob + B.Shift;
	const float Fine = (S * 0.8f + H * 0.6f) / 0.115f + 0.5f * Second;
	const float Small = Tri(Fine) + Tri((S * 0.5f - H * 0.9f + V * 0.4f) / 0.145f + 0.5f * Wob) - 1.f;
	const float Top = FMath::Square(FMath::Clamp(Way.Y, 0.f, 1.f));
	Move = B.Push * (Depth * Left * FMath::Sqrt(Left)) + Way * (Ways * B.Fold * (B.Zone * 0.23f * Large * Top + 0.055f * (Tri(Phase) - 0.5f) + 0.016f * Small));
	if (Crease)
	{
		*Crease = FMath::Clamp(Ways * 1.3f * (0.4f + 0.6f * B.Fold), 0.f, 1.f) * FMath::Max(AtCrease(Phase, 0.05f), 0.8f * AtCrease(Fine, 0.10f));
	}
	if (Strain)
	{
		*Strain = FMath::Clamp(Ways * 1.2f * B.Fold, 0.f, 1.f);
	}
	if (Contact)
	{
		// What struck and the skin before it: a hand's breadth deep, no wider than it was.
		*Contact = FMath::Exp(-FMath::Square(FMath::Max(S, 0.f) / 0.05f)) * (1.f - FMath::SmoothStep(B.Wide, B.Wide * 1.25f, A)) * Tall * FMath::Clamp(B.Depth / 0.05f, 0.f, 1.f);
	}
	return true;
}

void FGlpDamage::Bend(const FFrame& B, TArray<FVertex>& Vertices, bool bRigid, const FBox3f& Around, bool& bAny)
{
	const FVector3f Centre = In(Around.GetCenter());
	const FVector3f Half = In(Around.GetExtent()).GetAbs();
	const FVector3f Reach = B.Push.GetAbs();
	if (((Centre - B.Point) | B.Push) - (Half | Reach) > B.Zone)
	{
		return;
	}
	auto Slopes = [&B](const FVector3f& P, const FVector3f& Move, float E, FVector3f J[3])
	{
		for (int32 Axis = 0; Axis < 3; Axis++)
		{
			FVector3f Step = P, There;
			Step[Axis] += E;
			Give(B, Step, There, nullptr, nullptr);
			J[Axis] = (There - Move) / E;
			J[Axis][Axis] += 1.f;
		}
	};
	if (bRigid)
	{
		// A hard small thing (a lamp, a mirror, a plate) is carried along and turned, not bent.
		FVector3f Move, J[3];
		if (!Give(B, Centre, Move, nullptr, nullptr) || Move.SizeSquared() < 1e-7f)
		{
			return;
		}
		Slopes(Centre, Move, 0.08f, J);
		const FVector3f X = J[0].GetSafeNormal(1e-6f, FVector3f(1.f, 0.f, 0.f));
		FVector3f Y = J[1] - X * (J[1] | X);
		Y = Y.GetSafeNormal(1e-6f, FVector3f(0.f, 1.f, 0.f));
		const FVector3f Z = FVector3f::CrossProduct(X, Y);
		auto Turn = [&](const FVector3f& Q) { return X * Q.X + Y * Q.Y + Z * Q.Z; };
		for (FVertex& Vertex : Vertices)
		{
			Vertex.P = Out(Centre + Move + Turn(In(Vertex.P) - Centre));
			Vertex.N = Swapped(Turn(Swapped(Vertex.N)));
			Vertex.T = Swapped(Turn(Swapped(Vertex.T)));
			Vertex.Contact = FMath::Max(Vertex.Contact, 0.3f);
		}
		bAny = true;
		return;
	}
	std::atomic<bool> bMoved{ false };
	ParallelFor(TEXT("GlpBend"), Vertices.Num(), 2048, [&](int32 Index)
	{
		FVertex& Vertex = Vertices[Index];
		const FVector3f P = In(Vertex.P);
		FVector3f Move;
		float Crease = 0.f, Contact = 0.f, Strain = 0.f;
		if (!Give(B, P, Move, &Crease, &Contact, &Strain) || (Move.SizeSquared() < 1e-9f && Contact < 0.01f))
		{
			return;
		}
		FVector3f J[3];
		Slopes(P, Move, 0.004f, J);
		// The normal goes by the cofactors, which stay sane where the sheet is folded over.
		const FVector3f N = Swapped(Vertex.N), T = Swapped(Vertex.T);
		const FVector3f Normal = FVector3f::CrossProduct(J[1], J[2]) * N.X + FVector3f::CrossProduct(J[2], J[0]) * N.Y + FVector3f::CrossProduct(J[0], J[1]) * N.Z;
		const FVector3f Along = J[0] * T.X + J[1] * T.Y + J[2] * T.Z;
		Vertex.P = Out(P + Move);
		Vertex.N = Swapped(Normal.GetSafeNormal(1e-12f, N));
		Vertex.T = Swapped(Along);
		Vertex.T = (Vertex.T - Vertex.N * (Vertex.T | Vertex.N)).GetSafeNormal(1e-12f, FVector3f(1.f, 0.f, 0.f));
		Vertex.Crease = FMath::Max(Vertex.Crease, Crease);
		Vertex.Contact = FMath::Max(Vertex.Contact, Contact);
		Vertex.Strain = FMath::Max(Vertex.Strain, Strain);
		bMoved.store(true, std::memory_order_relaxed);
	});
	bAny |= bMoved.load();
}

void FGlpDamage::TakeCar(FGlpCarView* InCar)
{
	if (InCar == Car && Root.IsValid())
	{
		Stand({});
		return;
	}
	Leave();
	Car = InCar;
	Root = Car ? Car->Root() : nullptr;
	if (!Root.IsValid())
	{
		return;
	}
	for (const FName& Tag : Root->Tags)
	{
		// GLP.Crash=<folder>|<mesh>,<mesh>,…
		FString Text = Tag.ToString(), List;
		if (Text.RemoveFromStart(TEXT("GLP.Crash=")) && Text.Split(TEXT("|"), &Folder, &List))
		{
			List.ParseIntoArray(Names, TEXT(","));
		}
	}
	for (AActor* Actor : Car->FindAll(*CrashBodyTag.ToString()))
	{
		TArray<UStaticMeshComponent*> Meshes;
		Actor->GetComponents<UStaticMeshComponent>(Meshes);
		for (UStaticMeshComponent* Mesh : Meshes)
		{
			if (!FGlpCarView::IsMark(Mesh))
			{
				Own.Add(Mesh);
			}
		}
	}
	Box = FBox3f(Car->BodyBox());
	if (Names.IsEmpty() || Own.IsEmpty())
	{
		UE_LOG(LogGlpDamage, Log, TEXT("%s has no crash file in this level (%d meshes named, %d actors marked): its body stays whole"), *Root->GetName(), Names.Num(), Own.Num());
		return;
	}
	TArray<FSoftObjectPath> Wanted;
	for (const FString& Name : Names)
	{
		Wanted.Add(FSoftObjectPath(FString::Printf(TEXT("%s/%s.%s"), *Folder, *Name, *Name)));
	}
	for (const TCHAR* Material : { TEXT("M_HurtPaintSolid"), TEXT("M_HurtPaintTextured"), TEXT("M_CrackedGlass") })
	{
		Wanted.Add(FSoftObjectPath(FString::Printf(TEXT("/Game/World/Crash/Materials/%s.%s"), Material, Material)));
	}
	static FStreamableManager Manager;
	Fetching = Manager.RequestAsyncLoad(Wanted, FStreamableDelegate::CreateRaw(this, &FGlpDamage::Fetched));
}

void FGlpDamage::Fetched()
{
	AActor* Actor = Root.Get();
	if (!Actor || !Pieces.IsEmpty())
	{
		return;
	}
	auto Material = [](const TCHAR* Name) { return FindObject<UMaterialInterface>(nullptr, *FString::Printf(TEXT("/Game/World/Crash/Materials/%s.%s"), Name, Name)); };
	HurtSolid.Reset(Material(TEXT("M_HurtPaintSolid")));
	HurtTextured.Reset(Material(TEXT("M_HurtPaintTextured")));
	CrackedGlass.Reset(Material(TEXT("M_CrackedGlass")));
	for (const FString& Name : Names)
	{
		UStaticMesh* Mesh = FindObject<UStaticMesh>(nullptr, *FString::Printf(TEXT("%s/%s.%s"), *Folder, *Name, *Name));
		if (!Mesh || !Mesh->GetRenderData() || Mesh->GetRenderData()->LODResources.IsEmpty())
		{
			UE_LOG(LogGlpDamage, Warning, TEXT("the crash mesh %s/%s is missing"), *Folder, *Name);
			continue;
		}
		const FStaticMeshLODResources& Lod = Mesh->GetRenderData()->LODResources[0];
		const FPositionVertexBuffer& Positions = Lod.VertexBuffers.PositionVertexBuffer;
		const FStaticMeshVertexBuffer& Frames = Lod.VertexBuffers.StaticMeshVertexBuffer;
		const int32 Count = Positions.GetNumVertices();
		if (!Positions.GetVertexData() || !Frames.GetTangentData() || Count == 0)
		{
			UE_LOG(LogGlpDamage, Warning, TEXT("the crash mesh %s cannot be read on the processor (its CPU access is off)"), *Name);
			continue;
		}
		TUniquePtr<FPiece> Piece = MakeUnique<FPiece>();
		Piece->Name = Name;
		Piece->Mesh.Reset(Mesh);
		Piece->bPart = Name.StartsWith(TEXT("part_"));
		Piece->bPane = Name.StartsWith(TEXT("pane_"));
		Piece->Rest.SetNumUninitialized(Count);
		Piece->Colour.SetNumUninitialized(Count);
		Piece->Hand.SetNumUninitialized(Count);
		Piece->Skin.SetNumZeroed(Count);
		const FColorVertexBuffer& Colours = Lod.VertexBuffers.ColorVertexBuffer;
		const bool bColours = static_cast<int32>(Colours.GetNumVertices()) == Count && Colours.GetVertexData();
		for (int32 i = 0; i < Count; i++)
		{
			FVertex& Vertex = Piece->Rest[i];
			const FVector4f Normal = Frames.VertexTangentZ(i);
			Vertex.P = Positions.VertexPosition(i);
			Vertex.N = FVector3f(Normal);
			Vertex.T = FVector3f(Frames.VertexTangentX(i));
			Vertex.Crease = Vertex.Contact = Vertex.Strain = 0.f;
			Piece->Hand[i] = Normal.W < 0.f ? -1 : 1;
			Piece->Colour[i] = bColours ? Colours.VertexColor(i) : FColor::White;
			Piece->Box += Vertex.P;
		}
		Piece->From = Piece->Rest;
		Piece->To = Piece->Rest;
		if (!bColours)
		{
			UE_LOG(LogGlpDamage, Warning, TEXT("the crash mesh %s has no vertex colours: its paint will not show what it took"), *Name);
		}
		UStaticMeshComponent* Shown = NewObject<UStaticMeshComponent>(Actor, *FString::Printf(TEXT("Crash_%s"), *Name));
		Shown->SetStaticMesh(Mesh);
		Shown->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		Shown->ComponentTags.Add(CrashMarkTag);
		Shown->SetVisibility(false);
		Shown->BoundsScale = 1.3f;                          // the folds stand out of the box the mesh was made with
		Shown->ShadowCacheInvalidationBehavior = EShadowCacheInvalidationBehavior::Always;
		Shown->bVisibleInRayTracing = false;                // the ray tracing scene would hold the sound car: its rays would start inside it
		Shown->SetupAttachment(Actor->GetRootComponent());
		Shown->RegisterComponent();
		Piece->Shown = Shown;
		if (Name == TEXT("pane_screen") && CrackedGlass)
		{
			CrackLook.Reset(UMaterialInstanceDynamic::Create(CrackedGlass.Get(), Actor));
			UStaticMeshComponent* Laid = NewObject<UStaticMeshComponent>(Actor, TEXT("Crash_cracks"));
			Laid->SetStaticMesh(Mesh);
			for (int32 Slot = 0; Slot < Laid->GetNumMaterials(); Slot++)
			{
				Laid->SetMaterial(Slot, CrackLook.Get());
			}
			Laid->SetCollisionEnabled(ECollisionEnabled::NoCollision);
			Laid->SetCastShadow(false);
			Laid->ComponentTags.Add(CrashMarkTag);
			Laid->SetVisibility(false);
			Laid->BoundsScale = 1.3f;
			Laid->bVisibleInRayTracing = false;
			Laid->TranslucencySortPriority = 2;
			Laid->SetupAttachment(Actor->GetRootComponent());
			Laid->RegisterComponent();
			Cracks = Laid;
		}
		Pieces.Add(MoveTemp(Piece));
	}
	bReady = !Pieces.IsEmpty();
	int64 Vertices = 0;
	for (const TUniquePtr<FPiece>& Piece : Pieces)
	{
		Vertices += Piece->Rest.Num();
	}
	UE_LOG(LogGlpDamage, Log, TEXT("%s: %d crash meshes, %lld vertices"), *Actor->GetName(), Pieces.Num(), Vertices);
	Dress();
	TArray<TPair<FGlpBlow, float>> Due = MoveTemp(Waiting);
	Waiting.Reset();
	for (const TPair<FGlpBlow, float>& Blow : Due)
	{
		Strike(Blow.Key, Blow.Value);
	}
}

void FGlpDamage::Leave()
{
	if (Fetching)
	{
		Fetching->CancelHandle();
		Fetching.Reset();
	}
	Collect(true);
	Swap(false);
	for (const TUniquePtr<FPiece>& Piece : Pieces)
	{
		if (UStaticMeshComponent* Shown = Piece->Shown.Get())
		{
			Shown->DestroyComponent();
		}
		if (Piece->bUploaded)
		{
			// The mesh asset may be found again before it is gone: it goes back as it came.
			Piece->From = Piece->Rest;
			Piece->To = Piece->Rest;
			Upload(*Piece, 1.f);
		}
	}
	Pieces.Reset();
	if (UStaticMeshComponent* Shown = Cracks.Get())
	{
		Shown->DestroyComponent();
	}
	CrackLook.Reset();
	Own.Reset();
	Hurt.Reset();
	Names.Reset();
	Folder.Reset();
	Blows.Reset();
	Waiting.Reset();
	Loosened.Reset();
	Broken.Reset();
	Car = nullptr;
	Root.Reset();
	bReady = bBent = bScreen = false;
	SootAmount = SootShown = 0.f;
}

/** The materials of the level's car by the names of their slots, its paint in the kind that shows what it took. */
void FGlpDamage::Dress()
{
	TMap<FName, UMaterialInterface*> Worn;
	for (const TWeakObjectPtr<UStaticMeshComponent>& Component : Own)
	{
		if (const UStaticMeshComponent* Mesh = Component.Get())
		{
			const TArray<FName> SlotNames = Mesh->GetMaterialSlotNames();
			for (int32 Slot = 0; Slot < SlotNames.Num(); Slot++)
			{
				Worn.Add(SlotNames[Slot], Mesh->GetMaterial(Slot));
			}
		}
	}
	TMap<UMaterialInterface*, UMaterialInterface*> Made;
	TArray<TStrongObjectPtr<UMaterialInstanceDynamic>> Before = MoveTemp(Hurt);
	Hurt.Reset();
	int32 Missing = 0;
	for (const TUniquePtr<FPiece>& Piece : Pieces)
	{
		UStaticMeshComponent* Shown = Piece->Shown.Get();
		if (!Shown)
		{
			continue;
		}
		const TArray<FName> SlotNames = Shown->GetMaterialSlotNames();
		TArray<bool> Shows;
		Shows.SetNumZeroed(SlotNames.Num());
		for (int32 Slot = 0; Slot < SlotNames.Num(); Slot++)
		{
			UMaterialInterface* Material = Worn.FindRef(SlotNames[Slot]);
			if (!Material)
			{
				Missing++;
				continue;
			}
			const UMaterial* Base = Material->GetMaterial();
			UMaterialInterface* Parent = !Base ? nullptr : Base->GetFName() == TEXT("M_CarPaintSolid") ? HurtSolid.Get() : Base->GetFName() == TEXT("M_CarPaintTextured") ? HurtTextured.Get() : nullptr;
			if (Parent)
			{
				Shows[Slot] = true;
				UMaterialInterface*& Damaged = Made.FindOrAdd(Material);
				if (!Damaged)
				{
					UMaterialInstanceDynamic* Instance = UMaterialInstanceDynamic::Create(Parent, Shown);
					Instance->K2_CopyMaterialInstanceParameters(Material, false);
					Hurt.Emplace(Instance);
					Damaged = Instance;
				}
				Material = Damaged;
			}
			Shown->SetMaterial(Slot, Material);
		}
		const FStaticMeshLODResources& Lod = Piece->Mesh->GetRenderData()->LODResources[0];
		for (const FStaticMeshSection& Section : Lod.Sections)
		{
			if (Shows.IsValidIndex(Section.MaterialIndex) && Shows[Section.MaterialIndex])
			{
				for (uint32 i = Section.MinVertexIndex; i <= Section.MaxVertexIndex && i < static_cast<uint32>(Piece->Skin.Num()); i++)
				{
					Piece->Skin[i] = 1;
				}
			}
		}
	}
	if (Missing > 0)
	{
		UE_LOG(LogGlpDamage, Warning, TEXT("%d slots of the crash meshes have no namesake on the car"), Missing);
	}
}

void FGlpDamage::Swap(bool bCrashMeshes)
{
	const bool bBonnet = bCrashMeshes && Blows.ContainsByPredicate([](const FGlpBlow& Blow) { return Blow.bCrash; });
	for (const TWeakObjectPtr<UStaticMeshComponent>& Component : Own)
	{
		if (UStaticMeshComponent* Mesh = Component.Get(); Mesh && Mesh->IsVisible() == bCrashMeshes)
		{
			Mesh->SetVisibility(!bCrashMeshes);
		}
	}
	for (const TUniquePtr<FPiece>& Piece : Pieces)
	{
		UStaticMeshComponent* Shown = Piece->Shown.Get();
		if (!Shown)
		{
			continue;
		}
		const bool bShow = bCrashMeshes && !Piece->bGone;
		if (Shown->GetVisibleFlag() != bShow)
		{
			Shown->SetVisibility(bShow);
		}
		// From the seat the shell only casts its shadow, as the level's own does (FGlpCarView::SetInside); the bonnet, once it stands up in folds, is what one sees.
		const bool bDrawn = !bInsideNow || Piece->bPane || Piece->Name == TEXT("lens") || (bBonnet && Piece->Name == TEXT("front"));
		if (Shown->bRenderInMainPass != bDrawn)
		{
			Shown->SetRenderInMainPass(bDrawn);
			Shown->SetRenderInDepthPass(bDrawn);
		}
	}
	if (UStaticMeshComponent* Shown = Cracks.Get())
	{
		const bool bShow = bCrashMeshes && bScreen;
		if (bShow && CrackLook)
		{
			CrackLook->SetVectorParameterValue(TEXT("Hit"), FLinearColor(Web.X, Web.Y, Web.Z));
		}
		if (Shown->GetVisibleFlag() != bShow)
		{
			Shown->SetVisibility(bShow);
		}
	}
	bBent = bCrashMeshes;
}

void FGlpDamage::Collect(bool bWait)
{
	if (!Work)
	{
		return;
	}
	if (!bWait && !Task.IsCompleted())
	{
		return;
	}
	Task.Wait();
	const TSharedPtr<FWork> Done = MoveTemp(Work);
	Work.Reset();
	Growth = Done->bGrows ? 0.f : 1.f;
	GrowSeconds = Done->Seconds;
	if (Pieces.IsEmpty())
	{
		return;
	}
	Dress();
	Swap(true);
	for (const TUniquePtr<FPiece>& Piece : Pieces)
	{
		// The first time they are shown their colours have to say "sound"; a piece no blow has touched stays as it is after that.
		if (!Piece->bUploaded || Piece->bChanged || !Done->bGrows)
		{
			Upload(*Piece, Growth);
		}
	}
}

void FGlpDamage::Stand(TArray<FGlpBlow> InBlows)
{
	Collect(true);
	Waiting.Reset();
	Loosened.Reset();
	Broken.Reset();
	Blows = MoveTemp(InBlows);
	SootAmount = 0.f;
	bScreen = false;
	for (const TUniquePtr<FPiece>& Piece : Pieces)
	{
		Piece->bGone = false;
	}
	if (Blows.IsEmpty() || !bReady)
	{
		Swap(false);
		Growth = 1.f;
		for (const TUniquePtr<FPiece>& Piece : Pieces)
		{
			if (Piece->bUploaded)
			{
				Piece->From = Piece->Rest;
				Piece->To = Piece->Rest;
				Piece->bChanged = false;
				Piece->bUploaded = false;
			}
		}
		return;
	}
	Work = MakeShared<FWork>();
	TArray<FFrame> Frames;
	for (const FGlpBlow& Blow : Blows)
	{
		Frames.Add(Frame(Blow, Box));
		Shed(Blow, Frames.Last(), false);
	}
	Task = UE::Tasks::Launch(UE_SOURCE_LOCATION, [this, Frames = MoveTemp(Frames)]()
	{
		for (const TUniquePtr<FPiece>& Piece : Pieces)
		{
			Piece->To = Piece->Rest;
			Piece->bChanged = false;
			const FVector3f Size = Piece->Box.GetSize();
			for (const FFrame& B : Frames)
			{
				Bend(B, Piece->To, Piece->bPart && Size.GetMax() < 70.f, Piece->Box, Piece->bChanged);
			}
			Piece->From = Piece->To;
		}
	});
}

/** What a blow takes off the car and which panes it breaks: the same every time for the same blows, so that the replay shows the same wreck. bTell: they are handed to the game to throw. */
void FGlpDamage::Shed(const FGlpBlow& Blow, const FFrame& B, bool bTell)
{
	FRandomStream Chance(static_cast<int32>(Blow.Seed));
	const bool bFront = Blow.Push.Y > 0.6f;
	for (const TUniquePtr<FPiece>& Piece : Pieces)
	{
		if (Piece->bGone || (!Piece->bPart && !Piece->bPane))
		{
			continue;
		}
		const FVector3f Centre = Piece->Box.GetCenter(), Size = Piece->Box.GetSize();
		FVector3f Move;
		float Contact = 0.f;
		const bool bReached = Give(B, In(Centre), Move, nullptr, &Contact);
		const float Moves = bReached ? Move.Size() * 100.f : 0.f;
		if (Piece->bPart)
		{
			// What the blow has moved by a hand's breadth, or struck, has lost its clips. A hard crash shakes some of the others loose, the mirrors first.
			float Odds = 0.f;
			if (Blow.bCrash)
			{
				Odds = Contact > 0.3f || Moves > 9.f ? 0.8f : Moves > 3.f ? 0.35f : Blow.Speed > 18.f && Size.GetMax() < 45.f ? 0.12f : 0.f;
			}
			else if (Contact > 0.3f || Moves > 4.f)
			{
				Odds = FMath::Clamp((Blow.Speed - 6.f) / 16.f, 0.f, 0.5f);
			}
			if (Chance.FRand() < Odds)
			{
				Piece->bGone = true;
				if (bTell)
				{
					Loosened.Add({ Piece->Shown, Centre, Size });
				}
			}
			continue;
		}
		if (Piece->Name == TEXT("pane_screen"))
		{
			if (!bScreen && ((Blow.bCrash && (bFront ? Blow.Speed > 13.f : Blow.Push.Z < -0.5f)) || Moves > 2.5f))
			{
				// Laminated glass cracks and stays: the web starts low on the side of the blow, where the bonnet's edge or the frame has struck it.
				bScreen = true;
				Web = FVector3f(FMath::Clamp(Blow.Point.X * 0.7f, Piece->Box.Min.X * 0.7f, Piece->Box.Max.X * 0.7f), FMath::Lerp(Piece->Box.Min.Y, Piece->Box.Max.Y, 0.30f), FMath::Lerp(Piece->Box.Min.Z, Piece->Box.Max.Z, 0.34f));
				if (bTell)
				{
					Broken.Add({ TEXT("screen"), Piece->Box });
				}
			}
		}
		else if (Moves > 2.5f || (Blow.bCrash && Blow.Speed > 24.f && Chance.FRand() < 0.35f))
		{
			// Toughened glass is gone at once, in crumbs.
			Piece->bGone = true;
			if (bTell)
			{
				Broken.Add({ Piece->Name.RightChop(5), Piece->Box });
			}
		}
	}
}

void FGlpDamage::Strike(const FGlpBlow& Blow, float Seconds)
{
	if (!bReady)
	{
		if (Fetching)
		{
			Waiting.Emplace(Blow, Seconds);
		}
		return;
	}
	Collect(true);
	Blows.Add(Blow);
	const FFrame B = Frame(Blow, Box);
	Shed(Blow, B, true);
	Work = MakeShared<FWork>();
	Work->bGrows = Seconds > 0.f;
	Work->Seconds = Seconds;
	Task = UE::Tasks::Launch(UE_SOURCE_LOCATION, [this, B]()
	{
		for (const TUniquePtr<FPiece>& Piece : Pieces)
		{
			if (Piece->bChanged || Piece->From.Num() != Piece->To.Num())
			{
				Piece->From = Piece->To;
			}
			Piece->bChanged = false;
			const FVector3f Size = Piece->Box.GetSize();
			Bend(B, Piece->To, Piece->bPart && Size.GetMax() < 70.f, Piece->Box, Piece->bChanged);
		}
	});
}

void FGlpDamage::Tick(float DeltaSeconds, bool bInside)
{
	const bool bTurned = bInside != bInsideNow;
	bInsideNow = bInside;
	Collect(false);
	if (!bBent)
	{
		return;
	}
	if (bTurned)
	{
		Dress();
		Swap(true);
	}
	if (Work)
	{
		return;      // the vertices are the background task's until it is done
	}
	const bool bSoot = FMath::Abs(SootAmount - SootShown) > 0.05f;
	if (Growth < 1.f)
	{
		Growth = GrowSeconds > 0.f ? FMath::Min(Growth + DeltaSeconds / GrowSeconds, 1.f) : 1.f;
		// The metal gives way fast at first and is stopped by what it has folded into.
		const float Share = 1.f - FMath::Square(1.f - Growth);
		for (const TUniquePtr<FPiece>& Piece : Pieces)
		{
			if (Piece->bChanged)
			{
				Upload(*Piece, Share);
			}
		}
		SootShown = SootAmount;
	}
	else if (bSoot)
	{
		SootShown = SootAmount;
		for (const TUniquePtr<FPiece>& Piece : Pieces)
		{
			if (FVector3f::Dist(Piece->Box.GetClosestPointTo(SootSeat), SootSeat) < 130.f)
			{
				Upload(*Piece, 1.f);
			}
		}
	}
}

void FGlpDamage::Upload(FPiece& Piece, float Share)
{
	const int32 Count = Piece.To.Num();
	FStaticMeshLODResources& Lod = Piece.Mesh->GetRenderData()->LODResources[0];
	const bool bFine = Lod.VertexBuffers.StaticMeshVertexBuffer.GetUseHighPrecisionTangentBasis();
	const bool bColours = static_cast<int32>(Lod.VertexBuffers.ColorVertexBuffer.GetNumVertices()) == Count;
	TArray<FVector3f> Positions;
	TArray<uint8> Frames;
	TArray<FColor> Colours;
	Positions.SetNumUninitialized(Count);
	Frames.SetNumUninitialized(Count * (bFine ? sizeof(FPackedRGBA16N) : sizeof(FPackedNormal)) * 2);
	Colours.SetNumUninitialized(bColours ? Count : 0);
	const float Soot = SootAmount;
	const FVector3f Seat = SootSeat;
	ParallelFor(TEXT("GlpUpload"), Count, 8192, [&](int32 i)
	{
		const FVertex& A = Piece.From[i];
		const FVertex& B = Piece.To[i];
		const FVector3f N = Share >= 1.f ? B.N : FMath::Lerp(A.N, B.N, Share).GetSafeNormal(1e-8f, B.N);
		const FVector3f T = Share >= 1.f ? B.T : FMath::Lerp(A.T, B.T, Share).GetSafeNormal(1e-8f, B.T);
		Positions[i] = Share >= 1.f ? B.P : FMath::Lerp(A.P, B.P, Share);
		const FVector4f Z(N, static_cast<float>(Piece.Hand[i]));
		if (bFine)
		{
			FPackedRGBA16N* Frame = reinterpret_cast<FPackedRGBA16N*>(Frames.GetData()) + i * 2;
			Frame[0] = FPackedRGBA16N(FVector4f(T, 1.f));
			Frame[1] = FPackedRGBA16N(Z);
		}
		else
		{
			FPackedNormal* Frame = reinterpret_cast<FPackedNormal*>(Frames.GetData()) + i * 2;
			Frame[0] = FPackedNormal(T);
			Frame[1] = FPackedNormal(Z);
		}
		if (bColours)
		{
			if (Piece.Skin[i])
			{
				float Black = 0.f;
				if (Soot > 0.f)
				{
					const FVector3f Off = (B.P - Seat) * FVector3f(0.8f, 1.f, 0.7f);
					Black = Soot * FMath::Clamp(1.35f - Off.Size() / 75.f + 0.35f * CrumpleNoise(B.P * 0.05f, 5u), 0.f, 1.f);
				}
				Colours[i] = FColor(FMath::RoundToInt(FMath::Lerp(A.Crease, B.Crease, Share) * 255.f), FMath::RoundToInt(FMath::Lerp(A.Contact, B.Contact, Share) * 255.f), FMath::RoundToInt(Black * 255.f), FMath::RoundToInt(FMath::Lerp(A.Strain, B.Strain, Share) * 255.f));
			}
			else
			{
				Colours[i] = Piece.Colour[i];
			}
		}
	});
	Piece.bUploaded = true;
	ENQUEUE_RENDER_COMMAND(GlpBend)([Buffers = &Lod.VertexBuffers, Positions = MoveTemp(Positions), Frames = MoveTemp(Frames), Colours = MoveTemp(Colours)](FRHICommandListImmediate& RHICmdList)
	{
		auto Write = [&RHICmdList](FRHIBuffer* Buffer, const void* Data, uint32 Size)
		{
			if (Buffer && Size > 0 && Buffer->GetSize() >= Size)
			{
				void* To = RHICmdList.LockBuffer(Buffer, 0, Size, RLM_WriteOnly);
				FMemory::Memcpy(To, Data, Size);
				RHICmdList.UnlockBuffer(Buffer);
			}
		};
		Write(Buffers->PositionVertexBuffer.VertexBufferRHI, Positions.GetData(), Positions.Num() * sizeof(FVector3f));
		Write(Buffers->StaticMeshVertexBuffer.TangentsVertexBuffer.VertexBufferRHI, Frames.GetData(), Frames.Num());
		Write(Buffers->ColorVertexBuffer.VertexBufferRHI, Colours.GetData(), Colours.Num() * sizeof(FColor));
	});
}

void FGlpDamage::Char(float Amount, const FVector3f& Seat)
{
	SootAmount = FMath::Clamp(Amount, 0.f, 1.f);
	SootSeat = Seat;
}

FVector3f FGlpDamage::Moved(const FVector3f& Point) const
{
	FVector3f P = In(Point);
	for (const FGlpBlow& Blow : Blows)
	{
		FVector3f Move;
		Give(Frame(Blow, Box), P, Move, nullptr, nullptr);
		P += Move;
	}
	return Out(P);
}

TArray<FGlpDamage::FLoose> FGlpDamage::TakeLoose()
{
	return MoveTemp(Loosened);
}

TArray<FGlpDamage::FPane> FGlpDamage::TakePanes()
{
	return MoveTemp(Broken);
}
