using System.Text.RegularExpressions;
using static FlatRow;

sealed partial class LibraryCompiler
{
    static readonly Regex Markup = new(@"\[(?:/?log(?:=[^\]]+)?|wa:\d+|/?[ib]|-|[0-9a-f]{6,8}|/?color[^\]]*|/?size[^\]]*)\]", RegexOptions.IgnoreCase);
    static string Clean(string s) => Markup.Replace(s, "").Replace("#n", "\n").Replace("\\n", "\n").Trim();

    // Split timed text at pauses and formatting changes.
    static readonly Regex Turn = new(@"\[(?:wa:(\d+)|([0-9a-f]{6}(?:[0-9a-f]{2})?)|(/?[ib])|-)\]", RegexOptions.IgnoreCase);
    // Only the enclosed words belong to the log. Keep the original caption for playback.
    // Without backtracking, a fan translation full of unclosed tags cannot stall the compiler.
    static readonly Regex LogTag = new(@"\[log(?:=([^\]]+))?\](.*?)\[/log\]",
        RegexOptions.IgnoreCase | RegexOptions.Singleline | RegexOptions.NonBacktracking);
    LogEntry[]? ReadLog(string raw)
    {
        if (!raw.Contains("[log", StringComparison.OrdinalIgnoreCase)) return null;
        var entries = new List<LogEntry>();
        foreach (Match tag in LogTag.Matches(raw))
        {
            string key = tag.Groups[1].Value.Trim();
            string? name = null;
            if (key.Length > 0)
            {
                var actor = actors.GetValueOrDefault(Hash(key));
                // Mimori (Swimsuit) has an extra space before ND in the script.
                if (actor == null && key.EndsWith(" ND", StringComparison.Ordinal))
                    actor = actors.GetValueOrDefault(Hash(key[..^3] + "ND"));
                name = Pick(actor?.Name, key);
            }
            entries.Add(new(Clean(tag.Groups[2].Value), name));
        }
        return entries.Count == 0 ? null : [.. entries];
    }

    // Position is "[x,y]" from the centre of the game's canvas, y up.
    Subtitle? Timing(string[] fields, string raw)
    {
        var position = fields.ElementAtOrDefault(1)?.Trim('[', ']').Split(',');
        if (position is not { Length: 2 } || !int.TryParse(position[0], out int x) || !int.TryParse(position[1], out int y))
            return null;
        _ = int.TryParse(fields.ElementAtOrDefault(3), out int size);
        var parts = new List<Part>();
        int from = 0, wait = 0;
        string? colour = null;
        bool bold = false, italic = false;
        void Add(int to)
        {
            var text = Markup.Replace(raw[from..to], "").Replace("#n", "\n").Replace("\\n", "\n");
            if (text != "" || wait > 0) parts.Add(new(wait, text, text == "" ? null : colour, bold, italic));
            wait = 0;
        }
        foreach (Match turn in Turn.Matches(raw))
        {
            // A style boundary must not consume a pause intended for the following text.
            if (turn.Index > from || turn.Groups[1].Success) Add(turn.Index);
            from = turn.Index + turn.Length;
            if (turn.Groups[1].Success) wait = int.Parse(turn.Groups[1].Value);
            else if (turn.Groups[3].Success)
            {
                var tag = turn.Groups[3].Value.ToLowerInvariant();
                if (tag.EndsWith('b')) bold = tag == "b";
                else italic = tag == "i";
            }
            else colour = turn.Groups[2].Success ? "#" + turn.Groups[2].Value.ToLowerInvariant() : null;
        }
        Add(raw.Length);
        var align = fields[0].ToLowerInvariant() switch { "#stm" => "middle", "#str" => "right", _ => null };
        var style = fields.ElementAtOrDefault(2)?.ToLowerInvariant();
        return new(x, y, size, parts, align, style is "smooth" or "instant" ? style : null, ReadLog(raw));
    }

    static readonly Regex ChoiceMarker = new(@"\[[na]?s\d*\]", RegexOptions.IgnoreCase);

    static IEnumerable<string> Markers(string value) =>
        ChoiceMarker.Matches(value).Select(m => m.Value.ToLowerInvariant());

    static string QuestionText(string text) =>
        Regex.Replace(text, @"^#Q;[^;]*;", "", RegexOptions.IgnoreCase);

    static string TitleText(string text) => text.Split(';').Last().Trim();

    // ScenarioScript column 9 holds commands with Korean payloads.
    // Columns 10–13 hold the corresponding localized lines, ending with English.
    const int ScriptColumn = 9;
    const int EnglishColumn = 13;

    // While decoding a row, record only the parts needed for its text overlays.
    // Branches, presentation commands and step indices always come from the source.
    sealed class ScenarioText(FlatRow row)
    {
        readonly List<string> korean = [];
        public int Line { get; init; }
        public int? ActorId { get; set; }
        public string[]? Caption { get; set; }

        public void Append(string[] fields, int start)
        {
            if (start < fields.Length)
                korean.Add(string.Join(';', fields, start, fields.Length - start));
        }

        public string Read(int language) =>
            language == 0 ? string.Join('\n', korean) : row.Text(ScriptColumn + language);
    }
}
