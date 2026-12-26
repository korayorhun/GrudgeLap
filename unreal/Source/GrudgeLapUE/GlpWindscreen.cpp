#include "GlpWindscreen.h"

#include "HAL/IConsoleManager.h"

/** For pictures (GlpStills' console commands): in the rain the wipers stand at this share of a sweep's time, 0 at rest, 0.25 half way up, 0.5 at the turn. */
static TAutoConsoleVariable<float> CVarWipersAt(TEXT("glp.WipersAt"), -1.f, TEXT("Holds the wipers at a share of their sweep's time (0 to 1); below nothing they run."));

void FGlpWipers::Step(float Rain, float DeltaSeconds)
{
	const bool bRun = Rain > 0.02f;
	if (bRun && !bOn)
	{
		Clock = 0.0;
	}
	bOn = bRun;
	if (!bRun)
	{
		return;
	}
	Clock += FMath::Max(DeltaSeconds, 0.f);
	Period = Rain >= 0.6f ? Sweep : FMath::Lerp(Slowest, Sweep, Rain / 0.6f);
	if (const float Held = CVarWipersAt.GetValueOnGameThread(); Held >= 0.f)
	{
		Clock = static_cast<double>(Held) * Sweep;
	}
}

GlpWindscreen::FWater GlpWindscreen::Water(int32 Weather, float Wetness)
{
	FWater Water;
	if (Weather == GLP_WEATHER_RAIN)
	{
		Water.Rain = 1.f;
		Water.Cover = 0.85f;
	}
	else
	{
		Water.Wet = FMath::Clamp(Wetness, 0.f, 1.f);
		Water.Cover = 0.12f;
	}
	return Water;
}

float GlpWindscreen::SunShare(EGlpHour Hour, int32 Weather)
{
	if (Weather != GLP_WEATHER_DRY || Hour == EGlpHour::Night)
	{
		return 0.f;
	}
	return Hour == EGlpHour::Dusk ? 0.25f : 1.f;
}

float GlpWindscreen::Glint(EGlpHour Hour)
{
	switch (Hour)
	{
	case EGlpHour::Night: return 0.06f;
	case EGlpHour::Dusk: return 0.3f;
	default: return 1.f;
	}
}

float GlpWindscreen::Glare(const FVector3f& SunInView, float Share)
{
	return Share * 0.9f * FMath::SmoothStep(0.64f, 0.74f, SunInView.GetSafeNormal().Z);
}

bool GlpWindscreen::Hazy(const FVector3f& SunInView, float Share, bool bWasHazy)
{
	return Glare(SunInView, Share) > 0.01f || (bWasHazy && Share > 0.f && SunInView.GetSafeNormal().Z > 0.62f);
}

float GlpWindscreen::FBlade::Passes(const FVector2f& Place) const
{
	const FVector2f To = Place - Pivot;
	const float Far = To.Size();
	if (Far < (Inner > 0.f ? Inner : 0.19f * FMath::Abs(Reach)) || Far > FMath::Abs(Reach))
	{
		return -1.f;
	}
	const float Angle = FMath::Atan2(To.Y, Reach < 0.f ? -To.X : To.X) - FMath::Asin(FMath::Clamp(Off / FMath::Max(Far, 1e-4f), -1.f, 1.f));
	return Angle < Rest || Angle > Top ? -1.f : (Angle - Rest) / (Top - Rest);
}

