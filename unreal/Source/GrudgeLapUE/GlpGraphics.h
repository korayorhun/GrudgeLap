#pragma once

#include "CoreMinimal.h"

/** The picture's quality as one choice of the menu (0.92), the Godot version's graphics presets on the engine's own scales. */
enum class EGlpGraphics : uint8
{
	Low,
	Medium,
	High,
	Ultra,
};

/**
 * HIGH is the picture the game is made and judged at: everything as the project's settings leave it. LOW and MEDIUM take the
 * lighting, the reflections and the shadows down the engine's own steps, which keep the world as it is and make its light
 * coarser; no preset takes plants, clouds or the cars' cabins away, for the game is its picture. ULTRA is for a card with time
 * to spare. The share of the window that is rendered stays the upscaling line's.
 */
namespace GlpGraphics
{
	constexpr int32 Count = 4;
	constexpr EGlpGraphics Default = EGlpGraphics::High;

	/** The preset's name in the menu; in lower case the settings file's and -GlpGraphics='s. */
	const TCHAR* Name(EGlpGraphics Preset);

	/** The preset of that name, or Fallback. */
	EGlpGraphics Named(const FString& Text, EGlpGraphics Fallback);

	/** The menu's RESOLUTION (0.93): the picture's share of the window a side, per cent; what is missing is stretched, the HUD keeps every pixel. */
	constexpr int32 Resolutions[] = { 100, 85, 75, 67, 50 };
	int32 NextResolution(int32 Percent, int32 Step);
	/** The share with which a window of so many pixels has about as many as 2560x1440; 100 where it has no more than that. */
	int32 FewerPixels(int64 Pixels);

	/** One step of what a card can get. */
	struct FSuit
	{
		EGlpGraphics Preset;
		int32 Upscaling;            // as AGlpGame::UpscaleChoice counts them
		bool bRayReconstruction;
		bool bFewerPixels;          // a very large window's picture at FewerPixels
		float Share;                // of the time at HIGH and QUALITY without Ray Reconstruction, on the title screen of an RTX 5060 at 1080 lines (0.94); a drive's lie within 0.1 of it, ULTRA's within 0.35
	};

	/** The card and its window, as far as the choice asks. */
	struct FCard
	{
		int64 Pixels = 1920 * 1080;
		bool bDlss = true;
		bool bReconstructs = true;  // it runs DLSS Ray Reconstruction
	};

	/** The steps from the finest picture to the lightest: Ray Reconstruction goes first, then the share of the picture that is rendered, then a very large window's pixels, the look last. */
	constexpr int32 SuitSteps = 11;
	constexpr int32 SuitBase = 1;         // HIGH, QUALITY, Ray Reconstruction: the picture a card is measured with
	constexpr float SuitEnoughMs = 23.5f; // of the title screen. From the seat a drive takes about a sixth longer (0.94): thirty-six pictures a second on a clear day, so that the rain, the night and the traffic stay at about thirty
	const FSuit& Suit(int32 Step);
	/** What a step should cost this card, as a share of the time at HIGH and QUALITY without Ray Reconstruction. */
	float Cost(int32 Step, const FCard& Card);
	/** The step that should suit a card that needs GpuMs for the title screen at SuitBase. A guess: the title screen measures it and goes on down where it was too bold. */
	int32 Suiting(float GpuMs, const FCard& Card);
	/** The next lighter step for this card, INDEX_NONE at the end. */
	int32 Lighter(int32 Step, const FCard& Card);
	/** The finest step worth a try when Step took GpuMs, INDEX_NONE for none: after TooSlow, the lightest step the card has failed at. */
	int32 Finer(float GpuMs, int32 Step, int32 TooSlow, const FCard& Card);

	/** Puts the preset into force; going back to HIGH restores what the project's settings had. The game thread's. */
	void Apply(EGlpGraphics Preset);

	int32 SelfTest(TArray<FString>& Failures);
}
