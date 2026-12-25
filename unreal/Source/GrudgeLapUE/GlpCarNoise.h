#pragma once

#include "CoreMinimal.h"
#include "GlpSoundTools.h"
#include "grudgelap_physics.h"

/**
 * The player's car but for its engine: how loud and how high the tyres' recordings play, and the noises no recording
 * carries, the wind, the gears' whine, the anti-lock brakes' pump and the roadside throwing the car's own noise back. The repository's audio/TyreMix.cs and audio/BodyNoise.cs, which the Godot version plays and
 * whose remarks give the reasons and the measured figures, on what the simulation's C interface tells of the car.
 */
struct FGlpCarNoise
{
	/** What the simulation does not say of a catalogue car (by style; physics/Vehicle/VehicleSpec.cs, keep in step). */
	struct FCar
	{
		float Final;        // the final drive's ratio
		bool bFront;        // driven by the front wheels
		bool bAntiLock;
		float Torque;       // the engine's most, N m
		float Grip;         // the tyres' against the reference
		float PeakAngle;    // tangent of the slip angle at which a front tyre holds most, dry
		float Ratios[8];    // reverse, then first to seventh; 0 for a gear it has not
	};
	static const FCar& Car(int32 Style);

	/** The tyres' recordings in the order GlpAudio loads them. */
	enum ELoop { Roll, Squeal, Howl, Scrub, Gravel, Spray, Loops };

	/** What the audio thread needs of a frame. */
	struct FFrame
	{
		float Level[Loops] = {};
		float Pitch[Loops] = { 1.f, 1.f, 1.f, 1.f, 1.f, 1.f };
		float Speed = 0.f;       // the air's past the car, m/s
		float Abs = 0.f;         // how much the anti-lock modulator works, 0 to 1
		float AbsCycle = 0.f;    // its pressure's cycle, 0 to 1
		float Ratio = 0.f;       // of the gear in, 0 in neutral, negative in reverse
		float ShaftHz = 0.f;     // the gearbox's output shaft
		float Torque = 0.f;      // through the gears, share of the engine's most
		float Passing = 0.f;     // how strongly what stands by the road throws the noise back
		float PassGap = 2.f;     // m to it
		float PassSide = 0.f;    // -1 on the left to 1 on the right
		bool bInside = false;
	};

	/** Game thread: reads the car after a frame. bLive: it is being driven (a wreck, a finished credit's car and a parked one are silent). */
	void Read(const glp_state& State, const glp_car_spec& Spec, bool bLive, bool bInside, float DeltaSeconds, FFrame& Out);

	/** Audio thread: adds the synthesised noises to a stereo block, gliding from the last call's state. */
	void Render(const FFrame& To, float Volume, float* Out, int32 Frames);

private:
	// Game thread (TyreMix).
	float Following[Loops] = {};
	float LoopPitch[Loops] = { 1.f, 1.f, 1.f, 1.f, 1.f, 1.f };
	float AbsNow = 0.f, AbsPhase = 0.f;
	float LastSpin[4] = {};
	bool bSpinKnown = false;
	float ShaftNow = 0.f;

	// Audio thread (BodyNoise).
	struct FLevels
	{
		float Wind = 0.f, Centre = 150.f, Whine = 0.f, PairHz = 0.f, MeshHz = 0.f, Final = 0.f, FinalHz = 0.f, ShaftHz = 0.f, Abs = 0.f, Pass = 0.f, Delay = 0.f, Side = 0.f;
	};
	static FLevels LevelsOf(const FFrame& Frame, float Volume);
	FLevels Now;
	bool bStarted = false;
	GlpSound::FNoise Air{ 0x9E3779B9u }, Echo{ 0x2545F491u };
	GlpSound::FBiquad WindBand[2], WindLow[2], AbsTone, PassBand;
	float Gust = 1.f, GustTarget = 1.f;
	int32 GustCountdown = 0;
	double PairPhase = 0.0, MeshPhase = 0.0, FinalPhase = 0.0, ShaftPhase = 0.0, PumpPhase = 0.0;
	TArray<float> PassLine;
	int32 PassWrite = 0;
};
