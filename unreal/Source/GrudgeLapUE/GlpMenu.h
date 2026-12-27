#pragma once

#include "CoreMinimal.h"
#include "GlpFrameGen.h"
#include "GlpGraphics.h"

/** What a line of the Esc menu is for. */
enum class EGlpMenuLine : uint8
{
	Continue,
	NewGame,
	Car,
	Paint,
	Camera,
	Lens,
	Graphics,
	Resolution,
	Upscaling,
	RayReconstruction,
	FrameGeneration,
	Weather,
	Light,
	Units,
	FullScreen,
	FrameRate,
	Hands,
	Update,
	Quit,
};

/**
 * The Esc menu (0.78), the Godot version's PauseMenu with the Unreal version's own lines: the upscaler's mode (DLSS on
 * an RTX card) and the update button the owner asked for on 14 November 2026. The game fills it, reads the keys and
 * the mouse and acts; the HUD draws it. Both take the layout from here, on the HUD's 1600 x 900 canvas: a panel in the
 * middle of the screen, a title, one line per choice, a note under the lines and the keys along the foot.
 */
struct FGlpMenu
{
	struct FLine
	{
		EGlpMenuLine Kind = EGlpMenuLine::Continue;
		FString Text;
	};

	bool bOpen = false;
	int32 Cursor = 0;
	TArray<FLine> Lines;
	/** One line under the choices: what the updater says, or what a choice waits for. */
	FString Note;
	/** The note reports a failure: drawn in amber, not in the calm blue. */
	bool bNoteWarns = false;
	/** On the title screen (0.93) the panel stands where the title's type does and leaves the car in sight, so that a paint or a camera can be seen as it is chosen. */
	bool bAside = false;

	static constexpr float Width = 680.f;
	static constexpr float Margin = 40.f;       // from the panel's edge to a line's box
	static constexpr float LineTop = 90.f;      // from the panel's top to the first line's box
	static constexpr float LinePitch = 36.f;    // nineteen lines on a canvas 900 high
	static constexpr float LineHeight = 33.f;
	static constexpr float Foot = 104.f;        // under the last line: the note and the keys

	float Height() const { return LineTop + Lines.Num() * LinePitch + Foot; }

	/** The panel's top left corner on a canvas of the given size. */
	FVector2f Origin(const FVector2f& Canvas) const
	{
		const bool bNarrow = Canvas.X < Canvas.Y * 1.3f;
		return FVector2f(bAside && !bNarrow ? 40.f : Canvas.X * 0.5f - Width * 0.5f, bAside && bNarrow ? 40.f : FMath::Max(4.f, Canvas.Y * 0.5f - Height() * 0.5f));
	}

	/** The line under a point of the canvas, INDEX_NONE when there is none. */
	int32 LineAt(const FVector2f& Canvas, const FVector2f& Point) const
	{
		const FVector2f Corner = Origin(Canvas);
		if (Point.X < Corner.X + Margin || Point.X > Corner.X + Width - Margin)
		{
			return INDEX_NONE;
		}
		const float Down = Point.Y - Corner.Y - LineTop;
		const int32 Line = FMath::FloorToInt32(Down / LinePitch);
		return Down >= 0.f && Lines.IsValidIndex(Line) && Down - Line * LinePitch <= LineHeight ? Line : INDEX_NONE;
	}

	int32 Find(EGlpMenuLine Kind) const
	{
		return Lines.IndexOfByPredicate([Kind](const FLine& Line) { return Line.Kind == Kind; });
	}
};

/**
 * The title screen's layout (0.93) on the HUD's canvas: the type in a column on the left with the picture running on under it, or at the top of a window that is not much wider than high, and the rest for
 * the car. The HUD draws the type by it and the game aims the camera by it.
 */
struct FGlpTitle
{
	explicit FGlpTitle(const FVector2f& InCanvas) : Canvas(InCanvas), bNarrow(InCanvas.X < InCanvas.Y * 1.3f) {}

	FVector2f Canvas;
	bool bNarrow;

	static constexpr float Width = 600.f;
	static constexpr float Height = 596.f;

	/** The type's top left corner. */
	FVector2f Corner() const { return bNarrow ? FVector2f(84.f, 72.f) : FVector2f(72.f, (Canvas.Y - Height) * 0.5f); }
	/** How far the shade under the type reaches, from the left or from the top. */
	float Shade() const { return bNarrow ? Corner().Y + Height + 200.f : Corner().X + Width + 190.f; }
	/** Where in the picture the car's middle belongs, right and up from the picture's middle as shares of its half. */
	FVector2f Middle() const
	{
		if (bNarrow)
		{
			const float Top = Corner().Y + Height;
			return FVector2f(0.f, 1.f - 2.f * (Top + (Canvas.Y - Top) * 0.58f) / Canvas.Y);
		}
		return FVector2f((Corner().X + Width) / Canvas.X, -0.16f);
	}
	/** The share of the picture's half that the car may take either side of its middle. */
	float Reach() const { return bNarrow ? 0.88f : (1.f - (Corner().X + Width) / Canvas.X) * 0.90f; }
};
