using System.Runtime.InteropServices;
using System.Text;
using System.Text.RegularExpressions;
using GrudgeLap.Audio;
using GrudgeLap.Physics.Native;
using GrudgeLap.Physics.Race;
using GrudgeLap.Physics.Track;
using GrudgeLap.Physics.Vehicle;
using Xunit;
using Xunit.Abstractions;

namespace GrudgeLap.Physics.Tests;

/// <summary>The C interface of physics.native: its managed side, and the published NativeAOT library when built.</summary>
public sealed unsafe class NativeApiTests
{
    private const float Dt = 1f / 60f;
    private readonly ITestOutputHelper _out;

    public NativeApiTests(ITestOutputHelper output) => _out = output;

    [Fact]
    public void ScriptedDriverStartsTheEngineAndDrivesOff()
    {
        var native = NativeApi.Create(0, 0);
        NativeApi.ChooseTransmission(native, (int)TransmissionMode.Automatic);
        var start = NativeApi.State(native);
        var events = 0u;
        for (var i = 0; i < 60 * 12; i++)
        {
            NativeApi.Step(native, NativeApi.ScriptedInputs(native), Dt);
            events |= NativeApi.State(native).Events;
        }
        var state = NativeApi.State(native);
        var dx = state.Position[0] - start.Position[0];
        var dz = state.Position[2] - start.Position[2];
        var travelled = MathF.Sqrt(dx * dx + dz * dz);
        _out.WriteLine($"after 12 s: phase {(SessionPhase)state.Phase}, {state.Speed * 3.6f:F0} km/h, gear {state.Gear}, {state.Rpm:F0} rpm, {travelled:F0} m");
        Assert.Equal((int)SessionPhase.Driving, state.Phase);
        Assert.True(travelled > 100f, $"travelled only {travelled} m");
        Assert.True(state.Gear >= 2);
        Assert.Equal(1, state.OnRoad);
        Assert.Equal(1, state.EngineRunning);
        Assert.Equal((int)TransmissionMode.Automatic, state.Transmission);
        Assert.Equal(VehicleSpec.Catalogue[0].ForwardGearCount, state.ForwardGears);
        Assert.Equal(VehicleSpec.Catalogue[0].HubHeight, state.HubHeight);
        Assert.Equal((int)SurfaceType.Road, state.WheelSurface[0]);
        Assert.NotEqual(0u, events & (1u << (int)RaceEvent.EngineStarted));
        Assert.True(state.Elapsed > 11f);
    }

    /// <summary>0.90: before the engine is started no wheel has probed the road, and the wheels were drawn hanging into it, as deep as the springs sag.</summary>
    [Fact]
    public void ACarThatWaitsForItsKeyStandsOnItsSprings()
    {
        for (var car = 0; car < VehicleSpec.Catalogue.Length; car++)
        {
            var native = NativeApi.Create(car, 0);
            NativeApi.ChooseTransmission(native, (int)TransmissionMode.Automatic);
            var state = NativeApi.State(native);
            var spec = VehicleSpec.Catalogue[car];
            Assert.Equal((int)SessionPhase.StartEngine, state.Phase);
            var road = native.Session.Track.StartFrame.Origin.Y;
            for (var wheel = 0; wheel < 4; wheel++)
            {
                var foot = state.Position[1] + state.HubHeight - (state.SuspensionRest - state.WheelCompression[wheel]) - spec.WheelRadius;
                Assert.Equal(0, state.WheelContact[wheel]);
                Assert.True(MathF.Abs(foot - road) < 0.02f, $"{spec.Name}: wheel {wheel} stands {(foot - road) * 1000f:F0} mm over the road");
            }
        }
    }

    /// <summary>ABI 9: a key's pedal is eased as the Godot host's KeyboardDriver eased it; a trigger's position is left alone.</summary>
    [Fact]
    public void KeyPedalsAreFeatheredAndTriggersAreNot()
    {
        // The V8 on the stop in first gear, the throttle key held: its rear wheels spin, and the key's throttle comes off.
        var native = NativeApi.Create(1, 0);
        NativeApi.ChooseTransmission(native, (int)TransmissionMode.Automatic);
        var least = 1f;
        var spun = false;
        for (var i = 0; i < 60 * 6; i++)
        {
            var keys = new NativeInputs { Throttle = 1f, Gear = DriverInputs.NoGearChange, Ignition = i == 0 ? 1 : 0 };
            var eased = NativeApi.FeatherInputs(native, keys, throttleFromKey: true, brakeFromKey: true);
            var trigger = NativeApi.FeatherInputs(native, keys, throttleFromKey: false, brakeFromKey: false);
            Assert.Equal(1f, trigger.Throttle);
            Assert.Equal(ScriptedDriver.FeatherThrottle(native.Session.Car, 1f), eased.Throttle);
            Assert.InRange(eased.Throttle, 0.2f, 1f);
            least = MathF.Min(least, eased.Throttle);
            NativeApi.Step(native, eased, Dt);
            var state = NativeApi.State(native);
            spun |= state.WheelSlipRatio[2] > 0.15f || state.WheelSlipRatio[3] > 0.15f;
        }
        _out.WriteLine($"least throttle held on the key: {least:F2}; wheels spun: {spun}");
        // Eased in a closed loop, the wheels never get far past their peak, so the throttle only has to come off a little.
        Assert.True(spun && least < 1f, "the key's throttle was never eased on a full-throttle launch");
        Assert.Equal((int)SessionPhase.Driving, NativeApi.State(native).Phase);
    }

