#pragma once

#include "CoreMinimal.h"
#include "grudgelap_physics.h"

/**
 * The simulation core's DLL (GrudgeLap.Physics.Native.dll, the repository's physics.native) and its glp_*
 * functions, loaded once per process. The DLL carries its own .NET runtime (NativeAOT); nothing else is needed.
 */
class FGlpLibrary
{
public:
	/** The loaded library, or nullptr (with the reason logged) when the DLL is missing or speaks another ABI. */
	static const FGlpLibrary* Get();

	/** The library's last failure on this thread (glp_last_error). */
	FString LastError() const;

	/** A catalogue car's name. */
	FString CarName(int32 Car) const;

	/** A line of what is printed about a car (glp_car_facts, 0.79): 0 its layout and 1 its figures for the showroom, 2 the title screen's short line. */
	FString CarFacts(int32 Car, int32 Line) const;

	/** The session's HUD message. */
	FString Message(glp_session Session) const;

	decltype(&glp_abi_version) AbiVersion = nullptr;
	decltype(&glp_car_count) CarCount = nullptr;
	decltype(&glp_car_name) CarNameText = nullptr;
	decltype(&glp_get_car_spec) CarSpec = nullptr;
	decltype(&glp_car_facts) CarFactsText = nullptr;
	decltype(&glp_create) Create = nullptr;
	decltype(&glp_destroy) Destroy = nullptr;
	decltype(&glp_choose_transmission) ChooseTransmission = nullptr;
	decltype(&glp_abort) Abort = nullptr;
	decltype(&glp_scripted_inputs) ScriptedInputs = nullptr;
	decltype(&glp_step) Step = nullptr;
	decltype(&glp_feather_inputs) FeatherInputs = nullptr;
	decltype(&glp_ground_height) GroundHeight = nullptr;
	decltype(&glp_axis_value) AxisValue = nullptr;
	decltype(&glp_finder_create) FinderCreate = nullptr;
	decltype(&glp_finder_destroy) FinderDestroy = nullptr;
	decltype(&glp_finder_feed) FinderFeed = nullptr;
	decltype(&glp_finder_wheel) FinderWheel = nullptr;
	decltype(&glp_finder_pedal) FinderPedal = nullptr;
	decltype(&glp_get_state) GetState = nullptr;
	decltype(&glp_message) MessageText = nullptr;
	decltype(&glp_traffic) Traffic = nullptr;
	decltype(&glp_traffic_bodies) TrafficBodies = nullptr;
	decltype(&glp_train) Train = nullptr;
	decltype(&glp_cows) Cows = nullptr;
	decltype(&glp_props) Props = nullptr;
	decltype(&glp_set_roadside) SetRoadside = nullptr;
	decltype(&glp_roadside) Roadside = nullptr;
	decltype(&glp_roadside_hits) RoadsideHits = nullptr;
	decltype(&glp_place) Place = nullptr;
	decltype(&glp_best_lap) BestLap = nullptr;
	decltype(&glp_load_best_lap) LoadBestLap = nullptr;
	decltype(&glp_engine_create) EngineCreate = nullptr;
	decltype(&glp_engine_create_for_car) EngineCreateForCar = nullptr;
	decltype(&glp_engine_destroy) EngineDestroy = nullptr;
	decltype(&glp_engine_sample_rate) EngineSampleRate = nullptr;
	decltype(&glp_engine_render) EngineRender = nullptr;
	decltype(&glp_last_error) LastErrorText = nullptr;

private:
	bool Load();
	void* Handle = nullptr;
};
