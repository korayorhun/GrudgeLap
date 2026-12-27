#pragma once

#include "CoreMinimal.h"
#include "grudgelap_physics.h"

/**
 * The hours of a credit (0.77), in the Godot version's order (WorldBuilder.Hour): the day (the sun 43 degrees up), the
 * sunrise (5.85 degrees, over the Gros Ventre), the night (the moon 17 degrees up) and the dusk (the sun 5.85 degrees up
 * behind the Tetons).
 */
enum class EGlpHour : uint8
{
	Day,
	Sunrise,
	Night,
	Dusk,
};

namespace GlpLook
{
	/**
	 * The player's LIGHT choice as the Godot version stores it (Bootstrap._lightChoice, the settings' light=): 0 day,
	 * 1 sunrise, 2 random (a draw of the four for every credit), 3 night, 4 dusk.
	 */
	inline const TCHAR* ChoiceName(int32 Choice)
	{
		static const TCHAR* Names[] = { TEXT("DAY"), TEXT("SUNRISE"), TEXT("RANDOM"), TEXT("NIGHT"), TEXT("DUSK") };
		return Names[FMath::Clamp(Choice, 0, 4)];
	}

	inline const TCHAR* HourName(EGlpHour Hour)
	{
		switch (Hour)
		{
		case EGlpHour::Sunrise: return TEXT("sunrise");
		case EGlpHour::Night: return TEXT("night");
		case EGlpHour::Dusk: return TEXT("dusk");
		default: return TEXT("day");
		}
	}

	/**
	 * Which photographed sky an hour shows under a weather (0.90): the dome tagged GLP.Sky.<this> (Scripts/world/dress.py SKIES), or one of several, tagged
	 * GLP.Sky.<this>, GLP.Sky.<this>.2 and so on (0.96, the clear day's: DAYS). A grey dawn and a grey dusk are the grey day's deck, dimmer (FGlpLook::SkyGain).
	 */
	inline const TCHAR* SkyName(EGlpHour Hour, int32 Weather)
	{
		if (Weather != GLP_WEATHER_DRY)
		{
			return Hour == EGlpHour::Night ? TEXT("grey_night") : Weather == GLP_WEATHER_RAIN ? TEXT("rain") : TEXT("grey");
		}
		return Hour == EGlpHour::Sunrise ? TEXT("sunrise") : Hour == EGlpHour::Dusk ? TEXT("dusk") : Hour == EGlpHour::Night ? TEXT("night") : TEXT("day");
	}

	/** What the clocks in the cars say at an hour's light, hours after midnight: July in the valley, the sun and the moon where they stand (0.92). */
	inline float ClockAt(EGlpHour Hour)
	{
		return Hour == EGlpHour::Sunrise ? 6.6f : Hour == EGlpHour::Dusk ? 20.25f : Hour == EGlpHour::Night ? 22.82f : 11.4f;
	}

	/**
	 * What the dash camera's sensor makes of an hour (0.98, LENS: DASHCAM; "Light" in Scripts/world/shaders/dash_lens.hlsl): how far it opens up for the dark, its noise there in levels of 255,
	 * the veil its dusty glass lays over black, and how much of the noise has a colour. From the seat it opens up for the cabin and the road outside pales, as on every such film. In the open it
	 * hardly does: a lift that suits the cabin bleached the sunlit grass, and the edge line lay on asphalt nearly as bright as itself.
	 */
	inline FLinearColor DashLight(EGlpHour Hour, int32 Weather, bool bSeat)
	{
		const bool bGrey = Weather != GLP_WEATHER_DRY;
		if (Hour == EGlpHour::Night)
		{
			return FLinearColor(bSeat ? 1.1f : 0.85f, 4.4f, 0.0009f, 0.5f);
		}
		if (bGrey)
		{
			return Hour == EGlpHour::Day ? FLinearColor(bSeat ? 1.25f : 0.9f, 1.7f, 0.004f, 0.f) : FLinearColor(bSeat ? 1.2f : 0.9f, 3.f, 0.0022f, 0.3f);
		}
		return Hour == EGlpHour::Day ? FLinearColor(bSeat ? 1.25f : 0.45f, 1.3f, 0.005f, 0.f)
			: Hour == EGlpHour::Sunrise ? FLinearColor(bSeat ? 1.1f : 0.35f, 2.f, 0.0045f, 0.f)
			: FLinearColor(bSeat ? 1.15f : 0.5f, 2.5f, 0.0032f, 0.2f);
	}

