#pragma once

#include "CoreMinimal.h"
#include "GlpCamera.h"

/**
 * One picture of a stills run (0.90, -GlpStills=<file>): many cameras, hours, weathers and cars in one start of the
 * engine, so that a change of the scene can be judged from the same places every time.
 */
struct FGlpStill
{
	/** The picture's file name without its extension. */
	FString Name;
	/** A camera held in the world (eye=, at=, fov=), or one round the car (orbit=), or the game's own view (view=). */
	TOptional<FGlpShot> Camera;
	TOptional<FVector> Orbit;
	TOptional<EGlpView> View;
	/** GlpLook's choice, GLP_WEATHER_* and the catalogue's index; below zero what the picture before had. */
	int32 Light = -1;
	/** An hour by the clock (0.101), below zero none: light= gives one of the four again. */
	float Clock = -1.f;
	int32 Weather = -1;
	int32 Car = -1;
	/** From the seat: the head turned (degrees to the right and up) and moved (metres right, up, back), and another vertical field of view (0: the seat's). */
	FVector2D Look = FVector2D::ZeroVector;
	FVector Lean = FVector::ZeroVector;
	float Fov = 0.f;
	/** The car turned on its spot (degrees clockwise from above), to see its cabin with the sun from another side. */
	float Turn = 0.f;
	/** What the dials show: km/h, rpm, gear, and degrees of the front wheels to the right. */
	TOptional<FVector4> Drive;
	/** Seconds from the cut to the picture (the lighting's and the upscaler's histories need a second or two), or below zero the run's. */
	float Settle = -1.f;
	/** Console commands given at the cut, for comparisons in one run: "r.X:1;r.Y:0". They stay for the pictures after it. */
	TArray<FString> Commands;
};

namespace GlpStills
{
	/**
	 * One still a line, words of the form key=value parted by blanks; # starts a comment:
	 *   name=road_120 eye=110,1.9,-2.6 at=170,7,-2.6 fov=50 light=day weather=0 settle=2
	 *   name=nose orbit=150,8,6 car=3 clock=19:40
	 *   name=seat view=cockpit look=35,-20 lean=0.1,0,-0.2 fov=30 turn=90 drive=120,4200,4,3
	 * eye and at are simulation metres and fov a vertical field of view in degrees, as -GlpCamera's; orbit is -GlpOrbit's.
	 */
	TArray<FGlpStill> Load(const FString& File);
}
