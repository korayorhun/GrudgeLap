#pragma once

#include "CoreMinimal.h"
#include "Async/Future.h"
#include "UObject/StrongObjectPtr.h"
#include "GameFramework/Actor.h"
#include "GlpCamera.h"
#include "GlpCarView.h"
#include "GlpCockpits.h"
#include "GlpDaylight.h"
#include "GlpInput.h"
#include "GlpLook.h"
#include "GlpMenu.h"
#include "GlpPaint.h"
#include "GlpScores.h"
#include "GlpShowroom.h"
#include "GlpStills.h"
#include "GlpUpdate.h"
#include "GlpWindscreen.h"
#include "grudgelap_physics.h"
#include "GlpGame.generated.h"

class FGlpLibrary;
class UCameraComponent;
class UGlpAudio;
class UGlpInstruments;
class UMaterialInterface;
class USceneCaptureComponent2D;
class UStaticMeshComponent;
class UMaterialInstanceDynamic;

/**
 * The game, as Bootstrap.cs runs it in Godot: a race session of the simulation core stepped every frame with
 * the keyboard (or the attract-mode driver), the title screen's choices, the cars, the ghost and the train moved
 * to the result, the camera, the sound and the HUD fed from it, the best lap and the player's choices kept.
 *
 * Scripts/build_scene.py places one in the level and tags what it moves (see FGlpCarView). Command line for
 * automated runs: -GlpAttract (the scripted driver drives), -GlpView=cockpit|chase|film, -GlpNoTraffic, -GlpTraffic=none|light|normal|heavy|rush (0.102), -GlpKeys=... (see
 * FGlpInput), -GlpShots=3+8+15 (screenshots that many seconds into the drive, in Saved/Screenshots/Glp),
 * -GlpQuitAfter=12, -GlpTitleShots (both clocks run from the start instead, to photograph the title screen) and
 * -GlpSaveBest (an attract-mode lap may become the saved best lap, for a ghost to test against); -GlpAuto gives
 * the attract-mode driver the automatic gearbox and -GlpSpeedRoute the speed route (past the level crossing); with
 * -GlpKeys the scripted keys nudge its steering and hold its brake. -GlpLight=day|sunrise|dusk|night|random fixes the
 * hour (0.77), -GlpClock=<HH:MM or hours> one by the clock and -GlpPace=<times> lets the time pass (0.101, GlpClock.cpp); -GlpNoMegaLights keeps the night's lamps on the classic lighting path; -GlpCamera=x,y,z,tx,ty,tz[,fov]
 * (simulation metres, a vertical field of view) and -GlpOrbit=yaw,pitch,distance (on the car: 0 from behind, 90 from
 * its right) hold the camera as the Godot version's --camera= and --orbit= do, so the two can be shot alike.
 *
 * The driver's seat (0.78): -GlpFov=<degrees upright> and -GlpDrop=<m> for every car, -GlpCockpit=<FGlpCockpit::Read's
 * text> for the car driven and -GlpCockpits=<file> for each car try a seat without building the module;
 * -GlpTour[=seconds] photographs each car to drive in turn after that many seconds of its credit (Saved/Screenshots/Glp/
 * tour_<index>_<view>.png) and quits, -GlpTourCars=1+8 only those; -GlpLocal=<shadow>,<highlight>[,<detail>[,<blend>]] and
 * -GlpCabinEv=<stops>, -GlpCabinFill=<share> set the seat's local exposure, its extra exposure and its fill.
 * -GlpDropTune=<file>[;<file>...] drops music files onto the title's window one after the other, as the player would (0.94).
 *
 * The menu, the upscaler and the updater (0.78): -GlpFrameGen=off|2x|3x|4x|auto generates pictures for a run (0.92), -GlpNoFG leaves NVIDIA's frame generation and Reflex out of it and -GlpFrameGenTour=<seconds> shows each mode for so long; -GlpRefresh=<Hz> holds the frame rate as for such a screen, -GlpFocus as if the window had the keyboard; -GlpUpscaling=off|native|quality|balanced|performance|ultra sets the
 * upscaler's mode for a run; -GlpData=<folder> names the folder the settings, scores and best laps are kept in (a
 * check's own, so that it leaves the player's alone), -GlpImport and -GlpGodotData=<folder> try the take-over of the
 * earlier versions' files (GlpInstance::Import), -GlpUpdateRoot=<folder> lets the editor's build run the updater
 * (FGlpUpdate). The scripted keys reach the menu: -GlpKeys=2:Escape,3:Down,3.5:Enter.
 *
 * The showroom and the paints (0.79; on the title screen Down opens it, in the menu the CAR line): -GlpShowroom[=<catalogue
 * index>] opens the showroom at the start, -GlpTurn=<degrees> holds its camera at that bearing round the car (0 ahead of the nose, 90 on the driver's side),
 * -GlpShowroomPaint=<paint> chooses a paint there (a preset's name or number, or "#RRGGBB:finish", which opens the
 * colour picker on it), and -GlpPaint=<paint> puts the driven car in a paint for this run without keeping it. The
 * scripted keys and the scripted mouse (-GlpMouse, with :down and :up for a drag) reach the showroom too.
 * -GlpSelfTest runs the paints', the showroom's and the windscreen's own checks (GlpPaint::SelfTest, FGlpShowroom::SelfTest, GlpWindscreen::SelfTest), logs "self test: N checks, M failed" and quits with 0 when all held.
 *
 * The windscreen from the seat (0.80, SyncWindscreen): -GlpWindscreen=0 leaves the glass clear, for comparisons;
 * -GlpWindscreen=<film>,<lens>,<check> tries the water film's strength (0.55) and the drops' lens (2.2), and with a
 * check draws that instead of the picture (1 the glass found, 2 its side windows, 3 a grid of 10 cm on the glass with
 * the wipers' pivots and reach, 4 the glass alone, white on black, for measuring how still its edge stands).
 */
UCLASS()
class GRUDGELAPUE_API AGlpGame : public AActor
{
	GENERATED_BODY()

public:
	AGlpGame();
	virtual void Tick(float DeltaSeconds) override;

	/** M_Ghost: the see-through material of the best lap's ghost. */
	UPROPERTY(EditAnywhere, Category = "GrudgeLap")
	TSoftObjectPtr<UMaterialInterface> GhostMaterial;

	/** M_Instruments: the binnacle face, drawn from the instrument panel's render target. */
	UPROPERTY(EditAnywhere, Category = "GrudgeLap")
	TSoftObjectPtr<UMaterialInterface> InstrumentsMaterial;

	/** M_MirrorView: the rear-view mirror's glass, showing what the camera behind sees. */
	UPROPERTY(EditAnywhere, Category = "GrudgeLap")
	TSoftObjectPtr<UMaterialInterface> MirrorMaterial;

	/** M_SkidMark: the tyre marks' strips, darkening the road beneath them (0.76). */
	UPROPERTY(EditAnywhere, Category = "GrudgeLap")
	TSoftObjectPtr<UMaterialInterface> SkidMaterial;

