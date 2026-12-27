#pragma once

#include "CoreMinimal.h"
#include "GlpCamera.h"
#include "GlpCrashSound.h"
#include "GlpDamage.h"
#include "Math/RandomStream.h"
#include "UObject/StrongObjectPtr.h"
#include "grudgelap_physics.h"

class AActor;
class FGlpCarView;
class FGlpLibrary;
class UDecalComponent;
class UInstancedStaticMeshComponent;
class UMaterialInterface;
class UMaterialParameterCollection;
class UPointLightComponent;
class UStaticMeshComponent;

namespace GlpCrashScene
{
	/**
	 * False while the crash scene and the damage are being made (0.93): the game then has no FGlpCrash, and every place that asks for one goes 0.90.0's way (the replay's crane, the
	 * traffic, the train and the herd as the simulation has them, no gauge). The switch -GlpCrashScene shows them in a build that ships without.
	 */
	constexpr bool Ready = true;
	bool On();
}

/** The light a frame's smoke and dust stand in (AGlpGame's hour and weather). */
struct FGlpCrashLight
{
	FVector Towards = FVector::UpVector;       // the sun or the moon
	FLinearColor Air = FLinearColor::Black;    // cd/m2, FGlpLook::AirLight
	bool bSun = true;                          // a light with a direction; false under a closed deck
	float Ev = 14.f;                           // the hour's exposure, EV100
	float Shutter = 0.1f;                      // the share of a thirtieth of a second
};

/** A bay of a fence that stands: its ends on the ground, cm, and how high its top rail is over them. */
struct FGlpFence
{
	FVector From, To;
	double Top = 0.0;
	bool bRails = false;
};

/**
 * The crash (T5) and the knocks before one (T6): what is seen of them.
 *
 * The simulation gives a crash two seconds in which the wreck slides on (its phase is already the replay's), then plays the last ten seconds back. It hands out only the player's
 * recorded pose, so everything else is recorded here, every frame: the car with its wheels, the traffic, the train and the herd. The replay is this recording, with the
 * first second after the blow at a third of its speed; what flies and burns is not recorded but played again from the blow, which is why all of it comes from the blow's own seed.
 *
 * From the seat the two seconds are the driver's: the head thrown forward, the bonnet folding up before the glass, the glass a web of cracks, fire behind it.
 *
 * Command line for automated runs: -GlpCrashAt=<seconds of driving> steers the car into the next solid thing at full throttle from that moment, -GlpKnockAt=<seconds> at a speed it survives;
 * with -GlpCrashInto=car the next car on the road takes the place of the solid thing; -GlpBlow=<kind>:<m/s>[:<bearing>] strikes the car by itself at that moment instead (trunk, wall, car, corner; the bearing in degrees from the nose, clockwise), for pictures of the same blow again and again.
 * -GlpCrashPlan=<step>+<step>+... does several in one run, a step being <seconds>:<what>[:<m/s>[:<bearing>]][/<view>] with solid, traffic and truck (steered into, a crash; truck: a truck or a bus), graze (steered into, a knock) or a kind of
 * -GlpBlow's (a knock out of nowhere), the view chase, film or cockpit.
 * -GlpDamaged=<0..1> has the car as worn out as that from the start (steam from three fifths on, the gauge). -GlpRoll: whatever it hits, the wreck rolls over; -GlpWheelOff: it loses a wheel.
 * -GlpCrashShots=<s>+<s>+... takes pictures that long after the first blow, or after every step's (Saved/Screenshots/Glp/crash_[<step>_]<s>.png), and quits half a second after the last.
 */
class FGlpCrash
{
public:
	FGlpCrash(AActor* Owner, const FGlpLibrary* Library);
	~FGlpCrash();

	/** A new credit in this car. */
	void Begin(glp_session Session, int32 Car, FGlpCarView* View, const glp_car_spec& Spec);
	/** The session is about to go. */
	void End();

