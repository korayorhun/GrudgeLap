#include "GlpCarView.h"

#include "Components/RectLightComponent.h"
#include "Components/SpotLightComponent.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/Actor.h"
#include "GlpCockpits.h"
#include "GlpPaint.h"
#include "GlpSpace.h"
#include "Materials/MaterialInstanceDynamic.h"

namespace
{
	// Turns of the steering wheel per turn of the road wheels (CarView.SteeringRatio).
	constexpr float SteeringRatio = 12.f;

	// The lamp sockets' tags (Scripts/build_scene.py rig_car), in FGlpCarView::LampRest's order.
	const TCHAR* LampTags[] = { TEXT("GLP.LampHeadL"), TEXT("GLP.LampHeadR"), TEXT("GLP.LampTailL"), TEXT("GLP.LampTailR") };

	// The component tag of the unseen copies MarkGlass makes (0.80, FGlpCarView::IsMark).
	const FName MarkTag(TEXT("GLP.Mark"));

	// The tail lamps (0.77): the Godot version's TailRed, sRGB (1, 0.06, 0.03), linear; a 6 cd tail lamp through a 5 cm
	// lens, six times that braking (ECE R7: a stop lamp at least five times the tail lamp).
	const FLinearColor TailRed(1.f, 0.005f, 0.0023f);
	constexpr float TailCandela = 6.f;
	constexpr float BrakeCandela = 36.f;
	constexpr float TailLensCm = 5.f;
	constexpr float HeadLensCm = 7.f;

	bool HasTag(const AActor* Actor, const FString& Tag)
	{
		for (const FName& Name : Actor->Tags)
		{
			if (Name.ToString() == Tag)
			{
				return true;
			}
		}
		return false;
	}

	/** The actor or the nearest of its ancestors that satisfies Test, up to (not past) Stop. */
	const AActor* Ancestor(const AActor* Actor, const AActor* Stop, TFunctionRef<bool(const AActor*)> Test)
	{
		for (const AActor* A = Actor; A && A != Stop; A = A->GetAttachParentActor())
		{
			if (Test(A))
			{
				return A;
			}
		}
		return nullptr;
	}

	/** The material is the level's car paint: it has the Paint parameter (M_CarPaint, M_CarPaintSolid, M_CarPaintTextured). */
	bool WearsPaint(const UMaterialInterface* Material)
	{
		FLinearColor Current;
		return Material && Material->GetVectorParameterValue(FHashedMaterialParameterInfo(TEXT("Paint")), Current);
	}

	/**
	 * Another colour (linear) on an instance of the level's car paint. A paint in a texture (M_CarPaintTextured) keeps
	 * its Paint, the factor its texture is drawn with, and is told to draw Chosen instead through its mask (0.79:
	 * until then a traffic copy's colour multiplied the texture, and a navy 205 times beige was near black); a flat
	 * paint's Paint is the colour itself.
	 */
	void WearColour(UMaterialInstanceDynamic* Instance, const FLinearColor& Colour)
	{
		if (float Repainted = 0.f; Instance->GetScalarParameterValue(FHashedMaterialParameterInfo(TEXT("Repainted")), Repainted))
		{
			Instance->SetVectorParameterValue(TEXT("Chosen"), Colour);
			Instance->SetScalarParameterValue(TEXT("Repainted"), 1.f);
		}
		else
		{
			Instance->SetVectorParameterValue(TEXT("Paint"), Colour);
		}
	}
}

TUniquePtr<FGlpCarView> FGlpCarView::FromLevel(UWorld* World, FName RootTag)
{
	AActor* Root = nullptr;
	for (TActorIterator<AActor> It(World); It && !Root; ++It)
	{
		if (It->ActorHasTag(RootTag))
		{
			Root = *It;
		}
	}
	if (!Root)
	{
		return nullptr;
	}
	TUniquePtr<FGlpCarView> View = MakeUnique<FGlpCarView>();
	View->RootActor = Root;
	View->Wheels.SetNum(4);
	View->Spinners.SetNum(4);
	View->WheelRest.SetNum(4);
	View->SpinnerRest.SetNum(4);
	View->Owned.Add(Root);
	TArray<AActor*> Parts;
	Root->GetAttachedActors(Parts, true, true);
	for (AActor* Part : Parts)
	{
		View->Owned.Add(Part);
		for (int32 i = 0; i < 4; i++)
		{
			if (HasTag(Part, FString::Printf(TEXT("GLP.Wheel%d"), i)))
			{
				View->Wheels[i] = Part->GetRootComponent();
				View->WheelRest[i] = Part->GetRootComponent()->GetRelativeTransform();
				// The scar that a crash leaves on a wall reaches 60 cm before it (FGlpCrash::MoveTraces): it was painted on the front wheel that stood there too.
				TArray<USceneComponent*> Its;
				Part->GetRootComponent()->GetChildrenComponents(true, Its);
				Its.Add(Part->GetRootComponent());
				for (USceneComponent* One : Its)
				{
					if (UPrimitiveComponent* Drawn = Cast<UPrimitiveComponent>(One))
					{
						Drawn->SetReceivesDecals(false);
					}
				}
			}
			if (HasTag(Part, FString::Printf(TEXT("GLP.Spin%d"), i)))
			{
				View->Spinners[i] = Part->GetRootComponent();
				View->SpinnerRest[i] = Part->GetRootComponent()->GetRelativeTransform();
			}
		}
		if (HasTag(Part, TEXT("GLP.Steering")))
		{
			View->Steering = Part->GetRootComponent();
			View->SteeringRest = Part->GetRootComponent()->GetRelativeTransform();
		}
		if (HasTag(Part, TEXT("GLP.Dials")))
		{
			View->Dials = Part->GetRootComponent();
			View->DialsRest = Part->GetRootComponent()->GetRelativeTransform();
		}
		if (HasTag(Part, TEXT("GLP.Arms")))
		{
			View->Arms.Take(Part);
		}
		if (HasTag(Part, TEXT("GLP.Civilian")))
		{
			// The man in everyday clothes is there for the traffic's copies of this car (Clone).
			TArray<UStaticMeshComponent*> Civilian;
			Part->GetComponents<UStaticMeshComponent>(Civilian);
			for (UStaticMeshComponent* Mesh : Civilian)
			{
				Mesh->SetVisibility(false);
			}
		}
		for (const FName& Name : Part->Tags)
		{
			FString Gauge, Scale;
			if (!Name.ToString().Split(TEXT("="), &Gauge, &Scale) || !Gauge.RemoveFromStart(TEXT("GLP.Needle.")))
			{
				continue;
			}
			FNeedle Needle{ Part->GetRootComponent(), Part->GetRootComponent()->GetRelativeTransform(), Gauge };
			TArray<FString> Marks;
			Scale.ParseIntoArray(Marks, TEXT(","));
			for (const FString& Mark : Marks)
			{
				if (FString Value, Degrees; Mark.Split(TEXT(":"), &Value, &Degrees))
				{
					Needle.Scale.Add(FVector2f(FCString::Atof(*Value), FCString::Atof(*Degrees)));
				}
			}
			if (Needle.Scale.Num() > 1)
			{
				View->Needles.Add(MoveTemp(Needle));
			}
		}
		TArray<UStaticMeshComponent*> PartMeshes;
		Part->GetComponents<UStaticMeshComponent>(PartMeshes);
		for (UStaticMeshComponent* Mesh : PartMeshes)
		{
			View->TakeBrakeLamps(Mesh);
			// The windows and the lenses, by the level's one glass (Scripts/build_scene.py car_materials).
			for (int32 Slot = 0; Slot < Mesh->GetNumMaterials(); Slot++)
			{
				if (UMaterialInterface* Material = Mesh->GetMaterial(Slot); Material && Material->GetFName() == TEXT("M_Glass"))
				{
					View->Glass.Add({ Mesh, Slot, Material });
				}
				else if (WearsPaint(Material))
				{
					// The slots the showroom repaints (0.79).
					View->PaintSlots.Add({ Mesh, Slot, Material, nullptr });
				}
			}
		}
	}
	View->MeasureLamps();
	for (const AActor* Part : Parts)
	{
		if (HasTag(Part, TEXT("GLP.Civilian")))
		{
			continue;
		}
		const bool bOutside = Ancestor(Part, Root, [](const AActor* A)
		{
			if (HasTag(A, TEXT("GLP.OutsideOnly")))
			{
				return true;
			}
			for (int32 i = 0; i < 4; i++)
			{
				if (HasTag(A, FString::Printf(TEXT("GLP.Wheel%d"), i)))
				{
					return true;
				}
			}
			return false;
		}) != nullptr;
		if (bOutside)
		{
			TArray<UStaticMeshComponent*> Meshes;
			Part->GetComponents<UStaticMeshComponent>(Meshes);
			if (View->Arms.IsTaken() && HasTag(Part, TEXT("GLP.StillArms")))
			{
				// The figure's arms as they were made stay for the copies of this car (Clone gives each mesh a component of its own, which shows); here the arms that
				// hold the wheel stand in for them, shadow and all.
				for (UStaticMeshComponent* Mesh : Meshes)
				{
					Mesh->SetVisibility(false);
				}
				continue;
			}
			View->OutsideOnly.Append(Meshes);
		}
	}
	View->Shade.Lay(*Root, View->Body, View->Ground, View->WheelRest);
	return View;
}