	/** M_Puff: the wheels' dust, tyre smoke and spray, soft lit puffs turned to the camera (0.76). */
	UPROPERTY(EditAnywhere, Category = "GrudgeLap")
	TSoftObjectPtr<UMaterialInterface> PuffMaterial;

	/**
	 * M_Rain: the rain's streaks, lit, faint, gone near the eye. A soft reference so that the packaged game cooks it:
	 * loaded by its path alone it was left out of the 0.75 package, which showed no rain.
	 */
	UPROPERTY(EditAnywhere, Category = "GrudgeLap")
	TSoftObjectPtr<UMaterialInterface> RainMaterial;

	/** M_LampGlow (0.77): a lit lamp's glow, a small card turned to the camera in the lamp's real brightness. */
	UPROPERTY(EditAnywhere, Category = "GrudgeLap")
	TSoftObjectPtr<UMaterialInterface> LampGlowMaterial;

	/** IES_LowBeam (0.77): the low beam's light profile, a flat cut-off on the oncoming side stepping up over the verge. */
	UPROPERTY(EditAnywhere, Category = "GrudgeLap")
	TSoftObjectPtr<class UTextureLightProfile> LowBeamProfile;

	/** M_NightStars (0.77): the stars, a post-process material added to the look on a clear night. */
	UPROPERTY(EditAnywhere, Category = "GrudgeLap")
	TSoftObjectPtr<UMaterialInterface> NightSkyMaterial;

	/**
	 * M_GlassInside (0.78): what the player's windows wear from the driver's seat. The level's glass is a car's glass
	 * seen from the road: tinted, with the full reflection of a pane. From the seat, under an exposure held for the
	 * open road, it took half the road's light on its way through a raked windscreen and laid the dashboard's
	 * reflection over the rest (the owner's report of 14 November 2026); this one lets nearly all of it through and
	 * reflects about a sixth as much, as the eye behind a windscreen, adapted and focused far ahead, sees it.
	 */
	UPROPERTY(EditAnywhere, Category = "GrudgeLap")
	TSoftObjectPtr<UMaterialInterface> InsideGlassMaterial;

	/**
	 * M_Windscreen (0.80): what the weather puts on the glass before the driver, a post-process material on the
	 * player's own camera in the seat's view: the rain's drops, the wipers and the film of water between their sweeps,
	 * and on a dry day the dust's haze with the sun ahead (SyncWindscreen).
	 */
	UPROPERTY(EditAnywhere, Category = "GrudgeLap")
	TSoftObjectPtr<UMaterialInterface> WindscreenMaterial;

	/**
	 * M_Pane (0.80): what the unseen copies of the player's panes wear to write the glass into the custom depth
	 * (FGlpCarView::MarkGlass), from which M_Windscreen knows where the glass is. Opaque and two-sided: a pane is seen
	 * from its inner side.
	 */
	UPROPERTY(EditAnywhere, Category = "GrudgeLap")
	TSoftObjectPtr<UMaterialInterface> GlassPaneMaterial;

