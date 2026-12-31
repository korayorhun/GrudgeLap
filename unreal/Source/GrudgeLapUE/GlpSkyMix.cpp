#include "GlpSkyMix.h"

#include "Async/Async.h"
#include "CanvasItem.h"
#include "CanvasTypes.h"
#include "Components/StaticMeshComponent.h"
#include "ContentStreaming.h"
#include "EngineUtils.h"
#include "GlpSpace.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"
#include "Serialization/MemoryReader.h"
#include "TextureResource.h"

DEFINE_LOG_CATEGORY_STATIC(LogGlpSky, Log, All);

namespace
{
	/** The painted picture is as large as the photographs: 90 degrees up, and once round. */
	constexpr int32 Wide = 8192;
	constexpr int32 High = 2048;
	/** Where the sun stands in it, a share of its width. */
	constexpr double SunPlace = 0.6;
	/** So many frames for one painting: a quarter of a millisecond each instead of two at once. */
	constexpr int32 Slices = 8;
	/** A photograph is not moved for less than this, so that at its own hour it hangs as the level has it; nor by more than that, for what it has at its foot is pulled out over the gap. Degrees. */
	constexpr double Still = 0.8;
	constexpr double Furthest = 6.0;

	/** The files of Scripts/world/sky_clock.py: this, how it is laid out, and the picture's blocks (BC7). */
	constexpr uint32 FileMark = 0x59534C47;   // "GLSY"

	FLinearColor ColourOf(const TArray<double>& V)
	{
		return V.Num() == 3 ? FLinearColor(static_cast<float>(V[0]), static_cast<float>(V[1]), static_cast<float>(V[2])) : FLinearColor::Black;
	}

	FLinearColor Logs(const FLinearColor& From, const FLinearColor& To, float Share)
	{
		const auto One = [Share](float A, float B) { return FMath::Exp(FMath::Lerp(FMath::Loge(FMath::Max(A, 1.0e-6f)), FMath::Loge(FMath::Max(B, 1.0e-6f)), Share)); };
		return FLinearColor(One(From.R, To.R), One(From.G, To.G), One(From.B, To.B));
	}

	/**
	 * Two lights in a picture's own unit, each in its share, as the canvas mixes the pictures: these hold light as light / (1 + light) (dress.py, SKY_HLSL), and mixed so the bright of the two counts for less.
	 * Mixed as lights the air before the hills stood brighter than the sky behind them.
	 */
	double Mixed(double A, double B, double Share)
	{
		const double Held = FMath::Min(FMath::Lerp(A / (1.0 + A), B / (1.0 + B), Share), 0.985);
		return Held / (1.0 - Held);
	}

	FLinearColor Mixed(const FLinearColor& A, const FLinearColor& B, float Share)
	{
		return FLinearColor(static_cast<float>(Mixed(A.R, B.R, Share)), static_cast<float>(Mixed(A.G, B.G, Share)), static_cast<float>(Mixed(A.B, B.B, Share)));
	}

	FLinearColor Over(const FLinearColor& A, const FLinearColor& B)
	{
		return FLinearColor(A.R / FMath::Max(B.R, 1.0e-6f), A.G / FMath::Max(B.G, 1.0e-6f), A.B / FMath::Max(B.B, 1.0e-6f));
	}
}

FGlpSkyMix::~FGlpSkyMix()
{
	for (const FPicture* Picture : Held)
	{
		if (Picture && Picture->Own.IsValid())
		{
			Picture->Own->SetForceMipLevelsToBeResident(-1.f);
		}
	}
}

bool FGlpSkyMix::FPicture::IsWhole() const
{
	UTexture2D* const Now = Picture();
	return Now && (!Own.IsValid() || Now->IsFullyStreamedIn());
}

