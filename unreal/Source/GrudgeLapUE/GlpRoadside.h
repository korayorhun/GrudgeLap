#pragma once

#include "CoreMinimal.h"
#include "GlpCamera.h"
#include "GlpCrashSound.h"
#include "Math/RandomStream.h"
#include "UObject/StrongObjectPtr.h"
#include "grudgelap_physics.h"

class AActor;
class FGlpLibrary;
class UInstancedStaticMeshComponent;
class UMaterialInterface;
class UStaticMesh;
class UStaticMeshComponent;

/**
 * What stands beside the road and gives way: fences, gates, letter boxes, marker posts and sawhorses; and the poles and trees, which do not.
 *
 * The level says where they are (the tags GLP.Roadside.<kind> on the actors that carry them, Scripts/world/built.py), the simulation which of them the car has struck: so what is struck is what is
 * seen. Nothing is cut or bent here. The whole thing goes and what was made of it beforehand comes in its place (Scripts/world/rural_parts.py: hidden actors tagged GLP.Part.<name>, with where the
 * piece stood in the whole, GLP.PartStood), every piece from where it was, so that the first picture after the blow still holds together.
 *
 * A piece is a box with its weight spread evenly, as the crash's parts are (FGlpCrash::MoveParts), and moves in steps of a 240th of a second whatever the picture's rate. It meets the ground and the
 * car, which is two rounded bodies there, its lower half and its cabin: what comes before them is thrown ahead, lifted over the bonnet or turned aside, and is never seen inside. What lies still
 * costs nothing.
 *
 * What the simulation has broken is out of its way until the next credit, so nothing that looks solid may stay behind: a post that a standing bay still leans on stays, one between two broken bays
 * goes with the second of them.
 *
 * Command line for automated runs: -GlpRoadsidePlan=<s>:<what>[@<km/h>][:<degrees>][/<view>] with marker, sign, box, wire, rail, gate, sawhorse or pole puts the car that many seconds into the drive 12 m
 * before the nearest of them that it can run up to, lets it go with that speed (80) after a moment, square to it or so many degrees off, and leaves the wheel alone; several with + between them; the view chase, film or cockpit.
 * The step look puts it back to where the last run-up began, or look:<m> so far beyond it, and lets it stand there, for what lies about afterwards.
 * -GlpRoadsideShots=<s>+<s>+... takes pictures that long after each touch (Saved/Screenshots/Glp/roadside_[<step>_]<s>.png) and quits half a second after the last.
 */
class FGlpRoadside
{
public:
	FGlpRoadside(AActor* Owner, const FGlpLibrary* Library);
	~FGlpRoadside();

	/** A new credit: all of it stands, and the simulation is told where. Before the session's first step. */
	void Begin(glp_session Session);
	/** The session is about to go. */
	void End();

	/** The test switches' hands on the wheel and on the camera's button, before the simulation's step. True when the car has just been put somewhere else: the camera's springs are to forget where it was. */
	bool Drive(glp_inputs& Controls, const glp_state& State, float Driven, EGlpView& Seen);

	/** After the simulation's step: what of it gave way. Moment: the recorded time (FGlpCrash::Moment). */
	void Watch(const glp_state& State, double Moment);

	/** The car as it is drawn. */
	struct FCar
	{
		FTransform Pose;
		FBox Body = FBox(ForceInit);           // its own frame, cm: x right, the nose at -y, z up
		FVector Cowl = FVector::ZeroVector;    // the windscreen's lower edge there
		bool bReplays = false;                 // it is the recording's
	};
	/** What flies moves on; after the car is placed. Passes: s that pass for it, fewer than the clock's in the replay's slow second. Moment: the recorded time that is on screen. */
	void Tick(float Passes, double Moment, const FCar& Car);

	/** What is heard of the frame that Tick has just moved, after what the crash has told. */
	void TakeSound(FGlpCrashHeard& Out);
	/** A sawhorse is heard as planks: the clang of a sign, which the simulation takes it for, is not its own. */
	bool Silences(int32 Prop) const { return Horses.Contains(Prop); }
	/** The head's throw for the rig, true once for what the car has just struck (the car's Godot frame: right, up, back). */
	bool TakeJolt(FVector3f& Push, float& Speed);

