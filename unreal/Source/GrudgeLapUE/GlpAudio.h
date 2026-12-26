#pragma once

#include <atomic>

#include "CoreMinimal.h"
#include "Components/SynthComponent.h"
#include "GlpCarNoise.h"
#include "GlpStructures.h"
#include "GlpCrashSound.h"
#include "GlpAudio.generated.h"

/**
 * All that is heard, mixed here in stereo at the engine recordings' 44.1 kHz. The car's sound is made as the Godot
 * version makes it (EngineAudio, SampledEngine, TyreAudio): the engine rebuilt firing pulse by firing pulse from
 * recordings by the simulation core's DLL (glp_engine_*, the repository's audio/GranularEngine), the tyres' loops, the
 * noises no recording carries (GlpCarNoise) and what decks and the roadside answer (GlpStructures). About it lies the
 * world (GlpWorldSound), on top the procedural layers: thumps, the shifter's clunk, bleeps, the sign, chime, starter, jingles.
 *
 * The recordings are the repository's game/assets/audio, staged beside the binaries by the build (GrudgeLapUE.Build.cs).
 * The loops of 22.05 kHz are stepped through at their own rate, and the engine's mixer resamples the result to the
 * device. Update runs on the game thread and hands the frame's figures to the audio thread, which owns all the mixing
 * state and the engine's voice.
 * For automated checks: -GlpAudioDump=<file.wav> records the mix and, in a .csv beside it, what it was made of; -GlpMute
 * keeps the speakers silent meanwhile; -GlpAudioOnly=<layers> leaves the others out (GlpSound::Wanted).
 */
UCLASS()
class UGlpAudio : public USynthComponent
{
	GENERATED_BODY()

public:
	UGlpAudio(const FObjectInitializer& ObjectInitializer);

	/** Selects the engine recordings of a body style (glp_car_spec.style). */
	void SetCar(int32 Style);

	/** The cabinet's chime for a choice made on the title screen. */
	void Chime();

	/**
	 * Holds the sound while the Esc menu holds the game (0.78; the Godot version muted its Master bus): the mix fades
	 * out within a few milliseconds and comes back the same way.
	 */
	void SetHush(bool bQuiet) { bHush.store(bQuiet, std::memory_order_relaxed); }

	/** Takes the frame: the simulation's state and what else decides how it is heard. */
	void Update(const glp_state& State, const FGlpSoundScene& Scene, float DeltaSeconds);

	/** Whether the train's locomotive is the steam engine of the plain level or the photographed country's diesel (0.90). */
	void SetSteamTrain(bool bSteamTrain) { World.SetSteam(bSteamTrain); }

	/** The marker posts beside the road, which only the picture has: they throw the car's noise back. Taken with the next session. */
	void SetPosts(TArray<FVector3f>&& Feet) { Posts = MoveTemp(Feet); }

	/** The storm's next stroke of lightning, in how many seconds and where (FGlpWorldSound::NextStroke): the flash of the thunder that follows. */
	bool NextStroke(FGlpStrike& Stroke, float& Seconds) const { return World.NextStroke(Stroke, Seconds); }

protected:
	virtual bool Init(int32& SampleRate) override;
	virtual int32 OnGenerateAudio(float* OutAudio, int32 NumSamples) override;
	virtual void EndPlay(const EEndPlayReason::Type Reason) override;

private:
	static constexpr int32 TyreLoops = FGlpCarNoise::Loops;   // road, squeal, howl, skid, gravel, a wet road's water

	struct FClip
	{
		TArray<float> Samples;   // the channels interleaved: two in the replay's music, one in all else
		int32 Channels = 1;
		float Rate = 22050.f;

		int32 Frames() const { return Samples.Num() / Channels; }
	};

	/**
	 * The recordings and the engine voice of a car, shared with the audio thread. The clips are read-only; the
	 * voice (a handle into the DLL, destroyed with the last reference) is rendered by the audio thread alone.
	 */
	struct FClips
	{
		glp_engine Engine = 0;
		TArray<FClip> Tyres;
		TArray<FClip> Pops;
		TArray<FClip> Crashes;   // crash/crash*.wav
		FClip Music;             // the instant replay's tune: the player's replay.wav (MusicFolder), else music/replay.wav
		~FClips();
	};

	/** The jingles of the cabinet, as EngineAudio.Jingle: a fanfare for a record lap, a tune for the end of the credit. */
	enum class EJingle : int32
	{
		None = -1,
		Fanfare = 0,
		GameOver = 1,
	};

	/** One note of a jingle: when it starts (seconds), how long it sounds, its MIDI pitch, its voice and level (EngineAudio.Note). */
	struct FJingleNote
	{
		float Start;
		float Length;
		int32 Midi;
		int32 Voice;
		float Level;
	};

	/** A sounding note: its oscillator phases and age. */
	struct FJingleVoice
	{
		FJingleNote Note;
		double Phase = 0.0;
		double ModPhase = 0.0;
		float Age = 0.f;
		float Lowpass = 0.f;
	};

	/** What the audio thread needs from one game frame. */
	struct FFrame
	{
		float Rpm = 950.f;
		float Load = 0.f;
		bool bRunning = false;
		bool bInterior = false;
		FGlpCarNoise::FFrame Car;
		float Echo = 0.f;      // FGlpStructures::FFound's
		float EchoGap = 8.f;
		float Thump = 0.f;
		bool bCrash = false;    // the burst of noise, when no crash recording is loaded
		bool bClunk = false;
		int32 CrashTake = INDEX_NONE;   // a crash recording to fire now: clip index
		float CrashPitch = 1.f;
		float CrashGain = 1.f;
		bool bBleep = false;
		bool bStarter = false;
		bool bChime = false;
		bool bClang = false;
		EJingle Jingle = EJingle::None;
		int32 Pop = INDEX_NONE;   // a pop to fire now: clip index
		float PopPitch = 1.f;
		float PopGain = 1.f;
		bool bMusicStart = false;   // the instant replay began: its music from the top
		bool bMusicStop = false;    // it ended or was skipped: the music fades
	};