bool FGlpSkyMix::Find(UWorld* World)
{
	if (!Pictures.IsEmpty())
	{
		return Dome.IsValid();
	}
	const UStaticMeshComponent* Pattern = nullptr;
	TMap<int32, FString> Turns;
	for (AActor* Actor : TActorRange<AActor>(World))
	{
		const UStaticMeshComponent* Mesh = Actor->ActorHasTag(TEXT("GLP.Sky")) ? Actor->FindComponentByClass<UStaticMeshComponent>() : nullptr;
		UMaterialInterface* Material = Mesh ? Mesh->GetMaterial(0) : nullptr;
		if (!Material)
		{
			continue;
		}
		TUniquePtr<FPicture> Picture = MakeUnique<FPicture>();
		FLinearColor White = FLinearColor::White;
		float Gain = 1.f;
		Material->GetVectorParameterValue(FHashedMaterialParameterInfo(TEXT("White")), White);
		if (const UMaterialInstanceDynamic* OfTheHour = Cast<UMaterialInstanceDynamic>(Material))
		{
			// The game's own instance over the level's: its gain is the hour's (ApplyWeather).
			OfTheHour->Parent->GetScalarParameterValue(FHashedMaterialParameterInfo(TEXT("Gain")), Gain);
		}
		else
		{
			Material->GetScalarParameterValue(FHashedMaterialParameterInfo(TEXT("Gain")), Gain);
		}
		Picture->White = White * Gain;
		Material->GetScalarParameterValue(FHashedMaterialParameterInfo(TEXT("Form")), Picture->Form);
		float Drift = 0.f;
		Material->GetScalarParameterValue(FHashedMaterialParameterInfo(TEXT("Drift")), Drift);
		Picture->Drift = Drift;
		UTexture* Found = nullptr;
		Material->GetTextureParameterValue(FHashedMaterialParameterInfo(TEXT("Picture")), Found);
		Picture->Own = Cast<UTexture2D>(Found);
		for (const FName& Tag : Actor->Tags)
		{
			FString Name, Value;
			const FString Text = Tag.ToString();
			if (!Text.Split(TEXT("="), &Name, &Value))
			{
				if (Text.StartsWith(TEXT("GLP.Sky.")))
				{
					Picture->Name = Text.RightChop(8);
				}
				continue;
			}
			const TArray<double> V = GlpSpace::Numbers(Value);
			if (Name == TEXT("GLP.SkySun") && V.Num() == 2)
			{
				Picture->SunAt = V[0];
				Picture->SunUp = V[1];
			}
			else if (Name == TEXT("GLP.SkyHaze"))
			{
				Picture->Haze = ColourOf(V);
			}
			else if (Name == TEXT("GLP.SkyLight"))
			{
				Picture->Mean = ColourOf(V);
			}
			else if (Name == TEXT("GLP.SkyFill"))
			{
				Picture->Fill = ColourOf(V);
			}
			else if (Name == TEXT("GLP.SkyShadows"))
			{
				Picture->Shadows = ColourOf(V);
			}
			else if (Name.StartsWith(TEXT("GLP.SkyRound")))
			{
				Picture->Round.Add(FCString::Atod(*Name.RightChop(12)), V);
			}
		}
		if (Picture->Name.IsEmpty() || !Picture->Own.IsValid())
		{
			continue;
		}
		if (Picture->Name == TEXT("day") || Picture->Name.StartsWith(TEXT("day.")))
		{
			// The day's domes say nothing of their sun: they stand turned to the level's (dress.py), or in the mirror about it (ApplyWeather).
			Picture->bClouds = true;
			const double Angle = Actor->GetActorRotation().Yaw;
			const double Sun = 143.9 + 90.0;
			Picture->SunAt = FMath::Frac((Actor->GetActorScale3D().Y < 0.0 ? Angle - Sun : Sun - Angle) / 360.0 + 2.0);
			Turns.Add(FMath::Max(1, FCString::Atoi(*Picture->Name.RightChop(4))), Picture->Name);
			Pattern = Picture->Name == TEXT("day") ? Mesh : Pattern;
		}
		Picture->bMoon = Picture->Name == TEXT("night") || Picture->Name == TEXT("grey_night");
		Picture->bFollows = Picture->Name == TEXT("night") || Picture->Name.StartsWith(TEXT("sunrise")) || Picture->Name.StartsWith(TEXT("dusk"));
		Pictures.Add(MoveTemp(Picture));
	}
	Turns.KeySort(TLess<int32>());
	Turns.GenerateValueArray(Days);
	if (!Pattern)
	{
		return false;
	}
	for (const TCHAR* Name : { TEXT("dawn"), TEXT("first"), TEXT("sunset"), TEXT("evening") })
	{
		TUniquePtr<FPicture> Picture = MakeUnique<FPicture>();
		Picture->Name = Name;
		const FString File = FPaths::Combine(FPaths::ProjectContentDir(), TEXT("TimeOfDay"), FString(Name) + TEXT(".sky"));
		if (!IFileManager::Get().FileExists(*File))
		{
			UE_LOG(LogGlpSky, Warning, TEXT("no %s: another photograph stands in for it (Scripts/world/sky_clock.py)"), *File);
			continue;
		}
		Pictures.Add(MoveTemp(Picture));
	}

	FActorSpawnParameters How;
	How.ObjectFlags |= RF_Transient;
	const AActor* Level = Pattern->GetOwner();
	AStaticMeshActor* Made = World->SpawnActor<AStaticMeshActor>(Level->GetActorLocation(), FRotator::ZeroRotator, How);
	UStaticMeshComponent* Ball = Made->GetStaticMeshComponent();
	Ball->SetMobility(EComponentMobility::Movable);
	Ball->SetStaticMesh(Pattern->GetStaticMesh());
	Ball->SetCastShadow(false);
	Ball->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Ball->bAffectDistanceFieldLighting = false;
	Ball->bAffectDynamicIndirectLighting = false;
	Ball->bVisibleInRayTracing = false;
	Ball->bUseAsOccluder = false;
	Made->SetActorScale3D(Level->GetActorScale3D().GetAbs());
	Shown.Reset(UMaterialInstanceDynamic::Create(Pattern->GetMaterial(0)->GetBaseMaterial(), GetTransientPackage()));
	Ball->SetMaterial(0, Shown.Get());
	Ball->MarkRenderStateDirty();
	Made->Tags.Add(TEXT("GLP.Sky"));   // ApplyWeather puts it out of sight with the others, and the storm finds it
	Made->SetActorHiddenInGame(true);
	Dome = Made;
	return true;
}