	// What the HUD shows.
	bool HasSession() const { return Session != 0; }
	const glp_state& State() const { return Current; }
	const glp_car_spec& Spec() const { return CarSpec; }
	const FString& Message() const { return MessageText; }
	const FString& CarName() const { return CarNameText; }
	int32 Gearbox() const { return Transmission; }
	/** The player's weather choice for the title screen (H steps it). */
	const TCHAR* WeatherName() const
	{
		static const TCHAR* Names[] = { TEXT("CLEAR"), TEXT("OVERCAST"), TEXT("WET ROAD"), TEXT("RAIN"), TEXT("RANDOM") };
		return Names[FMath::Clamp(WeatherChoice, 0, 4)];
	}
	/** The player's hour for the title screen (L steps it, 0.77): RANDOM stays RANDOM; -GlpLight shows its own. One by the clock (0.101) is its figures. */
	FString LightName() const;
	/** How the time passes, as the menu has it (0.101); empty while it stands still. */
	FString PaceName() const;
	/** The clock over the valley, "14:25", while an hour by the clock was chosen or the time passes (0.101); empty otherwise. */
	FString ClockText() const;
	/** glp.Day: the light of the whole day in the log, for tuning. */
	void TellDay() const;
	/** The credit's hour; of a day that passes, the one it is nearest to. */
	EGlpHour CurrentHour() const { return Hour; }
	/** The lamps are lit, dusk to dawn (WorldBuilder.LampsLit): the cars' beams, the train's lamp, the yards'. */
	bool LampsLit() const { return Moment.bLamps; }
	bool InCockpit() const;
	/**
	 * The title's picture (0.93): the chosen car from outside on the showroom's spot, as a photographer would stand to it, beside the type. Not for a run that has a camera or a drive of its own, nor for
	 * the seconds in which the title shows the view that C has chosen.
	 */
	bool OnStage() const;
	/** 0 to 1: how dark the title's picture is while one place of its camera gives way to the next. */
	float StageDip() const { return StageDark; }
	/** The crash, for the HUD: the damage gauge, a knock's red edge, the cuts to and from the replay. */
	const class FGlpCrash* CrashSeen() const { return Crash.Get(); }
	/** The view the camera key chose (the replay's crane aside). */
	EGlpView View() const { return Rig.View; }
	/** The film view is on screen: the HUD frames it with a film's black bars. */
	bool InFilmView() const;
	const TCHAR* ViewName() const
	{
		return Rig.View == EGlpView::Cockpit ? TEXT("DRIVER'S SEAT") : Rig.View == EGlpView::Chase ? TEXT("BEHIND THE CAR") : TEXT("FILM");
	}
	/** The view's name in file names and the settings: cockpit, chase, film. */
	const TCHAR* ViewTag() const
	{
		return Rig.View == EGlpView::Cockpit ? TEXT("cockpit") : Rig.View == EGlpView::Chase ? TEXT("chase") : TEXT("film");
	}
	bool UsesKmh() const { return bKmh; }
	/** The HUD shows the frame rate under the clock (F6 or the menu; kept with the settings). */
	bool ShowsFrameRate() const { return bFrameRate; }
	/** For some seconds after F12, never within the picture itself. */
	bool PictureTaken() const { const double Since = FPlatformTime::Seconds() - PictureAt; return Since > 0.3 && Since < 5.0; }
	/** How many pictures the screen got for the last one the game drew (0.92): more than one where the card generates some. */
	int32 PicturesShown() const { return FrameGen.Shown(); }
	float DrivingSeconds() const { return DrivingTime; }
	/** Seconds of this run in which the car was under way. */
	float RolledSeconds() const { return RolledTime; }
	float DashOffset() const { return Dash; }
	bool Attract() const { return bAttract; }
	const FGlpScores& HighScores() const { return Scores; }
	const UGlpInstruments* InstrumentPanel() const;
	/** From the seat of a car whose dials show no gear (a cabin of 0.90 with the real car's own instruments). */
	bool WantsGearOnScreen() const;
	/** The Esc menu, for the HUD to draw. */
	const FGlpMenu& Menu() const { return PauseMenu; }
	/** The keys and the pad (0.99): whether the hints name the pad's buttons, and what its axes read. */
	const FGlpInput& Controls() const { return Input; }
	/** The showroom (0.79), for the HUD to draw: its state, and what it prints about the car on show. */
	const FGlpShowroom& Showroom() const { return Room; }
	const FString& ShownName() const { return CarNames.IsValidIndex(Room.Index) ? CarNames[Room.Index] : CarNameText; }
	/** The two lines of the car's facts (glp_car_facts): its layout and its figures. */
	const FString& ShownFacts(int32 Line) const;
	/** The car's place in the line-up, "CAR 3 OF 10"; a car that is not to drive (automation only) has none. */
	FString ShownPlace() const;
	/** The paint the car to drive wears, for the title screen's line. */
	FString PaintName() const { return Paints.Of(CarIndex).Name(); }
	/** The title screen's line about the car to drive (glp_car_facts' third): power, mass, driven wheels, gears. */
	const FString& TitleFacts() const;
	/** A car's place among the cars to drive (from 1) and how many those are; false for a car out of the line-up. */
	bool Place(int32 Car, int32& OutNumber, int32& OutCount) const;
	int32 DrivenCar() const { return CarIndex; }
	/** This copy's version, "0.78.0": the project's (Config/DefaultGame.ini), which tools/release.ps1 stamps. */
	const FString& Version() const { return VersionText; }
	/** The updater's line for the title screen and the HUD's corner; empty when it has nothing to say. */
	FString UpdateNotice() const;
	/** What the first start chose for this graphics card, while the title screen says so (0.92). */
	const FString& PictureNotice() const { return SuitNotice; }
	/** What the title screen says beside M: that the replay's music can be dropped here, or what has become of a dropped file (0.94). */
	FString TuneLine() const;
	/** Where the updater stands (GLP_UPDATE_IDLE .. GLP_UPDATE_FAILED), -1 when this copy does not update itself. */
	int32 UpdatePhase() const { return Updater.Running() ? Updater.Phase() : -1; }

protected:
	virtual void BeginPlay() override;
	virtual void EndPlay(const EEndPlayReason::Type EndPlayReason) override;

private:
	void NewSession();
	void CloseSession(bool bDestroyCopies);
	void BuildGhost();
	bool HandleMenu();
	void HandleGlobalKeys();
	void SyncViews(float DeltaSeconds);
	void SyncTrafficAndTrain(float DeltaSeconds);
	void SyncCows(float DeltaSeconds);
	void UpdateTipping();
	/** The storm's flash and its channel, by the strokes the sound has drawn (GlpStorm.h). After SyncSound. */
	void SyncStorm(float DeltaSeconds);
	TSharedPtr<class FGlpStorm> Storm;
	/** What is seen of a crash and of the knocks before one, and the replay (GlpCrash.h). */
	TSharedPtr<class FGlpCrash> Crash;
	/** What stands beside the road and gives way (GlpRoadside.h). */
	TSharedPtr<class FGlpRoadside> Roadside;
	TSharedPtr<class FGlpBirds> Birds;
	/** The fire's light on the camera's exposure, and what else a crash asks of the picture. After the crash has moved on. */
	void SyncCrash(float DeltaSeconds, const FGlpShot& Shot);
	bool bFireExposed = false;
	/** Hands the sound a frame: the state to be heard, and from where. */
	void SyncSound(const glp_state& State, bool bInside, float DeltaSeconds);
	void MapProps();
	void Automate(float DeltaSeconds);
	void LoadSettings();
	void SaveSettings() const;
	void SaveBestLap();
	bool LoadBestLap();
	void LoadScores();
	void SaveScores() const;
	FString SavedFile(const TCHAR* Name) const;
	FGlpCarView* PlayerCar() const;
	void FitOutCockpit();
	/** What the card and NVIDIA's plugin can do: DLSS, and Ray Reconstruction with it (BeginPlay). */
	void ProbeUpscaler();
	/** The upscaler's mode on the renderer: DLSS and its Ray Reconstruction on an RTX card, TSR's share of the window anywhere else. */
	void ApplyUpscaling();
	/** The next mode this card offers, or the one before. */
	void StepUpscaling(int32 Direction);
	/** The menu's line: "DLSS: QUALITY", or "UPSCALING: TSR QUALITY" on a card without DLSS. */
	FString UpscalingLine() const;
	/** The chosen car's best-lap file in Saved/GrudgeLap (0.74: one per car). */
	FString BestLapFile() const;
	void ShowSideMirrors(bool bInside);
	/** The inner mirror's picture, from the seat: every frame, or every other one where the card has no time to spare (0.98). */
	void TakeMirror(float DeltaSeconds);
	void ApplyFrameCap();
	/** The refresh rate the frame cap goes by: the primary screen's, or -GlpRefresh's. */
	float ScreenRefresh() const;
	/** Frame generation on or off for this frame (0.92), and the change of the window it has to be off for. */
	void StepFrameGen();
	/** The credit's weather (glp_state.weather) on the level: the sun, the fog, the clouds, the exposure, MPC_Weather and the rain. */
	void ApplyWeather();
	/** The day that passes (0.101, GlpClock.cpp). A credit's hour, from the player's choice or the command line's, and whether its clock goes. */
	void BeginClock();
	/** The level's skies for it; false on a level without photographs. */
	bool FindClock();
	/** The menu's new pace in a game under way: from the hour it has, at once. */
	void ChangePace();
	/** A frame of it: the clock goes on while the game is driven, and what has changed is given to the level. */
	void PassTime(float DeltaSeconds);
	/** The clock's moment on the level: the sun or the moon, the sky, the air, the lamps, the exposure. After ApplyWeather, which has found the level's own. */
	void ApplyMoment(bool bAtOnce);
	/** Back to an hour that stands still. */
	void LeaveClock();
	/** The hour in a picture's name: "dusk", or "clock1425". */
	FString HourText() const;
	/** The birds are up: not by night. */
	bool Awake() const { return bByClock ? Moment.SunUp > -4.0 : Hour != EGlpHour::Night; }
	/** What the view asks of the picture (0.78): the seat's local exposure and its share more exposure. */
	void ApplyViewLook();
	/** The camera key: the driver's seat, behind the car, the film view, and round again (or the other way). */
	void StepView(int32 Direction = 1);
	/** The chosen car's seat as corrected: GlpCockpits' own, -GlpCockpits' file over it, -GlpCockpit over both. */
	FGlpCockpit Cockpit() const;

	UPROPERTY(VisibleAnywhere, Category = "GrudgeLap")
	TObjectPtr<UCameraComponent> Camera;

	UPROPERTY(VisibleAnywhere, Category = "GrudgeLap")
	TObjectPtr<UGlpAudio> Audio;

	UPROPERTY()
	TObjectPtr<UGlpInstruments> Instruments;

	/** The needles and the live pictures of the cabins made again for 0.90. */
	TSharedPtr<struct FGlpGauges> Gauges;

	UPROPERTY()
	TObjectPtr<USceneCaptureComponent2D> Mirror;