	/** The test switches' hands on the wheel and on the camera's button, before the simulation's step. */
	void Drive(glp_inputs& Controls, const glp_state& State, float Driven, EGlpView& Seen);

	/** After the simulation's step: records the frame, takes its knocks and its crash. */
	void Watch(const glp_state& State, float DeltaSeconds);

	/**
	 * What the simulation's rigid car leaves out of a blow: it stops where it touches, while a real one goes on by as much as its nose folds up; and with its nose held, its tail comes up
	 * and falls back on its springs. Moves the state so, the wreck's two seconds long.
	 */
	void Carry(glp_state& State) const;
	/** The wreck for the camera behind it: that one looks on the way it looked at the blow, and stays level, however the wreck turns and tumbles. */
	FTransform Followed(const FTransform& Car) const { return FTransform(Heading, Car.GetLocation()); }

	/** The two seconds in which the wreck slides on, seen as the drive was. */
	bool Wrecked() const { return bWrecked; }
	/** The replay is on screen. */
	bool Replays() const { return bReplays; }
	/** It is seen from the place somebody stood at with a camera, from a second before the blow on. */
	bool Stood() const { return bReplays && Stand.IsSet(); }
	/** The recorded time that is on screen, s: the drive's own, or where the replay stands. */
	double Moment() const { return bReplays ? Shown : Clock; }
	/** The recorder's own time, which stands at its end while the replay runs. */
	double Recorded() const { return Clock; }
	/** How much time passes on screen in one of the clock's seconds: less in the replay's slow one, none where nothing was recorded. */
	float Pace() const;
	/** The state to draw: in the replay the recorded car. */
	void Fill(glp_state& State) const;
	/** The others as they were (the replay); false: ask the simulation. */
	bool Others(int32 Kind, TArray<glp_body>& Out, int32& Count) const;
	enum : int32 { Drones, Wagons, Herd, Kinds };

	/** The replay's camera: the crane until just before the blow, then one that stood by the road. */
	FGlpShot Shot(const FGlpCameraRig& Rig, const glp_state& State);

	/** Everything that is seen moves on. After the car is placed and the camera. */
	void Tick(float DeltaSeconds, const FGlpShot& Eye, bool bInside, const FGlpCrashLight& Light);

	/** The head's throw for the rig: true once for a crash (the car's Godot frame: right, up, back). */
	bool TakeThrow(FVector3f& Push, float& Speed);
	/** True once when the replay has come to the blow: it is heard again. */
	bool TakeBang();
	/** Dust from the ground and splinters where something beside the road breaks: the way it goes on (cm/s), how much dust there is (0..1), how many splinters and their colour (linear). */
	void Shatter(const FVector& At, const FVector& Goes, float Dust, int32 Count, const FLinearColor& Colour);
	/** What that costs the car: a dent and its paint where it was struck. Velocity: the car's there, cm/s; Depth: cm. */
	void Scuff(const FVector& At, const FVector& Velocity, float Depth);

	/** What is heard of the frame that Tick has just moved. What sounds once is told once. */
	void TakeSound(FGlpCrashHeard& Out);

	/** 0..1 for the gauge. */
	float Damage() const { return Gauge; }
	/** The red edge a knock leaves for a third of a second, 1..0. */
	float Flash() const { return KnockFlash; }
	/** The cut from the wreck to the replay, and to the road again: how black the picture is. */
	float Black() const { return Dark; }
	/** The exposure the fire asks for, EV100: a camera stops down before a fire at night, and more so from the seat, a metre and a half before it. The hour's own when nothing burns. */
	float Ev(float Hours) const;
	/** The exposure at which this fire's own light looks as it does on a photograph taken by it, EV100. */
	float FullEv() const { return bSeat ? 9.3f : 7.8f; }
	/** The share of its light a fire throws on what stands round it at the exposure the camera has: what the camera does not stop down the fire gives up. */
	float Dimmed(float Ev) const { return FMath::Min(1.f, FMath::Pow(2.f, Ev - FullEv())); }
	/** The lamps of the struck end are gone. */
	bool LampsBroken() const { return bLamps; }
	/** This wheel has come off. */
	bool WheelGone(int32 Index) const { return Roller.Index == Index; }

