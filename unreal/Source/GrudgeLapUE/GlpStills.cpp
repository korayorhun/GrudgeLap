#include "GlpStills.h"

#include "Components/MeshComponent.h"
#include "EngineUtils.h"
#include "GlpDaylight.h"
#include "GlpSpace.h"
#include "HAL/IConsoleManager.h"
#include "Misc/FileHelper.h"

DEFINE_LOG_CATEGORY_STATIC(LogGlpStills, Log, All);

#if WITH_EDITOR
namespace
{
	// For trials of a look (exec=glp.Material:Plants-tree_aspen*:Gloss:0.3): one parameter of the materials on every actor whose label matches, for this start of the game only.
	FAutoConsoleCommandWithWorldAndArgs MaterialTrial(TEXT("glp.Material"), TEXT("<label, with wildcards> <parameter> <value>"),
		FConsoleCommandWithWorldAndArgsDelegate::CreateLambda([](const TArray<FString>& Words, UWorld* World)
		{
			if (Words.Num() != 3 || !World)
			{
				return;
			}
			int32 Meshes = 0;
			for (TActorIterator<AActor> Actor(World); Actor; ++Actor)
			{
				if (Actor->GetActorLabel().MatchesWildcard(Words[0]))
				{
					Actor->ForEachComponent<UMeshComponent>(false, [&Words, &Meshes](UMeshComponent* Mesh)
					{
						Mesh->SetScalarParameterValueOnMaterials(*Words[1], FCString::Atof(*Words[2]));
						++Meshes;
					});
				}
			}
			UE_LOG(LogGlpStills, Log, TEXT("glp.Material: %s = %s on %d mesh(es) of %s"), *Words[1], *Words[2], Meshes, *Words[0]);
		}));

	// For measuring what a group of things costs the card (exec=glp.Show:Plants-mat*|Plants-floor*:0): every actor whose label matches one of the patterns is hidden or shown again.
	FAutoConsoleCommandWithWorldAndArgs ShowTrial(TEXT("glp.Show"), TEXT("<labels, with wildcards, parted by |> <0 or 1>"),
		FConsoleCommandWithWorldAndArgsDelegate::CreateLambda([](const TArray<FString>& Words, UWorld* World)
		{
			if (Words.Num() != 2 || !World)
			{
				return;
			}
			TArray<FString> Labels;
			Words[0].ParseIntoArray(Labels, TEXT("|"));
			const bool bShown = FCString::Atoi(*Words[1]) != 0;
			int32 Actors = 0;
			for (TActorIterator<AActor> Actor(World); Actor; ++Actor)
			{
				if (Labels.ContainsByPredicate([&Actor](const FString& Label) { return Actor->GetActorLabel().MatchesWildcard(Label); }))
				{
					Actor->SetActorHiddenInGame(!bShown);
					++Actors;
				}
			}
			UE_LOG(LogGlpStills, Log, TEXT("glp.Show: %d actor(s) of %s %s"), Actors, *Words[0], bShown ? TEXT("shown") : TEXT("hidden"));
		}));
}
#endif

TArray<FGlpStill> GlpStills::Load(const FString& File)
{
	TArray<FGlpStill> Stills;
	TArray<FString> Lines;
	if (!FFileHelper::LoadFileToStringArray(Lines, *File))
	{
		UE_LOG(LogGlpStills, Error, TEXT("-GlpStills: %s cannot be read"), *File);
		return Stills;
	}
	for (const FString& Line : Lines)
	{
		FString Text = Line;
		if (int32 Comment = INDEX_NONE; Text.FindChar(TEXT('#'), Comment))
		{
			Text.LeftInline(Comment);
		}
		TArray<FString> Words;
		Text.ParseIntoArrayWS(Words);
		if (Words.IsEmpty())
		{
			continue;
		}
		FGlpStill Still;
		TOptional<FVector> Eye;
		TOptional<FVector> At;
		float Fov = 50.f;
		for (const FString& Word : Words)
		{
			FString Key, Value;
			if (!Word.Split(TEXT("="), &Key, &Value))
			{
				UE_LOG(LogGlpStills, Warning, TEXT("\"%s\": key=value wanted"), *Word);
				continue;
			}
			const TArray<double> V = GlpSpace::Numbers(Value);
			if (Key == TEXT("name"))
			{
				Still.Name = FPaths::MakeValidFileName(Value);
			}
			else if (Key == TEXT("eye") && V.Num() == 3)
			{
				Eye = FVector(V[0], V[1], V[2]);
			}
			else if (Key == TEXT("at") && V.Num() == 3)
			{
				At = FVector(V[0], V[1], V[2]);
			}
			else if (Key == TEXT("fov"))
			{
				Fov = FCString::Atof(*Value);
				Still.Fov = Fov;
			}
			else if (Key == TEXT("orbit") && V.Num() == 3)
			{
				Still.Orbit = FVector(V[0], V[1], V[2]);
			}
			else if (Key == TEXT("view"))
			{
				Still.View = Value == TEXT("chase") ? EGlpView::Chase : Value == TEXT("film") ? EGlpView::Film : EGlpView::Cockpit;
			}
			else if (Key == TEXT("light"))
			{
				Still.Light = GlpLook::ParseChoice(Value);
			}
			else if (Key == TEXT("clock"))
			{
				Still.Clock = static_cast<float>(GlpDaylight::Parse(Value));
			}
			else if (Key == TEXT("weather"))
			{
				Still.Weather = FCString::Atoi(*Value);
			}
			else if (Key == TEXT("car"))
			{
				Still.Car = FCString::Atoi(*Value);
			}
			else if (Key == TEXT("look") && V.Num() == 2)
			{
				Still.Look = FVector2D(V[0], V[1]);
			}
			else if (Key == TEXT("lean") && V.Num() == 3)
			{
				Still.Lean = FVector(V[0], V[1], V[2]);
			}
			else if (Key == TEXT("turn"))
			{
				Still.Turn = FCString::Atof(*Value);
			}
			else if (Key == TEXT("drive") && V.Num() >= 3)
			{
				Still.Drive = FVector4(V[0], V[1], V[2], V.Num() > 3 ? V[3] : 0.0);
			}
			else if (Key == TEXT("settle"))
			{
				Still.Settle = FCString::Atof(*Value);
			}
			else if (Key == TEXT("exec"))
			{
				Value.Replace(TEXT(":"), TEXT(" ")).ParseIntoArray(Still.Commands, TEXT(";"));
			}
			else
			{
				UE_LOG(LogGlpStills, Warning, TEXT("\"%s\" is not understood"), *Word);
			}
		}
		if (Eye && At)
		{
			FGlpShot Shot;
			Shot.Location = GlpSpace::SimToUnreal(Eye.GetValue());
			Shot.Rotation = FRotationMatrix::MakeFromXZ(GlpSpace::SimToUnreal(At.GetValue()) - Shot.Location, FVector::UpVector).ToQuat();
			Shot.HorizontalFov = GlpSpace::HorizontalFov(Fov);
			Still.Camera = Shot;
		}
		if (Still.Name.IsEmpty())
		{
			Still.Name = FString::Printf(TEXT("still_%02d"), Stills.Num());
		}
		Stills.Add(Still);
	}
	UE_LOG(LogGlpStills, Log, TEXT("%d stills in %s"), Stills.Num(), *File);
	return Stills;
}
