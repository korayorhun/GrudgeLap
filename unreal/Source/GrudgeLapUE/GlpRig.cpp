#include "GlpRig.h"

#include "GlpLibrary.h"

DEFINE_LOG_CATEGORY_STATIC(LogGlpRig, Log, All);

namespace
{
	constexpr int32 PedalCount = static_cast<int32>(EGlpPedal::Count), WorkCount = static_cast<int32>(EGlpWork::Count);
	const TCHAR* const PedalTags[] = { TEXT("steer"), TEXT("gas"), TEXT("brake"), TEXT("clutch") };
	const TCHAR* const WorkTags[] = { TEXT("up"), TEXT("down"), TEXT("gear1"), TEXT("gear2"), TEXT("gear3"), TEXT("gear4"), TEXT("gear5"), TEXT("gear6"), TEXT("gear7"), TEXT("reverse"),
		TEXT("take"), TEXT("back"), TEXT("camera"), TEXT("menu") };
	static_assert(UE_ARRAY_COUNT(PedalTags) == PedalCount && UE_ARRAY_COUNT(WorkTags) == WorkCount);

	struct FStep
	{
		EGlpPedal Pedal;       // Count for a button's question
		EGlpWork Work;
		const TCHAR* Question;
		const TCHAR* Hint;
		const TCHAR* Found;
	};
	const FStep Steps[] = {
		{ EGlpPedal::Steer, EGlpWork::Count, TEXT("TURN THE WHEEL A QUARTER TO THE LEFT AND HOLD IT THERE"), TEXT(""), TEXT("steering") },
		{ EGlpPedal::Gas, EGlpWork::Count, TEXT("PRESS THE GAS ALL THE WAY DOWN, THEN LET IT GO"), TEXT(""), TEXT("gas") },
		{ EGlpPedal::Brake, EGlpWork::Count, TEXT("PRESS THE BRAKE AS HARD AS YOU WILL IN THE GAME, THEN LET IT GO"), TEXT(""), TEXT("brake") },
		{ EGlpPedal::Clutch, EGlpWork::Count, TEXT("PRESS THE CLUTCH ALL THE WAY DOWN, THEN LET IT GO"), TEXT("SPACE: there is no clutch pedal"), TEXT("clutch") },
		{ EGlpPedal::Count, EGlpWork::ShiftUp, TEXT("PULL THE PADDLE THAT SHIFTS UP"), TEXT("SPACE: there is none"), TEXT("shift up") },
		{ EGlpPedal::Count, EGlpWork::ShiftDown, TEXT("PULL THE PADDLE THAT SHIFTS DOWN"), TEXT("SPACE: there is none"), TEXT("shift down") },
		{ EGlpPedal::Count, EGlpWork::First, TEXT("PUT THE GEAR LEVER INTO FIRST"), TEXT("SPACE: there is no lever with a gate"), TEXT("1st") },
		{ EGlpPedal::Count, EGlpWork::Second, TEXT("INTO SECOND"), TEXT("SPACE: there is none"), TEXT("2nd") },
		{ EGlpPedal::Count, EGlpWork::Third, TEXT("INTO THIRD"), TEXT("SPACE: there is none"), TEXT("3rd") },
		{ EGlpPedal::Count, EGlpWork::Fourth, TEXT("INTO FOURTH"), TEXT("SPACE: there is none"), TEXT("4th") },
		{ EGlpPedal::Count, EGlpWork::Fifth, TEXT("INTO FIFTH"), TEXT("SPACE: there is none, on to reverse"), TEXT("5th") },
		{ EGlpPedal::Count, EGlpWork::Sixth, TEXT("INTO SIXTH"), TEXT("SPACE: there is none, on to reverse"), TEXT("6th") },
		{ EGlpPedal::Count, EGlpWork::Seventh, TEXT("INTO SEVENTH"), TEXT("SPACE: there is none, on to reverse"), TEXT("7th") },
		{ EGlpPedal::Count, EGlpWork::Reverse, TEXT("INTO REVERSE"), TEXT("SPACE: there is none"), TEXT("reverse") },
		{ EGlpPedal::Count, EGlpWork::Take, TEXT("PRESS THE BUTTON FOR \"YES\" AND THE STARTER"), TEXT("SPACE: none, the keyboard's ENTER does it"), TEXT("yes, starter") },
		{ EGlpPedal::Count, EGlpWork::Back, TEXT("PRESS THE BUTTON FOR \"BACK\""), TEXT("SPACE: none, the keyboard's ESC does it"), TEXT("back") },
		{ EGlpPedal::Count, EGlpWork::Camera, TEXT("PRESS THE BUTTON FOR THE CAMERA"), TEXT("SPACE: none, the keyboard's C does it"), TEXT("camera") },
		{ EGlpPedal::Count, EGlpWork::Menu, TEXT("PRESS THE BUTTON FOR THE MENU"), TEXT("SPACE: none, the keyboard's ESC does it"), TEXT("menu") },
	};

