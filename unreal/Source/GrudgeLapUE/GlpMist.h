#pragma once

#include "CoreMinimal.h"

class AActor;

/**
 * Ground mist (0.98): the night's cold air that still lies along the creek and at the feet of the groves when the sun comes up. A handful of the engine's local fog
 * volumes, lit by the hour's sun and sky, in places Scripts/world/mist.py picks and checks: none of them lies between a driver and the road.
 */
namespace GlpMist
{
	/**
	 * Lays the banks as thick as their table says times this, or takes them away at zero; Colour is what the drops give back of the light. They belong to the keeper and go with it.
	 * The engine lights them without a shadow: Own is their brightness (cd/m2) for as much of that light as a hill keeps from them, which the caller has taken out of the colour (0.101).
	 */
	void Lay(AActor& Keeper, float Thickness, const FLinearColor& Colour, const FLinearColor& Own = FLinearColor(0.f, 0.f, 0.f));
}
