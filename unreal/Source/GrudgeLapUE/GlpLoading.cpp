#include "CoreMinimal.h"

/**
 * What the player looks at while the game starts (0.92, the owner's U3). A packaged start takes some fifteen seconds:
 * the engine, NVIDIA's library and the level. Until 0.91 the window stood empty for most of them. The picture is the
 * game's own (unreal/Pictures/start.jpg, which tools/package.ps1 puts beside the game's content), over it the name, the
 * keys and a line that fills as the last start on this computer did.
 *
 * The packaged game alone: the editor has its own start, and its module loads too late to be asked. The engine shows the
 * picture from a thread of its own (the movie player), so it moves while the game thread loads.
 */
#if !WITH_EDITOR

#include "Brushes/SlateDynamicImageBrush.h"
#include "Engine/TextureRenderTarget2D.h"
#include "Containers/Ticker.h"
#include "Fonts/FontMeasure.h"
#include "Framework/Application/SlateApplication.h"
#include "GlpInstance.h"
#include "ImageUtils.h"
#include "Misc/CommandLine.h"
#include "Misc/DelayedAutoRegister.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "MoviePlayer.h"
#include "Rendering/DrawElements.h"
#include "Slate/WidgetRenderer.h"
#include "Styling/CoreStyle.h"
#include "UObject/UObjectGlobals.h"
#include "Widgets/SLeafWidget.h"

DEFINE_LOG_CATEGORY_STATIC(LogGlpLoading, Log, All);

namespace
{
	/** Where the last start's length is kept, in seconds. */
	FString LengthFile()
	{
		return FPaths::Combine(GlpInstance::DataDir(), TEXT("start.txt"));
	}

	class SGlpStart : public SLeafWidget
	{
	public:
		SLATE_BEGIN_ARGS(SGlpStart) {}
		SLATE_END_ARGS()

		void Construct(const FArguments&)
		{
			const FString File = FPaths::ConvertRelativePathToFull(FPaths::Combine(FPaths::ProjectContentDir(), TEXT("Splash/start.jpg")));
			if (FPaths::FileExists(File))
			{
				Picture = MakeShared<FSlateDynamicImageBrush>(FName(*File), FVector2D(1920.0, 1080.0));
			}
			FString Kept;
			if (FFileHelper::LoadFileToString(Kept, *LengthFile()))
			{
				Length = FMath::Clamp(FCString::Atod(*Kept), 4.0, 90.0);
			}
		}

		virtual FVector2D ComputeDesiredSize(float) const override
		{
			return FVector2D(1920.0, 1080.0);
		}

		virtual int32 OnPaint(const FPaintArgs&, const FGeometry& Geometry, const FSlateRect&, FSlateWindowElementList& Out, int32 Layer, const FWidgetStyle&, bool) const override
		{
			const FVector2f Size(Geometry.GetLocalSize());
			const float Unit = FMath::Min(Size.X / 1920.f, Size.Y / 1080.f);   // by the height alone the lines of type ran into each other in a tall window
			const FSlateBrush* White = FCoreStyle::Get().GetBrush("WhiteBrush");
			auto Box = [&](float X, float Y, float W, float H) { return Geometry.ToPaintGeometry(FVector2f(W, H), FSlateLayoutTransform(FVector2f(X, Y))); };
			FSlateDrawElement::MakeBox(Out, Layer, Box(0.f, 0.f, Size.X, Size.Y), White, ESlateDrawEffect::None, FLinearColor(0.004f, 0.005f, 0.007f));
			if (Picture)
			{
				// The whole window is filled; what a wider or a narrower window does not show is cut from both sides alike.
				const float Scale = FMath::Max(Size.X / 1920.f, Size.Y / 1080.f);
				const FVector2f Drawn(1920.f * Scale, 1080.f * Scale);
				FSlateDrawElement::MakeBox(Out, Layer + 1, Box((Size.X - Drawn.X) * 0.5f, (Size.Y - Drawn.Y) * 0.5f, Drawn.X, Drawn.Y), Picture.Get());
			}
			// Darker towards the foot, where the letters stand.
			const float Shade = 300.f * Unit;
			TArray<FSlateGradientStop> Stops;
			Stops.Emplace(FVector2f(0.f, 0.f), FLinearColor(0.f, 0.f, 0.f, 0.f));
			Stops.Emplace(FVector2f(0.f, Shade), FLinearColor(0.f, 0.f, 0.f, 0.78f));
			FSlateDrawElement::MakeGradient(Out, Layer + 2, Box(0.f, Size.Y - Shade, Size.X, Shade), Stops, Orient_Horizontal);

			FSlateFontInfo Name = FCoreStyle::GetDefaultFontStyle("Bold", FMath::Max(8, FMath::RoundToInt(38.f * Unit)));
			Name.LetterSpacing = 160;
			FSlateDrawElement::MakeText(Out, Layer + 3, Box(64.f * Unit, Size.Y - 128.f * Unit, Size.X, 64.f * Unit), FString(TEXT("GRUDGELAP")), Name, ESlateDrawEffect::None, FLinearColor::White);
			const FSlateFontInfo Small = FCoreStyle::GetDefaultFontStyle("Regular", FMath::Max(6, FMath::RoundToInt(12.f * Unit)));
			const FString Keys(TEXT("arrows or WASD drive     E and Q change gear     C changes the view     ESC opens the menu"));
			const FVector2f Wide(FSlateApplication::Get().GetRenderer()->GetFontMeasureService()->Measure(Keys, Small));
			FSlateDrawElement::MakeText(Out, Layer + 3, Box(Size.X - Wide.X - 64.f * Unit, Size.Y - 96.f * Unit, Wide.X + 8.f, 32.f * Unit), Keys, Small, ESlateDrawEffect::None,
				FLinearColor(0.80f, 0.80f, 0.80f));
			// The engine's and NVIDIA's credits, as on the title: their licences ask for them on a product's splash screens too (THIRD_PARTY.md).
			const FString Marks(TEXT("Made with the Unreal(R) Engine     NVIDIA DLSS on NVIDIA RTX graphics cards"));
			const FVector2f MarksWide(FSlateApplication::Get().GetRenderer()->GetFontMeasureService()->Measure(Marks, Small));
			FSlateDrawElement::MakeText(Out, Layer + 3, Box(Size.X - MarksWide.X - 64.f * Unit, Size.Y - 122.f * Unit, MarksWide.X + 8.f, 32.f * Unit), Marks, Small, ESlateDrawEffect::None,
				FLinearColor(0.50f, 0.50f, 0.50f));

			// The line: as far as this start has come if it takes as long as the last one; it waits short of the end.
			const double Gone = FPlatformTime::Seconds() - GStartTime;
			const float Done = static_cast<float>(FMath::Min(Gone / Length, 1.0 - 0.04 * FMath::Exp(-FMath::Max(0.0, Gone / Length - 0.96))));
			const float Full = Size.X - 128.f * Unit;
			const float Y = Size.Y - 44.f * Unit;
			const float Thick = FMath::Max(2.f, 3.f * Unit);
			FSlateDrawElement::MakeBox(Out, Layer + 3, Box(64.f * Unit, Y, Full, Thick), White, ESlateDrawEffect::None, FLinearColor(1.f, 1.f, 1.f, 0.18f));
			FSlateDrawElement::MakeBox(Out, Layer + 4, Box(64.f * Unit, Y, Full * FMath::Clamp(Done, 0.f, 0.99f), Thick), White, ESlateDrawEffect::None, FLinearColor(1.f, 0.69f, 0.07f));
			return Layer + 4;
		}

