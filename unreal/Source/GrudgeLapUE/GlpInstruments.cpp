#include "GlpInstruments.h"

#include "Engine/Canvas.h"
#include "Engine/CanvasRenderTarget2D.h"
#include "Engine/TextureRenderTarget2D.h"
#include "GlpDraw.h"
#include "GlpSpace.h"
#include "Kismet/KismetRenderingLibrary.h"

namespace
{
	// The panel is laid out on 1024 x 400 (InstrumentCluster.PanelSize) and its texture drawn at twice that: the mip
	// chain then smooths the edges on the small binnacle face, where the canvas draws none.
	constexpr int32 Supersample = 2;

	using EAlign = FGlpPainter::EAlign;

	const FLinearColor& Ink()
	{
		static const FLinearColor Colour = FGlpPainter::Srgb(0.92f, 0.92f, 0.9f);
		return Colour;
	}

	/** bOver: straight over the picture, on a disc of smoked glass with a fine bright rim. */
	void Dial(const FGlpPainter& P, const FVector2D& Centre, float Radius, float Value, float Max, int32 Majors, int32 MinorsPerMajor, const TCHAR* Caption, float RedlineFrom, bool bOver)
	{
		constexpr float Start = UE_PI * 0.75f;
		constexpr float Sweep = UE_PI * 1.5f;
		if (bOver)
		{
			P.Circle(Centre, Radius + 14.f, FLinearColor(0.f, 0.f, 0.f, 0.60f));
			P.Arc(Centre, Radius + 14.f, 0.f, UE_TWO_PI, 72, FLinearColor(1.f, 1.f, 1.f, 0.22f), 2.f);
		}
		else
		{
			P.Circle(Centre, Radius + 8.f, FGlpPainter::Srgb(0.16f, 0.16f, 0.17f));
			P.Circle(Centre, Radius + 3.f, FGlpPainter::Srgb(0.005f, 0.005f, 0.008f));
		}
		if (RedlineFrom > 0.f)
		{
			P.Arc(Centre, Radius - 9.f, Start + Sweep * (RedlineFrom / Max), Start + Sweep, 16, FGlpPainter::Srgb(0.85f, 0.12f, 0.08f), 12.f);
		}
		const int32 Steps = Majors * MinorsPerMajor;
		for (int32 i = 0; i <= Steps; i++)
		{
			const bool bMajor = i % MinorsPerMajor == 0;
			const float A = Start + Sweep * i / Steps;
			const FVector2D Dir(FMath::Cos(A), FMath::Sin(A));
			P.Line(Centre + Dir * (Radius - (bMajor ? 22.f : 11.f)), Centre + Dir * (Radius - 2.f), Ink(), bMajor ? 4.f : 2.f);
			if (bMajor)
			{
				const FVector2D At = Centre + Dir * (Radius - 48.f) - FVector2D(24.f, -9.f);
				P.Text(FString::Printf(TEXT("%.0f"), Max * i / Steps), At.X, At.Y, EAlign::Centre, 48.f, 24.f, Ink());
			}
		}
		P.Text(Caption, Centre.X - 80.f, Centre.Y + 50.f, EAlign::Centre, 160.f, bOver ? 18.f : 16.f, FGlpPainter::Srgb(0.7f, 0.7f, 0.7f));
		const float T = FMath::Clamp(Value / Max, 0.f, 1.f);
		const float Angle = Start + Sweep * T;
		const FVector2D Along(FMath::Cos(Angle), FMath::Sin(Angle));
		const FVector2D Across(-Along.Y, Along.X);
		// Its tip four units wide: drawn to a point it thinned away to nothing just where it is read.
		const FVector2D Tail = Centre - Along * 24.f, Tip = Centre + Along * (Radius - 14.f);
		const FVector2D Needle[] = { Tail + Across * 5.f, Tip + Across * 2.f, Tip - Across * 2.f, Tail - Across * 5.f };
		P.Convex(Needle, FGlpPainter::Srgb(1.f, 0.42f, 0.12f));
		// Its cap, paler than the disc: in the disc's own tone it was not to be seen, and the needle's tail lay beyond a gap as a crumb of its own.
		P.Circle(Centre, 15.f, FGlpPainter::Srgb(0.46f, 0.46f, 0.47f));
		P.Circle(Centre, 12.5f, FGlpPainter::Srgb(0.27f, 0.27f, 0.28f));
	}

