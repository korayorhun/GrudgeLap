using System.Text;
using GrudgeLap.Game;
using Xunit;
using Xunit.Abstractions;

namespace GrudgeLap.Update.Tests;

/// <summary>
/// Finding the newest release: update.json first (no API call), then the API, then its release list; exact package
/// names only; a readable reason when nothing answers. The fake server stands in for github.com and api.github.com.
/// </summary>
public sealed class UpdateFeedTests(ITestOutputHelper output) : IDisposable
{
    private readonly List<string> _log = [];
    private readonly HttpClient _http = UpdateHttp.CreateClient("test", useProxy: false);

    public void Dispose()
    {
        lock (_log) foreach (var line in _log) output.WriteLine(line);
        _http.Dispose();
    }

    private UpdateFeed Feed(FakeGitHub server) => new(_http, server.Endpoints, line => { lock (_log) _log.Add(line); }) { RequestTimeout = TimeSpan.FromSeconds(10) };

    private static CancellationToken Within(int seconds) => new CancellationTokenSource(TimeSpan.FromSeconds(seconds)).Token;

    /// <summary>A game release as tools/release.ps1 publishes it: both packages with their .sha256 files, and update.json unless told otherwise.</summary>
    private static FakeRelease GameRelease(FakeGitHub server, string tag, bool manifest = true, bool latest = true)
    {
        var release = server.AddRelease(tag, latest);
        var version = tag.TrimStart('v');
        release.Add($"GrudgeLap-Setup-{version}.exe", Encoding.ASCII.GetBytes("setup " + tag));
        release.Add($"GrudgeLap-Portable-{version}.zip", Encoding.ASCII.GetBytes("portable zip of " + tag));
        if (manifest) release.AddManifest();
        return release;
    }

    /// <summary>
    /// A release whose packages are over GitHub's limit for one file, 0.91.0: the installer with its second file, and
    /// the portable game in two zips, the first of them under the whole zip's name or with its number.
    /// </summary>
    private static FakeRelease ReleaseInParts(FakeGitHub server, bool manifest = true, string firstZip = "GrudgeLap-Portable-0.91.0.zip")
    {
        var release = server.AddRelease("v0.91.0");
        foreach (var name in new[] { "GrudgeLap-Setup-0.91.0.exe", "GrudgeLap-Data-0.91.0.ucas", firstZip, "GrudgeLap-Portable-0.91.0-part2.zip" })
        {
            release.Add(name, Encoding.ASCII.GetBytes("the bytes of " + name));
        }
        if (manifest) release.AddManifest();
        return release;
    }

    [Fact]
    public async Task Reads_update_json_first_without_calling_the_API()
    {
        await using var server = new FakeGitHub();
        var release = GameRelease(server, "v0.77.0");

        var found = await Feed(server).FindLatestAsync(Within(20));

        Assert.Equal("update.json", found.Source);
        Assert.Equal(new Version(0, 77, 0, 0), found.Version);
        Assert.Equal("0.77.0", found.VersionText);
        Assert.Equal("v0.77.0", found.Tag);
        var setup = release.Assets["GrudgeLap-Setup-0.77.0.exe"];
        Assert.Equal("GrudgeLap-Setup-0.77.0.exe", found.Setup!.Name);
        Assert.Equal(setup.Content.Length, found.Setup.Size);
        Assert.Equal(FakeGitHub.Sha(setup.Content), found.Setup.Sha256);
        Assert.Equal(server.Download(release, "GrudgeLap-Setup-0.77.0.exe"), found.Setup.Url);
        Assert.Equal("GrudgeLap-Portable-0.77.0.zip", found.Portable!.Name);
        Assert.Equal(0, server.ApiCalls);
    }

    [Fact]
    public async Task Reads_an_update_json_written_with_a_byte_order_mark()
    {
        await using var server = new FakeGitHub();
        var release = server.AddRelease("v0.77.0");
        release.Add("GrudgeLap-Setup-0.77.0.exe", [1, 2, 3]);
        release.AddManifest(bom: true);

        var found = await Feed(server).FindLatestAsync(Within(20));

        Assert.Equal("update.json", found.Source);
        Assert.NotNull(found.Setup);
        Assert.Null(found.Portable);
    }

    [Fact]
    public async Task Falls_back_to_the_API_for_a_release_without_update_json()
    {
        await using var server = new FakeGitHub();
        var release = GameRelease(server, "v0.76.0", manifest: false);

        var found = await Feed(server).FindLatestAsync(Within(20));

        Assert.Equal("api", found.Source);
        Assert.Equal("v0.76.0", found.Tag);
        // GitHub's own digest of the asset: no .sha256 download needed.
        Assert.Equal(FakeGitHub.Sha(release.Assets["GrudgeLap-Setup-0.76.0.exe"].Content), found.Setup!.Sha256);
        Assert.Equal(release.Assets["GrudgeLap-Portable-0.76.0.zip"].Content.Length, found.Portable!.Size);
        Assert.Contains(_log, l => l.Contains("has no update.json", StringComparison.Ordinal));
        Assert.Contains(_log, l => l.StartsWith("API calls left this hour: 59 of 60", StringComparison.Ordinal));
    }