    /// <summary>ABI 9: the ground under a point is the track's terrain, and the car at the start stands on it.</summary>
    [Fact]
    public void GroundHeightIsTheTerrains()
    {
        var native = NativeApi.Create(0, 0);
        var track = native.Session.Track;
        foreach (var (x, z) in new[] { (0f, 0f), (250f, -300f), (-420f, 615f), (1500f, 1500f) })
        {
            Assert.Equal(track.Terrain.Height(x, z), NativeApi.GroundHeight(native, x, z));
        }
        var state = NativeApi.State(native);
        var ground = NativeApi.GroundHeight(native, state.Position[0], state.Position[2]);
        _out.WriteLine($"the car's centre of gravity {state.Position[1] - ground:F2} m over the ground at the start");
        Assert.InRange(state.Position[1] - ground, 0.2f, 1.2f);
    }

    [Fact]
    public void TrafficAndTrainAndPropsAreReported()
    {
        var quiet = NativeApi.Create(0, 0);
        Assert.Equal(0, NativeApi.Traffic(quiet, []));
        var busy = NativeApi.Create(1, NativeApi.TrafficFlag);
        var count = NativeApi.Traffic(busy, []);
        Assert.Equal(new RaceOptions().TrafficSameDirection + new RaceOptions().TrafficOncoming, count);
        var cars = new NativeBody[count];
        Assert.Equal(count, NativeApi.Traffic(busy, cars));
        Assert.Contains(cars, c => c.Position[0] != 0f || c.Position[2] != 0f);

        // ABI 11: without the flag every drone is a car, with it one is a truck and one a bus, each with its size.
        var bodies = new NativeTrafficBody[count];
        Assert.Equal(count, NativeApi.TrafficBodies(busy, bodies));
        Assert.All(bodies, b => Assert.Equal((int)TrafficKind.Car, b.Kind));
        Assert.Equal(0, NativeApi.TrafficBodies(NativeApi.Create(0, NativeApi.HeavyTrafficFlag), []));
        var mixed = NativeApi.Create(1, NativeApi.TrafficFlag | NativeApi.HeavyTrafficFlag);
        Assert.Equal(count, NativeApi.TrafficBodies(mixed, bodies));
        Assert.Single(bodies, b => b.Kind == (int)TrafficKind.Truck);
        var bus = Assert.Single(bodies, b => b.Kind == (int)TrafficKind.Bus);
        Assert.Equal(TrafficBody.Bus.HalfLength, bus.HalfLength);
        Assert.Equal(TrafficBody.Bus.HalfWidth, bus.HalfWidth);
        Assert.Equal(TrafficBody.Bus.Height, bus.Height);
        Assert.Equal(TrafficBody.Bus.WheelRadius, bus.WheelRadius);

        var train = new NativeBody[8];
        var wagons = NativeApi.Train(busy, train);
        Assert.True(wagons > 0);
        Assert.Equal(0, train[0].Colour);
        Assert.Equal(1, train[wagons - 1].Colour);

        var track = OriginalInspiredTrack.Build();
        var props = new NativeProp[NativeApi.Props(busy, [])];
        Assert.Equal(track.Props.Count, NativeApi.Props(busy, props));
        Assert.Equal((int)track.Props[0].Kind, props[0].Kind);
        Assert.Equal(track.Props[0].Position.X, props[0].Position[0]);
        Assert.All(props, p => Assert.Equal(0, p.Knocked));
    }

