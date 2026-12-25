#include "GlpDraw.h"

#include "CanvasItem.h"
#include "Engine/Canvas.h"
#include "Engine/Font.h"
#include "Engine/Texture.h"
#include "Fonts/FontMeasure.h"
#include "Framework/Application/SlateApplication.h"
#include "Rendering/SlateRenderer.h"
#include "TextureResource.h"

namespace
{
	// Godot's default theme font is a semibold sans; the engine's Roboto in its bold face reads the same at a glance.
	const UFont* HudFont()
	{
		static TWeakObjectPtr<UFont> Font;
		if (!Font.IsValid())
		{
			Font = LoadObject<UFont>(nullptr, TEXT("/Engine/EngineFonts/Roboto.Roboto"));
		}
		return Font.Get();
	}

	// Slate sizes fonts in points at 96 dots per inch; Godot in pixels.
	constexpr float PointsPerPixel = 72.f / 96.f;

	/** The shapes' blend: the same colours either way, with their alpha beside them on a canvas that keeps it (AGlpHud::DrawHUD). The text sees to its own. */
	ESimpleElementBlendMode Blend(const UCanvas* Canvas)
	{
		return Canvas->Canvas && Canvas->Canvas->IsWriteDestinationAlphaSet() ? SE_BLEND_AlphaBlend : SE_BLEND_Translucent;
	}
}

FGlpPainter::FGlpPainter(UCanvas* InCanvas, float InScale, const FVector2D& InOrigin)
	: Canvas(InCanvas)
	, Scale(InScale)
	, Origin(InOrigin)
	, Font(HudFont())
{
}

FLinearColor FGlpPainter::Srgb(float R, float G, float B, float A)
{
	FLinearColor Colour = FLinearColor::FromSRGBColor(FLinearColor(R, G, B).ToFColor(false));
	Colour.A = A;
	return Colour;
}

FVector2D FGlpPainter::Size() const
{
	return FVector2D(Canvas->ClipX, Canvas->ClipY) / Scale;
}

void FGlpPainter::Rect(float X, float Y, float W, float H, const FLinearColor& Colour) const
{
	FCanvasTileItem Item(Map(FVector2D(X, Y)), FVector2D(W, H) * Scale, Colour);
	Item.BlendMode = Blend(Canvas);
	Canvas->DrawItem(Item);
}

void FGlpPainter::Frame(float X, float Y, float W, float H, const FLinearColor& Colour, float Thickness) const
{
	FCanvasBoxItem Item(Map(FVector2D(X, Y)), FVector2D(W, H) * Scale);
	Item.LineThickness = Thickness * Scale;
	Item.SetColor(Colour);
	Canvas->DrawItem(Item);
}

void FGlpPainter::Line(const FVector2D& A, const FVector2D& B, const FLinearColor& Colour, float Thickness) const
{
	FCanvasLineItem Item(Map(A), Map(B));
	Item.LineThickness = Thickness * Scale;
	Item.SetColor(Colour);
	Canvas->DrawItem(Item);
}

void FGlpPainter::Circle(const FVector2D& Centre, float Radius, const FLinearColor& Colour) const
{
	const int32 Sides = FMath::Clamp(FMath::RoundToInt(Radius * Scale * 0.6f), 16, 96);
	FCanvasNGonItem Item(Map(Centre), FVector2D(Radius * Scale), Sides, Colour);
	Item.BlendMode = Blend(Canvas);
	Canvas->DrawItem(Item);
}

void FGlpPainter::Arc(const FVector2D& Centre, float Radius, float From, float To, int32 Segments, const FLinearColor& Colour, float Width) const
{
	TArray<FCanvasUVTri> Triangles;
	const float Inner = Radius - Width * 0.5f;
	const float Outer = Radius + Width * 0.5f;
	auto Point = [&](float Angle, float R) { return Map(Centre + FVector2D(FMath::Cos(Angle), FMath::Sin(Angle)) * R); };
	for (int32 i = 0; i < Segments; i++)
	{
		const float A0 = FMath::Lerp(From, To, static_cast<float>(i) / Segments);
		const float A1 = FMath::Lerp(From, To, static_cast<float>(i + 1) / Segments);
		FCanvasUVTri First;
		First.V0_Pos = Point(A0, Inner);
		First.V1_Pos = Point(A0, Outer);
		First.V2_Pos = Point(A1, Outer);
		First.V0_Color = First.V1_Color = First.V2_Color = Colour;
		FCanvasUVTri Second;
		Second.V0_Pos = Point(A0, Inner);
		Second.V1_Pos = Point(A1, Outer);
		Second.V2_Pos = Point(A1, Inner);
		Second.V0_Color = Second.V1_Color = Second.V2_Color = Colour;
		Triangles.Add(First);
		Triangles.Add(Second);
	}
	FCanvasTriangleItem Item(Triangles, GWhiteTexture);
	Item.BlendMode = Blend(Canvas);
	Canvas->DrawItem(Item);
}

void FGlpPainter::Triangle(const FVector2D& A, const FVector2D& B, const FVector2D& C, const FLinearColor& Colour) const
{
	FCanvasTriangleItem Item(Map(A), Map(B), Map(C), GWhiteTexture);
	Item.SetColor(Colour);
	Item.BlendMode = Blend(Canvas);
	Canvas->DrawItem(Item);
}