    [Fact]
    public async Task Takes_only_the_exact_package_names()
    {
        await using var server = new FakeGitHub();
        var release = server.AddRelease("v0.77.0");
        // What a release carries besides the packages, and names one prefix match would have taken.
        release.Add("GrudgeLapUE-Preview-0.77.0.zip", Encoding.ASCII.GetBytes("unreal preview"));
        release.Add("GrudgeLap-Setup-0.77.0-debug.exe", Encoding.ASCII.GetBytes("debug setup"));
        release.Add("GrudgeLap-Portable-0.77.0-symbols.zip", Encoding.ASCII.GetBytes("symbols"));
        release.Add("GrudgeLap-Setup-0.77.0.exe", Encoding.ASCII.GetBytes("the setup"));
        release.Add("GrudgeLap-Portable-0.77.0.zip", Encoding.ASCII.GetBytes("the portable zip"));

        var found = await Feed(server).FindLatestAsync(Within(20));

        Assert.Equal("api", found.Source);
        Assert.Equal("GrudgeLap-Setup-0.77.0.exe", found.Setup!.Name);
        Assert.Equal("GrudgeLap-Portable-0.77.0.zip", found.Portable!.Name);
        Assert.Equal(FakeGitHub.Sha(Encoding.ASCII.GetBytes("the setup")), found.Setup.Sha256);
    }

    [Fact]
    public async Task A_release_without_a_digest_points_to_its_checksum_file()
    {
        await using var server = new FakeGitHub();
        var release = GameRelease(server, "v0.77.0", manifest: false);
        release.Assets["GrudgeLap-Setup-0.77.0.exe"].PublishDigest = false;

        var found = await Feed(server).FindLatestAsync(Within(20));

        Assert.Null(found.Setup!.Sha256);
        Assert.Equal(server.Download(release, "GrudgeLap-Setup-0.77.0.exe.sha256"), found.Setup.ShaUrl);
    }

    [Fact]
    public async Task Skips_a_latest_release_that_is_not_a_game_version()
    {
        await using var server = new FakeGitHub();
        GameRelease(server, "v0.76.0", latest: false);
        GameRelease(server, "v0.77.0", latest: false);
        GameRelease(server, "v0.78.0", latest: false).Draft = true;
        GameRelease(server, "v0.79.0", latest: false).Prerelease = true;
        GameRelease(server, "v0.80.0-rc1", latest: false);
        // A car model release made latest by mistake (they are created with --latest=false).
        server.AddRelease("models-2026-11").Add("toyota-86-ethanchew.glb", [1, 2, 3, 4]);

        var found = await Feed(server).FindLatestAsync(Within(20));

        Assert.Equal("release list", found.Source);
        Assert.Equal("v0.77.0", found.Tag);
        Assert.Contains(_log, l => l.Contains("(models-2026-11) is not a game version", StringComparison.Ordinal));
    }

    [Fact]
    public async Task Uses_the_tag_github_redirected_to_when_the_API_is_out_of_calls()
    {
        await using var server = new FakeGitHub();
        var release = GameRelease(server, "v0.77.0", manifest: false);
        server.ApiRateLimited = true;

        var found = await Feed(server).FindLatestAsync(Within(20));

        Assert.Equal("redirect", found.Source);
        Assert.Equal("v0.77.0", found.Tag);
        Assert.Equal(server.Download(release, "GrudgeLap-Setup-0.77.0.exe"), found.Setup!.Url);
        Assert.Equal(server.Download(release, "GrudgeLap-Setup-0.77.0.exe.sha256"), found.Setup.ShaUrl);
        Assert.Null(found.Setup.Sha256);
        Assert.Null(found.Setup.Size);
        Assert.Equal(server.Download(release, "GrudgeLap-Portable-0.77.0.zip"), found.Portable!.Url);

        // And the package found that way downloads and verifies through its .sha256 file.
        var folder = Directory.CreateTempSubdirectory("grudgelap-update-tests-").FullName;
        try
        {
            var client = new UpdateClient(_http, new UpdateClientOptions { Reserve = 0 });
            var path = await client.DownloadAsync(found.Setup, folder, Within(20));
            Assert.Equal(release.Assets["GrudgeLap-Setup-0.77.0.exe"].Content, await File.ReadAllBytesAsync(path));
        }
        finally
        {
            Directory.Delete(folder, recursive: true);
        }
    }