    /// <summary>The header is written by hand: its number and the order of its names are the managed side's.</summary>
    [Fact]
    public void TheHeaderNamesWhatTheManagedSideMeans()
    {
        var header = File.ReadAllText(Path.Combine(TrackTests.FindRepoRoot(), "physics.native/include/grudgelap_physics.h"));
        Assert.Matches($@"#define GLP_ABI_VERSION {NativeApi.AbiVersion}\b", header);
        header = Regex.Replace(header, @"/\*.*?\*/", "", RegexOptions.Singleline);
        var names = Regex.Matches(header, @"enum\s*\{([^}]*)\}").SelectMany(e => e.Groups[1].Value.Split(',').Select(n => n.Trim())).ToList();
        void Same<T>(string prefix) where T : struct, Enum =>
            Assert.Equal(Enum.GetNames<T>().Select(n => prefix + n.ToUpperInvariant()), names.Where(n => n.StartsWith(prefix, StringComparison.Ordinal)).Select(n => prefix + n[prefix.Length..].Replace("_", "")));
        Same<RoadsideKind>("GLP_ROADSIDE_");
        Same<KnockKind>("GLP_KNOCK_");
        Same<CrashReason>("GLP_CRASH_");
        Same<RaceEvent>("GLP_EVENT_");
        Same<PropKind>("GLP_PROP_");
    }

