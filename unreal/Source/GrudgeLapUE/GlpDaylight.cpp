#include "GlpDaylight.h"

#include "GlpSpace.h"

namespace
{
	/** The middle of July in the valley: 43.8 degrees north, and the sun at its highest at half past one by the mountains' summer time. */
	constexpr double Latitude = 43.8;
	constexpr double Declination = 22.5;
	constexpr double Noon = 13.53;

	/**
	 * The level's own day has its sun 43 degrees up at 11:24, where the almanac has 56: every photograph and every shade of the clear day was found under that sun, so the day keeps it, and the sun climbs less
	 * and less the higher it stands. Below ten degrees it goes as the almanac says.
	 */
	constexpr double Flattening = 0.00618;

	/** Stops (FGlpDaylight::At). */
	constexpr float Twilight = 0.4f;

	struct FPoint
	{
		double Clock;
		double Value;
	};

	double Almanac(double Clock)
	{
		const double Angle = FMath::DegreesToRadians(15.0 * (Clock - Noon));
		double SinLatitude, CosLatitude, SinTilt, CosTilt;
		FMath::SinCos(&SinLatitude, &CosLatitude, FMath::DegreesToRadians(Latitude));
		FMath::SinCos(&SinTilt, &CosTilt, FMath::DegreesToRadians(Declination));
		return FMath::RadiansToDegrees(FMath::Asin(SinLatitude * SinTilt + CosLatitude * CosTilt * FMath::Cos(Angle)));
	}

	double AlmanacBearing(double Clock)
	{
		const double Angle = FMath::DegreesToRadians(15.0 * (Clock - Noon));
		const double Up = FMath::DegreesToRadians(Almanac(Clock));
		const double East = -FMath::Cos(FMath::DegreesToRadians(Declination)) * FMath::Sin(Angle);
		const double North = (FMath::Sin(FMath::DegreesToRadians(Declination)) - FMath::Sin(FMath::DegreesToRadians(Latitude)) * FMath::Sin(Up)) / FMath::Cos(FMath::DegreesToRadians(Latitude));
		return FRotator::ClampAxis(FMath::RadiansToDegrees(FMath::Atan2(East, North)));
	}

	double SunUpAt(double Clock)
	{
		const double Up = Almanac(Clock);
		return Up - Flattening * FMath::Square(FMath::Max(Up - 10.0, 0.0));
	}

	/** Round the clock from point to point, without a corner at any of them. */
	double Round(TConstArrayView<FPoint> Points, double Clock)
	{
		const int32 Count = Points.Num();
		int32 Next = 0;
		while (Next < Count && Points[Next].Clock <= Clock)
		{
			Next++;
		}
		const auto At = [&Points, Count](int32 Index)
		{
			const int32 Turns = FMath::FloorToInt32(static_cast<double>(Index) / Count);
			const FPoint& Point = Points[Index - Turns * Count];
			return FPoint{ Point.Clock + 24.0 * Turns, Point.Value };
		};
		const FPoint A = At(Next - 2), B = At(Next - 1), C = At(Next), D = At(Next + 1);
		const double Length = C.Clock - B.Clock;
		const double Share = (Clock - B.Clock) / Length;
		return FMath::CubicInterp(B.Value, (C.Value - A.Value) / (C.Clock - A.Clock) * Length, C.Value, (D.Value - B.Value) / (D.Clock - B.Clock) * Length, Share);
	}

	/**
	 * The hours' suns stand where the roads and the photographs asked for them, not where the almanac has them: 20 degrees further round at sunrise and in the day, 9 less at dusk. The day keeps to them
	 * and goes over from one to the next.
	 */
	double SunBearingAt(double Clock)
	{
		static const FPoint Off[] = { { 1.53, 6.0 }, { 6.6, 85.0 - AlmanacBearing(6.6) }, { 11.4, 143.9 - AlmanacBearing(11.4) }, { 15.6, 9.0 }, { 20.25, 285.0 - AlmanacBearing(20.25) }, { 22.82, 0.0 } };
		return FRotator::ClampAxis(AlmanacBearing(Clock) + Round(Off, Clock));
	}

	/** From nought to one between two clocks. */
	float Ramp(double Clock, double From, double To)
	{
		return static_cast<float>(FMath::Clamp((Clock - From) / (To - From), 0.0, 1.0));
	}

	/** Straight between the logarithms: what the light does, by the sun's height or by the clock. */
	double Logs(TConstArrayView<FPoint> Points, double At)
	{
		if (At <= Points[0].Clock)
		{
			return Points[0].Value;
		}
		for (int32 i = 1; i < Points.Num(); i++)
		{
			if (At < Points[i].Clock)
			{
				const double Share = (At - Points[i - 1].Clock) / (Points[i].Clock - Points[i - 1].Clock);
				return FMath::Exp(FMath::Lerp(FMath::Loge(Points[i - 1].Value), FMath::Loge(Points[i].Value), Share));
			}
		}
		return Points.Last().Value;
	}

	struct FSkyAt
	{
		double Clock;
		const TCHAR* Sky;
	};