	/** The tyre marks (0.76): strips from each sliding wheel's last contact to its present one, in a ring of instances. */
	UPROPERTY()
	TObjectPtr<class UInstancedStaticMeshComponent> Skids;
	TOptional<FVector> SkidLast[4];
	float SkidStrength[4] = {};                    // how dark each wheel's mark is at its last contact, 0 to 1
	float SkidRun[4] = {};                         // and how far it has marked, in metres: the streaks of one strip run on into the next
	int32 SkidStrip[4] = { INDEX_NONE, INDEX_NONE, INDEX_NONE, INDEX_NONE };   // the strip it laid last
	int32 SkidNext = 0;
	void LaySkidMarks();
	void ClearSkidMarks();

	/**
	 * The wheels' dust, tyre smoke and wet-road spray (0.76): a fixed ring of puffs, each a unit plane the game moves,
	 * grows, fades and turns to the camera every frame (a CPU particle system: a Niagara system cannot be authored from
	 * the level's build script). A slot whose puff has died is a zero-scale instance.
	 */
	UPROPERTY()
	TObjectPtr<class UInstancedStaticMeshComponent> Puffs;
	struct FPuff
	{
		FVector Position = FVector::ZeroVector;    // cm
		FVector Velocity = FVector::ZeroVector;    // cm/s
		float Age = 0.f;                            // s
		float Life = 0.f;                           // s; 0 for a free slot
		float StartSize = 0.f;                      // m across
		float EndSize = 0.f;
		float Damping = 0.f;                        // cm/s2 off its speed
		float Drag = 0.f;                           // share of its speed the air takes a second: the spray's, which a car's wake carries along
		float Opacity = 0.f;
		FLinearColor Colour = FLinearColor::White;  // linear
	};
	TArray<FPuff> PuffPool;
	TArray<FTransform> PuffTransforms;
	TArray<float> PuffData;
	int32 PuffNext = 0;
	float PuffDue[4][3] = {};                       // puffs owed per wheel: dust, smoke, spray
	TOptional<FVector> PuffLast[4];
	TArray<float> TrafficSprayDue;                  // per drone, its left and right rear wheel
	TArray<TOptional<FVector>> TrafficSprayLast;
	bool bPuffsShown = false;
	FRandomStream PuffRandom;
	void ThrowPuffs(float DeltaSeconds, const FVector& Eye);
	void ClearPuffs();

	/** The outside mirrors of the player's car: their own polished glass from outside, the mirror's view from the seat. */
	TArray<TWeakObjectPtr<UStaticMeshComponent>> SideMirrors;
	UPROPERTY()
	TArray<TObjectPtr<UMaterialInterface>> SideMirrorGlass;
	UPROPERTY()
	TObjectPtr<UMaterialInstanceDynamic> SideMirrorView;

	const FGlpLibrary* Library = nullptr;
	glp_session Session = 0;
	glp_state Current{};
	glp_car_spec CarSpec{};
	FString MessageText;
	FString CarNameText;
	TArray<FString> CarNames;

	/** The imported car of each catalogue entry (the level may hold only some). */
	TArray<TUniquePtr<FGlpCarView>> Cars;
	TArray<TUniquePtr<FGlpCarView>> TrafficCars;
	/** The traffic's truck and school bus (0.92, the level's GLP.Truck and GLP.Bus), which only drones are; null in a level without them. */
	TUniquePtr<FGlpCarView> Heavies[2];
	TArray<glp_traffic_body> DroneBodies;   // each drone's kind and size
	int32 DroneSerial = 0;
	TArray<float> DroneSpeeds;    // each drone's speed a frame ago, for its brake lamps (0.76)
	TArray<float> DroneBraking;   // seconds its brake lamps stay lit   // the next drone's car and colour (0.74, as Bootstrap._droneSerial)
	TUniquePtr<FGlpCarView> Ghost;
	TArray<TWeakObjectPtr<AActor>> TrainCars;
	TArray<glp_body> TrainBodies;

	/** A cow of the herd (0.90): the level's actor for the simulation's cow Body, and her pose, which M_Cow (Scripts/world/built.py) draws from the mesh's
	 *  custom primitive data: 0 how far her head is up, 1 the stride's phase, 2 how much she trots, 3 her own number. */
	struct FCow
	{
		TWeakObjectPtr<UStaticMeshComponent> Mesh;
		int32 Body = INDEX_NONE;
		FVector Offset = FVector::ZeroVector;   // the actor's place from the simulation's
		FVector Seen = FVector::ZeroVector;     // where the simulation had her last
		float Rest = 0.f;                       // her head while nothing is about: 0 grazing, 1 up
		float Lift = 0.f, Stride = 0.f, Gait = 0.f, Alert = 40.f;
	};
	TArray<FCow> Cows;
	TArray<glp_body> CowBodies;
	float TrainDistance = 1e9f;   // m from the player to the nearest car of the running train
	bool bPostsHeard = false;     // the sound has the level's marker posts (SyncSound)

	/** A prop the car can knock over (signs, crossbucks), by simulation prop index, with its standing pose. */
	struct FSign
	{
		TWeakObjectPtr<AActor> Actor;
		FQuat Rest = FQuat::Identity;
	};
	TMap<int32, FSign> Signs;
	struct FTip
	{
		int32 Prop = INDEX_NONE;
		float Start = 0.f;
		FVector Axis = FVector::ZeroVector;
	};
	TArray<FTip> Tipping;
	TArray<glp_body> Bodies;

