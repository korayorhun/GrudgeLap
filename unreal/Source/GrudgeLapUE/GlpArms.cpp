#include "GlpArms.h"

#include "AnimationRuntime.h"
#include "Components/PoseableMeshComponent.h"
#include "Components/SkeletalMeshComponent.h"
#include "Engine/SkeletalMesh.h"
#include "Engine/World.h"
#include "GameFramework/Actor.h"
#include "HAL/IConsoleManager.h"

namespace
{
	constexpr float Degree = PI / 180.f;

	// How far a hand goes with the rim from its place at a quarter to three: up to a quarter to eleven, down to half past five. There it stays, and the rim slips through it: over the top to
	// one o'clock, as until 0.94, it drew its sleeve across the dials and the road's foot.
	constexpr float MostOver = 46.f * Degree;
	constexpr float MostDown = 72.f * Degree;
	// Once so much of the rim has slipped through it the turn is a long one: it lets go and takes a new hold, to go with the rim once more: the one from below some twenty degrees over its place, no
	// farther, or it would come under the other, which is at the top just then; the one from the top a little short of its own place. Beyond that, twenty degrees below it (until 0.98), it was under
	// the seat's picture in some cars, with the other at its lowest: the wheel stood there turned with nobody holding it for as long as the bend lasted. Letting go at the limit itself, a hand was off
	// and on again twice in every bend.
	constexpr float MostSlip = 45.f * Degree;
	constexpr float NewHoldBelow = -8.f * Degree;
	constexpr float NewHoldAbove = 18.f * Degree;
	constexpr float RegripSeconds = 0.26f;
	// With the wheel this near the middle a hand goes back to its place: along the rim, that many radians a second, or, from a hold it took in a long turn, by letting go.
	constexpr float NearMiddle = 25.f * Degree;
	constexpr float SlideHome = 70.f * Degree;
	// How far beyond its own place the wheel's way back may carry a hand.
	constexpr float HomeSlack = 3.f * Degree;
	// So long before the place where it stays a hand begins to let the rim slip, and so many seconds after a stand it goes with the whole of the rim's way again: stopped and started dead, it moved like a machine's.
	constexpr float SoftStop = 12.f * Degree;
	constexpr float TakeUp = 0.15f;

	// A change of gear, seconds: the hand's way to the lever, its stay there, its way back.
	constexpr float ToLever = 0.20f;
	constexpr float AtLever = 0.14f;
	constexpr float FromLever = 0.32f;
	// With the wheel turned further than this both hands stay on it, and the gear changes without them.
	constexpr float LeverWithin = 40.f * Degree;

	// An open hand: how far each joint has turned from its hold of the rim, from the root to the tip; the thumb needs less, it only lies on the rim.
	constexpr float FingerOpens[3] = { 38.f * Degree, 30.f * Degree, 12.f * Degree };
	constexpr float ThumbOpens[3] = { 14.f * Degree, 14.f * Degree, 6.f * Degree };
	// Round the lever's knob, which is thicker than the rim, it stays this far open.
	constexpr float RoundKnob = 0.45f;

#if !UE_BUILD_SHIPPING
	// For stills of the gear change (exec=glp.HandAway:0.5): the right hand so far on its way to the lever, 0 to 1; below 0 the game moves it.
	float StillAway = -1.f;
	FAutoConsoleVariableRef StillAwayVariable(TEXT("glp.HandAway"), StillAway, TEXT("the right hand's way to the gear lever, 0 to 1; -1: the game's own"));
#endif

	float Smooth(float X)
	{
		return X * X * (3.f - 2.f * X);
	}

	/** Up from 0 to 1 while Way goes from Start to End. */
	float Rise(float Way, float Start, float End)
	{
		return Smooth(FMath::Clamp((Way - Start) / (End - Start), 0.f, 1.f));
	}

	/** The frame of one bone of a bent arm: along the bone, and the elbow's hinge. */
	FQuat Along(const FVector& Bone, const FVector& Hinge)
	{
		return FRotationMatrix::MakeFromXZ(Bone, Hinge).ToQuat();
	}
}

