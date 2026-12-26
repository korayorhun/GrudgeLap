#pragma once

#include "CoreMinimal.h"

/**
 * What the game is on this computer besides a process (0.78): the one-copy lock the Godot version held
 * (SingleInstance.cs), which the installer also waits on before it replaces the game's files, and the player's data
 * folder with what the earlier versions kept.
 */
namespace GlpInstance
{
	/** Whether this is the packaged game, with a launcher and a root folder of its own, and not the editor's build. */
	bool Packaged();

	/**
	 * Takes the one-copy lock: the mutex Global\GrudgeLap.SingleInstance, the name the installer knows (GameMutex in
	 * installer/GrudgeLap.iss). False when a copy already runs: that copy has then been asked to come forward and this
	 * one should end. Only a packaged game on a screen takes it; the editor's build and the off-screen automation runs
	 * return true without it (the Godot version's hidden runs skipped it too).
	 */
	bool Claim();

	/** True once after another copy was started and asked this one to come forward. Cheap: asked every frame. */
	bool Summoned();

	/** Puts the game's window in front of the others, restored when it was minimised. */
	void ComeForward();

	/**
	 * Sees to it that a game which was asked to leave is gone within seconds (0.91). On its way out the engine waits for
	 * every pipeline the graphics driver still compiles; after the first start of a version that took minutes, the window
	 * long gone and the one-copy lock still held, so that the game could not be started again. What is worth keeping is
	 * written before, so the process is ended when the engine has not done it itself. Only the packaged game does it.
	 */
	void LeaveInTime();

	/** Asks the engine to leave with this exit code, which is kept when LeaveInTime has to end the process. */
	void Leave(uint8 Code);

	/**
	 * The player's data folder: the settings, the high scores, the best laps, the replay music, the updater's log.
	 * %LOCALAPPDATA%\GrudgeLap for the packaged game: outside the game's own folder, so that an update, a reinstall or
	 * a second copy finds it (the previews kept it in the game's Saved folder, which a portable copy took with it or
	 * lost). The project's Saved/GrudgeLap for the editor's build, whose automation runs must not write into the
	 * player's own. -GlpData=<folder> names another.
	 */
	const FString& DataDir();

	/** Where the pictures go that the player takes: a folder of the game's own in the player's Pictures, wherever Windows keeps those; the data folder's when Windows does not say. */
	FString PicturesDir();

	/**
	 * The first start with this data folder takes over what the earlier versions kept, without replacing anything that
	 * is already here: the previews' files from the game's Saved/GrudgeLap, and the Godot version's high scores, best
	 * laps and choices (%APPDATA%\Godot\app_userdata\GrudgeLap; the files are the simulation core's own formats in both
	 * versions). The replay tune is read from the Godot version's folder where it lies (GlpAudio). What was taken is
	 * listed in imported.txt, whose presence says that it has been done. The packaged game does it by itself; the
	 * editor's build only with -GlpImport, and -GlpGodotData=<folder> names another folder to read the Godot version's
	 * files from (both for checks).
	 */
	void Import();

	/**
	 * Clears the Godot game's files out of the game's own folder: GrudgeLap.pck, GrudgeLap.console.exe and the folder
	 * data_GrudgeLap_windows_x86_64. A portable copy that updated itself from 0.77 or earlier still has them, as its
	 * unpack script only adds and replaces (the installer removes them itself); their executable's name is this
	 * version's launcher's, so nothing can start them any more. Nothing is touched unless the pack is there. Only the
	 * packaged game does it; -GlpTidy=<folder> does it in that folder instead (for checks).
	 */
	void Tidy();
}