FGlpSkyMix::FPicture* FGlpSkyMix::Of(const TCHAR* Name, int32 Turn)
{
	const FString Wanted = FCString::Strcmp(Name, TEXT("day")) == 0 && !Days.IsEmpty() ? Days[FMath::Abs(Turn) % Days.Num()] : FString(Name);
	const auto Find = [this](const FString& What) -> FPicture*
	{
		const TUniquePtr<FPicture>* Found = Pictures.FindByPredicate([&What](const TUniquePtr<FPicture>& One) { return One->Name == What; });
		return Found ? Found->Get() : nullptr;
	};
	if (FPicture* Found = Find(Wanted))
	{
		return Found;
	}
	// What a level or a folder has not got is stood in for by the one next to it.
	const TCHAR* Instead = Wanted == TEXT("dawn") || Wanted == TEXT("first") || Wanted.StartsWith(TEXT("sunrise")) ? TEXT("sunrise") : Wanted == TEXT("rain") ? TEXT("grey") : Wanted == TEXT("grey_night") ? TEXT("night") : TEXT("dusk");
	FPicture* const Found = Find(Instead);
	return Found ? Found : Pictures[0].Get();
}

void FGlpSkyMix::Read(FPicture& Picture)
{
	if (Picture.Own.IsValid() || Picture.File)
	{
		return;
	}
	if (!Picture.Bytes.IsValid())
	{
		Picture.Bytes = Async(EAsyncExecution::ThreadPool, [File = FPaths::Combine(FPaths::ProjectContentDir(), TEXT("TimeOfDay"), Picture.Name + TEXT(".sky"))]
		{
			TArray<uint8> Bytes;
			FFileHelper::LoadFileToArray(Bytes, *File);
			return Bytes;
		});
	}
}