	/** What the dash camera's barrel enlarges the middle of the picture by (Scripts/world/lens.py, LENS): the game's camera is opened by as much. */
	inline constexpr float DashBarrel = 1.13f;

	/** L on the title screen: day, sunrise, dusk, night, random, as the Godot version's CycleLight ([0, 1, 4, 3, 2]). */
	inline int32 NextChoice(int32 Choice)
	{
		static const int32 Order[] = { 0, 1, 4, 3, 2 };
		for (int32 i = 0; i < 5; i++)
		{
			if (Order[i] == Choice)
			{
				return Order[(i + 1) % 5];
			}
		}
		return 0;
	}

	/** -GlpLight=day|sunrise|dusk|night|random (the Godot version's --light= names) as a choice, or -1. */
	inline int32 ParseChoice(const FString& Name)
	{
		static const TCHAR* Names[] = { TEXT("day"), TEXT("sunrise"), TEXT("random"), TEXT("night"), TEXT("dusk") };
		for (int32 i = 0; i < 5; i++)
		{
			if (Name.Equals(Names[i], ESearchCase::IgnoreCase))
			{
				return i;
			}
		}
		return -1;
	}

	/** The credit's hour for a choice (Bootstrap.ChosenHour): random draws one of the four. */
	inline EGlpHour HourOf(int32 Choice)
	{
		switch (Choice)
		{
		case 1: return EGlpHour::Sunrise;
		case 3: return EGlpHour::Night;
		case 4: return EGlpHour::Dusk;
		case 2: return static_cast<EGlpHour>(FMath::RandRange(0, 3));
		default: return EGlpHour::Day;
		}
	}
}

/**
 * What an hour under a weather does to the level (0.77). Values marked "the level's" keep what the level's scripts set (the
 * clear day: Scripts/world/dress.py, look); the rest are absolute. The exposures come on top of the level's compensation,
 * 0.55 stops since 0.90 (dress.py EXPOSURE); until then the engine's own hidden stop was in every value.
 */