TUniquePtr<FGlpCarView> FGlpCarView::Clone(UWorld* World, const FString& Name, const FLinearColor* Paint, UMaterialInterface* Override) const
{
	const AActor* Source = RootActor.Get();
	if (!Source)
	{
		return nullptr;
	}
	FActorSpawnParameters Params;
	Params.Name = MakeUniqueObjectName(World->GetCurrentLevel(), AActor::StaticClass(), FName(*Name));
	AActor* Copy = World->SpawnActor<AActor>(AActor::StaticClass(), FTransform::Identity, Params);
	USceneComponent* CopyRoot = NewObject<USceneComponent>(Copy, TEXT("Body"));
	CopyRoot->SetMobility(EComponentMobility::Movable);
	Copy->SetRootComponent(CopyRoot);
	CopyRoot->RegisterComponent();

	TUniquePtr<FGlpCarView> View = MakeUnique<FGlpCarView>();
	View->RootActor = Copy;
	View->Owned.Add(Copy);
	View->WheelRest = WheelRest;
	View->SpinnerRest = SpinnerRest;
	// The lamps' places as the level's car measured them (the copy's frame is its root's).
	for (int32 i = 0; i < 4; i++)
	{
		View->LampRest[i] = LampRest[i];
	}
	View->Body = Body;
	View->Ground = Ground;
	View->Wheels.SetNum(4);
	View->Spinners.SetNum(4);
	auto Frame = [Copy](const FString& FrameName, USceneComponent* Parent, const FTransform& Relative)
	{
		USceneComponent* Component = NewObject<USceneComponent>(Copy, FName(*FrameName));
		Component->SetMobility(EComponentMobility::Movable);
		Component->SetupAttachment(Parent);
		Component->SetRelativeTransform(Relative);
		Component->RegisterComponent();
		return Component;
	};
	for (int32 i = 0; i < 4; i++)
	{
		View->Wheels[i] = Frame(FString::Printf(TEXT("Wheel%d"), i), CopyRoot, WheelRest[i]);
		View->Spinners[i] = Frame(FString::Printf(TEXT("Spin%d"), i), View->Wheels[i].Get(), SpinnerRest[i]);
	}
	if (!Override)
	{
		// Not the ghost, which takes no light from anything.
		View->Shade.Lay(*Copy, Body, Ground, WheelRest);
	}

	// The wipers and the wheels go back to their rest first: a credit that ended in the middle of a sweep or of a bend left them turned, and the copy's front wheels
	// would have rolled about an axle askew by that angle. The next frame puts this car's own wheels where they belong.
	TurnNeedles([](const FString&) { return 0.f; });
	for (int32 i = 0; i < 4; i++)
	{
		if (USceneComponent* Wheel = Wheels[i].Get())
		{
			Wheel->SetRelativeTransform(WheelRest[i]);
		}
		if (USceneComponent* Spinner = Spinners[i].Get())
		{
			Spinner->SetRelativeTransform(SpinnerRest[i]);
		}
	}
	// The copy keeps the exterior and the wheels; the cabin is not seen through traffic or the ghost.
	const FTransform SourceRoot = Source->GetActorTransform();
	TArray<AActor*> Parts;
	Source->GetAttachedActors(Parts, true, true);
	// Who sits at the wheel: overall and helmet are the player's and his ghost's. Everybody else on the road wears what he put on in the morning, where the level has such a man for this car.
	const bool bCivilian = !Override && Parts.ContainsByPredicate([](const AActor* Part) { return HasTag(Part, TEXT("GLP.Civilian")); });
	int32 Count = 0;
	for (const AActor* Part : Parts)
	{
		if (HasTag(Part, bCivilian ? TEXT("GLP.Racer") : TEXT("GLP.Civilian")))
		{
			continue;
		}
		int32 WheelIndex = INDEX_NONE;
		int32 SpinIndex = INDEX_NONE;
		for (int32 i = 0; i < 4; i++)
		{
			if (Ancestor(Part, Source, [i](const AActor* A) { return HasTag(A, FString::Printf(TEXT("GLP.Spin%d"), i)); }))
			{
				SpinIndex = i;
			}
			else if (Ancestor(Part, Source, [i](const AActor* A) { return HasTag(A, FString::Printf(TEXT("GLP.Wheel%d"), i)); }))
			{
				WheelIndex = i;
			}
		}
		const bool bExterior = Ancestor(Part, Source, [](const AActor* A) { return HasTag(A, TEXT("GLP.Exterior")); }) != nullptr;
		if (SpinIndex == INDEX_NONE && WheelIndex == INDEX_NONE && !bExterior)
		{
			continue;
		}
		USceneComponent* Parent = SpinIndex != INDEX_NONE ? View->Spinners[SpinIndex].Get() : WheelIndex != INDEX_NONE ? View->Wheels[WheelIndex].Get() : CopyRoot;
		// Relative to the frame it moves with, measured in the imported car's rest pose.
		const FTransform ParentRest = SpinIndex != INDEX_NONE
			? SpinnerRest[SpinIndex] * WheelRest[SpinIndex] * SourceRoot
			: WheelIndex != INDEX_NONE ? WheelRest[WheelIndex] * SourceRoot : SourceRoot;
		TArray<UStaticMeshComponent*> Meshes;
		Part->GetComponents<UStaticMeshComponent>(Meshes);
		for (const UStaticMeshComponent* Mesh : Meshes)
		{
			if (IsMark(Mesh))
			{
				// Not a part of the car: a copy made after the car was driven from its seat in the rain would have worn
				// the panes' black over its windows.
				continue;
			}
			UStaticMeshComponent* CopyMesh = NewObject<UStaticMeshComponent>(Copy);
			CopyMesh->SetMobility(EComponentMobility::Movable);
			CopyMesh->SetStaticMesh(Mesh->GetStaticMesh());
			CopyMesh->SetupAttachment(Parent);
			CopyMesh->SetRelativeTransform(Mesh->GetComponentTransform().GetRelativeTransform(ParentRest));
			CopyMesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
			CopyMesh->bReceivesDecals = SpinIndex == INDEX_NONE && WheelIndex == INDEX_NONE;   // as on the level's own cars (FromLevel): the car's shade lay on its rims
			for (int32 Slot = 0; Slot < Mesh->GetNumMaterials(); Slot++)
			{
				UMaterialInterface* Material = Mesh->GetMaterial(Slot);
				// The level's paint, whatever the player chose for this car (Repaint): the copy is another car.
				if (UMaterialInterface* Factory = FactoryPaint(Mesh, Slot))
				{
					Material = Factory;
				}
				if (Override)
				{
					Material = Override;
				}
				else if (Paint && WearsPaint(Material))
				{
					UMaterialInstanceDynamic* Painted = UMaterialInstanceDynamic::Create(Material, CopyMesh);
					WearColour(Painted, *Paint);
					Material = Painted;
				}
				CopyMesh->SetMaterial(Slot, Material);
			}
			CopyMesh->SetCastShadow(Override == nullptr);
			if (!Override)
			{
				View->TakeBrakeLamps(CopyMesh);
			}
			CopyMesh->RegisterComponent();
			Count++;
		}
	}
	UE_LOG(LogTemp, Log, TEXT("car copy %s: %d meshes"), *Name, Count);
	return View;
}

