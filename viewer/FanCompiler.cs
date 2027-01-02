using System.Security.Cryptography;
using System.Text.Json;
using System.Text.RegularExpressions;
using static FlatRow;

sealed partial class LibraryCompiler
{
    static readonly Regex CaptionHeader = new(
        @"^\s*#st[mr]?;\[-?\d+,-?\d+\];(?:smooth|instant|serial);\d+;", RegexOptions.IgnoreCase);
    // Match the prefix even when the value is malformed, so validation rejects the row.
    static readonly Regex FanWait = new(@"\[wa:(?:([0-9]+)\])?", RegexOptions.IgnoreCase);
    static readonly Regex ScriptCommand = new(
        @"^\s*#(?:[a-z][a-z0-9_]*\s*;|(?:clearSt|continued|ending|hidemenu|showmenu|wait|timelineNS?)\s*$)",
        RegexOptions.IgnoreCase);

    // Layout comes from the installed scene. Keep the translated body intact,
    // including its own pauses or the deliberate absence of any pauses.
    static string FanCaption(string current, string replacement) =>
        CaptionHeader.Match(current).Value.TrimStart() + CaptionHeader.Replace(replacement, "");

    static string RepairChoicePrefix(string original, string text)
    {
        // Some exports prepend a second copy of the first marker and opening quote.
        var first = ChoiceMarker.Match(text);
        if (!first.Success || first.Index != 0 || !ChoiceMarker.IsMatch(original)) return text;
        var next = first.NextMatch();
        if (!next.Success || !first.Value.Equals(next.Value, StringComparison.OrdinalIgnoreCase)
            || !Regex.IsMatch(text[first.Length..next.Index], @"^[\s\p{Pi}\p{Ps}""']*$")) return text;
        return Markers(text).Count() == Markers(original).Count() + 1 ? text[next.Index..] : text;
    }

    static bool CompatibleChoices(string original, string text)
    {
        var expected = Markers(original).ToArray();
        var actual = Markers(text).ToArray();
        if (expected.SequenceEqual(actual)) return true;
        // Only uniquely numbered choices can move. Keep each label with its supplied ID.
        return expected.Length == actual.Length
            && expected.All(m => Regex.IsMatch(m, @"^\[[na]?s[1-9][0-9]*\]$"))
            && expected.Select(m => Regex.Match(m, "[0-9]+").Value).Distinct().Count() == expected.Length
            && expected.Order().SequenceEqual(actual.Order());
    }

    // Only ordinary player prompts can borrow an existing branch. Never
    // manufacture choices on narration, answer loops or quiz questions.
    static string? AdaptChoices(string original, string text)
    {
        if (!Regex.IsMatch(original, @"^\[n?s\d*\]", RegexOptions.IgnoreCase)
            || text.Length == 0 || ScriptCommand.IsMatch(text)) return null;
        var expected = Markers(original).ToArray();
        var actual = Markers(text).ToArray();
        if (actual.Length == expected.Length || expected.Concat(actual).Any(m => m.StartsWith("[as")))
            return null;
        if (actual.Length == 0) return expected[0] + text;
        if (ChoiceMarker.Match(text).Index != 0) return null;

        // [s] and [ns] carry the same numeric destination. Emit the installed
        // marker for each recognized ID, otherwise the first in display order.
        static string Id(string marker) => Regex.Match(marker, "[0-9]+").Value;
        var byId = expected.GroupBy(Id).ToDictionary(g => g.Key, g => g.First());
        return ChoiceMarker.Replace(text, m => byId.GetValueOrDefault(Id(m.Value), expected[0]));
    }

    static bool CompatibleFanText(string original, string text, string raw, string? japanese = null,
        bool adapted = false)
    {
        if (text.Length == 0 || ScriptCommand.IsMatch(CaptionHeader.Replace(original, ""))
            || ScriptCommand.IsMatch(CaptionHeader.Replace(text, ""))) return false;
        if (!adapted && !CompatibleChoices(original, text)) return false;
        const string choice = @"^\s*\[n?s\d*\]";
        if (Regex.IsMatch(text, choice, RegexOptions.IgnoreCase)
            != Regex.IsMatch(original, choice, RegexOptions.IgnoreCase)) return false;
        if (Regex.IsMatch(text, @"\[[na]?s\d*\]\s*(?:\[[na]?s\d*\]|$)", RegexOptions.IgnoreCase)) return false;
        foreach (Match pause in FanWait.Matches(raw))
            if (!int.TryParse(pause.Groups[1].Value, out var ms) || ms > 60000) return false;
        static int Usernames(string value) => Regex.Count(value, @"\[USERNAME\]", RegexOptions.IgnoreCase);
        // Leaving the player's name out is up to the translator. Only reject names that no source has.
        return Usernames(text) <= Math.Max(Usernames(original), Usernames(japanese ?? ""));
    }