	void Readout(const FGlpPainter& P, const FVector2D& Centre, const FString& Text, float Size)
	{
		const float X = Centre.X - 56.f;
		const float Y = Centre.Y - 15.f;
		P.Rect(X, Y, 112.f, 30.f, FLinearColor::Black);
		P.Frame(X, Y, 112.f, 30.f, FGlpPainter::Srgb(0.25f, 0.25f, 0.27f), 1.5f);
		P.Text(Text, X, Y + 30.f - 7.f, EAlign::Centre, 112.f, Size, FGlpPainter::Srgb(0.85f, 0.85f, 0.8f));
	}

	void Lamp(const FGlpPainter& P, const FVector2D& Centre, const TCHAR* Label, bool bLit)
	{
		P.Circle(Centre, 16.f, bLit ? FGlpPainter::Srgb(0.95f, 0.12f, 0.08f) : FGlpPainter::Srgb(0.12f, 0.03f, 0.03f));
		P.Text(Label, Centre.X - 20.f, Centre.Y + 5.f, EAlign::Centre, 40.f, 12.f, bLit ? FGlpPainter::Srgb(1.f, 0.9f, 0.85f) : FGlpPainter::Srgb(0.35f, 0.25f, 0.25f));
	}
}

void UGlpInstruments::Create(UObject* WorldContext)
{
	Target = UCanvasRenderTarget2D::CreateCanvasRenderTarget2D(WorldContext, UCanvasRenderTarget2D::StaticClass(),
		FMath::RoundToInt32(PanelWidth) * Supersample, FMath::RoundToInt32(PanelHeight) * Supersample);
	if (!Target)
	{
		return;
	}
	Target->ClearColor = FGlpPainter::Srgb(0.025f, 0.025f, 0.03f);
	Target->bAutoGenerateMips = true;
	Target->OnCanvasRenderTargetUpdate.AddDynamic(this, &UGlpInstruments::Draw);
	Target->UpdateResource();
}

UTexture* UGlpInstruments::Texture() const
{
	return Target;
}

void UGlpInstruments::Update(const glp_state& InState, const glp_car_spec& InSpec, bool bInKmh, float DeltaSeconds, bool bShown)
{
	State = InState;
	Spec = InSpec;
	bKmh = bInKmh;
	bHasState = true;
	Odometer += FMath::Abs(State.speed) * DeltaSeconds;
	if (Target && bShown)
	{
		Target->FastUpdateResource();
	}
}

void UGlpInstruments::Draw(UCanvas* Canvas, int32 Width, int32 Height)
{
	Paint(FGlpPainter(Canvas, static_cast<float>(Width) / PanelWidth), false);
}