void FGlpCarView::TakeBrakeLamps(UStaticMeshComponent* Mesh)
{
	for (int32 Slot = 0; Slot < Mesh->GetNumMaterials(); Slot++)
	{
		UMaterialInterface* Material = Mesh->GetMaterial(Slot);
		float Glow = 0.f;
		if (!Material || !Material->GetScalarParameterValue(FHashedMaterialParameterInfo(TEXT("Glow")), Glow))
		{
			continue;
		}
		// A lens that never lights (0.77): a front marker the model made of its brake lamps' material (the V8's, the
		// five's front indicators), which Scripts/prepare_model_car.py brake_parts sets apart.
		float Stop = 1.f;
		float Tail = 1.f;
		Material->GetScalarParameterValue(FHashedMaterialParameterInfo(TEXT("StopLamp")), Stop);
		Material->GetScalarParameterValue(FHashedMaterialParameterInfo(TEXT("TailLamp")), Tail);
		if (Stop <= 0.f && Tail <= 0.f)
		{
			continue;
		}
		// A copy's slot may hold the source's dynamic instance: each car gets its own, so one car braking lights no other.
		UMaterialInterface* Parent = Material;
		if (const UMaterialInstanceDynamic* Dynamic = Cast<UMaterialInstanceDynamic>(Material))
		{
			Parent = Dynamic->Parent;
		}
		UMaterialInstanceDynamic* Lamp = UMaterialInstanceDynamic::Create(Parent, Mesh);
		Mesh->SetMaterial(Slot, Lamp);
		BrakeLamps.Add(Lamp);
	}
}

FVector FGlpCarView::WheelHub(int32 Index) const
{
	const USceneComponent* Wheel = Wheels.IsValidIndex(Index) ? Wheels[Index].Get() : nullptr;
	return Wheel ? Wheel->GetComponentLocation() : FVector::ZeroVector;
}

void FGlpCarView::SetBraking(float Glow)
{
	const bool bNow = Glow > 0.5f;
	if (FMath::IsNearlyEqual(Glow, BrakeGlow) && bNow == bBraking)
	{
		return;
	}
	BrakeGlow = Glow;
	bBraking = bNow;
	ApplyTail();
}

void FGlpCarView::ApplyTail()
{
	// The lenses in the screen's light units (M_BrakeLamp): about a third of the screen's white braking (Glow), times the
	// lens's own red, bright in daylight and not a blown-out disc; while the lamps are lit a tail lamp's glow (Tail, 0.77).
	// The material takes each by its part: a tail lamp both, a centre high-mounted stop lamp the brake
	// alone (the Clio's lit red all night as if it braked), and on a textured lens only its red.
	// A lamp shines as brightly at noon as at midnight, and the lens's units are the screen's: so they rise with the camera's exposure. Opened up for the evening or the night it burns the bulb's place out and
	// leaves the red to the glass round it; at the noon's values in the night the lit lamps were red paint (0.97). By less than the stops, for a film gives way slowly, and with a ceiling: far above it the
	// whole lens is one white disc. The brake keeps its lead over the tail lamp.
	const float Open = FMath::Max(14.f - Lamps.Ev, 0.f);
	const float Brake = bBraking ? FMath::Min(3.f * FMath::Pow(2.f, 0.25f * Open), 8.f) : 0.f;
	const float Tail = Lamps.bCards ? FMath::Min(0.6f * FMath::Pow(2.f, 0.4f * Open), 2.8f) : 0.f;
	for (const TWeakObjectPtr<UMaterialInstanceDynamic>& Lamp : BrakeLamps)
	{
		if (UMaterialInstanceDynamic* L = Lamp.Get())
		{
			L->SetScalarParameterValue(TEXT("Glow"), Brake);
			L->SetScalarParameterValue(TEXT("Tail"), Tail);
		}
	}
	const float Candela = bBraking ? BrakeCandela : TailCandela;
	for (const TWeakObjectPtr<UStaticMeshComponent>& Glow : TailGlows)
	{
		GlpLamps::SetGlowLuminance(Glow.Get(), TailRed, GlpLamps::DiscLuminance(Candela, TailLensCm));
	}
	for (const TWeakObjectPtr<ULocalLightComponent>& Pool : TailPools)
	{
		// The tail lamps' red on the road behind: four times as much braking. (At 5 cd a lamp, the first value, the road came out a saturated red, at 0.9 a red spot.)
		if (ULocalLightComponent* Light = Pool.Get())
		{
			Light->SetIntensity(bBraking ? 4.f * TailPoolCandela : TailPoolCandela);
		}
	}
}