void FGlpSkyMix::Take(FPicture& Picture)
{
	if (Picture.Own.IsValid() || Picture.File)
	{
		return;
	}
	Read(Picture);
	const TArray<uint8> Bytes = Picture.Bytes.Consume();
	FMemoryReader Reader(Bytes);
	uint32 Mark = 0;
	int32 Across = 0, Down = 0, Steps = 0;
	float SunAt = 0.f, SunUp = 0.f, RoundUp = 0.f;
	FVector3f White, Haze, Mean;
	Reader << Mark << Across << Down << SunAt << SunUp << White << Haze << Mean << RoundUp << Steps;
	TArray<double> Round;
	for (int32 i = 0; i < Steps * 3 && !Reader.IsError(); i++)
	{
		float One = 0.f;
		Reader << One;
		Round.Add(One);
	}
	const int64 Size = static_cast<int64>(Across) * Down;   // a byte a texel
	if (Reader.IsError() || Mark != FileMark || Across <= 0 || Across > Wide || Down <= 0 || Down > High || Reader.Tell() + Size != Bytes.Num())
	{
		UE_LOG(LogGlpSky, Error, TEXT("%s.sky cannot be read (%d bytes)"), *Picture.Name, Bytes.Num());
		// Something hangs in its place, and dark.
		Picture.File.Reset(UTexture2D::CreateTransient(4, 4, PF_B8G8R8A8));
		Picture.File->UpdateResource();
		return;
	}
	Picture.SunAt = SunAt;
	Picture.SunUp = SunUp;
	Picture.White = FLinearColor(White);
	Picture.Haze = FLinearColor(Haze);
	Picture.Mean = FLinearColor(Mean);
	Picture.Round.Add(RoundUp, MoveTemp(Round));
	UTexture2D* Made = UTexture2D::CreateTransient(Across, Down, PF_BC7);
	Made->SRGB = true;
	Made->Filter = TF_Bilinear;
	Made->AddressX = TA_Wrap;
	Made->AddressY = TA_Clamp;
	Made->NeverStream = true;
	FByteBulkData& Data = Made->GetPlatformData()->Mips[0].BulkData;
	FMemory::Memcpy(Data.Lock(LOCK_READ_WRITE), Bytes.GetData() + Reader.Tell(), Size);
	Data.Unlock();
	Made->UpdateResource();
	Picture.File.Reset(Made);
}

void FGlpSkyMix::Hold(const FPicture* First, const FPicture* Second, const FPicture* Third)
{
	const FPicture* const Wanted[] = { First, Second, Third };
	for (const FPicture* Was : Held)
	{
		if (Was && Was->Own.IsValid() && !MakeArrayView(Wanted).Contains(Was))
		{
			Was->Own->SetForceMipLevelsToBeResident(-1.f);
		}
	}
	for (int32 i = 0; i < 3; i++)
	{
		if (Wanted[i] && Wanted[i]->Own.IsValid() && !MakeArrayView(Held).Contains(Wanted[i]))
		{
			Wanted[i]->Own->SetForceMipLevelsToBeResident(1.0e9f);
		}
	}
	for (int32 i = 0; i < 3; i++)
	{
		Held[i] = Wanted[i];
	}
}

double FGlpSkyMix::Raised(const FPicture& Picture, const FAsked& Asked)
{
	if (!Picture.bFollows)
	{
		return 0.0;
	}
	const double Off = (Picture.bMoon ? Asked.MoonUp : Asked.SunUp) - Picture.SunUp;
	return FMath::Clamp(FMath::Sign(Off) * FMath::Max(FMath::Abs(Off) - Still, 0.0), -Furthest, Furthest);
}

