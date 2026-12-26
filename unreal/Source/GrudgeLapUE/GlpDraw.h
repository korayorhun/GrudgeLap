#pragma once

#include "CoreMinimal.h"

class UCanvas;
class UFont;

/**
 * Canvas drawing with the conventions of Godot's CanvasItem, which the HUD and the instrument panel were written
 * against (Hud.cs, InstrumentCluster.cs), so their numbers carry over unchanged: colours given as sRGB
 * components, text placed by its baseline inside a box of a given width, font sizes in pixels, and everything
 * in a virtual canvas that Scale maps onto the real one (Godot's "canvas_items" stretch of a 1600 x 900 layout).
 */
struct FGlpPainter
{
	enum class EAlign : uint8
	{
		Left,
		Centre,
		Right,
	};

	/** Origin: where the virtual canvas begins on the real one, in its pixels. */
	FGlpPainter(UCanvas* InCanvas, float InScale, const FVector2D& InOrigin = FVector2D::ZeroVector);

	/** A colour as Godot writes it (sRGB components), as the linear colour the canvas expects. */
	static FLinearColor Srgb(float R, float G, float B, float A = 1.f);

	void Rect(float X, float Y, float W, float H, const FLinearColor& Colour) const;
	void Frame(float X, float Y, float W, float H, const FLinearColor& Colour, float Thickness) const;
	void Line(const FVector2D& A, const FVector2D& B, const FLinearColor& Colour, float Thickness) const;
	void Circle(const FVector2D& Centre, float Radius, const FLinearColor& Colour) const;
	/** A band of the given width along the circle of Radius, from angle From to To (radians, clockwise from +x as on screen). */
	void Arc(const FVector2D& Centre, float Radius, float From, float To, int32 Segments, const FLinearColor& Colour, float Width) const;
	void Triangle(const FVector2D& A, const FVector2D& B, const FVector2D& C, const FLinearColor& Colour) const;
	/** A convex shape, its edge faded over a pixel: the canvas smooths nothing by itself, and thin things drawn over the picture stood in steps beside the smooth type. */
	void Convex(TConstArrayView<FVector2D> Corners, const FLinearColor& Colour) const;
	/**
	 * A rectangle shaded by a function of the place in it (0.79, the colour picker's square and its bar of hues): Colour
	 * is asked at the corners of Columns x Rows cells (across and down, each 0 to 1) and the canvas runs between them.
	 */
	void Shade(float X, float Y, float W, float H, int32 Columns, int32 Rows, TFunctionRef<FLinearColor(float Across, float Down)> Colour) const;
	/** A texture stretched over the rectangle. */
	void Texture(class UTexture* Texture, float X, float Y, float W, float H) const;

	/**
	 * Text with its baseline at Y, aligned inside [X, X + Width] (Godot's DrawString). Width <= 0 places it from X
	 * whatever the alignment. Size is the font size in pixels.
	 */
	/** bShadow: a soft dark edge under the type, for what stands on the picture itself without a plate (0.90). */
	void Text(const FString& Text, float X, float Y, EAlign Align, float Width, float Size, const FLinearColor& Colour, bool bShadow = false) const;
	/** How wide Text draws the text at this size, on the virtual canvas. */
	float TextWidth(const FString& Text, float Size) const;

	/** The virtual canvas: the real one divided by Scale. */
	FVector2D Size() const;

	/** Another painter on the same canvas, whose origin stands at (X, Y) of this one and whose unit is Share of this one's. */
	FGlpPainter Inset(float X, float Y, float Share) const { return FGlpPainter(Canvas, Scale * Share, Map(FVector2D(X, Y))); }

private:
	FVector2D Map(const FVector2D& P) const { return Origin + P * Scale; }

	UCanvas* Canvas;
	float Scale;
	FVector2D Origin;
	const UFont* Font;
};
