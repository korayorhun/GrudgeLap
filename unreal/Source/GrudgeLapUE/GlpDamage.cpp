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
	float Hinge = 0.f, Lip = 0.f, Broad = 0.f, Large = 0.23f;      // the bonnet: its rear and front edges (z), half its width; how much of the lost length one great fold takes up elsewhere
	float Beam = 0.f, Long = 1.f;                                  // a crash of the nose into something narrow: how far the beam behind the bumper is drawn back beside it, and how much of the car's length pays for that
	float Grain = 1.f;                                             // how coarse the small folds are, by how finely the crash file is cut there (crash_prepare.py, length_wanted)
	uint32 Seed = 1;
	EGlpStruck Struck = EGlpStruck::Wall;

	/** The folded bonnet (Crumple): a net of flat triangles over the flat sheet. No faces: it gives way as the rest of the car does. */
	struct FFace
	{
		int32 Corner[3];
		FVector3f Share[3];      // how much of a corner's move a place has: a plane over the flat sheet (x, metres from the hinge, 1)
		float Reach[3];          // metres from that corner to the edge across from it
		float Sharp[3];          // how sharply the sheet is folded along that edge, 0..1
	};
	TArray<FFace, TInlineAllocator<48>> Faces;
	TArray<FVector3f, TInlineAllocator<36>> Goes;      // the corners' moves
	float Stands = 0.f;                                // how far the sheet has folded, 0..1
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

FGlpDamage::FFrame FGlpDamage::Frame(const FGlpBlow& Blow) const
{
	const FBox3f& Body = Box;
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
	B.Grain = B.Push.Z > 0.5f ? 1.f : 1.55f;
	B.Zone = FMath::Clamp(1.9f * B.Depth + 0.35f, 0.40f, 1.35f);
	B.Fold = FMath::Clamp(B.Depth / 0.15f, 0.2f, 1.f);
	B.Slant = Blow.Seed & 1 ? 0.9f : -0.9f;
	B.Shift = Hash(static_cast<int32>(Blow.Seed), 5, 9, 77u);
	const FVector3f Low = In(Body.Min), High = In(Body.Max);
	B.Middle = FVector3f(0.f, (Low.Y + High.Y) * 0.5f - 0.12f, (Low.Z + High.Z) * 0.5f);
	B.Half = (High - Low) * 0.5f;
	if (Lid.IsValid)
	{
		B.Hinge = Lid.Max.Y * 0.01f;
		B.Lip = Lid.Min.Y * 0.01f;
		B.Broad = Lid.Max.X * 0.01f;
		B.Large = B.Push.Z > 0.5f ? 0.06f : 0.23f;
		if (Blow.bCrash && B.Push.Z > 0.5f && (Blow.Struck == EGlpStruck::Trunk || Blow.Struck == EGlpStruck::Corner || Blow.Struck == EGlpStruck::Post))
		{
			B.Beam = 0.58f * B.Depth;
			B.Long = FMath::Min(B.Zone, 1.f);
		}
	}
	return B;
}

/**
 * What a blow does to a place of the car (metres): how it moves, how sharply the sheet is creased there and whether what struck scraped it. False where the blow does not reach.
 * The metal before what struck goes along with it, less and less to its sides; behind, it is squeezed over a zone as deep as the blow was hard; and the length lost there goes
 * out of the surface in folds, one large one over the bonnet, hand-wide ones and small facets on them. The folds are triangle waves: sheet steel buckles in flat facets that
 * meet in sharp creases, not in waves.
 * A trunk alone would leave the corners of the nose as they were. But a beam behind the bumper ties them together: it is drawn round the trunk like a bow, so its ends go back and in towards it, wings and
 * lamps with them (Beam).
 */
