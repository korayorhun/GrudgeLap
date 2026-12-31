#include "GlpInput.h"

#include "GameFramework/InputSettings.h"
#include "GameFramework/PlayerController.h"
#include "GameFramework/PlayerInput.h"
#include "GenericPlatform/GenericPlatformInputDeviceMapper.h"
#include "GlpLibrary.h"
#include "HAL/IConsoleManager.h"
#include "InputKeyEventArgs.h"
#include "Misc/CommandLine.h"

DEFINE_LOG_CATEGORY_STATIC(LogGlpInput, Log, All);

namespace
{
	// The keys the game reads (InputSetup.Register); a scripted run can only press these.
	const FKey Watched[] = {
		EKeys::Left, EKeys::A, EKeys::Right, EKeys::D, EKeys::Up, EKeys::W, EKeys::Down, EKeys::S,
		EKeys::LeftShift, EKeys::RightShift, EKeys::E, EKeys::PageUp, EKeys::Q, EKeys::PageDown,
		EKeys::One, EKeys::Two, EKeys::Three, EKeys::Four, EKeys::Five, EKeys::Six, EKeys::Seven,
		EKeys::N, EKeys::R, EKeys::Enter, EKeys::SpaceBar, EKeys::BackSpace, EKeys::C, EKeys::U, EKeys::F5, EKeys::F8, EKeys::F9,
		EKeys::F11, EKeys::F12, EKeys::Escape,
		// The title screen's weather, hour and music folder (0.77): until the hour came the keyboard's H and M were never
		// read, as they were missing here; only a scripted run could press them.
		EKeys::H, EKeys::L, EKeys::M,
		// The update check (0.78, as the Godot version's F10) and the frame rate's counter (0.81, its F6).
		EKeys::F10, EKeys::F6,
		// The pad's buttons (InputSetup): the stick and the triggers are read as axes.
		EKeys::Gamepad_DPad_Left, EKeys::Gamepad_DPad_Right, EKeys::Gamepad_DPad_Up, EKeys::Gamepad_DPad_Down,
		EKeys::Gamepad_LeftStick_Left, EKeys::Gamepad_LeftStick_Right,
		EKeys::Gamepad_FaceButton_Bottom, EKeys::Gamepad_FaceButton_Right, EKeys::Gamepad_FaceButton_Left, EKeys::Gamepad_FaceButton_Top,
		EKeys::Gamepad_LeftShoulder, EKeys::Gamepad_RightShoulder, EKeys::Gamepad_Special_Left, EKeys::Gamepad_Special_Right,
		EKeys::Gamepad_LeftThumbstick, EKeys::Gamepad_RightThumbstick,
		// The sticks as arrows (0.99): with a little wheel in the left one's place the right stick alone goes through the menus.
		EKeys::Gamepad_LeftStick_Up, EKeys::Gamepad_LeftStick_Down,
		EKeys::Gamepad_RightStick_Left, EKeys::Gamepad_RightStick_Right, EKeys::Gamepad_RightStick_Up, EKeys::Gamepad_RightStick_Down,
	};

	const struct { const TCHAR* Name; FKey Key; } AxisNames[] = {
		{ TEXT("LX"), EKeys::Gamepad_LeftX }, { TEXT("LY"), EKeys::Gamepad_LeftY }, { TEXT("RX"), EKeys::Gamepad_RightX }, { TEXT("RY"), EKeys::Gamepad_RightY },
		{ TEXT("LT"), EKeys::Gamepad_LeftTriggerAxis }, { TEXT("RT"), EKeys::Gamepad_RightTriggerAxis } };

	const struct { const TCHAR* Name; FKey Key; } FreeButtons[] = {
		{ TEXT("up"), EKeys::Gamepad_DPad_Up }, { TEXT("down"), EKeys::Gamepad_DPad_Down }, { TEXT("left"), EKeys::Gamepad_DPad_Left }, { TEXT("right"), EKeys::Gamepad_DPad_Right },
		{ TEXT("lb"), EKeys::Gamepad_LeftShoulder }, { TEXT("rb"), EKeys::Gamepad_RightShoulder }, { TEXT("ls"), EKeys::Gamepad_LeftThumbstick }, { TEXT("rs"), EKeys::Gamepad_RightThumbstick } };

	const TCHAR* const ShiftTags[] = { TEXT("wheel.up"), TEXT("wheel.down"), TEXT("wheel.neutral"), TEXT("wheel.reverse") };

	// Stick travel below this is rest (InputSetup.StickDeadzone).
	constexpr float StickDeadzone = 0.12f;

	float MoveToward(float Current, float Target, float MaxDelta)
	{
		return FMath::Abs(Target - Current) <= MaxDelta ? Target : Current + FMath::Sign(Target - Current) * MaxDelta;
	}

	/** Pedals ramp up over RiseSeconds and down over FallSeconds (KeyboardDriver.Ramp). */
	float Ramp(float Current, bool bPressed, float DeltaSeconds, float RiseSeconds, float FallSeconds)
	{
		return MoveToward(Current, bPressed ? 1.f : 0.f, DeltaSeconds / (bPressed ? RiseSeconds : FallSeconds));
	}

	/** "<from>-<to>" in seconds. */
	FVector2f Span(const FString& Text)
	{
		FString From, To;
		return Text.Split(TEXT("-"), &From, &To) ? FVector2f(FCString::Atof(*From), FCString::Atof(*To)) : FVector2f(-1.f, -1.f);
	}
}

float FGlpWheelSetup::Read(float Raw) const
{
	const FGlpLibrary* const Library = FGlpLibrary::Get();
	const glp_axis Axis{ Centre, 1.f, -1.f, DeadZone / 100.f, 1.f, Gain / 100.f };
	return Library ? Library->AxisValue(&Axis, Raw) : 0.f;
}

bool FGlpWheelSetup::Assign(EGlpShift Does, const FKey& Key)
{
	if (!Free().Contains(Key))
	{
		return false;
	}
	FKey& Mine = Buttons[static_cast<int32>(Does)];
	for (FKey& Other : Buttons)
	{
		if (&Other != &Mine && Other == Key)
		{
			Other = Mine;
		}
	}
	Mine = Key;
	return true;
}

bool FGlpWheelSetup::Uses(const FKey& Key) const
{
	return MakeArrayView(Buttons).Contains(Key);
}

TConstArrayView<FKey> FGlpWheelSetup::Free()
{
	static const TArray<FKey> Keys = []
	{
		TArray<FKey> Made;
		for (const auto& Button : FreeButtons)
		{
			Made.Add(Button.Key);
		}
		return Made;
	}();
	return Keys;
}