	/** The nearest of what never gives way to a place of the simulation's (m): the foot of a pole, or with bTree of a tree. False when none stands within 8 m. */
	bool Holds(const FVector& Here, bool bTree, FVector& Foot) const;
	/** The fences and gates that stand within Radius of a place (cm). */
	void Fences(const FVector& Centre, double Radius, TArray<struct FGlpFence>& Out) const;
	/** How far ahead of a place, m, something still stands within Wide to both sides of a way (simulation's axes); 1000 where nothing does. Marker posts lie down and hold nobody. */
	double FreeWay(const FVector& Place, const FVector& Way, double Wide) const;
	/** Whether a place in the car's frame is inside its body, cm. */
	bool InCar(const FVector& Local) const { return Inside(Local, 3.0, 0, nullptr, nullptr) || Inside(Local, 3.0, 1, nullptr, nullptr); }
	/** Whether it is behind the car's glass or under its roof; the way out and how far it is. */
	bool InCabin(const FVector& Local, FVector& Out, double& Deep) const { return Inside(Local, 2.0, 1, &Out, &Deep); }
	/** What a place in the simulation's list is (GLP_ROADSIDE_*); -1 for none. */
	int32 KindOf(int32 Index) const { return Things.IsValidIndex(Index) ? Things[Index].Kind : -1; }
	/** A wreck comes to stand on one of the level's instances: a marker post is laid flat and answers true, anything else is left to the caller. */
	bool Press(const UStaticMeshComponent* Mesh, int32 Index, const FVector& Goes, double Moment);

	/** The game's dust and chips for something that breaks: where, how fast it goes on (cm/s), how much dust (0..1), how many chips, and their colour (linear). */
	TFunction<void(const FVector& At, const FVector& Goes, float Dust, int32 Chips, const FLinearColor& Colour)> Burst;
	/** What it does to the car's own metal: where, how fast the car was there (cm/s), how deep a dent (cm). Not told again in the replay, which knows the blow. */
	TFunction<void(const FVector& At, const FVector& Velocity, float Depth)> Dent;

	/** Checks for -GlpSelfTest, on a fence, posts and pieces of its own: adds what failed to Failures and returns how many checks ran. */
	static int32 SelfTest(AActor* Owner, const FGlpLibrary* Library, TArray<FString>& Failures);

private:
	/** The most pieces there are at once; the oldest is taken again. */
	static constexpr int32 MostPieces = 220;