	int32 StepOf(EGlpWork Work)
	{
		for (int32 i = 0; i < UE_ARRAY_COUNT(Steps); i++)
		{
			if (Steps[i].Pedal == EGlpPedal::Count && Steps[i].Work == Work)
			{
				return i;
			}
		}
		return INDEX_NONE;
	}

	bool IsUsed(const FGlpDeviceWork& Work)
	{
		for (const FGlpDeviceWork::FAxis& Axis : Work.Axes)
		{
			if (Axis.Index != INDEX_NONE)
			{
				return true;
			}
		}
		for (const int32 Button : Work.Buttons)
		{
			if (Button != INDEX_NONE)
			{
				return true;
			}
		}
		return false;
	}
}

FGlpDeviceWork::FGlpDeviceWork()
{
	for (int32& Button : Buttons)
	{
		Button = INDEX_NONE;
	}
}

// ---- the set as it is driven ------------------------------------------------------------------------------------

bool FGlpRig::IsAssigned() const
{
	for (const auto& Entry : Known)
	{
		if (Entry.Value.Steers())
		{
			return true;
		}
	}
	return false;
}

FGlpDeviceWork& FGlpRig::Steering()
{
	if (FGlpDeviceWork* Found = Known.Find(SteeringId))
	{
		return *Found;
	}
	for (auto& Entry : Known)
	{
		if (Entry.Value.Steers())
		{
			return Entry.Value;
		}
	}
	return Nobody;
}

int32 FGlpRig::LeverGear() const
{
	for (int32 Gear = 1; Gear <= 7; Gear++)
	{
		if (Down(static_cast<EGlpWork>(static_cast<int32>(EGlpWork::First) + Gear - 1)))
		{
			return Gear;
		}
	}
	return Down(EGlpWork::Reverse) ? -1 : 0;
}

float FGlpRig::SteerShare(float WholeLock) const
{
	const FGlpDeviceWork& Settings = Steering();
	const float WheelTurned = Position(EGlpPedal::Steer) * FMath::DegreesToRadians(Settings.Turn * 0.5f);
	return WholeLock > 0.f ? FMath::Clamp(WheelTurned / (Settings.Ratio * WholeLock), -1.f, 1.f) : 0.f;
}

