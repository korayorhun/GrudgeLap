#pragma once

#include "CoreMinimal.h"
#include "Tasks/Task.h"
#include "UObject/StrongObjectPtr.h"

class AActor;
class FGlpCarView;
class UMaterialInstanceDynamic;
class UMaterialInterface;
class UStaticMesh;
class UStaticMeshComponent;
struct FStreamableHandle;

/** What struck the car: its shape decides how the metal gives way. */
enum class EGlpStruck : uint8
{
	Trunk,    // a tree: the nose folds round it
	Corner,   // a building's corner, a beam's end
	Post,     // a sign's post, a gate's
	Wall,     // a barn's side, the ground, a rail along the flank
	Car,      // another car's bumper: as wide as a car, no higher than its bonnet
	Cow,      // something soft and heavy
	Rail,     // a fence, a gate, a letter box: wood and thin sheet that breaks on the bumper, and strikes no sparks
};

/** One blow, in the car's own frame (cm: x right, the nose at -y, z up). */
struct FGlpBlow
{
	FVector3f Point = FVector3f::ZeroVector;
	FVector3f Push = FVector3f(0.f, 1.f, 0.f);   // the way the metal goes, a unit vector into the car
	float Depth = 10.f;                           // cm
	float Speed = 0.f;                            // m/s, closing
	EGlpStruck Struck = EGlpStruck::Wall;
	uint32 Seed = 1;
	double Time = 0.0;                            // on the recorder's clock (FGlpCrash)
	bool bCrash = false;
	uint8 Boughs = 0;                             // the side windows that a struck tree's boughs have come in through: 1 the left one, 2 the right one
};

/**
 * The car's damage as it is seen (T6): the body bent where it was struck, its paint broken down to the primer and the metal along the creases and where something scraped, the
 * parts that came off, the glass.
 *
 * A sound car is the level's own (Nanite) and pays nothing. From the first blow on the car is drawn by the meshes of its crash file (Scripts/world/crash_prepare.py): the same
 * body with its triangles cut finer, without Nanite, in the same materials, its vertices moved here, on the processor, and written into the meshes' own buffers. Neither a
 * material that pushes vertices in (world position offset) nor Nanite's displacement would do: Nanite draws a flat door as two triangles, which have nothing to bend, and every
 * material of every car would need the field in its shader for as long as the car exists. Moved once on the processor (a hundredth of a second in the background), a dent costs
 * the card nothing more afterwards.
 *
 * The field is a buckling sheet's, not a dent's from a stamp: the metal in front of what struck is pushed along with it, what lies behind is squeezed, and since steel does not
 * get shorter the length that is lost goes into folds, a large one across the bonnet and small ones on it (GlpDamage.cpp, Give).
 */
class FGlpDamage
{
public:
	~FGlpDamage();

	/**
	 * The car now driven: its crash file's meshes are fetched in the background (the tag GLP.Crash= on its root, Scripts/world/crash.py). Like: the level's car that this one is a
	 * copy of (a drone's), whose tags name the file. The meshes are written to, so two cars of a kind cannot both be bent.
	 */
	void TakeCar(FGlpCarView* Car, FGlpCarView* Like = nullptr);

	/** Forgets the car; the level's own meshes are back. */
	void Leave();

	/** The meshes are there. */
	bool Ready() const { return bReady; }

	/** The level has a crash file for it (it may still be on its way). */
	bool HasFile() const { return !Names.IsEmpty() && !Own.IsEmpty(); }

	/** The car as it stands after these blows, at once. None: sound. */
	void Stand(TArray<FGlpBlow> Blows);

	/** One more blow: the metal gives way within Seconds of the time Tick is told (a fifteenth of a second, more in slow motion). */
	void Strike(const FGlpBlow& Blow, float Seconds);

	/** Time passes for the metal; bInside: seen from the driver's seat, which does not see the shell but the bonnet once it has come up. */
	void Tick(float DeltaSeconds, bool bInside);

	/** The sound body in the wreck's place, for the showroom, which may open over one; the next Tick shows again what the car has taken. */
	void Rest();

	/** A part that has come off since the last call: the component that drew it, hidden now (its mesh, bent as it is, and its materials are for a copy that flies), and where it was. */
	struct FLoose
	{
		TWeakObjectPtr<UStaticMeshComponent> Like;
		FVector3f Centre = FVector3f::ZeroVector;    // in the car's frame, cm
		FVector3f Size = FVector3f::ZeroVector;
	};
	TArray<FLoose> TakeLoose();

	/** The panes the last blow broke, by kind: "rear", "left", "right" and a "lamp" fall to crumbs, "screen" stays, a web of cracks. Emptied by the call. */
	struct FPane
	{
		FString Kind;
		FBox3f Box = FBox3f(ForceInit);              // in the car's frame, cm
		bool bRed = false;                           // a tail lamp's
	};
	TArray<FPane> TakePanes();