	/** The instances of one mesh, or one mesh by itself. */
	struct FRows
	{
		TWeakObjectPtr<UStaticMeshComponent> Mesh;
		bool bRows = false;
		int32 Look = 0;                                    // the variant: the number its mesh's name ends with, 0 without one
		bool bWhite = false, bSteel = false, bSign = false;      // a white marker; a steel gate, a fence on steel posts; a road sign, which gives way as a marker does
		FBox Box = FBox(ForceInit);                        // cm
		TWeakObjectPtr<UInstancedStaticMeshComponent> Lines;     // a fence's wires as lines, as many pieces for every bay and in the bays' order (built.py, fence_lines): they come and go with it
	};
	/** One of them; its place in Things is its place in the simulation's list. */
	struct FThing
	{
		int32 Kind = 0;
		int32 Rows = 0, Index = 0;
		FVector Foot = FVector::ZeroVector, Far = FVector::ZeroVector;     // cm, on the ground: its ends
		int32 Before = INDEX_NONE, After = INDEX_NONE;     // the bays that end at its foot and that begin at its far end
		int32 Ends[2] = { INDEX_NONE, INDEX_NONE };        // the fence's own end pieces there
		FTransform Rest;                                   // the instance as it stood, in its rows' frame, once it is broken
		int32 By = INDEX_NONE;                             // in Broken: what broke it; none while it stands
	};
	/** A mesh that pieces are made of. */
	struct FPart
	{
		FString Name;
		TStrongObjectPtr<UStaticMesh> Mesh;
		TArray<TStrongObjectPtr<UMaterialInterface>> Materials;
		FBox Box = FBox(ForceInit);                        // in Fit's size, cm
		FTransform Stood = FTransform::Identity;           // where it was in the whole, in that mesh's own space
		FVector Fit = FVector::OneVector;                  // the size it was laid down in
		double Mass = 0.0;                                 // kg
		bool bOneWay = false;                              // it lies truly on one side alone, its -Z
	};
	/** How a piece moves. */
	enum class EWay : uint8
	{
		Flies,       // freely, until it lies
		Stands,      // stays where a neighbour still needs it, or in the ground
		Falls,       // a marker post, pressed flat about its foot
		Slackens,    // strands of wire that drop where they hung
	};
	struct FPiece
	{
		int32 Part = INDEX_NONE;
		int32 Slot = INDEX_NONE;                           // the component that shows it
		int32 Cause = INDEX_NONE;                          // in Broken
		int32 Bay = INDEX_NONE;                            // of one that stands: the bay whose post it is; none for a stub, which stays
		int32 Left = INDEX_NONE;                           // in Broken: what has taken a standing one away again
		EWay Way = EWay::Flies;
		FVector Scale = FVector::OneVector;                // of the mesh
		FVector Low = FVector(-1.0), High = FVector(1.0);  // its box about its middle of mass, cm
		FVector Centre = FVector::ZeroVector, Velocity = FVector::ZeroVector, Spin = FVector::ZeroVector;     // of that middle: cm, cm/s, rad/s
		FQuat Turn = FQuat::Identity;
		FVector Ease = FVector::ZeroVector;                // how easily it turns about its own axes: one over the inertia of a unit mass, 1/cm2
		double Drag = 0.0;                                 // of the air, 1/cm
		double Ground = 0.0;                               // cm, under its middle
		FVector Normal = FVector::UpVector;
		FVector Asked = FVector(1e9);                      // where the ground was last asked for
		FVector2D AskedAlong = FVector2D(1.0, 0.0);
		FVector From = FVector::ZeroVector;                // where it stood
		double Lift = 0.0;                                 // cm: by how much the ground is drawn higher there than the simulation has it
		double Angle = 0.0, Swing = 0.0;                   // a falling post's, rad over the ground and rad/s; how much taller than it lies a slackening wire is, and was at first
		float Waits = 0.f;                                 // s until it is let go
		float Age = 0.f, Still = 0.f;                      // s
		float Carried = 0.f, Touched = -1.f;               // s that it has been with the car; its age when the car touched it last
		bool bRests = false;
	};
	/** A component of the pool. */
	struct FSlot
	{
		TStrongObjectPtr<UStaticMeshComponent> Mesh;
		int32 Part = INDEX_NONE;
		bool bUsed = false;
	};
	/** Something that gave way, in the order it did. */
	struct FBroken
	{
		int32 Thing = INDEX_NONE;                          // none: a sawhorse
		int32 Horse = INDEX_NONE;                          // the prop's number
		FVector At = FVector::ZeroVector, Velocity = FVector::ZeroVector;    // cm, cm/s: the car's there before it lost any
		double Time = 0.0;
		uint32 Seed = 1;
		bool bPressed = false;                             // by a wreck that came to stand on it: neither heard nor felt
	};
	/** A rounded box of the car's, in its frame, cm. */
	struct FHull
	{
		FVector Middle = FVector::ZeroVector, Half = FVector::OneVector;
	};
	struct FTest
	{
		float At = 0.f, Speed = 80.f / 3.6f, Askew = 0.f;  // s of driving, m/s, degrees off square (of a look: m further on)
		int32 Kind = GLP_ROADSIDE_RAIL_FENCE;
		TOptional<EGlpView> View;
	};
	/** Of a test: a sawhorse, which is a prop of the simulation's and none of its roadside things; the step look. */
	static constexpr int32 Sawhorse = 100, Aftermath = 101, RoadSign = 102;

	void ReadTests();
	void Gather();
	void Join();
	void FindHorses();
	bool PlaceCar(const FTest& Test, const glp_state& State, float Speed);
	void NextTest();
	void Photograph(float Passes);

