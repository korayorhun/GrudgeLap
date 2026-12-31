using System.Runtime.InteropServices;

namespace GrudgeLap.Physics.Native;

// Mirror include/grudgelap_physics.h field for field. Sequential layout pads like C: the int64 score follows
// four bytes of padding at offset 88, and glp_state is 456 bytes (a multiple of the int64 alignment). Change both together and bump
// NativeApi.AbiVersion.

/// <summary>glp_inputs: the driver's controls as the C side sends them.</summary>
[StructLayout(LayoutKind.Sequential)]
public struct NativeInputs
{
    public float Steer;
    public float Throttle;
    public float Brake;
    public float Clutch;
    public int Gear;
    public int Ignition;
    public int ShiftUp;
    public int ShiftDown;
    public int WholeLock;
}

/// <summary>glp_axis: how one axis of a controller is read (ABI 14).</summary>
[StructLayout(LayoutKind.Sequential)]
public struct NativeAxis
{
    public float Rest;
    public float Full;
    public float Opposite;
    public float DeadZone;
    public float Exponent;
    public float Gain;
}

/// <summary>glp_state: what a renderer and its sound need from one step.</summary>
[StructLayout(LayoutKind.Sequential)]
public unsafe struct NativeState
{
    public fixed float Position[3];
    public fixed float Orientation[4];
    public fixed float Velocity[3];
    public float Speed;
    public float SteerAngle;
    public float Rpm;
    public int Gear;
    public int Phase;
    public int Lap;
    public int OnRoad;
    public int Airborne;
    public float TimeRemaining;
    public float LapTime;
    public float BestLapTime;
    public long Score;
    public fixed float WheelSpin[4];
    public fixed float WheelCompression[4];
    public fixed int WheelContact[4];
    public float HubHeight;
    public float SuspensionRest;
    // ABI 2
    public int Car;
    public int ForwardGears;
    public int Transmission;
    public int EngineRunning;
    public float EngineTorque;
    public float LateralAcceleration;
    public float LongitudinalAcceleration;
    public fixed int WheelSurface[4];
    public fixed float WheelSlipAngle[4];
    public fixed float WheelSlipRatio[4];
    public int Route;
    public int OffRoad;
    public float OffRoadTimer;
    public int WrongWay;
    public int CrashCount;
    public int LastCrash;
    public uint Events;
    public int LastSoftHit;
    public int GrudgeMatch;
    public int GhostVisible;
    public fixed float GhostPosition[3];
    public fixed float GhostOrientation[4];
    public float GhostSteer;
    public float ReplayTime;
    public float ReplaySeconds;
    public fixed float ReplayPosition[3];
    public fixed float ReplayOrientation[4];
    public float ReplaySteer;
    public float Elapsed;
    public int TrainRunning;
    // ABI 5
    public float CreditBestLap;
    public int CreditBestRoute;
    // ABI 6
    public float Damage;
    public int KnockKind;
    public fixed float KnockPoint[3];
    public fixed float KnockNormal[3];
    public float KnockSpeed;
    public int KnockIndex;
    public int CowMooed;
    // ABI 7
    public int Weather;
    public float Wetness;
    // ABI 12
    public fixed float WheelWater[4];
    public fixed float WheelAfloat[4];
    public fixed float Wind[3];
}

/// <summary>glp_car_spec: the catalogue's static facts about a car.</summary>
[StructLayout(LayoutKind.Sequential)]
public struct NativeCarSpec
{
    public int Style;
    public int ForwardGears;
    public float SpeedoMaxMph;
    public float RedlineRpm;
    public float WheelRadius;
    public float HalfTrack;
    public float FrontAxle;
    public float RearAxle;
    public float HubHeight;
    public float SuspensionRest;
    public float CgHeight;
    public float WholeLock;
}

/// <summary>glp_body: a traffic car, a car of the train or a cow.</summary>
[StructLayout(LayoutKind.Sequential)]
public unsafe struct NativeBody
{
    public fixed float Position[3];
    public fixed float Orientation[4];
    public float Speed;
    public int Colour;
}

/// <summary>glp_traffic_body: what a drone is and its size (ABI 11).</summary>
[StructLayout(LayoutKind.Sequential)]
public struct NativeTrafficBody
{
    public int Kind;
    public float HalfLength;
    public float HalfWidth;
    public float Height;
    public float WheelRadius;
}

/// <summary>glp_roadside_thing: something beside the road that the car may break (ABI 13).</summary>
[StructLayout(LayoutKind.Sequential)]
public unsafe struct NativeRoadsideThing
{
    public int Kind;
    public fixed float Start[3];
    public fixed float End[3];
    public int Broken;
}

/// <summary>glp_roadside_hit: one of them giving way (ABI 13).</summary>
[StructLayout(LayoutKind.Sequential)]
public unsafe struct NativeRoadsideHit
{
    public int Index;
    public fixed float Point[3];
    public fixed float Velocity[3];
}

/// <summary>glp_prop: a roadside object of the track.</summary>
[StructLayout(LayoutKind.Sequential)]
public unsafe struct NativeProp
{
    public int Kind;
    public fixed float Position[3];
    public float YawDegrees;
    public fixed float Size[3];
    public int Knocked;
}