bool FGlpSkyMix::FState::Same(const FState& Other) const
{
	return From == Other.From && To == Other.To && FMath::Abs(Share - Other.Share) < 0.003f && (Share > 0.f) == (Other.Share > 0.f) && (Share < 1.f) == (Other.Share < 1.f)
		&& FMath::Abs(FromRaised - Other.FromRaised) < 0.015 && FMath::Abs(ToRaised - Other.ToRaised) < 0.015 && FMath::Abs(Moon - Other.Moon) < 1.0e-5
		&& FMath::Abs(FromDrifted - Other.FromDrifted) < 1.0e-5 && FMath::Abs(ToDrifted - Other.ToDrifted) < 1.0e-5;
}

void FGlpSkyMix::Prepare(const TCHAR* Name, int32 Turn)
{
	FPicture* const Picture = Of(Name, Turn);
	Read(*Picture);
	Next = Picture;
}

void FGlpSkyMix::Paint(UWorld* World, const FState& State, int32 FirstRow, int32 Rows)
{
	FCanvas Painter(Canvas->GameThread_GetRenderTargetResource(), nullptr, World, World->GetFeatureLevel());
	const double Top = static_cast<double>(FirstRow) / High, Foot = static_cast<double>(FirstRow + Rows) / High;
	const auto Lay = [&](const FPicture& Picture, double Raised, double Drifted, float Share, bool bFirst)
	{
		const double Left = Picture.SunAt - SunPlace - (Picture.bMoon ? State.Moon : 0.0) + Drifted;
		const double Lower = Raised / 90.0;
		// What lies over the clouds of the day shines through in the alpha's share; a whole sky lets nothing through.
		FCanvasTileItem Tile(FVector2D(0.0, FirstRow), Picture.Picture()->GetResource(), FVector2D(Wide, Rows), FVector2D(Left, Top + Lower), FVector2D(Left + 1.0, Foot + Lower),
			FLinearColor(Share, Share, Share, Picture.bClouds ? Share : 0.f));
		// The second is added to the first, and adding leaves the alpha as it is: so the day's clouds go first.
		Tile.BlendMode = bFirst ? SE_BLEND_Opaque : SE_BLEND_Additive;
		Painter.DrawItem(Tile);
	};
	const bool bToFirst = State.To->bClouds && !State.From->bClouds;
	if (bToFirst && State.Share > 0.f)
	{
		Lay(*State.To, State.ToRaised, State.ToDrifted, State.Share, true);
		Lay(*State.From, State.FromRaised, State.FromDrifted, 1.f - State.Share, false);
	}
	else
	{
		Lay(*State.From, State.FromRaised, State.FromDrifted, 1.f - State.Share, true);
		if (State.Share > 0.f)
		{
			Lay(*State.To, State.ToRaised, State.ToDrifted, State.Share, false);
		}
	}
	Painter.Flush_GameThread();
}

