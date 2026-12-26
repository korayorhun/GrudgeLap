#pragma once

#include "CoreMinimal.h"
#include "GlpSoundTools.h"
#include "grudgelap_physics.h"

class FGlpLibrary;

/**
 * What answers the car's own noise and knocks under its wheels (the Godot version's StructureAcoustics and
 * RoadsideEchoes): the decks it drives under, the joints where a deck meets the road, and what stands beside the road.
 * Game thread only, in the simulation's coordinates (metres; x right, y up, z forward).
 */
class FGlpStructures
{
public:
	struct FFound
	{
		bool bCovered = false;   // a deck keeps the rain off the car, however high it is
		float Echo = 0.f;        // how much of the car's noise comes back from what is over it, 0 to 1
		float Gap = 8.f;         // m from the road to that
		float Passing = 0.f;     // what stands beside the road, as FGlpCarNoise::FFrame has it
		float PassGap = 2.f;
		float PassSide = 0.f;
		float Joint = 0.f;       // how hard an axle has just gone over a joint, 0 to 0.7
	};

	/** Takes the session's roadside. Posts: the delineators' feet, which are the picture's alone (the simulation has none). */
	void Begin(const FGlpLibrary& Library, glp_session Session, const TArray<FVector3f>& Posts);

	void Find(const glp_state& State, const glp_car_spec& Spec, FFound& Out);

	/** How much of the sun comes past the decks to a point: none under a bridge, a quarter through the loop's steel grating, all of it in the open. Sun: the way towards it. Hills, trees and houses are left out. */
	static float SunAt(const FVector3f& Point, const FVector3f& Sun);

	/** Checks for -GlpSelfTest: adds what failed to Failures and returns how many checks ran. */
	static int32 SelfTest(TArray<FString>& Failures);

private:
	/** Something the noise comes back from: a round body of a radius, and how much of the noise a body of its size returns. */
	struct FReflector
	{
		FVector3f At;
		float Radius;
		float Size;
	};
	TArray<FReflector> Reflectors;
	float LastAlong[8][2] = {};   // each axle's way past each joint, m
	bool bJointsKnown = false;
};

/** The answer itself (audio thread): two reflections off the deck and the ground between, and the space under it ringing. */
class FGlpDeckEcho
{
public:
	/** Adds the echo of a mono block to a stereo one. Amount and Gap as FGlpStructures::FFound's, Level the share of it that is heard. */
	void Render(const float* In, float Amount, float Gap, float Level, float* Out, int32 Frames);

private:
	static constexpr int32 LineSize = 16384;   // 0.37 s: the second reflection from 30 m
	TArray<float> Line;
	int32 Write = 0;
	TArray<float> Tank[4];
	int32 At[4] = {};
	float Dull[4] = {};
	float AmountNow = 0.f, GapNow = 8.f;
	int32 Ringing = 0;   // samples until the space has rung out
};