	/**
	 * The clear day's photographs, each at the time by the clock when its sun stands where it was taken. The night's hangs until the first grey, the day's clouds (over the engine's own blue) from eight in
	 * the morning until half past six.
	 */
	constexpr FSkyAt ClearSkies[] = { { 4.25, TEXT("night") }, { 5.15, TEXT("dawn") }, { 5.95, TEXT("first") }, { 6.6, TEXT("sunrise") }, { 7.05, TEXT("sunrise.2") }, { 8.1, TEXT("day") }, { 18.3, TEXT("day") },
		{ 19.25, TEXT("dusk.2") }, { 20.25, TEXT("dusk") }, { 21.05, TEXT("sunset") }, { 21.65, TEXT("evening") }, { 22.6, TEXT("night") } };
	/** Under a deck there is one by day and one by night. */
	constexpr FSkyAt GreySkies[] = { { 4.6, TEXT("grey_night") }, { 5.7, TEXT("grey") }, { 21.0, TEXT("grey") }, { 22.0, TEXT("grey_night") } };
	constexpr FSkyAt RainSkies[] = { { 4.6, TEXT("grey_night") }, { 5.7, TEXT("rain") }, { 21.0, TEXT("rain") }, { 22.0, TEXT("grey_night") } };

	TConstArrayView<FSkyAt> SkiesOf(int32 Weather)
	{
		return Weather == GLP_WEATHER_DRY ? TConstArrayView<FSkyAt>(ClearSkies) : Weather == GLP_WEATHER_RAIN ? TConstArrayView<FSkyAt>(RainSkies) : TConstArrayView<FSkyAt>(GreySkies);
	}

	/** What a dome of the level lays on level ground, lux (Scripts/world/dress.py SKIES); a file's picture is made for one (sky_clock.py). */
	float OwnLux(const TCHAR* Sky)
	{
		const FString Name(Sky);
		return Name.StartsWith(TEXT("sunrise")) ? 5000.f : Name.StartsWith(TEXT("dusk")) ? 5500.f : Name == TEXT("night") ? 0.10f : Name == TEXT("grey") ? 12000.f : Name == TEXT("rain") ? 7500.f : Name == TEXT("grey_night") ? 0.35f : 1.f;
	}

	/**
	 * Lux as a camera's meter takes them, that is as if all it saw were land: half its picture is the sky, five times as bright as land that has nothing but its light, and the land is half what lies level and
	 * half what stands up in the sun. By the level ground alone an afternoon was a stop too dark; by the land alone the sky went white when the sun left the road. This one gives the hand-found exposures of
	 * the day, the sunrise and the dusk to half a stop.
	 */
	float Meter(float Sky, float OnLand, float Light, float Sine)
	{
		const float Level = OnLand + Light * Sine, Upright = 0.6f * OnLand + Light;
		return 2.5f * Sky + 0.25f * (Level + FMath::Max(Level, Upright));
	}

	/** How much of the sun is over the ridge: the Tetons stand six degrees over the plain, the hills in the east three. The land beyond casts its own shadow; this is for the exposure. */
	float OverRidge(const FGlpMoment& Moment)
	{
		const double Ridge = Moment.SunBearing < 180.0 ? 3.0 : 6.2;
		return static_cast<float>(FMath::SmoothStep(Ridge - 1.0, Ridge + 1.5, Moment.SunUp));
	}

	/** The LIGHT line's stops: the hours, and the named ones where they belong. The choice is GlpLook's, or below zero. */
	struct FStop
	{
		float Clock;
		int32 Choice;
	};
	const TArray<FStop>& Stops()
	{
		static const TArray<FStop> All = []
		{
			TArray<FStop> Made;
			for (int32 Hour = 0; Hour < 24; Hour++)
			{
				Made.Add({ static_cast<float>(Hour), -1 });
			}
			for (const int32 Choice : { 0, 1, 3, 4 })
			{
				Made.Add({ GlpLook::ClockAt(GlpLook::HourOf(Choice)), Choice });
			}
			Made.Add({ 24.f, 2 });   // RANDOM
			Made.Sort([](const FStop& A, const FStop& B) { return A.Clock < B.Clock; });
			return Made;
		}();
		return All;
	}
}

EGlpHour FGlpMoment::Nearest() const
{
	int32 Most = 0;
	for (int32 i = 1; i < 4; i++)
	{
		Most = Share[i] > Share[Most] ? i : Most;
	}
	return static_cast<EGlpHour>(Most);
}

FGlpMoment FGlpMoment::Named(EGlpHour Hour, int32 Weather)
{
	FGlpMoment Moment = GlpDaylight::At(GlpLook::ClockAt(Hour), Weather);
	for (int32 i = 0; i < 4; i++)
	{
		Moment.Share[i] = i == static_cast<int32>(Hour) ? 1.f : 0.f;
	}
	Moment.Sky = Moment.NextSky = GlpLook::SkyName(Hour, Weather);
	Moment.SkyShare = 0.f;
	// The Godot version's rule (WorldBuilder.LampsLit): dusk to dawn.
	Moment.bLamps = Hour == EGlpHour::Dusk || Hour == EGlpHour::Night;
	return Moment;
}

TConstArrayView<GlpDaylight::FPace> GlpDaylight::Paces()
{
	// At the last the sun is up for a lap and a half: a lap begun at sunrise ends at dusk.
	static const FPace All[] = { { 0.f, TEXT("NO") }, { 1.f, TEXT("AS IT DOES OUTSIDE") }, { 12.f, TEXT("A DAY IN 2 HOURS") }, { 24.f, TEXT("A DAY IN 1 HOUR") }, { 48.f, TEXT("A DAY IN 30 MINUTES") },
		{ 96.f, TEXT("A DAY IN 15 MINUTES") }, { 180.f, TEXT("A DAY IN 8 MINUTES") }, { 480.f, TEXT("A DAY IN 3 MINUTES") } };
	return All;
}