void FGlpSkyMix::MixRound(const FState& State)
{
	const bool bFrom = !State.From->Round.IsEmpty(), bTo = !State.To->Round.IsEmpty();
	if (!bFrom && !bTo)
	{
		RoundCube.Reset();
		RoundOf = FState();
		return;
	}
	if (RoundCube && RoundOf.From == State.From && RoundOf.To == State.To && FMath::Abs(RoundOf.Share - State.Share) < 0.04f && FMath::Abs(RoundOf.Moon - State.Moon) < 1.0e-4
		&& (Hanging || FMath::Max(FMath::Abs(RoundOf.FromDrifted - State.FromDrifted), FMath::Abs(RoundOf.ToDrifted - State.ToDrifted)) < 2.0e-3) && !bRoundAlone == !Hanging)
	{
		return;
	}
	RoundOf = State;
	bRoundAlone = Hanging != nullptr;
	const float ToShare = !bTo ? 0.f : !bFrom ? 1.f : State.Share;
	const auto At = [&State](const FPicture& Picture, double Drifted, double Height, int32 Step, int32 Steps, int32 Colour)
	{
		// The nearest height there is: two skies of one kind have the same ones.
		const TArray<double>* Lights = nullptr;
		double Off = 1.0e9;
		for (const TPair<double, TArray<double>>& Row : Picture.Round)
		{
			if (FMath::Abs(Row.Key - Height) < Off)
			{
				Off = FMath::Abs(Row.Key - Height);
				Lights = &Row.Value;
			}
		}
		const double Shift = (FMath::Frac(Picture.SunAt - SunPlace - (Picture.bMoon ? State.Moon : 0.0) + Drifted)) * Steps;
		const double Place = Step + Shift;
		const int32 Left = FMath::FloorToInt32(Place);
		return FMath::Lerp((*Lights)[Left % Steps * 3 + Colour], (*Lights)[(Left + 1) % Steps * 3 + Colour], Place - Left);
	};
	TSortedMap<double, TArray<double>> Rows;
	for (const TPair<double, TArray<double>>& Row : (ToShare > 0.5f ? State.To : State.From)->Round)
	{
		const int32 Steps = Row.Value.Num() / 3;
		TArray<double>& Lights = Rows.Add(Row.Key);
		for (int32 i = 0; i < Steps * 3; i++)
		{
			// The drift of one that hangs alone is the material's, and the fog follows it (RoundDrift).
			const double A = bFrom ? At(*State.From, Hanging ? 0.0 : State.FromDrifted, Row.Key, i / 3, Steps, i % 3) : 0.0;
			const double B = bTo ? At(*State.To, Hanging ? 0.0 : State.ToDrifted, Row.Key, i / 3, Steps, i % 3) : 0.0;
			Lights.Add(Mixed(A, B, ToShare));
		}
	}
	// Three take turns: the renderer may still be drawing with the last one.
	Swap(Cubes[0], Cubes[1]);
	Swap(Cubes[1], Cubes[2]);
	Cubes[0].Reset(CubeOf(Rows, false, Cubes[0].Get()));
	RoundCube.Reset(Cubes[0].Get());
}

