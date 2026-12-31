#include "GlpHud.h"

#include "Engine/Canvas.h"
#include "EngineUtils.h"
#include "GlpCrash.h"
#include "GlpDraw.h"
#include "GlpGame.h"
#include "GlpInstruments.h"
#include "GlpSpace.h"

namespace
{
	using EAlign = FGlpPainter::EAlign;

	// The layout's reference canvas (project.godot: window/size 1600 x 900, stretch canvas_items, aspect expand).
	constexpr float LayoutWidth = 1600.f;
	constexpr float LayoutHeight = 900.f;

	/** RaceSession.FormatLapTime: m:ss.s, or dashes before the first lap. */
	FString LapTime(float Seconds)
	{
		if (!FMath::IsFinite(Seconds))
		{
			return TEXT("-:--.-");
		}
		const int32 Minutes = static_cast<int32>(Seconds / 60.f);
		return FString::Printf(TEXT("%d:%04.1f"), Minutes, Seconds - Minutes * 60.f);
	}

	/** A score with thousands separators ("N0" in the invariant culture). */
	FString Thousands(int64 Value)
	{
		FString Digits = FString::Printf(TEXT("%lld"), FMath::Abs(Value));
		for (int32 i = Digits.Len() - 3; i > 0; i -= 3)
		{
			Digits.InsertAt(i, TEXT(','));
		}
		return Value < 0 ? TEXT("-") + Digits : Digits;
	}

	/** A paint's sRGB components as the canvas takes a colour. */
	FLinearColor Swatch(const FLinearColor& Srgb)
	{
		return FGlpPainter::Srgb(Srgb.R, Srgb.G, Srgb.B);
	}

	/** A hue at its fullest, for the bar of hues and the strip under the mixed colour's swatch. */
	FLinearColor PureHue(float Hue)
	{
		return Swatch(GlpPaint::FromHsl(Hue, 1.f, 0.5f));
	}

	// ---- the pad's hints (0.99) ----------------------------------------------------------------------------------
	// Whoever holds a pad sits on a sofa: the hints then show the pad's own buttons, in type of about thirty of the layout's units (a thirtieth of the screen's height), which reads from five to
	// six metres off a television. With the hands on the keyboard the small print of before stands as it was.

	/** Type no wider than its room: a longer line is set smaller. */
	void Fitted(const FGlpPainter& P, const FString& Text, float X, float Y, EAlign Align, float Width, float Size, const FLinearColor& Colour, bool bShadow = false)
	{
		const float Wide = P.TextWidth(Text, Size);
		P.Text(Text, X, Y, Align, Width, Wide > Width ? Size * Width / Wide : Size, Colour, bShadow);
	}

	struct FHint
	{
		TArray<FKey, TInlineAllocator<4>> Keys;
		FString Text;
	};

	/** The letters on a button; nothing for one that carries a sign. */
	const TCHAR* Letters(const FKey& Key)
	{
		return Key == EKeys::Gamepad_FaceButton_Bottom ? TEXT("A") : Key == EKeys::Gamepad_FaceButton_Right ? TEXT("B") : Key == EKeys::Gamepad_FaceButton_Left ? TEXT("X") : Key == EKeys::Gamepad_FaceButton_Top ? TEXT("Y")
			: Key == EKeys::Gamepad_LeftShoulder ? TEXT("LB") : Key == EKeys::Gamepad_RightShoulder ? TEXT("RB") : Key == EKeys::Gamepad_LeftTriggerAxis ? TEXT("LT") : Key == EKeys::Gamepad_RightTriggerAxis ? TEXT("RT")
			: Key == EKeys::Gamepad_LeftThumbstick ? TEXT("LS") : Key == EKeys::Gamepad_RightThumbstick ? TEXT("RS") : TEXT("");
	}

	/** The real set whose hands-on buttons are being named (0.100), nullptr for a pad: the hints name the same work either way, a set's by the button's number or by the key that does it instead. */
	const FGlpRig* NamedBy = nullptr;

	FString Written(const FKey& Key)
	{
		if (!NamedBy)
		{
			return Letters(Key);
		}
		const struct { FKey Pad; EGlpWork Work; const TCHAR* Instead; } Same[] = { { EKeys::Gamepad_FaceButton_Bottom, EGlpWork::Take, TEXT("ENTER") }, { EKeys::Gamepad_FaceButton_Right, EGlpWork::Back, TEXT("ESC") },
			{ EKeys::Gamepad_FaceButton_Top, EGlpWork::Camera, TEXT("C") }, { EKeys::Gamepad_Special_Left, EGlpWork::Menu, TEXT("ESC") }, { EKeys::Gamepad_RightShoulder, EGlpWork::ShiftUp, TEXT("E") }, { EKeys::Gamepad_LeftShoulder, EGlpWork::ShiftDown, TEXT("Q") } };
		for (const auto& One : Same)
		{
			if (One.Pad == Key)
			{
				const int32 Number = NamedBy->ButtonOf(One.Work);
				return Number > 0 ? FString::FromInt(Number) : FString(One.Instead);
			}
		}
		return Letters(Key);
	}

	float KeyWidth(const FKey& Key, float Size)
	{
		const int32 Long = Written(Key).Len();
		return Size * (Long > 2 ? 0.5f + 0.52f * Long : Long == 2 ? 1.6f : Key == EKeys::Gamepad_LeftX ? 1.3f : 1.24f);
	}

	/** One button as it looks on the pad, beside type of a size whose baseline is Y. */
	void DrawKey(const FGlpPainter& P, const FKey& Key, float X, float Y, float Size, float Alpha = 1.f)
	{
		const float W = KeyWidth(Key, Size), H = Size * 1.24f, Top = Y - Size * 0.36f - H * 0.5f;
		const FVector2D Middle(X + W * 0.5f, Top + H * 0.5f);
		const FLinearColor Plate = FGlpPainter::Srgb(0.10f, 0.11f, 0.13f, 0.92f * Alpha), Rim = FGlpPainter::Srgb(0.82f, 0.85f, 0.90f, Alpha);
		auto Round = [&P, &Middle](float Wide, float High, float Corner, const FLinearColor& Colour)
		{
			TArray<FVector2D, TInlineAllocator<32>> Edge;
			for (int32 Quarter = 0; Quarter < 4; Quarter++)
			{
				const FVector2D At(Middle.X + (Quarter == 0 || Quarter == 3 ? 1.0 : -1.0) * (Wide * 0.5 - Corner), Middle.Y + (Quarter < 2 ? 1.0 : -1.0) * (High * 0.5 - Corner));
				for (int32 Step = 0; Step <= 6; Step++)
				{
					const double Angle = (Quarter + Step / 6.0) * UE_DOUBLE_HALF_PI;
					Edge.Add(At + FVector2D(FMath::Cos(Angle), FMath::Sin(Angle)) * Corner);
				}
			}
			P.Convex(Edge, Colour);
		};
		const FString Label = Written(Key);
		const bool bLetter = Label.Len() == 1 && !NamedBy;
		const bool bDisc = bLetter || Key == EKeys::Gamepad_LeftThumbstick || Key == EKeys::Gamepad_RightThumbstick || Key == EKeys::Gamepad_LeftX;
		const FLinearColor Ink = NamedBy ? FGlpPainter::Srgb(1.f, 1.f, 1.f, Alpha) : Key == EKeys::Gamepad_FaceButton_Bottom ? FGlpPainter::Srgb(0.45f, 0.92f, 0.42f, Alpha) : Key == EKeys::Gamepad_FaceButton_Right ? FGlpPainter::Srgb(1.f, 0.42f, 0.38f, Alpha)
			: Key == EKeys::Gamepad_FaceButton_Left ? FGlpPainter::Srgb(0.45f, 0.70f, 1.f, Alpha) : Key == EKeys::Gamepad_FaceButton_Top ? FGlpPainter::Srgb(1.f, 0.82f, 0.25f, Alpha) : FGlpPainter::Srgb(1.f, 1.f, 1.f, Alpha);
		const float Corner = bDisc ? FMath::Min(W, H) * 0.5f : H * 0.24f, Edge = FMath::Max(Size * 0.07f, 1.5f);
		Round(W, H, Corner, bLetter ? Ink : Rim);
		Round(W - 2.f * Edge, H - 2.f * Edge, Corner - Edge, Plate);
		if (!Label.IsEmpty())
		{
			const float Letter = Size * (Label.Len() == 1 ? 0.86f : 0.72f);
			P.Text(Label, X, Middle.Y + Letter * 0.36f, EAlign::Centre, W, Letter, Ink);
			return;
		}
		const float U = Size * 0.3f;
		if (Key == EKeys::Gamepad_LeftX)
		{
			// A wheel: the rim is the disc's, and three spokes.
			for (const float Angle : { 0.5f, 2.64f, 4.71f })
			{
				P.Line(Middle, Middle + FVector2D(FMath::Cos(UE_PI + Angle), FMath::Sin(UE_PI + Angle)) * (W * 0.5f - Edge), Ink, Edge);
			}
		}
		else if (Key == EKeys::Gamepad_Special_Right)
		{
			for (int32 i = -1; i <= 1; i++)
			{
				P.Rect(Middle.X - U, Middle.Y + i * U * 0.8f - Edge * 0.5f, 2.f * U, Edge, Ink);
			}
		}
		else if (Key == EKeys::Gamepad_Special_Left)
		{
			P.Frame(Middle.X - U * 1.05f, Middle.Y - U * 0.95f, U * 1.45f, U * 1.25f, Ink, Edge);
			P.Rect(Middle.X - U * 0.4f, Middle.Y - U * 0.3f, U * 1.45f, U * 1.25f, Plate);
			P.Frame(Middle.X - U * 0.4f, Middle.Y - U * 0.3f, U * 1.45f, U * 1.25f, Ink, Edge);
		}
		else
		{
			const FVector2D Way = Key == EKeys::Gamepad_DPad_Up ? FVector2D(0.0, -1.0) : Key == EKeys::Gamepad_DPad_Down ? FVector2D(0.0, 1.0) : Key == EKeys::Gamepad_DPad_Left ? FVector2D(-1.0, 0.0) : FVector2D(1.0, 0.0);
			const FVector2D Side(-Way.Y, Way.X);
			const FVector2D Corners[] = { Middle + Way * U, Middle - Way * U * 0.8 + Side * U, Middle - Way * U * 0.8 - Side * U };
			P.Convex(Corners, Ink);
		}
	}

	/** A line of hints, each its buttons and what they do; set smaller when it is wider than its room. */
	void DrawHints(const FGlpPainter& P, TConstArrayView<FHint> Hints, float X, float Y, EAlign Align, float Width, float Size, const FLinearColor& Colour, bool bShadow = false)
	{
		auto Measure = [&P, Hints](float At)
		{
			float Wide = 0.f;
			for (const FHint& Hint : Hints)
			{
				for (const FKey& Key : Hint.Keys)
				{
					Wide += KeyWidth(Key, At) + At * 0.14f;
				}
				Wide += At * 0.16f + P.TextWidth(Hint.Text, At) + At * 0.9f;
			}
			return Wide - At * 0.9f;
		};
		if (const float Wide = Measure(Size); Wide > Width)
		{
			Size *= Width / Wide;
		}
		float At = Align == EAlign::Centre ? X + (Width - Measure(Size)) * 0.5f : Align == EAlign::Right ? X + Width - Measure(Size) : X;
		for (const FHint& Hint : Hints)
		{
			for (const FKey& Key : Hint.Keys)
			{
				DrawKey(P, Key, At, Y, Size, Colour.A);
				At += KeyWidth(Key, Size) + Size * 0.14f;
			}
			At += Size * 0.16f;
			P.Text(Hint.Text, At, Y, EAlign::Left, -1.f, Size, Colour, bShadow);
			At += P.TextWidth(Hint.Text, Size) + Size * 0.9f;
		}
	}