    /// <summary>
    /// ABI 13: the host says what stands beside the road, sets the car down before it (its staged tests) and is told what gave way; the
    /// published library, where built, does the very same.
    /// </summary>
    [Fact]
    public void RoadsideThingsGoInAndWhatGaveWayComesOut()
    {
        Assert.Equal(32, sizeof(NativeRoadsideThing));
        Assert.Equal((4, 16, 28), ((int)Marshal.OffsetOf<NativeRoadsideThing>(nameof(NativeRoadsideThing.Start)), (int)Marshal.OffsetOf<NativeRoadsideThing>(nameof(NativeRoadsideThing.End)),
            (int)Marshal.OffsetOf<NativeRoadsideThing>(nameof(NativeRoadsideThing.Broken))));
        Assert.Equal(28, sizeof(NativeRoadsideHit));
        Assert.Equal((4, 16), ((int)Marshal.OffsetOf<NativeRoadsideHit>(nameof(NativeRoadsideHit.Point)), (int)Marshal.OffsetOf<NativeRoadsideHit>(nameof(NativeRoadsideHit.Velocity))));

        var native = NativeApi.Create(0, 0);
        NativeApi.ChooseTransmission(native, (int)TransmissionMode.Automatic);
        Assert.Equal(0, NativeApi.Roadside(native, []));
        // On the grass inside the lap: a rail fence's bay across the car's way, a marker post behind it and a tree at the end.
        const float x = 40f, z = 300f;
        NativeRoadsideThing Thing(RoadsideKind kind, float half, float at)
        {
            var thing = new NativeRoadsideThing { Kind = (int)kind, Broken = 1 };
            (thing.Start[0], thing.Start[1], thing.Start[2]) = (x - half, NativeApi.GroundHeight(native, x - half, at), at);
            (thing.End[0], thing.End[1], thing.End[2]) = (x + half, NativeApi.GroundHeight(native, x + half, at), at);
            return thing;
        }
        var things = new[] { Thing(RoadsideKind.RailFence, 1.5f, z), Thing(RoadsideKind.Marker, 0f, z + 6f), Thing(RoadsideKind.Tree, 0f, z + 14f) };
        NativeApi.SetRoadside(native, things);
        Assert.Throws<ArgumentException>(() => NativeApi.SetRoadside(native, [new NativeRoadsideThing { Kind = 7 }]));
        var start = new NativeInputs { Gear = DriverInputs.NoGearChange, Ignition = 1 };
        var roll = new NativeInputs { Gear = DriverInputs.NoGearChange };
        NativeApi.Step(native, start, Dt);
        NativeApi.Place(native, x, z - 12f, 0f, 22f);

        var hits = new List<NativeRoadsideHit>();
        var buffer = new NativeRoadsideHit[4];
        var steps = 0;
        for (; steps < 120 && NativeApi.State(native).Phase == (int)SessionPhase.Driving; steps++)
        {
            NativeApi.Step(native, roll, Dt);
            var count = NativeApi.RoadsideHits(native, buffer);
            Assert.Equal(count > 0, (NativeApi.State(native).Events & (1u << 15)) != 0u);
            Assert.Equal(count, NativeApi.RoadsideHits(native, []));
            hits.AddRange(buffer.Take(count));
        }
        var state = NativeApi.State(native);
        Assert.Equal((int)CrashReason.HitTree, state.LastCrash);
        Assert.Equal([0, 1], hits.Select(h => h.Index));
        foreach (var hit in hits)
        {
            Assert.InRange(hit.Point[2] - (hit.Index == 0 ? z : z + 6f), -0.2f, 0.2f);
            Assert.InRange(hit.Velocity[2], 18f, 22f);
            _out.WriteLine($"thing {hit.Index} gave way at {hit.Velocity[2]:F1} m/s");
        }
        var standing = new NativeRoadsideThing[3];
        Assert.Equal(3, NativeApi.Roadside(native, standing));
        Assert.Equal([1, 1, 0], standing.Select(t => t.Broken));
        // All but the last number, which says what is broken, is what went in.
        for (var i = 0; i < 3; i++) Assert.True(MemoryMarshal.AsBytes(things.AsSpan(i, 1))[..28].SequenceEqual(MemoryMarshal.AsBytes(standing.AsSpan(i, 1))[..28]), $"thing {i} came back changed");

        if (FindPublishedLibrary() is not { } path)
        {
            _out.WriteLine("the published library is not there: artifacts/physics-native/GrudgeLap.Physics.Native.dll");
            return;
        }
        var library = NativeLibrary.Load(path);
        try
        {
            nint Export(string name) => NativeLibrary.GetExport(library, name);
            var session = ((delegate* unmanaged[Cdecl]<int, int, nint>)Export("glp_create"))(0, 0);
            var set = (delegate* unmanaged[Cdecl]<nint, NativeRoadsideThing*, int, int>)Export("glp_set_roadside");
            var get = (delegate* unmanaged[Cdecl]<nint, NativeRoadsideThing*, int, int>)Export("glp_roadside");
            var gaveWay = (delegate* unmanaged[Cdecl]<nint, NativeRoadsideHit*, int, int>)Export("glp_roadside_hits");
            var place = (delegate* unmanaged[Cdecl]<nint, float, float, float, float, int>)Export("glp_place");
            var step = (delegate* unmanaged[Cdecl]<nint, NativeInputs*, float, int>)Export("glp_step");
            Assert.Equal(-1, place(session, x, z, 0f, 10f));
            Assert.Equal(0, ((delegate* unmanaged[Cdecl]<nint, int, int>)Export("glp_choose_transmission"))(session, (int)TransmissionMode.Automatic));
            fixed (NativeRoadsideThing* list = things)
            {
                Assert.Equal(0, set(session, list, 3));
                Assert.Equal(-1, set(session, list, -1));
                Assert.Equal(-1, set(session, null, 3));
                NativeRoadsideThing unknown = new() { Kind = 7 };
                Assert.Equal(-1, set(session, &unknown, 1));
            }
            Assert.Equal(3, get(session, null, 0));
            Assert.Equal(0, step(session, &start, Dt));
            Assert.Equal(0, place(session, x, z - 12f, 0f, 22f));
            var same = new List<NativeRoadsideHit>();
            var some = stackalloc NativeRoadsideHit[4];
            for (var i = 0; i < steps; i++)
            {
                Assert.Equal(0, step(session, &roll, Dt));
                var count = gaveWay(session, some, 4);
                for (var k = 0; k < count; k++) same.Add(some[k]);
            }
            Assert.True(MemoryMarshal.AsBytes(CollectionsMarshal.AsSpan(hits)).SequenceEqual(MemoryMarshal.AsBytes(CollectionsMarshal.AsSpan(same))), "the library's hits are others");
            NativeState there;
            Assert.Equal(0, ((delegate* unmanaged[Cdecl]<nint, NativeState*, int>)Export("glp_get_state"))(session, &there));
            Assert.True(new ReadOnlySpan<byte>(&there, sizeof(NativeState)).SequenceEqual(new ReadOnlySpan<byte>(&state, sizeof(NativeState))), "the library's car is elsewhere");
            ((delegate* unmanaged[Cdecl]<nint, void>)Export("glp_destroy"))(session);
        }
        finally
        {
            NativeLibrary.Free(library);
        }
    }

    [Fact]
    public void BestLapRoundTripsAsBytes()
    {
        var native = NativeApi.Create(0, 0);
        Assert.Empty(NativeApi.BestLap(native));
        var samples = Enumerable.Range(0, 10)
            .Select(i => new PoseSample(i * 0.5f, new System.Numerics.Vector3(i, 0.6f, i * 2f), System.Numerics.Quaternion.Identity, 0f))
            .ToList();
        var recording = new LapRecording(RouteKind.Stunt, 61.5f, samples);
        var other = NativeApi.Create(0, 0);
        NativeApi.LoadBestLap(other, recording.Serialize());
        Assert.Equal(1, NativeApi.State(other).GrudgeMatch);
        Assert.Equal(61.5f, NativeApi.State(other).BestLapTime);
        Assert.Equal(recording.Serialize(), NativeApi.BestLap(other));
        Assert.Throws<ArgumentException>(() => NativeApi.LoadBestLap(other, [1, 2, 3]));
    }