double GlpDaylight::Wrapped(double Clock)
{
	const double Hours = FMath::Fmod(Clock, 24.0);
	return Hours < 0.0 ? Hours + 24.0 : Hours;
}

FGlpMoment GlpDaylight::At(double Clock, int32 Weather)
{
	FGlpMoment Moment;
	Moment.Clock = Clock = Wrapped(Clock);
	Moment.SunUp = SunUpAt(Clock);
	Moment.SunBearing = SunBearingAt(Clock);
	// A full moon stands across the sky from the sun, and as high as that is low. The night's photograph has its horizon with it, so it leaves its place in it by a few degrees only.
	static const double NightClock = GlpLook::ClockAt(EGlpHour::Night);
	static const double Across = 144.4 - SunBearingAt(NightClock);
	Moment.MoonBearing = FRotator::ClampAxis(Moment.SunBearing + Across);
	Moment.MoonUp = FMath::Clamp(13.89 + 0.6 * (SunUpAt(NightClock) - Moment.SunUp), 9.0, 19.0);

	const float Dawn = Ramp(Clock, 4.4, 6.3), Morning = Ramp(Clock, 7.1, 9.0), Evening = Ramp(Clock, 17.6, 19.5), Dark = Ramp(Clock, 20.6, 22.5);
	Moment.Share[static_cast<int32>(EGlpHour::Night)] = Clock < 12.0 ? 1.f - Dawn : Dark;
	Moment.Share[static_cast<int32>(EGlpHour::Sunrise)] = Clock < 12.0 ? Dawn - Morning : 0.f;
	Moment.Share[static_cast<int32>(EGlpHour::Day)] = Clock < 12.0 ? Morning : 1.f - Evening;
	Moment.Share[static_cast<int32>(EGlpHour::Dusk)] = Clock < 12.0 ? 0.f : Evening - Dark;

	const TConstArrayView<FSkyAt> Skies = SkiesOf(Weather);
	int32 Next = 0;
	while (Next < Skies.Num() && Skies[Next].Clock <= Clock + 1.0e-6)   // the hours' own clocks are floats
	{
		Next++;
	}
	const FSkyAt& From = Skies[(Next + Skies.Num() - 1) % Skies.Num()];
	const FSkyAt& To = Skies[Next % Skies.Num()];
	Moment.Sky = From.Sky;
	Moment.NextSky = To.Sky;
	if (FCString::Strcmp(From.Sky, To.Sky) != 0)
	{
		// Each hangs alone for a while: two at once are two lots of clouds.
		const double Share = FMath::Max((Clock - From.Clock) / (To.Clock - From.Clock), 0.0);
		Moment.SkyShare = static_cast<float>(FMath::SmoothStep(0.10, 0.90, Share));
	}
	// Under a deck the lamps come on sooner and go out later.
	const bool bClear = Weather == GLP_WEATHER_DRY;
	Moment.bLamps = Clock < (bClear ? 6.1 : 6.45) || Clock >= (bClear ? 20.0 : 19.5);
	return Moment;
}

FVector GlpDaylight::Towards(double Up, double Bearing)
{
	double SinUp, CosUp, SinBearing, CosBearing;
	FMath::SinCos(&SinUp, &CosUp, FMath::DegreesToRadians(Up));
	FMath::SinCos(&SinBearing, &CosBearing, FMath::DegreesToRadians(Bearing));
	// The level's +X is west and its +Y north: Godot's (x, y, z) as Unreal's (x, z, y).
	return FVector(-SinBearing * CosUp, CosBearing * CosUp, SinUp);
}

float GlpDaylight::SkyLux(double SunUp)
{
	// Clear twilight as it is measured (600 lux as the sun sets, 3 at the end of the civil twilight), into the sunrise's and the dusk's own (Scripts/world/dress.py SKIES) and the night's.
	static const FPoint Lux[] = { { -14.0, 0.10 }, { -12.0, 0.14 }, { -10.0, 0.30 }, { -9.0, 0.55 }, { -8.0, 1.2 }, { -7.0, 2.8 }, { -6.0, 6.5 }, { -5.0, 15.0 }, { -4.0, 36.0 }, { -3.0, 85.0 }, { -2.0, 190.0 },
		{ -1.0, 360.0 }, { 0.0, 620.0 }, { 1.0, 980.0 }, { 2.0, 1500.0 }, { 3.0, 2200.0 }, { 4.5, 3600.0 }, { 5.9, 5000.0 }, { 8.0, 5500.0 }, { 12.0, 6900.0 }, { 18.0, 9000.0 }, { 26.0, 11300.0 } };
	return static_cast<float>(Logs(Lux, SunUp));
}

float GlpDaylight::DaySkyLux(double SunUp)
{
	return 14000.f * static_cast<float>(FMath::Sqrt(FMath::Max(FMath::Sin(FMath::DegreesToRadians(SunUp)), 0.0) / 0.682));
}