void FGlpRig::Update(const TArray<FGlpDevice>& Devices)
{
	const FGlpLibrary* const Library = FGlpLibrary::Get();
	WasHeld = Held;
	Held = 0;
	Cross = -1;
	bWheel = bLever = bTouched = false;
	SteeringId.Reset();
	for (int32 p = 0; p < PedalCount; p++)
	{
		Before[p] = Positions[p];
		Positions[p] = 0.f;
		bHas[p] = false;
	}
	FMemory::Memzero(Numbers);
	for (const FGlpDevice& Device : Devices)
	{
		const FGlpDeviceWork* const Does = Device.bThere ? Known.Find(Device.Id) : nullptr;
		if (!Does)
		{
			continue;
		}
		for (int32 p = 0; p < PedalCount; p++)
		{
			const FGlpDeviceWork::FAxis& Axis = Does->Axes[p];
			if (bHas[p] || Axis.Index < 0 || Axis.Index >= FGlpDevice::MostAxes || !Library)
			{
				continue;
			}
			glp_axis How = Axis.How;
			if (p == 0)
			{
				How.dead_zone = Does->DeadZone / 100.f;
				bWheel = true;
				SteeringId = Device.Id;
			}
			bHas[p] = true;
			Positions[p] = Library->AxisValue(&How, Device.Axes[Axis.Index]);
		}
		for (int32 w = 0; w < WorkCount; w++)
		{
			if (Does->Buttons[w] == INDEX_NONE)
			{
				continue;
			}
			Numbers[w] = Numbers[w] == 0 ? Does->Buttons[w] + 1 : Numbers[w];
			Held |= Device.Button(Does->Buttons[w]) ? 1u << w : 0u;
			bLever |= w >= static_cast<int32>(EGlpWork::First) && w <= static_cast<int32>(EGlpWork::Reverse);
		}
		Cross = Cross < 0 ? Device.Hat : Cross;
	}
	bTouched = (Held & ~WasHeld) != 0 || Cross >= 0 || FMath::Abs(Positions[0] - Before[0]) > 0.004f || Positions[1] > 0.1f || Positions[2] > 0.1f;
}

FString FGlpRig::Lines() const
{
	FString Text;
	for (const auto& Entry : Known)
	{
		const FGlpDeviceWork& Does = Entry.Value;
		if (!IsUsed(Does))
		{
			continue;
		}
		const FString Head = FString::Printf(TEXT("rig.%s."), *Entry.Key);
		Text += Head + TEXT("name=") + Does.Name + TEXT("\n");
		for (int32 p = 0; p < PedalCount; p++)
		{
			const FGlpDeviceWork::FAxis& Axis = Does.Axes[p];
			if (Axis.Index != INDEX_NONE)
			{
				Text += Head + FString::Printf(TEXT("%s=%d %.4f %.4f %.4f %.3f\n"), PedalTags[p], Axis.Index, Axis.How.rest, Axis.How.full, Axis.How.opposite, Axis.How.dead_zone);
			}
		}
		for (int32 w = 0; w < WorkCount; w++)
		{
			if (Does.Buttons[w] != INDEX_NONE)
			{
				Text += Head + FString::Printf(TEXT("%s=%d\n"), WorkTags[w], Does.Buttons[w] + 1);
			}
		}
		if (Does.Steers())
		{
			Text += Head + FString::Printf(TEXT("turn=%d\n"), Does.Turn) + Head + FString::Printf(TEXT("ratio=%d\n"), Does.Ratio) + Head + FString::Printf(TEXT("deadzone=%d\n"), Does.DeadZone);
		}
	}
	return Text;
}

bool FGlpRig::ReadLine(const FString& Key, const FString& Value)
{
	TArray<FString> Parts;
	if (Key.ParseIntoArray(Parts, TEXT(".")) != 3 || Parts[0] != TEXT("rig"))
	{
		return false;
	}
	FGlpDeviceWork& Does = Known.FindOrAdd(Parts[1]);
	const FString& What = Parts[2];
	if (What == TEXT("name"))
	{
		Does.Name = Value;
	}
	else if (What == TEXT("turn"))
	{
		Does.Turn = FMath::Clamp(FCString::Atoi(*Value), FGlpDeviceWork::LeastTurn, FGlpDeviceWork::MostTurn);
	}
	else if (What == TEXT("ratio"))
	{
		Does.Ratio = FMath::Clamp(FCString::Atoi(*Value), FGlpDeviceWork::LeastRatio, FGlpDeviceWork::MostRatio);
	}
	else if (What == TEXT("deadzone"))
	{
		Does.DeadZone = FMath::Clamp(FCString::Atoi(*Value), 0, FGlpDeviceWork::MostDeadZone);
	}
	for (int32 p = 0; p < PedalCount; p++)
	{
		TArray<FString> Numbers5;
		if (What != PedalTags[p] || Value.ParseIntoArray(Numbers5, TEXT(" ")) != 5)
		{
			continue;
		}
		auto Reading = [&Numbers5](int32 i) { return FMath::Clamp(FCString::Atof(*Numbers5[i]), -1.f, 1.f); };
		const int32 Index = FCString::Atoi(*Numbers5[0]);
		if (Index >= 0 && Index < FGlpDevice::MostAxes && Reading(1) != Reading(2))
		{
			Does.Axes[p] = { Index, glp_axis{ Reading(1), Reading(2), Reading(3), FMath::Clamp(Reading(4), 0.f, 0.5f), 1.f, 1.f } };
		}
	}
	for (int32 w = 0; w < WorkCount; w++)
	{
		if (const int32 Number = FCString::Atoi(*Value); What == WorkTags[w] && Number >= 1 && Number <= FGlpDevice::MostButtons)
		{
			Does.Buttons[w] = Number - 1;
		}
	}
	return true;
}

