#include "GlpCarNoise.h"

using namespace GlpSound;

namespace
{
	// The levels at 30 m/s, of BodyNoise and TyreMix: the wind against the tyres' roar, over which it takes over at about 110 km/h.
	constexpr float ReferenceSpeed = 30.f;
	constexpr float RollGain = 0.34f;
	constexpr float WindGain = 0.0456f;
	constexpr float SprayGain = 0.5f;      // of a recording at -20 dBFS
	constexpr float WhineGain = 0.016f;
	constexpr float FinalGain = 0.006f;
	constexpr float PassGain = 0.08f;
	constexpr float AbsGain = 0.05f;
	constexpr float WindTopSpeed = 55.f;   // past it neither the wind nor the roar grows: they would bury the engine

	float GripOf(int32 Weather)
	{
		return Weather == GLP_WEATHER_RAIN ? 0.68f : Weather == GLP_WEATHER_WET ? 0.74f : 1.f;
	}

	float Wrap(double& Phase, double Step)
	{
		Phase += Step;
		if (Phase >= 1.0)
		{
			Phase -= FMath::FloorToDouble(Phase);
		}
		return static_cast<float>(Phase);
	}

	float SinTurn(float Turns) { return FMath::Sin(Turns * UE_TWO_PI); }
}

const FGlpCarNoise::FCar& FGlpCarNoise::Car(int32 Style)
{
	static const FCar Cars[] =
	{
		{ 3.21f, false, false, 490.f, 1.f, 0.165f, { 3.f, 3.14f, 2.11f, 1.46f, 1.f } },
		{ 4.9f, false, true, 528.f, 1.15f, 0.156f, { 3.1f, 3.08f, 2.19f, 1.63f, 1.29f, 1.03f, 0.84f, 0.69f } },
		{ 3.69f, true, false, 161.f, 1.f, 0.17f, { 3.33f, 2.92f, 1.85f, 1.36f, 1.07f, 0.86f } },
		{ 3.111f, false, true, 304.f, 1.f, 0.164f, { 3.545f, 3.5f, 2.176f, 1.523f, 1.156f, 0.916f } },
		{ 4.235f, true, true, 320.f, 1.08f, 0.157f, { 3.084f, 3.357f, 2.087f, 1.469f, 1.098f, 0.856f, 0.716f } },
		{ 4.1f, false, false, 123.f, 0.86f, 0.19f, { 3.526f, 3.667f, 2.1f, 1.361f, 1.f, 0.881f } },
		{ 3.777f, true, false, 102.f, 0.82f, 0.208f, { 3.083f, 3.818f, 2.235f, 1.478f, 1.036f, 0.852f } },
		{ 2.47f, false, true, 500.f, 1.04f, 0.211f, { 4.62f, 5.1f, 2.78f, 1.75f, 1.25f, 1.f, 0.81f } },
		{ 5.14f, false, true, 540.f, 1.17f, 0.159f, { 3.f, 3.08f, 2.19f, 1.63f, 1.29f, 1.03f, 0.84f, 0.69f } },
		{ 3.56f, true, true, 186.f, 1.03f, 0.166f, { 3.55f, 3.55f, 2.24f, 1.52f, 1.16f, 0.95f } },
		{ 3.56f, true, true, 144.f, 0.94f, 0.191f, { 3.818f, 3.909f, 2.158f, 1.48f, 1.121f, 0.921f } },
		{ 3.45f, true, true, 370.f, 1.12f, 0.149f, { 4.55f, 3.77f, 2.09f, 1.48f, 1.09f, 0.88f, 0.728f } },
		{ 4.1f, false, true, 205.f, 1.f, 0.151f, { 3.437f, 3.626f, 2.188f, 1.541f, 1.213f, 1.f, 0.767f } },
		{ 4.067f, true, true, 148.f, 0.94f, 0.162f, { 3.545f, 3.364f, 1.864f, 1.321f, 1.029f, 0.821f } },
	};
	return Cars[FMath::Clamp(Style, 0, static_cast<int32>(UE_ARRAY_COUNT(Cars)) - 1)];
}

