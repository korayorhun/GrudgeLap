#include "GlpTune.h"

#include "HAL/FileManager.h"
#include "HAL/PlatformProcess.h"
#include "Input/DragAndDrop.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Widgets/SCompoundWidget.h"

#include "Windows/WindowsHWrapper.h"
#include "Windows/AllowWindowsPlatformTypes.h"
THIRD_PARTY_INCLUDES_START
#include <windows.h>
#include <objbase.h>
#include <initguid.h>
#include <mfapi.h>
#include <mfidl.h>
#include <mfreadwrite.h>
THIRD_PARTY_INCLUDES_END
#include "Windows/HideWindowsPlatformTypes.h"

DEFINE_LOG_CATEGORY_STATIC(LogGlpTune, Log, All);

namespace
{
	class SGlpTuneCatcher final : public SCompoundWidget
	{
	public:
		SLATE_BEGIN_ARGS(SGlpTuneCatcher) {}
		SLATE_END_ARGS()

		void Construct(const FArguments&, TFunction<void(const FString&)> InTaken)
		{
			Taken = MoveTemp(InTaken);
		}

		virtual FReply OnDragOver(const FGeometry&, const FDragDropEvent& Event) override
		{
			return First(Event).IsEmpty() ? FReply::Unhandled() : FReply::Handled();
		}

		virtual FReply OnDrop(const FGeometry&, const FDragDropEvent& Event) override
		{
			const FString File = First(Event);
			if (File.IsEmpty())
			{
				return FReply::Unhandled();
			}
			Taken(File);
			return FReply::Handled();
		}

	private:
		static FString First(const FDragDropEvent& Event)
		{
			const TSharedPtr<FExternalDragOperation> Files = Event.GetOperationAs<FExternalDragOperation>();
			return Files && Files->HasFiles() && !Files->GetFiles().IsEmpty() ? Files->GetFiles()[0] : FString();
		}

		TFunction<void(const FString&)> Taken;
	};

	/** A COM object released at the end of its scope. */
	template <typename T>
	struct TOwned
	{
		T* It = nullptr;

		~TOwned()
		{
			if (It)
			{
				It->Release();
			}
		}
	};

	/**
	 * Media Foundation's three entries, looked up instead of linked: Windows' N editions come without these libraries, and a game that asks for
	 * them at its start would not start there.
	 */
	struct FDecoders
	{
		void* Platform = nullptr;
		void* Reading = nullptr;
		decltype(&::MFStartup) Startup = nullptr;
		decltype(&::MFShutdown) Shutdown = nullptr;
		decltype(&::MFCreateMediaType) CreateMediaType = nullptr;
		decltype(&::MFCreateSourceReaderFromURL) CreateReader = nullptr;
		bool bStarted = false;

		FDecoders()
		{
			Platform = FPlatformProcess::GetDllHandle(TEXT("mfplat.dll"));
			Reading = FPlatformProcess::GetDllHandle(TEXT("mfreadwrite.dll"));
			if (Platform && Reading)
			{
				Startup = reinterpret_cast<decltype(Startup)>(FPlatformProcess::GetDllExport(Platform, TEXT("MFStartup")));
				Shutdown = reinterpret_cast<decltype(Shutdown)>(FPlatformProcess::GetDllExport(Platform, TEXT("MFShutdown")));
				CreateMediaType = reinterpret_cast<decltype(CreateMediaType)>(FPlatformProcess::GetDllExport(Platform, TEXT("MFCreateMediaType")));
				CreateReader = reinterpret_cast<decltype(CreateReader)>(FPlatformProcess::GetDllExport(Reading, TEXT("MFCreateSourceReaderFromURL")));
			}
			bStarted = Startup && Shutdown && CreateMediaType && CreateReader && SUCCEEDED(Startup(MF_VERSION, MFSTARTUP_LITE));
		}

		~FDecoders()
		{
			if (bStarted)
			{
				Shutdown();
			}
			// The libraries stay loaded: decoders of others may still have a thread in them.
		}
	};

	constexpr float WindowSeconds = 0.4f;
}

TSharedRef<SWidget> GlpTune::Catcher(TFunction<void(const FString& File)> Taken)
{
	return SNew(SGlpTuneCatcher, MoveTemp(Taken));
}