	/**
	 * The colour picker (FGlpColourPicker; the Godot version's Hud.DrawPicker, measure for measure): the square of
	 * saturation and lightness in the picker's hue with a ring at the colour, the bar of hues with a mark at its hue,
	 * the three values and the finish as rows (the focused one lit, as the menu's line under its cursor), DONE and CANCEL.
	 */
	void DrawPicker(const FGlpPainter& P, const FVector2f& Size, const FGlpColourPicker& Picker, bool bPad)
	{
		using ERow = FGlpColourPicker::ERow;
		const FLinearColor White = FGlpPainter::Srgb(1.f, 1.f, 1.f);
		const FLinearColor Grey = FGlpPainter::Srgb(0.72f, 0.75f, 0.8f);
		const FLinearColor Gold = FGlpPainter::Srgb(1.f, 0.85f, 0.3f);
		const FLinearColor Lit = FGlpPainter::Srgb(1.f, 0.85f, 0.3f, 0.16f);
		const FGlpRect Panel = FGlpColourPicker::Panel(Size);
		P.Rect(Panel.X, Panel.Y, Panel.W, Panel.H, FGlpPainter::Srgb(0.03f, 0.03f, 0.04f, 0.88f));
		const FGlpPaintChoice Choice = Picker.Choice();
		P.Text(TEXT("MIX A COLOUR"), Panel.X + 20.f, Panel.Y + 36.f, EAlign::Left, -1.f, 22.f, White);
		P.Rect(Panel.Right() - 58.f, Panel.Y + 16.f, 38.f, 26.f, Swatch(Choice.Srgb()));
		P.Text(Choice.Hex(), Panel.X, Panel.Y + 36.f, EAlign::Right, Panel.W - 68.f, 16.f, Grey);

		// The square: saturation across, lightness from white at the top through the full colour to black. 24 cells a
		// side put a cell's edge on the middle row, where the full colour's ridge runs.
		const FGlpRect Square = FGlpColourPicker::Square(Size);
		const float Hue = Picker.Hue;
		P.Shade(Square.X, Square.Y, Square.W, Square.H, 24, 24, [Hue](float Across, float Down) { return Swatch(GlpPaint::FromHsl(Hue, Across, 1.f - Down)); });
		// A ring that shows on any colour: black inside white.
		const FVector2D At(Square.X + Picker.Saturation * Square.W, Square.Y + (1.f - Picker.Lightness) * Square.H);
		P.Arc(At, 8.f, 0.f, UE_TWO_PI, 24, FGlpPainter::Srgb(0.f, 0.f, 0.f, 0.8f), 3.f);
		P.Arc(At, 6.f, 0.f, UE_TWO_PI, 24, White, 2.f);
		// The bar of hues, a cell's edge on each of the six pure colours, and the mark at the picker's.
		const FGlpRect Bar = FGlpColourPicker::HueBar(Size);
		P.Shade(Bar.X, Bar.Y, Bar.W, Bar.H, 1, 36, [](float Across, float Down) { return PureHue(Down); });
		const float HueY = Bar.Y + Picker.Hue * Bar.H;
		P.Frame(Bar.X - 4.f, HueY - 3.f, Bar.W + 8.f, 6.f, FGlpPainter::Srgb(0.f, 0.f, 0.f, 0.8f), 2.f);
		P.Rect(Bar.X - 2.f, HueY - 1.5f, Bar.W + 4.f, 3.f, White);

		const TCHAR* Names[] = { TEXT("HUE"), TEXT("SATURATION"), TEXT("LIGHTNESS") };
		// The hue is a place on a circle: the foot of the bar, a hair under a full turn, reads 0 as its head does.
		const FString Values[] = { FString::Printf(TEXT("%d°"), FMath::RoundToInt(Picker.Hue * 360.f) % 360),
			FString::Printf(TEXT("%d %%"), FMath::RoundToInt(Picker.Saturation * 100.f)), FString::Printf(TEXT("%d %%"), FMath::RoundToInt(Picker.Lightness * 100.f)) };
		for (int32 i = 0; i < 3; i++)
		{
			const FGlpRect Row = FGlpColourPicker::RowRect(Size, static_cast<ERow>(i));
			const bool bFocused = Picker.Focus == static_cast<ERow>(i);
			if (bFocused)
			{
				P.Rect(Row.X, Row.Y, Row.W, Row.H, Lit);
			}
			P.Text(Names[i], Row.X + 8.f, Row.Y + 22.f, EAlign::Left, -1.f, 16.f, bFocused ? Gold : Grey);
			P.Text(Values[i], Row.X, Row.Y + 22.f, EAlign::Right, Row.W - 8.f, 16.f, bFocused ? Gold : White);
		}
		const FGlpRect FinishRow = FGlpColourPicker::RowRect(Size, ERow::Finish);
		const bool bFinishFocused = Picker.Focus == ERow::Finish;
		if (bFinishFocused)
		{
			P.Rect(FinishRow.X, FinishRow.Y, FinishRow.W, FinishRow.H, Lit);
		}
		P.Text(TEXT("FINISH"), FinishRow.X + 8.f, FinishRow.Y + 22.f, EAlign::Left, -1.f, 16.f, bFinishFocused ? Gold : Grey);
		for (int32 i = 0; i < 3; i++)
		{
			const EGlpFinish Finish = static_cast<EGlpFinish>(i);
			const FGlpRect Button = FGlpColourPicker::FinishButton(Size, Finish);
			const bool bChosen = Finish == Picker.Finish;
			P.Rect(Button.X, Button.Y, Button.W, Button.H, bChosen ? FGlpPainter::Srgb(1.f, 0.85f, 0.3f, 0.28f) : FGlpPainter::Srgb(1.f, 1.f, 1.f, 0.06f));
			P.Text(GlpPaint::FinishName(Finish), Button.X, Button.Y + 21.f, EAlign::Centre, Button.W, 13.f, bChosen ? Gold : Grey);
		}
		const FGlpRect Done = FGlpColourPicker::DoneButton(Size);
		const FGlpRect Cancel = FGlpColourPicker::CancelButton(Size);
		P.Rect(Done.X, Done.Y, Done.W, Done.H, Lit);
		if (bPad)
		{
			DrawHints(P, { { { EKeys::Gamepad_FaceButton_Bottom }, TEXT("DONE") } }, Done.X, Done.Y + 26.f, EAlign::Centre, Done.W, 24.f, Gold);
		}
		else
		{
			P.Text(TEXT("DONE  (ENTER)"), Done.X, Done.Y + 24.f, EAlign::Centre, Done.W, 15.f, Gold);
		}
		P.Rect(Cancel.X, Cancel.Y, Cancel.W, Cancel.H, FGlpPainter::Srgb(1.f, 1.f, 1.f, 0.06f));
		if (bPad)
		{
			DrawHints(P, { { { EKeys::Gamepad_FaceButton_Right }, TEXT("CANCEL") } }, Cancel.X, Cancel.Y + 26.f, EAlign::Centre, Cancel.W, 24.f, Grey);
			DrawHints(P, { { { EKeys::Gamepad_DPad_Up, EKeys::Gamepad_DPad_Down }, TEXT("row") }, { { EKeys::Gamepad_DPad_Left, EKeys::Gamepad_DPad_Right }, TEXT("change") } }, Panel.X, Panel.Bottom() - 8.f, EAlign::Centre, Panel.W - 20.f, 22.f, Grey);
		}
		else
		{
			P.Text(TEXT("CANCEL  (ESC)"), Cancel.X, Cancel.Y + 24.f, EAlign::Centre, Cancel.W, 15.f, Grey);
			P.Text(TEXT("up / down: row     left / right: change"), Panel.X, Panel.Bottom() - 14.f, EAlign::Centre, Panel.W, 13.f, Grey);
		}
	}