TStaticArray<GlpWindscreen::FBlade, 2> GlpWindscreen::Blades(int32 Catalogue, bool bModelled)
{
	TStaticArray<FBlade, 2> Pair;
	if (Catalogue == 0 && bModelled)
	{
		// cabin_flat12.py's two: the driver's lies along the foot of the glass to the left and swings up through 80 degrees, the other rests half way up to the
		// right-hand pillar and goes through 40. The places are the spindles' in the model, measured from GLP.Cowl on the shader's plane; the reach is the
		// blades' with their scale in the level (cars.py, WIPERS) and three hundredths more: the driver's clears the glass to four degrees over the horizon.
		Pair[0] = FBlade{ FVector2f(-0.015f, -0.185f), -0.813f, 1.70f, 0.32f, false };
		Pair[1] = FBlade{ FVector2f(0.080f, -0.194f), 0.745f, 1.26f, 0.56f, false };
		return Pair;
	}
	{
		// The other cars' (0.93): both rest to the right. Measured on the finished blades by Scripts/world/car_wipers.py, where the driver sees them pass on the shader's plane;
		// it prints these rows and has to be asked again when a blade, the windscreen's lower edge (GLP.Cowl) or the driver's eyes move. They leave some ten centimetres wet under
		// the roof's edge. In a level whose cars have no such nodes the shader paints a pair that sweeps the same fans.
		auto Is = [&Pair, bModelled](const FBlade& Driver, const FBlade& Passenger)
		{
			Pair[0] = Driver;
			Pair[1] = Passenger;
			Pair[0].bPainted = Pair[1].bPainted = !bModelled;
			return Pair;
		};
		switch (Catalogue)
		{
		case 1:   // the McLaren
			return Is({ FVector2f(-0.468f, 0.021f), 0.876f, 1.636f, 0.073f, false, 0.297f, 0.024f }, { FVector2f(-0.048f, -0.065f), 0.764f, 1.802f, 0.473f, false, 0.455f, -0.074f });
		case 2:   // the 205
			return Is({ FVector2f(-0.483f, 0.070f), 0.579f, 1.522f, 0.050f, false, 0.152f, 0.023f }, { FVector2f(-0.041f, -0.018f), 0.653f, 1.735f, 0.313f, false, 0.207f, 0.003f });
		case 3:   // the Delta
			return Is({ FVector2f(-0.544f, 0.006f), 0.586f, 1.351f, -0.073f, false, 0.125f, 0.061f }, { FVector2f(-0.008f, -0.033f), 0.590f, 1.724f, 0.126f, false, 0.123f, 0.051f });
		case 4:   // the turbo hatchback
			return Is({ FVector2f(-0.563f, 0.002f), 0.589f, 1.395f, -0.030f, false, 0.138f, 0.027f }, { FVector2f(-0.037f, -0.041f), 0.564f, 1.697f, 0.154f, false, 0.138f, 0.011f });
		case 6:   // the estate
			return Is({ FVector2f(-0.458f, -0.048f), 0.468f, 1.609f, 0.028f, false, 0.103f, 0.024f }, { FVector2f(0.010f, -0.055f), 0.466f, 1.670f, 0.052f, false, 0.103f, 0.024f });
		case 7:   // the fleet car
			return Is({ FVector2f(-0.563f, -0.051f), 0.650f, 1.497f, -0.045f, false, 0.145f, 0.029f }, { FVector2f(-0.006f, -0.093f), 0.564f, 1.678f, 0.167f, false, 0.137f, 0.012f });
		case 8:   // the 458
			return Is({ FVector2f(-0.687f, 0.017f), 0.782f, 1.382f, -0.093f, false, 0.251f, -0.001f }, { FVector2f(-0.093f, -0.162f), 0.846f, 1.739f, 0.429f, false, 0.318f, -0.045f });
		case 12:   // the BRZ
			return Is({ FVector2f(-0.526f, -0.048f), 0.654f, 1.566f, -0.001f, false, 0.149f, 0.018f }, { FVector2f(-0.046f, -0.145f), 0.674f, 1.651f, 0.347f, false, 0.236f, 0.006f });
		case 13:   // the Clio
			return Is({ FVector2f(-0.556f, 0.006f), 0.610f, 1.382f, -0.043f, false, 0.133f, 0.030f }, { FVector2f(-0.092f, -0.049f), 0.626f, 1.714f, 0.170f, false, 0.143f, 0.002f });
		default:
			break;
		}
	}
	if (Catalogue == 0)
	{
		// The Testarossa's one long blade: it rests along the foot of the glass and swings over to the driver's pillar.
		Pair[0] = FBlade{ FVector2f(0.02f, -0.05f), 0.80f, 2.50f };
		return Pair;
	}
	// A left-hand-drive car's pair: the driver's from near the left corner, the passenger's from by the middle.
	// Between them they clear the fan the road is seen through; at 0.62 and 0.55 m (until 0.91) only the lowest quarter of the picture's glass.
	Pair[0] = FBlade{ FVector2f(-0.50f, -0.04f), 0.76f, 1.62f };
	Pair[1] = FBlade{ FVector2f(0.07f, -0.04f), 0.64f, 1.62f };
	return Pair;
}

