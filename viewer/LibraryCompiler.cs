using System.Text.Json;
using System.Text.Json.Serialization;
using System.Text.RegularExpressions;
using static FlatRow;

sealed partial class LibraryCompiler(int locale = 4, HashSet<string>? assets = null)
{
    const string Scenes = "Assets/scenes";
    readonly Dictionary<int, string> local = Rows("Localize").ToDictionary(r => r.Id(1), r => Pick(r.Text(2 + locale), r.Text(6)));
    readonly Dictionary<int, string> names = Rows("LocalizeEtc").ToDictionary(r => r.Id(1), r => Pick(r.Text(2 + 2 * locale), r.Text(10)));
    readonly Dictionary<int, Actor> actors = [];
    readonly Dictionary<int, string> emotes = [];
    readonly Dictionary<long, string> titles = [];
    readonly Dictionary<int, string> backgrounds = [];
    readonly Dictionary<int, Song> music = [];
    readonly Dictionary<int, string> animations = [];
    readonly Dictionary<int, Fade> fades = [];
    readonly Dictionary<int, string[]> weathers = [];
    readonly HashSet<long> available = [], linked = [];
    readonly List<Episode> library = [];
    readonly HashSet<string> files = assets ?? Directory.EnumerateFiles("Assets", "*", SearchOption.AllDirectories)
        .Select(p => p.Replace('\\', '/')[7..]).ToHashSet();
    static readonly JsonSerializerOptions Options = new(JsonSerializerDefaults.Web)
    { DefaultIgnoreCondition = JsonIgnoreCondition.WhenWritingDefault };
    static void Write(string file, object value) => File.WriteAllText(file, JsonSerializer.Serialize(value, Options));
    static string Leaf(string path) => Path.GetFileName(path).ToLowerInvariant();
    string Loc(string key) => local.GetValueOrDefault(Hash(key), "");
    static string Pick(params string?[] values) => values.FirstOrDefault(x => !string.IsNullOrWhiteSpace(x)) ?? "";
    string Asset(string folder, string name, string ext) => files.Contains($"{folder}/{name}.{ext}") ? $"{name}.{ext}" : "";
    string Cover(string key) => Asset("covers", key.ToLowerInvariant(), "webp");

    void LoadResources()
    {
        foreach (var r in Rows("ScenarioCharacterName"))
        {
            string model = Leaf(r.Text(14)).Replace("characterspine_", "");
            var alternatives = new[] { model, Regex.Replace(model, @"(nd|_npc|_mask)$", ""), r.Text(11).ToLowerInvariant() };
            var sprite = alternatives.Select(x => x.EndsWith("spr") ? x : x + "_spr").FirstOrDefault(x => files.Contains($"cast/{x}.json")) ?? "";
            actorText[r.Id(1)] = r;
            actors[r.Id(1)] = new(r.Text(11), r.Text(12), sprite, r.Id(13) == 1);
        }
        foreach (var r in Rows("ScenarioBGName"))
        {
            var key = Leaf(r.Text(3));
            var image = Pick(Asset("images", key + "_en", "jpg"), Asset("images", key, "jpg"));
            if (key.StartsWith("spinebg_lobby"))
            {
                var name = Regex.Replace(key[13..], @"_(gl|teen)$", "");
                image = Asset("images", name + "_home", "webp");
            }
            else if (key.StartsWith("spinebg_sc"))
            {
                var name = key[8..];
                if (name.StartsWith("sc12000_01_")) name = "sc12000_01";
                image = Asset("images", name, "webp");
            }
            if (image != "") backgrounds[r.Id(1)] = image;
            // Animated backgrounds share one still; the animation name tells them apart.
            if (key.StartsWith("spinebg_")) animations[r.Id(1)] = r.Text(6);
        }
        // The table also lists kinds that only its own test stories use, which are not drawn.
        foreach (var r in Rows("ScenarioTransition"))
            if (r.Text(2) is var kind && kind is "fade" or "fade_white" or "bgoverlap" or "1" or "2")
                fades[r.Id(1)] = new(kind == "fade_white", kind == "bgoverlap", r.Id(3), r.Id(6),
                    kind == "1" ? 1 : kind == "2" ? -1 : null);
        // Rows that hold numbers instead of names move the camera of old test scenes.
        if (File.Exists(".import/ScenarioBGEffect.bin"))
            foreach (var r in Rows("ScenarioBGEffect"))
                weathers[r.Id(1)] = [.. new[] { r.Text(2), r.Text(3) }.Where(n => n != "").Select(n => n.ToLowerInvariant())];
        if (File.Exists(".import/ScenarioCharacterEmotion.bin"))
            foreach (var r in Rows("ScenarioCharacterEmotion"))
                emotes[r.Id(2)] = r.Text(1).ToLowerInvariant();
        foreach (var r in Rows("BGM"))
        {
            string file = Asset("music", Leaf(r.String(3, 0)), "ogg"), korean = Asset("music", Leaf(r.String(3, 1)), "ogg");
            music[r.Id(1)] = new(file, korean == "" ? null : korean);
        }
        // Songs with a track of their own for each language: 1 the one scripts name, 2 Korean, 6 English.
        if (File.Exists(".import/BGM_Global.bin"))
            foreach (var r in Rows("BGM_Global"))
                if (music.GetValueOrDefault(r.Id(6))?.File is { Length: > 0 } english)
                    music[r.Id(1)] = new(english, music.GetValueOrDefault(r.Id(2))?.File);
    }

    public void Translations(string folder)
    {
        LoadResources();
        CompileScripts(folder);
        WriteTranslations(folder);
    }

    public void Compile()
    {
        LoadResources();
        Write("Assets/ui.json", new { studentSearch = StudentSearch("en") });
        CompileScripts();
        WriteTranslations(Scenes);
        BuildLibrary();
        BattleIndex.Write(library, Options);
        FieldLayout.Write(library);
        foreach (var g in library.GroupBy(e => e.Category)) Console.WriteLine($"{g.Key} · {g.Count()}");
        Console.WriteLine($"{available.Count} scenes · {actors.Count} speaker entries · {backgrounds.Count} background entries");
    }
}