	FGlpInput Input;
	FGlpCameraRig Rig;
	TMap<int32, FGlpCockpit> CockpitFile;   // -GlpCockpits=
	FString CockpitText;                    // -GlpCockpit=
	float FixedFov = 0.f;                   // -GlpFov=
	float FixedDrop = -1.f;                 // -GlpDrop=
	/** What the player's windows wear from the seat, where they are not drawn (InsideGlassMaterial). */
	UPROPERTY()
	TObjectPtr<UMaterialInstanceDynamic> InsideGlass;
	/**
	 * The seat's picture (ApplyViewLook). A cabin in the shade stands four or five stops under the sunlit road; the eye
	 * sees both at once, a fixed exposure does not. Local exposure (the engine's local tone mapping) lifts the shade
	 * towards the eye's picture: its contrast below middle grey scaled by CabinShadow, above it by CabinHighlight.
	 * It lifts the land outside too, whose woods and sage must stay dark: at 0.62 with a quarter of a stop more exposure (until 0.97) the country seen through the windscreen was one pale
	 * middle tone. So the lift is small now and the cabin's own light (CabinFill), which nothing outside gets, twice as strong: the land's darkest tenth went from 0.39 to 0.33 of white,
	 * photographs with a road have 0.23, and a black dashboard stayed where it was, 0.07 before, 0.06 now (0.98).
	 */
	float CabinShadow = 0.70f;
	float CabinHighlight = 0.9f;
	float CabinDetail = 1.f;
	/**
	 * What the lift goes by: so much of the picture blurred, the rest its areas kept apart (the engine's bilateral grid). At the engine's own 0.6 the sky was a third brighter along every dark
	 * pillar than a hand's width beside it, the halo of an overdone photograph (0.94); at 0.3 a seventh, at 0.1 a twentieth.
	 */
	float LocalBlend = 0.2f;
	/** The same for the views from outside (0.90): a camera's file of a sunlit scene keeps the shaded side of a barn readable; until then the shade was nearly black. */
	static constexpr float OpenShadow = 0.82f;
	float LookOpenShadow = -1.f;   // the hour's own (FGlpLook::OpenShadow)
	float LookContrast = 1.f;
	float LookShadowContrast = 1.f;
	static constexpr float OpenHighlight = 0.94f;
	static constexpr float SunriseHighlight = 0.64f;   // what stands upright has all of the low sun behind the camera, the ground a tenth of it
	/** The night's own, gentler: a camera set for a sky this blue keeps its shades at a tenth, not at nothing, and lifted as far as the day's they turn to grey (0.91). */
	static constexpr float NightCabinShadow = 0.78f;
	static constexpr float NightOpenShadow = 0.88f;
	/** Stops more exposure from the seat by day; none since 0.98 (see above). */
	float CabinEv = 0.f;
	/**
	 * The daylight that reaches a cabin's surfaces through its windows, as a share of the light outside (0.90, M_Cabin): the engine's bounced light loses most
	 * of it on the way in, and a black dashboard in the shade was a black hole. A desk by a large window gets a tenth to a fifth. Less seen from outside.
	 */
	float CabinFill = 0.6f;
	static constexpr float ShutCabinFill = 0.08f;
	/** The night's fill, times CabinFill: the dials' and the sky's light on the dashboard's edge, the pillars and the wheel, which the moonlit air alone left black. */
	static constexpr float NightCabinFill = 3.5f;
	static constexpr float DuskCabinFill = 1.4f;     // at dusk under a deck, which gives a tenth of the grey day's light (0.93)
	static constexpr float SunriseCabinFill = 1.3f;
	float SkyIntensity = -1.f;                       // the level's own sky light
	/** The film view's shutter by day, the share of a thirtieth of a second (0.91): a film's, about 1/85 s, under which the road streaks and the car stays sharp. */
	static constexpr float FilmShutter = 0.35f;
	/** The hour's shutter (FGlpLook::Shutter, or the level's), before the view has its say. */
	float LookShutter = 0.1f;
	bool bViewLookFilm = false;
	/** The hour's light on what floats in the air, cd/m2 (FGlpLook::AirLight, or the photographed deck's). */
	FLinearColor AirLight = FLinearColor::Black;
	float LookEv = 14.f;         // the hour's and the weather's exposure, EV100 (ApplyWeather)
	bool bViewLookInside = false;

	/**
	 * The windscreen from the seat (0.80): an instance of WindscreenMaterial on the camera's own blendables while the
	 * glass has something to show, so that neither the mirror's camera nor a view from outside gets it. The picture is
	 * laid on the glass itself, not on the screen: the panes' custom depth (FGlpCarView::MarkGlass) says where the
	 * glass is, and the car's axes and the windscreen's lower edge, given in the camera's frame every frame, turn that
	 * into a place on the pane. The drops and the blades so stay with the cabin when the head moves in it.
	 */
	UPROPERTY()
	TObjectPtr<UMaterialInstanceDynamic> Windscreen;
	UPROPERTY()
	TObjectPtr<UMaterialInterface> GlassPane;   // GlassPaneMaterial, loaded
	bool bWindscreenShown = false;
	float SunOnGlass = 1.f;           // the share of the sun that reaches the windscreen past the decks (FGlpStructures::SunAt), following it over a tenth of a second
	FGlpWipers Wipers;
	/** The windscreen's lower edge on the car's middle line, in the car's frame, cm (GLP.Cowl; without one, from the eye). */
	FVector CowlLocal = FVector::ZeroVector;
	/** Towards the sun or the moon, world (ApplyWeather). */
	FVector LightTowards = FVector::UpVector;
	/** How much of the sun stands over the hills round the valley: all of it, but for a passing day's first and last quarter of an hour (0.101). */
	float SunSeen = 1.f;
	/** -GlpWindscreen=<film>,<lens>,<check>; -GlpWindscreen=0 switches the glass's picture off. */
	FVector3f GlassTune = FVector3f(0.55f, 0.48f, 0.f);
	bool bGlassPicture = true;
	/** The glass's picture for this frame (after the camera is placed). */
	void SyncWindscreen(float DeltaSeconds);
	/** The finished picture as a small wide-angle camera records it (0.98, the setting LENS: DASHCAM; world/lens.py): on the camera's own blendables while it is chosen. */
	TStrongObjectPtr<UMaterialInstanceDynamic> DashLens;
	bool bDashLensShown = false;
	void SyncLens();
	float LensOpened(float Fov) const;   // a view's angle as the camera must have it for the picture's middle to keep its size through the dash camera's barrel
	FGlpScores Scores;
	bool bScoreOffered = false;   // the credit's end has been put to the high-score table
	// A first start (no settings yet) shows the hot hatch (0.74): its own cabin is the best of the line-up's, where the
	// first catalogue car's borrowed cream cabin glared in the windscreen.
	int32 CarIndex = 2;
	int32 Transmission = GLP_MANUAL_AUTO_CLUTCH;
	bool bKmh = true;   // metric by default since 0.14 (the Godot version too); U toggles, the choice is kept
	bool bFrameRate = false;   // the HUD's frame rate counter (0.81, the Godot version's F6); the choice is kept
	double PictureAt = -100.0;
	bool bHands = true;   // the driver's arms on the wheel, seen from the seat (0.92); the choice is kept, -GlpHands=0 and =1 set it for a run
	bool bDashcam = false;   // LENS: DASHCAM (SyncLens); the choice is kept, -GlpLens=dashcam and =natural set it for a run
	bool bAttract = false;
	int32 TrafficChoice = GLP_DENSITY_NORMAL;   // TRAFFIC (0.102): how busy the road is, a GLP_DENSITY_* value or 0 for nobody on it; the choice is kept
	int32 FixedTraffic = -1;                    // -GlpTraffic= and -GlpNoTraffic for automated runs
	int32 Density() const { return FixedTraffic >= 0 ? FixedTraffic : TrafficChoice; }
	bool bSpeedRoute = false;
	float Time = 0.f;
	float DrivingTime = 0.f;
	float RolledTime = 0.f;
	float Dash = 0.f;
	FVector GhostLast = FVector::ZeroVector;
	bool bInsideShown = false;   // the player's car is drawn for the driver's seat (FGlpCarView::SetInside)
	uint32 MirrorFrame = 0;
	uint32 MirrorEvery = 2;                       // frames from one picture to the next (TakeMirror)
	FIntPoint MirrorSize = FIntPoint::ZeroValue;   // zero: as the window needs it; -GlpMirror=<width>,<height>,<every so many frames> fixes both
	bool bMirrorFixed = false;
	float CardMs = 100.f;                         // the card's time for a frame, evened over a second