void FGlpSkyMix::Show(UWorld* World, const FAsked& Asked, bool bAtOnce)
{
	if (!Dome.IsValid() || Pictures.IsEmpty())
	{
		return;
	}
	FPicture* From = Of(Asked.From, Asked.Turn);
	FPicture* To = Of(Asked.To, Asked.Turn);
	Take(*From);
	if (To != From)
	{
		Read(*To);
		if (bAtOnce || Asked.Share > 0.f)
		{
			Take(*To);
		}
		else
		{
			To = From;
		}
	}
	FState State;
	State.From = From;
	State.To = To;
	State.Share = From == To ? 0.f : FMath::Clamp(Asked.Share, 0.f, 1.f);
	State.FromRaised = Raised(*From, Asked);
	State.ToRaised = Raised(*To, Asked);
	State.Moon = FRotator::NormalizeAxis(Asked.MoonBearing - Asked.SunBearing) / 360.0;
	State.FromDrifted = From->Drift * World->GetTimeSeconds() / 360.0;
	State.ToDrifted = To->Drift * World->GetTimeSeconds() / 360.0;
	Hold(From, To, Next);
	if (bAtOnce && !(From->IsWhole() && To->IsWhole()))
	{
		IStreamingManager::Get().StreamAllResources(0.5f);
	}
	Dome->SetActorHiddenInGame(false);

	// A photograph of the level's that hangs alone and as it was taken needs no painting: the day's first is twice as fine as the canvas.
	const FPicture* const Alone = State.Share <= 0.f && State.FromRaised == 0.0 && From->Own.IsValid() ? From : State.Share >= 1.f && State.ToRaised == 0.0 && To->Own.IsValid() ? To : nullptr;
	if (Alone)
	{
		Hanging = Alone;
		NextRow = -1;
		bCanvasWhole = false;
	}
	else
	{
		if (!Canvas)
		{
			UTextureRenderTarget2D* Made = NewObject<UTextureRenderTarget2D>(GetTransientPackage());
			Made->ClearColor = FLinearColor::Black;
			Made->bAutoGenerateMips = true;   // the light the sky lays on the land is taken from a small picture of it
			Made->Filter = TF_Trilinear;
			Made->AddressX = Made->MipsAddressU = TA_Wrap;
			Made->AddressY = Made->MipsAddressV = TA_Clamp;
			Made->InitCustomFormat(Wide, High, PF_FloatRGBA, true);
			Made->UpdateResourceImmediate(true);
			Canvas.Reset(Made);
			bCanvasWhole = false;
			NextRow = -1;
		}
		if (bAtOnce || (NextRow < 0 && !(bCanvasWhole && State.Same(Painting))))
		{
			Painting = State;
			NextRow = 0;
		}
		if (NextRow >= 0)
		{
			const int32 Rows = bAtOnce ? High : High / Slices;
			Paint(World, Painting, NextRow, Rows);
			NextRow += Rows;
			if (NextRow >= High)
			{
				NextRow = -1;
				bCanvasWhole = true;
				Canvas->UpdateResourceImmediate(false);   // its smaller pictures
			}
		}
		// Until it is painted from top to bottom, what hung before goes on hanging: the change is no more than a hundredth by then.
		Hanging = bCanvasWhole ? nullptr : Hanging ? Hanging : From;
	}

	// The pattern goes over evenly and the brightness by its logarithm: a dusk is a hundred times as bright as the evening after it, and evenly mixed there would be nothing of the second until the end.
	const FLinearColor FromWhite = From->White * Asked.FromGain, ToWhite = To->White * Asked.ToGain;
	WhiteNow = Logs(FromWhite, ToWhite, State.Share);
	Open = (From->bClouds ? 1.f - State.Share : 0.f) + (To->bClouds ? State.Share : 0.f);
	FillNow = FMath::Lerp(From->Fill, To->Fill, State.Share);
	ShadowsNow = To->bClouds ? To->Shadows : From->Shadows;
	const auto Unit = [&](FLinearColor FPicture::* Of)
	{
		const FLinearColor A = Over(From->*Of, From->White), B = Over(To->*Of, To->White);
		return (From->bClouds ? B : To->bClouds ? A : Mixed(A, B, State.Share)) * WhiteNow;
	};
	HazeNow = Unit(&FPicture::Haze);
	MeanNow = Unit(&FPicture::Mean);
	MixRound(State);

	const double Sun = Asked.SunBearing + 90.0;   // from +X towards +Y, as the picture runs
	Yaw = Sun - 360.0 * SunPlace;
	if (UMaterialInstanceDynamic* Material = Shown.Get())
	{
		Material->SetTextureParameterValue(TEXT("Picture"), Hanging ? static_cast<UTexture*>(Hanging->Picture()) : Canvas.Get());
		Material->SetScalarParameterValue(TEXT("Whole"), Hanging && !Hanging->bClouds ? 1.f : 0.f);
		const float Form = From->bClouds ? From->Form : To->bClouds ? To->Form : 1.f;
		Material->SetScalarParameterValue(TEXT("Form"), FMath::Lerp(1.f, Form, FMath::SmoothStep(0.5f, 1.f, Open)));
		Material->SetVectorParameterValue(TEXT("White"), WhiteNow);
		Material->SetScalarParameterValue(TEXT("Drift"), static_cast<float>(RoundDrift()));
	}
	Dome->SetActorRotation(FRotator(0.0, Hanging ? (Hanging->bMoon ? Asked.MoonBearing + 90.0 : Sun) - 360.0 * Hanging->SunAt : Yaw, 0.0));
}

