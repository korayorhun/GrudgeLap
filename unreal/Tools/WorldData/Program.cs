using System.Runtime.InteropServices;
using System.Text.Json;
using GrudgeLap.Physics.Track;

namespace GrudgeLap.WorldData;

/// <summary>
/// Writes the circuit for the world scripts, in the simulation's axes (metres; x east, y up, z north):
/// <c>frames.f32</c> (one row of 17 floats a road frame), <c>grid_*.f32</c> (height, height without roads, road weight,
/// height of the lowest deck above or NaN; one layer after the other) and <c>world.json</c> with their layout and the props.
/// Usage: worlddata &lt;out folder&gt; [name:minX:minZ:sizeX:sizeZ:step ...]
/// </summary>
internal static class Program
{
    private const int FrameFloats = 17;

    private static int Main(string[] args)
    {
        if (args.Length < 1)
        {
            Console.Error.WriteLine("usage: worlddata <out folder> [name:minX:minZ:sizeX:sizeZ:step ...]");
            return 2;
        }
        var folder = args[0];
        Directory.CreateDirectory(folder);
        var track = OriginalInspiredTrack.Build();

        var frames = new List<float>();
        var paths = new List<object>();
        for (var p = 0; p < track.Paths.Count; p++)
        {
            var path = track.Paths[p];
            paths.Add(new { name = path.Kind.ToString(), first = frames.Count / FrameFloats, count = path.Frames.Count, length = path.Length });
            foreach (var f in path.Frames)
            {
                frames.AddRange([p, f.Origin.X, f.Origin.Y, f.Origin.Z, f.Tangent.X, f.Tangent.Y, f.Tangent.Z, f.Normal.X, f.Normal.Y, f.Normal.Z,
                    f.Lateral.X, f.Lateral.Y, f.Lateral.Z, f.Distance, f.HalfWidth, (float)f.Surface, (float)f.Kind]);
            }
        }
        Write(Path.Combine(folder, "frames.f32"), CollectionsMarshal.AsSpan(frames));

        var grids = new List<object>();
        foreach (var spec in args.Skip(1))
        {
            var part = spec.Split(':');
            var (name, minX, minZ, step) = (part[0], float.Parse(part[1]), float.Parse(part[2]), float.Parse(part[5]));
            var nx = (int)MathF.Round(float.Parse(part[3]) / step) + 1;
            var nz = (int)MathF.Round(float.Parse(part[4]) / step) + 1;
            var data = new float[4 * nx * nz];
            var layer = nx * nz;
            var terrain = track.Terrain;
            Parallel.For(0, nz, new ParallelOptions { MaxDegreeOfParallelism = Math.Max(Environment.ProcessorCount / 2, 1) }, j =>
            {
                for (var i = 0; i < nx; i++)
                {
                    var x = minX + i * step;
                    var z = minZ + j * step;
                    var at = j * nx + i;
                    data[at] = terrain.Height(x, z, out var weight);
                    data[layer + at] = terrain.Base(x, z);
                    data[2 * layer + at] = weight;
                    data[3 * layer + at] = terrain.DeckHeight(x, z, 1f);
                }
            });
            Write(Path.Combine(folder, $"grid_{name}.f32"), data);
            grids.Add(new { name, minX, minZ, step, nx, nz, layers = new[] { "height", "base", "road_weight", "deck" } });
        }

        var props = track.Props.Select(p => new
        {
            kind = p.Kind.ToString(), label = p.Label, solid = p.Solid, position = new[] { p.Position.X, p.Position.Y, p.Position.Z }, yaw = p.YawDeg,
            size = new[] { p.Size.X, p.Size.Y, p.Size.Z },
        });
        var pads = track.Pads.Select(p => new { centre = new[] { p.Centre.X, p.Centre.Y, p.Centre.Z }, radius = p.Radius });
        var names = new
        {
            columns = "path x y z tx ty tz nx ny nz lx ly lz distance halfWidth surface kind".Split(' '),
            surface = Enum.GetNames<GrudgeLap.Physics.Vehicle.SurfaceType>(), kind = Enum.GetNames<SegmentKind>(),
        };
        File.WriteAllText(Path.Combine(folder, "world.json"),
            JsonSerializer.Serialize(new { axes = "metres; x east, y up, z north", frames = names, paths, grids, pads, props }, new JsonSerializerOptions { WriteIndented = true }));
        Console.WriteLine($"{frames.Count / FrameFloats} frames, {grids.Count} grid(s), {track.Props.Count} props");
        return 0;
    }

    private static void Write(string path, ReadOnlySpan<float> data)
    {
        using var file = File.Create(path);
        file.Write(MemoryMarshal.AsBytes(data));
    }
}