	/** The game's answer for a drone: the car it is drawn by, and the level's car that is a copy of. Null for a truck or a bus, which have no crash file. */
	TFunction<FGlpCarView*(int32 Drone, FGlpCarView*& Like)> AskDrone;
	/** The same for a truck or a bus, of which AskDrone knows nothing. */
	TFunction<FGlpCarView*(int32 Drone, FGlpCarView*& Like)> AskHeavy;
	/** What stands beside the road (FGlpRoadside): the foot of the pole, or of the tree, near a place, both in the simulation's coordinates; what a place in its list is, GLP_ROADSIDE_*. */
	TFunction<bool(const FVector& Here, bool bTree, FVector& Foot)> AskTrunk;
	TFunction<int32(int32 Index)> AskRoadside;
	/** The wreck stands on one of the level's instances: true when that is a marker post, which has been laid flat and will be stood up again. */
	TFunction<bool(const UStaticMeshComponent* Rows, int32 Index, const FVector& Goes)> LayPost;
	/** Whether a place in the car's frame is inside its body, cm: a fence's splinters end there, or they would lie on the dashboard. */
	TFunction<bool(const FVector& Local)> AskInCar;
	/** Whether a place in the car's frame is behind its glass or under its roof; the way out (car's frame) and how far it is, cm. */
	TFunction<bool(const FVector& Local, FVector& Out, double& Deep)> AskInCabin;
	/** How far ahead of a place, m, something beside the road still stands within Wide to both sides of a way (simulation's axes). */
	TFunction<double(const FVector& Place, const FVector& Way, double Wide)> AskFreeWay;
	/** The fences that stand near a place, cm: the replay's camera does not look through them. */
	TFunction<void(const FVector& Centre, double Radius, TArray<struct FGlpFence>& Out)> AskFences;
	/** This drone was struck by the crash on screen: its lamps are out (a truck's or a bus's only when it was struck on its front). */
	bool DroneHit(int32 Drone) const { return (Hit.bShown || Hit.bDark) && Hit.Drone == Drone; }