bool GlpTune::Read(const FString& File, TArray<float>& Samples, int32& Channels, float& Rate)
{
	Samples.Reset();
	const FDecoders Decoders;
	if (!Decoders.bStarted)
	{
		UE_LOG(LogGlpTune, Warning, TEXT("Windows has no decoders here"));
		return false;
	}
	constexpr DWORD Audio = static_cast<DWORD>(MF_SOURCE_READER_FIRST_AUDIO_STREAM);
	TOwned<IMFSourceReader> Reader;
	const FString Path = FPaths::ConvertRelativePathToFull(File).Replace(TEXT("/"), TEXT("\\"));
	if (HRESULT Result = Decoders.CreateReader(*Path, nullptr, &Reader.It); FAILED(Result))
	{
		UE_LOG(LogGlpTune, Log, TEXT("Windows cannot play %s (0x%08x)"), *File, static_cast<uint32>(Result));
		return false;
	}
	Reader.It->SetStreamSelection(static_cast<DWORD>(MF_SOURCE_READER_ALL_STREAMS), 0);
	Reader.It->SetStreamSelection(Audio, 1);
	// Decoded, in whatever width the decoder has: as floats where it can, which keeps what lies over full scale; and in two channels where it can, into which Windows folds a film's six: the first two of
	// those are without the voice, which is in the third.
	bool bTyped = false;
	for (int32 Try = 0; Try < 4 && !bTyped; Try++)
	{
		TOwned<IMFMediaType> Asked;
		bTyped = SUCCEEDED(Decoders.CreateMediaType(&Asked.It)) && SUCCEEDED(Asked.It->SetGUID(MF_MT_MAJOR_TYPE, MFMediaType_Audio))
			&& SUCCEEDED(Asked.It->SetGUID(MF_MT_SUBTYPE, Try % 2 == 0 ? MFAudioFormat_Float : MFAudioFormat_PCM))
			&& (Try >= 2 || SUCCEEDED(Asked.It->SetUINT32(MF_MT_AUDIO_NUM_CHANNELS, 2))) && SUCCEEDED(Reader.It->SetCurrentMediaType(Audio, nullptr, Asked.It));
	}
	TOwned<IMFMediaType> Given;
	GUID Kind = {};
	UINT32 Count = 0, Hertz = 0, Bits = 0;
	if (!bTyped || FAILED(Reader.It->GetCurrentMediaType(Audio, &Given.It)) || FAILED(Given.It->GetGUID(MF_MT_SUBTYPE, &Kind))
		|| FAILED(Given.It->GetUINT32(MF_MT_AUDIO_NUM_CHANNELS, &Count)) || FAILED(Given.It->GetUINT32(MF_MT_AUDIO_SAMPLES_PER_SECOND, &Hertz))
		|| FAILED(Given.It->GetUINT32(MF_MT_AUDIO_BITS_PER_SAMPLE, &Bits)) || Count == 0 || Hertz == 0)
	{
		UE_LOG(LogGlpTune, Log, TEXT("no sound to decode in %s"), *File);
		return false;
	}
	const bool bFloat = Kind == MFAudioFormat_Float && Bits == 32;
	if (!bFloat && !(Kind == MFAudioFormat_PCM && (Bits == 8 || Bits == 16 || Bits == 24 || Bits == 32)))
	{
		UE_LOG(LogGlpTune, Log, TEXT("%u bits of an unknown kind in %s"), Bits, *File);
		return false;
	}
	Channels = FMath::Min<int32>(Count, 2);
	Rate = static_cast<float>(Hertz);
	const int32 Width = Bits / 8, Stride = Width * Count;
	// A second more than is kept: Fit cuts the silence before the first note.
	const int64 Most = static_cast<int64>((LongestSeconds + 10.f) * Rate) * Channels;
	while (Samples.Num() < Most)
	{
		DWORD Flags = 0;
		TOwned<IMFSample> Sample;
		if (FAILED(Reader.It->ReadSample(Audio, 0, nullptr, &Flags, nullptr, &Sample.It)) || (Flags & (MF_SOURCE_READERF_ENDOFSTREAM | MF_SOURCE_READERF_ERROR | MF_SOURCE_READERF_CURRENTMEDIATYPECHANGED)) != 0)
		{
			break;
		}
		TOwned<IMFMediaBuffer> Buffer;
		BYTE* Bytes = nullptr;
		DWORD Size = 0;
		if (!Sample.It || FAILED(Sample.It->ConvertToContiguousBuffer(&Buffer.It)) || FAILED(Buffer.It->Lock(&Bytes, nullptr, &Size)))
		{
			continue;
		}
		for (int32 Frame = 0, Frames = Size / Stride; Frame < Frames; Frame++)
		{
			for (int32 Channel = 0; Channel < Channels; Channel++)
			{
				const BYTE* At = Bytes + Frame * Stride + Channel * Width;
				float Value = 0.f;
				if (bFloat)
				{
					FMemory::Memcpy(&Value, At, sizeof(Value));
				}
				else if (Width == 1)
				{
					Value = (At[0] - 128) / 128.f;
				}
				else
				{
					// The sample's bytes at the top of a word of 32 bits, whatever its width.
					uint32 Word = 0;
					FMemory::Memcpy(reinterpret_cast<BYTE*>(&Word) + 4 - Width, At, Width);
					Value = static_cast<int32>(Word) / 2147483648.f;
				}
				Samples.Add(FMath::IsFinite(Value) ? Value : 0.f);
			}
		}
		Buffer.It->Unlock();
	}
	return Samples.Num() > Channels * Rate;
}