// ---- finding out ------------------------------------------------------------------------------------------------

int32 FGlpAssignment::Count()
{
	return UE_ARRAY_COUNT(Steps);
}

const TCHAR* FGlpAssignment::Question() const
{
	return Step == INDEX_NONE ? TEXT("") : IsDone() ? TEXT("THAT IS ALL: TRY IT BELOW") : Steps[Step].Question;
}

const TCHAR* FGlpAssignment::Hint() const
{
	return Step == INDEX_NONE ? TEXT("") : IsDone() ? TEXT("ENTER: keep it") : Steps[Step].Hint;
}

void FGlpAssignment::Begin(const FGlpRig& Rig)
{
	Drop();
	// The angles that were set for a wheel stay with it; what its axes and buttons do is asked anew.
	for (const auto& Entry : Rig.Known)
	{
		FGlpDeviceWork& Kept = Draft.Add(Entry.Key);
		Kept.Name = Entry.Value.Name;
		Kept.Turn = Entry.Value.Turn;
		Kept.Ratio = Entry.Value.Ratio;
		Kept.DeadZone = Entry.Value.DeadZone;
	}
	Ask(0);
}

void FGlpAssignment::Drop()
{
	if (const FGlpLibrary* const Library = FGlpLibrary::Get(); Library && Finder)
	{
		Library->FinderDestroy(Finder);
	}
	Finder = 0;
	Step = INDEX_NONE;
	Draft.Reset();
	Past.Reset();
	Order.Reset();
	Down.Reset();
	Met.Reset();
	Says.Reset();
}

void FGlpAssignment::Ask(int32 NewStep)
{
	const FGlpLibrary* const Library = FGlpLibrary::Get();
	if (Library && Finder)
	{
		Library->FinderDestroy(Finder);
	}
	Finder = 0;
	Order.Reset();
	Past.SetNum(FMath::Max(NewStep, 0));
	Past.Add(Draft);
	Says.SetNum(NewStep);
	Step = NewStep;
	bFresh = true;
}

void FGlpAssignment::Answer(FString Text)
{
	UE_LOG(LogGlpRig, Log, TEXT("%s"), *Text);
	const int32 Was = Step;
	Ask(Step + 1);
	Says[Was] = MoveTemp(Text);
}

void FGlpAssignment::Skip()
{
	if (!IsOn() || IsDone() || Steps[Step].Pedal < EGlpPedal::Clutch)
	{
		return;   // no driving without a wheel, a gas and a brake
	}
	const EGlpWork Work = Steps[Step].Work;
	const bool bGate = Steps[Step].Pedal == EGlpPedal::Count;
	Ask(bGate && Work == EGlpWork::First ? StepOf(EGlpWork::Take) : bGate && Work >= EGlpWork::Fifth && Work <= EGlpWork::Seventh ? StepOf(EGlpWork::Reverse) : Step + 1);
}

void FGlpAssignment::StepBack()
{
	if (!IsOn() || Step == 0)
	{
		return;
	}
	// Back to the last question that was answered or could be: the skipped gears are passed over again.
	int32 To = Step - 1;
	while (To > StepOf(EGlpWork::First) && To < StepOf(EGlpWork::Take) && Says[To].IsEmpty())
	{
		To--;
	}
	Draft = Past[To];
	Ask(To);
}