FString FGlpWheelSetup::Lines() const
{
	FString Text = FString::Printf(TEXT("wheel.gain=%d\nwheel.deadzone=%d\nwheel.centre=%.4f\n"), Gain, DeadZone, Centre);
	for (int32 i = 0; i < UE_ARRAY_COUNT(ShiftTags); i++)
	{
		for (const auto& Button : FreeButtons)
		{
			Text += Button.Key == Buttons[i] ? FString::Printf(TEXT("%s=%s\n"), ShiftTags[i], Button.Name) : FString();
		}
	}
	return Text;
}

bool FGlpWheelSetup::ReadLine(const FString& Key, const FString& Value)
{
	if (Key == TEXT("wheel.gain"))
	{
		Gain = FMath::Clamp(FCString::Atoi(*Value), LeastGain, MostGain);
		return true;
	}
	if (Key == TEXT("wheel.deadzone"))
	{
		DeadZone = FMath::Clamp(FCString::Atoi(*Value), 0, MostDeadZone);
		return true;
	}
	if (Key == TEXT("wheel.centre"))
	{
		Centre = FMath::Clamp(FCString::Atof(*Value), -0.3f, 0.3f);
		return true;
	}
	for (int32 i = 0; i < UE_ARRAY_COUNT(ShiftTags); i++)
	{
		if (Key == ShiftTags[i])
		{
			for (const auto& Button : FreeButtons)
			{
				if (Value == Button.Name)
				{
					Assign(static_cast<EGlpShift>(i), Button.Key);
				}
			}
			return true;
		}
	}
	return false;
}

FGlpInput::FGlpInput()
{
	if (FString Text; FParse::Value(FCommandLine::Get(), TEXT("GlpAxes="), Text, false))
	{
		TArray<FString> Entries;
		const TCHAR* Separators[] = { TEXT(","), TEXT("+") };
		Text.ParseIntoArray(Entries, Separators, UE_ARRAY_COUNT(Separators));
		for (const FString& Entry : Entries)
		{
			FString When, What, Name, Value, First, Last;
			if (!Entry.Split(TEXT(":"), &When, &What) || !What.Split(TEXT("="), &Name, &Value))
			{
				continue;
			}
			for (const auto& Axis : AxisNames)
			{
				if (Name.Equals(Axis.Name, ESearchCase::IgnoreCase))
				{
					const FVector2f Seconds = Span(When);
					const bool bMoves = Value.Split(TEXT("~"), &First, &Last);
					Axes.Add({ Axis.Key, Seconds.X, Seconds.Y, FCString::Atof(bMoves ? *First : *Value), FCString::Atof(bMoves ? *Last : *Value) });
				}
			}
		}
	}
	if (FString Text; FParse::Value(FCommandLine::Get(), TEXT("GlpUnplug="), Text, false))
	{
		Unplugged = Span(Text);
	}
	// The scripted mouse: "<seconds>:<x>,<y>[:click]" entries joined by "+", in the order of their times.
	if (FString Points; FParse::Value(FCommandLine::Get(), TEXT("GlpMouse="), Points, false))
	{
		TArray<FString> Entries;
		Points.ParseIntoArray(Entries, TEXT("+"));
		for (const FString& Entry : Entries)
		{
			TArray<FString> Parts;
			Entry.ParseIntoArray(Parts, TEXT(":"));
			FString X, Y;
			if (Parts.Num() >= 2 && Parts[1].Split(TEXT(","), &X, &Y))
			{
				FMouse Move;
				Move.At = FCString::Atof(*Parts[0]);
				Move.Point = FVector2f(FCString::Atof(*X), FCString::Atof(*Y));
				for (int32 i = 2; i < Parts.Num(); i++)
				{
					const FString& What = Parts[i];
					Move.bClick |= What.Equals(TEXT("click"), ESearchCase::IgnoreCase);
					Move.Button = What.Equals(TEXT("down"), ESearchCase::IgnoreCase) ? 1 : What.Equals(TEXT("up"), ESearchCase::IgnoreCase) ? -1 : Move.Button;
					if (What.StartsWith(TEXT("wheel"), ESearchCase::IgnoreCase))
					{
						Move.Wheel = FCString::Atoi(*What.Mid(5));
					}
				}
				Mouse.Add(Move);
			}
		}
	}
	FString Keys;
	if (!FParse::Value(FCommandLine::Get(), TEXT("GlpKeys="), Keys, false))
	{
		return;
	}
	// "+" as well as ",": cmd splits batch arguments at commas.
	TArray<FString> Entries;
	const TCHAR* Separators[] = { TEXT(","), TEXT("+") };
	Keys.ParseIntoArray(Entries, Separators, UE_ARRAY_COUNT(Separators));
	for (const FString& Entry : Entries)
	{
		FString When, Name;
		if (!Entry.Split(TEXT(":"), &When, &Name))
		{
			continue;
		}
		FScripted Press;
		Press.Key = FKey(*Name);
		FString From, To;
		if (When.Split(TEXT("-"), &From, &To))
		{
			Press.From = FCString::Atof(*From);
			Press.To = FCString::Atof(*To);
		}
		else
		{
			// A tap: held for a tenth of a second, long enough to be seen by any frame rate.
			Press.From = FCString::Atof(*When);
			Press.To = Press.From + 0.1f;
		}
		if (Press.Key.IsValid())
		{
			Script.Add(Press);
		}
	}
}

bool FGlpInput::ScriptedMouse(FVector2f& Point, bool& bClick) const
{
	if (!Mouse.IsValidIndex(MouseNow))
	{
		return false;
	}
	Point = MousePoint;
	bClick = bMouseClick;
	return true;
}

namespace
{
	/** A pad's reading into the engine as its own plugin hands it over: the controller's next tick takes it through its dead zones. */
	void Send(APlayerController* Player, const FKey& Axis, float Value)
	{
		Player->InputKey(FInputKeyEventArgs(nullptr, IPlatformInputDeviceMapper::Get().GetDefaultInputDevice(), Axis, Value, 1.f / 60.f, 1, 0));
	}
}

void FGlpInput::PlayDriver(APlayerController* Player, const glp_inputs& Wish)
{
	if (Player)
	{
		bDriven = true;
		Send(Player, EKeys::Gamepad_LeftX, Wish.steer);
		Send(Player, EKeys::Gamepad_RightTriggerAxis, Wish.throttle);
		Send(Player, EKeys::Gamepad_LeftTriggerAxis, Wish.brake);
	}
}

