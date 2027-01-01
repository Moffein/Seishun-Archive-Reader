using System.Text.RegularExpressions;
using static FlatRow;

sealed partial class LibraryCompiler
{
    FanInput? studentOverrides;

    object Message(FlatRow r) => new
    {
        group = r.Id(1),
        episodeStart = r.Id(4) == 1,
        reply = r.Id(4) == 3,
        next = r.Id(9),
        story = r.Id(8),
        text = Clean(r.Text(17)),
        image = Asset("images", Leaf(r.Text(12)), "png")
    };

    void MessageTranslations(string folder)
    {
        foreach (var chat in Rows("AcademyMessanger").GroupBy(r => r.Id(3)))
        {
            if (chat.Key == 0) continue;
            var rows = chat.OrderBy(r => r.Id(2)).ToArray();
            var lines = rows.Select((r, index) => (index, variants: Languages.Select((_, i) =>
                new { text = Clean(r.Text(13 + i)) }).ToArray())).ToDictionary(x => x.index, x => x.variants);
            Write($"{folder}/text-t{chat.Key}.json", new { count = rows.Length, lines });
        }
    }

    void Students(bool preview)
    {
        var students = Rows("Character").ToDictionary(r => r.Id(1), r => (name: names.GetValueOrDefault(r.Id(11)), dev: r.Text(2).ToLowerInvariant().Replace("_default", "")));
        var profiles = Rows("LocalizeCharProfile").ToDictionary(r => r.Id(1), r => (Name: Pick(r.Text(14 + 4 * locale), r.Text(30)),
            Status: Pick(r.Text(2 + locale), r.Text(6)).Trim(), Birthday: Pick(r.Text(49 + locale), r.Text(53)).Trim()));
        string Name(int id)
        {
            var personal = profiles.GetValueOrDefault(id).Name;
            var display = students.GetValueOrDefault(id).name;
            // LocalizeEtc carries the outfit. Never replace it with a bare profile name.
            if (studentOverrides?.Personal.TryGetValue(id, out var replacement) == true
                && (string.IsNullOrEmpty(display) || display == personal))
                return replacement;
            return Pick(display, personal, $"Student {id}");
        }
        string Icon(int id)
        {
            var dev = students.GetValueOrDefault(id).dev;
            dev = id switch { 20005 => "ch0058", 16005 => "ch0060", _ => Regex.Replace(dev ?? "", "_[0-9]{2}$", "") };
            return Pick(Cover("student_portrait_" + dev), Cover("student_portrait_" + Name(id)), Cover("npc_portrait_" + dev));
        }
        foreach (var r in Rows("AcademyFavorSchedule").OrderBy(r => Name(r.Id(2))).ThenBy(r => r.Id(4)))
        {
            int student = r.Id(2);
            Add("r" + r.Id(1), Categories.MomoTalk, $"t{student}", "stories", Name(student), "Relationship Stories", local.GetValueOrDefault(r.Id(6), ""),
                [r.Group(9)], icon: Icon(student), kind: "relationship");
        }
        foreach (var chat in Rows("AcademyMessanger").GroupBy(r => r.Id(3)).OrderBy(g => Name(g.Key)))
        {
            if (chat.Key == 0) continue;
            var messages = chat.OrderBy(r => r.Id(2)).Select(Message).ToArray();
            var id = "t" + chat.Key;
            if (!preview && locale == 4) Write($"{Scenes}/{id}.json", messages);
            var profile = profiles.GetValueOrDefault(chat.Key);
            library.Add(new(id, Categories.MomoTalk, id, "messages", Name(chat.Key), "Messages", Name(chat.Key), [], "", Icon(chat.Key), "chat",
                MomoStatus: studentOverrides?.Statuses.GetValueOrDefault(chat.Key) ?? (profile.Status is { Length: > 0 } status ? status : null),
                Birthday: profile.Birthday is null or "" or "-" ? null : profile.Birthday));
        }
    }
}