bool FGlpDamage::Give(const FFrame& B, const FVector3f& P, FVector3f& Move, float* Crease, float* Contact, float* Strain)
{
	Move = FVector3f::ZeroVector;
	const FVector3f D = P - B.Point;
	const float S = D | B.Push, H = D | B.Side, V = D.Y, A = FMath::Abs(H);
	const float Beyond = FMath::Max(A - B.Wide, 0.f) / B.Drawn;
	if (S >= B.Zone || (Beyond >= 2.6f && B.Beam <= 0.f))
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
	float Lost = FMath::Clamp(Depth * 1.5f * FMath::Sqrt(Left) / B.Zone, 0.f, 0.92f), Goes = Depth * Left * FMath::Sqrt(Left), Aside = 0.f, Sags = 0.f, Buckled = 0.f;
	if (B.Beam > 0.f)
	{
		const float Rest = 1.f - FMath::Clamp(S / B.Long, 0.f, 1.f), Root = FMath::Sqrt(Rest), Hard = FMath::Min(B.Depth / 0.5f, 1.2f);
		const float Bow = B.Beam * (1.f - 0.5f * FMath::SmoothStep(0.f, 1.5f, A / B.Half.X)) * (1.f + 0.25f * CrumpleNoise(FVector3f(P.X * 2.4f, P.Y * 1.6f, 0.f) + FVector3f(B.Shift * 17.f), B.Seed + 21u));
		const float Its = Bow * Rest * Root, Pressed = FMath::Clamp(Bow * 1.5f * Root / B.Long, 0.f, 0.92f);
		// The larger of the two, without an edge where one takes over from the other.
		Goes = 0.5f * (Goes + Its + FMath::Sqrt(FMath::Square(Goes - Its) + 0.0025f * Rest)) - 0.025f * Root * FMath::Exp(-(Goes + Its) / 0.05f);
		Lost = FMath::Max(Lost, Pressed);
		Buckled = FMath::Min(1.6f * FMath::Sqrt(Pressed / (1.f - Pressed * 0.8f)), 1.f);
		Aside = -FMath::Sign(H) * 0.13f * Hard * FMath::SmoothStep(B.Wide, B.Wide + 0.75f, A) * Rest * (1.f - FMath::SmoothStep(0.45f, 0.9f, S));
		// The bumper's skin has lost its clips: one end hangs, the other is pressed up.
		Sags = 0.05f * Hard * FMath::SmoothStep(0.2f, 1.1f, A) * (0.8f * CrumpleNoise(FVector3f(P.X * 1.1f, 0.f, 0.f) + FVector3f(B.Shift * 23.f), B.Seed + 27u) - 0.35f) * Rest * Rest;
	}
	const float Ways = FMath::Sqrt(Lost / (1.f - Lost * 0.8f));
	// The way a panel buckles: out of a rounded box, so that nothing jumps at an edge, and square to the push.
	const FVector3f Q = (P - B.Middle) / B.Half;
	auto Fifth = [](float X) { return X * X * X * X * X; };
	FVector3f Way(Fifth(Q.X) / B.Half.X, Fifth(Q.Y) / B.Half.Y, 0.35f * Fifth(Q.Z) / B.Half.Z);
	Way = Way.GetSafeNormal(1e-20f, FVector3f(0.f, 1.f, 0.f));
	Way -= B.Push * (Way | B.Push);
	const float Second = CrumpleNoise(P * 2.2f + FVector3f(11.3f), B.Seed + 3u);
	const float Large = Tri(S / (B.Zone * 0.98f) + 0.10f + 0.16f * A + 0.13f * Wob);
	const float Root = FMath::Sqrt(B.Grain);
	const float Phase = S / (0.27f * Root) + B.Slant * H + 0.35f * Wob + B.Shift;
	const float Fine = (S * 0.8f + H * 0.6f) / (0.115f * B.Grain) + 0.5f * Second;
	const float Small = Tri(Fine) + Tri((S * 0.5f - H * 0.9f + V * 0.4f) / (0.145f * B.Grain) + 0.5f * Wob) - 1.f;
	const float Top = FMath::Square(FMath::Clamp(Way.Y, 0.f, 1.f));
	Move = B.Push * Goes + B.Side * Aside + Way * (Ways * B.Fold * (B.Zone * B.Large * Large * Top + (0.055f + 0.065f * Buckled) * Root * (Tri(Phase) - 0.5f) + 0.016f * B.Grain * Small));
	Move.Y += Sags;
	if (Crease)
	{
		// As wide as the vertices are apart, or it comes out as a row of dots; and paint does not chip all along a fold.
		const float Broken = FMath::Clamp(0.55f + 0.85f * CrumpleNoise(P * 7.f, B.Seed + 9u), 0.f, 1.f);
		*Crease = FMath::Clamp(Ways * 1.3f * (0.4f + 0.6f * B.Fold), 0.f, 1.f) * AtCrease(Phase, 0.11f * Root) * Broken;
	}
	if (Strain)
	{
		*Strain = FMath::Clamp(Ways * 1.2f * B.Fold, 0.f, 1.f);
	}
	if (Contact)
	{
		// What struck and the skin before it: a hand's breadth deep, no wider than it was.
		*Contact = FMath::Exp(-FMath::Square(FMath::Max(S, 0.f) / 0.05f)) * (1.f - FMath::SmoothStep(B.Wide, B.Wide * 1.25f, A)) * Tall * FMath::Clamp(B.Depth / 0.05f, 0.f, 1.f);
		if (B.Beam > 0.f && Strain)
		{
			// The rest of the nose went through bushes, wire and soil, and scraped along itself: patches, more of them low down. Only for the paint: what has lost its clips (Shed) does not go by it.
			const float Patch = FMath::Clamp(0.30f + 1.3f * CrumpleNoise(FVector3f(P.X * 6.f, P.Y * 9.f, P.Z * 6.f), B.Seed + 31u), 0.f, 1.f);
			*Contact = FMath::Max(*Contact, 0.62f * FMath::Exp(-FMath::Square(FMath::Max(S, 0.f) / 0.30f)) * Patch * (0.45f + 0.55f * FMath::SmoothStep(0.05f, 0.35f, -P.Y)) * FMath::Min(B.Depth / 0.3f, 1.f));
		}
	}
	return true;
}

