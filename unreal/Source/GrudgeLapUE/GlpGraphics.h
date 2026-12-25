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

	/** What a card gets on its first start: the preset, and the upscaler's mode as AGlpGame::UpscaleChoice counts them. */
	struct FSuit
	{
		EGlpGraphics Preset = Default;
		int32 Upscaling = 2;
		bool bRayReconstruction = true;
	};

	/**
	 * What suits a card that needs GpuMs for the title screen at HIGH with the upscaler at QUALITY; bReconstructs: with DLSS Ray Reconstruction, which is then the first
	 * to go. The look goes last: before it the share of the window that is rendered.
	 */
	FSuit Suiting(float GpuMs, bool bReconstructs);

	/** Puts the preset into force; going back to HIGH restores what the project's settings had. The game thread's. */
	void Apply(EGlpGraphics Preset);

	int32 SelfTest(TArray<FString>& Failures);
}