    [Fact]
    public async Task Says_until_when_the_rate_limit_is_used_up()
    {
        await using var server = new FakeGitHub();
        GameRelease(server, "v0.77.0", manifest: false);
        server.ApiRateLimited = true;
        server.WebDown = true;

        var error = await Assert.ThrowsAsync<UpdateException>(() => Feed(server).FindLatestAsync(Within(20)));

        Assert.Equal(UpdateFailure.RateLimited, error.Kind);
        Assert.Matches(@"^GitHub's limit of update checks for this connection is used up \(until \d\d:\d\d\)$", error.Message);
        Assert.NotNull(error.RetryAt);
        // The limit is what the player is told, but github.com's own 503 may pass: the check is worth trying again.
        Assert.True(error.Transient);
        Assert.True(UpdateSchedule.RetryHelps(error));
    }

    [Fact]
    public async Task A_rate_limit_alone_is_not_worth_trying_again_soon()
    {
        await using var server = new FakeGitHub();
        // The latest release is a car model release with no update.json, and the API is out of calls: nothing passing.
        GameRelease(server, "v0.77.0", manifest: false, latest: false);
        server.AddRelease("models-2026-11").Add("model.glb", [1]);
        server.ApiRateLimited = true;

        var error = await Assert.ThrowsAsync<UpdateException>(() => Feed(server).FindLatestAsync(Within(20)));

        Assert.Equal(UpdateFailure.RateLimited, error.Kind);
        Assert.False(error.Transient);
        Assert.False(UpdateSchedule.RetryHelps(error));
    }

    [Fact]
    public void Tries_again_by_itself_only_after_a_lost_or_silent_connection()
    {
        foreach (var kind in Enum.GetValues<UpdateFailure>())
        {
            var helps = UpdateSchedule.RetryHelps(new UpdateException(kind, "reason"));
            Assert.True(helps == (kind is UpdateFailure.Network or UpdateFailure.Timeout), $"{kind}: {helps}");
        }
        Assert.True(UpdateSchedule.RetryHelps(new UpdateException(UpdateFailure.RateLimited, "limit") { Transient = true }));
        Assert.False(UpdateSchedule.RetryHelps(new InvalidOperationException("a bug")));
        Assert.False(UpdateSchedule.RetryHelps(null));
    }

    [Fact]
    public async Task Names_the_failed_connection_when_nothing_answers()
    {
        // A port nothing listens on: every route fails to connect.
        var endpoints = UpdateEndpoints.ForFeed(new Uri("http://127.0.0.1:1/"), "korayorhun", "GrudgeLap");
        var feed = new UpdateFeed(_http, endpoints) { RequestTimeout = TimeSpan.FromSeconds(10) };

        var error = await Assert.ThrowsAsync<UpdateException>(() => feed.FindLatestAsync(Within(30)));

        Assert.Equal(UpdateFailure.Network, error.Kind);
        Assert.Equal("no connection to 127.0.0.1", error.Message);
        Assert.True(UpdateSchedule.RetryHelps(error));
    }

    [Fact]
    public async Task Says_when_a_sign_in_page_answers_instead_of_github()
    {
        await using var server = new FakeGitHub();
        GameRelease(server, "v0.77.0");
        server.SignInPage = true;

        var error = await Assert.ThrowsAsync<UpdateException>(() => Feed(server).FindLatestAsync(Within(20)));

        Assert.Equal(UpdateFailure.BadData, error.Kind);
        Assert.Equal("update.json is not JSON (a sign-in page of a hotspot or a proxy?)", error.Message);
        Assert.False(UpdateSchedule.RetryHelps(error));
    }

    [Fact]
    public async Task Says_when_no_release_has_packages()
    {
        await using var server = new FakeGitHub();
        server.AddRelease("models-2026-11").Add("model.glb", [1]);

        var error = await Assert.ThrowsAsync<UpdateException>(() => Feed(server).FindLatestAsync(Within(20)));

        Assert.Equal(UpdateFailure.NotFound, error.Kind);
        Assert.False(UpdateSchedule.RetryHelps(error));
    }

    [Theory]
    [InlineData("v0.77.0", "0.77.0.0")]
    [InlineData("0.77.0", "0.77.0.0")]
    [InlineData("V1.2", "1.2.0.0")]
    [InlineData("v0.77.0.1", "0.77.0.1")]
    public void Reads_version_tags(string tag, string expected)
    {
        Assert.True(ReleaseVersion.TryParse(tag, out var version));
        Assert.Equal(Version.Parse(expected), version);
    }