struct FGlpLook
{
	/** The level's own sun direction (the day's, Godot's SunDirection); otherwise Towards. */
	bool bLevelSun = true;
	/** Towards the light, Godot axes (WorldBuilder's SunriseDirection, DuskDirection, MoonDirection); under a photographed sky its height is the photograph's. */
	FVector Towards = FVector::UpVector;
	/** The light's outer-space illuminance as a share of the level's sun (128 000 lux, Scripts/world/dress.py). */
	float SunShare = 1.f;
	/**
	 * Lux on the ground, perpendicular to the light, when above zero: the outer-space illuminance is then whatever the
	 * atmosphere's transmittance asks for, and so is its colour, so that Colour is the one that arrives, the
	 * moon's way; SunShare is ignored.
	 */
	float GroundLux = 0.f;
	/** The light stands at least this high, degrees, whatever the photographed sky says: a moon fourteen degrees up gives a level road a quarter of its light and an upright blade nearly all of it (0.93). */
	float LowestLight = 0.f;
	/** Times the photographed sky's light on the land, not its picture (0.93): under a moon's film curve the shade of a car was a hole in the road. */
	float SkyLightGain = 1.f;
	/** The same by its red, green and blue, on top of what the photograph itself asks for (its dome's tag GLP.SkyFill, 0.97). */
	FLinearColor SkyFill = FLinearColor::White;
	FLinearColor Colour = FLinearColor::White;
	/** Degrees across the light's disc (0.5357 the sun's, 12 a sun behind cloud). */
	float SourceAngle = 0.5357f;
	/** The sky draws the light's disc. */
	bool bDisc = true;
	/** Stops from the level's exposure (EV100 14). */
	float EvOffset = 0.f;
	/** The sky and the aerial perspective's luminance (USkyAtmosphereComponent::SetSkyAndAerialPerspectiveLuminanceFactor). */
	float SkyFactor = 1.f;
	/**
	 * Added to a clear sky's cloud coverage: fair-weather cumulus grow with the day's heat. The template cloud material's
	 * Cloud_GlobalCoverage is an offset on its noise (the level's -0.2, the overcast's 0.95), not a share: scaled down it
	 * gave more cloud, so the hours move it by the steps the Godot version's coverage takes from its day's 0.41.
	 */
	float CloudOffset = 0.f;
	/** The photographed sky's light as a share of its own (Scripts/world/dress.py SKIES). */
	float SkyGain = 1.f;
	/**
	 * The air under a closed deck: how much of the land's light a metre of it takes away, giving the deck's own light back (the dome's tag GLP.SkyHaze).
	 * Zero: the level's fog; the clear hours' air is the sky atmosphere's.
	 */
	float Haze = 0.f;
	/** The air before the far land under a clear sky, times this (0.98): the sky atmosphere's by day, Haze at sunrise and dusk. Every sky's turn has its own (AGlpGame::ApplyWeather). */
	float Air = 1.f;
	/** How much of the light on level ground is the sky's: that share a car takes from the road under and round itself (0.98, FGlpCarShade); the sun's it takes by its shadow. */
	float SkyOnGround = 1.f;
	/** Mist on the low ground along the creek and at the feet of the groves (0.98, GlpMist): the table's thickness, times this and the morning's own share. */
	float Mist = 0.f;
	/** What it gives back of the light: a real bank throws the light about within itself, the sky's blue among the sun's gold, and the volume knows one throw only. */
	FLinearColor MistColour = FLinearColor(0.86f, 0.93f, 1.f);
	/** The level's own fog, times this, on a grey day without the photographed deck (GlpLookWithoutDome). */
	float PlainFog = 1.f;
	/**
	 * The light a puff of dust, smoke or spray stands in under a clear sky, cd/m2 (0.90; the sun's and the sky's together): the engine's translucency
	 * volume gave them so little of the sun that white tyre smoke was darker than the road. Under a closed deck it is the dome's (the tag GLP.SkyLight).
	 */
	FLinearColor AirLight = FLinearColor(13000.f, 12800.f, 12600.f);
	/**
	 * How much of a midday sun's way through leaves and blades this light finds (MPC_Weather's LeafLight, Scripts/world/shaders/plant.hlsl). By day the plants match
	 * photographs; under a low sun and a grey sky, where one leaf stands in the next one's light, the meadow glowed nearly as bright as the sky.
	 */
	float LeafLight = 1.f;
	/** Bloom, lens flare and film grain; below zero the level's. */
	float Bloom = -1.f;
	float Flare = -1.f;
	float Grain = -1.f;
	/**
	 * The light the camera's white balance takes for white, in kelvin; below zero the level's (5600, a camera set for the
	 * midday sun, as the photographs of the valley were). A low sun keeps its warmth and the night its blue at 6500.
	 */
	float WhiteTemp = -1.f;
	/** The shutter: the share of a thirtieth of a second it stands open (AGlpGame::ApplyWeather); below zero the level's 1/300 s. */
	float Shutter = -1.f;
	/**
	 * What lies above half of the picture's white, times this (0.91): the engine's film curve stops a sunlit white at 221 of 255, and a noon without a white in it, on the clouds,
	 * the road's lines and the chrome, does not look like sunshine. A camera puts them at 240 and more. The rest of the picture keeps its tones.
	 */
	float Highlights = 1.f;
	/**
	 * The picture's contrast about middle grey, and what the darkest tenth gets on top of it (0.98). Photographs of the valley by day have their darkest fiftieth at 18 of 255
	 * and their darkest twentieth at 35; the engine's curve under the local exposure left them at 50 and 66, a milky picture without a black in it.
	 */
	float Contrast = 1.f;
	float ShadowContrast = 1.f;
	/** The local exposure's lift of the shade outside the cabin (AGlpGame::ApplyViewLook); below zero the game's. */
	float OpenShadow = -1.f;
	/** The height fog's volumetric fog: the rain's air at night, in which the beams show. */
	bool bVolumetricFog = false;
	/** Its extinction, times the height fog's own density, and its phase function's anisotropy (AGlpGame::ApplyWeather). */
	float AirExtinction = 1.f;
	float AirAnisotropy = 0.2f;
};