    [Fact]
    public void RejectsAnUnknownCarAndTransmission()
    {
        Assert.Equal(VehicleSpec.Catalogue.Length, NativeApi.CarCount);
        Assert.Equal(VehicleSpec.Catalogue[1].Name, NativeApi.CarName(1));
        var v8 = NativeApi.CarSpec(1);
        Assert.Equal((int)CarStyle.V8, v8.Style);
        Assert.Equal(VehicleSpec.Catalogue[1].Engine.RedlineRpm, v8.RedlineRpm);
        // The flat-12 rests with its centre of gravity about 0.61 m over the road, as the game's camera rig assumes.
        Assert.InRange(NativeApi.CarSpec(0).CgHeight, 0.58f, 0.64f);
        Assert.Throws<ArgumentOutOfRangeException>(() => NativeApi.Create(VehicleSpec.Catalogue.Length, 0));
        Assert.Throws<ArgumentOutOfRangeException>(() => NativeApi.ChooseTransmission(NativeApi.Create(0, 0), 7));
    }

    [Fact]
    public void TextIsCutOnAWholeCharacterAndTerminated()
    {
        var buffer = stackalloc byte[6];
        // "ŞŞŞ" is six bytes; five fit, so the cut falls back to four (two whole characters).
        Assert.Equal(6, NativeApi.CopyText("ŞŞŞ", buffer, 6));
        Assert.Equal("ŞŞ", Encoding.UTF8.GetString(buffer, 4));
        Assert.Equal(0, buffer[4]);
        Assert.Equal(11, NativeApi.CopyText("TURN KEY ON", null, 0));
    }