    [Theory]
    [InlineData("models-2026-11")]
    [InlineData("v0.77.0-rc1")]
    [InlineData("v0.77.0.1.2")]
    [InlineData("v")]
    [InlineData("")]
    [InlineData(null)]
    [InlineData("v 0.77.0")]
    public void Refuses_tags_that_are_not_game_versions(string? tag) => Assert.False(ReleaseVersion.TryParse(tag, out _));

    [Fact]
    public void Compares_three_and_four_part_versions_alike()
    {
        ReleaseVersion.TryParse("v0.77.0", out var three);
        ReleaseVersion.TryParse("v0.77.0.0", out var four);
        ReleaseVersion.TryParse("v0.77.0.1", out var patch);
        Assert.Equal(three, four);
        Assert.True(patch > three);
        Assert.Equal("0.77.0", ReleaseVersion.Text(three));
        Assert.Equal("0.77.0.1", ReleaseVersion.Text(patch));
        Assert.Equal("GrudgeLap-Setup-0.77.0.exe", ReleaseVersion.SetupName("v0.77.0"));
        Assert.Equal("GrudgeLap-Portable-0.77.0.zip", ReleaseVersion.PortableName("v0.77.0"));
    }

    [Fact]
    public void A_minor_number_of_three_digits_is_newer_than_one_of_two()
    {
        Assert.True(ReleaseVersion.TryParse("v0.99.0", out var before));
        Assert.True(ReleaseVersion.TryParse("v0.100.0", out var after));
        Assert.True(after > before);
        Assert.Equal("0.100.0", ReleaseVersion.Text(after));
    }

    [Theory]
    [InlineData("GrudgeLap-Portable-0.91.0-part2.zip", 2)]
    [InlineData("GrudgeLap-Portable-0.91.0-part12.zip", 12)]
    [InlineData("GrudgeLap-Portable-0.91.0.zip", 0)]
    [InlineData("GrudgeLap-Portable-0.91.0-part.zip", 0)]
    [InlineData("GrudgeLap-Portable-0.91.0-part-2.zip", 0)]
    [InlineData("GrudgeLap-Portable-0.91.0-part2.zip.sha256", 0)]
    [InlineData("GrudgeLap-Portable-0.91.0-part2-symbols.zip", 0)]
    [InlineData("GrudgeLap-Portable-0.90.0-part2.zip", 0)]
    public void Reads_the_number_of_a_part(string name, int expected)
    {
        Assert.Equal(expected, ReleaseVersion.PortablePart("v0.91.0", name));
        if (expected > 0) Assert.Equal(name, ReleaseVersion.PortablePartName("v0.91.0", expected));
    }

    [Fact]
    public void A_last_check_in_the_future_counts_as_due()
    {
        var interval = TimeSpan.FromMinutes(2);
        const long now = 1_800_000_000;
        Assert.True(UpdateSchedule.IsDue(now + 86_400, now, interval));
        Assert.False(UpdateSchedule.IsDue(now - 60, now, interval));
        Assert.True(UpdateSchedule.IsDue(now - 120, now, interval));
        Assert.True(UpdateSchedule.IsDue(0, now, interval));
        Assert.Equal(TimeSpan.FromSeconds(30), UpdateSchedule.RetryDelay(1));
        Assert.Equal(TimeSpan.FromMinutes(3), UpdateSchedule.RetryDelay(2));
        Assert.Null(UpdateSchedule.RetryDelay(3));
    }

    [Fact]
    public void Parses_the_update_json_that_release_ps1_writes()
    {
        // tools/release.ps1's ConvertTo-Json output for a release, as it came out of the script (8 November 2026).
        const string json = """
            {
              "version": "0.77.0",
              "tag": "v0.77.0",
              "published": "2026-11-08T23:56:51Z",
              "setup": {
                "name": "GrudgeLap-Setup-0.77.0.exe",
                "size": 478575344,
                "sha256": "13f38ba96b4ff1c4001b165ab740423d34ce3eb4dddc32c8826803bd394d6785"
              },
              "portable": {
                "name": "GrudgeLap-Portable-0.77.0.zip",
                "size": 535192626,
                "sha256": "a901ec09c3bc89ef7e739589297174fdffc02c2e4ff83b8108dfa388602e5471"
              }
            }
            """;
        var endpoints = UpdateEndpoints.GitHub("korayorhun", "GrudgeLap");

        var release = UpdateFeed.ParseManifest(Encoding.UTF8.GetBytes(json), endpoints);

        Assert.Equal("0.77.0", release.VersionText);
        Assert.Equal("https://github.com/korayorhun/GrudgeLap/releases/download/v0.77.0/GrudgeLap-Setup-0.77.0.exe", release.Setup!.Url.AbsoluteUri);
        Assert.Equal(478575344, release.Setup.Size);
        Assert.Equal("a901ec09c3bc89ef7e739589297174fdffc02c2e4ff83b8108dfa388602e5471", release.Portable!.Sha256);
        Assert.Equal("https://github.com/korayorhun/GrudgeLap/releases/tag/v0.77.0", release.Page.AbsoluteUri);
        // One file for each kind of copy, and nothing else.
        Assert.Null(release.SetupData);
        Assert.Empty(release.PortableParts);
        Assert.Equal([release.Setup], release.FilesFor(installedCopy: true));
        Assert.Equal([release.Portable], release.FilesFor(installedCopy: false));
    }