/**
 * The bonnet under a blow from ahead. It is held at its rear edge by the hinges and pushed at its front edge, and a sheet does not get shorter: it stands up in a fold, two halves that lean on
 * each other like a tent. Nor does it get longer, so it cannot follow the push of a trunk as a dome does: it breaks into a few flat faces between hard creases, each of which mirrors another
 * piece of the sky. So the tent is worked out for four or five lines along the car only, one where it was struck, and flat triangles lie between them.
 */
void FGlpDamage::Crumple(FFrame& B)
{
	const float Whole = B.Hinge - B.Lip;
	if (B.Push.Z < 0.5f || Whole < 0.25f || B.Broad < 0.2f)
	{
		return;
	}
	auto Any = [&B](int32 Line, uint32 Which) { return Hash(static_cast<int32>(B.Seed), Line, static_cast<int32>(Which), 91u) * 2.f - 1.f; };
	const float Side = 1.03f * B.Broad, Middle = FMath::Clamp(B.Point.X, -0.8f * B.Broad, 0.8f * B.Broad);
	TArray<float, TInlineAllocator<9>> Lines;
	Lines.Add(Middle + 0.05f * Any(0, 1u));
	for (const float Sign : { -1.f, 1.f })
	{
		float X = Middle;
		int32 Step = 0;
		for (const float Width : { 0.27f, 0.36f, 0.42f })
		{
			Step++;
			X += Sign * Width * (1.f + 0.22f * Any(Step, Sign < 0.f ? 2u : 4u));
			if (Side - X * Sign < 0.13f)
			{
				break;
			}
			Lines.Add(X);
		}
		Lines.Add(Sign * Side);
	}
	Lines.Sort();
	const int32 Count = Lines.Num();
	TArray<FVector3f, TInlineAllocator<9>> Pushed;
	// The bumper's ends reach the bonnet's front edge with a part of their way only: before it lie the grille and the lock's bar.
	const float Beam = B.Beam;
	B.Beam *= 0.62f;
	float Most = 0.f;
	int32 Struck = 0;
	for (int32 i = 0; i < Count; i++)
	{
		FVector3f Goes;
		Give(B, FVector3f(Lines[i], B.Point.Y, B.Lip), Goes, nullptr, nullptr);
		Pushed.Add(Goes);
		// The first hand's breadth is the bumper's and the lock's.
		Most = FMath::Max(Most, Goes.Z - 0.07f);
		Struck = FMath::Abs(Lines[i] - Middle) < FMath::Abs(Lines[Struck] - Middle) ? i : Struck;
	}
	B.Beam = Beam;
	if (Most < 0.004f)
	{
		return;
	}
	B.Stands = FMath::Clamp(FMath::Min(Most, 0.72f * Whole) / 0.22f, 0.f, 1.f);
	// Four corners on every line: the hinge, the ridge, the front half's own fold, the lip. At: x, metres from the hinge.
	TArray<FVector2f, TInlineAllocator<36>> At;
	for (int32 i = 0; i < Count; i++)
	{
		const bool bEdge = i == 0 || i == Count - 1;
		const float X = Lines[i], Free = bEdge ? 0.f : 0.05f;
		// Held by the rest of the sheet, what was not pushed itself comes up a little too.
		const float D = FMath::Min(FMath::Max(Pushed[i].Z - 0.07f, 0.14f * Most * FMath::Exp(-FMath::Square((X - Middle) / 0.8f))), 0.72f * Whole), Hard = FMath::Clamp(D / 0.22f, 0.f, 1.f);
		const float Fold = 0.53f + 0.05f * Any(i, 11u) + 0.07f * B.Slant * FMath::Clamp(X / B.Broad, -1.f, 1.f);
		const float Rear = Fold * Whole, Fore = (1.f - Fold) * Whole, Base = FMath::Max(Whole - D, FMath::Abs(Rear - Fore) + 0.03f);
		const float Cos = FMath::Clamp((Rear * Rear + Base * Base - Fore * Fore) / (2.f * Rear * Base), -1.f, 1.f);
		const float Along = Rear * Cos + Hard * (bEdge ? 0.07f : 0.045f) * Any(i, 17u), High = Rear * FMath::Sqrt(1.f - Cos * Cos) * (0.91f + 0.09f * Any(i, 12u)) * (bEdge ? 0.76f : 1.f);
		const float Foot = (0.015f + 0.10f * D) * FMath::Clamp(D / 0.05f, 0.f, 1.f), Share = 0.5f + 0.12f * Any(i, 15u);
		// The second fold is pressed out by what the front half leans on; with one on every line that half was a paper lantern.
		const float Bow = Hard * Fore * FMath::Max(0.10f + 0.17f * Any(i, 13u), 0.f), Long = FMath::Max(FMath::Sqrt(FMath::Square(High - Foot) + FMath::Square(Base - Along)), 1e-4f);
		auto Put = [&](float Place, float T, float Up, float Far)
		{
			At.Add(FVector2f(Place, T * Whole));
			B.Goes.Add(FVector3f(Pushed[i].X * T + 0.05f * Place * Up / Whole, Up, T * Whole - Far));
		};
		Put(X, 0.f, 0.f, 0.f);
		Put(X + Free * Any(i, 14u), Fold, High, Along);
		Put(X + Free * Any(i, 16u), Fold + (1.f - Fold) * Share, FMath::Lerp(High, Foot, Share) + Bow * (Base - Along) / Long, FMath::Lerp(Along, Base, Share) + Bow * (High - Foot) / Long);
		Put(X, 1.f, Foot, Base);
	}
	TMap<uint32, FIntPoint> Edges;      // the edge's two corners: the faces beside it
	auto Key = [](int32 I, int32 J) { return static_cast<uint32>(FMath::Min(I, J) * 64 + FMath::Max(I, J)); };
	TArray<FVector3f, TInlineAllocator<48>> Normals;
	auto Face = [&](int32 I, int32 J, int32 K)
	{
		const FVector2f A = At[I], U = At[J] - A, V = At[K] - A;
		const float Twice = U.X * V.Y - U.Y * V.X;
		if (FMath::Abs(Twice) < 1e-6f)
		{
			return;
		}
		FFrame::FFace Made;
		Made.Corner[0] = I;
		Made.Corner[1] = J;
		Made.Corner[2] = K;
		Made.Share[1] = FVector3f(V.Y, -V.X, V.X * A.Y - V.Y * A.X) / Twice;
		Made.Share[2] = FVector3f(-U.Y, U.X, U.Y * A.X - U.X * A.Y) / Twice;
		Made.Share[0] = FVector3f(0.f, 0.f, 1.f) - Made.Share[1] - Made.Share[2];
		auto Stood = [&](int32 Corner) { return B.Goes[Corner] + FVector3f(At[Corner].X, 0.f, -At[Corner].Y); };
		Normals.Add(FVector3f::CrossProduct(Stood(J) - Stood(I), Stood(K) - Stood(I)).GetSafeNormal());
		for (int32 i = 0; i < 3; i++)
		{
			const int32 From = Made.Corner[(i + 1) % 3], To = Made.Corner[(i + 2) % 3];
			Made.Reach[i] = FMath::Abs(Twice) / FMath::Max((At[From] - At[To]).Size(), 1e-4f);
			Made.Sharp[i] = 0.f;
			FIntPoint& Beside = Edges.FindOrAdd(Key(From, To), FIntPoint(INDEX_NONE, INDEX_NONE));
			(Beside.X == INDEX_NONE ? Beside.X : Beside.Y) = B.Faces.Num();
		}
		B.Faces.Add(Made);
	};
	for (int32 i = 0; i + 1 < Count; i++)
	{
		for (int32 Row = 0; Row < 3; Row++)
		{
			const int32 I = i * 4 + Row, J = I + 4;
			// The slanting creases run from the ridge over the blow out to the hinges and to the lip's corners.
			if ((Row == 0) == (i >= Struck))
			{
				Face(I, J, I + 1);
				Face(J, J + 1, I + 1);
			}
			else
			{
				Face(I, J, J + 1);
				Face(I, J + 1, I + 1);
			}
		}
	}
	for (FFrame::FFace& Its : B.Faces)
	{
		for (int32 i = 0; i < 3; i++)
		{
			if (const FIntPoint Beside = Edges[Key(Its.Corner[(i + 1) % 3], Its.Corner[(i + 2) % 3])]; Beside.Y != INDEX_NONE)
			{
				Its.Sharp[i] = FMath::SmoothStep(0.20f, 0.75f, FMath::Acos(FMath::Clamp(Normals[Beside.X] | Normals[Beside.Y], -1.f, 1.f)));
			}
		}
	}
}

