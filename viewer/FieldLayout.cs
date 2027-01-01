using System.Text.Json;
using static FlatRow;

// ScenarioMode and EventContentStage use different meanings for a field date.
// The former runs between replay groups, the latter unlocks a story stage.
static class FieldLayout
{
    const int Field = 29;
    public static IEnumerable<FlatRow> Gates() => Rows("EventContentStage")
        .Where(r => r.Id(4) == 1 && r.Id(13) == Field && r.Id(14) > 0);

    public static Dictionary<long, string> Embedded() => Rows("ScenarioMode")
        .Where(r => r.Id(20) > 0)
        .ToDictionary(r => (long)r.Id(20), r => $"m{r.Id(1)}");

    public static void Refresh()
    {
        var library = JsonSerializer.Deserialize<Episode[]>(File.ReadAllText("Assets/library.json"),
            new JsonSerializerOptions(JsonSerializerDefaults.Web))!;
        Write(library);
    }

    public static void Write(IEnumerable<Episode> library)
    {
        var episodes = library.ToDictionary(e => e.Id);
        var scenes = episodes.Values.Where(e => e.Groups.Length == 1 && e.Id == $"x{e.Groups[0]}")
            .Select(e => e.Groups[0]).Order().ToArray();
        var labels = new HashSet<string>();
        if (File.Exists("Assets/scenes/ui-labels.json"))
        {
            using var doc = JsonDocument.Parse(File.ReadAllText("Assets/scenes/ui-labels.json"));
            if (doc.RootElement.TryGetProperty("en", out var en))
                foreach (var prop in en.EnumerateObject()) labels.Add(prop.Name);
        }
        const string subPath = "Assets/scenes/field-subquests.json";
        var subquests = File.Exists(subPath)
            ? JsonSerializer.Deserialize<HashSet<long>>(File.ReadAllText(subPath))! : [];
        // Check only playable objectives. Some localized quests have no replay,
        // and descriptions and date headings are optional.
        var objectives = new SortedSet<string>();
        void CheckGroups(IEnumerable<long> groups, int divisor)
        {
            foreach (var group in groups) objectives.Add($"field.{group / divisor}");
        }

        var missions = new List<object>();
        var merges = new List<object>();
        foreach (var (date, parent) in Embedded())
        {
            if (!episodes.TryGetValue(parent, out var ep) || ep.Groups.Length != 2) continue;
            var groups = scenes.Where(g => g / 10000 == date && g > ep.Groups[0] && g < ep.Groups[1]).ToArray();
            CheckGroups(groups, 100);
            if (groups.Length > 0) missions.Add(new { parent, groups, divisor = 100 });
        }

        foreach (var series in Gates().GroupBy(r => r.Id(14) / 100))
        {
            // Reruns can repeat a gate. Resolve its target by scene group in the original event.
            var story = episodes.Values.Where(e => e.Id.StartsWith($"e{series.Key}-")).ToList();
            if (story.Count == 0) continue;
            var targets = new SortedDictionary<long, int>();
            foreach (var gate in series)
            {
                var front = gate.Ids(22).ToArray();
                var back = gate.Ids(23).ToArray();
                int target = story.FindIndex(e => e.Groups.Intersect(front.Length > 0 ? front : back).Any());
                if (target < 0 || !targets.TryAdd(gate.Id(14), target)) continue;
                // Only combine a separate movie-only replay from this same stage.
                if (front.Length == 0 || back.Length != 1 || target + 1 >= story.Count) continue;
                var tail = story[target + 1];
                if (!tail.Groups.SequenceEqual(back)) continue;
                using var clip = JsonDocument.Parse(File.ReadAllText($"Assets/scenes/{back[0]}.json"));
                var rows = clip.RootElement.EnumerateArray().ToArray();
                if (rows.Any(s => s.TryGetProperty("video", out _)) && !rows.Any(s => s.TryGetProperty("text", out _)))
                    merges.Add(new { parent = story[target].Id, tail = tail.Id });
            }
            if (targets.Count == 0) continue;
            foreach (var batch in scenes.Where(g => g / 100000000 == series.Key).GroupBy(g => g / 1000000))
            {
                var date = batch.Key;
                bool gated = targets.TryGetValue(date, out var index);
                if (!gated && date <= targets.Keys.Last()) continue; // ambiguous: keep the original rows
                var anchor = story[gated ? Math.Max(0, index - 1) : targets.Values.Last()];
                var heading = labels.Contains($"date.{date}") ? $"date.{date}" : null;
                // Older imports only have the label map, newer imports identify side quests by asset.
                var chapter = !gated && (batch.Any(g => subquests.Contains(g / 1000)) ||
                    (heading != null && batch.Any(g => labels.Contains($"field.{g / 1000}"))));
                if (chapter)
                {
                    // A second label with suffix "a" identifies an introductory interaction
                    // sharing a prefix with the following quest.
                    int n = 0;
                    foreach (var quest in batch.GroupBy(g => g / 1000))
                    {
                        string key = quest.Key.ToString();
                        bool split = labels.Contains($"field.{key}a") && quest.Count() > 1;
                        void Side(string id, IEnumerable<long> groups) => missions.Add(new {
                            parent = anchor.Id, id, groups, number = ++n, heading, headingKey = date, side = true
                        });
                        objectives.Add($"field.{key}");
                        if (split) Side(key + "a", quest.Take(1));
                        Side(key, quest.Skip(split ? 1 : 0));
                    }
                }
                else
                {
                    CheckGroups(batch, 100000);
                    missions.Add(new { parent = anchor.Id, id = date.ToString(), number = date % 100 + 1,
                        groups = batch.ToArray(), divisor = 100000, heading, before = gated && index == 0 });
                }
            }
        }
        objectives.ExceptWith(labels);
        if (objectives.Count > 0)
            Console.Error.WriteLine($"Warning: missing Field Mission titles in ui-labels.json: {string.Join(", ", objectives)}");
        const string path = "Assets/scenes/field-layout.json";
        File.WriteAllText(path + ".tmp", JsonSerializer.Serialize(new { missions, merges }));
        File.Move(path + ".tmp", path, true);
        Console.WriteLine($"Field missions: {missions.Count}, combined movies: {merges.Count}");
    }
}