float GlpDaylight::DeckShare(double Clock)
{
	static const FPoint Share[] = { { 5.1, 0.0007 }, { 5.5, 0.0045 }, { 5.95, 0.03 }, { 6.2, 0.09 }, { 6.6, 0.2 }, { 8.0, 0.5 }, { 9.7, 0.85 }, { 11.4, 1.0 }, { 13.5, 1.1 }, { 16.0, 0.95 }, { 17.5, 0.65 }, { 18.7, 0.36 },
		{ 19.5, 0.2 }, { 20.25, 0.1 }, { 21.0, 0.022 }, { 21.5, 0.0045 }, { 21.9, 0.0007 } };
	return static_cast<float>(Logs(Share, Clock));
}

FLinearColor GlpDaylight::Sunlight(const FGlpMoment& Moment, TFunctionRef<FLinearColor(double)> Through, float Above)
{
	const float Risen = static_cast<float>(FMath::SmoothStep(-1.2, 0.4, Moment.SunUp));
	if (Risen <= 0.f)
	{
		return FLinearColor(0.f, 0.f, 0.f);
	}
	static const FGlpLook Morning = GlpLookFor(EGlpHour::Sunrise, GLP_WEATHER_DRY);
	static const FGlpLook Evening = GlpLookFor(EGlpHour::Dusk, GLP_WEATHER_DRY);
	const FLinearColor Air = Through(Moment.SunUp);
	const FLinearColor Then = Through(SunUpAt(GlpLook::ClockAt(EGlpHour::Dusk)));
	const float Arrives = Evening.GroundLux / Evening.Colour.GetLuminance();
	float Day = Moment.Of(EGlpHour::Day), Early = Moment.Of(EGlpHour::Sunrise), Late = Moment.Of(EGlpHour::Dusk);
	if (Day + Early + Late < 0.01f)
	{
		(Moment.Clock < 12.0 ? Early : Late) = 1.f;
	}
	const float All = Day + Early + Late;
	FLinearColor Light;
	for (int32 i = 0; i < 3; i++)
	{
		const float Own = FMath::Max(Air.Component(i) * Above, 1.0e-3f);
		const float Dusk = FMath::Max(Evening.Colour.Component(i) * Arrives * Air.Component(i) / FMath::Max(Then.Component(i), 1.0e-3f), 1.0e-3f);
		Light.Component(i) = Risen * FMath::Exp((Day * FMath::Loge(Own) + Early * FMath::Loge(Own * Morning.SunShare) + Late * FMath::Loge(Dusk)) / All);
	}
	Light.A = 1.f;
	return Light;
}

float GlpDaylight::Moonlight(const FGlpMoment& Moment)
{
	return 1.f - static_cast<float>(FMath::SmoothStep(-11.0, -6.0, Moment.SunUp));
}

float GlpDaylight::Metered(float Lux)
{
	return FMath::Log2(FMath::Max(Lux, 1.0e-3f) * 0.458f) - 0.7f;
}

const TCHAR* GlpDaylight::After(const FGlpMoment& Moment, int32 Weather)
{
	const TConstArrayView<FSkyAt> Skies = SkiesOf(Weather);
	for (int32 i = 0; i < Skies.Num(); i++)
	{
		if (FCString::Strcmp(Skies[i].Sky, Moment.Sky) == 0 && FCString::Strcmp(Skies[(i + 1) % Skies.Num()].Sky, Moment.NextSky) == 0)
		{
			return Skies[(i + 2) % Skies.Num()].Sky;
		}
	}
	return Moment.NextSky;
}

FString GlpDaylight::Text(double Clock)
{
	const int32 Minutes = FMath::FloorToInt32(Wrapped(Clock) * 60.0 + 0.01) % 1440;
	return FString::Printf(TEXT("%02d:%02d"), Minutes / 60, Minutes % 60);
}

double GlpDaylight::Parse(const FString& Text)
{
	FString Hours, Minutes;
	const bool bMinutes = Text.Split(TEXT(":"), &Hours, &Minutes);
	if (!(bMinutes ? Hours.IsNumeric() && Minutes.IsNumeric() : Text.IsNumeric()))
	{
		return -1.0;
	}
	const double Clock = bMinutes ? FCString::Atod(*Hours) + FCString::Atod(*Minutes) / 60.0 : FCString::Atod(*Text);
	return Clock >= 0.0 && Clock < 24.0 && (!bMinutes || FCString::Atod(*Minutes) < 60.0) ? Clock : -1.0;
}

void GlpDaylight::Step(int32& Choice, float& Clock, int32 Direction)
{
	const TArray<FStop>& All = Stops();
	int32 Here = 0;
	for (int32 i = 0; i < All.Num(); i++)
	{
		if (Clock < 0.f ? All[i].Choice == Choice : All[i].Choice < 0 && All[i].Clock <= Clock)
		{
			Here = i;
		}
	}
	const FStop& Next = All[(Here + (Direction < 0 ? All.Num() - 1 : 1)) % All.Num()];
	Choice = Next.Choice >= 0 ? Next.Choice : Choice;
	Clock = Next.Choice >= 0 ? -1.f : Next.Clock;
}