void FGlpCarView::MeasureLamps()
{
	// The body's box and the ground under the wheels in the root's frame (exterior and wheels), and the lamp sockets
	// where the level has them; the Godot version's box rule (CarView.BuildLamps) for any it lacks.
	const AActor* Root = RootActor.Get();
	if (!Root)
	{
		return;
	}
	const FTransform RootTransform = Root->GetActorTransform();
	TArray<AActor*> Parts;
	Root->GetAttachedActors(Parts, true, true);
	bool bFound[4] = {};
	float Lowest = TNumericLimits<float>::Max();
	for (const AActor* Part : Parts)
	{
		for (int32 i = 0; i < 4; i++)
		{
			if (HasTag(Part, LampTags[i]))
			{
				LampRest[i] = RootTransform.InverseTransformPosition(Part->GetActorLocation());
				bFound[i] = true;
			}
		}
		const bool bExterior = Ancestor(Part, Root, [](const AActor* A) { return HasTag(A, TEXT("GLP.Exterior")); }) != nullptr;
		const bool bWheel = Ancestor(Part, Root, [](const AActor* A)
		{
			for (int32 i = 0; i < 4; i++)
			{
				if (HasTag(A, FString::Printf(TEXT("GLP.Wheel%d"), i)))
				{
					return true;
				}
			}
			return false;
		}) != nullptr;
		if (!bExterior && !bWheel)
		{
			continue;
		}
		TArray<UStaticMeshComponent*> Meshes;
		Part->GetComponents<UStaticMeshComponent>(Meshes);
		for (UStaticMeshComponent* Mesh : Meshes)
		{
			if (!Mesh->GetStaticMesh())
			{
				continue;
			}
			const FBox Box = Mesh->CalcBounds(Mesh->GetComponentTransform().GetRelativeTransform(RootTransform)).GetBox();
			if (bExterior)
			{
				Body += Box;
			}
			else
			{
				Lowest = FMath::Min(Lowest, static_cast<float>(Box.Min.Z));
			}
		}
	}
	Ground = Lowest < TNumericLimits<float>::Max() ? Lowest : Body.IsValid ? static_cast<float>(Body.Min.Z) : -60.f;
	if (!Body.IsValid)
	{
		Body = FBox(FVector(-85.0, -220.0, Ground), FVector(85.0, 220.0, Ground + 140.0));
	}
	// The rule in the root's frame: a quarter of a metre in from the sides, 0.65 m up 2 cm ahead of the nose, 0.82 m up
	// 5 cm in from the tail, the tails a little wider.
	const double Side = FMath::Max(Body.GetExtent().X - 25.0, 30.0);
	const double Middle = Body.GetCenter().X;
	const FVector Rule[4] = { FVector(Middle - Side, Body.Min.Y - 2.0, Ground + 65.0), FVector(Middle + Side, Body.Min.Y - 2.0, Ground + 65.0),
		FVector(Middle - Side * 1.05, Body.Max.Y - 5.0, Ground + 82.0), FVector(Middle + Side * 1.05, Body.Max.Y - 5.0, Ground + 82.0) };
	for (int32 i = 0; i < 4; i++)
	{
		if (!bFound[i])
		{
			LampRest[i] = Rule[i];
		}
	}
}

void FGlpCarView::BuildLamps(const FGlpLampAssets& Assets, bool bPlayer, const FLinearColor& BeamColour)
{
	AActor* Root = RootActor.Get();
	USceneComponent* Frame = Root ? Root->GetRootComponent() : nullptr;
	if (!Frame)
	{
		return;
	}
	bLampsBuilt = true;
	// The nose is the root's -Y: a lamp facing ahead has its X there, its Y (right, the verge side of the low beam's
	// profile) along the root's +X and its Z up; a tail lamp faces +Y.
	const FQuat Ahead = FRotator(0.f, -90.f, 0.f).Quaternion();
	const FQuat Behind = FRotator(0.f, 90.f, 0.f).Quaternion();
	for (int32 i = 0; i < 2; i++)
	{
		// The glow 3 cm ahead of the lens, clear of the glass and the lamp's bowl.
		HeadGlows.Add(GlpLamps::Glow(Root, Frame, FTransform(Ahead, LampRest[i] + FVector(0.0, -3.0, 0.0)), Assets, BeamColour,
			GlpLamps::DiscLuminance(GlpLamps::LowBeamCandela, HeadLensCm), HeadLensCm, GlpLamps::EGlow::LowBeam));
	}
	for (int32 i = 2; i < 4; i++)
	{
		TailGlows.Add(GlpLamps::Glow(Root, Frame, FTransform(Behind, LampRest[i] + FVector(0.0, 3.0, 0.0)), Assets, TailRed,
			GlpLamps::DiscLuminance(TailCandela, TailLensCm), TailLensCm, GlpLamps::EGlow::Tail));
	}
	// The beams 8 cm ahead of the body's box, outside the bumper: no light on the bonnet and no shadow of the car's own
	// nose (the Godot version masks the car's layer out of its beams' shadows instead). Flat cones wide enough for the
	// profile: the IES pattern shapes the beam, and a cone falling off from the axis took 82 % off at 30 degrees.
	const double Front = Body.Min.Y - 8.0;
	if (bPlayer)
	{
		for (int32 i = 0; i < 2; i++)
		{
			// Not in the translucency lighting volume: its cells are a metre or two across, and a 20 kcd lamp in one lit the rain's
			// streaks and the wheels' spray white all round the car, behind it too. M_Rain lights each streak from these two
			// beams itself (MPC_Night, Scripts/build_scene.py RAIN_BEAMS_HLSL), and the night rain's volumetric fog shows them
			// in the air.
			USpotLightComponent* Beam = GlpLamps::Spot(Root, Frame, FTransform(Ahead, FVector(LampRest[i].X, Front, LampRest[i].Z)),
				GlpLamps::LowBeamCandela, BeamColour, 38.f, 42.f, 15000.f, true, Assets.LowBeam, false);
			if (Beam)
			{
				Beam->SetSourceRadius(6.f);
				Beam->SetVolumetricScatteringIntensity(1.5f);   // the Godot version's LightVolumetricFogEnergy
				// Through MegaLights the beams' shadows come from the virtual shadow maps, rasterised from the Nanite
				// geometry: traced against the ray tracing scene's coarser stand-in of the car's own nose, every shadow ray
				// past the screen traces' reach was blocked and the road went dark 7 m out.
				Beam->MegaLightsShadowMethod = EMegaLightsShadowMethod::VirtualShadowMap;
				Beam->MarkRenderStateDirty();
				Beams.Add(Beam);
			}
		}
		// The tail lamps' red on the road behind (0.92): flat lights a foot inside the tail, looking straight back as a lamp's lens
		// does: their light comes up from nothing under the car's tail, is brightest just behind the bumper and thins out over the next metres, as a photograph has it (tipped down it began at an edge;
		// at the bumper or tipped up it was a red patch by itself, away from the car). A spot at each lamp drew two red discs a metre behind the car whatever its cone,
		// and an omni light lit the cabin red through the rear window. One for each lamp (0.93): a single one as wide as the tail lay on a wet road as a red sheet.
		for (int32 i = 2; i < 4; i++)
		{
			URectLightComponent* Pool = NewObject<URectLightComponent>(Root);
			Pool->SetMobility(EComponentMobility::Movable);
			Pool->SetupAttachment(Frame);
			Pool->SetRelativeTransform(FTransform(FRotator(0.f, 90.f, 0.f), FVector(LampRest[i].X, Body.Max.Y - 32.0, LampRest[i].Z)));
			Pool->SetIntensityUnits(ELightUnits::Candelas);
			Pool->SetIntensity(TailPoolCandela);
			Pool->SetLightColor(FLinearColor::FromSRGBColor(FColor(255, 20, 10)));
			Pool->SetSourceWidth(45.f);
			Pool->SetSourceHeight(14.f);
			Pool->SetBarnDoorAngle(88.f);
			Pool->SetBarnDoorLength(1.f);
			Pool->SetAttenuationRadius(700.f);
			Pool->SetCastShadows(false);
			Pool->SetSpecularScale(0.5f);
			Pool->SetLightingChannels(false, false, true);   // the ground's own channel (AGlpGame::BeginPlay): from inside the tail it lit the bumper like a light bar (0.93)
			Pool->SetVolumetricScatteringIntensity(0.5f);
			Pool->bAllowMegaLights = true;
			Pool->RegisterComponent();
			TailPools.Add(Pool);
		}
	}
	else
	{
		// A drone's single beam between its lamps (the Godot version's Headlamps): both lamps' light, gone past 300 m, never
		// with shadows, under MegaLights too, as in Godot (traced against the ray tracing scene's stand-in of its own nose, it
		// lit only the first metres).
		const FVector At(0.5 * (LampRest[0].X + LampRest[1].X), Front, 0.5 * (LampRest[0].Z + LampRest[1].Z));
		if (USpotLightComponent* Beam = GlpLamps::Spot(Root, Frame, FTransform(Ahead, At), 2.f * GlpLamps::LowBeamCandela, BeamColour,
			38.f, 42.f, 12000.f, false, Assets.LowBeam, false))
		{
			Beam->SetSourceRadius(10.f);
			Beam->SetMaxDrawDistance(30000.f);
			Beam->SetMaxDistanceFadeRange(5000.f);
			Beams.Add(Beam);
		}
	}
	UE_LOG(LogTemp, Log, TEXT("lamps made on %s: %d beam(s), %d glows, the right head lamp at (%.0f, %.0f, %.0f) cm, the body from %.0f to %.0f cm"),
		*Root->GetName(), Beams.Num(), HeadGlows.Num() + TailGlows.Num(), LampRest[1].X, LampRest[1].Y, LampRest[1].Z, Body.Min.Y, Body.Max.Y);
}