	FGlpDamage& Body() { return Metal; }

private:
	struct FRecord
	{
		double Time = 0.0;
		FVector Position = FVector::ZeroVector;     // the simulation's, m
		FQuat Turn = FQuat::Identity;               // the simulation's
		FVector Velocity = FVector::ZeroVector;
		float Speed = 0.f, Steer = 0.f, Damage = 0.f, Rpm = 0.f;
		FVector Plain = FVector::ZeroVector;       // position and turn before Thrown laid the blow's own motion over them
		FQuat PlainTurn = FQuat::Identity;
		float Spin[4] = {}, Travel[4] = {};
		int32 Contact[4] = {};
		int32 Soil = 0;                            // how many of the wheels are on the plain
		bool bTrain = false;
		TArray<glp_body> Bodies[3];
	};
	/** A sheet of pictures of one simulated fire, smoke or dust (Scripts/world/crash_fluid.py), as its material says. */
	struct FSheet
	{
		TStrongObjectPtr<UMaterialInterface> Material;
		int32 Pictures = 0;
		float Rate = 30.f, Wide = 1.f, Tall = 1.f;
		float Glow = 60000.f;                      // cd/m2 of its brightest flame at a heat of 1
		bool bFine = false;                        // its material draws flames finer than the pictures' cells (crash.py, Fine)
	};
	enum ESheet : int32 { Burst, Engine, Puff, Dirt, Steam, Sheets };
	struct FCloud
	{
		int32 Sheet = 0;
		FVector Foot = FVector::ZeroVector;        // cm; the middle of the picture's lower edge
		FVector Velocity = FVector::ZeroVector;    // cm/s
		float Halt = 0.4f;                         // s in which the air takes the speed away
		FVector Drift = FVector::ZeroVector;       // cm/s it goes on with
		FVector Lean = FVector::UpVector;          // the way it rises
		float Age = 0.f, Life = 1.f, Wait = 0.f;
		float Pace = 1.f;                          // of the pictures
		float Start = 0.f;                         // the first picture, s
		float Size = 1.f, Grow = 0.f;              // of the sheet's own; more a second
		float Swell = 0.f;                         // s in which it comes up to that size
		float Opacity = 1.f, Heat = 1.f, In = 0.05f, Away = 0.3f;
		float Flash = 0.f;                         // so many times hotter in its first moment
		FLinearColor Tint = FLinearColor::White;
		bool bFlip = false, bLoops = false;
		bool bOnCar = false;
		FVector3f Seat = FVector3f::ZeroVector;    // in the car's frame, cm, when it rides on the car
	};
	struct FSpark
	{
		FVector Position, Velocity;
		float Age = 0.f, Life = 0.f, Heat = 2000.f, Wide = 0.1f;
	};
	struct FBit
	{
		FVector Position, Velocity;
		FQuat Turn;
		FVector Spin;                              // rad/s
		FVector Size;                              // cm
		FLinearColor Colour;
		float Rough = 0.5f, Bounce = 0.35f, Age = 0.f;
		bool bRests = false;
		bool bGlass = false;                       // heard when it lands
		bool bSplinter = false;                    // of a fence: the oldest go when there are too many, so that a crash has its own
		bool bOutside = true;                      // the cabin keeps it out; a side window's crumbs fall into it
	};
	/**
	 * The drone that was struck. The simulation keeps it in its lane and has it drive on after the crash (a drone has no other motion); a car hit at such a speed slides, turns and
	 * stops, bent where it was hit. So from the blow on it is moved here, and recorded so.
	 */
	struct FStruckCar
	{
		int32 Drone = INDEX_NONE;
		FGlpBlow Blow;                             // in its own frame
		FVector Position, Velocity;                // the simulation's, m
		FVector Up = FVector::YAxisVector;
		FVector Into = FVector::ZeroVector;        // the way into the player's car while both noses fold up, m
		FQuat Turn = FQuat::Identity;
		double Yaw = 0.0, Spin = 0.0;              // rad, rad/s, about its own up
		double Height = 0.0, Moved = 0.0;          // over the ground; the clock it was last moved at
		bool bGround = true;                       // it follows the ground; on a bridge the deck's plane
		bool bBends = false, bShown = false;
		FGlpCarView* Car = nullptr;
		// A truck or a bus. It hardly feels a car and keeps its lane, its driver on the brakes; what ran into it is held off by its face, or pushed along by it.
		bool bHeavy = false, bDark = false;        // dark: its front lamps are broken
		FVector Half = FVector::ZeroVector;        // half its width, its height, half its length, m
		int32 Face = 2;                            // which of its axes the struck face looks along: 0 a flank, 2 its front or its back
		double Pace = 0.0, Gone = 0.0;             // m/s; m along the lane since the blow
		TArray<TPair<double, FTransform>> Lane;    // the simulation's way for it from there on, by the metres
	};
	/**
	 * The player's wreck where the simulation's own motion will not do. Two that meet at such a speed that nobody survives it are not pushed there at all, and drove on through each other;
	 * a truck keeps its lane and came through the wreck; and after two seconds the simulation stops, whatever still tumbles. The simulation's space, m and s.
	 */
	struct FWreck
	{
		enum EWay : uint8 { Simulated, Slides, Tumbles };
		EWay Way = Simulated;
		FVector Place = FVector::ZeroVector, Speed = FVector::ZeroVector;
		FVector Spin = FVector::ZeroVector;        // rad/s, about the world's axes
		FQuat Turn = FQuat::Identity;
		FVector Slope = FVector::YAxisVector;      // the ground's normal under it
		FVector Laid = FVector(1e9), Level = FVector::YAxisVector;      // the ground's plane under it: a point of it and its normal, asked for again when it has moved on
		double Brake = 7.0;                        // m/s2
		double Moved = 0.0;                        // the clock it was last moved at
		double Lift = 0.0;                         // m: how much higher than the land's own height the road lies there
		bool bDeck = false;                        // on a bridge: the ground's height is the land's
		double Deck = 0.0;                         // that bridge's height there
	};
	/** A wheel that the crash tore off: it hops and rolls away by itself, steers the way it leans, and falls over when it has grown slow. */
	struct FRoller
	{
		int32 Index = INDEX_NONE;
		FVector Hub, Velocity;                     // cm, cm/s
		double Heading = 0.0, Lean = 0.0, Falls = 0.0;      // rad: the car's yaw it would sit on, over to its right; rad/s
		double Rolled = 0.0, Spin = 0.0, Radius = 30.0;
	};
	struct FPart
	{
		TWeakObjectPtr<UStaticMeshComponent> Mesh;
		FVector Centre;                            // of mass, world cm
		FQuat Turn;
		FVector Velocity, Spin;
		FVector Middle;                            // the mesh's own frame: its middle and half its size
		FVector Half;
		float Still = 0.f;
		float Rang = 1.f;                          // s since a landing of it was heard
	};