    Dictionary<string, string> FanLabels(FanInput pack, Dictionary<string, int> rejectedLabels)
    {
        var labels = new Dictionary<string, string>();
        if (pack.Labels.Count == 0) return labels;
        void Add(string key, int id)
        {
            if (!pack.Labels.TryGetValue(id, out var text) || string.IsNullOrWhiteSpace(text)
                || !local.TryGetValue(id, out var original) || string.IsNullOrWhiteSpace(original)) return;
            // Only the chapter, episode and invitation templates take one argument.
            // Reject malformed braces, missing arguments and unexpected placeholders.
            string argument = key.Contains("{0}") ? "{0}" : "";
            if (string.Concat(Regex.Matches(text, @"\{\d+\}|[{}]").Select(m => m.Value)) != argument)
            {
                rejectedLabels[key] = id;
                return;
            }
            labels[key] = text;
        }

        foreach (var (key, id) in LibraryLabelIds) Add(key, id);
        foreach (var (key, id) in pack.UiKeys) Add(key, id);
        return labels;
    }

    Dictionary<string, FanEntry> FanLibrary(FanInput pack, Dictionary<long, string> scriptTitles)
    {
        // Reuse the official table joins. Only send differences from the fallback,
        // so a missing field never replaces a translated title with a generic one.
        int index = Array.IndexOf(Languages, pack.Fallback);
        var baseline = new LibraryCompiler(index < 0 ? 4 : index, files);
        var edited = new LibraryCompiler(index < 0 ? 4 : index, files);
        foreach (var file in Directory.EnumerateFiles(Scenes, "*.json"))
            if (long.TryParse(Path.GetFileNameWithoutExtension(file), out var id))
                baseline.available.Add(id);
        edited.available.UnionWith(baseline.available);
        foreach (var (id, title) in titles) baseline.titles[id] = edited.titles[id] = title;
        foreach (var (id, title) in scriptTitles) edited.titles[id] = title;
        foreach (var (id, value) in pack.Labels) if (edited.local.ContainsKey(id)) edited.local[id] = value;
        foreach (var (id, value) in pack.Names) if (edited.names.ContainsKey(id)) edited.names[id] = value;
        edited.studentOverrides = pack;
        baseline.BuildLibrary(preview: true);
        edited.BuildLibrary(preview: true);
        var originals = baseline.library.ToDictionary(item => item.Id);
        var entries = new Dictionary<string, FanEntry>();
        foreach (var item in edited.library)
        {
            if (!originals.TryGetValue(item.Id, out var original)) continue;
            string? title = item.Title == original.Title ? null : item.Title;
            if (title == null && item.Groups.Length > 0 && scriptTitles.TryGetValue(item.Groups[0], out var script)
                && titles.GetValueOrDefault(item.Groups[0]) == original.Title && script != original.Title) title = script;
            var entry = new FanEntry(item.Book == original.Book ? null : item.Book,
                item.Chapter == original.Chapter ? null : item.Chapter, title,
                item.MomoStatus == original.MomoStatus ? null : item.MomoStatus,
                item.VolumeDescription == original.VolumeDescription ? null : item.VolumeDescription,
                item.ChapterDescription == original.ChapterDescription ? null : item.ChapterDescription);
            if (entry.Book != null || entry.Chapter != null || entry.Title != null || entry.MomoStatus != null
                || entry.VolumeDescription != null || entry.ChapterDescription != null)
                entries[item.Id] = entry;
        }
        return entries;
    }

    // Hash the exact bytes that passed validation, even if the file is replaced later.
    static FanScene VerifiedScene(byte[] installed, Dictionary<int, FanLine> lines) =>
        new(Convert.ToHexString(SHA256.HashData(installed)), lines);

    // Bind line indices to dialogue, speakers, choices and captions. Unrelated
    // visual and sound assets can differ between installations.
    static bool SameLine(Step installed, Step source) =>
        installed != null && installed.Text == source.Text && installed.Type == source.Type
        && installed.Speaker == source.Speaker && installed.Name == source.Name && installed.Club == source.Club
        && installed.Branch == source.Branch && installed.Retry == source.Retry
        && SameCaption(installed.Timed, source.Timed);

