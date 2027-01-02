using System.Diagnostics;
using System.Security.Cryptography;
using System.Text.Json;
using System.Text.RegularExpressions;

static class FanCache
{
    public static bool Matches(string assets, string id, FanScene scene)
    {
        try
        {
            using var stream = File.OpenRead(Path.Combine(assets, "scenes", id + ".json"));
            return Convert.ToHexString(SHA256.HashData(stream)) == scene.Digest;
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
            return false;
        }
    }

    public static void Refresh()
    {
        const string root = "UserAssets/Translations";
        try
        {
            bool sources = Directory.Exists($"{root}/Packs") && Directory.EnumerateDirectories($"{root}/Packs").Any();
            bool imports = Directory.Exists($"{root}/Imports") && Directory.EnumerateFiles($"{root}/Imports", "*",
                new EnumerationOptions { RecurseSubdirectories = true })
                .Any(path => path.EndsWith(".db", StringComparison.OrdinalIgnoreCase)
                    || Path.GetFileName(path) is "patch_data.json.gz" or "ScenarioScript.json"
                    || Regex.IsMatch(path.Replace('\\', '/'), @"/TL-TEXT(?:-[a-z0-9_-]+)?/ScenarioScript/", RegexOptions.IgnoreCase));
            bool pending = Directory.Exists($"{root}/.pending") && Directory.EnumerateFiles($"{root}/.pending", "*.json").Any();
            if (!pending && !sources && !imports && !(Directory.Exists($"{root}/Cache") && Directory.EnumerateFiles($"{root}/Cache", "*.json").Any())) return;
            var python = OperatingSystem.IsWindows() ? ".venv/Scripts/python.exe" : ".venv/bin/python";
            var start = new ProcessStartInfo(Path.GetFullPath(python))
            {
                UseShellExecute = false,
                ArgumentList = { "-B", "import/translation_packs.py", "--changed" }
            };
            using var process = Process.Start(start);
            process?.WaitForExit();
            if (process?.ExitCode != 0)
                Console.Error.WriteLine("Some fan translations could not be refreshed. Checking cached translations against the current assets.");
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException or System.ComponentModel.Win32Exception)
        {
            Console.Error.WriteLine($"Cannot check fan translations: {error.Message}");
        }
    }

    // Use the installed input list, never paths from a translation cache.
    static Dictionary<string, string?>? LibraryInputs(string assets)
    {
        try
        {
            var result = new Dictionary<string, string?>();
            foreach (string name in File.ReadLines("import/fan-library-inputs.txt"))
            {
                string path = name.StartsWith("Assets/", StringComparison.Ordinal)
                    ? Path.Combine(assets, name["Assets/".Length..]) : name;
                try
                {
                    using var stream = File.OpenRead(path);
                    result[name] = Convert.ToHexString(SHA256.HashData(stream));
                }
                catch (Exception error) when (error is FileNotFoundException or DirectoryNotFoundException)
                {
                    result[name] = null;
                }
            }
            return result.GetValueOrDefault("Assets/library.json") != null ? result : null;
        }
        catch (Exception error) when (error is IOException or UnauthorizedAccessException)
        {
            Console.Error.WriteLine($"Cannot verify fan library data: {error.Message}");
            return null;
        }
    }

    public static Dictionary<string, FanPack> Load(string assets)
    {
        var packs = new Dictionary<string, FanPack>();
        const string root = "UserAssets/Translations";
        if (!Directory.Exists($"{root}/Cache")) return packs;
        var inputs = new Lazy<Dictionary<string, string?>?>(() => LibraryInputs(assets));
        // Linux lists files in no particular order. This one is the order of the menu.
        foreach (var file in Directory.EnumerateFiles($"{root}/Cache", "*.json").Order(StringComparer.Ordinal))
        {
            try
            {
                // Python may have been unable to roll back a locked file. Never load a mixed release.
                if (File.Exists($"{root}/.pending/{Path.GetFileName(file)}")) continue;
                var pack = JsonSerializer.Deserialize<FanPack>(File.ReadAllBytes(file), JsonSerializerOptions.Web);
                if (pack?.Id == null || !Regex.IsMatch(pack.Id, @"\A[a-z0-9][a-z0-9_-]{0,63}\z")
                    || Path.GetFileNameWithoutExtension(file) != pack.Id || pack.Scenes == null
                    || string.IsNullOrWhiteSpace(pack.Name) || pack.Fallback is not ("en" or "ja" or "ko" or "th" or "zh-TW")
                    || !File.Exists($"{root}/Packs/{pack.Id}/manifest.json")) continue;
                if (pack.LibrarySignature is not { } saved || inputs.Value is not { } current
                    || saved.Count != current.Count
                    || current.Any(pair => !saved.TryGetValue(pair.Key, out var hash) || hash != pair.Value))
                {
                    Console.Error.WriteLine($"Ignoring unverified library translations for {pack.Id}. Using official text.");
                    // Dialogue and chats have independent per-file digest checks.
                    pack = pack with { Entries = null, Labels = null, Items = null, Students = null };
                }
                packs.Add(pack.Id, pack);
            }
            catch (Exception error) when (error is IOException or JsonException or UnauthorizedAccessException)
            {
                Console.Error.WriteLine($"Ignoring translation cache {file}: {error.Message}");
            }
        }
        return packs;
    }
}