/** The console variable glp.Look: values tried in place of GlpLookFor's, "<name>,<value>[,<value>,<value>]/<name>,...". For comparisons in one run of stills: exec=glp.Look:GroundLux,34000/Colour,1,0.75,0.46 */
inline void GlpTryLook(FGlpLook& Look, const FString& Text)
{
	TArray<FString> Parts;
	Text.ParseIntoArray(Parts, TEXT("/"));
	for (const FString& Part : Parts)
	{
		TArray<FString> Words;
		Part.ParseIntoArray(Words, TEXT(","));
		const auto Value = [&Words](int32 Which) { return Words.IsValidIndex(Which) ? FCString::Atof(*Words[Which]) : 0.f; };
		const TPair<const TCHAR*, float*> Numbers[] = { { TEXT("SunShare"), &Look.SunShare }, { TEXT("GroundLux"), &Look.GroundLux }, { TEXT("SkyLightGain"), &Look.SkyLightGain },
			{ TEXT("SourceAngle"), &Look.SourceAngle }, { TEXT("EvOffset"), &Look.EvOffset }, { TEXT("SkyFactor"), &Look.SkyFactor }, { TEXT("SkyGain"), &Look.SkyGain }, { TEXT("Haze"), &Look.Haze }, { TEXT("Air"), &Look.Air }, { TEXT("Mist"), &Look.Mist }, { TEXT("SkyOnGround"), &Look.SkyOnGround },
			{ TEXT("LeafLight"), &Look.LeafLight }, { TEXT("WhiteTemp"), &Look.WhiteTemp }, { TEXT("Highlights"), &Look.Highlights },
			{ TEXT("Contrast"), &Look.Contrast }, { TEXT("ShadowContrast"), &Look.ShadowContrast }, { TEXT("OpenShadow"), &Look.OpenShadow } };
		for (const TPair<const TCHAR*, float*>& Number : Numbers)
		{
			if (Words.Num() > 1 && Words[0] == Number.Key)
			{
				*Number.Value = Value(1);
			}
		}
		if (Words.Num() == 4 && (Words[0] == TEXT("Colour") || Words[0] == TEXT("AirLight")))
		{
			(Words[0] == TEXT("Colour") ? Look.Colour : Look.AirLight) = FLinearColor(Value(1), Value(2), Value(3));
		}
		if (Words.Num() == 4 && Words[0] == TEXT("SkyFill"))
		{
			Look.SkyFill = FLinearColor(Value(1), Value(2), Value(3));
		}
	}
}

/**
 * The look of an hour under a weather (glp_state.weather), starting values tuned against the Godot version's pictures
 * (0.77). Exposures follow the horizontal illuminance (EV100 = log2(0.458 E) - 0.7, the offset the day carries); the
 * sunrise and the dusk keep the sun at full strength, as the sky atmosphere reddens and dims a low sun by itself (the
 * colours Godot gave its SunriseEnergy 2.1 and DuskEnergy 0.3 were a stand-in for the atmosphere it has not got). Under
 * any weather but a clear sky the light comes from the day's direction ("high in the grey", as the Godot version's
 * overcast) without a disc, dimmed by the hour (Godot's Dawn: night 0.05, dusk 0.45, sunrise 0.75 of the day's).
 */
