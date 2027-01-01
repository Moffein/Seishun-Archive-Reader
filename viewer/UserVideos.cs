using System.Text.RegularExpressions;

sealed class UserVideos
{
    readonly string directory = Path.GetFullPath("UserAssets/EpisodeVideos");
    readonly Dictionary<string, string> folders;

    public UserVideos(string battles, string cutscenes)
    {
        folders = new()
        {
            ["battlevideos"] = battles, ["cutscenes"] = cutscenes,
            ["episodevideos/before"] = Path.Combine(directory, "Before"),
            ["episodevideos/after"] = Path.Combine(directory, "After")
        };
        foreach (var folder in folders.Values)
            try { Directory.CreateDirectory(folder); }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException)
            { Console.Error.WriteLine(e.Message); }
    }

    public static IEnumerable<string> Files(string folder) =>
        Directory.Exists(folder) ? Directory.EnumerateFiles(folder)
            .Where(f => Path.GetExtension(f).ToLowerInvariant() is ".webm" or ".mp4") : [];

    // Resolve each request afresh so a new recording is available immediately.
    public bool Resolve(string path, out string file)
    {
        file = "";
        int slash = path.LastIndexOf('/');
        if (slash <= 1 || !folders.TryGetValue(path[1..slash], out var folder)) return false;
        string id = path[(slash + 1)..];
        if (!Regex.IsMatch(id, @"\A[a-zA-Z0-9_-]+\z")) return false;
        file = Files(folder).Where(f => Path.GetFileNameWithoutExtension(f).Equals(id, StringComparison.OrdinalIgnoreCase))
            .OrderByDescending(f => Path.GetExtension(f), StringComparer.OrdinalIgnoreCase)
            .ThenBy(f => f, StringComparer.Ordinal).FirstOrDefault() ?? "";
        return true;
    }

    // Run once at startup, including in LAN mode. No browser writes to the host.
    public static void RefreshGuides(string assets)
    {
        var local = OperatingSystem.IsWindows() ? ".tools/node-win-x64/node.exe" : ".tools/node-linux-x64/bin/node";
        try
        {
            var start = new System.Diagnostics.ProcessStartInfo(File.Exists(local) ? Path.GetFullPath(local) : "node")
            {
                UseShellExecute = false, CreateNoWindow = true,
                ArgumentList = { Path.Combine(AppContext.BaseDirectory, "StoryIndex.cjs"), "videos", assets, "UserAssets" }
            };
            using var process = System.Diagnostics.Process.Start(start);
            process?.WaitForExit();
            if (process?.ExitCode != 0) Console.Error.WriteLine("Video guide generation failed.");
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or System.ComponentModel.Win32Exception)
        { Console.Error.WriteLine($"Could not update video guides: {e.Message}"); }
    }
}