void FGlpInput::PlayAxes(APlayerController* Player, float Time)
{
	if (!Player || Axes.IsEmpty())
	{
		return;
	}
	const bool bPulled = Time >= Unplugged.X && Time < Unplugged.Y;
	TSet<FKey> Moved;
	for (const FScriptedAxis& Axis : Axes)
	{
		if (!bPulled && Time >= Axis.From && Time < Axis.To && !Moved.Contains(Axis.Axis))
		{
			Send(Player, Axis.Axis, FMath::Lerp(Axis.First, Axis.Last, (Time - Axis.From) / (Axis.To - Axis.From)));
			Moved.Add(Axis.Axis);
		}
	}
	for (const FKey& Axis : AxesHeld)
	{
		if (!Moved.Contains(Axis))
		{
			Send(Player, Axis, 0.f);
		}
	}
	AxesHeld = MoveTemp(Moved);
}

void FGlpInput::Attach()
{
	Detach();
	PadsChanged = IPlatformInputDeviceMapper::Get().GetOnInputDeviceConnectionChange().AddLambda([this](EInputDeviceConnectionState, FPlatformUserId, FInputDeviceId) { CountPads(); });
	CountPads();
}

void FGlpInput::Detach()
{
	Assignment.Drop();
	Devices.Close();
	if (PadsChanged.IsValid())
	{
		IPlatformInputDeviceMapper::Get().GetOnInputDeviceConnectionChange().Remove(PadsChanged);
		PadsChanged.Reset();
	}
}

void FGlpInput::CountPads()
{
	const IPlatformInputDeviceMapper& Mapper = IPlatformInputDeviceMapper::Get();
	const FInputDeviceId Keyboard = Mapper.GetDefaultInputDevice();
	auto Pads = [&Keyboard](const TArray<FInputDeviceId>& Devices)
	{
		int32 Count = 0;
		for (const FInputDeviceId Device : Devices)
		{
			Count += Device != Keyboard ? 1 : 0;
		}
		return Count;
	};
	TArray<FInputDeviceId> Mine, All;
	Mapper.GetAllConnectedInputDevicesForUser(Mapper.GetPrimaryPlatformUser(), Mine);
	Mapper.GetAllConnectedInputDevices(All);
	if (Pads(Mine) != PadsPlugged)
	{
		PadsPlugged = Pads(Mine);
		UE_LOG(LogGlpInput, Log, TEXT("pad %s"), PadsPlugged > 0 ? TEXT("plugged in") : TEXT("unplugged"));
	}
	bSparePad = Pads(All) > PadsPlugged;
}

void FGlpInput::LookForPads(double Now, bool bMay)
{
	static IConsoleVariable* const Ask = IConsoleManager::Get().FindConsoleVariable(TEXT("XInput.ForceControllerStateUpdate"));
	if (!Ask)
	{
		return;
	}
	if (bAsked)
	{
		Ask->Set(0, ECVF_SetByCode);
		bAsked = false;
	}
	else if (bMay && PadsPlugged == 0 && Now - LookedAt >= 1.0)
	{
		LookedAt = Now;
		Ask->Set(1, ECVF_SetByCode);
		bAsked = true;
	}
}

TConstArrayView<FKey> FGlpInput::KeysOf(EGlpNav Way)
{
	static const FKey Up[] = { EKeys::Up, EKeys::W, EKeys::Gamepad_DPad_Up, EKeys::Gamepad_LeftStick_Up, EKeys::Gamepad_RightStick_Up };
	static const FKey Down[] = { EKeys::Down, EKeys::S, EKeys::Gamepad_DPad_Down, EKeys::Gamepad_LeftStick_Down, EKeys::Gamepad_RightStick_Down };
	static const FKey Left[] = { EKeys::Left, EKeys::A, EKeys::Gamepad_DPad_Left, EKeys::Gamepad_LeftStick_Left, EKeys::Gamepad_RightStick_Left };
	static const FKey Right[] = { EKeys::Right, EKeys::D, EKeys::Gamepad_DPad_Right, EKeys::Gamepad_LeftStick_Right, EKeys::Gamepad_RightStick_Right };
	static const FKey Take[] = { EKeys::Enter, EKeys::Gamepad_FaceButton_Bottom, EKeys::Gamepad_Special_Right };
	static const FKey Back[] = { EKeys::Escape, EKeys::Gamepad_FaceButton_Right, EKeys::Gamepad_Special_Left };
	switch (Way)
	{
	case EGlpNav::Up: return Up;
	case EGlpNav::Down: return Down;
	case EGlpNav::Left: return Left;
	case EGlpNav::Right: return Right;
	case EGlpNav::Take: return Take;
	default: return Back;
	}
}

bool FGlpInput::Counts(const FKey& Key) const
{
	// The little wheel steers and nothing else: resting in the player's hands it would flip through the cars and change the menu's lines.
	return Controller != EGlpController::MiniWheel
		|| (Key != EKeys::Gamepad_LeftStick_Left && Key != EKeys::Gamepad_LeftStick_Right && Key != EKeys::Gamepad_LeftStick_Up && Key != EKeys::Gamepad_LeftStick_Down);
}

bool FGlpInput::Down(EGlpNav Way) const
{
	return KeysOf(Way).ContainsByPredicate([this](const FKey& Key) { return Counts(Key) && Down(Key); });
}

bool FGlpInput::Pressed(EGlpNav Way) const
{
	return KeysOf(Way).ContainsByPredicate([this](const FKey& Key) { return Counts(Key) && Pressed(Key); });
}

FKey FGlpInput::PressedFree() const
{
	const FKey* const Found = FGlpWheelSetup::Free().FindByPredicate([this](const FKey& Key) { return Pressed(Key); });
	return Found ? *Found : FKey();
}

bool FGlpInput::PressedAnyOnPad() const
{
	for (const FKey& Key : Held)
	{
		if (Key.IsGamepadKey() && !WasHeld.Contains(Key))
		{
			return true;
		}
	}
	return false;
}

TArray<FKey> FGlpInput::HeldOnPad() const
{
	static const TSet<FKey> Directions = { EKeys::Gamepad_LeftStick_Left, EKeys::Gamepad_LeftStick_Right, EKeys::Gamepad_LeftStick_Up, EKeys::Gamepad_LeftStick_Down,
		EKeys::Gamepad_RightStick_Left, EKeys::Gamepad_RightStick_Right, EKeys::Gamepad_RightStick_Up, EKeys::Gamepad_RightStick_Down };
	TArray<FKey> Found;
	for (const FKey& Key : Watched)
	{
		if (Key.IsGamepadKey() && Down(Key) && !Directions.Contains(Key))
		{
			Found.Add(Key);
		}
	}
	return Found;
}