void FGlpArms::Take(AActor* Part)
{
	USkeletalMeshComponent* Laid = Part ? Part->FindComponentByClass<USkeletalMeshComponent>() : nullptr;
	USkeletalMesh* Asset = Laid ? Laid->GetSkeletalMeshAsset() : nullptr;
	if (!Asset)
	{
		return;
	}
	const FReferenceSkeleton& Skeleton = Asset->GetRefSkeleton();
	Arms.Reset();
	auto Find = [&Skeleton](FBone& Bone, const FString& Name)
	{
		Bone.Name = FName(*Name);
		const int32 Index = Skeleton.FindBoneIndex(Bone.Name);
		if (Index != INDEX_NONE)
		{
			Bone.Made = FAnimationRuntime::GetComponentSpaceTransformRefPose(Skeleton, Index);
		}
		return Index != INDEX_NONE;
	};
	for (const TCHAR* Side : { TEXT("L"), TEXT("R") })
	{
		FArm Arm;
		const TPair<FBone*, const TCHAR*> Wanted[] = { { &Arm.Upper, TEXT("UpperArm") }, { &Arm.Fore, TEXT("ForeArm") }, { &Arm.Twist, TEXT("ForeTwist") }, { &Arm.Hand, TEXT("Hand") } };
		for (const TPair<FBone*, const TCHAR*>& Bone : Wanted)
		{
			if (!Find(*Bone.Key, FString::Printf(TEXT("%s_%s"), Bone.Value, Side)))
			{
				UE_LOG(LogTemp, Warning, TEXT("arms: %s has no bone %s"), *Asset->GetName(), *Bone.Key->Name.ToString());
				Arms.Reset();
				return;
			}
		}
		for (int32 Number = 1; Number <= 5; Number++)
		{
			FFinger Finger;
			bool bWhole = true;
			for (int32 Joint = 0; Joint < 3; Joint++)
			{
				bWhole &= Find(Finger.Joints[Joint], FString::Printf(TEXT("Finger%d%d_%s"), Number, Joint + 1, Side));
			}
			if (!bWhole)
			{
				Arm.Fingers.Reset();
				break;
			}
			// They were made closed round the rim: a finger opens against its own bend.
			const FVector Root = Finger.Joints[0].Made.GetLocation(), Middle = Finger.Joints[1].Made.GetLocation(), Tip = Finger.Joints[2].Made.GetLocation();
			Finger.Hinge = -((Middle - Root) ^ (Tip - Middle)).GetSafeNormal();
			Arm.Fingers.Add(Finger);
		}
		if (Arm.Fingers.Num() == 5)
		{
			// The thumb is hardly bent: it opens away from what the forefinger closes round.
			FFinger& Thumb = Arm.Fingers[0];
			const FFinger& Fore = Arm.Fingers[1];
			const FVector Inside = (Fore.Joints[0].Made.GetLocation() + Fore.Joints[1].Made.GetLocation() + Fore.Joints[2].Made.GetLocation()) / 3.0;
			const FVector Line = Thumb.Joints[2].Made.GetLocation() - Thumb.Joints[0].Made.GetLocation();
			Thumb.Hinge = (Line ^ (Thumb.Joints[1].Made.GetLocation() - Inside)).GetSafeNormal();
		}
		Arms.Add(Arm);
	}
	UPoseableMeshComponent* Posed = NewObject<UPoseableMeshComponent>(Part, TEXT("PosedArms"));
	Posed->SetMobility(EComponentMobility::Movable);
	Posed->SetSkinnedAssetAndUpdate(Asset);
	for (int32 Slot = 0; Slot < Laid->GetNumMaterials(); Slot++)
	{
		Posed->SetMaterial(Slot, Laid->GetMaterial(Slot));
	}
	Posed->SetCollisionEnabled(ECollisionEnabled::NoCollision);
	Posed->SetupAttachment(Laid);
	// The box round the arms as they were made; they reach over the top of the wheel in a bend.
	Posed->SetBoundsScale(1.6f);
	Posed->RegisterComponent();
	Laid->SetVisibility(false);
	Laid->SetComponentTickEnabled(false);
	Mesh = Posed;
	for (const FName& Tag : Part->Tags)
	{
		FString Text = Tag.ToString();
		TArray<FString> Words;
		if (Text.RemoveFromStart(TEXT("GLP.Knob=")) && Text.ParseIntoArray(Words, TEXT(",")) == 3)
		{
			Knob = FVector(FCString::Atod(*Words[0]), FCString::Atod(*Words[1]), FCString::Atod(*Words[2]));
		}
	}
	UE_LOG(LogTemp, Log, TEXT("arms taken over: %s, %d materials, the left wrist at %s cm, %s"), *Asset->GetName(), Posed->GetNumMaterials(), *Arms[0].Hand.Made.GetLocation().ToCompactString(),
		Knob ? *FString::Printf(TEXT("the gear lever's knob at %s"), *Knob->ToCompactString()) : TEXT("no gear lever"));
}

