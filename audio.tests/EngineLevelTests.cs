using GrudgeLap.Physics.Vehicle;
using Xunit;
using Xunit.Abstractions;
using static GrudgeLap.Audio.Tests.EngineVoiceTests;

namespace GrudgeLap.Audio.Tests;

/// <summary>
/// How the level of the engine's voice (<see cref="EngineVoiceTests"/>) follows its revs and its throttle. A class of its own because xUnit runs classes side by side and
/// the tests within one after the other: these two render the most sound.
/// </summary>
public class EngineLevelTests(ITestOutputHelper output)
{
    /// <summary>
    /// Pulling at full throttle the voice's level follows the revs evenly from the idle to the redline (banks), outside and
    /// in the cabin: held every 100 rpm (its loudness the mean over five holds of two seconds, 25 and 50 rpm either side,
    /// as one rev to the next strings other grains together and moves by a few tenths), no step from one to the next is
    /// over 1.2 LU, and no point sags more than 2.1 LU under the lower of the loudest points within 600 rpm on either side
    /// (a dip taken a step at a time passes the first and not the second). Between the idle's recording and the run-up's
    /// the voice sagged by 3 to 8 LU before (the rally hatch at 30 % of its redline 4 LU under its run-up 400 rpm up; the
    /// V8 at 1,900 rpm 7 LU under both ends), the V8's run-up began with 25 pulses of its recording fading in (14 dB under
    /// the rest after levelling) and stepped 2.7 LU at 2,300 rpm, and a gap of 9 dB in its run-up at 6,700 rpm stepped it
    /// 1.9 LU. Measured: steps at most 1.1 LU (the V8 in its cabin at 6,900 rpm); sags at most 1.5 LU (the V8 in its cabin
    /// at 6,600 rpm) but on the estate, 1.7 LU at 1,200 rpm, where the idle recorded at 1,100 rpm plays, quieter pulling
    /// than the one recorded at 810. The fleet saloon's petrol banks sagged 2.0 LU in its cabin at 1,700 rpm, their run-up
    /// laid under the 1,820 rpm its recording started at; its diesel's banks (diesel6) step 0.9 LU and sag 0.9 at most.
    /// </summary>
    [Theory]
    [MemberData(nameof(Cars), MemberType = typeof(EngineVoiceTests))]
    public void The_level_follows_the_revs_evenly_from_the_idle_to_the_redline(string car, int index)
    {
        var spec = VehicleSpec.Catalogue[index].Engine;
        Parallel.ForEach([false, true], interior =>
        {
            var voice = Voice(car, index, interior);
            var levels = new List<(float Rpm, double Lufs)>();
            for (var rpm = MathF.Ceiling(spec.IdleRpm / 100f) * 100f; rpm <= spec.RedlineRpm + 1f; rpm += 100f)
            {
                var energy = 0.0;
                foreach (var offset in new[] { -50f, -25f, 0f, 25f, 50f })
                {
                    energy += Math.Pow(10.0, Loudness.Lufs(Hold(voice, rpm + offset, 1f, 2.5f).AsSpan(Rate / 2), Rate) / 10.0);
                }
                levels.Add((rpm, 10.0 * Math.Log10(energy / 5.0)));
            }
            var steps = levels.Zip(levels.Skip(1), (a, b) => (b.Rpm, Step: b.Lufs - a.Lufs)).ToArray();
            var worst = steps.MaxBy(s => Math.Abs(s.Step));
            var (sag, sagAt) = (0.0, 0f);
            for (var k = 0; k < levels.Count; k++)
            {
                var at = levels[k];
                var left = levels.Take(k).Where(p => p.Rpm >= at.Rpm - 600f).Select(p => p.Lufs).DefaultIfEmpty(double.NegativeInfinity).Max();
                var right = levels.Skip(k + 1).Where(p => p.Rpm <= at.Rpm + 600f).Select(p => p.Lufs).DefaultIfEmpty(double.NegativeInfinity).Max();
                if (Math.Min(left, right) - at.Lufs > sag) (sag, sagAt) = (Math.Min(left, right) - at.Lufs, at.Rpm);
            }
            output.WriteLine($"{car} {(interior ? "cabin" : "outside")}: {levels[0].Lufs:0.0} LUFS at {levels[0].Rpm:0} rpm to {levels[^1].Lufs:0.0} at {levels[^1].Rpm:0}, the largest step {worst.Step:+0.0;-0.0} LU at {worst.Rpm:0} rpm, the deepest sag {sag:0.00} LU at {sagAt:0} rpm");
            Assert.True(Math.Abs(worst.Step) <= 1.2, $"{car}: the level steps {worst.Step:+0.0;-0.0} LU at {worst.Rpm:0} rpm");
            Assert.True(sag <= 2.1, $"{car}: the level sags {sag:0.0} LU at {sagAt:0} rpm");
        });
    }

    /// <summary>
    /// Opening the throttle at the idle's revs raises the level step by step (banks review): held at the idle revs at 0.12,
    /// 0.3, 0.45, 0.6 and full throttle (two seconds heard after half a second, the power mean over three seeds, outside),
    /// each step is louder than the last by 0.2 LU or more, and full throttle at least 2.5 LU louder than the governor's
    /// throttle. With the idle slid by its gain from its own level onto the run-up's trend between 0.2 and 0.6 of the
    /// throttle, the V8 at 900 rpm was 1.7 LU louder at full throttle than at 0.12 and 1.9 LU quieter at 0.6 than at 0.3.
    /// Measured: steps of 0.4 LU or more (the estate from 0.45 to 0.6), full throttle 3.0 LU (the estate) to 12.2 LU (the
    /// saloon) louder than the governor's throttle.
    /// </summary>
    [Theory]
    [MemberData(nameof(Cars), MemberType = typeof(EngineVoiceTests))]
    public void Opening_the_throttle_at_the_idle_revs_raises_the_level(string car, int index)
    {
        var spec = VehicleSpec.Catalogue[index].Engine;
        var loads = new[] { 0.12f, 0.3f, 0.45f, 0.6f, 1f };
        var levels = loads.AsParallel().AsOrdered().Select(load =>
        {
            var energy = Seeds.Take(3).Sum(seed => Math.Pow(10.0, Loudness.Lufs(Hold(Voice(car, index, seed: seed), spec.IdleRpm, load, 2.5f).AsSpan(Rate / 2), Rate) / 10.0));
            return 10.0 * Math.Log10(energy / 3.0);
        }).ToArray();
        output.WriteLine($"{car} at {spec.IdleRpm:0} rpm: " + string.Join(", ", loads.Zip(levels, (l, v) => $"{l:0.00}: {v:0.0}")) + " LUFS");
        for (var k = 1; k < levels.Length; k++)
        {
            Assert.True(levels[k] >= levels[k - 1] + 0.2, $"{car}: {levels[k] - levels[k - 1]:+0.0;-0.0} LU from a load of {loads[k - 1]:0.00} to {loads[k]:0.00}");
        }
        Assert.True(levels[^1] - levels[0] >= 2.5, $"{car}: full throttle only {levels[^1] - levels[0]:0.0} LU over the governor's");
    }
}