bool FGlpAssignment::Finish(FGlpRig& Rig)
{
	if (!IsOn() || !IsDone())
	{
		return false;
	}
	for (const auto& Entry : Rig.Known)
	{
		if (!Met.Contains(Entry.Key))
		{
			Draft.Add(Entry.Key, Entry.Value);
		}
	}
	Rig.Known = MoveTemp(Draft);
	Drop();
	return true;
}

bool FGlpAssignment::Update(const TArray<FGlpDevice>& Devices, float DeltaSeconds)
{
	const FGlpLibrary* const Library = FGlpLibrary::Get();
	if (!IsOn() || IsDone() || !Library)
	{
		return false;
	}
	for (const FGlpDevice& Device : Devices)
	{
		if (Device.bThere)
		{
			Met.Add(Device.Id);
		}
	}
	const FStep& Now = Steps[Step];
	auto DraftOf = [this](const FGlpDevice& Device) -> FGlpDeviceWork&
	{
		FGlpDeviceWork& Work = Draft.FindOrAdd(Device.Id);
		Work.Name = Device.Name;
		return Work;
	};
	if (Now.Pedal == EGlpPedal::Count)
	{
		// A button that goes down after the question was put, and has no work yet. Some devices hold buttons down for good (a dial's position, a lever that is plugged in): those never go down.
		bool bAnswered = false;
		for (const FGlpDevice& Device : Devices)
		{
			TArray<uint32>& Was = Down.FindOrAdd(Device.Id);
			const bool bKnown = Was.Num() > 0 && !bFresh;
			for (int32 b = 0; b < FGlpDevice::MostButtons && bKnown && Device.bThere && !bAnswered; b++)
			{
				if (!Device.Button(b) || (Was[b / 32] >> (b % 32) & 1) != 0)
				{
					continue;
				}
				FGlpDeviceWork& Work = DraftOf(Device);
				if (MakeArrayView(Work.Buttons).Contains(b))
				{
					continue;
				}
				Work.Buttons[static_cast<int32>(Now.Work)] = b;
				bAnswered = true;
				Answer(FString::Printf(TEXT("%s: button %d of %s"), Now.Found, b + 1, *Device.Name));
			}
			TArray<uint32>& Is = Down.FindOrAdd(Device.Id);
			Is.SetNum(UE_ARRAY_COUNT(Device.Buttons));
			FMemory::Memcpy(Is.GetData(), Device.Buttons, sizeof(Device.Buttons));
		}
		bFresh = false;
		return bAnswered;
	}

	TArray<float, TInlineAllocator<64>> Raw;
	TArray<int32, TInlineAllocator<64>> Taken;
	TArray<FString> Ids;
	for (const FGlpDevice& Device : Devices)
	{
		if (!Device.bThere)
		{
			continue;
		}
		Ids.Add(Device.Id);
		const FGlpDeviceWork* const Work = Draft.Find(Device.Id);
		for (int32 a = 0; a < FGlpDevice::MostAxes; a++)
		{
			Raw.Add(Device.Axes[a]);
			int32 Had = 0;
			for (int32 p = 0; Work && p < PedalCount; p++)
			{
				const FGlpDeviceWork::FAxis& Axis = Work->Axes[p];
				if (Axis.Index == a)
				{
					// The wheel's axis is all the wheel's, a pedal's own as well; only one that rests in the middle can have another pedal on its other side.
					const int32 Side = p == 0 || FMath::Abs(Axis.How.rest) > 0.6f ? 2 : Axis.How.full > Axis.How.rest ? 1 : -1;
					Had = Had == 0 ? Side : 2;
				}
			}
			Taken.Add(Had);
		}
	}
	if (Finder == 0 || Ids != Order)
	{
		// The question's first frame, or a device came or went while it stood: it begins again with what there is.
		if (Finder)
		{
			Library->FinderDestroy(Finder);
		}
		Finder = Library->FinderCreate(Raw.Num());
		Order = Ids;
	}
	bFresh = false;
	if (Raw.IsEmpty() || !Finder)
	{
		return false;
	}
	Library->FinderFeed(Finder, Raw.GetData(), Raw.Num(), DeltaSeconds);
	glp_axis How{};
	const int32 Found = Now.Pedal == EGlpPedal::Steer ? Library->FinderWheel(Finder, &How) : Library->FinderPedal(Finder, Taken.GetData(), Taken.Num(), &How);
	if (Found < 0)
	{
		return false;
	}
	const FGlpDevice* const Device = Devices.FindByPredicate([&Ids, Found](const FGlpDevice& One) { return One.Id == Ids[Found / FGlpDevice::MostAxes]; });
	if (!Device)
	{
		return false;
	}
	DraftOf(*Device).Axes[static_cast<int32>(Now.Pedal)] = { Found % FGlpDevice::MostAxes, How };
	Answer(FString::Printf(TEXT("%s: axis %d of %s%s"), Now.Found, Found % FGlpDevice::MostAxes + 1, *Device->Name, How.full < How.rest ? TEXT(", turned round") : TEXT("")));
	return true;
}