void FGlpCarView::ShowLamps()
{
	const bool bBeams = bShown && Lamps.bBeams;
	const bool bCards = bShown && Lamps.bCards;
	for (const TWeakObjectPtr<USpotLightComponent>& Beam : Beams)
	{
		if (USpotLightComponent* Light = Beam.Get(); Light && Light->IsVisible() != bBeams)
		{
			Light->SetVisibility(bBeams);
		}
	}
	for (const TWeakObjectPtr<ULocalLightComponent>& Pool : TailPools)
	{
		if (ULocalLightComponent* Light = Pool.Get(); Light && Light->IsVisible() != bBeams)
		{
			Light->SetVisibility(bBeams);
		}
	}
	for (const TArray<TWeakObjectPtr<UStaticMeshComponent>>* Glows : { &HeadGlows, &TailGlows })
	{
		for (const TWeakObjectPtr<UStaticMeshComponent>& Glow : *Glows)
		{
			if (UStaticMeshComponent* Card = Glow.Get(); Card && Card->IsVisible() != bCards)
			{
				Card->SetVisibility(bCards);
			}
		}
	}
}

void FGlpCarView::SetLamps(const FGlpLampState& State, const FGlpLampAssets& Assets)
{
	bool bChanged = State.bCards != Lamps.bCards || State.bBeams != Lamps.bBeams || !FMath::IsNearlyEqual(State.Ev, Lamps.Ev, 0.01f);
	if ((State.bCards || State.bBeams) && !bLampsBuilt)
	{
		// Made whole, then each part shown or not below (the beams stay dark under a lit rain's glows by day).
		BuildLamps(Assets, State.bPlayer, State.BeamColour);
		bChanged = true;
	}
	Lamps = State;
	if (bChanged)
	{
		ShowLamps();
		ApplyTail();
	}
}

void FGlpCarView::AimBeams(float Main)
{
	if (!Lamps.bPlayer || FMath::IsNearlyEqual(Main, BeamsAimed, 0.002f))
	{
		return;
	}
	BeamsAimed = Main;
	for (const TWeakObjectPtr<USpotLightComponent>& Beam : Beams)
	{
		if (USpotLightComponent* Light = Beam.Get())
		{
			Light->SetRelativeRotation(FRotator(Main * GlpLamps::MainBeamLift, -90.f, 0.f));
			Light->SetIntensity(GlpLamps::LowBeamCandela * FMath::Lerp(1.f, GlpLamps::MainBeamGain, Main));
			Light->SetAttenuationRadius(FMath::Lerp(15000.f, 32000.f, Main));
		}
	}
}

const USpotLightComponent* FGlpCarView::BeamLight(int32 Index) const
{
	if (!bShown || !Lamps.bBeams || !Lamps.bPlayer || !Beams.IsValidIndex(Index))
	{
		return nullptr;
	}
	return Beams[Index].Get();
}

void FGlpCarView::Ride(float Speed, float Roughness, float Share, float DeltaSeconds)
{
	// Below some 90 km/h the road's waves pass more slowly than the springs would swing.
	const float Wanted = Share * FMath::Clamp(FMath::Abs(Speed) / 25.f, 0.f, 1.f) * (1.f + 2.f * Roughness);
	SwingShare += (Wanted - SwingShare) * FMath::Clamp(DeltaSeconds * 6.f, 0.f, 1.f);
	if (SwingShare < 0.002f)
	{
		Swing = FTransform::Identity;
		return;
	}
	SwingTime += DeltaSeconds;
	// Smooth noise that swings about half as often as it is asked for new values; it repeats after 256 of them. Every car has a stretch of its own.
	if (SwingOwn < 0.0)
	{
		// By its name: a pointer's hash is another in every run, and a staged drive must come out twice alike.
		SwingOwn = 7.0 * (GetTypeHash(RootActor.IsValid() ? RootActor->GetFName().GetPlainNameString() : FString()) % 97);
	}
	const auto Noise = [this](double PerSecond, int32 Row)
	{
		const double Own = 17.0 * Row + SwingOwn;
		return FMath::PerlinNoise1D(static_cast<float>(FMath::Fmod(SwingTime * PerSecond + Own, 256.0)));
	};
	const float Heave = SwingShare * (1.3f * Noise(3.4, 1) + 0.12f * Noise(21.0, 2));      // cm
	const float Pitch = SwingShare * (0.34f * Noise(3.9, 3) + 0.035f * Noise(21.0, 4));    // degrees
	const float Roll = SwingShare * (0.30f * Noise(4.3, 5) + 0.030f * Noise(19.0, 6));
	Swing = FTransform(FQuat(FVector::XAxisVector, FMath::DegreesToRadians(Pitch)) * FQuat(FVector::YAxisVector, FMath::DegreesToRadians(Roll)), FVector(0.0, 0.0, Heave));
}

