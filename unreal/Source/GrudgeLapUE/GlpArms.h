#pragma once

#include "CoreMinimal.h"

class AActor;
class UPoseableMeshComponent;

/**
 * The driver's arms (0.92): gloves and sleeves with bones (Scripts/world/driver_arms.py), one mesh a car, which Scripts/world/cars.py lays into
 * the level under the car's root (tag GLP.Arms), made holding the rim with the wheel straight. The hands turn with the rim; the one that has
 * gone as far as an arm goes lets go and takes a new hold further back, so that the arms never cross, and on the wheel's way back both take
 * their own places again. The shoulders stand still and the elbows follow, two bones a side, by inverse kinematics. For a change of gear the
 * right hand goes to the lever and back. A hand on its way opens its fingers, and closes them where it arrives.
 *
 * Everything is reckoned in the car's frame (the root's: cm, x right, the nose at -y, z up), which is the mesh's own.
 */
class FGlpArms
{
public:
	/**
	 * Takes over the arms an actor of the level carries: a component whose bones the game sets stands in for the level's skeletal mesh. Nothing
	 * happens when the actor carries none, or one without the bones the game looks for.
	 */
	void Take(AActor* Part);

	bool IsTaken() const { return Mesh.IsValid(); }

	/**
	 * Moves the arms to a steering wheel turned by Angle (radians, clockwise for the driver). RimMade: the rim as it stood when the arms were made;
	 * RimAt: the rim as it stands in this car, turned by a given angle; ToDriver: the column's direction towards the driver. All in the car's frame.
	 * Called more than once in a frame, the last call counts.
	 */
	void Hold(const FTransform& RimMade, TFunctionRef<FTransform(float)> RimAt, const FVector& ToDriver, float Angle);

	/**
	 * The gear the car is in: when it changes, the right hand goes to the lever and back, in a car that has one (the arms' tag GLP.Knob=x,y,z, the
	 * knob's place in the car's frame, cm; the cars with paddles have none).
	 */
	void SetGear(int32 Gear);

	/** Both hands at their own places and whatever they were doing forgotten, for the next Hold. */
	void Rest()
	{
		Motion = Before = FMotion();
		FrameTime = -1.0;
		LeverUntil = 0.0;
		LastRim = FTransform(FVector(1.e6));
	}

	void Show(bool bShow);

private:
	struct FBone
	{
		FName Name;
		FTransform Made;   // in the mesh's frame, as it was made
	};
	struct FFinger
	{
		FBone Joints[3];
		FVector Hinge;   // what it opens about, in the mesh's frame, as it was made
	};
	struct FArm
	{
		FBone Upper, Fore, Twist, Hand;
		TArray<FFinger, TInlineAllocator<5>> Fingers;   // the thumb first; none in a mesh whose hands are in one piece
		float Opened = 0.f;                             // how far the fingers' bones were last set open, 0 to 1
	};
	/** How a hand holds the rim: Grip is the angle between its hold and its place at rest; while Step goes from 0 to 1 it is on its way there from the angle From. */
	struct FHold
	{
		float Grip = 0.f;
		float From = 0.f;
		float Step = 1.f;
		float Slid = 0.f;      // how much of the rim has slipped through it at its limits
		float Taken = 1.f;     // how much of the rim's way it went along with in the last frame, 0 to 1
	};
	struct FMotion
	{
		FHold Hands[2];        // the left, the right
		float Angle = 0.f;     // the wheel's, radians, clockwise for the driver
		float Rate = 0.f;      // how fast it turns, radians a second
		float Calm = 0.f;      // seconds it has stood near the middle
		float Away = 0.f;      // how far the right hand is on its way to the lever, 0 to 1
	};
	/** How far a hand (0 the left, 1 the right) is turned about the column with the rim at Angle, Passed seconds after the last time; it may take a new hold. */
	float Turn(int32 Side, float Angle, float Passed);

	TArray<FArm, TInlineAllocator<2>> Arms;   // the left, the right
	TWeakObjectPtr<UPoseableMeshComponent> Mesh;
	bool bShown = true;
	TOptional<FVector> Knob;
	int32 LastGear = MIN_int32;
	double LeverUntil = 0.0;   // the world's time until which the right hand is wanted at the lever
	/** The frame's time, its length, and the motion as it was before the frame, for a second call in it. */
	double FrameTime = -1.0;
	float FramePassed = 0.f;
	FMotion Before;
	FMotion Motion;
	/** What the bones were last set for: they are set again only when something has moved. */
	FTransform LastRim = FTransform(FVector(1.e6));
	FVector LastTurn = FVector(1.e6);
};