void FGlpArms::SetGear(int32 Gear)
{
	const UPoseableMeshComponent* Posed = Mesh.Get();
	if (!Posed || !Knob || Gear == LastGear)
	{
		return;
	}
	// Not for the gear it is found in; one change after another (a gate's neutral in between) keeps the hand there.
	if (LastGear != MIN_int32 && FMath::Abs(Motion.Angle) < LeverWithin)
	{
		LeverUntil = Posed->GetWorld()->GetTimeSeconds() + ToLever + AtLever;
	}
	LastGear = Gear;
}

float FGlpArms::Turn(int32 Side, float Angle, float Passed)
{
	FHold& Hand = Motion.Hands[Side];
	const FHold& Other = Motion.Hands[1 - Side];
	const float Over = Side == 0 ? 1.f : -1.f;
	// On the wheel's way back a hand goes with the rim as far as its own place and lets it run home through it from there, as a driver does. Until 0.98 it went with it to the end, and one that had taken a
	// new hold in the bend sank under the seat's picture while the other was still on its way up: the wheel turned back by itself, for two seconds out of a bend that was left slowly.
	const bool bHome = Motion.Rate * Angle < 0.f;
	if (Hand.Step >= 1.f)
	{
		const float Was = (Before.Angle + Hand.Grip) * Over;
		const float Gone = (Angle + Hand.Grip) * Over;
		const float Up = bHome ? FMath::Clamp(Was, HomeSlack, MostOver) : MostOver;
		const float Down = bHome ? FMath::Clamp(-Was, HomeSlack, MostDown) : MostDown;
		// A hand that holds the rim at its own place comes home with it to the last degree.
		const float Soft = FMath::Max(bHome ? FMath::Min(SoftStop, FMath::Abs(Hand.Grip)) : SoftStop, 1.e-4f);
		Hand.Taken = FMath::Min3(1.f, FMath::Max(0.f, Gone > Was ? Up - Was : Was + Down) / Soft, Hand.Taken + Passed / TakeUp);
		const float Goes = FMath::Clamp(Was + (Gone - Was) * Hand.Taken, -Down, Up);
		const float Past = FMath::Abs(Gone - Goes);
		// Never both off the rim at once; the right hand at the gear lever holds nothing either.
		const bool bOtherHolds = Other.Step >= 1.f && !(Side == 0 && Motion.Away > 0.3f);
		auto LetGo = [&Hand, Goes, Over](float Grip)
		{
			Hand.From = Goes * Over;
			Hand.Grip = Grip;
			Hand.Step = Hand.Slid = 0.f;
		};
		if (Past > 1.e-5f)
		{
			Hand.Slid = bHome ? 0.f : Hand.Slid + Past;
			if (Hand.Slid > MostSlip && bOtherHolds)
			{
				LetGo((Gone > 0.f ? -NewHoldBelow : NewHoldAbove) * Over - Angle);
			}
			else
			{
				Hand.Grip = Goes * Over - Angle;
			}
		}
		if (Hand.Step >= 1.f && FMath::Abs(Hand.Grip) > MostSlip + Degree)
		{
			// The wheel was put straight at once, without a way back. One after the other, the one that is further off its place first.
			const bool bFirst = FMath::Abs(Hand.Grip) >= FMath::Abs(Other.Grip) || FMath::Abs(Other.Grip) <= MostSlip;
			if (bFirst && bOtherHolds && Motion.Calm > 0.3f)
			{
				LetGo(0.f);
			}
		}
		else if (Hand.Step >= 1.f && Motion.Calm > 0.15f)
		{
			// Along the rim to its own place, setting off and arriving softly.
			const float Pace = FMath::Min3(SlideHome, 6.f * FMath::Abs(Hand.Grip) + 3.f * Degree, (Motion.Calm - 0.15f) * 5.f * SlideHome);
			Hand.Grip = FMath::FInterpConstantTo(Hand.Grip, 0.f, Passed, Pace);
			Hand.Slid = Hand.Grip == 0.f ? 0.f : Hand.Slid;
		}
	}
	else
	{
		// On its way while the wheel comes back it takes hold where it meant to: a place that went with the rim had sunk out of the picture before the hand was there. It lands on a rim that slips through it.
		Hand.Taken = bHome ? 0.f : 1.f;
		Hand.Grip += bHome ? Before.Angle - Angle : 0.f;
	}
	const float Holds = FMath::Clamp((Angle + Hand.Grip) * Over, -MostDown, MostOver) * Over;
	if (Hand.Step >= 1.f)
	{
		return Holds;
	}
	Hand.Step = FMath::Min(1.f, Hand.Step + Passed / RegripSeconds);
	return FMath::Lerp(Hand.From, Holds, Smooth(Hand.Step));
}

