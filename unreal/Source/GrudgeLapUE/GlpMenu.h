#pragma once

#include "CoreMinimal.h"
#include "GlpFrameGen.h"
#include "GlpGraphics.h"
#include "GlpInput.h"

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
	Pace,      // TIME PASSES (0.101)
	Traffic,   // how busy the road is (0.102)
	Units,
	FullScreen,
	FrameRate,
	Hands,
	Update,
	Quit,
	// The two pages (0.99) and what stands on the second.
	Controls,
	Picture,
	Back,
	Controller,
	Gain,
	DeadZone,
	Centre,
	ShiftUp,
	ShiftDown,
	Neutral,
	Reverse,
	Defaults,
	// A real set's lines (0.100).
	Assign,
	Turn,
	Ratio,
	Readings,
};

/**
 * The menu's pages (0.99). Until 0.98 it was one page of nineteen lines, which filled the screen in type that nobody reads from a sofa: what belongs to the picture and to the controls has moved to
 * pages of its own, and the type is half as large again. Lost is the menu as it opens by itself when the pad is pulled out under way. Assign asks what a real set's controls are (0.100), and Readings
 * shows what its devices report, number by number.
 */
enum class EGlpMenuPage : uint8 { Main, Picture, Controls, Lost, Assign, Readings };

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
		FKey Button;   // drawn after the text: the pad's button that has this line's work
	};

	bool bOpen = false;
	EGlpMenuPage Page = EGlpMenuPage::Main;
	/** The work that waits for a button to be pressed (the CONTROLS page), Count while none does. */
	EGlpShift Learning = EGlpShift::Count;
	int32 Cursor = 0;
	TArray<FLine> Lines;
	/** One line under the choices: what the updater says, or what a choice waits for. */
	FString Note;
	/** The note reports a failure: drawn in amber, not in the calm blue. */
	bool bNoteWarns = false;
	/** On the title screen (0.93) the panel stands where the title's type does and leaves the car in sight, so that a paint or a camera can be seen as it is chosen. */
	bool bAside = false;

	static constexpr float Width = 800.f;
	static constexpr float Margin = 30.f;       // from the panel's edge to a line's box
	static constexpr float LineTop = 92.f;      // from the panel's top to the first line's box
	static constexpr float LinePitch = 53.f;    // thirteen lines on a canvas 900 high, or ten and the axes
	static constexpr float LineHeight = 48.f;
	static constexpr float FontSize = 31.f;     // read from five to six metres off (0.99)
	static constexpr float Foot = 112.f;        // under the last line: the note and the keys
	static constexpr float Axes = 112.f;        // the CONTROLS page's live readings, over the foot
	static constexpr float Asking = 306.f;      // the ASSIGN page's question and what has been found, over the devices
	static constexpr float Device = 104.f;      // one device's readings
	static constexpr int32 MostDevices = 4;

	/** The live readings of the wheel and the pedals stand under the lines. */
	bool ShowsAxes() const { return Page == EGlpMenuPage::Controls; }
	/** The devices of a real set are listed with their readings. */
	bool ShowsDevices() const { return Page == EGlpMenuPage::Assign || Page == EGlpMenuPage::Readings; }
	int32 DeviceCount = 0;
	/** How many of them have room: one less under a question. */
	int32 DevicesShown() const { return ShowsDevices() ? FMath::Min(DeviceCount, Page == EGlpMenuPage::Assign ? MostDevices - 1 : MostDevices) : 0; }
	float Height() const
	{
		return LineTop + Lines.Num() * LinePitch + (ShowsAxes() ? Axes : 0.f) + (Page == EGlpMenuPage::Assign ? Asking : 0.f) + DevicesShown() * Device + Foot;
	}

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