FGlpDaylight::FGlpDaylight(int32 InWeather, TConstArrayView<FGlpLook> InLooks, TFunction<FLinearColor(double)> InThrough, float InAbove)
	: Weather(InWeather), Air(MoveTemp(InThrough)), Above(InAbove)
{
	for (int32 i = 0; i < 4; i++)
	{
		Looks[i] = InLooks[i];
	}
	Noon = GlpDaylight::Sunlight(FGlpMoment::Named(EGlpHour::Day, Weather), Air, Above);
	for (int32 i = 0; i < 4; i++)
	{
		const FGlpMomentLight Of = Light(FGlpMoment::Named(static_cast<EGlpHour>(i), Weather));
		Darker[i] = Looks[i].EvOffset - GlpDaylight::Metered(Of.Ground);
		AirShare[i] = Looks[i].AirLight * (1.f / FMath::Max(Of.Arrives.GetLuminance() + Of.Sky, 1.0e-3f));
	}
}

FGlpMomentLight FGlpDaylight::Light(const FGlpMoment& Moment) const
{
	FGlpMomentLight Out;
	const float SkyLightGain = Moment.Mix([this](EGlpHour Of) { return Looks[static_cast<int32>(Of)].SkyLightGain; });
	const FGlpLook& Night = Looks[static_cast<int32>(EGlpHour::Night)];
	const FLinearColor Moon = Night.Colour * (Night.GroundLux / FMath::Max(Night.Colour.GetLuminance(), 1.0e-3f));
	const float Deck = GlpDaylight::DeckShare(Moment.Clock);
	// What a photograph lays on the land now.
	const auto Lux = [&](const TCHAR* Sky)
	{
		return Weather != GLP_WEATHER_DRY ? OwnLux(Sky) * (FCString::Strcmp(Sky, TEXT("grey_night")) == 0 ? Night.SkyGain : Deck) : FCString::Strcmp(Sky, TEXT("day")) == 0 ? GlpDaylight::DaySkyLux(Moment.SunUp) : GlpDaylight::SkyLux(Moment.SunUp);
	};
	const float From = Lux(Moment.Sky), To = Lux(Moment.NextSky);
	Out.Sky = FMath::Exp(FMath::Lerp(FMath::Loge(From), FMath::Loge(To), Moment.SkyShare));
	if (Weather != GLP_WEATHER_DRY)
	{
		// Under a deck the light is a wide soft one from where the day's sun stands, a tenth of the whole, and the moon's behind the cloud by night (GlpLookFor).
		const FGlpLook& Day = Looks[static_cast<int32>(EGlpHour::Day)];
		const FGlpMoment Level = GlpDaylight::At(GlpLook::ClockAt(EGlpHour::Day), Weather);
		Out.Towards = GlpDaylight::Towards(Level.SunUp, Level.SunBearing);
		// The least the deck ever has is the night's, and that is the moon's already.
		Out.Arrives = Day.Colour * Air(Level.SunUp) * (Above * Day.SunShare * FMath::Max(Deck - GlpDaylight::DeckShare(0.0), 0.f)) + Moon * Moment.Of(EGlpHour::Night);
		Out.SkyGain = FLinearColor::White * (From / OwnLux(Moment.Sky));
		Out.NextSkyGain = FLinearColor::White * (To / OwnLux(Moment.NextSky));
		Out.Ground = Meter(Out.Sky, Out.Sky * SkyLightGain, Out.Arrives.GetLuminance(), static_cast<float>(Out.Towards.Z));
		return Out;
	}
	const FLinearColor Sun = GlpDaylight::Sunlight(Moment, Air, Above);
	const auto Gain = [&](const TCHAR* Sky, float Of)
	{
		// The day's clouds stand in the sun's light, and in the sky's, which makes up for some of what a lower sun has less and redder: with the sun's own share alone they hung brown over the morning. Whole
		// skies carry their own colours.
		return FCString::Strcmp(Sky, TEXT("day")) == 0 ? FLinearColor(FMath::Pow(Sun.R / Noon.R, 0.55f), FMath::Pow(Sun.G / Noon.G, 0.6f), FMath::Pow(Sun.B / Noon.B, 0.65f)) : FLinearColor::White * (Of / OwnLux(Sky));
	};
	Out.SkyGain = Gain(Moment.Sky, From);
	Out.NextSkyGain = Gain(Moment.NextSky, To);
	Out.Seen = OverRidge(Moment);
	if (Moment.SunUp > -4.0)
	{
		// Never from below, nor quite level: a shadow has an end.
		Out.Towards = GlpDaylight::Towards(FMath::Max(Moment.SunUp, 0.5), Moment.SunBearing);
		Out.Arrives = Sun;
	}
	else
	{
		Out.Towards = GlpDaylight::Towards(FMath::Max(Moment.MoonUp, static_cast<double>(Night.LowestLight)), Moment.MoonBearing);
		Out.Arrives = Moon * GlpDaylight::Moonlight(Moment);
		Out.Seen = 1.f;
	}
	Out.Ground = Meter(Out.Sky, Out.Sky * SkyLightGain, Out.Arrives.GetLuminance() * Out.Seen, static_cast<float>(Out.Towards.Z));
	return Out;
}