void UGlpInstruments::Paint(const FGlpPainter& P, bool bOver) const
{
	if (!bOver)
	{
		P.Rect(0.f, 0.f, PanelWidth, PanelHeight, FGlpPainter::Srgb(0.025f, 0.025f, 0.03f));
	}
	if (!bHasState)
	{
		return;
	}
	const bool bRunning = State.engine_running != 0;

	const float Speed = FMath::Abs(State.speed) * (bKmh ? GlpSpace::KmhPerMps : GlpSpace::MphPerMps);
	const float SpeedMax = bKmh ? FMath::RoundToFloat(Spec.speedo_max_mph * 1.6f / 20.f) * 20.f : Spec.speedo_max_mph;
	const FVector2D SpeedCentre(262.f, 206.f);
	// Numbers every 20 (every 40 on a long km/h scale) with four ticks between: denser scales are unreadable at a glance.
	const float Step = bKmh && SpeedMax > 280.f ? 40.f : 20.f;
	const TCHAR* Unit = bKmh ? TEXT("km/h") : TEXT("MPH");
	Dial(P, SpeedCentre, 176.f, Speed, SpeedMax, FMath::RoundToInt(SpeedMax / Step), 4, bOver ? TEXT("") : Unit, -1.f, bOver);
	const double Distance = bKmh ? Odometer / 1000.0 : Odometer / 1609.344;
	const FString Driven = FString::Printf(TEXT("%07.1f"), Distance);
	const FVector2D Drums = SpeedCentre + FVector2D(0.f, 92.f);
	if (bOver)
	{
		// Over the picture the speed itself stands where the eye looks for it, as large as the gear (0.92; until then the distance driven stood there).
		// No larger than this: three figures must stay clear of the scale's first and last number.
		P.Text(FString::FromInt(FMath::RoundToInt(Speed)), SpeedCentre.X - 90.f, SpeedCentre.Y + 107.f, EAlign::Centre, 180.f, 62.f, FLinearColor::White, true);
		P.Text(Unit, SpeedCentre.X - 60.f, SpeedCentre.Y + 138.f, EAlign::Centre, 120.f, 20.f, FGlpPainter::Srgb(0.8f, 0.8f, 0.8f), true);
	}
	else
	{
		Readout(P, Drums, Driven, 22.f);
	}

	const float Redline = Spec.redline_rpm;
	const float TachMax = FMath::CeilToFloat((Redline + 800.f) / 1000.f);
	Dial(P, FVector2D(762.f, 206.f), 176.f, FMath::Max(State.rpm, 0.f) / 1000.f, TachMax, FMath::RoundToInt(TachMax), 5, TEXT("RPM x 1000"), Redline / 1000.f, bOver);

	// Gear readout and warning lights in the column between the dials.
	const FString Gear = State.gear < 0 ? TEXT("R") : State.gear == 0 ? TEXT("N") : FString::FromInt(State.gear);
	if (!bOver)
	{
		P.Rect(474.f, 120.f, 76.f, 76.f, FGlpPainter::Srgb(0.01f, 0.03f, 0.02f));
		P.Frame(474.f, 120.f, 76.f, 76.f, FGlpPainter::Srgb(0.3f, 0.3f, 0.32f), 2.f);
	}
	else
	{
		// A ground of its own, as the dials have: the yellow figure went under on the road's yellow line.
		P.Circle(FVector2D(512.f, 154.f), 48.f, FGlpPainter::Srgb(0.f, 0.f, 0.f, 0.42f));
	}
	P.Text(Gear, 474.f, 196.f - 14.f, EAlign::Centre, 76.f, bOver ? 84.f : 54.f, FGlpPainter::Srgb(1.f, 0.75f, 0.2f), bOver);
	const TCHAR* Mode = State.transmission == GLP_AUTOMATIC ? TEXT("AUTO") : State.transmission == GLP_MANUAL_AUTO_CLUTCH ? TEXT("STICK") : TEXT("CLUTCH");
	P.Text(Mode, 442.f, 222.f, EAlign::Centre, 140.f, bOver ? 20.f : 16.f, bOver ? Ink() : FGlpPainter::Srgb(0.65f, 0.65f, 0.65f), bOver);
	// Oil pressure and charge lamps light up with the ignition on and the engine stopped, as in any car; over the picture a dark one is not there.
	if (!bRunning || !bOver)
	{
		Lamp(P, FVector2D(490.f, 268.f), TEXT("OIL"), !bRunning);
		Lamp(P, FVector2D(534.f, 268.f), TEXT("BAT"), !bRunning);
	}
}

namespace
{
	/** Towards Target with the time constant Seconds, whatever the frame rate. */
	void Settle(float& Value, float Target, float Seconds, float DeltaSeconds)
	{
		Value += (Target - Value) * (1.f - FMath::Exp(-DeltaSeconds / Seconds));
	}

	/** An odometer's drums, the number's last digit in tenths: each drum darkens to its upper and lower edge as it curves away, and turns as the one below passes nine. */
	void Drums(const FGlpPainter& P, double Value, int32 Count, float Cell, float Height, bool bTenths)
	{
		double Below = FMath::Frac(Value * (bTenths ? 10.0 : 1.0));
		int64 Whole = static_cast<int64>(FMath::Floor(Value * (bTenths ? 10.0 : 1.0)));
		for (int32 i = Count - 1; i >= 0; i--)
		{
			const int32 Digit = static_cast<int32>(Whole % 10);
			const bool bLight = bTenths && i == Count - 1;
			// The last drum creeps; the others follow while the one below goes from nine to nought.
			const float Turn = i == Count - 1 ? static_cast<float>(Below) : static_cast<float>(FMath::Max(0.0, (Below - 0.9) * 10.0));
			const float X = i * Cell;
			const FLinearColor Ground = bLight ? FGlpPainter::Srgb(0.80f, 0.79f, 0.75f) : FGlpPainter::Srgb(0.055f, 0.055f, 0.06f);
			const FLinearColor Figure = bLight ? FGlpPainter::Srgb(0.07f, 0.07f, 0.07f) : FGlpPainter::Srgb(0.87f, 0.86f, 0.82f);
			P.Rect(X, 0.f, Cell, Height, Ground);
			for (int32 Step = 0; Step < 2; Step++)
			{
				const float Down = Height * (0.80f + (Step == 0 ? -Turn : 1.f - Turn));
				P.Text(FString::FromInt((Digit + Step) % 10), X, Down, FGlpPainter::EAlign::Centre, Cell, Height * 0.86f, Figure);
			}
			P.Shade(X, 0.f, Cell, Height, 1, 8, [](float, float Down)
			{
				const float Away = FMath::Abs(Down - 0.5f) * 2.f;
				return FLinearColor(0.f, 0.f, 0.f, 0.75f * Away * Away * Away);
			});
			P.Rect(X, 0.f, Cell * 0.035f, Height, FLinearColor::Black);
			Below = (Digit + Below) / 10.0;
			Whole /= 10;
		}
	}