void FGlpCarView::SetPose(const float Position[3], const float Orientation[4])
{
	if (AActor* Root = RootActor.Get())
	{
		Pose = FTransform(GlpSpace::SimRotation(Orientation), GlpSpace::SimToUnreal(Position));
		const FTransform Rides = Swing * Pose;
		Root->SetActorLocationAndRotation(Rides.GetLocation(), Rides.GetRotation(), false, nullptr, ETeleportType::TeleportPhysics);
	}
}

void FGlpCarView::SetWheels(const glp_state& State)
{
	const FTransform Level = Swing.Inverse();   // the wheels do not swing with the body
	int32 Standing = 0;
	for (int32 i = 0; i < 4; i++)
	{
		if (USceneComponent* Wheel = Wheels[i].Get())
		{
			// The hub hangs below its rest plane by the unused suspension travel (CarView.SetWheels); the front
			// wheels steer about the vertical. Godot's turns about its Y and X axes come out with the opposite sign
			// once the import has swapped two axes.
			FVector Hub = WheelRest[i].GetLocation();
			Hub.Z = (State.hub_height - (State.suspension_rest - State.wheel_compression[i])) * 100.f;
			const FQuat Steer = i < 2 ? FQuat(FVector::ZAxisVector, State.steer_angle) : FQuat::Identity;
			Wheel->SetRelativeLocationAndRotation(Level.TransformPosition(Hub), Level.GetRotation() * Steer * WheelRest[i].GetRotation());
		}
		// A car that has been set down and not moved yet has no contacts, but the springs' sag.
		Standing += State.wheel_contact[i] || State.wheel_compression[i] > 0.f ? 1 : 0;
		if (USceneComponent* Spinner = Spinners[i].Get())
		{
			Spinner->SetRelativeRotation(FQuat(FVector::XAxisVector, State.wheel_spin[i]) * SpinnerRest[i].GetRotation());
		}
	}
	Shade.Show(Standing >= 3);
	if (State.transmission != GLP_AUTOMATIC)
	{
		Arms.SetGear(State.gear);
	}
	TurnSteeringWheel(State.steer_angle);
}

void FGlpCarView::PushWheel(int32 Index, const FVector& By, const FQuat& Turn)
{
	if (USceneComponent* Wheel = Wheels.IsValidIndex(Index) ? Wheels[Index].Get() : nullptr)
	{
		// From its home, not from where it is: nothing puts a drone's wheel back between two frames.
		const FVector Home = WheelRest[Index].GetLocation();
		Wheel->SetRelativeLocationAndRotation(FVector(Home.X + By.X, Home.Y + By.Y, Wheel->GetRelativeLocation().Z + By.Z), Turn * Wheel->GetRelativeRotation().Quaternion());
	}
}

void FGlpCarView::PlaceWheel(int32 Index, const FVector& Hub, const FQuat& Turn, float Rolled)
{
	if (USceneComponent* Wheel = Wheels.IsValidIndex(Index) ? Wheels[Index].Get() : nullptr)
	{
		Wheel->SetWorldLocationAndRotation(Hub, Turn * WheelRest[Index].GetRotation());
	}
	if (USceneComponent* Spinner = Spinners.IsValidIndex(Index) ? Spinners[Index].Get() : nullptr)
	{
		Spinner->SetRelativeRotation(FQuat(FVector::XAxisVector, Rolled) * SpinnerRest[Index].GetRotation());
	}
}

void FGlpCarView::AdvanceWheels(float Distance, float SteerAngle, float WheelRadius)
{
	RollAngle += Distance / FMath::Max(WheelRadius, 0.05f);
	// A drone's car on its side or on its roof stands on no wheels.
	Shade.Show(!RootActor.IsValid() || RootActor->GetActorUpVector().Z > 0.8);
	const FTransform Level = Swing.Inverse();
	for (int32 i = 0; i < 4; i++)
	{
		if (USceneComponent* Spinner = Spinners[i].Get())
		{
			Spinner->SetRelativeRotation(FQuat(FVector::XAxisVector, RollAngle) * SpinnerRest[i].GetRotation());
		}
		if (USceneComponent* Wheel = Wheels[i].Get())
		{
			const FQuat Steer = i < 2 ? FQuat(FVector::ZAxisVector, SteerAngle) : FQuat::Identity;
			Wheel->SetRelativeLocationAndRotation(Level.TransformPosition(WheelRest[i].GetLocation()), Level.GetRotation() * Steer * WheelRest[i].GetRotation());
		}
	}
}

void FGlpCarView::SetWheelsAtRest(const glp_car_spec& Spec)
{
	for (int32 i = 0; i < 4; i++)
	{
		if (USceneComponent* Wheel = Wheels[i].Get())
		{
			// As SetWheels with the springs carrying the car: the tyres' foot is cg_height under the centre of gravity.
			FVector Hub = WheelRest[i].GetLocation();
			Hub.Z = -(Spec.cg_height - Spec.wheel_radius) * 100.f;
			Wheel->SetRelativeLocationAndRotation(Hub, WheelRest[i].GetRotation());
		}
		if (USceneComponent* Spinner = Spinners[i].Get())
		{
			Spinner->SetRelativeRotation(SpinnerRest[i].GetRotation());
		}
	}
	Shade.Show(true);   // the last game may have ended on the roof or in the air (SetWheels)
	// At once, wheel and hands: a car on show is set to rest a single time, and no later call turns its wheel the rest of the way.
	WheelTime = -1.0;
	Arms.Rest();
	TurnSteeringWheel(0.f);
}

UMaterialInterface* FGlpCarView::FactoryPaint(const UStaticMeshComponent* Mesh, int32 Slot) const
{
	for (const FPaintSlot& Painted : PaintSlots)
	{
		if (Painted.Mesh.Get() == Mesh && Painted.Slot == Slot)
		{
			return Painted.Factory.Get();
		}
	}
	return nullptr;
}

void FGlpCarView::Repaint(const FGlpPaint* Paint)
{
	for (FPaintSlot& Slot : PaintSlots)
	{
		UStaticMeshComponent* Mesh = Slot.Mesh.Get();
		UMaterialInterface* Factory = Slot.Factory.Get();
		if (!Mesh || !Factory)
		{
			continue;
		}
		if (!Paint)
		{
			Mesh->SetMaterial(Slot.Slot, Factory);
			Slot.Painted = nullptr;
			continue;
		}
		UMaterialInstanceDynamic* Painted = Slot.Painted.Get();
		if (!Painted)
		{
			Painted = UMaterialInstanceDynamic::Create(Factory, Mesh);
			Slot.Painted = Painted;
		}
		WearColour(Painted, Paint->Linear());
		Painted->SetScalarParameterValue(TEXT("Metallic"), Paint->Metallic);
		Painted->SetScalarParameterValue(TEXT("Roughness"), Paint->Roughness);
		Painted->SetScalarParameterValue(TEXT("Pearl"), Paint->Pearl);
		Painted->SetVectorParameterValue(TEXT("PearlTint"), Paint->PearlTint());
		if (Mesh->GetMaterial(Slot.Slot) != Painted)
		{
			Mesh->SetMaterial(Slot.Slot, Painted);
		}
	}
}