    /// <summary>
    /// The published library (artifacts/physics-native, `dotnet publish physics.native -c Release -r win-x64
    /// -o artifacts/physics-native`) driven through its C entry points must step exactly like the managed side:
    /// same inputs, same bytes of state and traffic. That also proves the C structs' layouts. Skipped (with a
    /// note) where the library has not been published, as on the CI runner.
    /// </summary>
    [Fact]
    public void PublishedLibraryStepsLikeTheManagedSide()
    {
        var path = FindPublishedLibrary();
        if (path is null)
        {
            _out.WriteLine("skipped: artifacts/physics-native/GrudgeLap.Physics.Native.dll is not published");
            return;
        }
        var library = NativeLibrary.Load(path);
        try
        {
            var abi = (delegate* unmanaged[Cdecl]<int>)NativeLibrary.GetExport(library, "glp_abi_version");
            Assert.Equal(NativeApi.AbiVersion, abi());
            var create = (delegate* unmanaged[Cdecl]<int, int, nint>)NativeLibrary.GetExport(library, "glp_create");
            var destroy = (delegate* unmanaged[Cdecl]<nint, void>)NativeLibrary.GetExport(library, "glp_destroy");
            var choose = (delegate* unmanaged[Cdecl]<nint, int, int>)NativeLibrary.GetExport(library, "glp_choose_transmission");
            var scripted = (delegate* unmanaged[Cdecl]<nint, NativeInputs*, int>)NativeLibrary.GetExport(library, "glp_scripted_inputs");
            var step = (delegate* unmanaged[Cdecl]<nint, NativeInputs*, float, int>)NativeLibrary.GetExport(library, "glp_step");
            var getState = (delegate* unmanaged[Cdecl]<nint, NativeState*, int>)NativeLibrary.GetExport(library, "glp_get_state");
            var message = (delegate* unmanaged[Cdecl]<nint, byte*, int, int>)NativeLibrary.GetExport(library, "glp_message");
            var traffic = (delegate* unmanaged[Cdecl]<nint, NativeBody*, int, int>)NativeLibrary.GetExport(library, "glp_traffic");
            var carName = (delegate* unmanaged[Cdecl]<int, byte*, int, int>)NativeLibrary.GetExport(library, "glp_car_name");

            Assert.Equal(0, create(99, 0));
            var name = stackalloc byte[64];
            carName(1, name, 64);
            Assert.Equal(VehicleSpec.Catalogue[1].Name, Marshal.PtrToStringUTF8((nint)name));
            // The lines about a car (ABI 10: the showroom's two and the title screen's): the same text as the managed
            // side's, the middle dot whole.
            var carFacts = (delegate* unmanaged[Cdecl]<int, int, byte*, int, int>)NativeLibrary.GetExport(library, "glp_car_facts");
            var facts = stackalloc byte[512];
            for (var line = 0; line < 3; line++)
            {
                Assert.True(carFacts(1, line, facts, 512) > 0);
                Assert.Equal(NativeApi.CarFactLine(1, line), Marshal.PtrToStringUTF8((nint)facts));
            }
            Assert.Equal(-1, carFacts(1, 3, facts, 512));
            Assert.Equal(-1, carFacts(99, 0, facts, 512));
            // ABI 14: a controller's axis, read as the managed side reads it.
            var axisValue = (delegate* unmanaged[Cdecl]<NativeAxis*, float, float>)NativeLibrary.GetExport(library, "glp_axis_value");
            var axis = new NativeAxis { Rest = 0.06f, Full = 1f, Opposite = -1f, DeadZone = 0.01f, Exponent = 1.3f, Gain = 1.4f };
            for (var raw = -1f; raw <= 1f; raw += 0.125f) Assert.Equal(NativeApi.AxisValue(axis, raw), axisValue(&axis, raw));
            Assert.InRange(axisValue(&axis, 0.5f), 0.3f, 0.8f);
            Assert.Equal(0f, axisValue(null, 0.5f));
            // ABI 15: the assignment screen's ear, a wheel that counts the other way and a pedal pressed and let go.
            var finderCreate = (delegate* unmanaged[Cdecl]<int, nint>)NativeLibrary.GetExport(library, "glp_finder_create");
            var finderFeed = (delegate* unmanaged[Cdecl]<nint, float*, int, float, int>)NativeLibrary.GetExport(library, "glp_finder_feed");
            var finderWheel = (delegate* unmanaged[Cdecl]<nint, NativeAxis*, int>)NativeLibrary.GetExport(library, "glp_finder_wheel");
            var finderPedal = (delegate* unmanaged[Cdecl]<nint, int*, int, NativeAxis*, int>)NativeLibrary.GetExport(library, "glp_finder_pedal");
            var finderDestroy = (delegate* unmanaged[Cdecl]<nint, void>)NativeLibrary.GetExport(library, "glp_finder_destroy");
            var finder = finderCreate(2);
            Assert.NotEqual(0, finder);
            var raw2 = stackalloc float[2];
            for (var i = 0; i < 90; i++)
            {
                (raw2[0], raw2[1]) = (i < 20 ? 0f : 0.3f, i is < 20 or > 50 ? 1f : -1f);
                Assert.Equal(0, finderFeed(finder, raw2, 2, 1f / 60f));
            }
            NativeAxis found;
            Assert.Equal(0, finderWheel(finder, &found));
            Assert.Equal(-1f, axisValue(&found, 1f));
            Assert.Equal(1, finderPedal(finder, null, 0, &found));
            Assert.Equal((0f, 1f), (axisValue(&found, 1f), axisValue(&found, -1f)));
            finderDestroy(finder);
            Assert.Equal(-1, finderFeed(0, raw2, 2, 0f));
            var session = create(0, NativeApi.TrafficFlag);
            Assert.NotEqual(0, session);
            var managed = NativeApi.Create(0, NativeApi.TrafficFlag);
            try
            {
                Assert.Equal(0, choose(session, (int)TransmissionMode.Automatic));
                NativeApi.ChooseTransmission(managed, (int)TransmissionMode.Automatic);
                var buffer = stackalloc byte[64];
                message(session, buffer, 64);
                Assert.Equal(managed.Session.Message, Marshal.PtrToStringUTF8((nint)buffer));
                for (var i = 0; i < 60 * 6; i++)
                {
                    NativeInputs inputs;
                    Assert.Equal(0, scripted(session, &inputs));
                    Assert.Equal(0, step(session, &inputs, Dt));
                    NativeApi.Step(managed, NativeApi.ScriptedInputs(managed), Dt);
                }
                NativeState state;
                Assert.Equal(0, getState(session, &state));
                var expected = NativeApi.State(managed);
                Assert.Equal(456, sizeof(NativeState));
                Assert.Equal(36, sizeof(NativeBody));
                Assert.Equal(36, sizeof(NativeProp));
                Assert.True(new ReadOnlySpan<byte>(&state, sizeof(NativeState)).SequenceEqual(new ReadOnlySpan<byte>(&expected, sizeof(NativeState))),
                    $"native at ({state.Position[0]}, {state.Position[2]}), managed at ({expected.Position[0]}, {expected.Position[2]})");
                var cars = stackalloc NativeBody[16];
                var count = traffic(session, cars, 16);
                var expectedCars = new NativeBody[16];
                Assert.Equal(NativeApi.Traffic(managed, expectedCars), count);
                fixed (NativeBody* e = expectedCars)
                {
                    Assert.True(new ReadOnlySpan<byte>(cars, count * sizeof(NativeBody)).SequenceEqual(new ReadOnlySpan<byte>(e, count * sizeof(NativeBody))));
                }
                // What the drones are (ABI 11), by the same road: a session with the truck and the bus.
                var bodies = (delegate* unmanaged[Cdecl]<nint, NativeTrafficBody*, int, int>)NativeLibrary.GetExport(library, "glp_traffic_bodies");
                var heavy = create(0, NativeApi.TrafficFlag | NativeApi.HeavyTrafficFlag);
                var kinds = stackalloc NativeTrafficBody[16];
                Assert.Equal(20, sizeof(NativeTrafficBody));
                Assert.Equal(count, bodies(heavy, kinds, 16));
                destroy(heavy);
                var expectedKinds = new NativeTrafficBody[16];
                NativeApi.TrafficBodies(NativeApi.Create(0, NativeApi.TrafficFlag | NativeApi.HeavyTrafficFlag), expectedKinds);
                for (var i = 0; i < count; i++) Assert.Equal(expectedKinds[i], kinds[i]);
                _out.WriteLine($"native and managed agree after 6 s: {state.Speed * 3.6f:F0} km/h, score {state.Score}, {count} traffic cars");
            }
            finally
            {
                destroy(session);
            }
        }
        finally
        {
            NativeLibrary.Free(library);
        }
    }

