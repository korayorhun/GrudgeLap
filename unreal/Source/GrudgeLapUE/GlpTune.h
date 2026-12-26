#pragma once

#include "CoreMinimal.h"

class SWidget;

/**
 * The player's own tune for the instant replay, dropped onto the game's window at the title (0.94; the Godot version took it so since 0.15).
 * Whatever Windows can play is taken: MP3, M4A, WMA, FLAC, WAV; UGlpAudio reads Ogg Vorbis itself. Catcher is the game thread's; the rest may run on any thread on which COM is ready.
 */
namespace GlpTune
{
	/** No replay lasts so long: what a file holds beyond it is left out. */
	constexpr float LongestSeconds = 120.f;

	/** An invisible layer over the game's picture that takes a dropped file. While it is hit-testable the mouse still reaches the game: it answers nothing else. */
	TSharedRef<SWidget> Catcher(TFunction<void(const FString& File)> Taken);

	/** The file through Windows' own decoders (Media Foundation), one or two channels interleaved. False when Windows cannot play it, or has no decoders (its N editions). */
	bool Read(const FString& File, TArray<float>& Samples, int32& Channels, float& Rate);

	/** How loud it is where it is loud: the root mean square of the stretches of 0.4 s that lie within 10 dB of the loudest one. */
	float Loudness(const TArray<float>& Samples, int32 Channels, float Rate);

	/** Cuts the silence before the first note and the file's end beyond LongestSeconds, and brings the rest to that loudness as far as its peaks allow. */
	void Fit(TArray<float>& Samples, int32 Channels, float Rate, float Loudness);

	/** 16-bit WAV. */
	bool Write(const FString& File, const TArray<float>& Samples, int32 Channels, float Rate);

	/** Checks for -GlpSelfTest: adds what failed to Failures and returns how many checks ran. Own: the game's own tune. */
	int32 SelfTest(TArray<FString>& Failures, const FString& Own);
}