/** Where a place of the bonnet goes: with the flat face of the folded sheet that it lies in (Crumple). */
bool FGlpDamage::FoldLid(const FFrame& B, const FVector3f& P, FVector3f& Move, float* Crease, float* Contact, float* Strain)
{
	if (B.Faces.IsEmpty())
	{
		return Give(B, P, Move, Crease, Contact, Strain);
	}
	const float Whole = B.Hinge - B.Lip;
	const FVector3f Place(P.X, FMath::Clamp(B.Hinge - P.Z, 0.f, Whole), 1.f);
	const FFrame::FFace* In = &B.Faces[0];
	FVector3f Share = FVector3f::ZeroVector;
	float Least = -1e9f;
	for (const FFrame::FFace& Face : B.Faces)
	{
		const FVector3f Its(Face.Share[0] | Place, Face.Share[1] | Place, Face.Share[2] | Place);
		if (const float Worst = Its.GetMin(); Worst > Least)
		{
			Least = Worst;
			In = &Face;
			Share = Its;
			if (Worst >= 0.f)
			{
				break;
			}
		}
	}
	Move = B.Goes[In->Corner[0]] * Share.X + B.Goes[In->Corner[1]] * Share.Y + B.Goes[In->Corner[2]] * Share.Z;
	const float T = Place.Y / Whole;
	// No face is quite flat: a few millimetres over a hand's breadth or two, which the sky in the clear coat shows. More, and in more layers, made cloth of it.
	Move.Y += B.Stands * FMath::SmoothStep(0.f, 0.18f, T) * (0.007f * CrumpleNoise(P * 3.2f, B.Seed + 14u) + 0.002f * CrumpleNoise(P * 7.5f, B.Seed + 15u));
	if (Crease || Strain)
	{
		// The paint cracks in a fine line along a sharp fold, as wide as the bonnet's own vertices are apart (crash_prepare.py, LID), and here and there only.
		float Line = 0.f, Near = 0.f;
		for (int32 i = 0; i < 3; i++)
		{
			const float Off = FMath::Abs(Share[i]) * In->Reach[i];
			Line = FMath::Max(Line, In->Sharp[i] * (1.f - Off / 0.014f));
			Near = FMath::Max(Near, In->Sharp[i] * (1.f - Off / 0.10f));
		}
		if (Crease)
		{
			*Crease = Line * B.Stands * (0.35f + 0.65f * FMath::Clamp(0.55f + 0.85f * CrumpleNoise(P * 7.f, B.Seed + 9u), 0.f, 1.f));
		}
		if (Strain)
		{
			*Strain = B.Stands * FMath::Max(0.25f, Near);
		}
	}
	if (Contact)
	{
		FVector3f Pushed;
		float Touched = 0.f;
		Give(B, FVector3f(P.X, B.Point.Y, B.Lip), Pushed, nullptr, &Touched);
		*Contact = Touched * FMath::Max(1.f - (1.f - T) * Whole / 0.09f, 0.f);
	}
	return true;
}