float GlpTune::Loudness(const TArray<float>& Samples, int32 Channels, float Rate)
{
	const int32 Window = FMath::Max(static_cast<int32>(WindowSeconds * Rate) * Channels, Channels);
	TArray<double> Powers;
	double Most = 0.0;
	for (int32 At = 0; At + Window <= Samples.Num(); At += Window)
	{
		double Sum = 0.0;
		for (int32 i = At; i < At + Window; i++)
		{
			Sum += FMath::Square(static_cast<double>(Samples[i]));
		}
		Powers.Add(Sum / Window);
		Most = FMath::Max(Most, Powers.Last());
	}
	double Total = 0.0;
	int32 Loud = 0;
	for (const double Power : Powers)
	{
		if (Power >= Most * 0.1 && Power > 0.0)
		{
			Total += Power;
			Loud++;
		}
	}
	return Loud > 0 ? static_cast<float>(FMath::Sqrt(Total / Loud)) : 0.f;
}

void GlpTune::Fit(TArray<float>& Samples, int32 Channels, float Rate, float Wanted)
{
	int32 Start = 0;
	while (Start < Samples.Num() && FMath::Abs(Samples[Start]) < 0.004f)
	{
		Start++;
	}
	Samples.RemoveAt(0, Start / Channels * Channels, EAllowShrinking::No);
	const int32 Longest = static_cast<int32>(LongestSeconds * Rate) * Channels, Fade = static_cast<int32>(Rate) * Channels;
	if (Samples.Num() > Longest)
	{
		Samples.SetNum(Longest);
		for (int32 i = 0; i < Fade; i++)
		{
			Samples[Longest - 1 - i] *= static_cast<float>(i) / Fade;
		}
	}
	float Peak = 0.f;
	for (const float Sample : Samples)
	{
		Peak = FMath::Max(Peak, FMath::Abs(Sample));
	}
	const float Now = Loudness(Samples, Channels, Rate);
	if (Peak <= 0.f || Now <= 0.f)
	{
		return;
	}
	const float Gain = FMath::Min(Wanted > 0.f ? Wanted / Now : 1.f, 0.97f / Peak);
	for (float& Sample : Samples)
	{
		Sample *= Gain;
	}
}

bool GlpTune::Write(const FString& File, const TArray<float>& Samples, int32 Channels, float Rate)
{
	TArray<uint8> Bytes;
	const uint32 Data = Samples.Num() * 2, Hertz = static_cast<uint32>(FMath::RoundToInt(Rate));
	Bytes.Reserve(44 + Data);
	auto Put = [&Bytes](uint32 Value, int32 Width) { Bytes.Append(reinterpret_cast<const uint8*>(&Value), Width); };
	Bytes.Append(reinterpret_cast<const uint8*>("RIFF"), 4);
	Put(36 + Data, 4);
	Bytes.Append(reinterpret_cast<const uint8*>("WAVEfmt "), 8);
	Put(16, 4);
	Put(1, 2);
	Put(Channels, 2);
	Put(Hertz, 4);
	Put(Hertz * Channels * 2, 4);
	Put(Channels * 2, 2);
	Put(16, 2);
	Bytes.Append(reinterpret_cast<const uint8*>("data"), 4);
	Put(Data, 4);
	for (const float Sample : Samples)
	{
		Put(static_cast<uint16>(static_cast<int16>(FMath::RoundToInt(FMath::Clamp(Sample, -1.f, 1.f) * 32767.f))), 2);
	}
	return FFileHelper::SaveArrayToFile(Bytes, *File);
}