int32 GlpWindscreen::SelfTest(TArray<FString>& Failures)
{
	int32 Checks = 0;
	auto Check = [&Failures, &Checks](bool bHeld, const TCHAR* What)
	{
		Checks++;
		if (!bHeld)
		{
			Failures.Add(FString::Printf(TEXT("windscreen: %s"), What));
		}
	};

	// The wipers: off in the dry, a sweep at once when the rain starts, a steady sweep in a downpour.
	FGlpWipers Wipers;
	Wipers.Step(0.f, 0.5f);
	Check(!Wipers.bOn && Wipers.Clock == 0.0 && !Wipers.Sweeping(), TEXT("the wipers stand in the dry"));
	Wipers.Step(1.f, 0.25f);
	Check(Wipers.bOn && FMath::IsNearlyEqual(Wipers.Clock, 0.25, 1e-6) && Wipers.Sweeping(), TEXT("the rain starts them with a sweep"));
	Check(Wipers.Swept() > 0.05f && Wipers.Swept() < 0.95f, TEXT("a blade on its way stands between rest and top"));
	Check(FMath::IsNearlyEqual(Wipers.Period, FGlpWipers::Sweep), TEXT("a downpour's sweeps follow one another"));
	for (int32 i = 0; i < 40; i++)
	{
		Wipers.Step(1.f, 0.1f);
	}
	Check(FMath::IsNearlyEqual(Wipers.Clock, 4.25, 1e-3) && Wipers.Sweeping(), TEXT("they keep sweeping in a downpour"));
	// A day and a half of rain: the clock still takes a frame's step whole (a float's steps are 8 ms by then).
	FGlpWipers Long;
	Long.Step(1.f, 0.f);
	Long.Clock = 130000.0;
	const float Before = Long.Phase();
	Long.Step(1.f, 0.004f);
	const float Stepped = FMath::Fmod(Long.Phase() - Before + FGlpWipers::Sweep, FGlpWipers::Sweep);
	Check(FMath::IsNearlyEqual(Stepped, 0.004f, 1e-4f), TEXT("the clock keeps its milliseconds through a long rain"));
	// A light rain: a sweep, then a rest until the next.
	Wipers.Step(0.3f, 0.f);
	Check(FMath::IsNearlyEqual(Wipers.Period, 0.5f * (FGlpWipers::Slowest + FGlpWipers::Sweep)), TEXT("a light rain's sweeps come every few seconds"));
	FGlpWipers Light;
	Light.Step(0.3f, 0.5f);
	Check(Light.Sweeping(), TEXT("a light rain's first sweep runs"));
	Light.Step(0.3f, 1.f);
	Check(Light.bOn && !Light.Sweeping(), TEXT("the blades rest between a light rain's sweeps"));
	Light.Step(0.3f, 1.5f);
	Check(Light.Sweeping(), TEXT("the next sweep comes after the rest"));
	// The rain over: they stop where the clock stood, and the next shower starts from a sweep again.
	Wipers.Step(0.f, 1.f);
	Check(!Wipers.bOn && !Wipers.Sweeping(), TEXT("they stop with the rain"));
	Wipers.Step(1.f, 0.1f);
	Check(Wipers.bOn && FMath::IsNearlyEqual(Wipers.Clock, 0.1, 1e-6), TEXT("the next shower starts from a sweep"));
	Wipers.Step(1.f, -1.f);
	Check(FMath::IsNearlyEqual(Wipers.Clock, 0.1, 1e-6), TEXT("a frame of no time leaves the clock"));

	// The water by the weather.
	const FWater Dry = Water(GLP_WEATHER_DRY, 0.f);
	Check(!Dry.Any(), TEXT("a dry day leaves the glass dry"));
	const FWater Grey = Water(GLP_WEATHER_OVERCAST, 0.f);
	Check(!Grey.Any(), TEXT("an overcast day leaves the glass dry"));
	const FWater Wet = Water(GLP_WEATHER_WET, 0.8f);
	Check(Wet.Rain == 0.f && FMath::IsNearlyEqual(Wet.Wet, 0.8f) && FMath::IsNearlyEqual(Wet.Cover, 0.12f), TEXT("a wet day leaves a few drops and no rain"));
	const FWater Raining = Water(GLP_WEATHER_RAIN, 1.f);
	Check(Raining.Rain == 1.f && Raining.Wet == 0.f && FMath::IsNearlyEqual(Raining.Cover, 0.85f), TEXT("the rain beads most of the glass"));
	Check(Water(GLP_WEATHER_WET, 3.f).Wet == 1.f, TEXT("the wetness is held to 1"));

	// The sun on the glass's dust.
	Check(SunShare(EGlpHour::Day, GLP_WEATHER_DRY) == 1.f && SunShare(EGlpHour::Sunrise, GLP_WEATHER_DRY) == 1.f, TEXT("a clear day's and a sunrise's sun reaches the glass"));
	Check(SunShare(EGlpHour::Dusk, GLP_WEATHER_DRY) == 0.25f, TEXT("a quarter of the dusk's sun reaches the glass"));
	Check(SunShare(EGlpHour::Night, GLP_WEATHER_DRY) == 0.f, TEXT("no sun at night"));
	Check(SunShare(EGlpHour::Day, GLP_WEATHER_OVERCAST) == 0.f && SunShare(EGlpHour::Day, GLP_WEATHER_WET) == 0.f && SunShare(EGlpHour::Sunrise, GLP_WEATHER_RAIN) == 0.f,
		TEXT("no sun under cloud"));
	Check(Glare(FVector3f(0.f, 0.f, 1.f), 1.f) == 0.9f, TEXT("the sun dead ahead lights the dust"));
	Check(Glare(FVector3f(0.f, 2.f, 10.f), 0.25f) == 0.225f, TEXT("the haze takes the sun's share"));
	Check(Glare(FVector3f(1.f, 0.f, 0.f), 1.f) == 0.f && Glare(FVector3f(0.f, 0.f, -1.f), 1.f) == 0.f, TEXT("no haze with the sun abeam or behind"));
	Check(Glare(FVector3f(0.77f, 0.f, 0.64f), 1.f) == 0.f && Glare(FVector3f(0.66f, 0.f, 0.75f), 1.f) == 0.9f, TEXT("the haze ends 50 degrees off the sun and is whole by 42"));
	const float Coming = Glare(FVector3f(0.7f, 0.f, 0.72f), 1.f);
	Check(Coming > 0.5f && Coming < 0.9f && Glare(FVector3f(0.764f, 0.f, 0.645f), 1.f) < 0.01f, TEXT("the haze comes in from nothing between them"));
	Check(Glare(FVector3f::ZeroVector, 1.f) == 0.f, TEXT("no direction, no haze"));
	// When the haze's picture is drawn: from its first trace, and then until the sun stands a little further out.
	Check(!Hazy(FVector3f(0.764f, 0.f, 0.645f), 1.f, false) && Hazy(FVector3f(0.7f, 0.f, 0.72f), 1.f, false), TEXT("the haze's picture comes with its first trace"));
	Check(Hazy(FVector3f(0.775f, 0.f, 0.632f), 1.f, true) && !Hazy(FVector3f(0.775f, 0.f, 0.632f), 1.f, false), TEXT("once drawn it stays a little past where it came"));
	Check(!Hazy(FVector3f(0.8f, 0.f, 0.6f), 1.f, true) && !Hazy(FVector3f(0.f, 0.f, 1.f), 0.f, true), TEXT("it goes with the sun 52 degrees off, and under cloud"));
	// The wipers by the car: the driver's blade first, the Testarossa's alone.
	for (int32 Car = 0; Car < 14; Car++)
	{
		const TStaticArray<FBlade, 2> Pair = Blades(Car);
		Check(Pair[0].Reach > 0.3f && Pair[0].Top > 1.f && (Pair[1].Reach > 0.f) == (Car != 0), TEXT("a car has its wipers"));
	}
	// The cars with wipers of their own: nothing is painted over them, each clears a sector before its driver, and where their fans end lies glass that stays wet.
	for (const int32 Car : { 0, 1, 2, 3, 4, 6, 7, 8, 12, 13 })
	{
		const TStaticArray<FBlade, 2> Pair = Blades(Car, true);
		Check(!Pair[0].bPainted && !Pair[1].bPainted, TEXT("a car's own wipers are not painted a second time"));
		const TStaticArray<FBlade, 2> Painted = Blades(Car);
		Check(Painted[0].bPainted && Painted[1].bPainted && (Car == 0 || (Painted[0].Reach == Pair[0].Reach && Painted[1].Top == Pair[1].Top)), TEXT("without wipers of its own a car has painted ones that sweep the same"));
		for (const FBlade& Blade : Pair)
		{
			Check(FMath::Abs(Blade.Reach) > 0.4f && FMath::Abs(Blade.Reach) < 0.95f && Blade.Top - Blade.Rest > 0.6f && Blade.Top - Blade.Rest < 1.9f && FMath::Abs(Blade.Off) < FMath::Max(Blade.Inner, 0.01f),
				TEXT("a car's own wiper sweeps a sector"));
			// Half way along the blade at three places of its sweep, by the way the shader's fan is laid out: the line past the pivot, then turned.
			for (const float Share : { 0.1f, 0.5f, 0.9f })
			{
				const float Turn = FMath::Lerp(Blade.Rest, Blade.Top, Share);
				const float Along = 0.6f * FMath::Abs(Blade.Reach);
				const FVector2f Point(FMath::Cos(Turn) * Along - FMath::Sin(Turn) * Blade.Off, FMath::Sin(Turn) * Along + FMath::Cos(Turn) * Blade.Off);
				const FVector2f Place = Blade.Pivot + FVector2f(Blade.Reach < 0.f ? -Point.X : Point.X, Point.Y);
				Check(FMath::IsNearlyEqual(Blade.Passes(Place), Share, 1e-3f), TEXT("the fan is wiped when the blade stands there"));
			}
			Check(Blade.Passes(Blade.Pivot) < 0.f && Blade.Passes(Blade.Pivot + FVector2f(0.f, 1.f)) < 0.f, TEXT("no blade passes its own spindle or a place past its reach"));
		}
		// The road before the driver, up the middle of the glass seen from the seat.
		Check(Pair[0].Passes(FVector2f(-0.30f, 0.35f)) >= 0.f, TEXT("the driver's wiper clears the glass before the driver"));
	}
	Check(Glint(EGlpHour::Night) < Glint(EGlpHour::Dusk) && Glint(EGlpHour::Dusk) < Glint(EGlpHour::Day) && Glint(EGlpHour::Sunrise) == 1.f, TEXT("the drops' glint follows the hour"));
	return Checks;
}