inline FGlpLook GlpLookFor(EGlpHour Hour, int32 Weather)
{
	const bool bOvercast = Weather != GLP_WEATHER_DRY;
	const bool bRaining = Weather == GLP_WEATHER_RAIN;
	static const FLinearColor CloudLight(0.86f, 0.89f, 0.95f);
	FGlpLook Look;
	if (bOvercast)
	{
		// Under a closed deck the light comes from all of the sky (the photographed one, 0.90). What is left of the sun is a wide soft source from the day's
		// direction, about a tenth of the whole: a little shape and no shadow to be seen. (Until 0.90 it was most of the light, and a grey day had a sun's shadows.)
		Look.Colour = CloudLight;
		Look.SourceAngle = 30.f;
		Look.WhiteTemp = 6500.f;
		Look.LeafLight = 0.35f;
		// The range, 14 km off, keeps three fifths of its light under the grey deck. Rain that fills puddles leaves some 15 km to be seen: the range is a ghost, and every
		// row of trees stands paler than the one before it (0.91; at 9.0e-5 it poured through crystal-clear air).
		Look.Haze = bRaining ? 2.3e-4f : 3.6e-5f;
	}
	switch (Hour)
	{
	case EGlpHour::Sunrise:
		Look.WhiteTemp = 6200.f;
		Look.Shutter = 0.12f;   // 1/250 s
		if (bOvercast)
		{
			// A fifth of the grey day's light, 2.3 stops, under about two stops more exposure: the picture stays a little darker than the day's.
			Look.SunShare = 0.0032f;
			Look.SkyGain = 0.2f;
			Look.bDisc = false;
			Look.EvOffset = bRaining ? -4.5f : -4.1f;
		}
		else
		{
			Look.bLevelSun = false;
			Look.Towards = FVector(-0.991, 0.102, 0.087);   // WorldBuilder.SunriseDirection: 5.85 degrees, bearing 85
			// Measured against the Godot version's sunrise (the plain and the road by the day's offsets): the low sun
			// through the sky atmosphere gives the land more light than the 2300 lux of the first estimate.
			// Six degrees up, the engine's sun gives about twice a real one's light: what stood upright had six times the light of the shade, and with the sun
			// behind the camera a red bumper turned salmon and the number plate burned out, whatever the exposure (0.92). The road, a tenth in its light, stays.
			// Nor did the road and the shade with it, which the sky lights and not the sun: they lay two thirds of a stop too dark. More of the sky's light and less of the sun's gives them that back and
			// leaves the paint and the plate where they were (0.94).
			Look.SunShare = 0.38f;
			Look.EvOffset = -2.2f;
			Look.LeafLight = 0.4f;
			Look.AirLight = FLinearColor(2700.f, 2150.f, 1650.f);
			// The air before the range has the photographed sky's light, not the engine's sky's (the dusk's note).
			Look.SkyFactor = 0.1f;
			// The fog keeps 2^-(density x distance) of what is behind it: at 2.4e-5 a fifth of the range was air, and the forest at its foot stood olive-brown (0.94).
			Look.Haze = 6.0e-5f;
			Look.CloudOffset = -0.19f;   // Godot's coverage 0.22 against the day's 0.41
			Look.Mist = 1.f;
		}
		// The dusk's flare (0.77): the low sun dead ahead on the run east threw the day's 0.12 across the road and the
		// windscreen as a green ghost and a blue disc, and in the rain the lamps' glows, two stops brighter against this
		// exposure than the day's, would do the same.
		Look.Flare = 0.04f;
		break;
	case EGlpHour::Dusk:
		Look.WhiteTemp = 6200.f;
		Look.Shutter = 0.25f;   // 1/120 s
		if (bOvercast)
		{
			// A tenth of the grey day's light, 3.3 stops, under 2.2 stops more exposure: as a dashcam opens up for it. That it is evening its colour says, plainly blue with the lamps as warm
			// points in it, not a picture half of which is black (0.93).
			Look.SunShare = 0.0016f;
			Look.SkyGain = 0.1f;
			Look.bDisc = false;
			Look.WhiteTemp = 5200.f;
			Look.EvOffset = bRaining ? -4.6f : -4.3f;
		}
		else
		{
			Look.bLevelSun = false;
			Look.Towards = FVector(0.961, 0.102, 0.257);   // WorldBuilder.DuskDirection: behind the Tetons' ridge
			// The sun stands a finger's breadth over the ridge and lights the plain (0.90: the range at its true size; before it the valley lay in its shadow, at -3.4).
			Look.EvOffset = -1.2f;
			Look.LeafLight = 0.3f;
			Look.AirLight = FLinearColor(3350.f, 3000.f, 2650.f);
			// In the photograph this sun stands behind a cloud's edge: the land gets less of it than of a bare one, and not so red. At full strength the road ahead was a
			// sheet of yellow sand in which its lines drowned (0.91). Given as it arrives since 0.95: what the engine's air left of it, (1, 0.65, 0.28), still laid sand over road and
			// cabin under a white and blue sky.
			Look.GroundLux = 34000.f;
			Look.Colour = FLinearColor(1.f, 0.74f, 0.45f);
			// Most of what one sees of a range 14 km off is the air before it, and that has the colour of the sky over the ridge. The engine's own air, worked out for its
			// own sky, laid brown before a photographed one: it is left out but for a trace, and the fog gives back the light at the photograph's horizon, as under a deck.
			Look.SkyFactor = 0.06f;
			Look.Haze = 5.0e-5f;
			// Behind a cloud's edge it is no longer half a degree wide, and its shadows have soft edges (0.94).
			Look.SourceAngle = 3.f;
			Look.CloudOffset = -0.09f;   // Godot's 0.32
		}
		Look.Bloom = 0.4f;
		Look.Flare = 0.04f;
		Look.Grain = 0.25f;
		break;
	case EGlpHour::Night:
		Look.WhiteTemp = 6500.f;
		Look.Shutter = 0.5f;   // 1/60 s
		if (bOvercast)
		{
			// The deck itself is the night's photograph. Under an even deck land has about a tenth of the sky's light; with the photograph's own it had a thirtieth and lay black under a
			// bright sky (0.93). What is missing comes from a wide soft light without a mirror image (0.95): given by the sky's light alone, 2.5 times its own, the puddles shone brighter
			// than the sky they mirror. All of it from there, 1.6 lux, a white bonnet was three times as bright as the deck: now the deck is twice as bright and gives the most (0.96).
			Look.SkyGain = 2.f;
			Look.GroundLux = 0.65f;
			Look.Colour = FLinearColor(0.60f, 0.71f, 0.95f);
			Look.bDisc = false;
			Look.SkyLightGain = 1.2f;
		}
		else
		{
			// The moon (WorldBuilder.MoonDirection, bearing 144, as high as in the night's photograph) at 1.5 lux on the ground, some five times a real full
			// moon (1.0 until 0.91: half of the picture was black): the land can be seen beside the lamps, whose road the exposure is set for. Its colour is the eye's night tint, as it
			// arrives on the ground (0.92; until then the air reddened it on its way down, and the night looked like an underexposed evening).
			Look.bLevelSun = false;
			Look.Towards = FVector(-0.557, 0.293, -0.777);
			Look.GroundLux = 1.5f;
			Look.LowestLight = 28.f;
			Look.SkyLightGain = 2.5f;
			// By moonlight an old pale road is about as light as the grass beside it: blades that let noon's share of the light through shone beside a black road (0.93).
			Look.LeafLight = 0.35f;
			Look.AirLight = FLinearColor(0.10f, 0.12f, 0.16f);
			Look.Colour = FLinearColor(0.70f, 0.80f, 1.f);
			Look.SourceAngle = 0.52f;
			Look.CloudOffset = -0.11f;   // Godot's 0.30
			// The moonlit air before the range, by the photograph's horizon (the dusk's note). Half as much left the rock fourteen kilometres off blacker and harsher than by day (0.97).
			Look.Haze = 6.0e-5f;
		}
		Look.EvOffset = -14.f;   // EV100 0: middle grey at 0.125 cd/m2
		// The moonlit Rayleigh sky read two stops over the Godot version's night photo at full strength, and its aerial
		// perspective veiled the far mountains pale blue (the 0.64 bug Godot fixed with DeckDawn); at 0.3 it read 1.6 stops
		// under it.
		Look.SkyFactor = bOvercast ? 0.6f : 0.12f;   // 0.91: the clear night's air is the fog's
		Look.Bloom = 0.3f;
		// No flare: the lamps' glows, thousands of times the night's white, cast ghosts across the frame at 0.05, and at 0.01 a pale disc still stood in the sky ahead of the seat.
		Look.Flare = 0.f;
		Look.Grain = 0.2f;
		// The rain's air at night, scattering about evenly. The beams go away from the seat and the chase camera, so only the
		// light a drop sends back shows them: at 0.7, the mist's forward scattering, the air took it on along the beams and
		// the night rain looked like a clear night with a wet road. (0.90: at 1.5 times the haze the beams hardly showed, at
		// 4 they stood as cones, at 40 the picture was white.)
		Look.bVolumetricFog = bRaining;
		Look.AirExtinction = 1.2f;   // times the rain's haze: 0.00027 a metre
		Look.AirAnisotropy = 0.2f;
		break;
	default:
		Look.Highlights = 1.7f;
		if (bOvercast)
		{
			Look.SunShare = 0.016f;
			Look.EvOffset = bRaining ? -2.4f : -2.1f;
			Look.Highlights = 1.25f;
		}
		else
		{
			// The shade gets back some of what the local exposure took from it, and the whole a tenth more contrast: the milky veil goes, the sunlit half of the picture stays as light as it was (0.98).
			Look.Contrast = 1.10f;
			Look.OpenShadow = 0.94f;
		}
		break;
	}
	if (Weather == GLP_WEATHER_WET && Hour != EGlpHour::Night)
	{
		// After the rain it rises from the same places, grey under the deck.
		Look.Mist = 0.8f;
		Look.MistColour = FLinearColor(0.55f, 0.57f, 0.6f);
	}
	Look.SkyOnGround = bOvercast ? 1.f : Hour == EGlpHour::Day ? 0.25f : 0.7f;
	return Look;
}