	private:
		TSharedPtr<FSlateDynamicImageBrush> Picture;
		double Length = 16.0;
	};

	/** For checks: -GlpLoadingPicture=<file.png> writes the start's picture, as the player sees it, from the running game. */
	void Draw(const FString& File)
	{
		const TSharedRef<SWidget> Widget = SNew(SGlpStart);
		FWidgetRenderer Renderer(true);
		UTextureRenderTarget2D* Target = Renderer.DrawWidget(Widget, FVector2D(1920.0, 1080.0));
		FlushRenderingCommands();
		FImage Image;
		const bool bRead = Target && FImageUtils::GetRenderTargetImage(Target, Image);
		Image.GammaSpace = EGammaSpace::sRGB;   // drawn with the screen's curve already: taken for linear, the check was washed out where the player's picture is not
		const bool bSaved = bRead && FImageUtils::SaveImageAutoFormat(*File, Image);
		UE_LOG(LogGlpLoading, Log, TEXT("the start's picture %s: %s"), bSaved ? TEXT("written") : TEXT("NOT written"), *File);
	}

	/** After the object system and before the engine asks for a screen to load behind. */
	FDelayedAutoRegisterHelper GLoading(EDelayedRegisterRunPhase::ObjectSystemReady, []
	{
		if (!IsMoviePlayerEnabled() || FParse::Param(FCommandLine::Get(), TEXT("GlpNoLoading")))
		{
			return;
		}
		FLoadingScreenAttributes Screen;
		Screen.bAutoCompleteWhenLoadingCompletes = true;
		Screen.bMoviesAreSkippable = false;
		Screen.WidgetLoadingScreen = SNew(SGlpStart);
		GetMoviePlayer()->SetupLoadingScreen(Screen);
		static bool bFirst = true;
		FCoreUObjectDelegates::PostLoadMapWithWorld.AddLambda([](UWorld*)
		{
			if (!bFirst)
			{
				return;
			}
			bFirst = false;
			const double Took = FPlatformTime::Seconds() - GStartTime;
			UE_LOG(LogGlpLoading, Log, TEXT("the level stands %.1f s after the start"), Took);
			FFileHelper::SaveStringToFile(FString::Printf(TEXT("%.1f\n"), Took), *LengthFile());
			FString File;
			if (FParse::Value(FCommandLine::Get(), TEXT("GlpLoadingPicture="), File))
			{
				FTSTicker::GetCoreTicker().AddTicker(FTickerDelegate::CreateLambda([File](float) { Draw(File); return false; }), 3.f);
			}
		});
	});
}

#endif