void FGlpInput::Update(APlayerController* Player, float Time)
{
	PlayAxes(Player, Time);
	bMouseClick = false;
	MouseWheel = 0;
	while (Mouse.IsValidIndex(MouseNow + 1) && Time >= Mouse[MouseNow + 1].At)
	{
		MouseNow++;
		const FMouse& Entry = Mouse[MouseNow];
		bMouseClick |= Entry.bClick || Entry.Button > 0;
		bMouseHeld = Entry.Button > 0 || (bMouseHeld && Entry.Button == 0);
		MouseWheel += Entry.Wheel;
	}
	if (Mouse.IsValidIndex(MouseNow))
	{
		MousePoint = Mouse[MouseNow].Point;
		if (bMouseHeld && Mouse.IsValidIndex(MouseNow + 1) && Mouse[MouseNow + 1].At > Mouse[MouseNow].At)
		{
			// A held button is a drag: the mouse is on its way to where the next entry has it.
			const float Share = FMath::Clamp((Time - Mouse[MouseNow].At) / (Mouse[MouseNow + 1].At - Mouse[MouseNow].At), 0.f, 1.f);
			MousePoint = FMath::Lerp(Mouse[MouseNow].Point, Mouse[MouseNow + 1].Point, Share);
		}
	}
	WasHeld = MoveTemp(Held);
	Held.Reset();
	for (const FKey& Key : Watched)
	{
		if (Player && Player->IsInputKeyDown(Key))
		{
			Held.Add(Key);
		}
	}
	StickX = Player ? Player->GetInputAnalogKeyState(EKeys::Gamepad_LeftX) : 0.f;
	RightTrigger = Player ? Player->GetInputAnalogKeyState(EKeys::Gamepad_RightTriggerAxis) : 0.f;
	LeftTrigger = Player ? Player->GetInputAnalogKeyState(EKeys::Gamepad_LeftTriggerAxis) : 0.f;
	// A real set (0.100). Its buttons go on as the pad's that have the same work, so every screen understands them; while the set is being assigned they mean nothing yet.
	const bool bPadPressed = PressedAnyOnPad() || FMath::Max(RightTrigger, LeftTrigger) > 0.1f;
	const bool bSet = Controller == EGlpController::WheelSet;
	if (bSet)
	{
		Devices.Open();
		Devices.Poll();
		Rig.Update(Devices.All());
		if (!Assignment.IsOn())
		{
			const TPair<EGlpWork, FKey> Same[] = { { EGlpWork::Take, EKeys::Gamepad_FaceButton_Bottom }, { EGlpWork::Back, EKeys::Gamepad_FaceButton_Right }, { EGlpWork::Camera, EKeys::Gamepad_FaceButton_Top },
				{ EGlpWork::Menu, EKeys::Gamepad_Special_Left }, { EGlpWork::ShiftUp, EKeys::Gamepad_RightShoulder }, { EGlpWork::ShiftDown, EKeys::Gamepad_LeftShoulder } };
			for (const auto& Pair : Same)
			{
				if (Rig.Down(Pair.Key))
				{
					Held.Add(Pair.Value);
				}
			}
			if (const int32 Cross = Rig.Hat(); Cross >= 0)
			{
				// Eight ways as four: straight ones only, so that a slip to the side changes nothing.
				const FKey Ways[] = { EKeys::Gamepad_DPad_Up, EKeys::Gamepad_DPad_Right, EKeys::Gamepad_DPad_Down, EKeys::Gamepad_DPad_Left };
				if (Cross % 90 == 0)
				{
					Held.Add(Ways[Cross / 90 % 4]);
				}
			}
			RightTrigger = FMath::Max(RightTrigger, Rig.Position(EGlpPedal::Gas));
			LeftTrigger = FMath::Max(LeftTrigger, Rig.Position(EGlpPedal::Brake));
		}
	}
	for (FScripted& Press : Script)
	{
		// Held for its span, and for at least one frame: a slow frame (the machine busy elsewhere) can step over
		// a tap's tenth of a second, and the run then waits on the title screen for a key that never came.
		if (Time >= Press.From && (Time < Press.To || !Press.bSeen))
		{
			Held.Add(Press.Key);
			Press.bSeen = true;
		}
	}

	// The pads: what is plugged in, and whether the player's hands are on one.
	RawX = Player && Player->PlayerInput ? FMath::Clamp(Player->PlayerInput->GetRawKeyValue(EKeys::Gamepad_LeftX), -1.f, 1.f) : 0.f;
	const bool bPulled = Time >= Unplugged.X && Time < Unplugged.Y;
	const bool bHad = bHasPad;
	bHasPad = bSet ? Rig.HasWheel() : (PadsPlugged > 0 || !Axes.IsEmpty() || bDriven) && !bPulled;
	if (bHasPad && !bHad)
	{
		bOnPad = true;
	}
	bool bKey = false;
	for (const FKey& Key : Held)
	{
		bKey |= !Key.IsGamepadKey() && !WasHeld.Contains(Key);
	}
	if (bSet && (bPadPressed || (Rig.Touched() && !Assignment.IsOn())))
	{
		bOnPad = true;
		bPadPlays = bPadPressed;
	}
	else if (!bSet && (PressedAnyOnPad() || FMath::Max(RightTrigger, LeftTrigger) > 0.1f || FMath::Abs(RawX) > 0.25f))
	{
		bOnPad = true;
	}
	else if (bKey)
	{
		bOnPad = false;
	}
	// Gone from under the player's hands, until it is back or the keyboard is taken up.
	bLostPad = !bHasPad && !bKey && (bLostPad || (bHad && bOnPad));

	static const bool bLog = FParse::Param(FCommandLine::Get(), TEXT("GlpAxisLog"));
	if (bLog)
	{
		for (const FKey& Key : Held)
		{
			UE_CLOG(!WasHeld.Contains(Key), LogGlpInput, Log, TEXT("pressed %s in frame %llu"), *Key.ToString(), GFrameCounter);
		}
	}
	if (bLog && Time - LoggedAt >= 0.25f)
	{
		LoggedAt = Time;
		UE_LOG(LogGlpInput, Log, TEXT("axes at %.2f: LX raw %.3f, after the engine %.3f, steering %.3f (driven %.3f); RT %.3f, LT %.3f"), Time, RawX, StickX, SteerNow(), Steer, RightTrigger, LeftTrigger);
	}
}

float FGlpInput::PadCurve(float Stick)
{
	return FMath::Abs(Stick) > StickDeadzone ? FMath::Sign(Stick) * FMath::Pow((FMath::Abs(Stick) - StickDeadzone) / (1.f - StickDeadzone), 1.6f) : 0.f;
}