    static bool SameCaption(Subtitle? installed, Subtitle? source)
    {
        if (installed == null || source == null) return installed == source;
        return installed.X == source.X && installed.Y == source.Y && installed.Size == source.Size
            && installed.Align == source.Align && installed.Style == source.Style
            && installed.Parts != null && installed.Parts.SequenceEqual(source.Parts)
            && (installed.Log ?? []).SequenceEqual(source.Log ?? []);
    }

    Dictionary<string, FanScene> FanChats(FanInput pack, List<string> rejected)
    {
        var result = new Dictionary<string, FanScene>();
        if (pack.Messages.Count == 0) return result;
        foreach (var chat in Rows("AcademyMessanger").GroupBy(r => r.Id(3)))
        {
            var id = $"t{chat.Key}";
            var path = $"{Scenes}/{id}.json";
            var rows = chat.OrderBy(r => r.Id(2)).ToArray();
            var lines = new Dictionary<int, FanLine>();
            for (int index = 0; index < rows.Length; index++)
            {
                var row = rows[index];
                var key = $"{chat.Key}-{unchecked((uint)row.Id(1))}-{unchecked((uint)row.Id(2))}";
                if (!pack.Messages.TryGetValue(key, out var raw)) continue;
                var text = Clean(raw);
                var original = Clean(row.Text(17));
                if (original.Length == 0 || !CompatibleFanText(original, text, raw))
                {
                    rejected.Add(key);
                    continue;
                }
                lines[index] = new(text, null);
            }
            if (lines.Count == 0) continue;
            // Message indices are meaningful only for the same compiled thread.
            if (!File.Exists(path)) continue;
            var installed = File.ReadAllBytes(path);
            if (!installed.AsSpan().SequenceEqual(
                    JsonSerializer.SerializeToUtf8Bytes(rows.Select(Message), Options)))
            {
                Console.Error.WriteLine($"MomoTalk {id} differs from the current import. Rebuild the library.");
                continue;
            }
            result[id] = VerifiedScene(installed, lines);
        }
        return result;
    }

    // A type-on sequence can spell a name one glyph at a time in Japanese
    // while English already prints whole words. Only discard a complete,
    // ordered match across a word boundary, never an isolated substring.
    static void IgnoreCoveredFragments(List<Step> steps, Dictionary<int, ScenarioText> sources,
        Dictionary<int, string> pending, Dictionary<int, FanLine> overlays)
    {
        var words = new List<string>();
        var fragments = new List<int>();
        void Finish()
        {
            if (words.Count != 2 || fragments.Count < 2) return;
            var parts = fragments.Select(line => pending[line].Trim()).ToArray();
            if (parts.Any(part => !Regex.IsMatch(part, @"^\p{L}+$"))) return;
            for (int split = 1; split < parts.Length; split++)
            {
                var left = string.Concat(parts.Take(split));
                var right = string.Concat(parts.Skip(split));
                const StringComparison comparison = StringComparison.OrdinalIgnoreCase;
                if (!words[1].StartsWith(right, comparison) && !words[1].EndsWith(right, comparison)) continue;
                // Even if the surname differs, the remaining fragments can
                // independently spell the entire second word.
                bool covered = words[0].EndsWith(left, comparison);
                if (!covered && !words[1].Equals(right, comparison)) continue;
                foreach (int line in fragments.Skip(covered ? 0 : split)) pending.Remove(line);
                return;
            }
        }

        void Reset()
        {
            Finish();
            words.Clear();
            fragments.Clear();
        }

        Subtitle? previous = null;
        for (int i = 0; i < steps.Count; i++)
        {
            var step = steps[i];
            if (step.Wait > 0 && step.Type == null && step.Text == null && !step.Clear && step.Branch == 0) continue;
            var caption = step.Timed;
            if (step.Type != "caption" || caption?.Style != "instant" || step.Branch != 0 || step.Clear
                || !sources.TryGetValue(i, out var source) || source.Caption == null)
            {
                Reset();
                previous = null;
                continue;
            }
            if (previous != null && (caption.Y != previous.Y || caption.X <= previous.X || caption.Size != previous.Size))
                Reset();
            previous = caption;
            var text = overlays.GetValueOrDefault(i)?.Text ?? step.Text;
            if (!string.IsNullOrEmpty(text)) words.Add(text.Trim());
            else if (pending.ContainsKey(source.Line) && string.IsNullOrWhiteSpace(source.Read(4))
                && source.Read(1).Trim().Length == 1) fragments.Add(source.Line);
        }
        Finish();
    }