void FGlpPainter::Shade(float X, float Y, float W, float H, int32 Columns, int32 Rows, TFunctionRef<FLinearColor(float Across, float Down)> Colour) const
{
	if (Columns < 1 || Rows < 1)
	{
		return;
	}
	// Each corner's colour and place once, then two triangles a cell: one item, drawn in one batch.
	TArray<FLinearColor> Colours;
	TArray<FVector2D> Places;
	Colours.Reserve((Columns + 1) * (Rows + 1));
	Places.Reserve((Columns + 1) * (Rows + 1));
	for (int32 Row = 0; Row <= Rows; Row++)
	{
		for (int32 Column = 0; Column <= Columns; Column++)
		{
			const float Across = static_cast<float>(Column) / Columns;
			const float Down = static_cast<float>(Row) / Rows;
			Colours.Add(Colour(Across, Down));
			Places.Add(Map(FVector2D(X + W * Across, Y + H * Down)));
		}
	}
	TArray<FCanvasUVTri> Triangles;
	Triangles.Reserve(Columns * Rows * 2);
	auto Add = [&](int32 A, int32 B, int32 C)
	{
		FCanvasUVTri& Triangle = Triangles.AddDefaulted_GetRef();
		Triangle.V0_Pos = Places[A];
		Triangle.V1_Pos = Places[B];
		Triangle.V2_Pos = Places[C];
		Triangle.V0_Color = Colours[A];
		Triangle.V1_Color = Colours[B];
		Triangle.V2_Color = Colours[C];
	};
	for (int32 Row = 0; Row < Rows; Row++)
	{
		for (int32 Column = 0; Column < Columns; Column++)
		{
			const int32 TopLeft = Row * (Columns + 1) + Column;
			const int32 BottomLeft = TopLeft + Columns + 1;
			Add(TopLeft, TopLeft + 1, BottomLeft + 1);
			Add(TopLeft, BottomLeft + 1, BottomLeft);
		}
	}
	FCanvasTriangleItem Item(Triangles, GWhiteTexture);
	Item.BlendMode = Blend(Canvas);
	Canvas->DrawItem(Item);
}

void FGlpPainter::Texture(UTexture* Texture, float X, float Y, float W, float H) const
{
	if (!Texture || !Texture->GetResource())
	{
		return;
	}
	FCanvasTileItem Item(Map(FVector2D(X, Y)), Texture->GetResource(), FVector2D(W, H) * Scale, FLinearColor::White);
	Item.BlendMode = SE_BLEND_Opaque;
	Canvas->DrawItem(Item);
}

float FGlpPainter::TextWidth(const FString& Text, float Size) const
{
	if (Text.IsEmpty() || !Font || !FSlateApplication::IsInitialized() || Scale <= 0.f)
	{
		return 0.f;
	}
	const FSlateFontInfo Info(Font, Size * Scale * PointsPerPixel, TEXT("Bold"));
	return static_cast<float>(FSlateApplication::Get().GetRenderer()->GetFontMeasureService()->Measure(Text, Info).X) / Scale;
}

void FGlpPainter::Text(const FString& Text, float X, float Y, EAlign Align, float Width, float Size, const FLinearColor& Colour, bool bShadow) const
{
	if (Text.IsEmpty() || !Font || !FSlateApplication::IsInitialized())
	{
		return;
	}
	const FSlateFontInfo Info(Font, Size * Scale * PointsPerPixel, TEXT("Bold"));
	const TSharedRef<FSlateFontMeasure> Measure = FSlateApplication::Get().GetRenderer()->GetFontMeasureService();
	const FVector2D Extent = Measure->Measure(Text, Info);
	// Slate places text by the top of its line; the baseline sits the ascent below it (Baseline is the negative descent).
	const float Ascent = Measure->GetMaxCharacterHeight(Info) + Measure->GetBaseline(Info);
	float Left = Origin.X + X * Scale;
	const float Top = Origin.Y + Y * Scale - Ascent;
	if (Width > 0.f && Align != EAlign::Left)
	{
		const float Room = Width * Scale - static_cast<float>(Extent.X);
		Left += Align == EAlign::Centre ? Room * 0.5f : Room;
	}
	if (bShadow)
	{
		// Eight faint copies round the letters: an edge that reads on a bright sky and is not seen as one.
		const float Reach = FMath::Max(1.f, Size * Scale * 0.05f);
		for (int32 i = 0; i < 8; i++)
		{
			float Sine, Cosine;
			FMath::SinCos(&Sine, &Cosine, i * UE_PI / 4.f);
			FCanvasTextItem Edge(FVector2D(Left + Cosine * Reach, Top + (Sine + 0.4f) * Reach), FText::FromString(Text), Info, FLinearColor(0.f, 0.f, 0.f, 0.16f * Colour.A));
			Edge.BlendMode = SE_BLEND_Translucent;
			Canvas->DrawItem(Edge);
		}
	}
	FCanvasTextItem Item(FVector2D(Left, Top), FText::FromString(Text), Info, Colour);
	Item.BlendMode = SE_BLEND_Translucent;
	Canvas->DrawItem(Item);
}
