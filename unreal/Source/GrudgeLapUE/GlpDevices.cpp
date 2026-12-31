#include "GlpDevices.h"

#include "Async/Async.h"
#include "HAL/PlatformTime.h"
#include "Logging/LogMacros.h"
#include "Misc/ScopeExit.h"

#include "Windows/AllowWindowsPlatformTypes.h"
#define DIRECTINPUT_VERSION 0x0800
#include <dbt.h>
#include <dinput.h>
#include "Windows/HideWindowsPlatformTypes.h"

DEFINE_LOG_CATEGORY_STATIC(LogGlpDevices, Log, All);

namespace
{
	constexpr LONG AxisReach = 32767;
	const DWORD AxisPlaces[FGlpDevice::MostAxes] = { DIJOFS_X, DIJOFS_Y, DIJOFS_Z, DIJOFS_RX, DIJOFS_RY, DIJOFS_RZ, DIJOFS_SLIDER(0), DIJOFS_SLIDER(1) };

	/** A device that is open. The interface is let go with the last hand on it, on whichever thread that is: DirectInput does not mind. */
	struct FOpened
	{
		IDirectInputDevice8W* Device = nullptr;
		GUID Instance{};
		FGlpDevice Seen;
		double TryAgainAt = 0.0;

		~FOpened()
		{
			if (Device)
			{
				Device->Unacquire();
				Device->Release();
			}
		}
	};

	struct FLooked
	{
		IDirectInput8W* Input = nullptr;
		TArray<GUID> There;                       // everything plugged in, open already or not
		TArray<TSharedPtr<FOpened>> New;
		int32 Pads = 0;                           // left to XInput
	};

	/** An XInput pad shows up here a second time. Microsoft's own mark of one is this in its path (the "XInput and DirectInput" page of the Windows SDK's documentation). */
	bool IsXInputPad(IDirectInputDevice8W* Device)
	{
		DIPROPGUIDANDPATH Path{};
		Path.diph.dwSize = sizeof(Path);
		Path.diph.dwHeaderSize = sizeof(Path.diph);
		Path.diph.dwHow = DIPH_DEVICE;
		return SUCCEEDED(Device->GetProperty(DIPROP_GUIDANDPATH, &Path.diph)) && FCString::Stristr(Path.wszPath, TEXT("IG_")) != nullptr;
	}

	void SetWord(IDirectInputDevice8W* Device, REFGUID Property, DWORD Value)
	{
		DIPROPDWORD Word{};
		Word.diph.dwSize = sizeof(Word);
		Word.diph.dwHeaderSize = sizeof(Word.diph);
		Word.diph.dwHow = DIPH_DEVICE;
		Word.dwData = Value;
		Device->SetProperty(Property, &Word.diph);
	}

	TSharedPtr<FOpened> OpenDevice(IDirectInput8W* Input, const DIDEVICEINSTANCEW& Info, HWND Window, bool& bPad)
	{
		TSharedPtr<FOpened> Opened = MakeShared<FOpened>();
		if (FAILED(Input->CreateDevice(Info.guidInstance, &Opened->Device, nullptr)) || !Opened->Device)
		{
			return nullptr;
		}
		IDirectInputDevice8W* Device = Opened->Device;
		bPad = IsXInputPad(Device);
		if (bPad || FAILED(Device->SetDataFormat(&c_dfDIJoystick2)))
		{
			return nullptr;
		}
		// Read beside every other program, and by this one whichever of its windows is in front: whether the game listens is the game's business.
		Device->SetCooperativeLevel(Window, DISCL_BACKGROUND | DISCL_NONEXCLUSIVE);
		DIPROPRANGE Range{};
		Range.diph.dwSize = sizeof(Range);
		Range.diph.dwHeaderSize = sizeof(Range.diph);
		Range.diph.dwHow = DIPH_DEVICE;
		Range.lMin = -AxisReach;
		Range.lMax = AxisReach;
		Device->SetProperty(DIPROP_RANGE, &Range.diph);
		// The dead zone and the ends are the game's to choose (ControlAxis), not Windows'.
		SetWord(Device, DIPROP_DEADZONE, 0);
		SetWord(Device, DIPROP_SATURATION, 10000);
		SetWord(Device, DIPROP_AXISMODE, DIPROPAXISMODE_ABS);

		FGlpDevice& Seen = Opened->Seen;
		Opened->Instance = Info.guidInstance;
		Seen.Id = FString::Printf(TEXT("%08x"), Info.guidProduct.Data1);
		Seen.Name = FString(Info.tszProductName).TrimStartAndEnd();
		for (int32 i = 0; i < FGlpDevice::MostAxes; i++)
		{
			DIDEVICEOBJECTINSTANCEW Object{};
			Object.dwSize = sizeof(Object);
			Seen.bHasAxis[i] = Device->GetObjectInfo(&Object, AxisPlaces[i], DIPH_BYOFFSET) == DI_OK;
			Seen.AxisCount += Seen.bHasAxis[i] ? 1 : 0;
		}
		DIDEVCAPS Can{};
		Can.dwSize = sizeof(Can);
		Seen.ButtonCount = SUCCEEDED(Device->GetCapabilities(&Can)) ? FMath::Min<int32>(Can.dwButtons, FGlpDevice::MostButtons) : 0;
		Device->Acquire();
		return Opened;
	}