FGlpMomentLight FGlpDaylight::At(const FGlpMoment& Moment) const
{
	FGlpMomentLight Out = Light(Moment);
	Out.EvOffset = GlpDaylight::Metered(Out.Ground) + Moment.Mix([this](EGlpHour Of) { return Darker[static_cast<int32>(Of)]; });
	if (Weather == GLP_WEATHER_DRY)
	{
		// A twilight is photographed for its sky, whose colours are gone in a picture bright enough for the land: up to so much of a stop darker about the sun's going and coming.
		Out.EvOffset += Twilight * static_cast<float>(FMath::SmoothStep(-13.0, -8.0, Moment.SunUp) * (1.0 - FMath::SmoothStep(0.5, 5.5, Moment.SunUp)));
	}
	Out.AirLight = Moment.Mix([this](EGlpHour Of) { return AirShare[static_cast<int32>(Of)]; }) * (Out.Arrives.GetLuminance() * Out.Seen + Out.Sky);
	return Out;
}

FGlpLook FGlpDaylight::Look(const FGlpMoment& Moment, float OpenSky) const
{
	static float FGlpLook::* const Numbers[] = { &FGlpLook::SkyLightGain, &FGlpLook::SourceAngle, &FGlpLook::SkyOnGround, &FGlpLook::Mist, &FGlpLook::LeafLight, &FGlpLook::Bloom, &FGlpLook::Flare, &FGlpLook::Grain, &FGlpLook::WhiteTemp,
		&FGlpLook::Shutter, &FGlpLook::Highlights, &FGlpLook::Contrast, &FGlpLook::ShadowContrast, &FGlpLook::OpenShadow, &FGlpLook::Air, &FGlpLook::PlainFog, &FGlpLook::AirAnisotropy };
	FGlpLook Mixed = Looks[static_cast<int32>(Moment.Nearest())];
	for (float FGlpLook::* const Number : Numbers)
	{
		Mixed.*Number = Moment.Mix([this, Number](EGlpHour Of) { return Looks[static_cast<int32>(Of)].*Number; });
	}
	Mixed.SkyFill = Moment.Mix([this](EGlpHour Of) { return Looks[static_cast<int32>(Of)].SkyFill; });
	Mixed.MistColour = Looks[static_cast<int32>(EGlpHour::Sunrise)].MistColour;
	// The rain's lit air comes with the dark.
	const float Dark = Moment.Of(EGlpHour::Night);
	const FGlpLook& Night = Looks[static_cast<int32>(EGlpHour::Night)];
	Mixed.bVolumetricFog = Night.bVolumetricFog && Dark > 0.02f;
	Mixed.AirExtinction = Night.AirExtinction * Dark;
	// Before a photographed sky the far land's air is the fog, with the photograph's light in it, and the engine's own is left out but for a trace; before its own sky it is the other way round.
	const bool bClear = Weather == GLP_WEATHER_DRY;
	const float Photographs = bClear ? 1.f - Moment.Of(EGlpHour::Day) : 1.f;
	const auto OfThose = [&](float FGlpLook::* Number)
	{
		const float All = Moment.Mix([this, Number](EGlpHour Of) { return Looks[static_cast<int32>(Of)].*Number; });
		const float Days = bClear ? Moment.Of(EGlpHour::Day) * (Looks[static_cast<int32>(EGlpHour::Day)].*Number) : 0.f;
		return Photographs > 0.001f ? (All - Days) / Photographs : Looks[static_cast<int32>(EGlpHour::Dusk)].*Number;
	};
	Mixed.Haze = OfThose(&FGlpLook::Haze);
	Mixed.SkyFactor = FMath::Lerp(OfThose(&FGlpLook::SkyFactor), 1.f, bClear ? FMath::Min(2.f * OpenSky, 1.f) : 0.f);
	return Mixed;
}

