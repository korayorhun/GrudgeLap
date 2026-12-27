#pragma once

#include "CoreMinimal.h"
#include "UObject/Object.h"
#include "grudgelap_physics.h"
#include "GlpInstruments.generated.h"

class UCanvas;
class UCanvasRenderTarget2D;
class UTexture;

/**
 * The car's instrument panel (InstrumentCluster.cs), drawn into a texture every frame: a speedometer with an
 * odometer, a tachometer with its red zone, a gear readout between them and the warning lights that glow while
 * the engine is off. The texture is the face of the binnacle in an old cockpit; the other views have the same
 * dials at the foot of the screen, drawn straight over the picture (AGlpHud, Over), so both always agree.
 */
UCLASS()
class UGlpInstruments : public UObject
{
	GENERATED_BODY()

public:
	/** Creates the render target; WorldContext is any object of the world it is drawn for. */
	void Create(UObject* WorldContext);

	UTexture* Texture() const;

	/** A new credit: the odometer starts again from zero. */
	void ResetOdometer() { Odometer = 0.0; }

	/** Takes the frame's readings; bShown: a cabin shows the panel, so it is painted again. */
	void Update(const glp_state& InState, const glp_car_spec& InSpec, bool bInKmh, float DeltaSeconds, bool bShown);

	/** The same dials over the picture (0.90): smoked glass that lets the road through in place of the panel's black plate. P's canvas is the panel's, PanelWidth x PanelHeight. */
	void Over(const struct FGlpPainter& P) const { Paint(P, true); }

	static constexpr float PanelWidth = 1024.f;
	static constexpr float PanelHeight = 400.f;

private:
	UFUNCTION()
	void Draw(UCanvas* Canvas, int32 Width, int32 Height);

	void Paint(const struct FGlpPainter& P, bool bOver) const;

	UPROPERTY()
	TObjectPtr<UCanvasRenderTarget2D> Target;

	glp_state State{};
	glp_car_spec Spec{};
	bool bKmh = false;
	bool bHasState = false;
	double Odometer = 0.0;   // metres since the credit started
};

/**
 * The dials of a cabin made again for 0.90 (Scripts/world/cars.py): printed faces with needles of their own over them, which the game turns, and the few things
 * that change on a face as small live pictures (an odometer's drums, a display). What the simulation does not know (water, oil, volts, fuel) follows from what
 * it does, as in a car that has been driven to the start.
 */
struct FGlpGauges
{
	/** The frame's readings, damped as a needle is. */
	void Update(UObject* WorldContext, const glp_state& State, const glp_car_spec& Spec, bool bKmh, float DeltaSeconds);

	/**
	 * A gauge's reading in the unit its face is printed in: speed_kmh, speed_mph, rpm (thousands), water and oil_temp (degrees C), oil_pressure and boost (bar),
	 * volts, fuel (0 to 1), clock_hour (0 to 12), clock_minute (0 to 60). 0 for a name it does not know.
	 */
	float Read(const FString& Gauge) const;

	/**
	 * The picture behind a quad tagged GLP.Live.<name>.<colour>: odo (seven drums, 7:1), trip (four drums, 4:1), gear (1:1), lcd (2:1: the clock, the gear, the
	 * odometer), clock (3:1, the hour alone), speed (2:1, digits alone). Made the first time a car asks for it, drawn again when what it shows has changed.
	 */
	UTexture* Live(UObject* WorldContext, const FString& Name);

	/** A new credit: the trip starts again from zero (the car's own mileage goes on). */
	void Reset() { Trip = 0.0; }

	/** The clocks' time where the light says so, hours after midnight, going on from there (0.92; until then the computer's own: 22:49 under a noon sun). */
	void SetClock(float Hours)
	{
		if (Hours != ClockSet)
		{
			ClockSet = Hours;
			ClockRun = 0.0;
		}
	}

private:
	struct FPicture
	{
		TStrongObjectPtr<class UTextureRenderTarget2D> Target;
		FString Shown;
		double Since = -1.0;   // ClockRun when it was drawn last
	};
	void Draw(UObject* WorldContext, const FString& Name, FPicture& Picture) const;

	TMap<FString, FPicture> Pictures;
	double Trip = 0.0;       // metres since the credit started
	double Driven = 0.0;     // metres since the game started
	float ClockSet = 11.4f;  // hours after midnight
	double ClockRun = 0.0;   // seconds since it was set
	float Speed = 0.f;       // m/s, as the needle shows it
	float Rpm = 0.f;
	float Oil = 0.f;         // bar
	float Boost = 0.f;       // bar over the air's own
	float Volts = 12.3f;
	float Water = 84.f;      // degrees C
	int32 Gear = 0;
	bool bKmh = false;
};