	/**
	 * A plant near the crash. A bush or a tuft that the wreck comes to stand on is pressed down, or it would stand up through the seats and the bonnet; and all of them, trees too, are what the
	 * camera by the road looks for a gap between.
	 */
	struct FPlant
	{
		TWeakObjectPtr<UInstancedStaticMeshComponent> Rows;
		int32 Index = 0;
		FTransform Rest;                           // its own, in the rows' frame
		FVector Foot = FVector::ZeroVector;        // world, cm
		float Tall = 0.f, Wide = 0.f;              // cm; half its width
		float Top = 0.f, Spread = 0.f;             // the same of the whole plant: a tree is two rows, its leaves and its wood
		float Hangs = 0.f;                         // cm over its foot: how low the whole plant's leaves reach
		bool bTree = false;                        // the whole plant stops a car, whichever of its rows this is
		bool bHolds = false;                       // a trunk or a stump, solid for the car
		bool bPatch = false;                       // a patch of the meadow, metres wide
		bool bPressed = false;                     // flat under the wreck, or taken out of the view
		bool bChanged = false;                     // not as it grew: to be put right again
	};

	/**
	 * What the car ran into, as it is seen to stand there: what flies is stopped by it, and its face takes the car's paint. A truck or a bus takes its box along with it. World space, cm.
	 */
	struct FStopper
	{
		bool bKnown = false, bRound = false, bMoves = false;
		FVector Foot = FVector::ZeroVector;        // the middle of its foot
		FQuat Turn = FQuat::Identity;
		FVector Half = FVector::ZeroVector;        // half its width both ways; Z: the whole of its height
		double Radius = 0.0;                       // a round one's
		double Flare = 0.0, FlareTall = 1.0;       // how much wider that one stands on the ground, and how high up it has lost that
		double Clear = 0.0;                        // what lies lower passes under it
		FVector Out = FVector::ZeroVector;         // level, from its struck face to the car
		FVector Face = FVector::ZeroVector;        // the struck place on it
		FVector Velocity = FVector::ZeroVector;
		double Back = 0.0;                         // cm/s along Out: how fast the car itself is taken back by it
	};