bool FGlpCarView::OwnColour(FLinearColor& OutSrgb) const
{
	for (const FPaintSlot& Slot : PaintSlots)
	{
		const UMaterialInterface* Factory = Slot.Factory.Get();
		if (!Factory)
		{
			continue;
		}
		FLinearColor Colour = FLinearColor::Black;
		// A paint in a texture: the key its mask was made by, where the level knows it (black: it does not).
		const bool bKeyed = Factory->GetVectorParameterValue(FHashedMaterialParameterInfo(TEXT("Own")), Colour) && Colour.R + Colour.G + Colour.B > 0.f;
		if (bKeyed || Factory->GetVectorParameterValue(FHashedMaterialParameterInfo(TEXT("Paint")), Colour))
		{
			OutSrgb = GlpPaint::ToSrgb(Colour);
			return true;
		}
	}
	return false;
}

void FGlpCarView::TurnSteeringWheel(float SteerAngle)
{
	// About the column, clockwise for the driver on a right turn (CarView.TurnSteeringWheel); the sign flips
	// with the import's axis swap.
	if (USceneComponent* Wheel = Steering.Get())
	{
		// A wheel has weight and hands on it: a jump of the steering from one frame to the next comes to it over a tenth of a second (0.95). Of several calls in a frame the last one counts.
		const double Now = Wheel->GetWorld()->GetTimeSeconds();
		if (Now != WheelTime)
		{
			WheelPassed = static_cast<float>(Now - WheelTime);
			WheelTime = Now;
			WheelBefore = WheelShown;
		}
		const float Wanted = SteerAngle * SteeringRatio;
		const float Most = FMath::DegreesToRadians(500.f) * WheelPassed;
		WheelShown = WheelPassed > 0.f && WheelPassed < 0.25f ? WheelBefore + FMath::Clamp((Wanted - WheelBefore) * (1.f - FMath::Exp(-WheelPassed / 0.045f)), -Most, Most) : Wanted;
		Wheel->SetRelativeRotation(FQuat(FVector::ZAxisVector, WheelShown) * SteeringRest.GetRotation());
		const AActor* Root = RootActor.Get();
		const USceneComponent* Column = Wheel->GetAttachParent();
		if (Arms.IsTaken() && Root && Column)
		{
			// In the car's frame: the rim as the model has it, which the arms were made to hold, and the rim where it stands now (SetCockpit may have moved it).
			const FTransform ColumnInCar = Column->GetComponentTransform().GetRelativeTransform(Root->GetActorTransform());
			FVector ToDriver = ColumnInCar.TransformVectorNoScale(FVector::ZAxisVector);
			ToDriver *= ToDriver.Y < 0.0 ? -1.0 : 1.0;
			Arms.Hold(SteeringRest * ColumnInCar, [this, Wheel, &ColumnInCar](float Angle)
			{
				return FTransform(FQuat(FVector::ZAxisVector, Angle) * SteeringRest.GetRotation(), Wheel->GetRelativeLocation(), Wheel->GetRelativeScale3D()) * ColumnInCar;
			}, ToDriver, WheelShown);
		}
	}
}

bool FGlpCarView::HasNeedle(const TCHAR* Gauge) const
{
	return Needles.ContainsByPredicate([Gauge](const FNeedle& Needle) { return Needle.Gauge == Gauge; });
}

void FGlpCarView::TurnNeedles(TFunctionRef<float(const FString& Gauge)> Reading) const
{
	for (const FNeedle& Needle : Needles)
	{
		USceneComponent* Part = Needle.Part.Get();
		if (!Part)
		{
			continue;
		}
		const TArray<FVector2f>& Scale = Needle.Scale;
		const float Value = FMath::Clamp(Reading(Needle.Gauge), Scale[0].X, Scale.Last().X);
		int32 Mark = 1;
		while (Mark < Scale.Num() - 1 && Value > Scale[Mark].X)
		{
			Mark++;
		}
		const float Share = (Value - Scale[Mark - 1].X) / FMath::Max(Scale[Mark].X - Scale[Mark - 1].X, 1e-6f);
		const float Degrees = FMath::Lerp(Scale[Mark - 1].Y, Scale[Mark].Y, Share);
		// The model's z, out of the face towards the driver, is Unreal's y after the import; a turn about it takes up (z) to the right (x).
		Part->SetRelativeTransform(FTransform(FQuat(FVector::YAxisVector, FMath::DegreesToRadians(Degrees))) * Needle.Rest);
	}
}

void FGlpCarView::SetVisible(bool bVisible)
{
	for (const TWeakObjectPtr<AActor>& Actor : Owned)
	{
		if (AActor* A = Actor.Get())
		{
			A->SetActorHiddenInGame(!bVisible);
		}
	}
	// A hidden car's lamps go out with it (0.77): a light is told so itself.
	bShown = bVisible;
	ShowLamps();
}

/**
 * A second component of Mesh's mesh that only the custom depth pass draws, with Stencil (FGlpCarView::MarkGlass): no
 * shadow, no part in the lighting, the ray tracing or the mirror's picture, and never through Nanite.
 */
static UStaticMeshComponent* UnseenCopy(UStaticMeshComponent* Mesh, int32 Stencil)
{
	UStaticMeshComponent* Copy = NewObject<UStaticMeshComponent>(Mesh->GetOwner());
	Copy->SetStaticMesh(Mesh->GetStaticMesh());
	Copy->SetMobility(EComponentMobility::Movable);
	Copy->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Copy->SetCastShadow(false);
	Copy->SetRenderInMainPass(false);
	Copy->SetRenderInDepthPass(false);
	Copy->SetForceDisableNanite(true);
	Copy->bVisibleInRayTracing = false;
	Copy->bVisibleInReflectionCaptures = false;
	Copy->bVisibleInRealTimeSkyCaptures = false;
	Copy->bAffectDynamicIndirectLighting = false;
	Copy->bAffectDistanceFieldLighting = false;
	Copy->SetHiddenInSceneCapture(true);
	Copy->SetCustomDepthStencilValue(Stencil);
	Copy->ComponentTags.Add(MarkTag);
	Copy->SetupAttachment(Mesh);
	Copy->RegisterComponent();
	return Copy;
}

bool FGlpCarView::IsMark(const UActorComponent* Component)
{
	return Component && Component->ComponentHasTag(MarkTag);
}