	/** Everything that is plugged in; what is not open yet is opened. On a thread of its own: Windows can take a second over it. */
	FLooked LookForDevices(IDirectInput8W* Input, HMODULE Library, HWND Window, TArray<GUID> Known)
	{
		FLooked Looked;
		Looked.Input = Input;
		if (!Looked.Input)
		{
			using FCreate = HRESULT(WINAPI*)(HINSTANCE, DWORD, REFIID, LPVOID*, LPUNKNOWN);
			const FCreate Create = Library ? reinterpret_cast<FCreate>(reinterpret_cast<void*>(::GetProcAddress(Library, "DirectInput8Create"))) : nullptr;
			if (!Create || FAILED(Create(::GetModuleHandleW(nullptr), DIRECTINPUT_VERSION, IID_IDirectInput8W, reinterpret_cast<void**>(&Looked.Input), nullptr)))
			{
				Looked.Input = nullptr;
				return Looked;
			}
		}
		TArray<DIDEVICEINSTANCEW> Found;
		Looked.Input->EnumDevices(DI8DEVCLASS_GAMECTRL, [](LPCDIDEVICEINSTANCEW Info, LPVOID Into) -> BOOL
		{
			static_cast<TArray<DIDEVICEINSTANCEW>*>(Into)->Add(*Info);
			return DIENUM_CONTINUE;
		}, &Found, DIEDFL_ATTACHEDONLY);
		for (const DIDEVICEINSTANCEW& Info : Found)
		{
			Looked.There.Add(Info.guidInstance);
			if (Known.ContainsByPredicate([&Info](const GUID& Had) { return IsEqualGUID(Had, Info.guidInstance); }))
			{
				continue;
			}
			bool bPad = false;
			if (TSharedPtr<FOpened> Opened = OpenDevice(Looked.Input, Info, Window, bPad))
			{
				Looked.New.Add(MoveTemp(Opened));
			}
			Looked.Pads += bPad ? 1 : 0;
		}
		return Looked;
	}

	LRESULT CALLBACK ListenerProc(HWND Window, UINT Message, WPARAM W, LPARAM L)
	{
		if (Message == WM_DEVICECHANGE && (W == DBT_DEVNODES_CHANGED || W == DBT_DEVICEARRIVAL || W == DBT_DEVICEREMOVECOMPLETE))
		{
			if (bool* bChanged = reinterpret_cast<bool*>(::GetWindowLongPtrW(Window, GWLP_USERDATA)))
			{
				*bChanged = true;
			}
			return 1;
		}
		return ::DefWindowProcW(Window, Message, W, L);
	}
}

struct FGlpDevices::FState
{
	HMODULE Library = nullptr;
	HWND Window = nullptr;                  // never shown: DirectInput wants a window of this process, and Windows tells top-level windows what is plugged in
	IDirectInput8W* Input = nullptr;
	TArray<TSharedPtr<FOpened>> Opened;     // entry i is Devices[i]
	TFuture<FLooked> Look;
	bool bLooking = false;
	bool bFirst = true;
	bool bChanged = false;
	double LookAt = 0.0;                    // when the next look is due, 0 none
};

