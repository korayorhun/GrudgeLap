#pragma once

#include "CoreMinimal.h"

/**
 * The small pieces the sound's files share (GlpAudio, GlpCarNoise, GlpStructures, GlpWorldSound): the mix's rate, a
 * recording in memory, white noise, the usual second-order filters, and a guard against numbers too small to be heard
 * but slow to calculate with.
 */
namespace GlpSound
{
	/** The mix's rate: the engine recordings' own, so that the engine's voice is never resampled here. */
	constexpr int32 MixRate = 44100;
	constexpr float SpeedOfSound = 343.f;   // m/s

	inline float Clamp01(float Value) { return FMath::Clamp(Value, 0.f, 1.f); }

	inline float Smooth(float X)
	{
		X = Clamp01(X);
		return X * X * (3.f - 2.f * X);
	}

	inline float FromDb(float Db) { return FMath::Pow(10.f, Db / 20.f); }

	/** How far a one-pole low-pass with its corner at Hz moves towards its input in a sample. */
	inline float OnePole(float Hz) { return 1.f - FMath::Exp(-UE_TWO_PI * Hz / MixRate); }

	/** Follows a target at one rate up and another down, per second. */
	inline void Follow(float& Value, float Target, float DeltaSeconds, float Attack, float Release)
	{
		Value += (Target - Value) * Clamp01(DeltaSeconds * (Target > Value ? Attack : Release));
	}

	/**
	 * Filters that ring out fall into numbers under 1e-38, which the processor works out a hundred times slower than
	 * others; while one of these lives they count as nothing on its thread.
	 */
	struct FNoDenormals
	{
		FNoDenormals() : Before(_mm_getcsr()) { _mm_setcsr(Before | 0x8040); }
		~FNoDenormals() { _mm_setcsr(Before); }
		uint32 Before;
	};

	/** White noise, cheap and the same on every run (xorshift, as the Godot version's). */
	struct FNoise
	{
		explicit FNoise(uint32 Seed = 0x9E3779B9u) : State(Seed ? Seed : 1u) {}

		float Uniform()
		{
			State ^= State << 13;
			State ^= State >> 17;
			State ^= State << 5;
			return static_cast<float>(State >> 8) * (1.f / 16777216.f);
		}

		/** Of unit RMS (uniform between plus and minus the root of three). */
		float White() { return (Uniform() * 2.f - 1.f) * 1.7320508f; }

		uint32 State;
	};

	/** A second-order filter by the RBJ cookbook, transposed direct form II (the repository's audio/Biquad.cs). */
	struct FBiquad
	{
		void SetLowPass(float Cutoff, float Q)
		{
			const FAngle A(Cutoff, Q);
			Set((1.f - A.Cos) * 0.5f, 1.f - A.Cos, (1.f - A.Cos) * 0.5f, 1.f + A.Alpha, -2.f * A.Cos, 1.f - A.Alpha);
		}

		void SetHighPass(float Cutoff, float Q)
		{
			const FAngle A(Cutoff, Q);
			Set((1.f + A.Cos) * 0.5f, -(1.f + A.Cos), (1.f + A.Cos) * 0.5f, 1.f + A.Alpha, -2.f * A.Cos, 1.f - A.Alpha);
		}

		/** 0 dB at the centre (the cookbook's constant peak gain form). */
		void SetBandPass(float Centre, float Q)
		{
			const FAngle A(Centre, Q);
			Set(A.Alpha, 0.f, -A.Alpha, 1.f + A.Alpha, -2.f * A.Cos, 1.f - A.Alpha);
		}

		float Process(float X)
		{
			const float Y = B0 * X + Z1;
			Z1 = B1 * X - A1 * Y + Z2;
			Z2 = B2 * X - A2 * Y;
			return Y;
		}

		float B0 = 1.f, B1 = 0.f, B2 = 0.f, A1 = 0.f, A2 = 0.f, Z1 = 0.f, Z2 = 0.f;

	private:
		struct FAngle
		{
			FAngle(float Hz, float Q)
			{
				const float W = UE_TWO_PI * FMath::Min(Hz, MixRate * 0.45f) / MixRate;
				Alpha = FMath::Sin(W) / (2.f * Q);
				Cos = FMath::Cos(W);
			}
			float Alpha, Cos;
		};

		void Set(float InB0, float InB1, float InB2, float A0, float InA1, float InA2)
		{
			B0 = InB0 / A0;
			B1 = InB1 / A0;
			B2 = InB2 / A0;
			A1 = InA1 / A0;
			A2 = InA2 / A0;
		}
	};

	/** A recording in memory as its file has it, 16 bits a sample: a minute of the prairie in stereo is 10 MB so, twice that as floats. */
	struct FTake
	{
		TArray<int16> Samples;   // the channels interleaved
		int32 Channels = 1;
		float Rate = 22050.f;

		int32 Frames() const { return Samples.Num() / Channels; }
		float Seconds() const { return Frames() / Rate; }
		bool Any() const { return Frames() > 1; }
	};

	/** The mix's layers, for the automated checks that hear one at a time. */
	enum ELayer : uint32
	{
		Engine = 1, Tyres = 2, Noise = 4, Beds = 8, Traffic = 16, Train = 32, Cows = 64, Storm = 128, Echo = 256, Rest = 512, Wreck = 1024
	};

	/** Whether a layer is wanted: all are, unless -GlpAudioOnly=engine,tyres,noise,beds,traffic,train,cows,storm,echo,rest,wreck names some. */
	bool Wanted(ELayer Layer);

	/** The folder of a car's engine recordings, by its body style (glp_car_spec.style). */
	const TCHAR* EngineFolder(int32 Style);

	/** Reads a RIFF file of 16-bit PCM, mono or stereo; false, with a line in the log, when there is none. */
	bool LoadTake(const FString& File, FTake& Take);
}
