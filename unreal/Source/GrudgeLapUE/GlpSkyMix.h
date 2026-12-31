#pragma once

#include "CoreMinimal.h"
#include "Async/Future.h"
#include "Engine/StaticMeshActor.h"
#include "Engine/Texture2D.h"
#include "Engine/TextureCube.h"
#include "Engine/TextureRenderTarget2D.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "UObject/StrongObjectPtr.h"

/**
 * The sky of a day that passes (0.101): a dome of its own, whose picture the graphics card paints from two of the photographs.
 *
 * The level has a dome for every photograph (Scripts/world/dress.py, sky) and shows one of them; that is enough for an hour that stands still. Here one photograph goes over into the next while the sun
 * moves: both are drawn into one picture, each in its share, turned so that their suns stand at the same place in it, and raised or lowered by the few degrees between the sun's height now and the one it
 * had when the photograph was taken. The dome then turns with the sun. The level's domes are left as they are.
 *
 * Four photographs of the twilight belong to no hour of the level: they are files beside the content (Content/TimeOfDay, Scripts/world/sky_clock.py). Without them the sunrise's and the dusk's stand in.
 */
class FGlpSkyMix
{
public:
	~FGlpSkyMix();

	/** Reads what the level's domes say of themselves. False: a level without photographs. */
	bool Find(UWorld* World);

	/** What a moment asks of the sky. */
	struct FAsked
	{
		const TCHAR* From = nullptr;
		const TCHAR* To = nullptr;
		float Share = 0.f;
		/** How bright each is, times what its dome in the level has (a deck fades, the day's clouds have the sun's light). */
		FLinearColor FromGain = FLinearColor::White;
		FLinearColor ToGain = FLinearColor::White;
		/** Degrees: the sun and the moon. */
		double SunUp = 0.0;
		double SunBearing = 0.0;
		double MoonUp = 0.0;
		double MoonBearing = 0.0;
		/** Which of the clear day's photographs. */
		int32 Turn = 0;
	};
	/** The sky as asked for; at once, or a part of the picture every frame. */
	void Show(UWorld* World, const FAsked& Asked, bool bAtOnce);
	/** For what comes next: its photograph is brought into the card's memory while there is time. */
	void Prepare(const TCHAR* Name, int32 Turn);
	/** The dome out of sight and the memory given back. */
	void Hide();

	/** How much of the picture is the day's clouds, between which the engine's own sky is seen. */
	float OpenSky() const { return Open; }
	/** What the clouds ask of the sky's light on the land (a dome's tag GLP.SkyFill). */
	const FLinearColor& Fill() const { return FillNow; }
	/** The light at the photograph's horizon, and that of all of it, cd/m2. */
	const FLinearColor& Haze() const { return HazeNow; }
	const FLinearColor& Mean() const { return MeanNow; }
	/** The light round the horizon as a cube for the fog, the times it takes, and the angle it has to be turned by. Null without one. */
	UTextureCube* Round() const { return RoundCube.Get(); }
	const FLinearColor& RoundWhite() const { return WhiteNow; }
	double RoundAngle() const { return -Yaw; }
	/** Degrees a second it goes on from there: a photograph that hangs alone drifts as it does in the level. */
	double RoundDrift() const { return Hanging ? Hanging->Drift : 0.0; }
	/** Which of the three fields of cloud shadows the day's clouds lay on the land. */
	const FLinearColor& Shadows() const { return ShadowsNow; }

	/**
	 * The light of a photographed sky round its horizon as the cube the height fog looks its colour up in (ApplyWeather's too): for some heights in degrees (a dome's tags GLP.SkyRound<height>) red, green
	 * and blue of each step from the picture's left side on, the dome turned to zero. Below the lowest and above the highest it goes on as it is there. Again: a cube to be filled anew.
	 */
	static UTextureCube* CubeOf(const TSortedMap<double, TArray<double>>& Round, bool bMirrored, UTextureCube* Again = nullptr);

private:
	struct FPicture
	{
		FString Name;
		TWeakObjectPtr<UTexture2D> Own;         // the level's
		TStrongObjectPtr<UTexture2D> File;      // or a file's
		TFuture<TArray<uint8>> Bytes;           // while it is being read
		bool bClouds = false;                   // the day's clouds, with a cover in the alpha; otherwise a whole sky
		bool bMoon = false;                     // what shines in it is the moon
		bool bFollows = false;                  // it is raised and lowered after its sun
		double SunAt = 0.6;                     // where its sun stands: the share of its width from the left
		double SunUp = 0.0;                     // and degrees up
		double Drift = 0.0;                     // degrees a second its clouds move (dress.py, SKIES)
		float Form = 1.f;
		FLinearColor White = FLinearColor::White;   // cd/m2 of its unit
		FLinearColor Haze = FLinearColor::Black;
		FLinearColor Mean = FLinearColor::Black;
		FLinearColor Fill = FLinearColor::White;
		FLinearColor Shadows = FLinearColor(1.f, 0.f, 0.f);
		TSortedMap<double, TArray<double>> Round;

		UTexture2D* Picture() const { return Own.IsValid() ? Own.Get() : File.Get(); }
		bool IsWhole() const;
	};
	FPicture* Of(const TCHAR* Name, int32 Turn);
	/** A file's photograph: read in the background, and made a texture of when it is wanted. */
	void Read(FPicture& Picture);
	void Take(FPicture& Picture);
	void Hold(const FPicture* First, const FPicture* Second, const FPicture* Third);
	/** How far a photograph is raised so that its sun stands where the sun is. */
	static double Raised(const FPicture& Picture, const FAsked& Asked);

	/** What the canvas is painted from. */
	struct FState
	{
		const FPicture* From = nullptr;
		const FPicture* To = nullptr;
		float Share = 0.f;
		double FromRaised = 0.0;
		double ToRaised = 0.0;
		double Moon = 0.0;   // from the sun round to the moon, a share of the circle
		/** How far each has drifted since the program began, the same. */
		double FromDrifted = 0.0;
		double ToDrifted = 0.0;
		bool Same(const FState& Other) const;
	};
	void Paint(UWorld* World, const FState& State, int32 FirstRow, int32 Rows);
	void MixRound(const FState& State);

	TArray<TUniquePtr<FPicture>> Pictures;
	TArray<FString> Days;                              // the clear day's, in turn
	TWeakObjectPtr<AStaticMeshActor> Dome;
	TStrongObjectPtr<UMaterialInstanceDynamic> Shown;
	TStrongObjectPtr<UTextureRenderTarget2D> Canvas;
	FState Painting;                                   // what the rows are being painted from
	int32 NextRow = -1;                                // to be painted; below zero the canvas is done
	bool bCanvasWhole = false;                         // it has been painted from top to bottom since it is in use
	const FPicture* Hanging = nullptr;                 // the photograph on the dome, or null: the canvas
	const FPicture* Next = nullptr;                    // prepared
	const FPicture* Held[3] = {};

	TStrongObjectPtr<UTextureCube> Cubes[3];
	TStrongObjectPtr<UTextureCube> RoundCube;
	FState RoundOf;
	bool bRoundAlone = false;                          // the light round one photograph that hangs alone

	double Yaw = 0.0;
	float Open = 0.f;
	FLinearColor WhiteNow = FLinearColor::White, HazeNow = FLinearColor::Black, MeanNow = FLinearColor::Black, FillNow = FLinearColor::White, ShadowsNow = FLinearColor(1.f, 0.f, 0.f);
};