void FGlpArms::Hold(const FTransform& RimMade, TFunctionRef<FTransform(float)> RimAt, const FVector& ToDriver, float Angle)
{
	UPoseableMeshComponent* Posed = Mesh.Get();
	if (!Posed || !bShown || Arms.Num() != 2)
	{
		return;
	}
	const double Now = Posed->GetWorld()->GetTimeSeconds();
	if (Now != FrameTime)
	{
		FramePassed = static_cast<float>(FMath::Clamp(Now - FrameTime, 0.0, 0.1));
		FrameTime = Now;
		Before = Motion;
	}
	Motion = Before;
	if (FramePassed > 0.f)
	{
		Motion.Rate += ((Angle - Motion.Angle) / FramePassed - Motion.Rate) * FMath::Min(1.f, FramePassed / 0.05f);
	}
	Motion.Angle = Angle;
	Motion.Calm = FMath::Abs(Angle) < NearMiddle && FMath::Abs(Motion.Rate) < 60.f * Degree ? Motion.Calm + FramePassed : 0.f;
	Motion.Away = FMath::Clamp(Now < LeverUntil ? Motion.Away + FramePassed / ToLever : Motion.Away - FramePassed / FromLever, 0.f, 1.f);
#if !UE_BUILD_SHIPPING
	Motion.Away = StillAway >= 0.f ? StillAway : Motion.Away;
#endif
	if (Motion.Away >= 1.f && FMath::Abs(Angle) < MostOver)
	{
		// From the lever it comes back to its own place.
		Motion.Hands[1] = FHold();
	}
	const float Left = Turn(0, Angle, FramePassed);
	const float Right = Turn(1, Angle, FramePassed);

	const FTransform Rest = RimAt(0.f);
	const FVector Wanted(Left, Right, Motion.Away + 4.f * (Motion.Hands[0].Step + Motion.Hands[1].Step));
	if (Wanted.Equals(LastTurn, 1.e-4) && Rest.Equals(LastRim, 1.e-4f))
	{
		return;
	}
	LastTurn = Wanted;
	LastRim = Rest;

	auto Set = [Posed](const FBone& Bone, const FQuat& By, const FVector& Place)
	{
		Posed->SetBoneTransformByName(Bone.Name, FTransform(By * Bone.Made.GetRotation(), Place, Bone.Made.GetScale3D()), EBoneSpaces::ComponentSpace);
	};
	for (int32 Side = 0; Side < 2; Side++)
	{
		FArm& Arm = Arms[Side];
		float Open = 0.f;
		const FVector Shoulder0 = Arm.Upper.Made.GetLocation(), Elbow0 = Arm.Fore.Made.GetLocation(), Wrist0 = Arm.Hand.Made.GetLocation();
		const double First = FVector::Dist(Shoulder0, Elbow0), Second = FVector::Dist(Elbow0, Wrist0);
		// What the rim has done since the arms were made, at this hand's angle: the hand does the same.
		const FTransform Rim = RimAt(Side == 0 ? Left : Right);
		FQuat Hand = Rim.GetRotation() * RimMade.GetRotation().Inverse();
		FVector Wrist = (RimMade.Inverse() * Rim).TransformPosition(Wrist0);
		if (const float Step = Motion.Hands[Side].Step; Step < 1.f)
		{
			// On its way to a new hold it is off the rim: towards the driver, and outwards a little.
			const float Lift = 4.f * Smooth(Step) * (1.f - Smooth(Step));
			const FVector Out = (Wrist - Rim.GetLocation()) - ToDriver * ((Wrist - Rim.GetLocation()) | ToDriver);
			Wrist += (ToDriver * 4.5 + Out.GetSafeNormal() * 2.0) * Lift;
			Open = Rise(Step, 0.f, 0.3f) * (1.f - Rise(Step, 0.6f, 1.f));
		}
		if (Side == 1 && Motion.Away > 0.f && Knob)
		{
			// To the lever: the wrist behind the knob and over it, the palm turned down, by a bow towards the driver, clear of the rim. The knob itself lies below the seat's picture.
			const double Way = Smooth(Motion.Away);
			const FQuat Down = FQuat::Slerp(FQuat::Identity, FQuat::FindBetweenNormals(FVector::UpVector, -FVector::XAxisVector), 0.8);
			Wrist = FMath::Lerp(Wrist, *Knob + FVector(1.0, 7.5, 4.5), Way) + (ToDriver * 5.0 + FVector(1.0, 0.0, 0.0)) * (4.0 * Way * (1.0 - Way));
			Hand = FQuat::Slerp(Hand, Down, Way);
			Open = FMath::Max(Open, Rise(Motion.Away, 0.f, 0.3f) * (1.f - (1.f - RoundKnob) * Rise(Motion.Away, 0.55f, 1.f)));
		}
		FVector Shoulder = Shoulder0;
		FVector Line = Wrist - Shoulder;
		double Far = Line.Size();
		Line /= FMath::Max(Far, 1.0);
		if (const double Most = 0.992 * (First + Second); Far > Most)
		{
			// Out of reach: the driver leans after it, which happens behind the seat's view.
			Shoulder = Wrist - Line * Most;
			Far = Most;
		}
		// The elbow stays on the side it was on, carried round by the shortest turn of the line from the shoulder to the wrist.
		const FVector Line0 = (Wrist0 - Shoulder0).GetSafeNormal();
		const FVector Off0 = (Elbow0 - Shoulder0) - Line0 * ((Elbow0 - Shoulder0) | Line0);
		const FVector Off = FQuat::FindBetweenNormals(Line0, Line).RotateVector(Off0).GetSafeNormal();
		const double Down = (First * First - Second * Second + Far * Far) / (2.0 * Far);
		const FVector Elbow = Shoulder + Line * Down + Off * FMath::Sqrt(FMath::Max(First * First - Down * Down, 0.0));

		const FVector Hinge0 = (Elbow0 - Shoulder0) ^ (Wrist0 - Elbow0), Hinge = (Elbow - Shoulder) ^ (Wrist - Elbow);
		const FQuat Upper = Along(Elbow - Shoulder, Hinge) * Along(Elbow0 - Shoulder0, Hinge0).Inverse();
		const FQuat Fore = Along(Wrist - Elbow, Hinge) * Along(Wrist0 - Elbow0, Hinge0).Inverse();
		// The hand's turn about the forearm, shared out along it as the two bones of a real one do (driver.py, Figure.sit); the rest of it the wrist takes.
		const FVector Axis = (Wrist0 - Elbow0).GetSafeNormal();
		FQuat Rest0 = Fore.Inverse() * Hand;
		if (Rest0.W < 0.0)
		{
			Rest0 = FQuat(-Rest0.X, -Rest0.Y, -Rest0.Z, -Rest0.W);
		}
		const double Twist = 2.0 * FMath::Atan2(FVector(Rest0.X, Rest0.Y, Rest0.Z) | Axis, Rest0.W);
		Set(Arm.Upper, Upper, Shoulder);
		Set(Arm.Fore, Fore * FQuat(Axis, 0.30 * Twist), Elbow);
		Set(Arm.Twist, Fore * FQuat(Axis, 0.75 * Twist), Elbow);
		Set(Arm.Hand, Hand, Wrist);
		// Closed they go with the hand by themselves.
		if (Open > 0.f || Arm.Opened > 0.f)
		{
			for (int32 Number = 0; Number < Arm.Fingers.Num(); Number++)
			{
				const FFinger& Finger = Arm.Fingers[Number];
				FQuat By = Hand;
				FVector Place = Wrist, Last = Wrist0;
				for (int32 Joint = 0; Joint < 3; Joint++)
				{
					const FVector Made = Finger.Joints[Joint].Made.GetLocation();
					Place += By.RotateVector(Made - Last);
					By = By * FQuat(Finger.Hinge, (Number == 0 ? ThumbOpens : FingerOpens)[Joint] * Open);
					Last = Made;
					Set(Finger.Joints[Joint], By, Place);
				}
			}
			Arm.Opened = Open;
		}
	}
	// At once: left to the component's own tick the hands would trail the rim by a frame.
	Posed->RefreshBoneTransforms();
}

void FGlpArms::Show(bool bShow)
{
	bShown = bShow;
	if (UPoseableMeshComponent* Posed = Mesh.Get(); Posed && Posed->IsVisible() != bShow)
	{
		Posed->SetVisibility(bShow);
		// The wheel may have moved while they were away.
		LastRim = FTransform(FVector(1.e6));
		Motion = Before = FMotion();
	}
}