void FGlpCarNoise::Read(const glp_state& State, const glp_car_spec& Spec, bool bLive, bool bInside, float DeltaSeconds, FFrame& Out)
{
	const FCar& Of = Car(Spec.style);
	const float Speed = FVector3f(State.velocity[0], State.velocity[1], State.velocity[2]).Size();
	const float Wetness = Clamp01(State.wetness);
	// The slip at which the tyres hold most (TireModel): two units of normalised slip along the wheel, the tangent of the
	// slip angle across it, both falling with the road's grip.
	const float Grip = 1.08f * Of.Grip * GripOf(State.weather);
	const float PeakRatio = 2.f * Grip / 18.f;
	const float PeakTangent = Of.PeakAngle * GripOf(State.weather);
	float Travel = 0.f;
	int32 Standing = 0;
	for (int32 i = 0; i < 4; i++)
	{
		Travel += State.wheel_contact[i] ? State.wheel_compression[i] : 0.f;
		Standing += State.wheel_contact[i] ? 1 : 0;
	}
	Travel = FMath::Max(Travel / FMath::Max(Standing, 1), 0.02f);

	float SquealSum = 0.f, HowlSum = 0.f, ScrubSum = 0.f, SquealSlip = 0.f, HowlSlide = 0.f, ScrubSlide = 0.f;
	float Asphalt = 0.f, Loose = 0.f, LooseSpin = 0.f;
	bool bHeldBack = false;
	for (int32 i = 0; i < 4; i++)
	{
		if (!State.wheel_contact[i])
		{
			continue;
		}
		const float Ratio = State.wheel_slip_ratio[i];
		const float Tangent = FMath::Tan(FMath::Clamp(State.wheel_slip_angle[i], -1.4f, 1.4f));
		const float Along = FMath::Abs(Ratio) * FMath::Max(Speed, 1.2f);
		const float Across = FMath::Abs(FMath::Sin(State.wheel_slip_angle[i])) * Speed;
		const float Slide = FMath::Sqrt(Along * Along + Across * Across);
		if (State.wheel_surface[i] != GLP_SURFACE_ROAD && State.wheel_surface[i] != GLP_SURFACE_PAD)
		{
			Loose += 1.f;
			LooseSpin = FMath::Max(LooseSpin, Smooth((Slide - 1.f) / 5.f));
			continue;
		}
		Asphalt += 1.f;
		// The modulator holds a braked wheel at the tyre's peak slip; without one it runs on through it and locks. The
		// interface does not tell the pressure, so a wheel that stays about the peak in a braking car with the system tells it.
		bHeldBack |= Of.bAntiLock && Speed > 2.f && Ratio < -0.78f * PeakRatio && Ratio > -2.5f * PeakRatio && State.longitudinal_acceleration < -2.f;
		const float Load = FMath::Sqrt(FMath::Clamp(State.wheel_compression[i] / Travel, 0.f, 2.5f));
		const float X = FMath::Sqrt(FMath::Square(Ratio / PeakRatio) + FMath::Square(Tangent / PeakTangent));
		const float Rolling = Smooth((Speed - 1.5f) / 7.f);
		const float Sliding = Smooth((X - 1.25f) / 1.5f);
		const float Sideways = Across * Across / FMath::Max(Slide * Slide, 1e-6f);
		const float Moving = Smooth((Slide - 0.5f) / 4.f);
		const float S = Smooth((X - 0.6f) / 0.45f) * (1.f - 0.85f * Sliding) * Rolling * Load;
		const float H = Sliding * Sideways * Moving * Load;
		const float C = Sliding * (1.f - Sideways) * Moving * Load;
		SquealSum += S * S;
		HowlSum += H * H;
		ScrubSum += C * C;
		SquealSlip += S * S * X;
		HowlSlide += H * H * Across;
		ScrubSlide += C * C * Slide;
	}
	// Each wheel a source of its own (a sum of powers), an axle at its limit counting one; water takes the squeal off.
	const float SquealTo = FMath::Min(FMath::Sqrt(SquealSum * 0.5f), 1.2f) * (1.f - 0.8f * Wetness);
	const float HowlTo = FMath::Min(FMath::Sqrt(HowlSum * 0.5f), 1.2f) * (1.f - 0.75f * Wetness);
	const float ScrubTo = FMath::Min(FMath::Sqrt(ScrubSum * 0.5f), 1.2f) * (1.f - 0.5f * Wetness);

	Follow(AbsNow, bHeldBack ? 1.f : 0.f, DeltaSeconds, 30.f, 4.f);
	AbsPhase = AbsNow > 0.01f ? FMath::Frac(AbsPhase + 7.f * DeltaSeconds) : 0.f;
	const float Cycle = 0.5f + 0.5f * FMath::Cos(UE_TWO_PI * AbsPhase);
	const float Chatter = 1.f - AbsNow * 0.6f * (1.f - Cycle);

	const float Pace = FMath::Min(Speed / ReferenceSpeed, 2.f);
	Follow(Following[Squeal], SquealTo, DeltaSeconds, 25.f, 8.f);
	Follow(Following[Howl], HowlTo, DeltaSeconds, 20.f, 6.f);
	Follow(Following[Scrub], ScrubTo, DeltaSeconds, 45.f, 18.f);
	Follow(Following[Gravel], Loose / 4.f * (Smooth(Speed / 6.f) * (0.5f + 0.5f * Clamp01(Speed / 30.f)) + 0.6f * LooseSpin), DeltaSeconds, 6.f, 4.f);
	Follow(Following[Roll], RollGain * FMath::Pow(Pace, 1.5f) * Asphalt / 4.f, DeltaSeconds, 4.f, 4.f);
	// Standing water is thrown aside in a burst: it comes at once and goes slower (0.93).
	float Deep = 0.f;
	for (int32 i = 0; i < 4; i++)
	{
		Deep += 0.25f * FMath::Clamp((State.wheel_water[i] - 0.5f) / 3.f, 0.f, 1.f);
	}
	Follow(Following[Spray], SprayGain * Wetness * FMath::Min(FMath::Pow(Pace, 1.5f), 2.f) * Asphalt / 4.f * Smooth((Speed - 1.f) / 4.f) * (1.f + 1.6f * Deep), DeltaSeconds, 4.f + 20.f * Deep, 4.f);

	// A loop dying away keeps the pitch it had: only a frame that has the sound moves it.
	if (SquealSum > 1e-6f)
	{
		LoopPitch[Squeal] = 0.9f + 0.22f * Clamp01((SquealSlip / SquealSum - 0.8f) / 1.5f);
	}
	if (HowlSum > 1e-6f)
	{
		LoopPitch[Howl] = 0.85f + 0.3f * Clamp01(HowlSlide / HowlSum / 15.f);
	}
	if (ScrubSum > 1e-6f)
	{
		LoopPitch[Scrub] = (0.7f + 0.5f * Clamp01(ScrubSlide / ScrubSum / 30.f)) * (1.f - 0.12f * Wetness);
	}
	LoopPitch[Roll] = 0.75f + 0.5f * Clamp01(Speed / 50.f);
	LoopPitch[Gravel] = 0.7f + 0.6f * Clamp01(Speed / 30.f);
	LoopPitch[Spray] = 0.8f + 0.25f * Clamp01(Speed / 40.f);   // recorded at 25 m/s from the roadside; under the car it is duller

	// The gearbox's output shaft turns with the driven wheels, spinning ones too, times the final drive.
	const int32 First = Of.bFront ? 0 : 2;
	float Turned = 0.f;
	for (int32 i = 0; i < 4; i++)
	{
		if (i == First || i == First + 1)
		{
			Turned += 0.5f * FMath::Abs(FMath::FindDeltaAngleRadians(LastSpin[i], State.wheel_spin[i]));
		}
		LastSpin[i] = State.wheel_spin[i];
	}
	// A wheel turns up to half round between two frames before the angle cannot tell; past that (and on the first frame) the road speed does.
	const float Rolled = Speed / (UE_TWO_PI * FMath::Max(Spec.wheel_radius, 0.2f));
	const float Measured = DeltaSeconds > 0.f && bSpinKnown ? Turned / UE_TWO_PI / DeltaSeconds : Rolled;
	bSpinKnown = true;
	const float WheelHz = Rolled * DeltaSeconds > 0.3f ? Rolled : FMath::Min(Measured, 0.5f / FMath::Max(DeltaSeconds, 1e-3f));
	ShaftNow += (WheelHz * Of.Final - ShaftNow) * Clamp01(DeltaSeconds * 20.f);

	const float Heard = bLive ? 1.f : 0.f;
	for (int32 i = 0; i < Loops; i++)
	{
		const float Chattering = i == Squeal || i == Scrub ? Chatter : 1.f;
		const float Share = i == Howl || i == Scrub ? 0.9f : i == Spray && bInside ? 0.8f : 1.f;
		Out.Level[i] = Following[i] * Chattering * Share * Heard;
		Out.Pitch[i] = LoopPitch[i];
	}
	// The air's speed past the car, in the prairie's wind (0.93): a gust is heard at the lights too.
	Out.Speed = FVector3f(State.velocity[0] - State.wind[0], State.velocity[1] - State.wind[1], State.velocity[2] - State.wind[2]).Size() * Heard;
	Out.Abs = AbsNow * Heard;
	Out.AbsCycle = AbsNow > 0.01f ? Cycle : 0.f;
	const int32 Gear = State.gear;
	Out.Ratio = Gear < 0 ? -Of.Ratios[0] : Gear > 0 && Gear < 8 ? Of.Ratios[Gear] : 0.f;
	Out.ShaftHz = ShaftNow * Heard;
	Out.Torque = State.engine_running ? Clamp01(FMath::Abs(State.engine_torque) / Of.Torque) : 0.f;
	Out.bInside = bInside;
}