	/**
	 * The showroom (FGlpShowroom; the Godot version's Hud.DrawShowroom, measure for measure): the car's name in the bar
	 * over the stage, the chevrons at the sides, and on a panel at the foot the facts the core gives about the car, the
	 * paints as swatches (the chosen one framed, the ORIGINAL one in the car's own colour, the last one the car's mixed
	 * colour over a strip of hues), the paint's name and the keys; the colour picker over the stage while it is open.
	 * The rectangles are the showroom's and the picker's own, so the mouse hits what is drawn.
	 */
	void DrawShowroom(const FGlpPainter& P, const AGlpGame& G)
	{
		const FGlpShowroom& Room = G.Showroom();
		const FVector2f Size(P.Size());
		const FLinearColor White = FGlpPainter::Srgb(1.f, 1.f, 1.f);
		const FLinearColor Grey = FGlpPainter::Srgb(0.72f, 0.75f, 0.8f);
		const FLinearColor Gold = FGlpPainter::Srgb(1.f, 0.85f, 0.3f);
		auto Centred = [&](const FString& Text, float Y, float FontSize, const FLinearColor& Colour) { P.Text(Text, 0.f, Y, EAlign::Centre, Size.X, FontSize, Colour); };
		P.Rect(0.f, 0.f, Size.X, 64.f, FGlpPainter::Srgb(0.05f, 0.05f, 0.06f, 0.5f));
		P.Text(TEXT("SHOWROOM"), 20.f, 44.f, EAlign::Left, -1.f, 30.f, White);
		P.Text(G.ShownPlace(), Size.X - 320.f, 44.f, EAlign::Right, 300.f, 22.f, Grey);
		// The name in the bar: over the stage it lay on the roofs of the tall cars and of a car brought closer.
		Centred(G.ShownName(), 45.f, 34.f, White);
		const FGlpRect Left = FGlpShowroom::LeftArrow(Size);
		const FGlpRect Right = FGlpShowroom::RightArrow(Size);
		P.Text(TEXT("<"), Left.X, Left.Y + 112.f, EAlign::Centre, Left.W, 96.f, Gold);
		P.Text(TEXT(">"), Right.X, Right.Y + 112.f, EAlign::Centre, Right.W, 96.f, Gold);

		const FGlpRect Panel = FGlpShowroom::Panel(Size);
		P.Rect(Panel.X, Panel.Y, Panel.W, Panel.H, FGlpPainter::Srgb(0.03f, 0.03f, 0.04f, 0.80f));
		const float Y = Panel.Y;
		Centred(G.ShownFacts(0), Y + 38.f, 19.f, Grey);
		Centred(G.ShownFacts(1), Y + 70.f, 20.f, White);
		const FGlpRect First = FGlpShowroom::Swatch(Size, 0);
		P.Text(TEXT("PAINT"), First.X - 112.f, First.Y + 25.f, EAlign::Right, 96.f, 20.f, Grey);
		const int32 Chosen = Room.PaintSlot();
		for (int32 i = 0; i < FGlpShowroom::SlotCount(); i++)
		{
			const FGlpRect Box = FGlpShowroom::Swatch(Size, i);
			FLinearColor Colour = Room.OwnSrgb;
			if (i == FGlpShowroom::CustomSlot())
			{
				Colour = Room.MixedChoice().Srgb();
			}
			else if (const TOptional<FGlpPaint> Preset = GlpPaint::Preset(i); Preset.IsSet())
			{
				Colour = Preset->Srgb;
			}
			P.Rect(Box.X, Box.Y, Box.W, Box.H, Swatch(Colour));
			// A faint edge on every swatch: the black one was lost on the dark panel.
			P.Frame(Box.X, Box.Y, Box.W, Box.H, FGlpPainter::Srgb(1.f, 1.f, 1.f, 0.3f), 1.f);
			if (i == FGlpShowroom::CustomSlot())
			{
				// The mixed colour's swatch stands on a strip of every hue: the one that opens the picker.
				P.Shade(Box.X, Box.Bottom() - 6.f, Box.W, 6.f, 12, 1, [](float Across, float Down) { return PureHue(Across); });
			}
			if (i == Chosen)
			{
				P.Frame(Box.X - 4.f, Box.Y - 4.f, Box.W + 8.f, Box.H + 8.f, Gold, 3.f);
			}
		}
		const FGlpPaintChoice Choice = Room.Choice();
		Centred(Choice.IsCustom() ? FString::Printf(TEXT("%s   %s"), *Choice.Name(), *Choice.Hex()) : Choice.Name(), Y + 160.f, 18.f, Gold);
		// While the picker is open the buttons wait for its DONE or CANCEL (the game ignores a click on them): dimmed.
		const float Waiting = Room.Picker.IsSet() ? 0.35f : 1.f;
		const FGlpRect Take = FGlpShowroom::TakeButton(Size);
		const FGlpRect Back = FGlpShowroom::BackButton(Size);
		if (G.Controls().OnPad())
		{
			DrawHints(P, { { { EKeys::Gamepad_FaceButton_Bottom }, TEXT("TAKE IT") } }, Take.X, Take.Y + 32.f, EAlign::Centre, Take.W, 31.f, FGlpPainter::Srgb(1.f, 0.85f, 0.3f, Waiting));
			DrawHints(P, { { { EKeys::Gamepad_FaceButton_Right }, TEXT("BACK") } }, Back.X, Back.Y + 32.f, EAlign::Centre, Back.W, 31.f, FGlpPainter::Srgb(0.85f, 0.88f, 0.92f, Waiting));
			DrawHints(P, { { { EKeys::Gamepad_DPad_Left, EKeys::Gamepad_DPad_Right }, TEXT("car") }, { { EKeys::Gamepad_DPad_Up, EKeys::Gamepad_DPad_Down }, TEXT("paint") }, { { EKeys::Gamepad_FaceButton_Top }, TEXT("mix a colour") } },
				0.f, Y + 210.f, EAlign::Centre, Size.X, 31.f, FGlpPainter::Srgb(0.92f, 0.94f, 0.96f, Waiting));
			if (Room.Picker.IsSet())
			{
				DrawPicker(P, Size, Room.Picker.GetValue(), true);
			}
			return;
		}
		P.Rect(Take.X, Take.Y, Take.W, Take.H, FGlpPainter::Srgb(1.f, 0.85f, 0.3f, 0.16f * Waiting));
		P.Text(TEXT("TAKE IT   (ENTER)"), Take.X, Take.Y + 29.f, EAlign::Centre, Take.W, 20.f, FGlpPainter::Srgb(1.f, 0.85f, 0.3f, Waiting));
		P.Rect(Back.X, Back.Y, Back.W, Back.H, FGlpPainter::Srgb(1.f, 1.f, 1.f, 0.06f * Waiting));
		P.Text(TEXT("BACK   (ESC)"), Back.X, Back.Y + 29.f, EAlign::Centre, Back.W, 20.f, FGlpPainter::Srgb(0.72f, 0.75f, 0.8f, Waiting));
		// Space as on the screen under the showroom: it starts the game on the title screen and goes back on the menu.
		Centred(FString::Printf(TEXT("left / right or A / D: car     up / down or W / S: paint     C or Y: mix a colour     drag the car to turn it, the wheel brings it closer     %s"),
			Room.bFromMenu ? TEXT("ENTER or A: take it     ESC, SPACE or B: back") : TEXT("ENTER, SPACE or A: take it     ESC or B: back")), Y + 190.f, 15.f, Grey);
		// The figures are the simulation's, read from the car's specification (CarFacts), and say so: a mass there carries
		// a driver and fuel, and the power and torque are its curve's peaks, which can sit off the brochure's.
		Centred(FString::Printf(TEXT("%s     ·     the figures are the simulation's, the mass with a driver and fuel"),
			Room.bFromMenu ? TEXT("another car starts a new game; the car and every car's paint are kept for next time") : TEXT("the car and every car's paint are kept for next time")),
			Y + 216.f, 14.f, FGlpPainter::Srgb(0.55f, 0.58f, 0.62f));
		if (Room.Picker.IsSet())
		{
			DrawPicker(P, Size, Room.Picker.GetValue(), false);
		}
	}
}

void FGlpFrameRate::Frame(double Now, int32 Pictures)
{
	if (Since < 0.0 || Now < Since)
	{
		// The first frame, or a clock that stepped back: the count starts here.
		Since = Now;
		Frames = OnScreen = 0;
		return;
	}
	Frames++;
	OnScreen += Pictures;
	if (const double Span = Now - Since; Span >= Window)
	{
		// By the time that really passed: a window closes on the first frame past its half second, not on the tick.
		Rate = FMath::RoundToInt32(OnScreen / Span);
		DrawnRate = FMath::RoundToInt32(Frames / Span);
		Since = Now;
		Frames = OnScreen = 0;
	}
}

const TCHAR* GlpHudLines::WeatherLabel(int32 Weather)
{
	return Weather == GLP_WEATHER_OVERCAST ? TEXT("OVERCAST") : Weather == GLP_WEATHER_WET ? TEXT("WET ROAD") : Weather == GLP_WEATHER_RAIN ? TEXT("RAIN") : TEXT("");
}

FString GlpHudLines::DayLine(const FString& Clock, int32 Weather)
{
	const TCHAR* const Label = WeatherLabel(Weather);
	return Clock.IsEmpty() ? FString(Label) : FString::Printf(TEXT("LOCAL TIME %s%s%s"), *Clock, *Label ? TEXT("   ") : TEXT(""), Label);
}

float GlpHudLines::First(bool bFilm)
{
	return bFilm ? 66.f : 98.f;   // under the clock and, outside the film view, the score
}

int32 GlpHudLines::SelfTest(TArray<FString>& Failures)
{
	int32 Checks = 0;
	auto Check = [&Failures, &Checks](bool bHeld, const TCHAR* What)
	{
		Checks++;
		if (!bHeld)
		{
			Failures.Add(FString::Printf(TEXT("hud: %s"), What));
		}
	};

	// The line of the time and the weather (0.101).
	Check(DayLine(FString(), GLP_WEATHER_DRY).IsEmpty() && DayLine(FString(), GLP_WEATHER_RAIN) == TEXT("RAIN"), TEXT("an hour that stands still says nothing of the time"));
	Check(DayLine(TEXT("14:25"), GLP_WEATHER_DRY) == TEXT("LOCAL TIME 14:25") && DayLine(TEXT("14:25"), GLP_WEATHER_WET) == TEXT("LOCAL TIME 14:25   WET ROAD"), TEXT("the local time stands before the weather"));

	// The frame rate: nothing before a window has passed, then the frames of each half second.
	FGlpFrameRate Rate;
	Rate.Frame(100.0);
	Check(Rate.Shown() == 0, TEXT("no frame rate before the first half second"));
	for (int32 i = 1; i <= 120; i++)
	{
		Rate.Frame(100.0 + i / 60.0);
	}
	Check(Rate.Shown() == 60, TEXT("sixty frames a second read 60"));
	for (int32 i = 1; i <= 90; i++)
	{
		Rate.Frame(102.0 + i / 30.0);
	}
	Check(Rate.Shown() == 30, TEXT("thirty frames a second read 30"));
	// One frame of two seconds among sixty a second: the window it closes reads what it cost, the next one 60 again.
	FGlpFrameRate Hitch;
	for (int32 i = 0; i <= 15; i++)
	{
		Hitch.Frame(i / 60.0);
	}
	Hitch.Frame(15.0 / 60.0 + 2.0);
	Check(Hitch.Shown() == 7, TEXT("a frame of two seconds shows in its window"));
	for (int32 i = 1; i <= 40; i++)
	{
		Hitch.Frame(15.0 / 60.0 + 2.0 + i / 60.0);
	}
	Check(Hitch.Shown() == 60, TEXT("the window after a slow frame is right again"));
	// A clock that steps back (a suspended machine's, a test's) starts the count anew and leaves no absurd figure.
	Hitch.Frame(1.0);
	for (int32 i = 1; i <= 60; i++)
	{
		Hitch.Frame(1.0 + i / 120.0);
	}
	Check(Hitch.Shown() == 120, TEXT("a clock that stepped back starts the count anew"));
	// Hours into a session the clock's steps are still whole: 144 frames a second after a week of seconds.
	FGlpFrameRate Late;
	for (int32 i = 0; i <= 144; i++)
	{
		Late.Frame(604800.0 + i / 144.0);
	}
	Check(Late.Shown() == 144, TEXT("the count is right a week into the clock"));
	// Generated pictures (0.92): the rate is the screen's, and the game's own beside it.
	FGlpFrameRate Filled;
	for (int32 i = 0; i <= 40; i++)
	{
		Filled.Frame(50.0 + i / 40.0, 3);
	}
	Check(Filled.Shown() == 120 && Filled.Drawn() == 40, TEXT("three pictures for each of forty drawn read 120 and 40"));
	Check(Late.Drawn() == Late.Shown(), TEXT("without generated pictures the two rates are one"));
	// The menu at its fullest, on a card that has every line.
	FGlpMenu Full;
	Full.Lines.SetNum(12);
	Check(Full.Origin(FVector2f(LayoutWidth, LayoutHeight)).Y + Full.Height() <= LayoutHeight, TEXT("a page of the menu with twelve lines stands on the screen"));
	Full.Page = EGlpMenuPage::Controls;
	Full.Lines.SetNum(10);
	Check(Full.Origin(FVector2f(LayoutWidth, LayoutHeight)).Y + Full.Height() <= LayoutHeight, TEXT("the controls' page with its axes stands on the screen"));
	Full.Page = EGlpMenuPage::Assign;
	Full.Lines.SetNum(1);
	Full.DeviceCount = 9;
	Check(Full.DevicesShown() == 3 && Full.Origin(FVector2f(LayoutWidth, LayoutHeight)).Y + Full.Height() <= LayoutHeight, TEXT("a question to a real set stands on the screen with three devices"));
	Full.Page = EGlpMenuPage::Readings;
	Check(Full.DevicesShown() == 4 && Full.Origin(FVector2f(LayoutWidth, LayoutHeight)).Y + Full.Height() <= LayoutHeight, TEXT("and four devices' readings do"));
	for (const FVector2f& Canvas : { FVector2f(1600.f, 900.f), FVector2f(1600.f, 1000.f), FVector2f(1600.f, 1200.f), FVector2f(1600.f, 1800.f), FVector2f(2133.f, 900.f), FVector2f(3200.f, 900.f) })
	{
		// The title's type stands on the screen, and the car has room beside or under it.
		const FGlpTitle Title(Canvas);
		const FVector2f Corner = Title.Corner(), Middle = Title.Middle();
		Check(Corner.X >= 0.f && Corner.Y >= 0.f && Corner.X + FGlpTitle::Width <= Canvas.X && Corner.Y + FGlpTitle::Height <= Canvas.Y, TEXT("the title's type stands on the screen"));
		Check(Title.bNarrow ? Canvas.Y * 0.5f * (1.f - Middle.Y) > Corner.Y + FGlpTitle::Height : Canvas.X * 0.5f * (1.f + Middle.X - Title.Reach()) >= Corner.X + FGlpTitle::Width - 1.f, TEXT("the title's car stands clear of the type"));
		Check(Middle.X + Title.Reach() <= 1.f && Title.Reach() > 0.4f, TEXT("the title's car is in the picture"));
	}

	// The weather's line: the core's names, nothing on a clear day or for a number it does not know.
	Check(FCString::Strcmp(WeatherLabel(GLP_WEATHER_OVERCAST), TEXT("OVERCAST")) == 0 && FCString::Strcmp(WeatherLabel(GLP_WEATHER_WET), TEXT("WET ROAD")) == 0
		&& FCString::Strcmp(WeatherLabel(GLP_WEATHER_RAIN), TEXT("RAIN")) == 0, TEXT("the weather's names"));
	Check(!*WeatherLabel(GLP_WEATHER_DRY) && !*WeatherLabel(7) && !*WeatherLabel(-1), TEXT("no weather line on a clear day"));

	// The lines under the clock: clear of the readouts' band in the other views, both inside the film view's bar.
	Check(First(false) - 16.f >= 64.f, TEXT("the lines under the clock stand below the readouts' band"));
	Check(First(true) - 16.f >= 50.f && First(true) + Pitch + 5.f <= FilmBar, TEXT("two lines fit in the film view's bar under the clock"));
	return Checks;
}