void FGlpDamage::Bend(const FFrame& Blow, TArray<FVertex>& Vertices, const FPiece& Piece, bool& bAny)
{
	FFrame B = Blow;
	if (Piece.bPane)
	{
		// Glass goes along with what holds it and does not buckle as the steel does: each facet of the windscreen stood before the driver as a small mirror in a dark frame.
		B.Fold = 0.f;
	}
	const FBox3f& Around = Piece.Box;
	const bool bRigid = Piece.bPart && Around.GetSize().GetMax() < 70.f;
	const FVector3f Centre = In(Around.GetCenter());
	const FVector3f Half = In(Around.GetExtent()).GetAbs();
	const FVector3f Reach = B.Push.GetAbs();
	if (((Centre - B.Point) | B.Push) - (Half | Reach) > B.Zone)
	{
		return;
	}
	const auto Field = Piece.bLid ? &FGlpDamage::FoldLid : &FGlpDamage::Give;
	auto Slopes = [&B, Field](const FVector3f& P, const FVector3f& Move, float E, FVector3f J[3])
	{
		for (int32 Axis = 0; Axis < 3; Axis++)
		{
			FVector3f Step = P, There;
			Step[Axis] += E;
			Field(B, Step, There, nullptr, nullptr, nullptr);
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
		if (!Field(B, P, Move, &Crease, &Contact, &Strain) || (Move.SizeSquared() < 1e-9f && Contact < 0.01f))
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

void FGlpDamage::TakeCar(FGlpCarView* InCar, FGlpCarView* Like)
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
	const AActor* Model = Like ? Like->Root() : Root.Get();
	for (const FName& Tag : Model ? Model->Tags : Root->Tags)
	{
		// GLP.Crash=<folder>|<mesh>,<mesh>,…
		FString Text = Tag.ToString(), List;
		if (Text.RemoveFromStart(TEXT("GLP.Crash=")) && Text.Split(TEXT("|"), &Folder, &List))
		{
			List.ParseIntoArray(Names, TEXT(","));
		}
	}
	TSet<const UStaticMesh*> Bodies;
	for (AActor* Actor : (Like ? Like : Car)->FindAll(*CrashBodyTag.ToString()))
	{
		TArray<UStaticMeshComponent*> Meshes;
		Actor->GetComponents<UStaticMeshComponent>(Meshes);
		for (UStaticMeshComponent* Mesh : Meshes)
		{
			if (FGlpCarView::IsMark(Mesh))
			{
				continue;
			}
			Bodies.Add(Mesh->GetStaticMesh());
			// An older model's cabin (the saloon's) is part of its body: that mesh is drawn from the seat too, and so has to be what takes its place.
			bCabin |= Mesh->GetStaticMesh() && Mesh->GetStaticMesh()->GetName() == TEXT("Mdl_Body") && !Actor->ActorHasTag(TEXT("GLP.OutsideOnly"));
			if (!Like)
			{
				Own.Add(Mesh);
			}
		}
	}
	if (Like)
	{
		// A copy is one actor with all its meshes (FGlpCarView::Clone): the body's are known by what they draw.
		TArray<UStaticMeshComponent*> Meshes;
		Root->GetComponents<UStaticMeshComponent>(Meshes);
		for (UStaticMeshComponent* Mesh : Meshes)
		{
			if (!FGlpCarView::IsMark(Mesh) && Bodies.Contains(Mesh->GetStaticMesh()))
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
		Piece->bPane = Name.StartsWith(TEXT("pane_")) || Name.StartsWith(TEXT("lens"));
		Piece->bLid = Name == TEXT("bonnet");
		Piece->Rest.SetNumUninitialized(Count);
		Piece->Colour.SetNumUninitialized(Count);
		Piece->Hand.SetNumUninitialized(Count);
		Piece->Skin.SetNumZeroed(Count);
		const FColorVertexBuffer& Colours = Lod.VertexBuffers.ColorVertexBuffer;
		const bool bColours = static_cast<int32>(Colours.GetNumVertices()) == Count && Colours.GetVertexData();
		ParallelFor(TEXT("GlpRest"), Count, 16384, [&Positions, &Frames, &Colours, bColours, Into = Piece.Get()](int32 i)
		{
			FVertex& Vertex = Into->Rest[i];
			const FVector4f Normal = Frames.VertexTangentZ(i);
			Vertex.P = Positions.VertexPosition(i);
			Vertex.N = FVector3f(Normal);
			Vertex.T = FVector3f(Frames.VertexTangentX(i));
			Vertex.Crease = Vertex.Contact = Vertex.Strain = 0.f;
			Into->Hand[i] = Normal.W < 0.f ? -1 : 1;
			Into->Colour[i] = bColours ? Colours.VertexColor(i) : FColor::White;
		});
		for (const FVertex& Vertex : Piece->Rest)
		{
			Piece->Box += Vertex.P;
		}
		if (Piece->bLid)
		{
			Lid = Piece->Box;
		}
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
		Shown->bReceivesDecals = false;                     // the splinters on the road lie under it, not on it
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
	Lid.Init();
	bReady = bBent = bScreen = bCabin = bRests = false;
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
	TMap<UMaterialInterface*, UMaterialInterface*> Made[2];
	TArray<TStrongObjectPtr<UMaterialInstanceDynamic>> Before = MoveTemp(Hurt);
	Hurt.Reset();
	TArray<FString> Missing;
	for (const TUniquePtr<FPiece>& Piece : Pieces)
	{
		UStaticMeshComponent* Shown = Piece->Shown.Get();
		if (!Shown)
		{
			continue;
		}
		const TArray<FName> SlotNames = Shown->GetMaterialSlotNames();
		TArray<uint8> Shows;
		Shows.SetNumZeroed(SlotNames.Num());
		for (int32 Slot = 0; Slot < SlotNames.Num(); Slot++)
		{
			UMaterialInterface* Material = Worn.FindRef(SlotNames[Slot]);
			if (!Material)
			{
				// What is under the bonnet has its own.
				if (!SlotNames[Slot].ToString().StartsWith(TEXT("Crash_")))
				{
					Missing.AddUnique(SlotNames[Slot].ToString());
				}
				continue;
			}
			const UMaterial* Base = Material->GetMaterial();
			UMaterialInterface* Parent = !Base ? nullptr : Base->GetFName() == TEXT("M_CarPaintSolid") ? HurtSolid.Get() : Base->GetFName() == TEXT("M_CarPaintTextured") ? HurtTextured.Get() : nullptr;
			if (Base && Base->GetName().StartsWith(TEXT("M_HeavyPaint")))
			{
				Shows[Slot] = 2;
			}
			if (Parent)
			{
				Shows[Slot] = 1;
				// The paint is the cabin's lining within a box round the driver, from the windscreen's foot up (build_scene.py, paint_finish): a bonnet that has come up into it stays paint.
				const bool bAhead = Piece->bLid || Piece->Name == TEXT("front");
				UMaterialInterface*& Damaged = Made[bAhead].FindOrAdd(Material);
				if (!Damaged)
				{
					UMaterialInstanceDynamic* Instance = UMaterialInstanceDynamic::Create(Parent, Shown);
					Instance->K2_CopyMaterialInstanceParameters(Material, false);
					if (bAhead)
					{
						Instance->SetVectorParameterValue(TEXT("CabinMin"), FLinearColor(1.f, 1.f, 1.f, 0.f));
						Instance->SetVectorParameterValue(TEXT("CabinMax"), FLinearColor(-1.f, -1.f, -1.f, 0.f));
					}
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
					Piece->Skin[i] = Shows[Section.MaterialIndex];
				}
			}
		}
	}
	if (!Missing.IsEmpty())
	{
		UE_LOG(LogGlpDamage, Warning, TEXT("materials of the crash meshes that the car does not wear: %s"), *FString::Join(Missing, TEXT(", ")));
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
		const bool bDrawn = !bInsideNow || bCabin || Piece->bPane || (bBonnet && (Piece->bLid || Piece->Name == TEXT("front") || Piece->Name == TEXT("innards")));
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
	if (!bWait && (!Task.IsCompleted() || (!bBent && Compiling())))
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

/** The engine leaves out a mesh whose pipelines are still being compiled: the sound body stays on screen for so long, half a second at most. */
bool FGlpDamage::Compiling()
{
	bool bAny = false;
	for (const TUniquePtr<FPiece>& Piece : Pieces)
	{
		if (UStaticMeshComponent* Shown = Piece->Shown.Get(); Shown && Shown->IsPSOPrecaching())
		{
			Shown->CheckPSOPrecachingAndBoostPriority(EPSOPrecachePriority::Highest);
			bAny = true;
		}
	}
	const double Now = FPlatformTime::Seconds();
	if (!bAny || AskedAt == 0.0)
	{
		AskedAt = bAny ? Now : 0.0;
		return bAny;
	}
	return Now - AskedAt < 0.5;
}

void FGlpDamage::Stand(TArray<FGlpBlow> InBlows)
{
	Collect(true);
	Waiting.Reset();
	Loosened.Reset();
	Broken.Reset();
	Blows = MoveTemp(InBlows);
	SootAmount = 0.f;
	bScreen = bRests = false;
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
			// What the buffers hold is written anew before they are shown again.
			Piece->From.Empty();
			Piece->To.Empty();
			Piece->bChanged = false;
			Piece->bUploaded = false;
		}
		return;
	}
	Work = MakeShared<FWork>();
	TArray<FFrame> Frames;
	for (const FGlpBlow& Blow : Blows)
	{
		Frames.Add(Frame(Blow));
		Crumple(Frames.Last());
		Shed(Blow, Frames.Last(), false);
	}
	Task = UE::Tasks::Launch(UE_SOURCE_LOCATION, [this, Frames = MoveTemp(Frames)]()
	{
		for (const TUniquePtr<FPiece>& Piece : Pieces)
		{
			Piece->To = Piece->Rest;
			Piece->bChanged = false;
			for (const FFrame& B : Frames)
			{
				Bend(B, Piece->To, *Piece, Piece->bChanged);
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
		// What is only shaken off goes on the way the car went, so from the far end it would fly over the whole of the car: after a nose blow a tail lamp sailed over the roof.
		const float Behind = (Centre - Box.GetCenter()) | Blow.Push;
		if (Piece->bPart)
		{
			// What the blow has moved by a hand's breadth, or struck, has lost its clips. A hard crash shakes some of the others loose, the mirrors first.
			float Odds = 0.f;
			if (Blow.bCrash)
			{
				Odds = Contact > 0.3f || Moves > 9.f ? 0.8f : Moves > 3.f ? 0.35f : Blow.Speed > 18.f && Size.GetMax() < 45.f && Behind < 0.f ? 0.12f : 0.f;
			}
			else if (Contact > 0.3f || Moves > 4.f)
			{
				Odds = FMath::Clamp((Blow.Speed - 6.f) / 16.f, 0.f, 0.5f);
			}
			if (Chance.FRand() < Odds)
			{
				// A lamp does not fly off whole: it goes to splinters where it is.
				bool bGlows = false, bRed = false;
				for (const FStaticMaterial& Slot : Piece->Mesh->GetStaticMaterials())
				{
					// The crash files keep the names of each car's own materials. A flat lamp, two centimetres of red plastic, is told by nothing else.
					const FString Name = Slot.MaterialSlotName.ToString() + (Slot.MaterialInterface ? Slot.MaterialInterface->GetName() : FString());
					bRed |= Name.Contains(TEXT("Brake")) || Name.Contains(TEXT("backight"));
					bGlows |= bRed || Name.Contains(TEXT("Lens")) || Name.Contains(TEXT("amp")) || Name.Contains(TEXT("Amber")) || Name.Contains(TEXT("LIGNO"));
				}
				const bool bLamp = FMath::Min(Centre.Y - Box.Min.Y, Box.Max.Y - Centre.Y) < 45.f && FMath::Abs(Centre.X) > 30.f && (bGlows || Size.GetMin() > 13.f) && Size.GetMax() < 60.f;
				Piece->bGone = true;
				if (bTell && bLamp)
				{
					Broken.Add({ TEXT("lamp"), Piece->Box, bRed && Centre.Y > Box.GetCenter().Y });
				}
				else if (bTell)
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
		else if (Piece->Name.StartsWith(TEXT("lens")))
		{
			// The lamps' glass at the struck end; one mesh for both sides, so a knock has to be hard enough for both.
			if (Blow.bCrash && (Piece->Name == TEXT("lens_front") ? bFront : Blow.Push.Y < -0.6f))
			{
				Piece->bGone = true;
			}
		}
		else if (Moves > 2.5f || (Blow.bCrash && Blow.Speed > 24.f && Behind < 40.f && Chance.FRand() < 0.35f) || (Blow.Boughs & 1 && Piece->Name == TEXT("pane_left")) || (Blow.Boughs & 2 && Piece->Name == TEXT("pane_right")))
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
	FFrame B = Frame(Blow);
	Crumple(B);
	Shed(Blow, B, true);
	Work = MakeShared<FWork>();
	Work->bGrows = Seconds > 0.f;
	Work->Seconds = Seconds;
	Task = UE::Tasks::Launch(UE_SOURCE_LOCATION, [this, B]()
	{
		for (const TUniquePtr<FPiece>& Piece : Pieces)
		{
			if (Piece->To.Num() != Piece->Rest.Num())
			{
				// The first blow: until then the car is not worth three copies of its vertices.
				Piece->To = Piece->Rest;
				Piece->From = Piece->Rest;
			}
			else if (Piece->bChanged)
			{
				Piece->From = Piece->To;
			}
			Piece->bChanged = false;
			Bend(B, Piece->To, *Piece, Piece->bChanged);
		}
	});
}

void FGlpDamage::Rest()
{
	if (bBent)
	{
		Swap(false);
		bRests = true;
	}
}

void FGlpDamage::Tick(float DeltaSeconds, bool bInside)
{
	const bool bTurned = bInside != bInsideNow;
	bInsideNow = bInside;
	if (bRests)
	{
		// Back from the showroom, perhaps in another paint.
		bRests = false;
		Dress();
		Swap(true);
	}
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
			if (Piece.Skin[i] == 2)
			{
				// A truck's paint is in its vertices' colours (Scripts/world/heavy.py), and so is what scraped it: primer grey steel in patches, rougher (the alpha).
				const float Took = FMath::Max(1.1f * FMath::Lerp(A.Contact, B.Contact, Share), 0.75f * FMath::Lerp(A.Crease, B.Crease, Share));
				const float Gone = FMath::SmoothStep(0.f, 0.18f, Took - 0.42f - 0.38f * CrumpleNoise(B.P * 0.30f, 3u));
				const FColor Was = Piece.Colour[i];
				auto Mix = [Gone](uint8 From, float To) { return static_cast<uint8>(FMath::RoundToInt(FMath::Lerp(static_cast<float>(From), To, Gone))); };
				Colours[i] = FColor(Mix(Was.R, 152.f), Mix(Was.G, 149.f), Mix(Was.B, 143.f), Mix(Was.A, 150.f));
			}
			else if (Piece.Skin[i])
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

FVector3f FGlpDamage::Hearth(const FGlpBlow& Blow) const
{
	FFrame B = Frame(Blow);
	if (Lid.IsValid && B.Push.Z > 0.5f)
	{
		Crumple(B);
		FVector3f Best(0.f, -1e3f, 0.f);
		const float X = Blow.Point.X * 0.005f;
		for (int32 i = 1; i < 24; i++)
		{
			const float T = i / 24.f;
			const FVector3f P(X, FMath::Lerp(Lid.Max.Z, Lid.Min.Z, T) * 0.01f, FMath::Lerp(B.Hinge, B.Lip, T));
			FVector3f Move;
			if (FoldLid(B, P, Move, nullptr, nullptr) && P.Y + Move.Y > Best.Y)
			{
				Best = P + Move;
			}
		}
		if (Best.Y * 100.f > Lid.Max.Z + 5.f)
		{
			return Out(Best) - FVector3f(0.f, 0.f, 14.f);
		}
	}
	if (FMath::Abs(Blow.Push.X) > 0.6f)
	{
		// Doors do not burn: struck in the side it is the engine or the tank, whichever is nearer.
		const bool bNose = Blow.Point.Y < Box.GetCenter().Y + 30.f;
		const float Along = !bNose ? Box.Max.Y - 45.f : Lid.IsValid ? Lid.GetCenter().Y : Box.Min.Y + 70.f;
		return Moved(FVector3f(Blow.Point.X * 0.45f, Along, bNose && Lid.IsValid ? Lid.Max.Z - 8.f : Box.Min.Z + 0.45f * (Box.Max.Z - Box.Min.Z)));
	}
	return Moved(FVector3f(Blow.Point.X * 0.5f, Blow.Point.Y + Blow.Push.Y * 45.f, FMath::Max(Blow.Point.Z + 26.f, 14.f)));
}

FVector3f FGlpDamage::Moved(const FVector3f& Point) const
{
	FVector3f P = In(Point);
	for (const FGlpBlow& Blow : Blows)
	{
		FVector3f Move;
		Give(Frame(Blow), P, Move, nullptr, nullptr);
		P += Move;
	}
	return Out(P);
}

FVector3f FGlpDamage::Shift(const FVector3f& Point) const
{
	const FVector3f Start = In(Point);
	FVector3f P = Start;
	for (int32 i = 0; bBent && i < Blows.Num(); i++)
	{
		FVector3f Move;
		Give(Frame(Blows[i]), P, Move, nullptr, nullptr);
		P += Move * (i == Blows.Num() - 1 ? 1.f - FMath::Square(1.f - Growth) : 1.f);
	}
	return Out(P - Start);
}

TArray<FGlpDamage::FLoose> FGlpDamage::TakeLoose()
{
	return MoveTemp(Loosened);
}

TArray<FGlpDamage::FPane> FGlpDamage::TakePanes()
{
	return MoveTemp(Broken);
}