/**
 * The same look over a level without the hour's photographed sky: the plain level a clean checkout builds (75 000 lux of sun). What the dome would light is the one
 * directional light's work there, with the shares, the exposures and the fog it had until 0.90, and a puff of smoke stands in the grey sky's mean light.
 */
inline FGlpLook GlpLookWithoutDome(FGlpLook Look, EGlpHour Hour, int32 Weather)
{
	// By the hour (day, sunrise, dusk, night) and the weather (clear, grey, rain).
	const int32 Row = Hour == EGlpHour::Sunrise ? 1 : Hour == EGlpHour::Dusk ? 2 : Hour == EGlpHour::Night ? 3 : 0;
	static constexpr float Ev[4][3] = { { 0.f, -2.4f, -2.8f }, { -2.f, -4.1f, -4.4f }, { -3.4f, -3.8f, -4.f }, { -13.f, -13.f, -13.f } };
	Look.EvOffset = Ev[Row][Weather == GLP_WEATHER_DRY ? 0 : Weather == GLP_WEATHER_RAIN ? 2 : 1];
	Look.Haze = 0.f;
	Look.SkyFactor = Hour == EGlpHour::Night ? 0.6f : 1.f;
	if (Weather != GLP_WEATHER_DRY)
	{
		Look.PlainFog = Weather == GLP_WEATHER_RAIN ? 4.5f : 2.5f;
		Look.AirExtinction = 2.f;
		Look.SourceAngle = 12.f;
		Look.SunShare = Hour == EGlpHour::Sunrise ? 0.024f : Hour == EGlpHour::Dusk ? 0.012f : 0.12f;
		Look.GroundLux = Hour == EGlpHour::Night ? 0.45f : 0.f;
		Look.AirLight = Look.Colour * ((Look.GroundLux > 0.f ? Look.GroundLux : 75000.f * Look.SunShare) / UE_PI);
	}
	else if (Hour == EGlpHour::Dusk)
	{
		// That level's range is five times too near: the valley lies in its shadow, and the sky is its only light.
		Look.GroundLux = 0.f;
		Look.SunShare = 1.f;
		Look.Colour = FLinearColor::White;
	}
	else if (Hour == EGlpHour::Night)
	{
		Look.GroundLux = 0.7f;
	}
	return Look;
}