	struct FVoice
	{
		double Position = 0.0;
		double Beside = 0.0;   // a second reader half the loop on: what the two differ in is the sound's width
		float Gain = 0.f;
	};

	struct FOneShot
	{
		int32 Clip = INDEX_NONE;
		double Position = 0.0;
		float Pitch = 1.f;
		float Gain = 1.f;
		int32 Bank = 0;   // 0 the pops, 1 the crash recordings
	};

	static bool LoadClip(const FString& File, FClip& Clip, int32 MostChannels = 1);
	/** An Ogg Vorbis file (the player's replay tune as the Godot version keeps it), in two channels and no longer than a replay's tune can be. */
	static bool LoadOggClip(const FString& File, FClip& Clip);
	static FString AudioDirectory();

public:
	/** The folder for the player's own replay music (Saved/GrudgeLap/music/replay.wav); the title screen's M opens it. */
	static FString MusicFolder();
	/**
	 * Makes a music file the replay's tune (0.94, GlpTune), as loud as the game's own; the one it replaces is kept beside it as replay-before.wav. False when it cannot be used: the player's own is
	 * untouched then. For a thread of its own: a file on a slow network has no time limit. ReloadTune makes it heard.
	 */
	static bool MakeTune(const FString& File);
	/** The car's recordings are read again, the replay's tune with them. Game thread. */
	void ReloadTune();
	/** The game's own tune for the replay, a WAV file. */
	static FString OwnTune();

private:
	static FJingleNote JingleNote(float Beat, float Beats, int32 Midi, int32 Voice, float Level, float Bpm);
	static const TArray<FJingleNote>& FanfareSong();
	static const TArray<FJingleNote>& GameOverSong();

	// Audio thread.
	void Apply(const FFrame& Frame);
	float Synth();
	float Song();
	float ChimeSample();
	float StarterSample(float Noise);
	float Road(float Noise);
	float Clang(float Noise);
	float Clunk(float Noise);
	static float Loop(const FClip& Clip, double& Position, float Step);
	void Limit(float* Mix, int32 Frames);

	// Game thread.
	TSharedPtr<const FClips, ESPMode::ThreadSafe> GameClips;
	int32 LoadedStyle = INDEX_NONE;
	FRandomStream GameRandom{ 7 };
	float Rpm = 950.f;
	float Load = 0.f;
	float LastLoad = 0.f;
	float LastCompression[4] = {};
	bool bWheelsKnown = false;
	TArray<FVector3f> Posts;
	FGlpStructures Structures;
	glp_session HeardSession = 0;
	bool bWorldHanded = false;
	TArray<float> PopsPending;   // seconds until each scheduled pop
	int32 LastPop = INDEX_NONE;
	int32 LastGear = 0;
	int32 LastPhase = GLP_PHASE_SELECT_TRANSMISSION;
	bool bChimePending = false;
	FString Traced;   // the .csv beside the dump

	// Each has a part for either thread, which share nothing.
	FGlpCarNoise CarNoise;
	FGlpWorldSound World;
	FGlpCrashSound Wreck;

	// Audio thread.
	TSharedPtr<const FClips, ESPMode::ThreadSafe> Clips;
	FFrame Current;
	TArray<float> EngineBuffer;
	FGlpDeckEcho DeckEcho;
	FVoice TyreVoices[TyreLoops];
	TArray<FOneShot> OneShots;
	FRandomStream Random{ 7 };
	// The limiter: the mix waits a millisecond and a half in it, so that the gain is down before the peak that needs it.
	static constexpr int32 LookAhead = 64;
	float Waiting[2 * LookAhead] = {};
	float Gains[LookAhead];
	float Loudest = 0.f;
	int32 Held = 0, LookAt = 0;
	float Crash = 0.f, Bleep = 0.f, BleepPhase = 0.f;
	const TArray<FJingleNote>* SongNotes = nullptr;
	double SongTime = 0.0;
	int32 SongNext = 0;
	TArray<FJingleVoice> SongVoices;
	float ChimeLevel = 0.f, ChimePhase = 0.f;
	float Starter = 0.f, StarterPhase = 0.f, StarterLp = 0.f;
	float ClangLevel = 0.f, ClangPhase = 0.f, ClangPhase2 = 0.f;
	float ClunkLevel = 0.f, ClunkPhase = 0.f, ClunkLp = 0.f;
	float Thump = 0.f, ThumpPhase = 0.f;
	double MusicPosition = 0.0;
	float MusicFade = 0.f;
	bool bMusicOn = false;

	// Automated checks (see the class comment); the recording is shared between the threads under DumpLock.
	FString DumpFile;
	bool bMute = false;
	std::atomic<bool> bHush{ false };   // game thread to audio thread
	float HushGain = 1.f;               // audio thread
	FCriticalSection DumpLock;
	TArray<int16> Dump;                 // left and right interleaved
	std::atomic<int32> Dumped{ 0 };     // frames of it, for the .csv's clock
	double SpentAll = 0.0, SpentMost = 0.0;   // s in OnGenerateAudio
	int32 Blocks = 0, BlockFrames = 0, SlowBlocks = 0, SlowestBlock = 0;
};