    /// <summary>
    /// The engine voice behind glp_engine_*: the managed side loads a car's grain banks from the game's assets and
    /// sounds; the published library, where built, renders the very same samples through its C entry points.
    /// </summary>
    [Fact]
    public void EngineVoiceRendersTheGameBanksLikeTheManagedSide()
    {
        var folder = FindInRepository(Path.Combine("game", "assets", "audio", "v8"));
        Assert.NotNull(folder);
        var expected = new float[2048];
        NativeApi.CreateEngine(folder, 8).Render(expected, 5000f, 1f, true);
        Assert.True(expected.Max(MathF.Abs) > 0.01f, "the engine voice is silent");
        Assert.Throws<FileNotFoundException>(() => NativeApi.CreateEngine(Path.GetTempPath(), 8));

        var path = FindPublishedLibrary();
        if (path is null)
        {
            _out.WriteLine("published library not checked: artifacts/physics-native/GrudgeLap.Physics.Native.dll is not published");
            return;
        }
        var library = NativeLibrary.Load(path);
        try
        {
            var create = (delegate* unmanaged[Cdecl]<byte*, int, nint>)NativeLibrary.GetExport(library, "glp_engine_create");
            var destroy = (delegate* unmanaged[Cdecl]<nint, void>)NativeLibrary.GetExport(library, "glp_engine_destroy");
            var sampleRate = (delegate* unmanaged[Cdecl]<nint, int>)NativeLibrary.GetExport(library, "glp_engine_sample_rate");
            var render = (delegate* unmanaged[Cdecl]<nint, float*, int, float, float, int, int, float, int>)NativeLibrary.GetExport(library, "glp_engine_render");
            var name = Encoding.UTF8.GetBytes(folder + "\0");
            nint engine;
            fixed (byte* text = name) engine = create(text, 8);
            Assert.NotEqual(0, engine);
            try
            {
                Assert.Equal(44100, sampleRate(engine));
                var output = new float[expected.Length];
                fixed (float* samples = output) Assert.Equal(0, render(engine, samples, output.Length, 5000f, 1f, 1, 0, 1f));
                Assert.Equal(expected, output);
            }
            finally
            {
                destroy(engine);
            }

            // glp_engine_create_for_car (cars13): the Bravo HGT (car 9) on the hot hatch's banks, as it played them until
            // its own landed (cars13 stage 2), renders as the managed voice made for it, which is not the hot hatch's (five
            // cylinders against four, a redline of 7000 against 6700): a car on another car's folder is voiced as itself.
            var createForCar = (delegate* unmanaged[Cdecl]<byte*, int, nint>)NativeLibrary.GetExport(library, "glp_engine_create_for_car");
            var hatchFolder = FindInRepository(Path.Combine("game", "assets", "audio", "hothatch"));
            Assert.NotNull(hatchFolder);
            var hgt = Array.FindIndex(VehicleSpec.Catalogue, c => c.Style == CarStyle.HgtFive);
            // Four blocks, not one: the voice's first 2,048 samples can be silent (the saloon's are, and the hot hatch's since
            // banks2), and two silent blocks are equal whatever the car.
            var hgtExpected = new float[8192];
            NativeApi.CreateEngineForCar(hatchFolder, hgt).Render(hgtExpected, 5000f, 1f, true);
            var hatchExpected = new float[8192];
            NativeApi.CreateEngine(hatchFolder, 4).Render(hatchExpected, 5000f, 1f, true);
            Assert.NotEqual(hatchExpected, hgtExpected);
            var hatchName = Encoding.UTF8.GetBytes(hatchFolder + "\0");
            nint hgtEngine;
            fixed (byte* text = hatchName) hgtEngine = createForCar(text, hgt);
            Assert.NotEqual(0, hgtEngine);
            try
            {
                var output = new float[hgtExpected.Length];
                fixed (float* samples = output) Assert.Equal(0, render(hgtEngine, samples, output.Length, 5000f, 1f, 1, 0, 1f));
                Assert.Equal(hgtExpected, output);
            }
            finally
            {
                destroy(hgtEngine);
            }
            fixed (byte* text = hatchName) Assert.Equal(0, createForCar(text, VehicleSpec.Catalogue.Length));
        }
        finally
        {
            NativeLibrary.Free(library);
        }
    }