int32 FGlpInput::SelfTest(TArray<FString>& Failures)
{
	// Read where the engine reads them, as the packaged game's settings came out: a scripted key never passes through the engine, so no run with -GlpKeys shows a clash.
	const UInputSettings* Settings = GetDefault<UInputSettings>();
	if (Settings->bF11TogglesFullscreen || Settings->bAltEnterTogglesFullscreen)
	{
		Failures.Add(TEXT("the engine takes F11 or Alt+Enter before the game"));
	}
	UClass* const Reader = UInputSettings::GetDefaultPlayerInputClass();
	if (!Reader || Reader->GetDefaultObject<UPlayerInput>()->DebugExecBindings.Num() > 0)
	{
		Failures.Add(TEXT("the engine's debug keys are bound (F5 would switch its views)"));
	}
	int32 Checks = 2;
	auto Check = [&Failures, &Checks](bool bHeld, const TCHAR* What)
	{
		Checks++;
		if (!bHeld)
		{
			Failures.Add(FString::Printf(TEXT("input: %s"), What));
		}
	};

	// The keyboard and an ordinary pad drive as they did in 0.98.0: its sums, kept here word for word, beside today's over an hour's worth of frames of keys, sticks and triggers taken at random. Every
	// number has to be the same one, not a near one.
	struct F098
	{
		float Steer = 0.f, Throttle = 0.f, Brake = 0.f, Clutch = 0.f;
		void Drive(const FGlpInput& In, float DeltaSeconds, float SpeedMps)
		{
			auto Down = [&In](const FKey& Key) { return In.Held.Contains(Key); };
			if (FMath::Abs(In.StickX) > 0.12f)
			{
				const float Travel = (FMath::Abs(In.StickX) - 0.12f) / (1.f - 0.12f);
				Steer = MoveToward(Steer, FMath::Sign(In.StickX) * FMath::Pow(Travel, 1.6f), 8.f * DeltaSeconds);
			}
			else
			{
				const bool bLeft = Down(EKeys::Left) || Down(EKeys::A) || Down(EKeys::Gamepad_DPad_Left);
				const bool bRight = Down(EKeys::Right) || Down(EKeys::D) || Down(EKeys::Gamepad_DPad_Right);
				const float Target = (bRight ? 1.f : 0.f) - (bLeft ? 1.f : 0.f);
				const float SpeedFactor = FMath::Clamp(SpeedMps / 50.f, 0.f, 1.f);
				const float Rate = Target != 0.f ? FMath::Lerp(2.2f, 1.1f, SpeedFactor) : 3.6f;
				Steer = MoveToward(Steer, Target, Rate * DeltaSeconds);
			}
			Throttle = In.RightTrigger > 0.02f ? FMath::Clamp(In.RightTrigger, 0.f, 1.f) : Ramp(Throttle, Down(EKeys::Up) || Down(EKeys::W) || Down(EKeys::Gamepad_DPad_Up), DeltaSeconds, 0.18f, 0.12f);
			Brake = In.LeftTrigger > 0.02f ? FMath::Clamp(In.LeftTrigger, 0.f, 1.f) : Ramp(Brake, Down(EKeys::Down) || Down(EKeys::S) || Down(EKeys::Gamepad_DPad_Down), DeltaSeconds, 0.15f, 0.10f);
			Clutch = Ramp(Clutch, Down(EKeys::LeftShift) || Down(EKeys::RightShift) || Down(EKeys::Gamepad_FaceButton_Left), DeltaSeconds, 0.12f, 0.25f);
		}
	};
	const FKey Drivers[] = { EKeys::Left, EKeys::A, EKeys::Right, EKeys::D, EKeys::Up, EKeys::W, EKeys::Down, EKeys::S, EKeys::LeftShift, EKeys::RightShift, EKeys::Gamepad_DPad_Left, EKeys::Gamepad_DPad_Right,
		EKeys::Gamepad_DPad_Up, EKeys::Gamepad_DPad_Down, EKeys::Gamepad_FaceButton_Left, EKeys::E, EKeys::Q, EKeys::N, EKeys::R, EKeys::Gamepad_LeftShoulder, EKeys::Gamepad_RightShoulder, EKeys::Gamepad_LeftThumbstick,
		EKeys::Gamepad_RightThumbstick, EKeys::One, EKeys::Four, EKeys::Enter, EKeys::Gamepad_FaceButton_Bottom };
	FGlpInput Now;
	F098 Then;
	FRandomStream Random(98);
	bool bSame = true, bGears = true;
	float Stick = 0.f;
	for (int32 i = 0; i < 200000; i++)
	{
		Now.WasHeld = Now.Held;
		if (Random.GetFraction() < 0.08f)
		{
			const FKey& Key = Drivers[Random.RandHelper(UE_ARRAY_COUNT(Drivers))];
			if (Now.Held.Contains(Key)) { Now.Held.Remove(Key); } else { Now.Held.Add(Key); }
		}
		if (Random.GetFraction() < 0.02f)
		{
			Now.Held.Reset();
		}
		Stick = Random.GetFraction() < 0.03f ? Random.FRandRange(-1.f, 1.f) : Random.GetFraction() < 0.01f ? 0.f : Stick;
		Now.StickX = Stick;
		Now.RawX = Random.FRandRange(-1.f, 1.f);   // which only the little wheel goes by
		Now.RightTrigger = Random.GetFraction() < 0.5f ? 0.f : Random.GetFraction();
		Now.LeftTrigger = Random.GetFraction() < 0.7f ? 0.f : Random.GetFraction();
		const float Step = Random.FRandRange(0.004f, 0.05f), Speed = Random.FRandRange(0.f, 90.f);
		const glp_inputs Out = Now.Drive(Step, Speed, Random.RandHelper(7) - 1, Random.GetFraction() < 0.5f);
		Then.Drive(Now, Step, Speed);
		bSame &= Out.steer == Then.Steer && Out.throttle == Then.Throttle && Out.brake == Then.Brake && Out.clutch == Then.Clutch;
		auto Pressed = [&Now](const FKey& Key) { return Now.Held.Contains(Key) && !Now.WasHeld.Contains(Key); };
		const int32 Gear = Pressed(EKeys::R) || Pressed(EKeys::Gamepad_RightThumbstick) ? -1 : Pressed(EKeys::N) || Pressed(EKeys::Gamepad_LeftThumbstick) ? 0 : Pressed(EKeys::Four) ? 4 : Pressed(EKeys::One) ? 1 : GLP_NO_GEAR_CHANGE;
		bGears &= Out.gear == Gear && Out.whole_lock == 0 && Out.shift_up == (Pressed(EKeys::E) || Pressed(EKeys::Gamepad_RightShoulder) ? 1 : 0) && Out.shift_down == (Pressed(EKeys::Q) || Pressed(EKeys::Gamepad_LeftShoulder) ? 1 : 0)
			&& Out.ignition == (Pressed(EKeys::Enter) || Pressed(EKeys::Gamepad_FaceButton_Bottom) ? 1 : 0);
	}
	Check(bSame, TEXT("the keyboard and an ordinary pad steer, accelerate and brake as in 0.98.0"));
	Check(bGears, TEXT("the keyboard and an ordinary pad change gear as in 0.98.0"));

	// The little wheel: straight, at once, and no hole in the middle.
	FGlpInput Turn;
	Turn.Controller = EGlpController::MiniWheel;
	auto Steered = [&Turn](float Raw) { Turn.RawX = Raw; return Turn.Drive(1.f / 60.f, 50.f, 3, false).steer; };
	Check(FMath::IsNearlyEqual(Steered(0.5f), 0.49f, 0.011f) && FMath::IsNearlyEqual(Steered(-0.5f), -0.49f, 0.011f), TEXT("half a turn of the little wheel is half the steering, on the frame it is turned"));
	Check(Steered(1.f) == 1.f && Steered(-1.f) == -1.f && Steered(0.f) == 0.f, TEXT("the little wheel reaches both locks and the middle within a frame"));
	Check(Steered(0.03f) > 0.005f && Steered(0.01f) == 0.f, TEXT("the little wheel answers a degree and a half from its middle"));
	Turn.Wheel.Gain = 200;
	Check(FMath::IsNearlyEqual(Steered(0.51f), 1.f, 0.001f), TEXT("at 200 % half a turn is the whole lock"));
	Turn.Wheel = FGlpWheelSetup();
	Turn.Wheel.Centre = 0.05f;
	Check(Steered(0.05f) == 0.f && Steered(1.f) == 1.f && Steered(-1.f) == -1.f, TEXT("a wheel that rests off its middle goes straight there and reaches both locks"));
	Turn.Wheel = FGlpWheelSetup();
	Turn.Reset();
	Turn.RawX = 0.f;
	Turn.Held = { EKeys::Right };
	const float Keyed = Turn.Drive(0.1f, 0.f).steer;
	Check(Keyed > 0.1f && Keyed < 0.5f, TEXT("the keyboard still steers beside the little wheel, at its own pace"));
	Turn.Reset();

	// A real set (0.100): the wheel's degrees at every speed, a lever that is a lever, and the keyboard beside it.
	{
		FGlpInput Set;
		Set.Controller = EGlpController::WheelSet;
		Set.WholeLock = FMath::DegreesToRadians(32.f);
		TArray<FGlpDevice> Desk;
		Desk.SetNum(1);
		Desk[0].Id = TEXT("desk");
		Desk[0].bThere = true;
		for (const auto& Line : TArray<TPair<const TCHAR*, const TCHAR*>>{ { TEXT("rig.desk.steer"), TEXT("0 0 1 -1 0") }, { TEXT("rig.desk.clutch"), TEXT("3 -1 1 -1 0") }, { TEXT("rig.desk.up"), TEXT("1") }, { TEXT("rig.desk.down"), TEXT("2") },
			{ TEXT("rig.desk.gear1"), TEXT("11") }, { TEXT("rig.desk.gear2"), TEXT("12") }, { TEXT("rig.desk.reverse"), TEXT("18") } })
		{
			Set.Rig.ReadLine(Line.Key, Line.Value);
		}
		auto Frame = [&Set, &Desk](float Speed, int32 Gear, bool bAutomatic = false) { Set.Rig.Update(Desk); return Set.Drive(1.f / 60.f, Speed, Gear, bAutomatic); };
		Desk[0].Axes[3] = -1.f;
		Desk[0].Axes[0] = 0.2f;   // 90 degrees of 450
		const glp_inputs Slow = Frame(0.f, 1), Fast = Frame(80.f, 5);
		Check(Slow.steer == Fast.steer && Slow.whole_lock == 1 && Fast.whole_lock == 1 && FMath::IsNearlyEqual(Slow.steer, 90.f / 12.f / 32.f, 1e-4f), TEXT("a real wheel gives the same at every speed"));
		Check(Slow.gear == GLP_NO_GEAR_CHANGE && Slow.clutch == 0.f, TEXT("a lever that stands in neutral from the start asks for nothing"));
		Desk[0].Axes[3] = 0.f;
		Check(FMath::IsNearlyEqual(Frame(0.f, 1).clutch, 0.5f, 1e-4f), TEXT("half a clutch is half a clutch"));
		Desk[0].Buttons[0] = 1u << 11;
		Check(Frame(10.f, 1).gear == 2 && Frame(10.f, 1).gear == 2 && Frame(10.f, 2).gear == GLP_NO_GEAR_CHANGE, TEXT("the lever's gear is asked for until the car has it"));
		Desk[0].Buttons[0] = 0;
		Check(Frame(10.f, 2).gear == 0 && Frame(10.f, 0).gear == GLP_NO_GEAR_CHANGE, TEXT("out of gear is neutral"));
		Desk[0].Buttons[0] = 1u << 17;
		Check(Frame(10.f, 0).gear == -1 && Frame(5.f, 0).gear == -1 && Frame(0.f, -1).gear == GLP_NO_GEAR_CHANGE, TEXT("reverse waits until the car stands"));
		Desk[0].Buttons[0] = 0;
		Frame(0.f, -1);
		Set.Reset();
		Desk[0].Buttons[0] = 1u << 17;
		Check(Frame(20.f, 3, true).gear == GLP_NO_GEAR_CHANGE && Frame(0.f, 1, true).gear == -1, TEXT("in an automatic the lever's reverse is reverse, at a standstill"));
		Desk[0].Buttons[0] = 1u << 10;
		Frame(0.f, -1, true);
		Desk[0].Buttons[0] = 0;
		Set.Held = { EKeys::Right };
		Check(Frame(30.f, 1).whole_lock == 0, TEXT("a key beside the wheel steers as a key does"));
		Set.Held.Reset();
		Desk[0].bThere = false;
		Check(Frame(30.f, 1).whole_lock == 0, TEXT("a wheel that has gone steers nothing"));
	}

	// The buttons on the pad's back shift, and are nobody's gas or brake.
	auto Push = [&Turn](const FKey& Key, float Speed, int32 Gear, bool bAutomatic) { Turn.WasHeld.Reset(); Turn.Held = { Key }; return Turn.Drive(0.1f, Speed, Gear, bAutomatic); };
	bool bStill = true;
	for (const FKey& Key : { EKeys::Gamepad_DPad_Up, EKeys::Gamepad_DPad_Down, EKeys::Gamepad_DPad_Left, EKeys::Gamepad_DPad_Right })
	{
		const glp_inputs Out = Push(Key, 40.f, 3, false);
		bStill &= Out.steer == 0.f && Out.throttle == 0.f && Out.brake == 0.f;
	}
	Check(bStill, TEXT("the buttons on the pad's back neither steer nor work the pedals"));
	Check(Push(EKeys::Gamepad_DPad_Right, 40.f, 3, false).shift_up == 1 && Push(EKeys::Gamepad_DPad_Left, 40.f, 3, false).shift_down == 1, TEXT("two of them shift up and down"));
	Check(Push(EKeys::Gamepad_RightShoulder, 40.f, 3, false).shift_up == 1 && Push(EKeys::Gamepad_LeftShoulder, 40.f, 3, false).shift_down == 1, TEXT("and so do the shoulders still"));
	Check(Push(EKeys::Gamepad_DPad_Up, 0.f, 1, false).gear == 0 && Push(EKeys::Gamepad_DPad_Down, 0.f, 1, false).gear == -1, TEXT("the other two are neutral and reverse"));
	Check(Push(EKeys::Gamepad_DPad_Left, 0.f, 1, true).gear == -1 && Push(EKeys::Gamepad_DPad_Left, 20.f, 3, true).gear == GLP_NO_GEAR_CHANGE && Push(EKeys::Gamepad_DPad_Right, 0.f, -1, true).gear == 1
		&& Push(EKeys::Gamepad_DPad_Right, 20.f, 3, true).gear == GLP_NO_GEAR_CHANGE, TEXT("an automatic goes into reverse and out of it by the same two"));

	// Work given to a button: it changes places with the one that had it, and the settings keep it.
	FGlpWheelSetup Setup;
	Check(Setup.Assign(EGlpShift::Up, EKeys::Gamepad_DPad_Down) && Setup.Button(EGlpShift::Up) == EKeys::Gamepad_DPad_Down && Setup.Button(EGlpShift::Reverse) == EKeys::Gamepad_DPad_Right, TEXT("two buttons change places"));
	Check(!Setup.Assign(EGlpShift::Up, EKeys::Gamepad_FaceButton_Bottom) && Setup.Button(EGlpShift::Up) == EKeys::Gamepad_DPad_Down, TEXT("a button with fixed work keeps it"));
	Setup.Assign(EGlpShift::Neutral, EKeys::Gamepad_LeftShoulder);
	Setup.Gain = 130;
	Setup.DeadZone = 0;
	Setup.Centre = -0.0312f;
	TArray<FString> Lines;
	Setup.Lines().ParseIntoArrayLines(Lines);
	FGlpWheelSetup Read;
	bool bRead = true;
	for (const FString& Line : Lines)
	{
		FString Key, Value;
		bRead &= Line.Split(TEXT("="), &Key, &Value) && Read.ReadLine(Key, Value);
	}
	for (int32 i = 0; i < static_cast<int32>(EGlpShift::Count); i++)
	{
		bRead &= Read.Buttons[i] == Setup.Buttons[i];
	}
	Check(bRead && Read.Gain == 130 && Read.DeadZone == 0 && FMath::IsNearlyEqual(Read.Centre, -0.0312f, 1e-4f), TEXT("the little wheel's settings come back as they were kept"));
	Turn.Wheel = Setup;
	Check(Push(EKeys::Gamepad_LeftShoulder, 0.f, 1, false).gear == 0 && Push(EKeys::Gamepad_LeftShoulder, 0.f, 1, false).shift_down == 0, TEXT("a shoulder that was made neutral no longer shifts"));

	// The ways through the menus.
	Turn.WasHeld.Reset();
	Turn.Held = { EKeys::Gamepad_LeftStick_Right };
	Check(!Turn.Pressed(EGlpNav::Right), TEXT("the little wheel does not change the menu's lines"));
	Turn.Controller = EGlpController::Pad;
	Check(Turn.Pressed(EGlpNav::Right), TEXT("a stick does"));
	Turn.Held = { EKeys::Gamepad_RightStick_Down };
	Check(Turn.Pressed(EGlpNav::Down) && !Turn.Pressed(EGlpNav::Up), TEXT("the right stick goes through the menus"));
	return Checks;
}