int32 GlpDaylight::SelfTest(TArray<FString>& Failures)
{
	int32 Checks = 0;
	auto Check = [&Failures, &Checks](bool bHeld, const TCHAR* What)
	{
		Checks++;
		if (!bHeld)
		{
			Failures.Add(FString::Printf(TEXT("daylight: %s"), What));
		}
	};

	// The four hours stand on the day: at their clocks a moment is theirs alone, with their photograph and their sun.
	for (const EGlpHour Hour : { EGlpHour::Day, EGlpHour::Sunrise, EGlpHour::Night, EGlpHour::Dusk })
	{
		for (const int32 Weather : { GLP_WEATHER_DRY, GLP_WEATHER_OVERCAST, GLP_WEATHER_WET, GLP_WEATHER_RAIN })
		{
			const FGlpMoment Moment = At(GlpLook::ClockAt(Hour), Weather), Still = FGlpMoment::Named(Hour, Weather);
			Check(Moment.Of(Hour) == 1.f && Still.Of(Hour) == 1.f && Moment.Nearest() == Hour, TEXT("at its own clock an hour is itself"));
			Check(Moment.SkyShare == 0.f && FString(Moment.Sky) == GlpLook::SkyName(Hour, Weather) && FString(Still.Sky) == Moment.Sky, TEXT("and has its own photograph"));
			Check(Moment.bLamps == Still.bLamps, TEXT("and its lamps"));
			Check(Moment.Mix([Weather](EGlpHour Of) { return GlpLookFor(Of, Weather).EvOffset; }) == GlpLookFor(Hour, Weather).EvOffset, TEXT("a mix of one hour is that hour to the bit"));
		}
	}
	auto Off = [](const FVector& A, const FVector& B) { return FMath::RadiansToDegrees(FMath::Acos(FMath::Min(FVector::DotProduct(A.GetSafeNormal(), B.GetSafeNormal()), 1.0))); };
	auto SunAt = [](double Clock) { const FGlpMoment Moment = At(Clock, GLP_WEATHER_DRY); return Towards(Moment.SunUp, Moment.SunBearing); };
	const FVector Level(-0.431, -0.591, 0.682);   // Scripts/build_scene.py SUN_DIRECTION
	const FVector Rise = GlpLookFor(EGlpHour::Sunrise, GLP_WEATHER_DRY).Towards, Fall = GlpLookFor(EGlpHour::Dusk, GLP_WEATHER_DRY).Towards;
	Check(Off(SunAt(11.4), Level) < 0.2, TEXT("the day's sun is the level's"));
	Check(Off(SunAt(6.6), FVector(Rise.X, Rise.Z, Rise.Y)) < 0.5, TEXT("the morning's stands over the Gros Ventre"));
	Check(FMath::Abs(FRotator::NormalizeAxis(FMath::RadiansToDegrees(FMath::Atan2(Fall.Z, Fall.X)) - FMath::RadiansToDegrees(FMath::Atan2(SunAt(20.25).Y, SunAt(20.25).X)))) < 0.5, TEXT("the evening's behind the Tetons"));
	const FGlpMoment Night = At(22.82, GLP_WEATHER_DRY);
	Check(FMath::Abs(Night.MoonBearing - 144.4) < 0.1 && FMath::Abs(Night.MoonUp - 13.89) < 0.1, TEXT("the moon stands where the night's photograph has it"));

	// From one minute to the next nothing jumps but the lamps.
	bool bSums = true, bSmooth = true, bTurns = true, bSkies = true, bLight = true;
	int32 Switches = 0;
	const auto Clear = [](double Up) { return FLinearColor(1.f, 1.f, 1.f) * static_cast<float>(FMath::Clamp(Up / 45.0, 0.0, 1.0)); };
	for (const int32 Weather : { GLP_WEATHER_DRY, GLP_WEATHER_OVERCAST, GLP_WEATHER_RAIN })
	{
		FGlpMoment Before = At(24.0 - 1.0 / 60.0, Weather);
		for (int32 Minute = 0; Minute < 1440; Minute++)
		{
			const FGlpMoment Now = At(Minute / 60.0, Weather);
			float Sum = 0.f;
			for (int32 i = 0; i < 4; i++)
			{
				Sum += Now.Share[i];
				bSmooth &= FMath::Abs(Now.Share[i] - Before.Share[i]) < 0.02f && Now.Share[i] >= 0.f;
			}
			bSums &= FMath::IsNearlyEqual(Sum, 1.f, 1.0e-4f);
			bSmooth &= FMath::Abs(Now.SunUp - Before.SunUp) < 0.25 && FMath::Abs(Now.MoonUp - Before.MoonUp) < 0.25;
			const double Turned = FRotator::NormalizeAxis(Now.SunBearing - Before.SunBearing);
			bTurns &= Turned > 0.05 && Turned < 1.0;
			// The picture that comes is the one that hangs next, and a change of the pair happens while only one of the two is seen.
			bSkies &= FString(Now.Sky) == Before.Sky ? FMath::Abs(Now.SkyShare - Before.SkyShare) < 0.08f : FString(Now.Sky) == Before.NextSky && Before.SkyShare > 0.98f && Now.SkyShare < 0.02f;
			Switches += Now.bLamps != Before.bLamps ? 1 : 0;
			const float Lux = SkyLux(Now.SunUp), Was = SkyLux(Before.SunUp);
			bLight &= FMath::Abs(FMath::Log2(Lux / Was)) < 0.35f && FMath::Abs(FMath::Log2(DeckShare(Now.Clock) / DeckShare(Now.Clock - 1.0 / 60.0))) < 0.35f;
			Before = Now;
		}
	}
	Check(bSums, TEXT("the four shares are one whole at every minute"));
	Check(bSmooth, TEXT("no minute is far from the one before it"));
	Check(bTurns, TEXT("the sun goes round one way all day"));
	Check(bSkies, TEXT("a photograph comes and goes unseen"));
	Check(bLight, TEXT("the sky's light changes by less than a third of a stop a minute"));
	Check(Switches == 6, TEXT("the lamps come on once a day and go out once"));
	Check(SunUpAt(13.5) > 45.0 && SunUpAt(13.5) < 55.0 && SunUpAt(1.5) < -20.0 && FMath::Abs(SunUpAt(5.95)) < 1.0 && FMath::Abs(SunUpAt(21.1)) < 1.0, TEXT("up at six, down at nine"));
	Check(Sunlight(At(22.0, GLP_WEATHER_DRY), Clear, 1.0e5f).GetLuminance() == 0.f && Moonlight(At(22.82, GLP_WEATHER_DRY)) == 1.f && Moonlight(At(20.25, GLP_WEATHER_DRY)) == 0.f, TEXT("after the sun has set there is none, and then the moon's"));
	Check(FMath::IsNearlyEqual(Sunlight(At(20.25, GLP_WEATHER_DRY), Clear, 1.0e5f).GetLuminance(), 34000.f, 50.f), TEXT("the dusk's sun arrives as it was found"));
	Check(FMath::Abs(Metered(71000.f) - 14.3f) < 0.1f, TEXT("a clear noon is measured at EV 14"));

	// The light of a whole day: at the four clocks what was found for them, and between them no leap.
	const auto Air = [](double Up)
	{
		const float Way = 1.f / (static_cast<float>(FMath::Sin(FMath::DegreesToRadians(FMath::Max(Up, 0.0)))) + 0.04f);
		return FLinearColor(FMath::Exp(-0.09f * Way), FMath::Exp(-0.13f * Way), FMath::Exp(-0.22f * Way));
	};
	bool bOwnEv = true, bOwnSky = true, bOwnLight = true, bOwnAir = true, bNoLeap = true, bDarkens = true;
	for (const int32 Weather : { GLP_WEATHER_DRY, GLP_WEATHER_OVERCAST, GLP_WEATHER_WET, GLP_WEATHER_RAIN })
	{
		FGlpLook Looks[4];
		for (int32 i = 0; i < 4; i++)
		{
			Looks[i] = GlpLookFor(static_cast<EGlpHour>(i), Weather);
		}
		const FGlpDaylight Day(Weather, Looks, Air, 128000.f);
		for (int32 i = 0; i < 4; i++)
		{
			const FGlpMoment Own = At(GlpLook::ClockAt(static_cast<EGlpHour>(i)), Weather);
			const FGlpMomentLight Light = Day.At(Own);
			const FGlpLook Look = Day.Look(Own, i == 0 && Weather == GLP_WEATHER_DRY ? 1.f : 0.f);
			bOwnEv &= FMath::Abs(Light.EvOffset - Looks[i].EvOffset) < 0.002f;
			bOwnSky &= FMath::Abs(Light.SkyGain.G / Looks[i].SkyGain - 1.f) < 0.02f && Look.SkyFactor == Looks[i].SkyFactor && (i == 0 || Look.Haze == Looks[i].Haze) && Look.Contrast == Looks[i].Contrast;
			// What ApplyWeather gives the land at that hour.
			const FLinearColor Named = Looks[i].GroundLux > 0.f ? Looks[i].Colour * (Looks[i].GroundLux / Looks[i].Colour.GetLuminance())
				: Looks[i].Colour * Air(Looks[i].bLevelSun ? SunUpAt(GlpLook::ClockAt(EGlpHour::Day)) : Own.SunUp) * (128000.f * Looks[i].SunShare);
			bOwnLight &= FMath::Abs(Light.Arrives.GetLuminance() / Named.GetLuminance() - 1.f) < 0.02f;
			bOwnAir &= Weather != GLP_WEATHER_DRY || FMath::Abs(Light.AirLight.R / Looks[i].AirLight.R - 1.f) < 0.002f;
		}
		float Before = Day.At(At(24.0 - 1.0 / 60.0, Weather)).EvOffset;
		for (int32 Minute = 0; Minute < 1440; Minute++)
		{
			const float Now = Day.At(At(Minute / 60.0, Weather)).EvOffset;
			bNoLeap &= FMath::Abs(Now - Before) < 0.4f;
			// From the evening's first hour to the last light the picture asks for more and more exposure.
			bDarkens &= Minute < 19 * 60 || Minute > 22 * 60 + 40 || Now < Before + 0.02f;
			Before = Now;
		}
	}
	Check(bOwnEv, TEXT("at its own clock an hour has its own exposure"));
	Check(bOwnSky, TEXT("and its sky's light and air"));
	Check(bOwnLight, TEXT("and its sun's light, or its moon's"));
	Check(bOwnAir, TEXT("and the light in its dust"));
	Check(bNoLeap, TEXT("the exposure goes over by less than four tenths of a stop a minute"));
	Check(bDarkens, TEXT("an evening only gets darker"));

	// The LIGHT line goes round by the hour, through the named ones and RANDOM, and back the same way.
	int32 Choice = 0;
	float Clock = -1.f;
	int32 Named = 0;
	bool bThere = false;
	for (int32 i = 0; i < 29; i++)
	{
		Step(Choice, Clock, 1);
		Named += Clock < 0.f ? 1 : 0;
		bThere |= Clock == 12.f;
	}
	Check(Choice == 0 && Clock < 0.f && Named == 5 && bThere, TEXT("29 steps round the clock, five of them named"));
	Step(Choice, Clock, 1);
	Check(Clock == 12.f, TEXT("noon follows the day's hour"));
	Step(Choice, Clock, -1);
	Check(Choice == 0 && Clock < 0.f, TEXT("and one step back is that hour again"));
	Check(Text(6.6) == TEXT("06:36") && Text(20.25) == TEXT("20:15") && Text(24.0) == TEXT("00:00") && Text(23.999) == TEXT("23:59"), TEXT("the clock's figures"));
	Check(FMath::IsNearlyEqual(Parse(TEXT("6:36")), 6.6, 1.0e-6) && Parse(TEXT("14")) == 14.0 && Parse(TEXT("6.5")) == 6.5 && Parse(TEXT("dusk")) < 0.0 && Parse(TEXT("24")) < 0.0 && Parse(TEXT("6:75")) < 0.0, TEXT("a clock is read back"));
	Check(Paces()[0].Times == 0.f && Paces()[1].Times == 1.f && FMath::IsNearlyEqual(24.f * 60.f / Paces().Last().Times, 3.f), TEXT("time stands still, goes as it does, or takes a day in three minutes"));
	return Checks;
}