	FLinearColor Lit(const FString& Colour)
	{
		return Colour == TEXT("amber") ? FGlpPainter::Srgb(1.f, 0.62f, 0.16f) : Colour == TEXT("red") ? FGlpPainter::Srgb(1.f, 0.16f, 0.10f) : Colour == TEXT("green") ? FGlpPainter::Srgb(0.42f, 0.95f, 0.45f)
			: Colour == TEXT("blue") ? FGlpPainter::Srgb(0.45f, 0.72f, 1.f) : Colour == TEXT("dark") ? FGlpPainter::Srgb(0.06f, 0.07f, 0.06f) : FGlpPainter::Srgb(0.93f, 0.95f, 0.97f);
	}

	/** An hour in the squared figures of a segment display: Middle the line's own middle, Height a figure's. */
	void Segments(const FGlpPainter& P, const FString& Text, const FVector2D& Middle, double Height, const FLinearColor& Ink)
	{
		// A figure's seven bars, from the top one clockwise to the upper left, the middle one last: their ends as shares of its box, and the bars that 0 to 9 light.
		static const FVector2D Ends[7][2] = {{{0, 0}, {1, 0}}, {{1, 0}, {1, 0.5}}, {{1, 0.5}, {1, 1}}, {{0, 1}, {1, 1}}, {{0, 0.5}, {0, 1}}, {{0, 0}, {0, 0.5}}, {{0, 0.5}, {1, 0.5}}};
		static constexpr uint8 Lights[10] = {0x3F, 0x06, 0x5B, 0x4F, 0x66, 0x6D, 0x7D, 0x07, 0x7F, 0x6F};
		// The proportions of cabin_draw.py's squared figures, which the display's other numbers are printed in.
		const FVector2D Box(Height * 0.62, Height);
		const double Half = Height * 0.0625, Step = Height * 0.88, Colon = Height * 0.44;
		double X = Middle.X - (Step * (Text.Len() - 1) + Colon - (Step - Box.X)) / 2.0;
		auto Bar = [&](const FVector2D& From, const FVector2D& To)
		{
			P.Rect(From.X - Half, From.Y - Half, To.X - From.X + 2.0 * Half, To.Y - From.Y + 2.0 * Half, Ink);
		};
		for (const TCHAR Sign : Text)
		{
			const FVector2D Corner(X, Middle.Y - Height / 2.0);
			if (!FChar::IsDigit(Sign))
			{
				for (const double Down : {0.28, 0.72})
				{
					const FVector2D Dot = Corner + FVector2D(Height * 0.09, Height * Down);
					Bar(Dot, Dot);
				}
				X += Colon;
				continue;
			}
			for (int32 i = 0; i < 7; i++)
			{
				if (Lights[Sign - TEXT('0')] >> i & 1)
				{
					Bar(Corner + Ends[i][0] * Box, Corner + Ends[i][1] * Box);
				}
			}
			X += Step;
		}
	}
}

