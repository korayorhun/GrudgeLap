#pragma once

#include "CoreMinimal.h"
#include "GlpLook.h"

/**
 * A moment of the day under a weather (0.101), as far as the clock alone decides it: where the sun and the moon stand, which two photographs of the sky the moment lies between, and how much it has of
 * each of the four hours' looks.
 *
 * Until 0.100 a credit had four hours to choose from, each a still: a light, a sky and an exposure found for it (GlpLookFor). This is the day they were taken on. At the four hours' own clocks
 * (GlpLook::ClockAt) a moment is that hour and nothing else; between them it is made of both its neighbours. The four hours standing still do not come this way: they keep their own pictures.
 */
struct FGlpMoment
{
	/** Hours after midnight. */
	double Clock = 11.4;
	/** Degrees over the horizon, and round from north by east. */
	double SunUp = 43.0;
	double SunBearing = 143.9;
	double MoonUp = 13.9;
	double MoonBearing = 144.4;
	/** By EGlpHour, how much of each hour's look: they add up to one. */
	float Share[4] = { 1.f, 0.f, 0.f, 0.f };
	/** The two photographs (a dome's name in the level, GLP.Sky.<name>, or a file's, FGlpSkyMix), and how far the moment is from the first to the second. */
	const TCHAR* Sky = TEXT("day");
	const TCHAR* NextSky = TEXT("day");
	float SkyShare = 0.f;
	/** The cars', the yards' and the train's lamps are lit. */
	bool bLamps = false;

	float Of(EGlpHour Hour) const { return Share[static_cast<int32>(Hour)]; }

	/** What the four hours have, each by its share. At a named hour it is that hour's to the bit. */
	template <typename FunctionType>
	auto Mix(FunctionType&& Value) const
	{
		auto Sum = Value(EGlpHour::Day) * Of(EGlpHour::Day);
		for (const EGlpHour Hour : { EGlpHour::Sunrise, EGlpHour::Night, EGlpHour::Dusk })
		{
			Sum = Sum + Value(Hour) * Of(Hour);
		}
		return Sum;
	}

	/** The hour it has most of, for what knows the four alone. */
	EGlpHour Nearest() const;

	/** One of the four, standing still. */
	static FGlpMoment Named(EGlpHour Hour, int32 Weather);
};

namespace GlpDaylight
{
	/** TIME PASSES: how many times as fast as outside the window, and what the menu calls it. */
	struct FPace
	{
		float Times;
		const TCHAR* Name;
	};
	TConstArrayView<FPace> Paces();

	/** The moment at a clock's hour under a weather (glp_state.weather). */
	FGlpMoment At(double Clock, int32 Weather);

	/** A clock's hours brought back into one day. */
	double Wrapped(double Clock);

	/** Towards a light that stands so high and in that direction, in Unreal's axes. */
	FVector Towards(double Up, double Bearing);

	/** What a photographed clear sky lays on level ground, lux, by the sun's height. */
	float SkyLux(double SunUp);
	/** What the engine's own blue sky and the day's clouds lay on it. */
	float DaySkyLux(double SunUp);
	/** The light of a closed deck, as a share of its noon's. */
	float DeckShare(double Clock);

	/**
	 * The sun's light as it arrives, lux on what faces it, red, green and blue. Through: what the air leaves of a light so many degrees up; Above: the level's sun over the air, lux.
	 * The day's sun is the level's own. The low suns have been given less: the morning's by a share, the evening's, which stands behind a cloud's edge, as it arrives.
	 */
	FLinearColor Sunlight(const FGlpMoment& Moment, TFunctionRef<FLinearColor(double)> Through, float Above);
	/** The moon's share of its full light: none while there is any day in the sky. */
	float Moonlight(const FGlpMoment& Moment);

	/** The exposure (EV100) that shows a level ground in so many lux as a light meter would: the offset the clear day carries. */
	float Metered(float Lux);

	/** The photograph that comes after a moment's second one. */
	const TCHAR* After(const FGlpMoment& Moment, int32 Weather);

	/** The clock as the HUD and the menu write it: "06:36". */
	FString Text(double Clock);
	/** "6:36", "6.6" or "14"; below zero when it is none of these. */
	double Parse(const FString& Text);

	/** The LIGHT line's next stop, an hour by the clock or one of the named ones in its place, with RANDOM before midnight. Clock below zero: a named hour (or RANDOM), Choice. */
	void Step(int32& Choice, float& Clock, int32 Direction);

	int32 SelfTest(TArray<FString>& Failures);
}

/** What a moment gives the land, and the exposure for it. */
struct FGlpMomentLight
{
	/** Towards the one directional light, Unreal's axes, and what of it arrives on what faces it, lux. */
	FVector Towards = FVector::UpVector;
	FLinearColor Arrives = FLinearColor::Black;
	/** Lux: the sky's on level ground, and all of it as a camera's meter takes it. */
	float Sky = 0.f;
	float Ground = 0.f;
	/** How much of the sun is over the ridge, seen from the road. */
	float Seen = 1.f;
	/** The two photographs, times what their domes have in the level. */
	FLinearColor SkyGain = FLinearColor::White;
	FLinearColor NextSkyGain = FLinearColor::White;
	/** Stops from the level's exposure (FGlpLook::EvOffset). */
	float EvOffset = 0.f;
	/** What a puff of dust stands in under a clear sky (FGlpLook::AirLight); under a deck it is the deck's own mean light. */
	FLinearColor AirLight = FLinearColor::Black;
};

/**
 * The light of a whole day over one level under one weather, by the four hours' looks. The sun, the sky and the exposure in between are not a mixture of the hours' numbers, which are a hundred thousand
 * times apart: they are worked out from where the sun stands, and what was found for the four hours by eye (a picture two stops darker than a light meter would have it by night, one a little lighter by
 * day) goes over from hour to hour on top of that. At the four clocks the hours' own numbers come out.
 */
class FGlpDaylight
{
public:
	/** Looks: by EGlpHour, GlpLookFor's with the level's own values in the place of those below zero. Through and Above: GlpDaylight::Sunlight. */
	FGlpDaylight(int32 InWeather, TConstArrayView<FGlpLook> InLooks, TFunction<FLinearColor(double)> InThrough, float InAbove);

	FGlpMomentLight At(const FGlpMoment& Moment) const;
	/** The rest of the look, a mixture (EvOffset is At's). OpenSky: how much of the sky is the engine's own, which has its own air before the range (FGlpSkyMix). */
	FGlpLook Look(const FGlpMoment& Moment, float OpenSky) const;
	/** What the engine's air leaves of a light so many degrees up. */
	FLinearColor Through(double Up) const { return Air(Up); }

private:
	FGlpMomentLight Light(const FGlpMoment& Moment) const;

	int32 Weather = 0;
	FGlpLook Looks[4];
	TFunction<FLinearColor(double)> Air;
	float Above = 0.f;
	FLinearColor Noon = FLinearColor::White;   // the sun's light at the day's own hour
	float Darker[4] = {};                      // by hour: stops from the light meter's exposure
	FLinearColor AirShare[4];                  // and the light in the air as a share of the sun's and the sky's
};