    // Nameplates are keyed by speaker independently of the dialogue translation.
    public void CompileFan(string input, string output)
    {
        var pack = JsonSerializer.Deserialize<FanInput>(File.ReadAllBytes(input), Options)!;
        var requests = pack.Groups;
        var groups = requests.Keys.ToHashSet();
        if (pack.Speakers.Count > 0 || pack.Clubs.Count > 0)
            foreach (var file in Directory.EnumerateFiles(Scenes, "*.json"))
                if (long.TryParse(Path.GetFileNameWithoutExtension(file), out var group)) groups.Add(group);
        var scriptTitles = new Dictionary<long, string>();
        var results = new Dictionary<long, FanScene>();
        var adaptedChoices = new Dictionary<long, List<int>>();
        LoadResources();
        CompileScripts(fan: groups, nonDialogue: (id, line, original) =>
        {
            // Unchanged commands and markup-only rows have no dialogue to overlay.
            if (requests.TryGetValue(id, out var group) && group.TryGetValue(line, out var raw)
                && raw.Trim() == original.Trim() && (ScriptCommand.IsMatch(original) || Clean(original).Length == 0))
                group.Remove(line);
        }, collect: (id, steps, sources) =>
        {
            var path = $"{Scenes}/{id}.json";
            if (!File.Exists(path)) return;
            var bytes = File.ReadAllBytes(path);
            var installed = JsonSerializer.Deserialize<Step[]>(bytes, Options);
            if (installed == null || installed.Length != steps.Count || !installed.Zip(steps, SameLine).All(match => match))
            {
                Console.Error.WriteLine($"Scene {id} differs from the current import. Rebuild the library.");
                return;
            }
            var lines = new Dictionary<int, FanLine>();
            var retries = steps.Select((step, at) => step.Retry > 0 ? at - step.Retry : -1).ToHashSet();
            foreach (var (index, source) in sources)
            {
                var step = steps[index];
                if (string.IsNullOrEmpty(step.Text)) continue;
                string? name = null, club = null;
                if (source.ActorId is int actor)
                {
                    if (step.Name != null) name = pack.Speakers.GetValueOrDefault(actor);
                    if (step.Club != null) club = pack.Clubs.GetValueOrDefault(actor);
                    if (name != null || club != null) lines[index] = new(null, null, name, club);
                }
                if (!requests.TryGetValue(id, out var group) || !group.TryGetValue(source.Line, out var raw)) continue;
                if (step.Timed != null && source.Caption != null)
                    raw = FanCaption(source.Read(4), raw);
                else if (CaptionHeader.IsMatch(raw)) continue;
                var text = Clean(raw);
                if (step.Question) text = QuestionText(text);
                // Translations based on Japanese can address the player on different lines than English.
                var japanese = source.Read(1);
                text = RepairChoicePrefix(step.Text!, text);
                var adapted = step.Question || step.Timed != null || retries.Contains(index)
                    ? null : AdaptChoices(step.Text, text);
                text = adapted ?? text;
                if (step.Type == "continued" || !CompatibleFanText(step.Text, text, raw, japanese, adapted != null)) continue;
                if (adapted != null)
                {
                    if (!adaptedChoices.TryGetValue(id, out var rows)) adaptedChoices[id] = rows = [];
                    rows.Add(source.Line);
                }
                var timed = source.Caption == null || step.Timed == null ? null : Timing(source.Caption, raw);
                if (step.Type == "title") scriptTitles.TryAdd(id, TitleText(text));
                lines[index] = new(text, timed, name, club, adapted != null ? true : null);
                requests[id].Remove(source.Line);
            }
            if (requests.TryGetValue(id, out var pending) && pending.Count > 0)
                IgnoreCoveredFragments(steps, sources, pending, lines);
            if (lines.Count > 0) results[id] = VerifiedScene(bytes, lines);
        });
        var rejectedLabels = new Dictionary<string, int>();
        var rejected = requests.Where(pair => pair.Value.Count > 0)
            .ToDictionary(pair => pair.Key, pair => pair.Value.Keys.ToArray());
        var rejectedMessages = new List<string>();
        var chats = FanChats(pack, rejectedMessages);
        Write(output, new { chats, rejectedMessages, scenes = results, entries = FanLibrary(pack, scriptTitles),
            labels = FanLabels(pack, rejectedLabels), rejectedLabels, rejected, adaptedChoices });
    }
}