void FGlpGauges::Update(UObject* WorldContext, const glp_state& State, const glp_car_spec& Spec, bool bInKmh, float DeltaSeconds)
{
	const bool bRunning = State.engine_running != 0;
	bKmh = bInKmh;
	Gear = State.gear;
	Trip += FMath::Abs(State.speed) * DeltaSeconds;
	ClockRun += DeltaSeconds;
	Driven += FMath::Abs(State.speed) * DeltaSeconds;
	Settle(Speed, FMath::Abs(State.speed), 0.09f, DeltaSeconds);
	Settle(Rpm, FMath::Max(State.rpm, 0.f), 0.045f, DeltaSeconds);
	const float Revs = FMath::Clamp(State.rpm / FMath::Max(Spec.redline_rpm, 1.f), 0.f, 1.1f);
	Settle(Oil, bRunning ? 1.6f + 3.6f * FMath::Min(Revs / 0.6f, 1.f) : 0.f, 0.35f, DeltaSeconds);
	Settle(Boost, !bRunning ? 0.f : State.engine_torque > 20.f ? FMath::GetMappedRangeValueClamped(FVector2f(0.30f, 0.55f), FVector2f(-0.1f, 1.f), Revs) : -0.6f, 0.30f, DeltaSeconds);
	Settle(Volts, bRunning ? 13.9f : 12.2f, 0.8f, DeltaSeconds);
	Settle(Water, bRunning ? 88.f + 5.f * Revs : 84.f, 40.f, DeltaSeconds);
	for (TPair<FString, FPicture>& Picture : Pictures)
	{
		Draw(WorldContext, Picture.Key, Picture.Value);
	}
}

float FGlpGauges::Read(const FString& Gauge) const
{
	if (Gauge == TEXT("speed_kmh")) return Speed * GlpSpace::KmhPerMps;
	if (Gauge == TEXT("speed_mph")) return Speed * GlpSpace::MphPerMps;
	if (Gauge == TEXT("rpm")) return Rpm / 1000.f;
	if (Gauge == TEXT("water")) return Water;
	if (Gauge == TEXT("oil_temp")) return Water + 7.f;
	if (Gauge == TEXT("oil_pressure")) return Oil;
	if (Gauge == TEXT("boost")) return Boost;
	if (Gauge == TEXT("volts")) return Volts;
	if (Gauge == TEXT("fuel")) return FMath::Max(0.68f - static_cast<float>(Driven) / 400000.f, 0.1f);
	const double Hours = ClockSet + ClockRun / 3600.0;
	if (Gauge == TEXT("clock_hour")) return static_cast<float>(FMath::Fmod(Hours, 12.0));
	if (Gauge == TEXT("clock_minute")) return static_cast<float>(FMath::Frac(Hours) * 60.0);
	return 0.f;
}

UTexture* FGlpGauges::Live(UObject* WorldContext, const FString& Name)
{
	FPicture& Picture = Pictures.FindOrAdd(Name);
	if (!Picture.Target)
	{
		const FString Kind = Name.Contains(TEXT(".")) ? Name.Left(Name.Find(TEXT("."))) : Name;
		const FIntPoint Size = Kind == TEXT("odo") ? FIntPoint(896, 128) : Kind == TEXT("trip") ? FIntPoint(512, 128) : Kind == TEXT("gear") ? FIntPoint(256, 256) : Kind == TEXT("clock") ? FIntPoint(384, 128) : FIntPoint(512, 256);
		UTextureRenderTarget2D* Target = NewObject<UTextureRenderTarget2D>(WorldContext);
		Target->RenderTargetFormat = RTF_RGBA8;
		Target->ClearColor = FLinearColor::Black;
		Target->bAutoGenerateMips = true;
		Target->InitAutoFormat(Size.X, Size.Y);
		Target->UpdateResourceImmediate(true);
		Picture.Target.Reset(Target);
		Draw(WorldContext, Name, Picture);
	}
	return Picture.Target.Get();
}

