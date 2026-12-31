#include "GlpLibrary.h"

#include "HAL/PlatformProcess.h"
#include "Misc/Paths.h"

DEFINE_LOG_CATEGORY_STATIC(LogGlp, Log, All);

const FGlpLibrary* FGlpLibrary::Get()
{
	// Loaded on first use and kept for the process: the NativeAOT runtime inside the DLL does not support being
	// unloaded and loaded again.
	static FGlpLibrary Library;
	static const bool bLoaded = Library.Load();
	return bLoaded ? &Library : nullptr;
}

bool FGlpLibrary::Load()
{
	// Build.cs stages the DLL beside the module binary: the project's Binaries/Win64 in the editor, the game's
	// binaries folder in a packaged build.
	const FString Path = FPaths::Combine(FPaths::ProjectDir(), TEXT("Binaries"), FPlatformProcess::GetBinariesSubdirectory(), TEXT("GrudgeLap.Physics.Native.dll"));
	Handle = FPlatformProcess::GetDllHandle(*Path);
	if (!Handle)
	{
		UE_LOG(LogGlp, Error, TEXT("simulation core not found: %s"), *Path);
		return false;
	}
	bool bComplete = true;
	auto Resolve = [this, &bComplete](auto& Function, const TCHAR* Name)
	{
		Function = reinterpret_cast<std::remove_reference_t<decltype(Function)>>(FPlatformProcess::GetDllExport(Handle, Name));
		if (!Function)
		{
			UE_LOG(LogGlp, Error, TEXT("simulation core lacks %s"), Name);
			bComplete = false;
		}
	};
	Resolve(AbiVersion, TEXT("glp_abi_version"));
	Resolve(CarCount, TEXT("glp_car_count"));
	Resolve(CarNameText, TEXT("glp_car_name"));
	Resolve(CarSpec, TEXT("glp_get_car_spec"));
	Resolve(CarFactsText, TEXT("glp_car_facts"));
	Resolve(Create, TEXT("glp_create"));
	Resolve(Destroy, TEXT("glp_destroy"));
	Resolve(ChooseTransmission, TEXT("glp_choose_transmission"));
	Resolve(Abort, TEXT("glp_abort"));
	Resolve(ScriptedInputs, TEXT("glp_scripted_inputs"));
	Resolve(Step, TEXT("glp_step"));
	Resolve(FeatherInputs, TEXT("glp_feather_inputs"));
	Resolve(GroundHeight, TEXT("glp_ground_height"));
	Resolve(AxisValue, TEXT("glp_axis_value"));
	Resolve(FinderCreate, TEXT("glp_finder_create"));
	Resolve(FinderDestroy, TEXT("glp_finder_destroy"));
	Resolve(FinderFeed, TEXT("glp_finder_feed"));
	Resolve(FinderWheel, TEXT("glp_finder_wheel"));
	Resolve(FinderPedal, TEXT("glp_finder_pedal"));
	Resolve(GetState, TEXT("glp_get_state"));
	Resolve(MessageText, TEXT("glp_message"));
	Resolve(Traffic, TEXT("glp_traffic"));
	Resolve(TrafficBodies, TEXT("glp_traffic_bodies"));
	Resolve(Train, TEXT("glp_train"));
	Resolve(Cows, TEXT("glp_cows"));
	Resolve(Props, TEXT("glp_props"));
	Resolve(SetRoadside, TEXT("glp_set_roadside"));
	Resolve(Roadside, TEXT("glp_roadside"));
	Resolve(RoadsideHits, TEXT("glp_roadside_hits"));
	Resolve(Place, TEXT("glp_place"));
	Resolve(BestLap, TEXT("glp_best_lap"));
	Resolve(LoadBestLap, TEXT("glp_load_best_lap"));
	Resolve(EngineCreate, TEXT("glp_engine_create"));
	Resolve(EngineCreateForCar, TEXT("glp_engine_create_for_car"));
	Resolve(EngineDestroy, TEXT("glp_engine_destroy"));
	Resolve(EngineSampleRate, TEXT("glp_engine_sample_rate"));
	Resolve(EngineRender, TEXT("glp_engine_render"));
	Resolve(LastErrorText, TEXT("glp_last_error"));
	if (!bComplete)
	{
		return false;
	}
	if (AbiVersion() != GLP_ABI_VERSION)
	{
		UE_LOG(LogGlp, Error, TEXT("simulation core speaks ABI %d, this build expects %d"), AbiVersion(), GLP_ABI_VERSION);
		return false;
	}
	UE_LOG(LogGlp, Log, TEXT("simulation core loaded: %s"), *Path);
	return true;
}

FString FGlpLibrary::LastError() const
{
	ANSICHAR Buffer[1024];
	LastErrorText(Buffer, UE_ARRAY_COUNT(Buffer));
	return UTF8_TO_TCHAR(Buffer);
}

FString FGlpLibrary::CarName(int32 Car) const
{
	ANSICHAR Buffer[128];
	return CarNameText(Car, Buffer, UE_ARRAY_COUNT(Buffer)) >= 0 ? FString(UTF8_TO_TCHAR(Buffer)) : FString();
}

FString FGlpLibrary::CarFacts(int32 Car, int32 Line) const
{
	ANSICHAR Buffer[512];
	return CarFactsText(Car, Line, Buffer, UE_ARRAY_COUNT(Buffer)) >= 0 ? FString(UTF8_TO_TCHAR(Buffer)) : FString();
}

FString FGlpLibrary::Message(glp_session Session) const
{
	ANSICHAR Buffer[256];
	return MessageText(Session, Buffer, UE_ARRAY_COUNT(Buffer)) >= 0 ? FString(UTF8_TO_TCHAR(Buffer)) : FString();
}