AGlpGameMode::AGlpGameMode()
{
	HUDClass = AGlpHud::StaticClass();
	DefaultPawnClass = nullptr;
}

AGlpGame* AGlpHud::Game()
{
	if (!GameActor.IsValid())
	{
		for (TActorIterator<AGlpGame> It(GetWorld()); It; ++It)
		{
			GameActor = *It;
			break;
		}
	}
	return GameActor.Get();
}

namespace
{
	/** The Esc menu. */
	/** The question that stands, what may be done instead of answering it, and the last answers (0.100). */
	void DrawAssignment(const FGlpPainter& P, const FGlpAssignment& Walk, float X, float Y, float W)
	{
		if (!Walk.IsOn())
		{
			return;
		}
		const FLinearColor Gold = FGlpPainter::Srgb(1.f, 0.85f, 0.3f), Grey = FGlpPainter::Srgb(0.85f, 0.88f, 0.92f), Green = FGlpPainter::Srgb(0.55f, 0.9f, 0.55f);
		P.Text(Walk.IsDone() ? FString(TEXT("DONE")) : FString::Printf(TEXT("%d of %d"), Walk.Number(), FGlpAssignment::Count()), X, Y + 30.f, EAlign::Left, -1.f, 24.f, Grey);
		// The longer questions take two lines rather than small type: they are read with a foot on the pedal.
		FString First = Walk.Question(), Second;
		if (P.TextWidth(First, 36.f) > W)
		{
			int32 Cut = First.Len() / 2;
			while (Cut < First.Len() && First[Cut] != TEXT(' '))
			{
				Cut++;
			}
			Second = First.Mid(Cut + 1);
			First.LeftInline(Cut);
		}
		Fitted(P, First, X, Y + 78.f, EAlign::Left, W, 36.f, Gold);
		Fitted(P, Second, X, Y + 118.f, EAlign::Left, W, 36.f, Gold);
		Fitted(P, Walk.Hint(), X, Y + 156.f, EAlign::Left, W, 25.f, Grey);
		constexpr int32 Room = 4;
		TArray<FString> Said = Walk.Found().FilterByPredicate([](const FString& Text) { return !Text.IsEmpty(); });
		for (int32 i = FMath::Max(Said.Num() - Room, 0), Row = 0; i < Said.Num(); i++, Row++)
		{
			Fitted(P, Said[i], X, Y + 198.f + Row * 29.f, EAlign::Left, W, 23.f, Green);
		}
	}

	/** One device as it reports itself: each axis's own number and bar, the buttons that are down by their numbers, the cross. */
	void DrawDevice(const FGlpPainter& P, const FGlpDevice& Device, float X, float Y, float W)
	{
		const FLinearColor White = FGlpPainter::Srgb(1.f, 1.f, 1.f), Grey = FGlpPainter::Srgb(0.85f, 0.88f, 0.92f), Amber = FGlpPainter::Srgb(1.f, 0.7f, 0.35f);
		P.Rect(X, Y + 2.f, W, 1.f, FGlpPainter::Srgb(1.f, 1.f, 1.f, 0.18f));
		FString Down;
		for (int32 b = 0; b < FGlpDevice::MostButtons; b++)
		{
			Down += Device.Button(b) ? FString::Printf(TEXT(" %d"), b + 1) : FString();
		}
		Down += Device.Hat >= 0 ? FString::Printf(TEXT("  cross %d"), Device.Hat) : FString();
		Fitted(P, Device.bThere ? Device.Name : Device.Name + TEXT(" (NOT PLUGGED IN)"), X, Y + 28.f, EAlign::Left, W * 0.6f, 22.f, Device.bThere ? White : Amber);
		Fitted(P, Down.IsEmpty() ? FString::Printf(TEXT("%d buttons"), Device.ButtonCount) : TEXT("pressed:") + Down, X + W * 0.62f, Y + 28.f, EAlign::Right, W * 0.38f, 22.f, Down.IsEmpty() ? Grey : FGlpPainter::Srgb(1.f, 0.85f, 0.3f));
		const float Cell = W / FGlpDevice::MostAxes;
		for (int32 a = 0; a < FGlpDevice::MostAxes; a++)
		{
			if (!Device.bHasAxis[a])
			{
				continue;
			}
			const float Left = X + a * Cell, Long = Cell - 12.f, Middle = Left + Long * 0.5f, Value = Device.Axes[a];
			P.Rect(Left, Y + 42.f, Long, 14.f, FGlpPainter::Srgb(1.f, 1.f, 1.f, 0.10f));
			P.Rect(FMath::Min(Middle, Middle + Value * Long * 0.5f), Y + 42.f, FMath::Abs(Value) * Long * 0.5f, 14.f, FGlpPainter::Srgb(0.6f, 0.9f, 1.f));
			P.Rect(Middle - 1.f, Y + 39.f, 2.f, 20.f, Grey);
			P.Text(FString::Printf(TEXT("%d: %+d"), a + 1, FMath::RoundToInt(Value * 100.f)), Left, Y + 82.f, EAlign::Centre, Long, 20.f, White);
		}
	}