FGlpCarNoise::FLevels FGlpCarNoise::LevelsOf(const FFrame& Frame, float Volume)
{
	FLevels L;
	const float Pace = FMath::Min(Frame.Speed, WindTopSpeed) / ReferenceSpeed;
	L.Wind = WindGain * Pace * Pace * (Frame.bInside ? 1.f : 0.7f) * Volume;
	L.Centre = 150.f + 10.f * FMath::Min(Frame.Speed, WindTopSpeed);
	L.Abs = AbsGain * Frame.Abs * (0.55f + 0.45f * Frame.AbsCycle) * (Frame.bInside ? 1.f : 0.35f) * Volume;
	// At most a fifth: a wall a hand's breadth off at 200 km/h would fill the mix by itself.
	L.Pass = FMath::Min(PassGain * Pace * Pace * FMath::Clamp(Frame.Passing, 0.f, 1.5f), 0.2f) * (Frame.bInside ? 0.7f : 1.f) * Volume;
	L.Delay = FMath::Clamp(2.f * Frame.PassGap / SpeedOfSound * MixRate, 1.f, 4000.f);
	L.Side = Frame.PassSide;
	// The gears sing at a shaft's turns a second times its teeth: a pair of 20 and 30 always in mesh, the gear's pair of
	// 50 together, the final drive's pinion of 10. First gear loudest, straight-cut reverse three times that, a direct
	// top gear next to nothing; the tones come in over 2 to 8 turns a second.
	const float Ratio = FMath::Abs(Frame.Ratio), Shaft = Frame.ShaftHz;
	const float Place = Frame.bInside ? 1.f : 0.4f;
	const float Turning = Clamp01((Shaft - 2.f) / 6.f);
	L.Final = FinalGain * Clamp01(Shaft / 50.f) * (0.3f + 0.7f * Frame.Torque) * Place * Turning * Volume;
	L.FinalHz = Shaft * 10.f;
	L.ShaftHz = Shaft;
	if (Ratio > 0.01f)
	{
		const float Pair = Ratio / 1.5f;
		L.PairHz = Shaft * 50.f * Pair / (1.f + Pair);
		L.MeshHz = Shaft * Ratio * 20.f;
		L.ShaftHz = Shaft * Ratio;
		L.Whine = WhineGain * FMath::Pow(Ratio / 3.1f, 1.5f) * (0.25f + 0.75f * Frame.Torque) * (FMath::Abs(Ratio - 1.f) < 0.03f ? 0.15f : 1.f)
			* (Frame.Ratio < 0.f ? 3.f : 1.f) * Place * Turning * Volume;
	}
	return L;
}