	/** What a wreck leaves on the road and on what it struck (crash.py, M_CrashTrace): there from the blow on, in the wreck's two seconds and again in the replay. */
	enum EMark : int32 { Litter, Spill, RubberLeft, RubberRight, Scored, Scar, Marks };
	struct FTraces
	{
		bool bLaid = false, bNose = false;
		float Age = 0.f, Rests = 0.f;              // s since the blow; since the wreck came to a stand
		float Much = 1.f;                          // how hard it was
		double Side = 1.0;                         // of the car the water runs off to where the road is flat: 1 its right
		FTransform Car;                            // the car as it was struck
		FVector Away = FVector::ZeroVector;        // level, from what was struck to the car
		FVector Place = FVector::ZeroVector;       // the litter's middle
		FVector Spring = FVector::ZeroVector, Runs = FVector::ZeroVector;      // where the water comes down, and the way it runs off
		FLinearColor Paint = FLinearColor::Black;
		double Long[3] = {};                       // cm: how far the front tyres and the nose have come over the road
		float Told[Marks] = {};                    // what each decal has been told last
	};

	void LoadSheets();
	void FindRows();
	void FindPlants(const FVector& From, const FVector& To);
	void PressPlants();
	void ClearView();
	void RaisePlants(bool bForget);
	/** The bare mesh of a struck conifer's wood (Scripts/world/crash_prepare.py, trees); empty for any other plant. */
	static FString BareOf(const UStaticMesh* Wood);
	bool ShowBare(const FPlant& Plant);
	uint8 BoughsIn(const FGlpBlow& Blow);
	TArray<TWeakObjectPtr<UStaticMeshComponent>> BareTrees;      // before the replay's camera, in the place of their wood's row
	TSharedPtr<struct FStreamableHandle> BareFetched;
	double Hidden(const FVector& Eye, const FVector& Seen, const TArray<struct FGlpFence>& Fences) const;
	/** It is the tree the car has run into: its leaves' row or its wood's. */
	bool Met(const FPlant& Plant) const { return Stopper.bKnown && !Stopper.bMoves && FVector::DistSquared2D(Plant.Foot, Stopper.Foot) < FMath::Square(60.0); }
	FVector ChooseStand(double First, double Final, bool bEnd) const;
	/** What the replay's camera by the road is there to see: from one moment of the recording to another. The bushes before that are out of the picture (ClearView). */
	double SeesFrom = 0.0, SeesTo = 0.0;
	bool bCleared = false;
	void Record(const glp_state& State, float DeltaSeconds);
	void GoOn();
	const FRecord* At(double Time, FRecord& Between) const;
	double Recorded(float ReplayTime) const;
	double SurgeShare(double Time) const;
	double Nodded(double Time) const;
	void Thrown(double Time, FVector& Position, FQuat& Turn, float Travel[4]) const;
	FTransform CarNow() const;
	FVector Outline(double& Forward) const;
	FGlpBlow FindBlow(const glp_state& State, int32& Drone);
	void HitDrone(FGlpBlow& Blow, const glp_state& State, int32 Drone);
	void MoveStruck(FRecord& Frame, bool bSimulated);
	void MoveHeavy(FRecord& Frame, bool bSimulated);
	void TakeWreck(const FGlpBlow& Blow, const glp_state& State, const FVector& Was);
	void MoveWreck(double Seconds);
	void Slide(double H);
	void Tumble(double H);
	void HoldOff();
	double Land(const FVector& Place, double Otherwise) const;
	double Under(const FVector& Place, double Otherwise, FVector& Normal) const;
	FVector SlopeAt(const FVector& Place) const;
	double OverLand(const FVector& Place, const float Travel[4]) const;
	void Settle(float Travel[4], double Share) const;
	double Lies() const;
	double BrakeFor(const FVector& Place, const FVector& Speed) const;
	double LiftAt(const FVector& Place, double Otherwise) const;
	bool StruckPose(FTransform& Pose, FVector& Velocity) const;
	void Take(const FGlpBlow& Blow, bool bAgain);
	void Play(const FGlpBlow& Blow);
	void Clear(bool bAll);
	double Floor(const FVector& Point) const;
	void AddCloud(FCloud Cloud);
	void ThrowSparks(const FVector& From, const FVector& Along, float Speed, int32 Count, float Spread);
	void ThrowBits(const FVector& From, const FVector3f& Spread, const FVector& Along, float Speed, int32 Count, int32 Kind);
	void ThrowParts(FGlpDamage& From, const FTransform& Car, const FVector& Goes, const FVector& Went);
	void ThrowPanes(FGlpDamage& From, const FTransform& Car, const FVector& Velocity);
	static void PushWheels(const FGlpDamage& Bent, FGlpCarView* Car, int32 Lost);
	int32 WheelLost(const FGlpBlow& Blow) const;
	void LetWheelGo(const FTransform& Car, const FVector& Velocity);
	void MoveWheel(float DeltaSeconds);
	void LeaveDrone();
	void MoveParts(float DeltaSeconds);
	void MoveBits(float DeltaSeconds);
	/** What flies against the windscreen, the side glass or the roof goes off them again: they are still there. */
	void OffCabin(FVector& Position, FVector& Velocity) const;
	void MoveSparks(float DeltaSeconds, const FGlpShot& Eye, const FGlpCrashLight& Light);
	void FindStopper(const FGlpBlow& Blow, const glp_state& State);
	void PlaceStopper();
	double StopperRadius(double Height) const;
	bool StoppedBy(FVector& Place, FVector& Velocity, double Thick, double Bounce) const;
	FVector OffFace(const FVector& Velocity) const;
	FLinearColor PaintNow() const;
	void WipeTraces();
	void LeaveTraces(const FGlpBlow& Blow, const FTransform& Car);
	void MoveTraces(float Passes);
	void LayMark(EMark Which, const FVector& Middle, const FVector& Along, double HalfWide, double HalfLong, float Amount);
	void ShowMark(EMark Which, const FTransform& Where, float Amount);
	void MoveClouds(float DeltaSeconds, const FGlpShot& Eye, bool bInside, const FGlpCrashLight& Light);
	void Smoulder(float DeltaSeconds, const FGlpCrashLight& Light);
	void Shine(float DeltaSeconds, const FGlpCrashLight& Light);
	void Listen(float Passes, float Pace);
	void Photograph(float DeltaSeconds);
	void ReadTests();
	void Tested(const FGlpBlow& Blow);