	void DrawMenu(const FGlpPainter& P, AGlpGame& G)
	{
		using EAlign = FGlpPainter::EAlign;
		const FGlpMenu& Menu = G.Menu();
		const FVector2D Size = P.Size();
		const FLinearColor White = FGlpPainter::Srgb(1.f, 1.f, 1.f);
		const FLinearColor Grey = FGlpPainter::Srgb(0.72f, 0.75f, 0.8f);
		const FLinearColor Gold = FGlpPainter::Srgb(1.f, 0.85f, 0.3f);
		if (!Menu.bAside)
		{
			P.Rect(0.f, 0.f, Size.X, Size.Y, FGlpPainter::Srgb(0.f, 0.f, 0.f, 0.45f));
		}
		const FVector2f Corner = Menu.Origin(FVector2f(static_cast<float>(Size.X), static_cast<float>(Size.Y)));
		const float Height = Menu.Height();
		P.Rect(Corner.X, Corner.Y, FGlpMenu::Width, Height, FGlpPainter::Srgb(0.03f, 0.03f, 0.04f, Menu.bAside ? 0.86f : 0.95f));
		const bool bPad = G.Controls().OnPad();
		const TCHAR* const Heading = Menu.Page == EGlpMenuPage::Lost ? G.Controls().HasPad() ? TEXT("CONTROLLER IS BACK") : TEXT("CONTROLLER UNPLUGGED") : Menu.Page == EGlpMenuPage::Picture ? TEXT("PICTURE AND SCREEN")
			: Menu.Page == EGlpMenuPage::Assign ? TEXT("ASSIGN THE WHEEL") : Menu.Page == EGlpMenuPage::Readings ? TEXT("WHAT THE DEVICES REPORT") : Menu.Page == EGlpMenuPage::Controls ? TEXT("CONTROLS") : Menu.bAside ? TEXT("GRUDGELAP") : TEXT("PAUSED");
		P.Text(Heading, Corner.X, Corner.Y + 62.f, EAlign::Centre, FGlpMenu::Width, 44.f, White);
		for (int32 i = 0; i < Menu.Lines.Num(); i++)
		{
			const float Top = Corner.Y + FGlpMenu::LineTop + i * FGlpMenu::LinePitch;
			const bool bCurrent = i == Menu.Cursor;
			if (bCurrent)
			{
				P.Rect(Corner.X + FGlpMenu::Margin, Top, FGlpMenu::Width - 2.f * FGlpMenu::Margin, FGlpMenu::LineHeight, FGlpPainter::Srgb(1.f, 0.85f, 0.3f, 0.16f));
			}
			Fitted(P, Menu.Lines[i].Text, Corner.X + FGlpMenu::Margin + 20.f, Top + FGlpMenu::LineHeight * 0.5f + 11.f, EAlign::Left, FGlpMenu::Width - 2.f * FGlpMenu::Margin - 40.f, FGlpMenu::FontSize, bCurrent ? Gold : Grey);
			if (Menu.Lines[i].Button.IsValid())
			{
				DrawKey(P, Menu.Lines[i].Button, Corner.X + FGlpMenu::Margin + 20.f + P.TextWidth(Menu.Lines[i].Text, FGlpMenu::FontSize) + 6.f, Top + FGlpMenu::LineHeight * 0.5f + 11.f, FGlpMenu::FontSize);
			}
		}
		float Under = Corner.Y + FGlpMenu::LineTop + Menu.Lines.Num() * FGlpMenu::LinePitch;
		if (Menu.ShowsAxes())
		{
			// What the game hears, as it hears it: the wheel or the stick (the pale mark is the device's own figure, the bar what the car gets), the pedals, the buttons that are down.
			const FGlpInput& In = G.Controls();
			const float Left = Corner.X + FGlpMenu::Margin + 20.f, Bar = Left + 170.f, Long = FGlpMenu::Width - 2.f * FGlpMenu::Margin - 40.f - 170.f - 96.f;
			const FLinearColor Trough = FGlpPainter::Srgb(1.f, 1.f, 1.f, 0.10f);
			const float Steer = In.SteerNow(), Middle = Bar + Long * 0.5f;
			P.Text(In.Controller != EGlpController::Pad ? TEXT("WHEEL") : TEXT("STICK"), Left, Under + 27.f, EAlign::Left, -1.f, 24.f, Grey);
			P.Rect(Bar, Under + 8.f, Long, 22.f, Trough);
			P.Rect(FMath::Min(Middle, Middle + Steer * Long * 0.5f), Under + 8.f, FMath::Abs(Steer) * Long * 0.5f, 22.f, Gold);
			P.Rect(Middle - 1.f, Under + 4.f, 2.f, 30.f, White);
			P.Rect(Middle + In.RawSteer() * (Long * 0.5f - 2.f) - 2.f, Under + 4.f, 4.f, 30.f, FGlpPainter::Srgb(0.6f, 0.9f, 1.f));
			P.Text(FString::Printf(TEXT("%+d %%"), FMath::RoundToInt(Steer * 100.f)), Bar + Long, Under + 27.f, EAlign::Right, 96.f, 24.f, White);
			const float Half = (Long - 130.f) * 0.5f;
			P.Text(TEXT("GAS"), Left, Under + 63.f, EAlign::Left, -1.f, 24.f, Grey);
			P.Rect(Bar, Under + 44.f, Half, 22.f, Trough);
			P.Rect(Bar, Under + 44.f, Half * FMath::Clamp(In.Gas(), 0.f, 1.f), 22.f, FGlpPainter::Srgb(0.45f, 0.85f, 0.45f));
			P.Text(TEXT("BRAKE"), Bar + Half, Under + 63.f, EAlign::Centre, 130.f, 24.f, Grey);
			P.Rect(Bar + Half + 130.f, Under + 44.f, Half, 22.f, Trough);
			P.Rect(Bar + Half + 130.f, Under + 44.f, Half * FMath::Clamp(In.BrakePedal(), 0.f, 1.f), 22.f, FGlpPainter::Srgb(1.f, 0.42f, 0.36f));
			P.Text(TEXT("PRESSED"), Left, Under + 99.f, EAlign::Left, -1.f, 24.f, Grey);
			float At = Bar;
			for (const FKey& Key : In.HeldOnPad())
			{
				DrawKey(P, Key, At, Under + 99.f, 25.f);
				At += KeyWidth(Key, 25.f) + 8.f;
			}
			if (In.Controller == EGlpController::WheelSet)
			{
				const int32 Gear = In.Rig.LeverGear();
				const FString Lever = !In.Rig.HasLever() ? FString() : FString(TEXT("lever: ")) + (Gear < 0 ? FString(TEXT("R")) : Gear == 0 ? FString(TEXT("N")) : FString::FromInt(Gear));
				P.Text((In.Rig.Has(EGlpPedal::Clutch) ? FString::Printf(TEXT("clutch: %d %%   "), FMath::RoundToInt(In.Rig.Position(EGlpPedal::Clutch) * 100.f)) : FString()) + Lever, Bar, Under + 99.f, EAlign::Right, Long + 96.f, 24.f, White);
			}
			Under += FGlpMenu::Axes;
		}
		if (Menu.Page == EGlpMenuPage::Assign)
		{
			DrawAssignment(P, G.Controls().Assignment, Corner.X + FGlpMenu::Margin + 20.f, Under, FGlpMenu::Width - 2.f * FGlpMenu::Margin - 40.f);
			Under += FGlpMenu::Asking;
		}
		for (int32 i = 0; i < Menu.DevicesShown(); i++)
		{
			DrawDevice(P, G.Controls().Devices.All()[i], Corner.X + FGlpMenu::Margin + 20.f, Under, FGlpMenu::Width - 2.f * FGlpMenu::Margin - 40.f);
			Under += FGlpMenu::Device;
		}
		Fitted(P, Menu.Note, Corner.X + 20.f, Under + 32.f, EAlign::Centre, FGlpMenu::Width - 40.f, 26.f, Menu.bNoteWarns ? FGlpPainter::Srgb(1.f, 0.7f, 0.35f) : FGlpPainter::Srgb(0.6f, 0.9f, 1.f));
		if (Menu.Page == EGlpMenuPage::Lost && bPad)
		{
			// Nothing to name while there is no pad; with it back, the one button that matters.
			if (G.Controls().HasPad())
			{
				DrawHints(P, { { { EKeys::Gamepad_FaceButton_Bottom }, TEXT("drive on") } }, Corner.X + 20.f, Under + 84.f, EAlign::Centre, FGlpMenu::Width - 40.f, 36.f, White);
			}
			return;
		}
		if (Menu.ShowsDevices())
		{
			// What the keys do stands in the note while a set is asked about; its own buttons do nothing on these pages.
			P.Text(Menu.Page == EGlpMenuPage::Readings ? TEXT("ESC, ENTER or a click: back to the controls") : TEXT("the keyboard answers here, the set is what is asked about"), Corner.X, Under + 78.f, EAlign::Centre, FGlpMenu::Width, 19.f, Grey);
			return;
		}
		if (bPad)
		{
			DrawHints(P, { { { EKeys::Gamepad_DPad_Up, EKeys::Gamepad_DPad_Down }, TEXT("choose") }, { { EKeys::Gamepad_DPad_Left, EKeys::Gamepad_DPad_Right }, TEXT("change") }, { { EKeys::Gamepad_FaceButton_Bottom }, TEXT("take it") },
				{ { EKeys::Gamepad_FaceButton_Right }, TEXT("back") } }, Corner.X + 20.f, Under + 82.f, EAlign::Centre, FGlpMenu::Width - 40.f, 29.f, White);
			return;
		}
		P.Text(TEXT("up / down: choose     ENTER, A or a click: take it     left / right: change"), Corner.X, Under + 66.f, EAlign::Centre, FGlpMenu::Width, 17.f, Grey);
		P.Text(Menu.Page == EGlpMenuPage::Main || Menu.Page == EGlpMenuPage::Lost ? TEXT("ESC, SPACE or B: back to the game") : TEXT("ESC, SPACE or B: back to the menu"), Corner.X, Under + 92.f, EAlign::Centre, FGlpMenu::Width, 17.f, Grey);
	}

	/** The title for hands that are on a pad (0.99): the same column, with less in it and all of it large. */
	void DrawPadTitle(const FGlpPainter& P, AGlpGame& G, const FVector2f& Corner, float Pulse)
	{
		const float X = Corner.X, Y = Corner.Y;
		constexpr float W = FGlpTitle::Width + 40.f;
		const FLinearColor White = FGlpPainter::Srgb(1.f, 1.f, 1.f), Pale = FGlpPainter::Srgb(0.90f, 0.92f, 0.95f), Gold = FGlpPainter::Srgb(1.f, 0.85f, 0.3f), Blue = FGlpPainter::Srgb(0.6f, 0.9f, 1.f);
		P.Text(TEXT("GRUDGELAP"), X - 4.f, Y + 60.f, EAlign::Left, -1.f, 74.f, White, true);
		P.Rect(X, Y + 80.f, 92.f, 4.f, Gold);
		Fitted(P, G.CarName(), X, Y + 134.f, EAlign::Left, W, 40.f, White, true);
		Fitted(P, G.TitleFacts(), X, Y + 168.f, EAlign::Left, W, 24.f, Pale, true);
		const TCHAR* Boxes[] = { TEXT("AUTOMATIC"), TEXT("STICK"), TEXT("STICK + CLUTCH") };
		DrawHints(P, { { { EKeys::Gamepad_LeftShoulder, EKeys::Gamepad_RightShoulder }, FString(TEXT("gearbox: ")) + Boxes[FMath::Clamp(G.Gearbox(), 0, 2)] } }, X, Y + 222.f, EAlign::Left, W, 31.f, White, true);
		DrawHints(P, { { { EKeys::Gamepad_FaceButton_Bottom }, TEXT("START") } }, X, Y + 300.f, EAlign::Left, W, 50.f, FGlpPainter::Srgb(1.f, 0.85f, 0.3f, Pulse), true);
		const glp_state& S = G.State();
		Fitted(P, S.grudge_match ? FString::Printf(TEXT("grudge match: your best lap, %s, is waiting"), *LapTime(S.best_lap_time)) : FString(TEXT("finish a lap and its ghost will race you")), X, Y + 348.f, EAlign::Left, W, 26.f, Blue, true);
		const int32 Update = G.UpdatePhase();
		DrawHints(P, { { { EKeys::Gamepad_DPad_Left, EKeys::Gamepad_DPad_Right }, TEXT("car") }, { { EKeys::Gamepad_DPad_Down }, TEXT("showroom") } }, X, Y + 412.f, EAlign::Left, W, 31.f, White, true);
		DrawHints(P, { { { EKeys::Gamepad_Special_Left }, FString::Printf(TEXT("menu, controls: %s"), G.Controls().Controller == EGlpController::WheelSet ? TEXT("STEERING WHEEL") : G.Controls().Controller == EGlpController::MiniWheel ? TEXT("MINI WHEEL") : TEXT("GAMEPAD")) } }, X, Y + 462.f, EAlign::Left, W, 31.f, White, true);
		// This copy's version and its updater, and the credits that the licences ask for (DrawTitle).
		const FString Notice = G.UpdateNotice();
		Fitted(P, FString::Printf(TEXT("v%s   %s"), *G.Version(), Notice.IsEmpty() ? TEXT("updates: in the menu") : *Notice), X, Y + 512.f, EAlign::Left, W, 22.f, Update == GLP_UPDATE_FAILED ? FGlpPainter::Srgb(1.f, 0.7f, 0.35f) : Notice.IsEmpty() ? Pale : Blue, true);
		P.Text(TEXT("Made with the Unreal(R) Engine   NVIDIA DLSS on NVIDIA RTX graphics cards"), X, Y + 540.f, EAlign::Left, -1.f, 13.f, FGlpPainter::Srgb(0.84f, 0.87f, 0.92f), true);
		if (!G.PictureNotice().IsEmpty())
		{
			Fitted(P, G.PictureNotice(), X, Y + 576.f, EAlign::Left, W, 22.f, Blue, true);
		}
	}