	bool ScreenCracked() const { return bScreen; }
	/** Where the windscreen was hit, in the car's frame (the web's middle). */
	FVector3f ScreenHit() const { return Web; }

	/** Soot on what burns: 0 none .. 1 black round the place the fire sits. */
	void Char(float Amount, const FVector3f& Seat);

	/** Bent at all (the crash meshes are on screen). */
	bool Bent() const { return bBent; }
	/** It has run into something narrow (a trunk, a corner, a post), which draws more of a car with it than its own width. */
	bool Drawn() const { return Blows.ContainsByPredicate([](const FGlpBlow& Blow) { return Blow.bCrash && (Blow.Struck == EGlpStruck::Trunk || Blow.Struck == EGlpStruck::Corner || Blow.Struck == EGlpStruck::Post); }); }
	/** The body's box in the car's frame, cm. */
	FBox3f Body() const { return Box; }
	/** How the field moves a point of the car: for the lamps' cards. */
	FVector3f Moved(const FVector3f& Point) const;
	/** Where a fire comes out after this blow, in the car's frame, cm: just under the fold of the bonnet, which hides where the flames begin from ahead and from the seat; else from the struck place. */
	FVector3f Hearth(const FGlpBlow& Blow) const;
	/** The way it has gone by now, cm: while the metal still gives way a part of it (what hangs on the metal goes along). */
	FVector3f Shift(const FVector3f& Point) const;

private:
	struct FVertex
	{
		FVector3f P, N, T;
		float Crease = 0.f, Contact = 0.f, Strain = 0.f;
	};
	struct FPiece
	{
		FString Name;
		TStrongObjectPtr<UStaticMesh> Mesh;
		TWeakObjectPtr<UStaticMeshComponent> Shown;
		TArray<FVertex> Rest, From, To;
		TArray<FColor> Colour;          // the file's own, for the materials that read it
		TArray<uint8> Skin;             // the vertices whose material shows damage; 2: whose colour is the paint's own
		TArray<int8> Hand;              // the tangent frame's handedness
		FBox3f Box = FBox3f(ForceInit);
		bool bPart = false, bPane = false, bLid = false, bGone = false;
		bool bUploaded = false;         // the buffers hold something else than Rest
		bool bChanged = false;          // To differs from From
	};
	struct FWork;                       // what the background task hands back
	struct FFrame;                      // a blow as Give reads it

	FFrame Frame(const FGlpBlow& Blow) const;
	static bool Give(const FFrame& B, const FVector3f& P, FVector3f& Move, float* Crease, float* Contact, float* Strain = nullptr);
	static void Crumple(FFrame& B);
	static bool FoldLid(const FFrame& B, const FVector3f& P, FVector3f& Move, float* Crease, float* Contact, float* Strain = nullptr);
	static void Bend(const FFrame& B, TArray<FVertex>& Vertices, const FPiece& Piece, bool& bAny);

	void Shed(const FGlpBlow& Blow, const FFrame& B, bool bTell);
	void Fetched();
	void Swap(bool bCrashMeshes);
	void Dress();
	void Upload(FPiece& Piece, float Share);
	void Collect(bool bWait);
	bool Compiling();

	FGlpCarView* Car = nullptr;
	TWeakObjectPtr<AActor> Root;
	TArray<TWeakObjectPtr<UStaticMeshComponent>> Own;        // the level's meshes that the crash file stands in for
	TArray<TUniquePtr<FPiece>> Pieces;
	TArray<TStrongObjectPtr<UMaterialInstanceDynamic>> Hurt;
	TStrongObjectPtr<UMaterialInterface> HurtSolid, HurtTextured, CrackedGlass;
	TWeakObjectPtr<UStaticMeshComponent> Cracks;             // the windscreen's web: the pane once more, before its own glass, which goes on mirroring the sky
	TStrongObjectPtr<UMaterialInstanceDynamic> CrackLook;
	TSharedPtr<FStreamableHandle> Fetching;
	TArray<FString> Names;
	FString Folder;
	FBox3f Box = FBox3f(ForceInit), Lid = FBox3f(ForceInit);      // the body's and the bonnet's
	TArray<FGlpBlow> Blows;            // what the car has taken
	TArray<FLoose> Loosened;
	TArray<FPane> Broken;
	UE::Tasks::TTask<void> Task;
	TSharedPtr<FWork> Work;
	TArray<TPair<FGlpBlow, float>> Waiting;   // blows that came while the meshes or the task were not ready
	float Growth = 1.f, GrowSeconds = 0.f;
	float SootAmount = 0.f, SootShown = 0.f;
	FVector3f SootSeat = FVector3f::ZeroVector;
	FVector3f Web = FVector3f::ZeroVector;
	double AskedAt = 0.0;              // s: since when the first blow waits for the pipelines
	bool bReady = false, bBent = false, bInsideNow = false, bScreen = false;
	bool bCabin = false;               // the cabin is part of the body
	bool bRests = false;               // the showroom has the sound body on screen (Rest)
};