int32 FGlpDevice::FirstButton() const
{
	for (int32 i = 0; i < MostButtons / 32; i++)
	{
		if (Buttons[i] != 0)
		{
			return i * 32 + static_cast<int32>(FMath::CountTrailingZeros(Buttons[i]));
		}
	}
	return INDEX_NONE;
}

FGlpDevices::FGlpDevices() = default;

FGlpDevices::~FGlpDevices()
{
	Close();
}

void FGlpDevices::Open()
{
	if (State)
	{
		return;
	}
	State = new FState();
	State->Library = ::LoadLibraryW(L"dinput8.dll");
	static const wchar_t* ClassName = L"GlpDeviceListener";
	static const bool bRegistered = []()
	{
		WNDCLASSEXW Class{};
		Class.cbSize = sizeof(Class);
		Class.lpfnWndProc = ListenerProc;
		Class.hInstance = ::GetModuleHandleW(nullptr);
		Class.lpszClassName = ClassName;
		return ::RegisterClassExW(&Class) != 0;
	}();
	State->Window = bRegistered ? ::CreateWindowExW(0, ClassName, L"", WS_POPUP, 0, 0, 0, 0, nullptr, nullptr, ::GetModuleHandleW(nullptr), nullptr) : nullptr;
	if (State->Window)
	{
		::SetWindowLongPtrW(State->Window, GWLP_USERDATA, reinterpret_cast<LONG_PTR>(&State->bChanged));
	}
	State->LookAt = FPlatformTime::Seconds();
}

void FGlpDevices::Close()
{
	if (!State)
	{
		return;
	}
	if (State->bLooking)
	{
		FLooked Late = State->Look.Get();
		State->Input = Late.Input;
	}
	State->Opened.Reset();
	if (State->Window)
	{
		::DestroyWindow(State->Window);
	}
	if (State->Input)
	{
		State->Input->Release();
	}
	// Intentionally not unloaded: the library, or a wheel's own driver inside it, can have a thread of its own that is still running.
	delete State;
	State = nullptr;
	Devices.Reset();
}

bool FGlpDevices::IsLooking() const
{
	return State && State->bFirst;
}

const FGlpDevice* FGlpDevices::Find(const FString& Id) const
{
	return Devices.FindByPredicate([&Id](const FGlpDevice& Device) { return Device.Id == Id; });
}

