#pragma once

#include "CoreMinimal.h"

/** How many pictures the screen gets for each one the game draws (0.92). */
enum class EGlpFrameGen : uint8
{
	Off,
	Twice,
	Thrice,
	Fourfold,
	Auto,
};

/** What keeps a mode the card has from running (0.92). */
enum class EGlpFrameGenBar : uint8
{
	None,
	NextStart,   // NVIDIA's libraries are not loaded
	Windows,     // hardware GPU scheduling is off
	Driver,
};

/**
 * NVIDIA DLSS Frame Generation and Reflex (0.92), through NVIDIA's Streamline plugins (README step 4). Between two pictures
 * the game draws, the card makes one to three more out of their movement and puts them all on the screen at even times. The
 * game itself goes on at the rate of the drawn ones: what moves gets smooth, but the car answers the keys no sooner. Reflex
 * holds down the delay this costs, by starting each picture as late as the card allows.
 *
 * NVIDIA's libraries take 6 to 9 seconds of the game's start and call the driver's updater there, whatever they are told
 * (the owner's rule: nothing is fetched unless the player asks). So they are loaded only in a game whose player has chosen a
 * mode: a choice counts from the next start, and Reflex comes with it. Until then the menu goes by the card's number.
 *
 * Pictures are generated only while the road moves. Behind the menu, in the showroom, on the title and under the table of
 * scores there is nothing to smooth, and NVIDIA asks for it to be off there, while a level loads and while the window
 * changes its size. Without the plugins, on an older or another maker's card the game has nothing to offer and runs as it
 * did before. Everything here is the game thread's.
 */
class FGlpFrameGen
{
public:
	static constexpr int32 Count = 5;
	/** The most pictures a second the game draws for a screen (AGlpGame::ApplyFrameCap). */
	static constexpr float MostDrawn = 90.f;

	/** The mode's name in the menu; in lower case the settings file's and -GlpFrameGen='s. */
	static const TCHAR* Name(EGlpFrameGen Mode);
	/** The mode of that name, or Fallback. */
	static EGlpFrameGen Named(const FString& Text, EGlpFrameGen Fallback);
	/** The pictures on the screen for each drawn one; for AUTO the two it has whenever it generates at all. */
	static int32 Pictures(EGlpFrameGen Mode);
	/** The pictures a second to draw for a screen of this refresh rate: with the generated ones an even fraction of what it shows. */
	static int32 DrawnCap(float Refresh, EGlpFrameGen Mode);

	/** The modes a card has by its maker's and its own number, a bit for each. */
	static uint8 CardModes(uint32 Vendor, uint32 Device);
	/** Whether this start is to load NVIDIA's libraries: a mode in the settings' text, or in the command line, which goes before it. */
	static bool Wanted(const TCHAR* Switches, const FString& Settings);
	/** Asks the card, its driver and Windows, once at the game's start, and puts Reflex on. -GlpNoFG leaves both out of a run. */
	void Probe();
	/** The player's choice, as the settings keep it: a mode this card does not have stays there for the card that has it. */
	void Choose(EGlpFrameGen Mode);
	EGlpFrameGen Chosen() const { return Choice; }
	/** The next mode this card has, or the one before. */
	void Step(int32 Direction);
	/** What the choice comes to on this card: the nearest mode it has under a fixed one it has not. */
	EGlpFrameGen Nearest() const;
	/** The mode for the road: none while something stands in the way. */
	EGlpFrameGen InForce() const { return Bar == EGlpFrameGenBar::None ? Nearest() : EGlpFrameGen::Off; }

	/** The menu has a line for it: the card can do it, even if something stands in the way. */
	bool HasLine() const { return Offered > 1; }
	FString Line() const;
	/** What the player can do about what stands in the way of the chosen mode; nothing otherwise. */
	FString Advice() const;

	/**
	 * Once a frame. bRoad: the road is on the screen and moves, in a window that has the keyboard and keeps its size.
	 * Refresh is the screen's rate, Now a clock in seconds.
	 */
	void Tick(bool bRoad, float Refresh, double Now);
	/** Nothing is generated for this many seconds of the road: a new credit's first pictures, a window that has changed. */
	void Hold(double Seconds);
	/** The mode the card runs in on this frame. */
	EGlpFrameGen Running() const { return Asked; }
	/** How many pictures the screen got for the last drawn one, as the card counts them; 1 when none are generated. */
	int32 Shown() const;
	/** The game ends: the plugin's switch goes back to off. */
	void Close();

	/** -GlpFrameGenTour=<seconds>: every mode the card has in turn for so long, between two stretches without, each with its rates in the log. */
	void Tour(double Seconds) { TourSeconds = Seconds; }

	static int32 SelfTest(TArray<FString>& Failures);

private:
	/** The mode for this frame, and the wait before it. */
	EGlpFrameGen Due(bool bRoad, float Refresh, double Now);
	void Ask(EGlpFrameGen Mode, double Now);
	void Report(double Now) const;
	bool Has(EGlpFrameGen Mode) const { return (Offered >> static_cast<int32>(Mode) & 1) != 0; }

	uint8 Offered = 1;               // a bit for each mode the card has; OFF always
	EGlpFrameGenBar Bar = EGlpFrameGenBar::None;
	EGlpFrameGen Choice = EGlpFrameGen::Off;
	EGlpFrameGen Asked = EGlpFrameGen::Off;
	double RoadSince = -1.0;         // since when the road has been on the screen; negative when it is not
	double Held = 0.0;               // seconds asked for by Hold, over the usual wait
	double CountFrom = 0.0;          // the running mode's rates, for the log: from when, and what was drawn and shown since
	int32 Drawn = 0;
	int32 OnScreen = 0;
	double TourSeconds = 0.0;
	double TourNext = 0.0;
	int32 TourStop = -1;
};
