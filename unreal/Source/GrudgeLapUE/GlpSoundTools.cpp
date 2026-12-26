#include "GlpSoundTools.h"

#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"

DEFINE_LOG_CATEGORY_STATIC(LogGlpSound, Log, All);

bool GlpSound::Wanted(ELayer Layer)
{
	static const uint32 Kept = []() -> uint32
	{
		FString Names;
		if (!FParse::Value(FCommandLine::Get(), TEXT("GlpAudioOnly="), Names, false))
		{
			return ~0u;
		}
		const TCHAR* Layers[] = { TEXT("engine"), TEXT("tyres"), TEXT("noise"), TEXT("beds"), TEXT("traffic"), TEXT("train"), TEXT("cows"), TEXT("storm"), TEXT("echo"), TEXT("rest"), TEXT("wreck") };
		TArray<FString> Parts;
		Names.ParseIntoArray(Parts, TEXT(","));
		uint32 Mask = 0;
		for (int32 i = 0; i < UE_ARRAY_COUNT(Layers); i++)
		{
			Mask |= Parts.Contains(Layers[i]) ? 1u << i : 0u;
		}
		return Mask;
	}();
	return (Kept & Layer) != 0;
}

const TCHAR* GlpSound::EngineFolder(int32 Style)
{
	// The grain banks of the car's engine, by its body style (CarStyle: the twelve, the V8, the hot hatch's four, the
	// rally hatch's turbo four on the "turbohatch" recordings, the V6 hatch's six, the saloon's and the estate's fours, the
	// fleet saloon's diesel four on the "diesel4" recordings; then the five of cars13 on their own banks since cars13
	// stage 2: the 458's flat-plane V8 on "v8flat", the Bravo HGT's five on "inline5" (cut as "five", renamed since
	// --car=five names the Delta), the Bravo 1.6's sixteen-valve four on "four16v", the Leon Cupra's turbo four on "tsi4",
	// the BRZ's boxer four on "boxer4"): EngineSpec.SoundFolder of physics/Vehicle/EngineModel.cs. Keep this table in step
	// with the catalogue; it is not built or run here.
	static const TCHAR* const Folders[] = { TEXT("flat12"), TEXT("v8"), TEXT("hothatch"), TEXT("turbohatch"), TEXT("v6"), TEXT("saloon"), TEXT("estate"), TEXT("diesel4"),
		TEXT("v8flat"), TEXT("inline5"), TEXT("four16v"), TEXT("tsi4"), TEXT("boxer4"),
		// The Clio II 1.6 16V (0.33.0): the Bravo 1.6's sixteen-valve four banks until a recording of its K4M is found
		// (EngineSpec.ClioSixteen); without this row the clamp gave it the BRZ's boxer.
		TEXT("four16v") };
	return Folders[FMath::Clamp(Style, 0, static_cast<int32>(UE_ARRAY_COUNT(Folders)) - 1)];
}

bool GlpSound::LoadTake(const FString& File, FTake& Take)
{
	Take = FTake();
	TArray<uint8> Bytes;
	if (!FFileHelper::LoadFileToArray(Bytes, *File, FILEREAD_Silent) || Bytes.Num() < 44 || FMemory::Memcmp(Bytes.GetData(), "RIFF", 4) != 0
		|| FMemory::Memcmp(Bytes.GetData() + 8, "WAVE", 4) != 0)
	{
		UE_LOG(LogGlpSound, Warning, TEXT("recording missing or not a WAV file: %s"), *File);
		return false;
	}
	auto Read = [&Bytes](int32 At, auto& Value) { FMemory::Memcpy(&Value, Bytes.GetData() + At, sizeof(Value)); };
	uint16 Format = 0, Channels = 0, Bits = 0;
	for (int64 At = 12; At + 8 <= Bytes.Num();)
	{
		uint32 Size = 0;
		Read(static_cast<int32>(At) + 4, Size);
		const int32 Body = static_cast<int32>(At) + 8;
		if (Size > static_cast<uint32>(Bytes.Num() - Body))
		{
			break;
		}
		if (FMemory::Memcmp(Bytes.GetData() + At, "fmt ", 4) == 0 && Size >= 16)
		{
			uint32 Rate = 0;
			Read(Body, Format);
			Read(Body + 2, Channels);
			Read(Body + 4, Rate);
			Read(Body + 14, Bits);
			Take.Rate = static_cast<float>(Rate);
		}
		else if (FMemory::Memcmp(Bytes.GetData() + At, "data", 4) == 0 && Format == 1 && Bits == 16 && Channels >= 1 && Channels <= 2 && Take.Rate > 0.f)
		{
			Take.Channels = Channels;
			Take.Samples.SetNumUninitialized(static_cast<int32>(Size / 2) / Channels * Channels);
			FMemory::Memcpy(Take.Samples.GetData(), Bytes.GetData() + Body, Take.Samples.Num() * sizeof(int16));
			return Take.Any();
		}
		At = static_cast<int64>(Body) + Size + (Size & 1);
	}
	UE_LOG(LogGlpSound, Warning, TEXT("no 16-bit sound of one or two channels in %s"), *File);
	return false;
}