	FTransform Whole(const FThing& Thing) const;
	void Show(FThing& Thing, int32 By);
	void ShowHorse(int32 Prop, bool bShow);
	void StandAll();
	void Strike(int32 Cause, float Waits);
	void BreakFence(int32 Cause, float Waits, bool bRails);
	void BreakGate(int32 Cause, float Waits);
	void BreakBox(int32 Cause, float Waits);
	void LayFlat(int32 Part, int32 Cause, const FTransform& Post, float Waits);
	void BreakHorse(int32 Cause, float Waits);
	void StandPost(int32 Bay, int32 Cause, float Waits, bool bStays);
	void TakeEnd(int32 End, int32 Cause, float Waits);
	void Splinter(const FVector& At, int32 Count, int32 Cause, float Waits, double Lift);

	int32 Named(const FString& Name) const;
	int32 PartOf(const TCHAR* Prefix, int32 Number) const;
	int32 AnyOf(const TCHAR* Prefix);
	FPiece* Add(int32 Part, int32 Cause, const FTransform& At, EWay Way, float Waits, double Lift);
	void Fling(FPiece& Piece, const FBroken& By, double Rise);
	int32 TakeSlot(int32 Part);
	UStaticMeshComponent* Make(int32 Part);
	void LeaveSlot(FPiece& Piece);
	void Draw(FPiece& Piece, double Ahead);
	void Move(FPiece& Piece, double H, const FTransform& Car, const FVector& Going, const FVector& Turning);
	static void Steer(FPiece& Piece, double H);
	bool MeetGround(FPiece& Piece);
	bool MeetCar(FPiece& Piece, bool bLies, const FTransform& Car, const FVector& Going, const FVector& Turning);
	static void Hit(FPiece& Piece, const FVector& Arm, const FVector& Normal, const FVector& Other, double Bounce, double Grip);
	void AskGround(FPiece& Piece);
	double Floor(double X, double Y) const;
	double LiftAt(const FVector& Foot) const;
	bool Inside(const FVector& Local, double Thick, int32 Hull, FVector* Normal, double* Deep) const;
	float TouchedAt(const FBroken& One, const FTransform& Was, const FTransform& Now) const;
	void Hear(FGlpCrashHeard::EOnce What, const FVector& At, double Speed);
	void BeginReplay(double From);
	void EndReplay();

	TWeakObjectPtr<AActor> Owner;
	const FGlpLibrary* Library = nullptr;
	glp_session Session = 0;

	// The level's.
	bool bGathered = false;
	TArray<FRows> Rows;
	TArray<FThing> Things;
	TArray<FThing> Ends;                              // the pieces a fence ends with, which the simulation does not know
	TArray<FPart> Parts;
	TMap<FString, TArray<int32>> Groups;              // the parts whose names differ only in their number
	TArray<TWeakObjectPtr<AActor>> HorseActors;
	TMap<int32, TWeakObjectPtr<AActor>> Horses;       // the sawhorses by the simulation's props

	// The credit's.
	TArray<FBroken> Broken;
	TArray<int32> Due;                                // in Broken: what the picture still to come has to show
	TArray<FPiece> Pieces;
	TArray<FSlot> Pool;
	FRandomStream Chance;
	double Owed = 0.0;                                // s the pieces are behind the picture
	FTransform CarWas;
	bool bCarKnown = false;
	FHull Hulls[2];
	bool bMoving = false;
	bool bFull = false;                               // the pool has run out before: told once

	// The replay.
	bool bReplays = false;
	double ReplayAt = 0.0;
	TArray<FPiece> Kept;                              // the pieces as they lay when it began
	TArray<int32> KeptEnds;
	int32 Again = 0;                                  // the next of Broken that it comes to

	// What the ear and the head are told.
	struct FHeard
	{
		FGlpCrashHeard::EOnce What;
		FVector3f At;
		float Hard;
	};
	TArray<FHeard> Sounds;
	double Clock = 0.0;
	double LastHeard = -1.0;
	FVector3f JoltPush = FVector3f::ZeroVector;
	float JoltSpeed = 0.f;

	// The test switches.
	TArray<FTest> Tests;
	int32 TestNow = 0;
	bool bPlaced = false, bOff = false;               // the car stands before the thing; it has been let go
	FVector3f RunUpFrom = FVector3f::ZeroVector;      // the simulation's x and z, m, and the heading, degrees
	float SincePlaced = 0.f, SinceTouch = -1.f;
	TArray<float> Shots, ShotsDue;
};