bool FGlpInput::Down(const FKey& Key) const
{
	return Held.Contains(Key);
}

bool FGlpInput::Pressed(const FKey& Key) const
{
	return Held.Contains(Key) && !WasHeld.Contains(Key);
}

glp_inputs FGlpInput::Drive(float DeltaSeconds, float SpeedMps, int32 Gear, bool bAutomatic)
{
	// With the little wheel the d-pad's four are the buttons on the pad's back, and they shift (below): never the gas, the brake or the steering.
	const bool bWheel = Controller == EGlpController::MiniWheel;
	const bool bSet = Controller == EGlpController::WheelSet && Rig.HasWheel();   // a real wheel: its cross goes through the menus and does nothing here
	const bool bCross = !bWheel && !bSet;
	const float Turned = bSet ? Rig.SteerShare(WholeLock) : bWheel ? Wheel.Read(RawX) : 0.f;
	const bool bKeysSteer = Down(EKeys::Left) || Down(EKeys::A) || Down(EKeys::Right) || Down(EKeys::D);
	if (bSet ? !bKeysSteer : Turned != 0.f || (bWheel && bWheelSteers && !bKeysSteer))
	{
		// Where the wheel stands is where the steering stands, on this frame: no curve and no way to go. For the little one the lock still shrinks with the speed
		// (VehicleSim.MaxSteerAngleAt); a real one keeps its ratio (whole_lock below).
		Steer = Turned;
		bWheelSteers = true;
	}
	else if (!bWheel && FMath::Abs(StickX) > StickDeadzone)
	{
		// The stick is the wheel: its travel past the dead zone, bent a little for finesse near the centre, reached
		// quickly enough that a flick is a flick but without the stick's jitter (KeyboardDriver).
		const float Travel = (FMath::Abs(StickX) - StickDeadzone) / (1.f - StickDeadzone);
		Steer = MoveToward(Steer, FMath::Sign(StickX) * FMath::Pow(Travel, 1.6f), 8.f * DeltaSeconds);
	}
	else
	{
		bWheelSteers = false;
		const bool bLeft = Down(EKeys::Left) || Down(EKeys::A) || (bCross && Down(EKeys::Gamepad_DPad_Left));
		const bool bRight = Down(EKeys::Right) || Down(EKeys::D) || (bCross && Down(EKeys::Gamepad_DPad_Right));
		const float Target = (bRight ? 1.f : 0.f) - (bLeft ? 1.f : 0.f);
		// Full lock takes about 0.35 s parked and 0.7 s at speed; centring is quicker, like a self-aligning wheel.
		const float SpeedFactor = FMath::Clamp(SpeedMps / 50.f, 0.f, 1.f);
		const float Rate = Target != 0.f ? FMath::Lerp(2.2f, 1.1f, SpeedFactor) : 3.6f;   // KeyboardDriver's ramps: a fifth slower since 0.12
		Steer = MoveToward(Steer, Target, Rate * DeltaSeconds);
	}
	// A pedal is the trigger's position while it is pressed at all, the key's ramp otherwise.
	bThrottleKey = RightTrigger <= 0.02f;
	bBrakeKey = LeftTrigger <= 0.02f;
	Throttle = RightTrigger > 0.02f ? FMath::Clamp(RightTrigger, 0.f, 1.f) : Ramp(Throttle, Down(EKeys::Up) || Down(EKeys::W) || (bCross && Down(EKeys::Gamepad_DPad_Up)), DeltaSeconds, 0.18f, 0.12f);
	Brake = LeftTrigger > 0.02f ? FMath::Clamp(LeftTrigger, 0.f, 1.f) : Ramp(Brake, Down(EKeys::Down) || Down(EKeys::S) || (bCross && Down(EKeys::Gamepad_DPad_Down)), DeltaSeconds, 0.15f, 0.10f);
	Clutch = Ramp(Clutch, Down(EKeys::LeftShift) || Down(EKeys::RightShift) || Down(EKeys::Gamepad_FaceButton_Left), DeltaSeconds, 0.12f, 0.25f);

	glp_inputs Input{};
	Input.steer = Steer;
	Input.throttle = Throttle;
	Input.brake = Brake;
	Input.clutch = bSet ? FMath::Max(Clutch, Rig.Position(EGlpPedal::Clutch)) : Clutch;
	Input.whole_lock = bSet && bWheelSteers ? 1 : 0;
	Input.gear = GLP_NO_GEAR_CHANGE;
	const FKey Gears[] = { EKeys::One, EKeys::Two, EKeys::Three, EKeys::Four, EKeys::Five, EKeys::Six, EKeys::Seven };
	for (int32 i = 0; i < UE_ARRAY_COUNT(Gears); i++)
	{
		if (Pressed(Gears[i]))
		{
			Input.gear = i + 1;
		}
	}
	// A button that the little wheel's settings give other work has only that.
	auto Fixed = [this, bWheel](const FKey& Key) { return Pressed(Key) && !(bWheel && Wheel.Uses(Key)); };
	if (Pressed(EKeys::N) || Fixed(EKeys::Gamepad_LeftThumbstick))
	{
		Input.gear = 0;
	}
	if (Pressed(EKeys::R) || Fixed(EKeys::Gamepad_RightThumbstick))
	{
		Input.gear = -1;
	}
	Input.shift_up = (Pressed(EKeys::E) || Pressed(EKeys::PageUp) || Fixed(EKeys::Gamepad_RightShoulder)) ? 1 : 0;
	Input.shift_down = (Pressed(EKeys::Q) || Pressed(EKeys::PageDown) || Fixed(EKeys::Gamepad_LeftShoulder)) ? 1 : 0;
	if (bWheel)
	{
		const bool bUp = Pressed(Wheel.Button(EGlpShift::Up)) || Fixed(EKeys::Gamepad_RightShoulder);
		const bool bDown = Pressed(Wheel.Button(EGlpShift::Down)) || Fixed(EKeys::Gamepad_LeftShoulder);
		if (bAutomatic)
		{
			// An automatic changes gear by itself, and leaves reverse only when it is told a gear: up is forward, down at a standstill is reverse, as a lever goes.
			if (bUp && Gear < 0)
			{
				Input.gear = 1;
			}
			else if (bDown && Gear >= 0 && SpeedMps < 1.f)
			{
				Input.gear = -1;
			}
		}
		else
		{
			Input.shift_up |= bUp ? 1 : 0;
			Input.shift_down |= bDown ? 1 : 0;
		}
		if (Pressed(Wheel.Button(EGlpShift::Neutral)))
		{
			Input.gear = 0;
		}
		if (Pressed(Wheel.Button(EGlpShift::Reverse)))
		{
			Input.gear = -1;
		}
	}
	if (bSet)
	{
		const bool bUp = Rig.Pressed(EGlpWork::ShiftUp), bDown = Rig.Pressed(EGlpWork::ShiftDown);
		if (const int32 Lever = Rig.HasLever() ? Rig.LeverGear() : Unknown; Lever != LeverAt)
		{
			// Where the lever goes the gear goes. A lever that has stood in neutral since the drive began asks for nothing: many a set has one that is not used.
			LeverWants = Lever == Unknown || (LeverAt == Unknown && Lever == 0) ? Unknown : Lever;
			LeverAt = Lever;
		}
		if (Input.gear != GLP_NO_GEAR_CHANGE || bUp || bDown)
		{
			LeverWants = Unknown;   // a paddle or a key pulled after the lever counts
		}
		if (bAutomatic)
		{
			// The lever's gate and the paddles say only forward or reverse, as the little wheel's buttons do.
			const bool bForward = bUp || (LeverWants != Unknown && LeverWants > 0), bReverse = bDown || LeverWants == -1;
			Input.gear = bForward && Gear < 0 ? 1 : bReverse && Gear >= 0 && SpeedMps < 1.f ? -1 : Input.gear;
			LeverWants = LeverWants != -1 || Gear < 0 ? Unknown : LeverWants;
		}
		else if (LeverWants != Unknown)
		{
			// Asked for until the car has it: reverse is refused while it rolls.
			LeverWants = LeverWants == Gear ? Unknown : LeverWants;
			Input.gear = LeverWants != Unknown ? LeverWants : Input.gear;
		}
	}
	Input.ignition = (Pressed(EKeys::Enter) || Pressed(EKeys::Gamepad_FaceButton_Bottom) || Pressed(EKeys::Gamepad_Special_Right)) ? 1 : 0;
	return Input;
}

void FGlpInput::Reset()
{
	Steer = Throttle = Brake = Clutch = 0.f;
	bWheelSteers = false;
	LeverAt = LeverWants = Unknown;
}