int32 GlpTune::SelfTest(TArray<FString>& Failures, const FString& Own)
{
	int32 Checks = 0;
	auto Check = [&Checks, &Failures](bool bHolds, const TCHAR* What)
	{
		Checks++;
		if (!bHolds)
		{
			Failures.Add(FString::Printf(TEXT("tune: %s"), What));
		}
	};
	// Three seconds of a sine behind three measuring windows of silence, two channels.
	constexpr float Rate = 44100.f;
	TArray<float> Sine;
	const int32 Silence = static_cast<int32>(WindowSeconds * Rate) * 3;
	Sine.SetNumZeroed((Silence + static_cast<int32>(3.f * Rate)) * 2);
	for (int32 i = Silence * 2; i < Sine.Num(); i++)
	{
		Sine[i] = 0.5f * FMath::Sin(2.f * UE_PI * 441.f * ((i / 2) / Rate));
	}
	Check(FMath::IsNearlyEqual(Loudness(Sine, 2, Rate), 0.3536f, 0.004f), TEXT("a sine of half the scale is 0.354 loud, whatever silence stands before it"));
	Fit(Sine, 2, Rate, 0.1f);
	Check(FMath::IsNearlyEqual(Sine.Num() / (2.f * Rate), 3.f, 0.01f) && FMath::IsNearlyEqual(Loudness(Sine, 2, Rate), 0.1f, 0.002f), TEXT("the silence goes and the rest is as loud as asked"));
	Fit(Sine, 2, Rate, 5.f);
	float Peak = 0.f;
	for (const float Sample : Sine)
	{
		Peak = FMath::Max(Peak, FMath::Abs(Sample));
	}
	Check(Peak <= 0.971f, TEXT("no peak goes over full scale"));
	// Out and in again through Windows' decoders.
	const FString File = FPaths::Combine(FPaths::ProjectSavedDir(), TEXT("glp-tune-test.wav"));
	TArray<float> Back;
	int32 Channels = 0;
	float Hertz = 0.f;
	Check(Write(File, Sine, 2, Rate) && Read(File, Back, Channels, Hertz) && Channels == 2 && Hertz == Rate && FMath::Abs(Back.Num() - Sine.Num()) <= 4 && FMath::IsNearlyEqual(Back[1000], Sine[1000], 0.001f),
		TEXT("Windows reads what is written"));
	// Six channels with a tone in the third alone, a film's centre: both ears are to hear it.
	TArray<float> Film;
	Film.SetNumZeroed(2 * static_cast<int32>(Rate) * 6);
	for (int32 i = 2; i < Film.Num(); i += 6)
	{
		Film[i] = 0.5f * FMath::Sin(2.f * UE_PI * 441.f * ((i / 6) / Rate));
	}
	TArray<float> Ears[2];
	if (Write(File, Film, 6, Rate) && Read(File, Back, Channels, Hertz) && Channels == 2)
	{
		for (int32 i = 0; i < Back.Num(); i++)
		{
			Ears[i % 2].Add(Back[i]);
		}
	}
	Check(FMath::Min(Loudness(Ears[0], 1, Rate), Loudness(Ears[1], 1, Rate)) > 0.05f, TEXT("the voice in the middle of a film's sound reaches both ears"));
	IFileManager::Get().Delete(*File, false, true, true);
	Check(!Read(FPaths::Combine(FPaths::ProjectSavedDir(), TEXT("glp-no-such-file.mp3")), Back, Channels, Hertz), TEXT("a file that is not there is refused"));
	Check(Read(Own, Back, Channels, Hertz) && Loudness(Back, Channels, Hertz) > 0.02f, TEXT("the game's own tune can be measured"));
	return Checks;
}
