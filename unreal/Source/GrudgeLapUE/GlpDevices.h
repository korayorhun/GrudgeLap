#pragma once

#include "CoreMinimal.h"

/** One game controller that is not a pad (0.100): a steering wheel's base, a set of pedals, a shifter. A set is often two or three of these, each on a plug of its own. */
struct FGlpDevice
{
	static constexpr int32 MostAxes = 8, MostButtons = 128;
	FString Id;                      // its kind (maker and product) and, among several of a kind, which: the same after every start and in every socket
	FString Name;                    // what its maker calls it
	bool bThere = false;             // plugged in and answering
	int32 AxisCount = 0;
	int32 ButtonCount = 0;
	float Axes[MostAxes] = {};       // -1 to 1 over each axis's range; an axis it has not got stays 0
	bool bHasAxis[MostAxes] = {};
	uint32 Buttons[MostButtons / 32] = {};
	int32 Hat = -1;                  // the direction cross: degrees clockwise from up, -1 let go

	bool Button(int32 Index) const { return Index >= 0 && Index < MostButtons && (Buttons[Index / 32] >> (Index % 32) & 1) != 0; }
	int32 FirstButton() const;
};

/**
 * Reads the wheels, pedals and shifters that Windows has, with DirectInput 8 and no word about any maker (0.100; docs/design.md says why this way of the four). Pads that
 * XInput reads are left out, so that no pad is heard twice.
 *
 * Nothing here runs until Open: a player without a wheel pays nothing. Looking for devices takes Windows up to a second and is done on a thread of its own; reading those that
 * are there takes some microseconds and is done on the frame that uses it, so nothing lies between the wheel and the picture.
 */
class FGlpDevices
{
public:
	FGlpDevices();
	~FGlpDevices();

	/** Begins to look and to listen; a second call does nothing. From the game's thread. */
	void Open();
	void Close();
	bool IsOpen() const { return State != nullptr; }

	/** Reads every device; once per frame. */
	void Poll();

	/** What there is, in the order it was found. A device that has been pulled out stays, with bThere false. */
	const TArray<FGlpDevice>& All() const { return Devices; }
	const FGlpDevice* Find(const FString& Id) const;
	/** The first look is still under way. */
	bool IsLooking() const;

	static int32 SelfTest(TArray<FString>& Failures);

private:
	struct FState;
	FState* State = nullptr;
	TArray<FGlpDevice> Devices;
};