	// The weather (ApplyWeather): the level's own values, kept for a clear day, and the rain's streaks (FallRain).
	UPROPERTY()
	TObjectPtr<class UInstancedStaticMeshComponent> Rain;
	struct FDrop
	{
		FVector Position = FVector::ZeroVector;   // cm
		FVector Velocity = FVector::ZeroVector;   // cm/s
		float Age = 0.f;                           // s
	};
	TArray<FDrop> Drops;
	TArray<FTransform> DropTransforms;
	FRandomStream DropRandom;
	FVector RainEye = FVector::ZeroVector;
	FVector RainVelocity = FVector::ZeroVector;
	bool bRainEyeKnown = false;
	bool bDropsSeeded = false;
	/** Moves the streaks and hangs fresh ones in the box above and ahead of the eye (View the camera's rotation). */
	void FallRain(float DeltaSeconds, const FVector& Eye, const FQuat& View);
	UPROPERTY()
	TObjectPtr<UMaterialInterface> CloudMaterial;   // the level's cloud material, put back on a clear day
	/**
	 * One dynamic instance of the cloud material for every other sky (0.77): the overcast deck, or a clear sky's fewer
	 * clouds at sunrise, dusk and night. Until 0.77 every overcast credit made a new one.
	 */
	UPROPERTY()
	TObjectPtr<UMaterialInstanceDynamic> CloudInstance;
	float SunLux = -1.f;
	float SunContact = 0.f;   // the level's contact shadows of the sun, centimetres (ApplyWeather)
	TStrongObjectPtr<UMaterialInterface> CloudShadows;   // the level's light function on the sun: the clear day's cloud shadows (0.90)
	int32 CloudsLaid = -1;   // the turn of the skies (SkyTurn) for which their pattern was last laid over the land (0.97)
	float FogDensity = -1.f;
	float FogFalloff = 0.2f;
	FLinearColor FogColour = FLinearColor::White;
	float ExposureEv = -1.f;
	int32 WeatherShown = -1;
	int32 FixedWeather = -1;   // -GlpWeather=0..4 fixes the credit's weather for automated runs; otherwise WeatherChoice
	int32 WeatherChoice = 0;   // the player's weather (settings): 0 clear, 1 overcast, 2 wet, 3 rain, 4 random for every credit

	// The hour (0.77, ApplyWeather): the player's choice, an automated run's, the credit's, and the level's own day kept.
	int32 LightChoice = 0;   // the settings' light=: 0 day, 1 sunrise, 2 random, 3 night, 4 dusk (the Godot version's numbers)
	int32 FixedLight = -1;   // -GlpLight= for automated runs
	int32 SkyTurn = 0;       // which of an hour's photographed skies hangs over the game (0.96): the next one after every game driven; -GlpSky=0.. for automated runs
	EGlpHour Hour = EGlpHour::Day;
	/** What the light is made of (0.101): one of the four hours, standing still, or a moment between them (bByClock). */
	FGlpMoment Moment;
	bool bByClock = false;
	double Clock = 11.4;               // hours after midnight
	float Pace = 0.f;                  // times as fast as outside the window
	float ClockChoice = -1.f;          // the settings' clock=: an hour by the clock in the place of LightChoice, below zero none
	int32 PaceChoice = 0;              // the settings' pace=: which of GlpDaylight::Paces
	float FixedClock = -1.f;           // -GlpClock= and -GlpPace= for automated runs
	float FixedPace = -1.f;
	TSharedPtr<struct FGlpClockWork> ClockWork;
	TOptional<FRotator> DayRotation;   // the level's sun, Godot's SunDirection, which the day keeps bit for bit
	TOptional<FLinearColor> SkyFactor; // the level's sky and aerial perspective luminance
	TOptional<float> SkyAir;           // the level's scale of the aerial perspective's distances
	float DayBloom = -1.f;
	float DayFlare = -1.f;
	float DayGrain = -1.f;
	float DayWhite = 5600.f;        // the clear day's white balance and shutter (GlpLookFor)
	float DayShutter = 0.1f;
	float CloudCoverage = -1.f;     // the level's cloud coverage (Cloud_GlobalCoverage), which the hours scale
	FVector2f CloudLayer = FVector2f(-1.f, -1.f);   // the level's cloud layer, km: bottom and height (the overcast's lower and thicker)
	bool bLevelVolumetricFog = false;
	bool bMegaLightsAvailable = false;
	FString LookShown;              // the last look logged, so a new credit in the same look logs nothing
	/**
	 * Seconds left in which the light of the hour before is driven out of the global illumination's caches (HurryLight). They take a change over a few per
	 * cent a frame, and a day is sixteen thousand times a night: the land glowed for fifteen seconds after the hour had changed (0.90).
	 */
	float LightHurry = 0.f;
	/** Seconds left of the cut to another hour: black but for the last CutRise of them, in which the new picture comes up. */
	float LightCut = 0.f;
	static constexpr float CutRise = 0.35f;
	float EvShown = 0.f;            // the exposure of the look shown last, EV100
	float LeafLightTry = -1.f;  // -GlpLeafLight=<share>: tried in place of the hour's (GlpLook.h)
	bool bPanelFace = false;    // the car's binnacle shows the instrument panel (GLP.Dials, FitOutCockpit)
	bool bGearOnFace = false;   // a display of the cabin shows the gear
	void HurryLight(float DeltaSeconds);
	void ShowLightCut();

	// -GlpCamera and -GlpOrbit (0.77): the Godot version's fixed views, for pictures shot alike in both versions.
	TOptional<FGlpShot> FixedCamera;
	TOptional<FVector> Orbit;       // yaw, pitch (degrees), distance (m)
	TOptional<FVector2f> RainAir;   // -GlpRainAir=extinction,anisotropy (0.77): the night rain's air (GlpLookFor's) for checks

	// The night's lamps (0.77): the cars' (FGlpCarView::SetLamps), the train's lamp and lit windows, the farms' sodium
	// yard lamps, the player's beams for the retroreflectors (MPC_Night) and the starry dome of a clear night.
	FGlpLampAssets LampAssets;
	UPROPERTY()
	TArray<TObjectPtr<UObject>> NightAssets;   // the lamps' material, profile and card held while the game runs
	UPROPERTY()
	TObjectPtr<class UMaterialParameterCollection> NightCollection;
	UPROPERTY()
	TObjectPtr<UMaterialInstanceDynamic> TrainWindowLight;
	TWeakObjectPtr<class USpotLightComponent> TrainLamp;
	TWeakObjectPtr<UStaticMeshComponent> TrainGlow;
	struct FYardLamp
	{
		TWeakObjectPtr<class UPointLightComponent> Light;   // a spot light is one of these too
		TWeakObjectPtr<UStaticMeshComponent> Glow;
		bool bIndoors = false;   // its light would come through the walls without shadows
	};
	TArray<FYardLamp> YardLamps;
	UPROPERTY()
	TObjectPtr<UMaterialInstanceDynamic> NightStars;   // M_NightStars with -GlpStarGain's gain
	bool bStarsShown = false;
	TArray<int32> TrafficModels;   // each drone's catalogue car, for its lamps' era
	bool bRetroShown = false;      // MPC_Night holds the player's lit beams
	/** The train's headlamp and windows, the yards' lamps and the buildings' own (BeginPlay), made once. */
	void BuildNightLamps();
	/** The session's hour on them: lit dusk to dawn, their shadows with MegaLights. */
	void ShowNightLamps();
	/** A car's lamps for the hour and the weather. */
	FGlpLampState LampState(int32 Catalogue, bool bPlayer) const;
	/** MPC_Night: the beams of the car on the road (the player's, or the showroom's) where they are this frame. */
	void SyncRetroreflection(const FGlpCarView* Car);
	/** The plants under a car lie down and get up again behind it (0.95, MPC_Car, Scripts/world/shaders/plant_wind.hlsl). */
	void LayPlants(const FGlpCarView* Car, float DeltaSeconds);
	class UMaterialParameterCollection* CarCollection = nullptr;   // held by NightAssets
	FVector CarWasAt = FVector::ZeroVector;   // follows the car, eight tenths of a second behind
	FVector CarLast = FVector::ZeroVector;    // the car's place a frame ago
	/** The closed decks' photographs drift on their domes (M_Sky's Drift, degrees a second); the fog's cube of their colours (ApplyWeather) is turned after them, a degree at a time (0.95). */
	void TurnSkyRound(bool bAtOnce);
	TWeakObjectPtr<class UExponentialHeightFogComponent> RoundFog;
	double RoundDrift = 0.0, RoundYaw = 0.0, RoundShown = 0.0;
	/** The main beam on an empty road, dipped for whoever drives ahead or towards the player and in the rain (0.91). */
	void DipBeams(FGlpCarView& Car, float DeltaSeconds);
	float MainBeam = 0.f;