    private const string ShaA = "13f38ba96b4ff1c4001b165ab740423d34ce3eb4dddc32c8826803bd394d6785";
    private const string ShaB = "a901ec09c3bc89ef7e739589297174fdffc02c2e4ff83b8108dfa388602e5471";
    private const string GoodData = $$"""{"name":"GrudgeLap-Data-0.91.0.ucas","size":2147483647,"sha256":"{{ShaB}}"}""";
    private const string GoodParts = $$"""[{"name":"GrudgeLap-Portable-0.91.0.zip","size":1900000000,"sha256":"{{ShaA}}"},{"name":"GrudgeLap-Portable-0.91.0-part2.zip","size":2000000000,"sha256":"{{ShaB}}"}]""";

    /// <summary>The update.json of 0.91.0 with the given members for the installer's second file and for the portable game.</summary>
    private UpdateRelease ParseInParts(string data = GoodData, string portable = $"\"portableParts\":{GoodParts}") => UpdateFeed.ParseManifest(
        Encoding.UTF8.GetBytes($$$"""{"version":"0.91.0","tag":"v0.91.0","published":"2026-12-26T02:00:00Z","setup":{"name":"GrudgeLap-Setup-0.91.0.exe","size":1600000000,"sha256":"{{{ShaA}}}","data":{{{data}}}},{{{portable}}}}"""),
        UpdateEndpoints.GitHub("korayorhun", "GrudgeLap"), line => { lock (_log) _log.Add(line); });

    [Fact]
    public void Parses_the_update_json_of_a_release_whose_packages_are_in_two_files()
    {
        var release = ParseInParts();

        Assert.Equal("0.91.0", release.VersionText);
        Assert.Equal("GrudgeLap-Setup-0.91.0.exe", release.Setup!.Name);
        var data = release.SetupData!;
        Assert.Equal("GrudgeLap-Data-0.91.0.ucas", data.Name);
        Assert.Equal("https://github.com/korayorhun/GrudgeLap/releases/download/v0.91.0/GrudgeLap-Data-0.91.0.ucas", data.Url.AbsoluteUri);
        Assert.Equal(int.MaxValue, data.Size);
        Assert.Equal(ShaB, data.Sha256);
        Assert.Null(release.Portable);
        Assert.Equal(["GrudgeLap-Portable-0.91.0.zip", "GrudgeLap-Portable-0.91.0-part2.zip"], release.PortableParts.Select(p => p.Name));
        Assert.Equal("https://github.com/korayorhun/GrudgeLap/releases/download/v0.91.0/GrudgeLap-Portable-0.91.0-part2.zip", release.PortableParts[1].Url.AbsoluteUri);
        // Each kind of copy takes all the files of its package, the one that is started or unpacked first in front.
        Assert.Equal([release.Setup, data], release.FilesFor(installedCopy: true));
        Assert.Equal(release.PortableParts, release.FilesFor(installedCopy: false));
        Assert.Equal(3_900_000_000, UpdatePackage.SizeOf(release.FilesFor(installedCopy: false)));
        Assert.Empty(_log);

        // The first part may have its number too, and there may be more than two. A "portable" beside parts is one of
        // them or a mistake: the parts are what is read.
        var three = ParseInParts(portable: $$"""
            "portable":{"name":"GrudgeLap-Portable-0.91.0.zip","size":5,"sha256":"{{ShaA}}"},"portableParts":[{"name":"GrudgeLap-Portable-0.91.0-part1.zip","size":5,"sha256":"{{ShaA}}"},
            {"name":"GrudgeLap-Portable-0.91.0-part2.zip","size":5,"sha256":"{{ShaB}}"},{"name":"GrudgeLap-Portable-0.91.0-part3.zip","size":5,"sha256":"{{ShaB}}"}]
            """);
        Assert.Null(three.Portable);
        Assert.Equal(3, three.FilesFor(installedCopy: false).Count);
    }