// ---- checks -----------------------------------------------------------------------------------------------------

int32 FGlpRig::SelfTest(TArray<FString>& Failures)
{
	int32 Checks = 0;
	auto Expect = [&Checks, &Failures](bool bHolds, const TCHAR* What)
	{
		Checks++;
		if (!bHolds)
		{
			Failures.Add(FString::Printf(TEXT("wheel set: %s"), What));
		}
	};
	// A base with paddles, pedals of another maker that read full at rest and run backwards, and a shifter: three devices, one set.
	TArray<FGlpDevice> Devices;
	Devices.SetNum(3);
	const TCHAR* const Ids[] = { TEXT("base"), TEXT("pedals"), TEXT("shifter") };
	for (int32 i = 0; i < 3; i++)
	{
		Devices[i].Id = Devices[i].Name = Ids[i];
		Devices[i].bThere = true;
	}
	for (int32 a = 0; a < 3; a++)
	{
		Devices[1].Axes[a] = 1.f;
	}
	FGlpRig Rig;
	for (const auto& Line : TArray<TPair<const TCHAR*, const TCHAR*>>{ { TEXT("rig.base.name"), TEXT("Base") }, { TEXT("rig.base.steer"), TEXT("0 0 1 -1 0") }, { TEXT("rig.base.up"), TEXT("5") }, { TEXT("rig.base.down"), TEXT("6") },
		{ TEXT("rig.base.take"), TEXT("1") }, { TEXT("rig.base.turn"), TEXT("900") }, { TEXT("rig.base.ratio"), TEXT("12") }, { TEXT("rig.pedals.gas"), TEXT("0 1 -0.94 1 0.03") }, { TEXT("rig.pedals.brake"), TEXT("1 1 -0.94 1 0.03") },
		{ TEXT("rig.pedals.clutch"), TEXT("2 1 -0.94 1 0.03") }, { TEXT("rig.shifter.gear1"), TEXT("9") }, { TEXT("rig.shifter.gear2"), TEXT("10") }, { TEXT("rig.shifter.reverse"), TEXT("15") } })
	{
		Expect(Rig.ReadLine(Line.Key, Line.Value), TEXT("a line of its own is read"));
	}
	Expect(!Rig.ReadLine(TEXT("paint.flat12"), TEXT("1")) && !Rig.ReadLine(TEXT("wheel.gain"), TEXT("1")), TEXT("a line of somebody else's is left alone"));
	Rig.Update(Devices);
	Expect(Rig.HasWheel() && Rig.Has(EGlpPedal::Clutch) && Rig.HasLever() && Rig.LeverGear() == 0, TEXT("the three devices make one set, the lever in neutral"));
	Expect(Rig.Position(EGlpPedal::Gas) == 0.f && Rig.Position(EGlpPedal::Brake) == 0.f && Rig.Position(EGlpPedal::Clutch) == 0.f, TEXT("pedals that read full at rest are at rest"));
	Devices[0].Axes[0] = 0.5f;          // 225 of 450 degrees to the right
	Devices[1].Axes[0] = -1.f;
	Devices[2].Buttons[0] = 1u << 9;
	Rig.Update(Devices);
	Expect(Rig.Position(EGlpPedal::Gas) == 1.f && Rig.Position(EGlpPedal::Brake) == 0.f && Rig.LeverGear() == 2 && Rig.Pressed(EGlpWork::Second), TEXT("the gas pressed home and the lever in second"));
	Expect(FMath::IsNearlyEqual(Rig.SteerShare(FMath::DegreesToRadians(32.f)), 225.f / 12.f / 32.f, 1e-4f), TEXT("the car's wheels turn by the wheel's degrees over the ratio"));
	Rig.Steering().Turn = 1080;
	Expect(FMath::IsNearlyEqual(Rig.SteerShare(FMath::DegreesToRadians(32.f)), 270.f / 12.f / 32.f, 1e-4f), TEXT("a wheel that turns farther gives more at the same reading"));
	Devices[2].Buttons[0] = 1u << 14;
	Rig.Update(Devices);
	Expect(Rig.LeverGear() == -1 && !Rig.Pressed(EGlpWork::Second), TEXT("the lever in reverse"));
	const FString Kept = Rig.Lines();
	FGlpRig Again;
	TArray<FString> Lines;
	Kept.ParseIntoArrayLines(Lines);
	for (const FString& Line : Lines)
	{
		FString Key, Value;
		Expect(Line.Split(TEXT("="), &Key, &Value) && Again.ReadLine(Key, Value), TEXT("what was written is read"));
	}
	Expect(Again.Lines() == Kept && !Kept.IsEmpty(), TEXT("and is the same afterwards"));
	Devices[0].bThere = false;
	Rig.Update(Devices);
	Expect(!Rig.HasWheel() && Rig.Position(EGlpPedal::Steer) == 0.f && Rig.Has(EGlpPedal::Gas), TEXT("a base that is pulled out steers no more"));
	Again.ReadLine(TEXT("rig.base.steer"), TEXT("99 0 1 -1 0"));
	Again.ReadLine(TEXT("rig.base.turn"), TEXT("99999"));
	Again.ReadLine(TEXT("rig.base.up"), TEXT("-3"));
	Expect(Again.Known[TEXT("base")].Axes[0].Index == 0 && Again.Known[TEXT("base")].Turn == FGlpDeviceWork::MostTurn && Again.Known[TEXT("base")].Buttons[0] == 4, TEXT("nonsense in the file is not taken"));
	return Checks;
}