	/** The title (0.93): the type in a column with the picture running on under it, one thing to do in gold, and the car beside it. */
	void DrawTitle(const FGlpPainter& P, AGlpGame& G, double Flash, int32 Pictures)
	{
		using EAlign = FGlpPainter::EAlign;
		const FVector2D Size = P.Size();
		const FGlpTitle Title{ FVector2f(Size) };
		const glp_state& S = G.State();
		const FLinearColor White = FGlpPainter::Srgb(1.f, 1.f, 1.f);
		const FLinearColor Grey = FGlpPainter::Srgb(0.80f, 0.83f, 0.88f);
		const FLinearColor Gold = FGlpPainter::Srgb(1.f, 0.85f, 0.3f);
		const FLinearColor Blue = FGlpPainter::Srgb(0.6f, 0.9f, 1.f);
		if (const float Dark = G.StageDip(); Dark > 0.003f)
		{
			P.Rect(0.f, 0.f, Size.X, Size.Y, FLinearColor(0.f, 0.f, 0.f, Dark));
		}
		auto Under = [&Title](float Along) { return FLinearColor(0.f, 0.f, 0.f, 0.34f * (1.f - FMath::SmoothStep(Title.bNarrow ? 0.68f : 0.35f, 1.f, Along))); };
		// A third of the light is taken from under the type, which has a dark edge of its own: at three fifths a morning's sky was a storm front on the left (0.98).
		if (Title.bNarrow)
		{
			// Only behind the type, which stands on the left: across its whole width a tall window's sky was a storm front.
			P.Shade(0.f, 0.f, Size.X, Title.Shade(), 24, 32, [&Under](float Across, float Down)
			{
				FLinearColor Dark = Under(Down);
				Dark.A *= 1.f - FMath::SmoothStep(0.34f, 0.80f, Across);
				return Dark;
			});
		}
		else
		{
			P.Shade(0.f, 0.f, Title.Shade(), Size.Y, 32, 1, [&Under](float Across, float) { return Under(Across); });
		}
		const float X = Title.Corner().X, Y = Title.Corner().Y;
		constexpr float W = FGlpTitle::Width;
		auto Line = [&P, X, Y](const FString& Text, float Down, float FontSize, const FLinearColor& Colour, float Right = 0.f) { P.Text(Text, X + Right, Y + Down, EAlign::Left, -1.f, FontSize, Colour, true); };
		const float Pulse = 0.88f + 0.12f * static_cast<float>(FMath::Sin(Flash * 4.0));
		if (G.Controls().OnPad())
		{
			DrawPadTitle(P, G, FVector2f(X, Y), Pulse);
			return;
		}
		Line(TEXT("GRUDGELAP"), 60.f, 74.f, White, -4.f);
		P.Rect(X, Y + 80.f, 92.f, 4.f, Gold);
		Line(FString::Printf(TEXT("<   %s   >"), *G.CarName()), 130.f, 30.f, White);
		int32 Number = 0, Count = 0;
		G.Place(G.DrivenCar(), Number, Count);
		Line(G.TitleFacts(), 156.f, 16.f, Grey);
		Line(FString::Printf(TEXT("left / right: car %d of %d     down: showroom and paints"), Number, Count), 180.f, 15.f, Grey);
		// The gearbox: what the chosen one asks of the player stands under the three.
		const TCHAR* Labels[] = { TEXT("1  AUTOMATIC"), TEXT("2  STICK"), TEXT("3  STICK + CLUTCH") };
		const TCHAR* Asks[] = { TEXT("the car changes gear by itself"), TEXT("you shift, the clutch is worked for you"), TEXT("you work the clutch as well, and can stall") };
		for (int32 i = 0; i < 3; i++)
		{
			const float Box = (W - 16.f) / 3.f, Left = X + i * (Box + 8.f);
			const bool bChosen = G.Gearbox() == i;
			P.Rect(Left, Y + 204.f, Box, 42.f, bChosen ? FGlpPainter::Srgb(1.f, 0.85f, 0.3f, 0.22f) : FGlpPainter::Srgb(1.f, 1.f, 1.f, 0.07f));
			P.Text(Labels[i], Left, Y + 232.f, EAlign::Centre, Box, 18.f, bChosen ? Gold : Grey);
		}
		Line(Asks[FMath::Clamp(G.Gearbox(), 0, 2)], 270.f, 15.f, Grey);
		Line(TEXT("PRESS ENTER OR A TO START"), 328.f, 37.f, FGlpPainter::Srgb(1.f, 0.85f, 0.3f, Pulse));
		Line(S.grudge_match ? FString::Printf(TEXT("grudge match: the ghost of your best lap, %s, is waiting"), *LapTime(S.best_lap_time)) : FString(TEXT("finish a lap and its ghost will race you next time")), 358.f, 17.f, Blue);
		// The keys, two to a line, each under the one before it.
		struct FKey { const TCHAR* Key; FString Does; };
		const FKey Keys[] = { { TEXT("ESC"), TEXT("menu") }, { TEXT("C"), FString::Printf(TEXT("camera: %s"), G.ViewName()) }, { TEXT("H"), FString::Printf(TEXT("weather: %s"), G.WeatherName()) },
			{ TEXT("L"), FString::Printf(TEXT("light: %s"), *G.LightName()) }, { TEXT("U"), FString::Printf(TEXT("units: %s"), G.UsesKmh() ? TEXT("KM/H") : TEXT("MPH")) }, { TEXT("T"), FString::Printf(TEXT("time passes: %s"), *G.PaceName()) },
			{ TEXT("M"), G.TuneLine() }, { TEXT("F6"), TEXT("frame rate") }, { TEXT("F11"), TEXT("full screen") } };
		for (int32 i = 0; i < UE_ARRAY_COUNT(Keys); i++)
		{
			const float Right = (i % 2) * W * 0.5f, Down = 398.f + (i / 2) * 22.f;
			Line(Keys[i].Key, Down, 15.f, White, Right);
			Line(Keys[i].Does, Down, 15.f, Grey, Right + 44.f);
		}
		Line(TEXT("pad: stick steers   RT gas   LT brake   RB / LB shift (here: gearbox)   X clutch   A start   Y camera"), 510.f, 13.f, Grey);
		// This copy's version and what its updater has to say (0.78). Nothing is looked for until the player asks.
		const FString Notice = G.UpdateNotice();
		Line(FString::Printf(TEXT("v%s   %s"), *G.Version(), Notice.IsEmpty() ? TEXT("F10 or the menu: check for updates") : *Notice), 535.f, 14.f,
			Notice.IsEmpty() ? Grey : G.UpdatePhase() == GLP_UPDATE_FAILED ? FGlpPainter::Srgb(1.f, 0.7f, 0.35f) : Blue);
		// The engine's and NVIDIA's credits, as their licences ask of a product's splash or credits (0.76; THIRD_PARTY.md).
		Line(TEXT("Made with the Unreal(R) Engine   NVIDIA DLSS on NVIDIA RTX graphics cards"), 558.f, 13.f, FGlpPainter::Srgb(0.84f, 0.87f, 0.92f));
		if (!G.PictureNotice().IsEmpty())
		{
			Line(G.PictureNotice(), 584.f, 14.f, Blue);
		}
		if (G.PictureTaken())
		{
			Line(TEXT("PICTURE SAVED IN PICTURES, GRUDGELAP"), 606.f, 14.f, Blue);
		}
		if (G.ShowsFrameRate() && Pictures > 0)
		{
			P.Text(FString::Printf(TEXT("%d FPS"), Pictures), Size.X - 320.f, 40.f, EAlign::Right, 300.f, 16.f, FGlpPainter::Srgb(0.75f, 0.85f, 1.f), true);
		}
	}
}