    [Theory]
    [InlineData($$"""{"name":"GrudgeLap-Data-0.90.0.ucas","size":5,"sha256":"{{ShaB}}"}""")]
    [InlineData($$"""{"name":"GrudgeLap-Data-0.91.0.exe","size":5,"sha256":"{{ShaB}}"}""")]
    [InlineData($$"""{"name":"GrudgeLap-Setup-0.91.0.ucas","size":5,"sha256":"{{ShaB}}"}""")]
    [InlineData($$"""{"name":"..\\GrudgeLap-Data-0.91.0.ucas","size":5,"sha256":"{{ShaB}}"}""")]
    [InlineData($$"""{"name":"x/GrudgeLap-Data-0.91.0.ucas","size":5,"sha256":"{{ShaB}}"}""")]
    [InlineData($$"""{"size":5,"sha256":"{{ShaB}}"}""")]
    [InlineData($$"""{"name":"GrudgeLap-Data-0.91.0.ucas","size":0,"sha256":"{{ShaB}}"}""")]
    [InlineData($$"""{"name":"GrudgeLap-Data-0.91.0.ucas","size":-5,"sha256":"{{ShaB}}"}""")]
    [InlineData($$"""{"name":"GrudgeLap-Data-0.91.0.ucas","size":2147483648,"sha256":"{{ShaB}}"}""")]
    [InlineData($$"""{"name":"GrudgeLap-Data-0.91.0.ucas","size":"5","sha256":"{{ShaB}}"}""")]
    [InlineData($$"""{"name":"GrudgeLap-Data-0.91.0.ucas","sha256":"{{ShaB}}"}""")]
    [InlineData("""{"name":"GrudgeLap-Data-0.91.0.ucas","size":5,"sha256":"a901ec09"}""")]
    [InlineData("""{"name":"GrudgeLap-Data-0.91.0.ucas","size":5,"sha256":"zz01ec09c3bc89ef7e739589297174fdffc02c2e4ff83b8108dfa388602e5471"}""")]
    [InlineData("""{"name":"GrudgeLap-Data-0.91.0.ucas","size":5}""")]
    [InlineData("\"GrudgeLap-Data-0.91.0.ucas\"")]
    [InlineData("[]")]
    public void Leaves_a_second_file_it_cannot_trust_to_the_installer(string data)
    {
        var release = ParseInParts(data);

        Assert.Null(release.SetupData);
        // The installer fetches what does not lie beside it: it is still this copy's package, alone.
        Assert.Equal([release.Setup!], release.FilesFor(installedCopy: true));
        Assert.Equal(2, release.PortableParts.Count);
        Assert.Equal("update.json does not describe the installer's second file as it should: it is left to the installer", Assert.Single(_log));
    }

    [Theory]
    // The list has lost a part, or names them out of order, twice, or with a gap.
    [InlineData($$"""[{"name":"GrudgeLap-Portable-0.91.0.zip","size":5,"sha256":"{{ShaA}}"}]""")]
    [InlineData($$"""[{"name":"GrudgeLap-Portable-0.91.0-part2.zip","size":5,"sha256":"{{ShaB}}"},{"name":"GrudgeLap-Portable-0.91.0.zip","size":5,"sha256":"{{ShaA}}"}]""")]
    [InlineData($$"""[{"name":"GrudgeLap-Portable-0.91.0.zip","size":5,"sha256":"{{ShaA}}"},{"name":"GrudgeLap-Portable-0.91.0.zip","size":5,"sha256":"{{ShaA}}"}]""")]
    [InlineData($$"""[{"name":"GrudgeLap-Portable-0.91.0.zip","size":5,"sha256":"{{ShaA}}"},{"name":"GrudgeLap-Portable-0.91.0-part3.zip","size":5,"sha256":"{{ShaB}}"}]""")]
    // The second part is another version's, no zip, outside the folder, empty, over GitHub's limit, without a size or a checksum, or not described at all.
    [InlineData($$"""[{"name":"GrudgeLap-Portable-0.91.0.zip","size":5,"sha256":"{{ShaA}}"},{"name":"GrudgeLap-Portable-0.90.0-part2.zip","size":5,"sha256":"{{ShaB}}"}]""")]
    [InlineData($$"""[{"name":"GrudgeLap-Portable-0.91.0.zip","size":5,"sha256":"{{ShaA}}"},{"name":"GrudgeLap-Portable-0.91.0-part2.exe","size":5,"sha256":"{{ShaB}}"}]""")]
    [InlineData($$"""[{"name":"GrudgeLap-Portable-0.91.0.zip","size":5,"sha256":"{{ShaA}}"},{"name":"..\\GrudgeLap-Portable-0.91.0-part2.zip","size":5,"sha256":"{{ShaB}}"}]""")]
    [InlineData($$"""[{"name":"GrudgeLap-Portable-0.91.0.zip","size":5,"sha256":"{{ShaA}}"},{"name":"GrudgeLap-Portable-0.91.0-part2.zip","size":0,"sha256":"{{ShaB}}"}]""")]
    [InlineData($$"""[{"name":"GrudgeLap-Portable-0.91.0.zip","size":5,"sha256":"{{ShaA}}"},{"name":"GrudgeLap-Portable-0.91.0-part2.zip","size":2147483648,"sha256":"{{ShaB}}"}]""")]
    [InlineData($$"""[{"name":"GrudgeLap-Portable-0.91.0.zip","size":5,"sha256":"{{ShaA}}"},{"name":"GrudgeLap-Portable-0.91.0-part2.zip","sha256":"{{ShaB}}"}]""")]
    [InlineData($$"""[{"name":"GrudgeLap-Portable-0.91.0.zip","size":5,"sha256":"{{ShaA}}"},{"name":"GrudgeLap-Portable-0.91.0-part2.zip","size":5}]""")]
    [InlineData($$"""[{"name":"GrudgeLap-Portable-0.91.0.zip","size":5,"sha256":"{{ShaA}}"},"GrudgeLap-Portable-0.91.0-part2.zip"]""")]
    // Not a list, or an empty one.
    [InlineData($$"""{"name":"GrudgeLap-Portable-0.91.0.zip","size":5,"sha256":"{{ShaA}}"}""")]
    [InlineData("[]")]
    public void Takes_no_portable_game_with_a_part_it_cannot_trust(string parts)
    {
        // With the first part under "portable" as well, where a release in one zip has the whole game.
        var release = ParseInParts(portable: $$"""
            "portable":{"name":"GrudgeLap-Portable-0.91.0.zip","size":5,"sha256":"{{ShaA}}"},"portableParts":{{parts}}
            """);

        Assert.Empty(release.PortableParts);
        Assert.Null(release.Portable);
        Assert.Empty(release.FilesFor(installedCopy: false));
        Assert.Equal(2, release.FilesFor(installedCopy: true).Count);
        Assert.Equal("update.json does not describe every part of the portable game as it should: none of them is taken", Assert.Single(_log));
    }