	// The Esc menu (0.78, FGlpMenu). While it is open the session is not stepped, nothing moves and the sound is held.
	FGlpMenu PauseMenu;
	/** Turns the open menu to a page, at a line. */
	void TurnPage(EGlpMenuPage Page, EGlpMenuLine At = EGlpMenuLine::Continue);
	void FillPicturePage();
	void FillControlsPage();
	float DoneFor = 0.f;   // seconds the table of scores has stood after the initials: the pad's A begins a new game there, and not the press that took the last letter
	FVector2f MenuMouse = FVector2f(-1.f, -1.f);   // where the mouse was a frame ago on the HUD's canvas: only a move chooses
	bool bRefreshViews = false;                     // a choice changed the picture behind the menu
	int32 SessionWeather = 0;                       // the choices the running credit was made with: another one waits
	int32 SessionLight = 0;                         // for the next game
	float SessionClock = -1.f;
	int32 SessionTraffic = GLP_DENSITY_NORMAL;
	void OpenMenu(EGlpMenuLine At = EGlpMenuLine::Continue);
	void CloseMenu();
	/** A frame with the menu open: the keys, the mouse, the choice taken. */
	void RunMenu(APlayerController* Player);
	/** The lines as they read now. */
	void FillMenu();
	/** A line taken (Direction 0: Enter, A or a click) or changed (-1 left, 1 right). */
	void TakeMenuLine(EGlpMenuLine Line, int32 Direction);
	/** The driver's arms on every car as the menu's HANDS ON THE WHEEL has them (0.92). */
	void ShowHands();
	/** The next car to drive, or the one before; the session is rebuilt around it. */
	void StepCar(int32 Direction);
	void ToggleFullScreen();
	bool OnTitle() const { return Current.phase == GLP_PHASE_SELECT_TRANSMISSION; }

	// The showroom and the paints (0.79, FGlpShowroom): the Godot version's Showroom and PaintBook. While it is open the
	// session is not stepped, as under the menu; the car on show stands where the credit starts and the camera goes
	// round it. The cars it steps through are the level's own, shown without a session: only taking one starts a game.
	FGlpShowroom Room;
	FGlpPaintBook Paints;
	TArray<FGlpPaintChoice> Worn;           // the paint each car's view wears now (SyncPaints)
	TOptional<FGlpPaintChoice> RunPaint;    // -GlpPaint=: the driven car's paint for this run, not kept
	TArray<glp_car_spec> Specs;             // every catalogue car's, for the cars shown without a session
	TArray<FString> Facts[3];               // every car's lines (glp_car_facts): the showroom's two and the title screen's
	float StartPosition[3] = {};            // where a credit starts: the simulation's pose of the car's centre of gravity
	float StartOrientation[4] = { 0.f, 0.f, 0.f, 1.f };
	float StartGround = 0.f;                // the road's height under it (simulation metres)
	bool bStartKnown = false;
	TOptional<float> HeldTurn;              // -GlpTurn=
	FString ShowroomPaintText;              // -GlpShowroomPaint=
	bool bShowroomAtStart = false;          // -GlpShowroom
	int32 ShowroomStartCar = INDEX_NONE;
	int32 RoomCar = INDEX_NONE;             // the car the showroom has stood on the road (INDEX_NONE: the cars are the session's)
	/**
	 * The showroom's two floodlights, lit at night only. By day, at dusk and at sunrise the car on show stands in the
	 * credit's own light; a night's exposure leaves a car on an unlit road nearly black, and its own dipped beams dazzle
	 * the camera as it passes the nose (in the night's rain they fill the fog), so a paint could not be judged. At night
	 * the car's lamps are out and these two light it, as a car parked on show is lit.
	 */
	TWeakObjectPtr<class USpotLightComponent> RoomLights[2];
	/** Under a clear sky one soft light without a shadow for the car's side away from the sun, as a photographer's reflector (0.91); it lights the car alone (lighting channel 1). */
	TWeakObjectPtr<class USpotLightComponent> RoomFill;
	void FillShowroom(bool bOn, const FVector& Foot = FVector::ZeroVector, double MiddleCm = 0.0);
	/** The car on show and where it stands. */
	struct FGlpStand
	{
		FVector Foot, Nose, Right;                        // the ground under its middle, the way it points and its right (Unreal's)
		float Length = 0.f, Width = 0.f, Height = 0.f;    // m
	};
	/** Puts the car on the showroom's spot, alone, in its light and its lamps. Null when the level has no such car. */
	FGlpCarView* StandOnShow(int32 Index, FGlpStand& Stand);
	void SyncStage(float DeltaSeconds);
	/** The cars, the traffic and the lights as the session has them again. */
	void LeaveStage();
	/** The lens sharp at this distance (cm) and a little soft behind it; 0: sharp everywhere, as every driving view. */
	void Focus(double Distance);
	bool bStaged = false;
	int32 StagePlace = INDEX_NONE;          // the camera's place now, and for how long
	float StageClock = 0.f;
	float StageDark = 0.f;
	float ViewShownFor = 0.f;               // seconds left in which the title shows the view chosen with C
	/**
	 * The floodlights on their stands round the car on show (Foot: the ground under its middle, Unreal units) and aimed
	 * at its middle, or out.
	 */
	void LightShowroom(bool bOn, const FVector& Foot = FVector::ZeroVector, const FVector& Nose = FVector::ForwardVector,
		const FVector& Right = FVector::RightVector, double MiddleCm = 0.0);
	/** Opens the showroom on the car driven; Step moves on to the next car (1) or the one before (-1) at once. */
	void OpenShowroom(bool bFromMenu, int32 Step = 0);
	/** Another car on show: the showroom's index, and the car's own colour for its ORIGINAL swatch. */
	void PutOnShow(int32 Car);
	/** The menu's PAINT line (the Godot version's CyclePaint): the driven car's next paint, or the one before, kept at once. */
	void StepPaint(int32 Step);
	/** Closes it: the car on show and every paint chosen taken (another car starts a new game), or all of it forgotten. */
	void CloseShowroom(bool bTake);
	/** A frame with the showroom open: the keys, the mouse, the turn, the cars and the camera. */
	void RunShowroom(APlayerController* Player, float DeltaSeconds);
	void StepShowroom(int32 Direction);
	/** The car on show where a credit starts and every other car out of sight; the camera on its way round it. */
	void SyncShowroom(float DeltaSeconds);
	/** Every car's view in the paint it should wear: the showroom's choice while it is open, the settings' otherwise. */
	void SyncPaints();
	/** The HUD's canvas (1600 x 900 scaled to the window) and the mouse on it: the real one, or a scripted run's. */
	FVector2f HudCanvas() const;
	bool HudMouse(const APlayerController* Player, FVector2f& Point, bool& bPress, bool& bDown) const;
	/** The view from inside or outside the car as the camera needs it (the glass, the parts hidden from the seat, the mirrors, the picture). */
	void ShowInside(bool bInside);