void FGlpGauges::Draw(UObject* WorldContext, const FString& Name, FPicture& Picture) const
{
	FString Kind = Name, Colour;
	Name.Split(TEXT("."), &Kind, &Colour);
	const double Unit = bKmh ? 1000.0 : 1609.344;
	// A car that has seen some road before it came here.
	const double Odometer = (48213.4 * 1609.344 + Driven) / Unit, Away = Trip / Unit;
	const FString GearText = Gear < 0 ? TEXT("R") : Gear == 0 ? TEXT("N") : FString::FromInt(Gear);
	const int32 Minutes = FMath::FloorToInt32((ClockSet + ClockRun / 3600.0) * 60.0 + 0.01);
	const FString Clock = FString::Printf(TEXT("%d:%02d"), Minutes / 60 % 24, Minutes % 60);
	const int32 Figures = FMath::RoundToInt(Speed * (bKmh ? GlpSpace::KmhPerMps : GlpSpace::MphPerMps));
	// What the picture would show, to the fineness the eye could tell: it is drawn again when that changes.
	const FString Shows = Kind == TEXT("odo") ? FString::Printf(TEXT("%.2f"), Odometer) : Kind == TEXT("trip") ? FString::Printf(TEXT("%.2f"), Away) : Kind == TEXT("gear") ? GearText
		: Kind == TEXT("clock") ? Clock : Kind == TEXT("speed") ? FString::FromInt(Figures) : FString::Printf(TEXT("%s %s %.1f"), *GearText, *Clock, Odometer);
	// A digital speedometer holds its figures long enough to be read, as the real ones do. At 0.2 s two of them stood on top of each other for half of the time: the upscaler, which is not
	// told that a picture on a surface has changed, takes some frames to let go of the old one.
	const bool bHeld = Kind == TEXT("speed") && Picture.Since >= 0.0 && ClockRun >= Picture.Since && ClockRun - Picture.Since < 0.4;
	if (Shows == Picture.Shown || !Picture.Target || bHeld)
	{
		return;
	}
	Picture.Shown = Shows;
	Picture.Since = ClockRun;
	UCanvas* Canvas = nullptr;
	FVector2D Size;
	FDrawToRenderTargetContext Context;
	UKismetRenderingLibrary::BeginDrawCanvasToRenderTarget(WorldContext, Picture.Target.Get(), Canvas, Size, Context);
	if (Canvas)
	{
		const FGlpPainter P(Canvas, 1.f);
		// A clock among a display's printed words has that display's own two colours, in hexadecimal: a ground of another shade stood round it as a patch.
		TArray<FString> Printed;
		Colour.ParseIntoArray(Printed, TEXT("-"));
		const bool bPrinted = Printed.Num() > 1;
		const FLinearColor Ink = bPrinted ? FLinearColor::FromSRGBColor(FColor::FromHex(Printed[0])) : Lit(Colour);
		const float W = static_cast<float>(Size.X), H = static_cast<float>(Size.Y);
		// A reflecting display is dark figures on grey-green; the others are lit figures on black.
		P.Rect(0.f, 0.f, W, H, bPrinted ? FLinearColor::FromSRGBColor(FColor::FromHex(Printed[1])) : Colour == TEXT("dark") ? FGlpPainter::Srgb(0.55f, 0.58f, 0.50f) : FGlpPainter::Srgb(0.012f, 0.012f, 0.014f));
		if (Kind == TEXT("odo"))
		{
			Drums(P, Odometer, 7, W / 7.f, H, true);
		}
		else if (Kind == TEXT("trip"))
		{
			Drums(P, FMath::Fmod(Away, 1000.0), 4, W / 4.f, H, true);
		}
		else if (Kind == TEXT("gear"))
		{
			P.Text(GearText, 0.f, H * 0.80f, FGlpPainter::EAlign::Centre, W, H * 0.84f, Ink);
		}
		else if (Kind == TEXT("clock") && Printed.Num() > 2)
		{
			Segments(P, Clock, FVector2D(W, H) / 2.0, H * 0.68, Ink);
		}
		else if (Kind == TEXT("clock"))
		{
			P.Text(Clock, 0.f, H * 0.83f, FGlpPainter::EAlign::Centre, W, H * 0.92f, Ink);
		}
		else if (Kind == TEXT("speed"))
		{
			// "large": as high as the quad allows, the McLaren's, whose real display has nothing larger in its middle.
			const bool bLarge = Colour == TEXT("large");
			P.Text(FString::FromInt(Figures), 0.f, H * (bLarge ? 0.87f : 0.76f), FGlpPainter::EAlign::Centre, W, H * (bLarge ? 1.04f : 0.72f), Ink);
		}
		else
		{
			P.Text(Clock, W * 0.05f, H * 0.22f, FGlpPainter::EAlign::Left, W * 0.5f, H * 0.17f, Ink);
			P.Text(GearText, 0.f, H * 0.70f, FGlpPainter::EAlign::Centre, W, H * 0.46f, Ink);
			P.Text(FString::Printf(TEXT("%.0f %s"), Odometer, bKmh ? TEXT("km") : TEXT("mi")), 0.f, H * 0.93f, FGlpPainter::EAlign::Centre, W, H * 0.16f, Ink);
		}
	}
	UKismetRenderingLibrary::EndDrawCanvasToRenderTarget(WorldContext, Context);
	// The smaller sizes, which a dial a few pixels tall is read from: drawing to the target does not make them.
	Picture.Target->UpdateResourceImmediate(false);
}