	TWeakObjectPtr<AActor> Owner;
	const FGlpLibrary* Library = nullptr;
	glp_session Session = 0;
	FGlpCarView* View = nullptr;
	glp_car_spec Spec{};
	FGlpDamage Metal, Theirs;            // the player's car; the drone it struck
	FStruckCar Hit;
	FWreck Wreck;
	double Caught = 1.0;                 // the share of the two cars' widths that met
	double GoesBy = 0.0;                  // 1, -1: the player's car gets past the other on its right, its left
	FQuat Heading = FQuat::Identity;     // the way the car went when it was struck, level (Unreal)

	// The recording: a ring of the last quarter of a minute.
	TArray<FRecord> Ring;
	int32 Next = 0, Held = 0;
	double Clock = 0.0;                  // s of recorded time
	double Struck = -1.0;                // the crash, on that clock
	double Shown = 0.0;                  // where the replay stands
	float Lead = 8.f;                    // s of the replay before the blow
	FVector Surge = FVector::ZeroVector; // the way into what was struck while the nose folds up, m, the simulation's
	float SurgeSeconds = 0.05f;
	double Nod = 0.0;                    // rad: how far the tail comes up; below 0 the nose, struck from behind
	int32 Lost = INDEX_NONE;             // the wheel the crash tore off
	FRoller Roller;
	TArray<FGlpBlow> Blows;              // the credit's, repaired after a replay
	int32 Replayed = 0;                  // how many of them the replay has come past
	bool bWrecked = false, bReplays = false, bWasReplay = false, bWasOver = false;
	FRecord Now;                         // the replay's frame