void FGlpDevices::Poll()
{
	if (!State)
	{
		return;
	}
	const double Now = FPlatformTime::Seconds();
	if (State->Window)
	{
		MSG Message;
		while (::PeekMessageW(&Message, State->Window, 0, 0, PM_REMOVE))
		{
			::DispatchMessageW(&Message);
		}
	}
	if (State->bChanged)
	{
		// One plug sets off a handful of these, and a wheel that changes its mode leaves and comes back: the look waits until it is quiet.
		State->bChanged = false;
		State->LookAt = Now + 0.6;
	}
	if (State->bLooking && State->Look.IsReady())
	{
		FLooked Looked = State->Look.Get();
		State->bLooking = false;
		State->bFirst = false;
		State->Input = Looked.Input;
		for (const TSharedPtr<FOpened>& New : Looked.New)
		{
			// A device that was pulled out and plugged in again, perhaps into another socket: what was opened at the old one may never answer again. It keeps its place and its number.
			if (const int32 Had = State->Opened.IndexOfByPredicate([&New](const TSharedPtr<FOpened>& One) { return IsEqualGUID(One->Instance, New->Instance); }); Had != INDEX_NONE)
			{
				if (!Devices[Had].bThere)
				{
					New->Seen.Id = Devices[Had].Id;
					State->Opened[Had] = New;
					Devices[Had] = New->Seen;
					UE_LOG(LogGlpDevices, Log, TEXT("%s (%s) is back"), *New->Seen.Name, *New->Seen.Id);
				}
				continue;
			}
			// Two of a kind are told apart by their number.
			const FString Kind = New->Seen.Id;
			for (int32 Twin = 2; Find(New->Seen.Id); Twin++)
			{
				New->Seen.Id = FString::Printf(TEXT("%s-%d"), *Kind, Twin);
			}
			UE_LOG(LogGlpDevices, Log, TEXT("%s (%s): %d axes, %d buttons"), *New->Seen.Name, *New->Seen.Id, New->Seen.AxisCount, New->Seen.ButtonCount);
			State->Opened.Add(New);
			Devices.Add(New->Seen);
		}
		UE_LOG(LogGlpDevices, Log, TEXT("%d controllers beside the pads (%d pads are XInput's)"), Looked.There.Num() - Looked.Pads, Looked.Pads);
	}
	if (!State->bLooking && State->LookAt > 0.0 && Now >= State->LookAt)
	{
		State->LookAt = 0.0;
		State->bLooking = true;
		TArray<GUID> Known;
		for (int32 d = 0; d < State->Opened.Num(); d++)
		{
			if (Devices[d].bThere)
			{
				Known.Add(State->Opened[d]->Instance);
			}
		}
		State->Look = Async(EAsyncExecution::Thread, [Input = State->Input, Library = State->Library, Window = State->Window, Known = MoveTemp(Known)]() mutable
		{
			return LookForDevices(Input, Library, Window, MoveTemp(Known));
		});
	}

	for (int32 d = 0; d < State->Opened.Num(); d++)
	{
		FOpened& Opened = *State->Opened[d];
		FGlpDevice& Seen = Devices[d];
		if (!Seen.bThere && Now < Opened.TryAgainAt)
		{
			continue;
		}
		DIJOYSTATE2 Read{};
		Opened.Device->Poll();   // some devices have to be asked; the others answer that there was no need
		HRESULT Result = Opened.Device->GetDeviceState(sizeof(Read), &Read);
		if (FAILED(Result) && SUCCEEDED(Opened.Device->Acquire()))
		{
			Opened.Device->Poll();
			Result = Opened.Device->GetDeviceState(sizeof(Read), &Read);
		}
		if (FAILED(Result))
		{
			if (Seen.bThere)
			{
				UE_LOG(LogGlpDevices, Log, TEXT("%s has gone (0x%08x)"), *Seen.Name, static_cast<uint32>(Result));
			}
			Seen.bThere = false;
			Opened.TryAgainAt = Now + 0.5;
			continue;
		}
		Seen.bThere = true;
		const LONG Raw[FGlpDevice::MostAxes] = { Read.lX, Read.lY, Read.lZ, Read.lRx, Read.lRy, Read.lRz, Read.rglSlider[0], Read.rglSlider[1] };
		for (int32 i = 0; i < FGlpDevice::MostAxes; i++)
		{
			Seen.Axes[i] = Seen.bHasAxis[i] ? FMath::Clamp(static_cast<float>(Raw[i]) / AxisReach, -1.f, 1.f) : 0.f;
		}
		FMemory::Memzero(Seen.Buttons);
		for (int32 i = 0; i < FGlpDevice::MostButtons; i++)
		{
			Seen.Buttons[i / 32] |= (Read.rgbButtons[i] & 0x80) ? 1u << (i % 32) : 0u;
		}
		Seen.Hat = LOWORD(Read.rgdwPOV[0]) == 0xFFFF ? -1 : static_cast<int32>(Read.rgdwPOV[0] / 100);
	}
}

int32 FGlpDevices::SelfTest(TArray<FString>& Failures)
{
	int32 Checks = 0;
	auto Expect = [&Checks, &Failures](bool bHolds, const TCHAR* What)
	{
		Checks++;
		if (!bHolds)
		{
			Failures.Add(FString::Printf(TEXT("devices: %s"), What));
		}
	};
	FGlpDevice Device;
	Expect(Device.FirstButton() == INDEX_NONE && !Device.Button(-1) && !Device.Button(FGlpDevice::MostButtons), TEXT("no button is down on a device nobody touches"));
	Device.Buttons[3] = 1u << 31;
	Expect(Device.FirstButton() == 127 && Device.Button(127) && !Device.Button(126), TEXT("the last button is the last"));
	Device.Buttons[1] = 5;
	Expect(Device.FirstButton() == 32 && Device.Button(34), TEXT("the lowest of several buttons is the first"));
	FGlpDevices None;
	None.Poll();
	Expect(!None.IsOpen() && None.All().IsEmpty() && !None.IsLooking(), TEXT("nothing is looked for until it is asked for"));
	return Checks;
}
