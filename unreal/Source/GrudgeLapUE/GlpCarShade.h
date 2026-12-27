#pragma once

#include "CoreMinimal.h"

class AActor;
class UDecalComponent;
class UWorld;

/**
 * The sky a car takes from the ground round it (0.98). A car on the road is dark underneath, darkest where a tyre meets the asphalt, and the dark ends within a metre of it: without that
 * it looks laid over the picture, most of all where the sun casts no shadow that says where it stands. Lumen has too few rays for it and its occlusion on the screen reaches too short.
 * So every car carries a decal under itself whose material (M_CarShade, Scripts/world/shade.py) works the car's box and its four tyres out as what they are, a part of the sky that is not there.
 */
class FGlpCarShade
{
public:
	/** Lays the shade under a car: its body's box, the ground its wheels stand on and its four hubs (front left, front right, rear left, rear right), all in the root's frame, cm (x right, the nose at -y). */
	void Lay(AActor& Root, const FBox& Body, float Ground, TConstArrayView<FTransform> Hubs);

	/** Only under a car that stands on its wheels: one that flies or lies on its roof has none. */
	void Show(bool bStands);

	/** Takes the shades of the cars that are parked in the level (Scripts/world/shade.py, tag GLP.CarShade) into the list of those the hour changes. */
	static void Adopt(UWorld& World);

	/** For every car, now and later: which share of the light on level ground is the sky's. What the sun gives, a car takes by its shadow. */
	static void SetSkyShare(float Share);

private:
	TWeakObjectPtr<UDecalComponent> Card;
	bool bShown = true;
};