void AGlpHud::DrawHUD()
{
	Super::DrawHUD();
	FrameRate.Frame(FPlatformTime::Seconds(), GameActor.IsValid() ? GameActor->PicturesShown() : 1);
	// -GlpNoHud: pictures of the scene alone (the comparisons with the Godot version, whose --no-hud does the same).
	static const bool bNoHud = FParse::Param(FCommandLine::Get(), TEXT("GlpNoHud"));
	if (bNoHud)
	{
		return;
	}
	AGlpGame* G = Game();
	if (!G || !G->HasSession() || !Canvas)
	{
		return;
	}
	// Frame generation (0.92) tells the HUD, which stands still, from the road by the alpha in the window's picture, and the canvas writes none unless it is asked to.
	Canvas->Canvas->SetWriteDestinationAlpha(true);
	const FGlpPainter P(Canvas, FMath::Min(Canvas->ClipX / LayoutWidth, Canvas->ClipY / LayoutHeight));
	NamedBy = G->Controls().OnRig() ? &G->Controls().Rig : nullptr;
	if (G->Showroom().bOpen)
	{
		// The showroom has the screen (0.79): the title, the readouts and the menu it was opened from wait behind it undrawn.
		DrawShowroom(P, *G);
		return;
	}
	if (G->State().phase == GLP_PHASE_SELECT_TRANSMISSION && !G->Attract())
	{
		// The title has the screen to itself (0.93): no clock, no score and no dials before there is a drive.
		if (G->Menu().bOpen)
		{
			DrawMenu(P, *G);
		}
		else
		{
			DrawTitle(P, *G, GetWorld()->GetRealTimeSeconds(), FrameRate.Shown());
		}
		return;
	}
	const FVector2D Size = P.Size();
	const glp_state& S = G->State();
	const float Flash = GetWorld()->GetRealTimeSeconds();
	const FLinearColor White = FGlpPainter::Srgb(1.f, 1.f, 1.f);
	if (const FGlpCrash* Crash = G->CrashSeen(); Crash && Crash->Black() > 0.003f)
	{
		// The cuts from the wreck to the replay and back to the road go through black.
		P.Rect(0.f, 0.f, Size.X, Size.Y, FLinearColor(0.f, 0.f, 0.f, Crash->Black()));
	}

	// ---- the film view's frame (0.78) -------------------------------------------------------------------
	// A film's black bars (2.25 to 1 on a 16:9 screen) with the readouts set in them as plain type: the speed, the gear
	// and the revs as a thin line that reddens towards the limiter, where the other views draw the instrument cluster.
	const bool bFilm = G->InFilmView();
	constexpr float FilmBar = GlpHudLines::FilmBar;
	if (bFilm)
	{
		const FLinearColor Black = FGlpPainter::Srgb(0.f, 0.f, 0.f);
		P.Rect(0.f, 0.f, Size.X, FilmBar, Black);
		P.Rect(0.f, Size.Y - FilmBar, Size.X, FilmBar, Black);
		if (S.phase == GLP_PHASE_DRIVING || S.phase == GLP_PHASE_START_ENGINE)
		{
			const float Speed = FMath::Abs(S.speed) * (G->UsesKmh() ? GlpSpace::KmhPerMps : GlpSpace::MphPerMps);
			const FString Gear = S.gear < 0 ? FString(TEXT("R")) : S.gear == 0 ? FString(TEXT("N")) : FString::FromInt(S.gear);
			// Set in the bar's upper two thirds: the keys' line of a run's first seconds is written along its foot.
			const float Middle = Size.Y - FilmBar * 0.5f - 12.f;
			P.Text(FString::Printf(TEXT("%d"), FMath::RoundToInt(Speed)), Size.X * 0.5f - 170.f, Middle + 16.f, EAlign::Right, 160.f, 44.f, White);
			P.Text(G->UsesKmh() ? TEXT("KM/H") : TEXT("MPH"), Size.X * 0.5f + 2.f, Middle + 14.f, EAlign::Left, 80.f, 15.f, FGlpPainter::Srgb(0.72f, 0.75f, 0.8f));
			P.Text(Gear, Size.X * 0.5f + 90.f, Middle + 16.f, EAlign::Left, 60.f, 44.f, FGlpPainter::Srgb(1.f, 0.85f, 0.3f));
			const float Revs = FMath::Clamp(S.rpm / FMath::Max(G->Spec().redline_rpm, 1000.f), 0.f, 1.f);
			const float Line = 420.f;
			P.Rect(Size.X * 0.5f - Line * 0.5f, Middle + 28.f, Line, 3.f, FGlpPainter::Srgb(1.f, 1.f, 1.f, 0.16f));
			P.Rect(Size.X * 0.5f - Line * 0.5f, Middle + 28.f, Line * Revs, 3.f,
				Revs > 0.9f ? FGlpPainter::Srgb(1.f, 0.3f, 0.25f) : FGlpPainter::Srgb(0.92f, 0.92f, 0.92f));
		}
	}

	// ---- instrument panel at the foot of the screen, except from the driver's seat ---------------------
	// The replay of a crash is a film of what was (T5): no dials in it, as in the Godot version; they would stand at the wreck's last speed.
	const bool bReplays = G->CrashSeen() && G->CrashSeen()->Replays();
	if (!bFilm && !bReplays && !G->InCockpit() && G->InstrumentPanel())
	{
		const float Width = FMath::Min(Size.X * 0.30f, 480.f);
		const float Height = Width * UGlpInstruments::PanelHeight / UGlpInstruments::PanelWidth;
		const float Top = Size.Y - Height - 56.f;
		// The road's picture runs to the foot of the screen (0.90; until then a dark band as wide as the screen): a shade round the instruments alone.
		P.Shade(Size.X * 0.5f - Width, Top, Width * 2.f, Size.Y - Top, 24, 6, [](float Across, float Down)
		{
			const float Off = (Across - 0.5f) / 0.27f;
			return FLinearColor(0.f, 0.f, 0.f, 0.35f * FMath::SmoothStep(0.f, 0.7f, Down) * FMath::Exp(-Off * Off * Off * Off));
		});
		G->InstrumentPanel()->Over(P.Inset(Size.X * 0.5f - Width * 0.5f + G->DashOffset(), Size.Y - Height - 8.f, Width / UGlpInstruments::PanelWidth));
	}

	// From the seat of an old car, whose own dials have no display, the gear stands at the picture's edge (0.90).
	if (G->WantsGearOnScreen() && (S.phase == GLP_PHASE_DRIVING || S.phase == GLP_PHASE_START_ENGINE))
	{
		const FString Gear = S.gear < 0 ? FString(TEXT("R")) : S.gear == 0 ? FString(TEXT("N")) : FString::FromInt(S.gear);
		P.Text(Gear, Size.X - 90.f, Size.Y - 26.f, EAlign::Right, 70.f, 54.f, FGlpPainter::Srgb(1.f, 0.88f, 0.42f), true);
	}

	// ---- top readouts -------------------------------------------------------------------------
	// They would stand still over the replay, at the figures of the blow, and no film of an accident has a race's clock on it: they come back with the road.
	if (!bReplays)
	{
		if (!bFilm)
		{
			// The two corners where the readouts stand are a shade darker, fading out to all sides (0.95): a band across the whole sky was seen itself (0.90, 30 %). Hardly more than a breath since 0.96: at
			// 22 % white clouds turned storm grey there; the type reads by its own dark edge (GlpDraw.cpp).
			for (const bool bRight : { false, true })
			{
				P.Shade(bRight ? Size.X - 430.f : 0.f, 0.f, 430.f, 150.f, 16, 10, [bRight](float Across, float Down)
				{
					const float Off = bRight ? 1.f - Across : Across;
					return FLinearColor(0.f, 0.f, 0.f, 0.07f * FMath::SmoothStep(0.f, 1.f, 1.f - Down) * (1.f - FMath::SmoothStep(0.45f, 1.f, Off)));
				});
			}
		}
		const bool bHurry = S.time_remaining < 10.f && static_cast<int32>(Flash * 4.f) % 2 == 0;
		P.Text(FString::Printf(TEXT("TIME %04.1f"), FMath::Max(S.time_remaining, 0.f)), 20.f, 44.f, EAlign::Left, -1.f, 34.f, bHurry ? FGlpPainter::Srgb(1.f, 0.3f, 0.25f) : White, true);
		// The score under the clock, small and white: in the middle, in large yellow, it was printed over the gantries' signs just when they had to be read (0.91). A film's bar has
		// room for it.
		if (bFilm)
		{
			P.Text(TEXT("SCORE ") + Thousands(S.score), Size.X * 0.5f - 200.f, 44.f, EAlign::Centre, 400.f, 26.f, FGlpPainter::Srgb(0.95f, 0.95f, 0.95f), true);
		}
		else
		{
			P.Text(TEXT("SCORE ") + Thousands(S.score), 20.f, 74.f, EAlign::Left, -1.f, 20.f, FGlpPainter::Srgb(0.95f, 0.95f, 0.95f), true);
		}
		P.Text(FString::Printf(TEXT("LAP %d  %.1fs"), S.lap, S.lap_time), Size.X - 320.f, 44.f, EAlign::Right, 300.f, 26.f, FGlpPainter::Srgb(0.95f, 0.95f, 0.95f), true);
		const TCHAR* Route = S.route == GLP_ROUTE_SPEED ? TEXT("SPEED TRACK") : S.route == GLP_ROUTE_STUNT ? TEXT("STUNT TRACK") : TEXT("");
		P.Text(Route, Size.X - 320.f, 66.f, EAlign::Right, 300.f, 17.f, FGlpPainter::Srgb(0.92f, 0.95f, 1.f), true);
	}
	// Under the clock the picture is the sky as often as not, and pale type on a pale sky does not read: every line there has a dark edge
	// (0.90; plates of the old band's tone from 0.81).
	auto Edged = [&P](const FString& Text, float X, float Y, float Width, float FontSize, const FLinearColor& Colour)
	{
		P.Text(Text, X, Y, EAlign::Right, Width, FontSize, Colour, true);
	};
	if (S.grudge_match && !bReplays)
	{
		Edged(FString::Printf(TEXT("%sBEST %s"), S.ghost_visible ? TEXT("GHOST  ") : TEXT(""), *LapTime(S.best_lap_time)), Size.X - 320.f, 84.f, 300.f, 16.f, FGlpPainter::Srgb(0.6f, 0.9f, 1.f));
	}
	// The updater's word in the corner while a download the player asked for runs or waits to be installed (0.78); the
	// title screen has its own line.
	if (const int32 Update = G->UpdatePhase(); S.phase != GLP_PHASE_SELECT_TRANSMISSION && Update >= GLP_UPDATE_DOWNLOADING && Update <= GLP_UPDATE_QUIT_NOW)
	{
		// In the film view the bar has no line left under the best lap's: the notice stands on that line, to its left
		// (until 0.80 it was printed over it in a grudge match).
		const float Right = bFilm && S.grudge_match ? 230.f : 20.f;
		Edged(G->UpdateNotice(), Size.X - Right - 600.f, bFilm ? 84.f : 104.f, 600.f, 14.f, FGlpPainter::Srgb(0.6f, 0.9f, 1.f));
	}
	// Under the clock (Hud.cs): the frame rate when F6 or the menu asked for it, and the credit's weather when it is
	// not a clear day (the grip is down on a wet road). The damage gauge (T6) belongs above them.
	struct FLeftLine
	{
		FString Text;
		FLinearColor Colour;
	};
	TArray<FLeftLine, TInlineAllocator<3>> LeftLines;
	if (G->PictureTaken())
	{
		LeftLines.Add({ TEXT("PICTURE SAVED IN PICTURES, GRUDGELAP"), FGlpPainter::Srgb(0.6f, 0.9f, 1.f) });
	}
	if (G->ShowsFrameRate())
	{
		// Dashes for the game's first half second: there is no count yet, and a nought would be a figure.
		LeftLines.Add({ FrameRate.Shown() <= 0 ? FString(TEXT("-- FPS")) : FrameRate.Drawn() < FrameRate.Shown() ? FString::Printf(TEXT("%d FPS   %d DRAWN"), FrameRate.Shown(), FrameRate.Drawn()) : FString::Printf(TEXT("%d FPS"), FrameRate.Shown()), FGlpPainter::Srgb(0.7f, 0.9f, 0.7f) });
	}
	if (const FString Weather = GlpHudLines::DayLine(G->ClockText(), S.weather); !Weather.IsEmpty() && !bReplays)
	{
		LeftLines.Add({ Weather, FGlpPainter::Srgb(0.75f, 0.85f, 1.f) });
	}
	float LeftFirst = GlpHudLines::First(bFilm);
	if (const FGlpCrash* Crash = G->CrashSeen())
	{
		// The damage gauge (T6, the Godot version's Hud.cs): not there while the car is sound; green, amber, red, and the lines under it make room.
		if (const float Damage = Crash->Damage(); Damage > 0.004f && (S.phase == GLP_PHASE_DRIVING || S.phase == GLP_PHASE_START_ENGINE))
		{
			const float Y = LeftFirst - 13.f;
			const FLinearColor Colour = Damage < 0.5f ? FMath::Lerp(FGlpPainter::Srgb(0.35f, 0.80f, 0.35f), FGlpPainter::Srgb(1.f, 0.75f, 0.2f), Damage * 2.f) : FMath::Lerp(FGlpPainter::Srgb(1.f, 0.75f, 0.2f), FGlpPainter::Srgb(1.f, 0.25f, 0.2f), Damage * 2.f - 1.f);
			P.Rect(19.f, Y - 1.f, 172.f, 11.f, FLinearColor(0.f, 0.f, 0.f, 0.45f));
			P.Rect(20.f, Y, 170.f * FMath::Clamp(Damage, 0.02f, 1.f), 9.f, Colour);
			P.Text(TEXT("DAMAGE"), 198.f, Y + 10.f, EAlign::Left, -1.f, 13.f, FGlpPainter::Srgb(0.9f, 0.9f, 0.9f), true);
			LeftFirst += 22.f;
		}
	}
	for (int32 i = 0; i < LeftLines.Num(); i++)
	{
		P.Text(LeftLines[i].Text, 20.f, LeftFirst + i * GlpHudLines::Pitch, EAlign::Left, -1.f, 16.f, LeftLines[i].Colour, true);
	}

	// ---- centre messages ------------------------------------------------------------------------
	// The game-over panel says it all; the session's OUT OF TIME would print over the table.
	const FString Message = S.phase == GLP_PHASE_FINISHED ? FString() : G->Message();
	if (!Message.IsEmpty())
	{
		const bool bBlink = Message.StartsWith(TEXT("WRONG WAY"), ESearchCase::CaseSensitive) || Message.StartsWith(TEXT("OFF ROAD"), ESearchCase::CaseSensitive);
		if (!bBlink || static_cast<int32>(Flash * 3.f) % 2 == 0)
		{
			if (Message != ShownMessage)
			{
				ShownMessage = Message;
				MessageSince = Flash;
			}
			if (bBlink)
			{
				P.Text(Message, 0.f, Size.Y * 0.28f, EAlign::Centre, Size.X, 44.f, FGlpPainter::Srgb(1.f, 0.95f, 0.6f), true);
			}
			else
			{
				// News, not a warning: a caption over the sky, or in the film view's lower bar, gone after two seconds. In large yellow type across the middle it lay for three
				// seconds on whatever the road was leading to (0.91).
				const float Shown = 1.f - FMath::SmoothStep(1.7f, 2.3f, static_cast<float>(Flash - MessageSince));
				const FLinearColor Ink = FGlpPainter::Srgb(1.f, 1.f, 1.f, Shown);
				if (Shown > 0.01f && bFilm)
				{
					P.Text(Message, 24.f, Size.Y - FilmBar * 0.5f + 8.f, EAlign::Left, -1.f, 24.f, Ink, true);
				}
				else if (Shown > 0.01f)
				{
					// Under the clock's lines: in the middle of the top edge pass the gantries' signs.
					P.Text(Message, 20.f, LeftFirst + LeftLines.Num() * GlpHudLines::Pitch + 10.f, EAlign::Left, -1.f, 24.f, Ink, true);
				}
			}
		}
	}
	else
	{
		ShownMessage.Reset();
	}

	// The Esc menu stands in the same place as the title's and the game-over panel: they wait behind it undrawn (their
	// type showed through the menu's panel).
	const bool bMenu = G->Menu().bOpen;
	if (S.phase == GLP_PHASE_FINISHED && !bMenu)
	{
		// The end of the credit (Hud.DrawFinished): the score, the entry of the initials when it made the table, and the table.
		const FLinearColor Grey = FGlpPainter::Srgb(0.72f, 0.75f, 0.8f);
		const FLinearColor Gold = FGlpPainter::Srgb(1.f, 0.85f, 0.3f);
		auto Centred = [&](const FString& Text, float Y, float FontSize, const FLinearColor& Colour) { P.Text(Text, 0.f, Y, EAlign::Centre, Size.X, FontSize, Colour); };
		const float PanelX = Size.X * 0.5f - 440.f;
		const float PanelY = Size.Y * 0.12f;
		P.Rect(PanelX, PanelY, 880.f, 580.f, FGlpPainter::Srgb(0.03f, 0.03f, 0.04f, 0.8f));
		const float Y = PanelY + 58.f;
		Centred(TEXT("GAME OVER   SCORE ") + Thousands(S.score), Y, 40.f, White);
		const FGlpScores& Board = G->HighScores();
		if (Board.Entering())
		{
			Centred(TEXT("YOU MADE THE TOP TEN - ENTER YOUR INITIALS"), Y + 70.f, 22.f, Gold);
			const float Pulse = 0.55f + 0.45f * FMath::Sin(Flash * 6.f);
			const FString Initials = Board.Initials();
			for (int32 i = 0; i < Initials.Len(); i++)
			{
				const float X = Size.X * 0.5f + (i - 1) * 90.f - 45.f;
				const bool bCurrent = i == Board.Cursor();
				P.Text(FString::Chr(Initials[i]), X, Y + 180.f, EAlign::Centre, 90.f, 72.f, bCurrent ? FGlpPainter::Srgb(1.f, 0.85f, 0.3f, Pulse) : White);
				if (bCurrent)
				{
					P.Rect(X + 20.f, Y + 194.f, 50.f, 4.f, Gold);
				}
			}
			if (G->Controls().OnPad())
			{
				DrawHints(P, { { { EKeys::Gamepad_DPad_Up, EKeys::Gamepad_DPad_Down }, TEXT("letter") }, { { EKeys::Gamepad_DPad_Left, EKeys::Gamepad_DPad_Right }, TEXT("place") }, { { EKeys::Gamepad_FaceButton_Bottom }, TEXT("take it") } },
					PanelX, Y + 264.f, EAlign::Centre, 880.f, 32.f, White);
			}
			else
			{
				Centred(TEXT("up / down: letter     left / right: place     ENTER or A: take it"), Y + 250.f, 16.f, Grey);
			}
		}
		else
		{
			const float Top = Y + 56.f;
			const float X0 = PanelX + 40.f;
			P.Text(TEXT("NAME"), X0 + 70.f, Top, EAlign::Left, 100.f, 15.f, Grey);
			P.Text(TEXT("SCORE"), X0 + 170.f, Top, EAlign::Right, 160.f, 15.f, Grey);
			P.Text(TEXT("BEST LAP"), X0 + 370.f, Top, EAlign::Left, 120.f, 15.f, Grey);
			P.Text(TEXT("ROUTE"), X0 + 500.f, Top, EAlign::Left, 120.f, 15.f, Grey);
			P.Text(TEXT("CAR"), X0 + 620.f, Top, EAlign::Left, 200.f, 15.f, Grey);
			const TArray<FGlpScore>& Entries = Board.Entries();
			for (int32 i = 0; i < Entries.Num(); i++)
			{
				const FGlpScore& E = Entries[i];
				const float Row = Top + 34.f + i * 34.f;
				const FLinearColor Colour = i == Board.Rank() ? Gold : i % 2 == 0 ? White : FGlpPainter::Srgb(0.84f, 0.85f, 0.88f);
				P.Text(FString::Printf(TEXT("%d."), i + 1), X0, Row, EAlign::Right, 44.f, 22.f, Colour);
				P.Text(E.Initials, X0 + 70.f, Row, EAlign::Left, 100.f, 22.f, Colour);
				P.Text(Thousands(E.Score), X0 + 170.f, Row, EAlign::Right, 160.f, 22.f, Colour);
				P.Text(E.HasLap() ? LapTime(E.BestLap) : TEXT("-:--.-"), X0 + 370.f, Row, EAlign::Left, 120.f, 22.f, Colour);
				P.Text(E.Route == GLP_ROUTE_SPEED ? TEXT("SPEED") : E.Route == GLP_ROUTE_STUNT ? TEXT("STUNT") : TEXT("-"), X0 + 500.f, Row, EAlign::Left, 120.f, 22.f, Colour);
				P.Text(E.Car, X0 + 620.f, Row, EAlign::Left, 220.f, 15.f, Colour);
			}
		}
		if (!G->Controls().OnPad())
		{
			Centred(TEXT("F5: new game     ESC or BACK: menu"), PanelY + 580.f - 34.f, 20.f, Grey);
		}
		else if (!Board.Entering())
		{
			DrawHints(P, { { { EKeys::Gamepad_FaceButton_Bottom }, TEXT("new game") }, { { EKeys::Gamepad_Special_Left }, TEXT("menu") } }, PanelX, PanelY + 580.f - 30.f, EAlign::Centre, 880.f, 32.f, White);
		}
	}

	// The keys, along the foot of the screen until the car has rolled for some seconds: who drives has found them, and from the seat they lie over the driver's gloves.
	const bool bUnderWay = (S.phase == GLP_PHASE_DRIVING || S.phase == GLP_PHASE_START_ENGINE) && !G->Attract() && !bMenu;
	if (bUnderWay && G->Controls().OnPad())
	{
		// For a pad in large type on the left, over a shade of their own; an engine that stands still and the way back from the grass say their button for as long as it is wanted.
		const FGlpInput& In = G->Controls();
		const bool bWheel = In.Controller == EGlpController::MiniWheel;
		const float Shown = S.phase == GLP_PHASE_DRIVING && G->DrivingSeconds() < 20.f ? FMath::Clamp(6.f - G->RolledSeconds(), 0.f, 1.f) : 0.f;
		if (S.engine_running == 0)
		{
			DrawHints(P, { { { EKeys::Gamepad_FaceButton_Bottom }, TEXT("START THE ENGINE") } }, 0.f, Size.Y * 0.36f, EAlign::Centre, Size.X, 44.f, FGlpPainter::Srgb(1.f, 0.85f, 0.3f), true);
		}
		else if (S.off_road != 0)
		{
			DrawHints(P, { { { EKeys::Gamepad_FaceButton_Right }, TEXT("back on the road") } }, 0.f, Size.Y * 0.28f + 58.f, EAlign::Centre, Size.X, 36.f, White, true);
		}
		if (Shown > 0.01f)
		{
			const FLinearColor Ink = FGlpPainter::Srgb(1.f, 1.f, 1.f, Shown);
			const float Foot = bFilm ? Size.Y - FilmBar : Size.Y, Wide = 640.f;
			P.Shade(0.f, Foot - 240.f, Wide + 160.f, 240.f, 20, 10, [Shown](float Across, float Down)
			{
				return FLinearColor(0.f, 0.f, 0.f, 0.55f * Shown * FMath::SmoothStep(0.f, 0.4f, Down) * (1.f - FMath::SmoothStep(0.6f, 1.f, Across)));
			});
			const bool bShifts = S.transmission != GLP_AUTOMATIC;
			if (NamedBy)
			{
				DrawHints(P, { { { EKeys::Gamepad_FaceButton_Top }, TEXT("camera") } }, 24.f, Foot - 124.f, EAlign::Left, Wide, 32.f, Ink, true);
				DrawHints(P, { { { EKeys::Gamepad_RightShoulder }, bShifts ? TEXT("gear up") : TEXT("forward") }, { { EKeys::Gamepad_LeftShoulder }, bShifts ? TEXT("gear down") : TEXT("reverse") } }, 24.f, Foot - 74.f, EAlign::Left, Wide, 32.f, Ink, true);
			}
			else
			{
				DrawHints(P, { { { EKeys::Gamepad_RightTriggerAxis }, TEXT("gas") }, { { EKeys::Gamepad_LeftTriggerAxis }, TEXT("brake") }, { { EKeys::Gamepad_FaceButton_Top }, TEXT("camera") } }, 24.f, Foot - 124.f, EAlign::Left, Wide, 32.f, Ink, true);
			}
			if (NamedBy)
			{
				// Its rows stand above.
			}
			else if (bWheel)
			{
				DrawHints(P, bShifts ? TArray<FHint>{ { { In.Wheel.Button(EGlpShift::Up) }, TEXT("gear up") }, { { In.Wheel.Button(EGlpShift::Down) }, TEXT("gear down") } }
					: TArray<FHint>{ { { In.Wheel.Button(EGlpShift::Up) }, TEXT("forward") }, { { In.Wheel.Button(EGlpShift::Down) }, TEXT("reverse") } }, 24.f, Foot - 74.f, EAlign::Left, Wide, 32.f, Ink, true);
			}
			else
			{
				DrawHints(P, bShifts ? TArray<FHint>{ { { EKeys::Gamepad_RightShoulder }, TEXT("gear up") }, { { EKeys::Gamepad_LeftShoulder }, TEXT("gear down") } }
					: TArray<FHint>{ { { EKeys::Gamepad_RightThumbstick }, TEXT("reverse") }, { { EKeys::Gamepad_LeftThumbstick }, TEXT("forward again") } }, 24.f, Foot - 74.f, EAlign::Left, Wide, 32.f, Ink, true);
			}
			TArray<FHint> Last = { { { EKeys::Gamepad_Special_Left }, TEXT("menu") } };
			if (S.transmission == GLP_MANUAL_CLUTCH && !NamedBy)
			{
				Last.Insert({ { EKeys::Gamepad_FaceButton_Left }, TEXT("clutch") }, 0);
			}
			DrawHints(P, Last, 24.f, Foot - 24.f, EAlign::Left, Wide, 32.f, Ink, true);
		}
	}
	else if (S.phase == GLP_PHASE_DRIVING && !G->Controls().OnPad() && G->DrivingSeconds() < 20.f && G->RolledSeconds() < 6.f)
	{
		const float Y = Size.Y - 8.f;
		const FString Drive = FString::Printf(TEXT("arrows/WASD drive   E/Q or 1-%d gears   N neutral   shift = clutch"), S.forward_gears);
		const FString Rest = TEXT("ENTER key   SPACE abort/skip   C camera   U units   ESC menu");
		const FLinearColor Colour = FGlpPainter::Srgb(0.9f, 0.9f, 0.9f, 0.9f * FMath::Clamp(6.f - G->RolledSeconds(), 0.f, 1.f));
		if (bFilm || G->InCockpit())
		{
			P.Text(Drive + TEXT("   ") + Rest, 20.f, Y, EAlign::Left, Size.X - 40.f, 13.f, Colour, true);
		}
		else
		{
			// Two lines, clear of the dials in the middle (0.92; one ran right through the speedometer's foot).
			P.Text(Drive, 20.f, Y - 19.f, EAlign::Left, 560.f, 13.f, Colour, true);
			P.Text(Rest, 20.f, Y, EAlign::Left, 560.f, 13.f, Colour, true);
		}
	}

	// ---- the Esc menu, over everything (0.78; Hud.DrawMenu's measures) -------------------------------------
	if (G->Menu().bOpen)
	{
		DrawMenu(P, *G);
	}
}
