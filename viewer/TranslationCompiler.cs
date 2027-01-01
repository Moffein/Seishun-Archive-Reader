using static FlatRow;

sealed partial class LibraryCompiler
{
    // Keep one overlay per scene, keyed by the original step index. Never
    // recompile branching or camera commands from translated dialogue.
    static readonly string[] Languages = ["ko", "ja", "th", "zh-TW"];
    readonly Dictionary<int, FlatRow> actorText = [];

    readonly Dictionary<long, string>[] translatedTitles = Languages.Select(_ => new Dictionary<long, string>()).ToArray();

    object?[] Translate(long group, ScenarioText source, Step step)
    {
        var actor = source.ActorId is int id ? actorText.GetValueOrDefault(id) : null;
        var caption = source.Caption;
        var variants = new object?[Languages.Length];
        for (int i = 0; i < variants.Length; ++i)
        {
            var raw = source.Read(i);
            var text = Clean(raw);
            if (step.Question) text = QuestionText(text);
            if (text == "" || text.StartsWith("#clearSt", StringComparison.OrdinalIgnoreCase)
                || step.Type == "continued" || !Markers(text).SequenceEqual(Markers(step.Text!))) continue;
            string? name = step.Name == null ? null : actor?.Text(3 + 2 * i);
            string? club = step.Club == null ? null : actor?.Text(4 + 2 * i);
            var timed = caption == null || step.Timed == null ? null : Timing(caption, raw);
            if (step.Type == "title") translatedTitles[i].TryAdd(group, TitleText(text));
            variants[i] = new { text, name, club, timed };
        }
        return variants;
    }

    static readonly Dictionary<string, int> LibraryLabelIds = new()
    {
        [Categories.MainStory] = Hash("UIPOPUP_PAUSE_TEXT_STORY"),
        [Categories.Events] = Hash("Replay_Event_Title"),
        [Categories.GroupStories] = Hash("ScenarioModeTypes_Sub"),
        [Categories.MiniStories] = Hash("ScenarioModeTypes_Mini"),
        [Categories.TaskStories] = Hash("Replay_Work_Title"),
        [Categories.MomoTalk] = Hash("UI_LOBBY_LEFT_MOMOTALK"),
        ["Chapter {0}"] = Hash("ScenarioModeChapterNumber"),
        ["Episode {0}"] = Hash("ScenarioModeEpisodeNumber"),
        ["Messages"] = Hash("UI_ClanLobby_TabTitle_Chatting"),
        ["Stories"] = Hash("UI_FormationPreset_RecentTab_Scenario"),
        ["Restart"] = Hash("UI_PAUSE_BUTTON_INGAMERETRY"),
        ["Relationship Event"] = Hash("Messanger_FavorEvent_Title"),
        ["To {0}'s Relationship Story"] = Hash("Messanger_FavorEvent_Button"),
        ["Next"] = Hash("SCENARIO_NEXTEPISODE_TITLE_TEXT"),
        ["Replay"] = Hash("POPUP_TUTORIAL_FIN_BUTTON_REPLAY"),
        ["IN PROGRESS"] = Hash("TimeAttackDungeon_PlayRecord_OnGoing"),
    };

    Dictionary<string, string?> LibraryLabels(string language)
    {
        var labels = new Dictionary<string, string?>();
        foreach (var (name, id) in LibraryLabelIds)
        {
            labels[name] = local.GetValueOrDefault(id);
            if (string.IsNullOrWhiteSpace(labels[name]))
                Console.Error.WriteLine($"Warning: missing localization for {name} (ID {id}) in {language}");
        }
        return labels;
    }

    static string? StudentSearch(string language)
    {
        const string path = "Assets/scenes/ui-labels.json";
        if (!File.Exists(path)) return null;
        using var catalog = System.Text.Json.JsonDocument.Parse(File.ReadAllBytes(path));
        return catalog.RootElement.TryGetProperty(language, out var labels)
            && labels.TryGetProperty("Enter Student Name", out var text) ? text.GetString() : null;
    }

    void WriteTranslations(string folder)
    {
        MessageTranslations(folder);
        // Reuse the same table joins as the English library. Only display fields
        // are exported, so translated names cannot change shelf or progress keys.
        for (int i = 0; i < Languages.Length; i++)
        {
            var translated = new LibraryCompiler(i, files);
            translated.available.UnionWith(available);
            foreach (var (id, title) in titles)
                translated.titles[id] = translatedTitles[i].GetValueOrDefault(id, title);
            translated.BuildLibrary();
            var entries = translated.library.ToDictionary(e => e.Id, e => new
            {
                e.Book, e.Chapter, e.Title, e.VolumeDescription, e.ChapterDescription, e.MomoStatus, e.Birthday
            });
            Write($"{folder}/library-{Languages[i]}.json", new
            {
                entries, studentSearch = StudentSearch(Languages[i]),
                labels = translated.LibraryLabels(Languages[i])
            });
        }
        Write($"{folder}/languages.json", Languages);
    }
}