void FGlpCarNoise::Render(const FFrame& Frame, float Volume, float* Out, int32 Frames)
{
	if (Frames <= 0)
	{
		return;
	}
	const FLevels To = LevelsOf(Frame, Volume);
	if (!bStarted)
	{
		bStarted = true;
		Now = To;
		Now.Wind = Now.Whine = Now.Final = Now.Abs = Now.Pass = 0.f;
		PassLine.SetNumZeroed(4096);
		for (int32 e = 0; e < 2; e++)
		{
			WindBand[e].SetBandPass(Now.Centre, 0.6f);
			WindLow[e].SetLowPass(140.f, 0.7f);
		}
		AbsTone.SetLowPass(900.f, 0.7f);
		PassBand.SetBandPass(700.f, 0.5f);
	}
	// A shift changes the tones' pitches at once in reality and within this block here.
	const float Step = 1.f / Frames;
	const bool bWind = Now.Wind > 1e-5f || To.Wind > 1e-5f;
	const bool bGears = Now.Whine > 1e-6f || To.Whine > 1e-6f || Now.Final > 1e-6f || To.Final > 1e-6f;
	const bool bPass = Now.Pass > 1e-5f || To.Pass > 1e-5f;
	const bool bAbs = Now.Abs > 1e-5f || To.Abs > 1e-5f;
	constexpr float Nyquist = 0.45f * MixRate;
	for (int32 i = 0; i < Frames; i++)
	{
		const float T = (i + 1) * Step;
		float Middle = 0.f, Left = 0.f, Right = 0.f;
		if (bWind)
		{
			if ((i & 31) == 0)
			{
				const float Centre = FMath::Lerp(Now.Centre, To.Centre, T);
				WindBand[0].SetBandPass(Centre, 0.6f);
				WindBand[1].SetBandPass(Centre, 0.6f);
				if (--GustCountdown <= 0)
				{
					// The buffeting of turbulent air on the body: a new gust every third of a second to a second.
					GustTarget = 0.75f + 0.5f * Air.Uniform();
					GustCountdown = static_cast<int32>((0.3f + 0.7f * Air.Uniform()) * MixRate / 32.f);
				}
			}
			Gust += (GustTarget - Gust) * 0.0002f;
			// Two winds, one for each side of the glasshouse, sharing two thirds of their noise: the air tears at both
			// pillars at once, and a wind of one noise stands in the middle of the head.
			const float Both = Air.White(), Apart = Air.White();
			const float Level = FMath::Lerp(Now.Wind, To.Wind, T) * Gust;
			const float Scale = FMath::Sqrt(150.f / FMath::Max(To.Centre, 150.f)) * 5.5f * UE_SQRT_2;
			const float NoiseLeft = Both * 0.8f + Apart * 0.6f, NoiseRight = Both * 0.8f - Apart * 0.6f;
			// The filters' bands are as wide in Hz as the Godot version's at half this rate and get half the noise's power each, hence the root of two.
			Left += (WindBand[0].Process(NoiseLeft) * Scale + WindLow[0].Process(NoiseLeft) * 4.f * UE_SQRT_2 * (Gust - 0.6f)) * Level;
			Right += (WindBand[1].Process(NoiseRight) * Scale + WindLow[1].Process(NoiseRight) * 4.f * UE_SQRT_2 * (Gust - 0.6f)) * Level;
		}
		if (bGears)
		{
			const float Pair = FMath::Lerp(Now.PairHz, To.PairHz, T), Mesh = FMath::Lerp(Now.MeshHz, To.MeshHz, T), Drive = FMath::Lerp(Now.FinalHz, To.FinalHz, T);
			// The shaft's runout: the teeth's contact breathes once a turn, which puts a tone on either side of theirs.
			const float Runout = 1.f + 0.3f * SinTurn(Wrap(ShaftPhase, FMath::Lerp(Now.ShaftHz, To.ShaftHz, T) / MixRate));
			const float PairTone = SinTurn(Wrap(PairPhase, Pair / MixRate)), MeshTone = SinTurn(Wrap(MeshPhase, Mesh / MixRate)), DriveTone = SinTurn(Wrap(FinalPhase, Drive / MixRate));
			Middle += ((Pair < Nyquist ? PairTone : 0.f) + (Mesh < Nyquist ? 0.5f * MeshTone : 0.f)) * FMath::Lerp(Now.Whine, To.Whine, T) * Runout;
			Middle += (Drive < Nyquist ? DriveTone : 0.f) * FMath::Lerp(Now.Final, To.Final, T) * Runout;
		}
		if (bPass)
		{
			// The roar's band and the same again after the way to the object and back: the comb sweeps as the gap opens and
			// closes, which is the whoosh a row of posts makes. It comes from the side the object stands on.
			const float Roar = PassBand.Process(Echo.White()) * 2.4f * UE_SQRT_2;
			PassLine[PassWrite] = Roar;
			const float Back = PassWrite - FMath::Lerp(Now.Delay, To.Delay, T) + PassLine.Num();
			const int32 At = static_cast<int32>(Back);
			const float Late = FMath::Lerp(PassLine[At & 4095], PassLine[(At + 1) & 4095], Back - At);
			PassWrite = (PassWrite + 1) & 4095;
			const float Level = (Roar + Late) * 0.5f * FMath::Lerp(Now.Pass, To.Pass, T);
			const float Side = FMath::Lerp(Now.Side, To.Side, T) * 0.75f;
			Left += Level * FMath::Sqrt(1.f - Side);
			Right += Level * FMath::Sqrt(1.f + Side);
		}
		if (bAbs)
		{
			// The return pump's pistons, 45 sharp pulses a second softened by the pipes, felt through the pedal.
			const float S = FMath::Max(SinTurn(Wrap(PumpPhase, 45.0 / MixRate)), 0.f);
			const float Pulse = S * S * S * S * S * S * 2.2f - 0.35f;
			Middle += AbsTone.Process(Pulse + 0.15f * Air.White()) * FMath::Lerp(Now.Abs, To.Abs, T);
		}
		Out[2 * i] += Middle + Left;
		Out[2 * i + 1] += Middle + Right;
	}
	Now = To;
}