void FGlpCarView::MarkGlass(UMaterialInterface* Pane)
{
	// The custom depth from the seat (0.80, the header's note): the car's seen parts with stencil 1, its panes with 2.
	const bool bMark = Pane != nullptr;
	if (bMark == bGlassMarked)
	{
		return;
	}
	bGlassMarked = bMark;
	if (bMark && !bPanesMade)
	{
		bPanesMade = true;
		TArray<UStaticMeshComponent*> Glazed;
		for (const FGlassSlot& Slot : Glass)
		{
			if (UStaticMeshComponent* Mesh = Slot.Mesh.Get())
			{
				Glazed.AddUnique(Mesh);
			}
		}
		for (UStaticMeshComponent* Mesh : Glazed)
		{
			UStaticMeshComponent* Copy = UnseenCopy(Mesh, PaneStencil);
			for (int32 Index = 0; Index < Mesh->GetNumMaterials(); Index++)
			{
				// A pane's slot in Pane; any other in the level's glass, which the custom depth pass leaves out (a
				// translucent material is drawn there only when it asks to be).
				const FGlassSlot* Slot = Glass.FindByPredicate([Mesh, Index](const FGlassSlot& S) { return S.Mesh == Mesh && S.Slot == Index; });
				Copy->SetMaterial(Index, Slot ? Pane : Glass[0].Outside.Get());
			}
			Panes.Add(Copy);
		}
	}
	for (const TWeakObjectPtr<UStaticMeshComponent>& Copy : Panes)
	{
		if (UStaticMeshComponent* Mesh = Copy.Get())
		{
			Mesh->SetRenderCustomDepth(bMark);
		}
	}
	// A wiper lies on the outer side of the glass, and its rubber reaches a hair through the pane as it is modelled: marked like the cabin it cut dark, stepped holes into the sun's veil. The drops
	// keep off it by the scene's depth.
	const auto IsWiper = [this](const UPrimitiveComponent* Primitive)
	{
		return Needles.ContainsByPredicate([Primitive](const FNeedle& Needle)
		{
			const USceneComponent* Part = Needle.Part.Get();
			return Part && Needle.Gauge.StartsWith(TEXT("wiper_")) && (Primitive == Part || Primitive->IsAttachedTo(Part));
		});
	};
	for (const TWeakObjectPtr<AActor>& Actor : Owned)
	{
		const AActor* A = Actor.Get();
		if (!A)
		{
			continue;
		}
		TArray<UPrimitiveComponent*> Primitives;
		A->GetComponents<UPrimitiveComponent>(Primitives);
		for (UPrimitiveComponent* Primitive : Primitives)
		{
			if (IsMark(Primitive) || IsWiper(Primitive))
			{
				// One of the unseen copies themselves, or a wiper.
				continue;
			}
			UStaticMeshComponent* Mesh = Cast<UStaticMeshComponent>(Primitive);
			// What the seat does not see (the shell, the wheels: their shadows alone are drawn) stands before no glass.
			const bool bSeen = bMark && Primitive->bRenderInMainPass;
			if (Mesh && Mesh->HasValidNaniteData() && !Mesh->IsForceDisableNanite() && !Mesh->IsDisallowNanite())
			{
				// A part Nanite draws: its unseen copy stands in the pass for it (the header's note).
				UStaticMeshComponent* Stand = Stands.FindRef(Mesh).Get();
				// Not for a part that is hidden itself (the man in everyday clothes, who is there for the traffic's copies, and the still arms): the copy is a component of its own and would show.
				if (bSeen && !Stand && Mesh->GetVisibleFlag())
				{
					Stand = UnseenCopy(Mesh, CabinStencil);
					for (int32 Index = 0; Index < Mesh->GetNumMaterials(); Index++)
					{
						Stand->SetMaterial(Index, Mesh->GetMaterial(Index));
					}
					Stands.Add(Mesh, Stand);
				}
				if (Stand)
				{
					Stand->SetRenderCustomDepth(bSeen);
				}
				continue;
			}
			if (bSeen)
			{
				Primitive->SetCustomDepthStencilValue(CabinStencil);
			}
			if (Primitive->bRenderCustomDepth != bSeen)
			{
				Primitive->SetRenderCustomDepth(bSeen);
			}
		}
	}
}

void FGlpCarView::SetHands(bool bShow)
{
	bHands = bShow;
	Arms.Show(bHands || !bSeat);
}

void FGlpCarView::SetInside(bool bInside, UMaterialInterface* InsideGlass)
{
	bSeat = bInside;
	Arms.Show(bHands || !bSeat);
	if (!bInside)
	{
		// The marks are the seat's: what they hold is what the seat saw.
		MarkGlass(nullptr);
	}
	for (const TWeakObjectPtr<UPrimitiveComponent>& Component : OutsideOnly)
	{
		// Shadows still come from the main-pass-less proxy: Nanite meshes fall back to their fallback mesh for it.
		if (UPrimitiveComponent* Primitive = Component.Get(); Primitive && Primitive->bRenderInMainPass == bInside)
		{
			Primitive->SetRenderInMainPass(!bInside);
		}
	}
	const bool bWear = bInside && InsideGlass != nullptr;
	if (bWear == bInsideGlass)
	{
		return;
	}
	bInsideGlass = bWear;
	for (const FGlassSlot& Glazing : Glass)
	{
		UStaticMeshComponent* Mesh = Glazing.Mesh.Get();
		UMaterialInterface* Outside = Glazing.Outside.Get();
		if (Mesh && Outside)
		{
			Mesh->SetMaterial(Glazing.Slot, bWear ? InsideGlass : Outside);
		}
	}
}

void FGlpCarView::SetCockpit(const FGlpCockpit& Cockpit)
{
	const AActor* Root = RootActor.Get();
	if (!Root)
	{
		return;
	}
	auto Place = [Root](USceneComponent* Part, const FTransform& Rest, const FVector3f& Move, float Scale)
	{
		if (!Part)
		{
			return;
		}
		// The move is given in the car's frame; the part hangs in its parent's (the column's, the binnacle's).
		const FVector World = Root->GetActorTransform().TransformVector(GlpSpace::GodotLocalToUnreal(Move.X, Move.Y, Move.Z));
		const USceneComponent* Parent = Part->GetAttachParent();
		Part->SetRelativeLocation(Rest.GetLocation() + (Parent ? Parent->GetComponentTransform().InverseTransformVector(World) : World));
		Part->SetRelativeScale3D(Rest.GetScale3D() * Scale);
	};
	Place(Steering.Get(), SteeringRest, Cockpit.Wheel, Cockpit.WheelScale);
	Place(Dials.Get(), DialsRest, Cockpit.Dials, Cockpit.DialsScale);
}

TArray<TPair<AActor*, FString>> FGlpCarView::FindWith(const TCHAR* Prefix) const
{
	TArray<TPair<AActor*, FString>> Found;
	for (const TWeakObjectPtr<AActor>& Actor : Owned)
	{
		if (AActor* A = Actor.Get())
		{
			for (const FName& Name : A->Tags)
			{
				if (FString Text = Name.ToString(); Text.RemoveFromStart(Prefix))
				{
					Found.Emplace(A, Text);
				}
			}
		}
	}
	return Found;
}

AActor* FGlpCarView::Find(const TCHAR* Tag) const
{
	for (const TWeakObjectPtr<AActor>& Actor : Owned)
	{
		if (AActor* A = Actor.Get(); A && HasTag(A, Tag))
		{
			return A;
		}
	}
	return nullptr;
}

TArray<AActor*> FGlpCarView::FindAll(const TCHAR* Tag) const
{
	TArray<AActor*> Found;
	for (const TWeakObjectPtr<AActor>& Actor : Owned)
	{
		if (AActor* A = Actor.Get(); A && HasTag(A, Tag))
		{
			Found.Add(A);
		}
	}
	return Found;
}