	// The upscaler (0.78; the owner's request of 14 November 2026 for DLSS in the menu). DLSS in its Quality mode and its
	// Ray Reconstruction have been on since 0.44 and 0.74 wherever the card ran them; the mode is now the player's.
	// The settings' upscaling=: 0 off (DLSS cards only: TSR takes over), 1 native (DLAA), 2 quality, 3 balanced,
	// 4 performance, 5 ultra performance (DLSS only).
	int32 UpscaleChoice = 2;
	EGlpGraphics Graphics = GlpGraphics::Default;   // the settings' graphics= (0.92)
	int32 ResolutionShare = 100;      // the settings' resolution= (0.93): GlpGraphics::Resolutions
	/** The window's pixels, and the picture's in it. */
	FIntPoint WindowSize() const;
	FIntPoint PictureSize() const;
	int32 ShareNow() const;
	FIntPoint UpscaledFor = FIntPoint::ZeroValue;   // the window ApplyUpscaling worked for
	/**
	 * The first start (0.92): the title screen's pictures are timed on the card and the preset and the upscaler's mode chosen by it; from then on they are the player's. Since 0.93 the choice is timed
	 * as well and goes on down until the card keeps up, and a card is measured again when its window has become much larger, unless the player has chosen by hand.
	 */
	void SuitCard(float DeltaSeconds);
	void TakeSuit(int32 Step);
	/** The player has set the picture by hand: no measuring touches it again. */
	void OwnPicture();
	bool bPictureChosen = false;      // the settings have a graphics= line, or a run named a preset
	FIntPoint SuitedFor = FIntPoint::ZeroValue;   // the settings' suited= (0.93): the window the card was measured with; (-1, -1) the player's own choice, zero not known
	int32 SuitStep = INDEX_NONE;      // the step being timed (GlpGraphics::Suit)
	int32 SuitTooSlow = INDEX_NONE;   // the lightest step this measuring has found too slow
	bool bSuitKeepsUpscaler = false;  // a mode chosen before the first measuring is the player's
	bool bSuitUnfinished = false;     // the picture is a step's that has not been timed to the end: the settings are not to keep it
	float SuitClock = 0.f;
	float SuitRough = 0.f;            // ms, the step's times so far, smoothed: what a timing broken off has to go by
	TArray<float> SuitTimes;          // ms
	FString SuitNotice;               // what the title screen says about it

	// The replay's music, dropped onto the window at the title (0.94, GlpTune). It is read on a thread of its own: the game and the window it was dragged from would wait for a slow disk otherwise.
	void TakeTune(const FString& File);
	/** Lets the title, and only it, take a dropped file and what has become of it; drops -GlpDropTune='s files through the window's own events, from four seconds after the start on. */
	void WatchForTune();
	TSharedPtr<class SWidget> TuneCatcher;
	FString TuneNotice;
	double TuneNoticeUntil = 0.0;
	TFuture<bool> TuneJob;            // the file being read, one at a time
	FString TuneFile;
	FString DropTest;
	bool bRayReconstruction = true;   // the settings' rr=
	bool bDlss = false;               // the card and the plugin run DLSS
	bool bDlssRR = false;             // and Ray Reconstruction, with hardware ray tracing
	int32 BilateralBefore = -1;       // r.Lumen.Reflections.BilateralFilter as the game found it
	FGlpFrameGen FrameGen;            // the settings' framegen= (0.92)
	int32 TurnWindowIn = 0;           // frames until the window goes to full screen or back, once frame generation is off

	// The updater (0.78): a button in the menu, and nothing fetched until it is pressed (the owner's rule of 14 November 2026).
	FGlpUpdate Updater;
	FString VersionText;
	bool bInstallAsked = false;       // DOWNLOAD AND INSTALL was chosen: the verified package is handed over without another press
	bool bQuitForUpdate = false;      // the installer runs: the game has asked to quit
	/** Every frame: the updater moved on, the hand-over when it is due, the way out when the installer waits. */
	void RunUpdater();
	/** The menu's line for where the updater stands, and what taking it does. */
	FString UpdateLine() const;
	void TakeUpdateLine();

	// Automated runs (see the class comment).
	TArray<FGlpStill> Stills;    // -GlpStills=<file>: the pictures still to take, the one being taken first (0.90)
	FString StillsFolder;        // -GlpStillsOut=<folder>
	float StillSettle = 2.f;     // -GlpStillsSettle=<seconds>: from a cut to its picture
	float StillClock = -1.f;     // since the cut; below zero before the first
	float StillWaited = 0.f;     // seconds the pictures have waited for shaders to compile (the editor's -game)
	bool bStillShot = false;
	/** Turns the scene to the first still of the list: its car, hour and weather (a new credit when one changes) and its camera. */
	void ShowStill();
	void RunStills(float DeltaSeconds);
	float TourSeconds = 0.f;     // -GlpTour: each car's credit is photographed this far in
	float TourClock = 0.f;
	bool bTourShot = false;
	TArray<int32> TourCars;      // the cars still to photograph
	TArray<float> ShotTimes;
	int32 NextShot = 0;
	float QuitAfter = 0.f;
	bool bClockFromStart = false;
	bool bSaveBest = false;
	bool bHold = false;   // -GlpHold: the simulation does not step once the car has settled on its springs (the renderer's motion alone, for checks)
	float HeldSeconds = 0.f;   // how long a held run has let the car settle: its body is put down a hand's breadth over its ride height
	int32 AttractGearbox = GLP_MANUAL_AUTO_CLUTCH;
	bool bFrameCap = false;      // the game holds its frame rate (a window on a screen, not the off-screen runs)
	int32 FrameCap = 0;          // fps asked for at the last look
	float FrameCapCheck = 0.f;   // game time of the next look at the screen and the focus
	float FrameCapBefore = 0.f;  // t.MaxFPS before the game took it over, handed back at the end
	float LogTimer = 0.f;
	float DriveTime = 0.f;
};