    /// <summary>
    /// The voice glp_engine_create_for_car makes is the Godot version's for the same car (0.20 review, problem 6; by the
    /// car since cars13): voiced for its body (the flat-twelve, the V8 and the 458 mid-engined, their cabins at 4 kHz
    /// booming at 132 Hz; the estate's at 61 Hz) and trimmed over its redline, so it is as loud as the game's and peaks
    /// no higher (the trims equal a voice made with the car's voicing and redline). glp_engine_create, which knows only
    /// the folder, makes the voice of the first car of the folder (each folder has one car since cars13 stage 2; before
    /// it the Bravos played the hot hatch's and the BRZ the V6 hatch's), and the front-engined default for a folder no
    /// car uses.
    /// </summary>
    [Fact]
    public void EngineVoiceIsVoicedAndTrimmedForItsCar()
    {
        for (var index = 0; index < VehicleSpec.Catalogue.Length; index++)
        {
            var car = VehicleSpec.Catalogue[index];
            var folder = FindInRepository(Path.Combine("game", "assets", "audio", car.Engine.SoundFolder));
            Assert.NotNull(folder);
            var voice = NativeApi.CreateEngineForCar(folder + Path.DirectorySeparatorChar, index);
            var voicing = NativeApi.VoicingOf(car);
            Assert.Equal(voicing, voice.Voicing);
            GrainBank? Bank(string name) =>
                File.Exists(Path.Combine(folder, name + ".wav")) ? GrainBank.FromFiles(Path.Combine(folder, name + ".wav"), Path.Combine(folder, name + ".json")) : null;
            var game = new GranularEngine(Bank("engine_idle"), Bank("engine_drive")!, car.Engine.Cylinders, voicing, car.Engine.RedlineRpm, overrun: Bank("engine_overrun"));
            _out.WriteLine($"{car.Name} ({car.Engine.SoundFolder}): {voicing.Placement}, cabin {voicing.CabinCutoff:0} Hz, boom {voicing.BoomHz:0} Hz; trims {voice.Trims}");
            Assert.Equal(game.Trims, voice.Trims);
            // By the folder alone, the first car that plays it.
            var first = VehicleSpec.Catalogue.First(c => c.Engine.SoundFolder == car.Engine.SoundFolder);
            var byFolder = NativeApi.CreateEngine(folder + Path.DirectorySeparatorChar, first.Engine.Cylinders);
            Assert.Equal(NativeApi.VoicingOf(first), byFolder.Voicing);
            Assert.Equal(new GranularEngine(Bank("engine_idle"), Bank("engine_drive")!, first.Engine.Cylinders, NativeApi.VoicingOf(first), first.Engine.RedlineRpm, overrun: Bank("engine_overrun")).Trims, byFolder.Trims);
        }
        var flat12 = NativeApi.VoicingOf(VehicleSpec.Catalogue[0]);
        Assert.Equal(EnginePlacement.Mid, flat12.Placement);
        Assert.InRange(flat12.BoomHz, 125f, 140f);
        Assert.Null(NativeApi.CarOfSoundFolder(Path.GetTempPath()));
    }

    private static string? FindPublishedLibrary() => FindInRepository(Path.Combine("artifacts", "physics-native", "GrudgeLap.Physics.Native.dll"));

    private static string? FindInRepository(string relative)
    {
        for (var dir = new DirectoryInfo(AppContext.BaseDirectory); dir is not null; dir = dir.Parent)
        {
            var candidate = Path.Combine(dir.FullName, relative);
            if (File.Exists(candidate) || Directory.Exists(candidate)) return candidate;
        }
        return null;
    }
}