void FGlpSkyMix::Hide()
{
	if (Dome.IsValid())
	{
		Dome->SetActorHiddenInGame(true);
	}
	if (UMaterialInstanceDynamic* Material = Shown.Get(); Material && Canvas && !Pictures.IsEmpty() && Pictures[0]->Own.IsValid())
	{
		Material->SetTextureParameterValue(TEXT("Picture"), Pictures[0]->Own.Get());
	}
	Next = Hanging = nullptr;
	Hold(nullptr, nullptr, nullptr);
	Canvas.Reset();
	Painting = RoundOf = FState();
	NextRow = -1;
	bCanvasWhole = false;
	RoundCube.Reset();
	for (const TUniquePtr<FPicture>& Picture : Pictures)
	{
		Picture->File.Reset();
	}
}

UTextureCube* FGlpSkyMix::CubeOf(const TSortedMap<double, TArray<double>>& Round, bool bMirrored, UTextureCube* Again)
{
	constexpr int32 Side = 64;
	TArray<double> Heights;
	Round.GetKeys(Heights);
	const int32 Steps = Heights.IsEmpty() ? 0 : Round[Heights[0]].Num() / 3;
	for (const TPair<double, TArray<double>>& Row : Round)
	{
		if (Row.Value.Num() != Steps * 3)
		{
			return nullptr;
		}
	}
	UTextureCube* Cube = Steps <= 1 ? nullptr : Again ? Again : UTextureCube::CreateTransient(Side, Side, PF_FloatRGBA);
	if (!Cube)
	{
		return nullptr;
	}
	Cube->SRGB = false;
	Cube->Filter = TF_Bilinear;
	FByteBulkData& Data = Cube->GetPlatformData()->Mips[0].BulkData;
	Data.Lock(LOCK_READ_WRITE);
	FFloat16Color* Texel = reinterpret_cast<FFloat16Color*>(Data.Realloc(Side * Side * 6 * sizeof(FFloat16Color)));
	for (int32 Face = 0; Face < 6; Face++)
	{
		for (int32 Row = 0; Row < Side; Row++)
		{
			for (int32 Column = 0; Column < Side; Column++)
			{
				// The graphics card's faces: +X, -X, +Y, -Y, +Z, -Z, each with its own right (S) and down (T).
				const double S = (Column + 0.5) / Side * 2.0 - 1.0, T = (Row + 0.5) / Side * 2.0 - 1.0;
				const FVector Ways[] = { FVector(1.0, -T, -S), FVector(-1.0, -T, S), FVector(S, 1.0, T), FVector(S, -1.0, -T), FVector(S, -T, 1.0), FVector(-S, -T, -1.0) };
				const FVector& Way = Ways[Face];
				const double At = FMath::Frac(FMath::Atan2(bMirrored ? -Way.Y : Way.Y, Way.X) / UE_DOUBLE_TWO_PI) * Steps + Steps - 0.5;
				const int32 Left = FMath::FloorToInt32(At);
				const double Up = FMath::RadiansToDegrees(FMath::Atan2(Way.Z, FVector2D(Way).Size()));
				int32 Upper = 0;
				while (Upper < Heights.Num() - 1 && Heights[Upper] < Up)
				{
					Upper++;
				}
				const int32 Lower = FMath::Max(Upper - 1, 0);
				const auto Between = [&Round, Steps, Left, Share = static_cast<float>(At - Left)](double Height)
				{
					const TArray<double>& Lights = Round[Height];
					const auto Step = [&Lights, Steps](int32 Which)
					{
						const int32 First = Which % Steps * 3;
						return FLinearColor(static_cast<float>(Lights[First]), static_cast<float>(Lights[First + 1]), static_cast<float>(Lights[First + 2]));
					};
					return FMath::Lerp(Step(Left), Step(Left + 1), Share);
				};
				const double Rise = Upper > Lower ? FMath::Clamp((Up - Heights[Lower]) / (Heights[Upper] - Heights[Lower]), 0.0, 1.0) : 0.0;
				*Texel++ = FFloat16Color(FMath::Lerp(Between(Heights[Lower]), Between(Heights[Upper]), static_cast<float>(Rise)));
			}
		}
	}
	Data.Unlock();
	Cube->UpdateResource();
	return Cube;
}