int32 FGlpAssignment::SelfTest(TArray<FString>& Failures)
{
	int32 Checks = 0;
	auto Expect = [&Checks, &Failures](bool bHolds, const TCHAR* What)
	{
		Checks++;
		if (!bHolds)
		{
			Failures.Add(FString::Printf(TEXT("assignment: %s"), What));
		}
	};
	// A set as bad as they come: the wheel counts the other way, gas and brake share an axis of the base, the clutch reads full at rest, a dial holds a button down for good.
	TArray<FGlpDevice> Devices;
	Devices.SetNum(2);
	Devices[0].Id = Devices[0].Name = TEXT("base");
	Devices[1].Id = Devices[1].Name = TEXT("extra");
	Devices[0].bThere = Devices[1].bThere = true;
	Devices[1].Axes[3] = 1.f;
	Devices[0].Buttons[0] = 1u << 20;
	FGlpRig Rig;
	FGlpAssignment Walk;
	Walk.Begin(Rig);
	auto Move = [&Walk, &Devices](int32 Device, int32 Axis, float To, float Hold)
	{
		const float From = Devices[Device].Axes[Axis];
		const int32 At = Walk.Number();
		for (int32 i = 1; i <= 30 && Walk.Number() == At; i++)
		{
			Devices[Device].Axes[Axis] = From + (To - From) * i / 30.f;
			Walk.Update(Devices, 1.f / 60.f);
		}
		for (float t = 0.f; t < Hold && Walk.Number() == At; t += 1.f / 60.f)
		{
			Walk.Update(Devices, 1.f / 60.f);
		}
	};
	auto Press = [&Walk, &Devices](int32 Device, int32 Button)
	{
		Walk.Update(Devices, 1.f / 60.f);
		Devices[Device].Buttons[Button / 32] |= 1u << (Button % 32);
		Walk.Update(Devices, 1.f / 60.f);
		Walk.Update(Devices, 1.f / 60.f);
		Devices[Device].Buttons[Button / 32] &= ~(1u << (Button % 32));
		Walk.Update(Devices, 1.f / 60.f);
	};
	Walk.Skip();
	Expect(Walk.Number() == 1, TEXT("there is no driving without a wheel"));
	Move(0, 0, 0.25f, 0.6f);
	Expect(Walk.Number() == 2, TEXT("the wheel is found"));
	Move(0, 0, 0.f, 0.1f);
	Move(0, 1, 1.f, 0.3f);
	Move(0, 1, 0.f, 0.6f);
	Expect(Walk.Number() == 3, TEXT("the gas is found"));
	Move(0, 1, -1.f, 0.3f);
	Move(0, 1, 0.f, 0.6f);
	Expect(Walk.Number() == 4, TEXT("the brake is found on the gas's axis"));
	Move(1, 3, -1.f, 0.3f);
	Move(1, 3, 1.f, 0.6f);
	Expect(Walk.Number() == 5, TEXT("the clutch is found"));
	Press(0, 4);
	Press(0, 4);
	Expect(Walk.Number() == 6, TEXT("a paddle is not two"));
	Press(0, 5);
	Expect(Walk.Number() == 7, TEXT("the other paddle"));
	Walk.Skip();
	Expect(Walk.Number() == StepOf(EGlpWork::Take) + 1, TEXT("no lever, no gears"));
	Walk.StepBack();
	Expect(Walk.Number() == StepOf(EGlpWork::First) + 1, TEXT("and the way back is to the lever"));
	for (int32 Gear = 0; Gear < 5; Gear++)
	{
		Press(1, Gear);
	}
	Walk.Skip();
	Press(1, 9);
	Expect(Walk.Number() == StepOf(EGlpWork::Take) + 1, TEXT("five gears and reverse"));
	Press(0, 0);
	Press(0, 1);
	Walk.Skip();
	Walk.Skip();
	Expect(Walk.IsDone() && !Rig.IsAssigned(), TEXT("nothing changes before it is kept"));
	Expect(Walk.Finish(Rig) && !Walk.IsOn() && Rig.IsAssigned(), TEXT("then it is the set"));
	Devices[0].Axes[0] = -1.f;   // this wheel's right
	Devices[0].Axes[1] = -1.f;
	Devices[1].Buttons[0] = 1u << 4;
	Rig.Update(Devices);
	Expect(Rig.Position(EGlpPedal::Steer) == 1.f && Rig.Position(EGlpPedal::Gas) == 0.f && Rig.Position(EGlpPedal::Brake) == 1.f && Rig.Position(EGlpPedal::Clutch) == 0.f && Rig.LeverGear() == 5,
		TEXT("and it drives: right is right, the brake is the brake, the lever in fifth"));

	// Another wheel takes its place on the desk: the first one's work is still known when it comes back.
	TArray<FGlpDevice> Second;
	Second.SetNum(1);
	Second[0].Id = Second[0].Name = TEXT("second");
	Second[0].bThere = true;
	Swap(Devices, Second);
	Walk.Begin(Rig);
	Move(0, 0, -0.25f, 0.6f);
	Move(0, 0, 0.f, 0.1f);
	for (const int32 Pedal : { 2, 5 })
	{
		Move(0, Pedal, 1.f, 0.3f);
		Move(0, Pedal, 0.f, 0.6f);
	}
	for (int32 i = 0; i < 8; i++)
	{
		Walk.Skip();
	}
	Expect(Walk.Finish(Rig) && Rig.Known.Num() == 3, TEXT("a second wheel is assigned beside the first"));
	Rig.Update(Devices);
	Expect(Rig.HasWheel() && Rig.Has(EGlpPedal::Brake) && !Rig.Has(EGlpPedal::Clutch) && !Rig.HasLever(), TEXT("the second wheel's set is its own"));
	Rig.Update(Second);
	Expect(Rig.Position(EGlpPedal::Steer) == 1.f && Rig.Position(EGlpPedal::Brake) == 1.f && Rig.LeverGear() == 5, TEXT("and the first one drives as before when it is back"));
	return Checks;
}