    [Theory]
    [InlineData("GrudgeLap-Portable-0.91.0.zip")]
    [InlineData("GrudgeLap-Portable-0.91.0-part1.zip")]
    public async Task Finds_every_file_of_a_release_in_parts_on_both_routes(string firstZip)
    {
        foreach (var manifest in new[] { true, false })
        {
            await using var server = new FakeGitHub();
            var release = ReleaseInParts(server, manifest, firstZip);

            var found = await Feed(server).FindLatestAsync(Within(20));

            Assert.Equal(manifest ? "update.json" : "api", found.Source);
            Assert.Equal(["GrudgeLap-Setup-0.91.0.exe", "GrudgeLap-Data-0.91.0.ucas"], found.FilesFor(installedCopy: true).Select(f => f.Name));
            Assert.Null(found.Portable);
            Assert.Equal([firstZip, "GrudgeLap-Portable-0.91.0-part2.zip"], found.FilesFor(installedCopy: false).Select(f => f.Name));
            foreach (var file in found.FilesFor(installedCopy: true).Concat(found.FilesFor(installedCopy: false)))
            {
                Assert.Equal(server.Download(release, file.Name), file.Url);
                Assert.Equal(release.Assets[file.Name].Content.Length, file.Size);
                Assert.Equal(FakeGitHub.Sha(release.Assets[file.Name].Content), file.Sha256);
            }
        }
    }

    [Fact]
    public async Task Takes_a_portable_game_in_parts_from_the_API_only_when_every_part_is_there_and_can_be_checked()
    {
        const string first = "GrudgeLap-Portable-0.91.0.zip", second = "GrudgeLap-Portable-0.91.0-part2.zip", third = "GrudgeLap-Portable-0.91.0-part3.zip";
        async Task<UpdateRelease> FindAsync(Action<FakeRelease> change)
        {
            await using var server = new FakeGitHub();
            change(ReleaseInParts(server, manifest: false));
            var found = await Feed(server).FindLatestAsync(Within(20));
            Assert.Equal("api", found.Source);
            // The installer's package is not touched by any of it.
            Assert.Equal(2, found.FilesFor(installedCopy: true).Count);
            return found;
        }
        void NoChecksum(FakeRelease release, string name)
        {
            release.Assets[name].PublishDigest = false;
            release.Assets.Remove(name + ".sha256");
        }

        // The first zip goes by the name of a whole one: alone, it must not be taken for the game.
        Assert.Empty((await FindAsync(r => r.Assets[second].Uploading = true)).FilesFor(installedCopy: false));
        Assert.Empty((await FindAsync(r => NoChecksum(r, second))).FilesFor(installedCopy: false));
        Assert.Empty((await FindAsync(r => NoChecksum(r, first))).FilesFor(installedCopy: false));
        Assert.Empty((await FindAsync(r => r.Assets.Remove(first))).FilesFor(installedCopy: false));
        Assert.Empty((await FindAsync(r =>
        {
            r.Add(third, [3]);
            r.Assets.Remove(second);
        })).FilesFor(installedCopy: false));
        Assert.Equal([first, second, third], (await FindAsync(r => r.Add(third, [3]))).FilesFor(installedCopy: false).Select(f => f.Name));
        // A part without GitHub's digest is checked by its .sha256 file, as a whole package is.
        var bySha = await FindAsync(r => r.Assets[second].PublishDigest = false);
        Assert.Null(bySha.PortableParts[1].Sha256);
        Assert.EndsWith(second + ".sha256", bySha.PortableParts[1].ShaUrl!.AbsoluteUri);
        // Other files with a part's name in theirs change nothing.
        Assert.Equal(2, (await FindAsync(r => r.Add("GrudgeLap-Portable-0.91.0-part2-symbols.zip", [4]))).PortableParts.Count);
    }