	// What flies.
	FSheet Pictures[Sheets];
	bool bSheets = false;
	TArray<FCloud> Clouds;
	TArray<TStrongObjectPtr<UStaticMeshComponent>> Cards;
	TArray<FSpark> Sparks;
	/** Where the eye was when the sparks were last drawn: their streaks are their way past it. */
	FVector SparkEye = FVector::ZeroVector;
	FQuat SparkEyeTurn = FQuat::Identity;
	TArray<FBit> Bits;
	TArray<FPart> Parts;
	TStrongObjectPtr<UInstancedStaticMeshComponent> SparkMesh, ShardMesh, CrumbMesh;
	TStrongObjectPtr<UPointLightComponent> FireLight;
	FStopper Stopper;
	bool bHeld = false;                  // what is being thrown comes off a car that something has stopped
	FTraces Traces;
	TStrongObjectPtr<UDecalComponent> MarkCards[Marks];
	TStrongObjectPtr<UMaterialParameterCollection> Collection;
	FRandomStream Chance;
	TArray<TWeakObjectPtr<UInstancedStaticMeshComponent>> PlantRows;     // the level's bushes and grass
	TArray<FPlant> Plants;
	UE::Tasks::TTask<TArray<FPlant>> PlantTask;
	bool bRowsKnown = false;

	// The fire on the car.
	float Fire = 0.f;                    // how much of it burns, 0..1
	float FireAge = -1.f;                // s since it caught, < 0: none
	FVector3f FireSeat = FVector3f::ZeroVector;
	FVector FirePlace = FVector::ZeroVector;
	float Flicker = 1.f, SmokeDue = 0.f, SteamDue = 0.f, ScrapeDue = 0.f, DustDue = 0.f;
	float FireLit = 0.f;                 // the light it throws, share of its full
	bool bSeat = false;                  // the last picture was the driver's

	float Gauge = 0.f, KnockFlash = 0.f, Dark = 0.f;
	float LastDamage = 0.f;
	bool bLamps = false, bThrow = false, bBang = false;
	FVector3f ThrowPush = FVector3f::ZeroVector;
	float ThrowSpeed = 0.f;
	FVector CarVelocity = FVector::ZeroVector;   // cm/s, of the car on screen
	double DeckHeight = -1e9;
	double Raised = 0.0;                         // cm: how much higher than the land's own height what is seen of the road lies where the car was struck
	TArray<FBox> Slabs;                          // the level's paved places that are one flat slab, world, cm
	FVector Site = FVector::ZeroVector;          // where the car was struck, cm
	bool bShardsShown = false, bSparksShown = false;

	// What the ear is told.
	FGlpCrashHeard Sound;
	float SoilHeard = 0.f;                       // 0 a road, 1 the plain: under the wheels when they last stood on it
	double Clears = 1e3;                         // cm: how far a car that lies or rolls is off the ground
	float SinceSlam = 1.f;                       // s

	// The camera by the road.
	TOptional<FVector> Stand;
	FVector Watched = FVector::ZeroVector;
	bool bWatched = false, bSecond = false;
	bool bSlides = false;                // the wreck comes to rest somewhere else than where it was struck

	// The test switches.
	struct FTest
	{
		float At = 0.f;                          // s of driving
		bool bCrash = true, bIntoCar = false, bHeavy = false;    // what the car is steered into; bHeavy: a truck or a bus
		float Speed = 0.f, Bearing = 0.f;        // over 0: struck out of nowhere, that fast
		EGlpStruck Kind = EGlpStruck::Trunk;
		TOptional<EGlpView> View;
	};
	TArray<FTest> Tests;
	int32 TestNow = 0;
	float Driven = 0.f, TestDamage = 0.f;
	bool bTestTold = false;
	TArray<float> Shots, ShotsDue;
	float SinceBlow = -1.f;
};