    [Fact]
    public async Task Leaves_a_second_file_the_API_has_no_checksum_for_to_the_installer()
    {
        await using var server = new FakeGitHub();
        var release = ReleaseInParts(server, manifest: false);
        release.Assets["GrudgeLap-Data-0.91.0.ucas"].PublishDigest = false;
        release.Assets.Remove("GrudgeLap-Data-0.91.0.ucas.sha256");

        var found = await Feed(server).FindLatestAsync(Within(20));

        Assert.Equal("api", found.Source);
        Assert.Equal(["GrudgeLap-Setup-0.91.0.exe"], found.FilesFor(installedCopy: true).Select(f => f.Name));
        // A second file without an installer is no package.
        release.Assets.Remove("GrudgeLap-Setup-0.91.0.exe");
        Assert.Empty((await Feed(server).FindLatestAsync(Within(20))).FilesFor(installedCopy: true));
    }

    [Fact]
    public async Task Takes_no_part_for_the_whole_game_when_only_the_tag_is_known()
    {
        await using var server = new FakeGitHub();
        var release = ReleaseInParts(server, manifest: false);
        server.ApiRateLimited = true;

        var found = await Feed(server).FindLatestAsync(Within(20));

        // The first zip has the name and the checksum file of a whole one; that there is a second tells them apart. The
        // installer goes alone and fetches its second file itself.
        Assert.Equal("redirect", found.Source);
        Assert.Equal(["GrudgeLap-Setup-0.91.0.exe"], found.FilesFor(installedCopy: true).Select(f => f.Name));
        Assert.Empty(found.FilesFor(installedCopy: false));
        // Asking whether the second part is there fetched nothing of it.
        Assert.Equal(0, release.Assets["GrudgeLap-Portable-0.91.0-part2.zip"].Requests);

        // Nor when the answer to that question is neither yes nor no.
        release.Assets["GrudgeLap-Portable-0.91.0-part2.zip"].FailWith = 503;
        var unknown = await Feed(server).FindLatestAsync(Within(20));
        Assert.Equal("redirect", unknown.Source);
        Assert.NotNull(unknown.Setup);
        Assert.Empty(unknown.FilesFor(installedCopy: false));
    }

    [Fact]
    public void Refuses_an_update_json_that_names_unsafe_files()
    {
        var endpoints = UpdateEndpoints.GitHub("korayorhun", "GrudgeLap");
        var json = """{"version":"0.77.0","tag":"v0.77.0","setup":{"name":"..\\GrudgeLap.exe","size":5,"sha256":"aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"}}""";

        var error = Assert.Throws<UpdateException>(() => UpdateFeed.ParseManifest(Encoding.UTF8.GetBytes(json), endpoints));

        Assert.Equal(UpdateFailure.BadData, error.Kind);
    }

    [Fact]
    public void Builds_the_github_urls()
    {
        var endpoints = UpdateEndpoints.GitHub("korayorhun", "GrudgeLap");
        Assert.Equal("https://github.com/korayorhun/GrudgeLap/releases/latest/download/update.json", endpoints.LatestManifest.AbsoluteUri);
        Assert.Equal("https://github.com/korayorhun/GrudgeLap/releases/download/v0.77.0/GrudgeLap-Setup-0.77.0.exe", endpoints.Download("v0.77.0", "GrudgeLap-Setup-0.77.0.exe").AbsoluteUri);
        Assert.Equal("https://api.github.com/repos/korayorhun/GrudgeLap/releases/latest", endpoints.ApiLatest.AbsoluteUri);
        Assert.Equal("v0.76.0", UpdateFeed.TagFromManifestRedirect([new Uri("https://github.com/korayorhun/GrudgeLap/releases/download/v0.76.0/update.json")]));
    }
}
