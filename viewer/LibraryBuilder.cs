using System.Text.Json;
using static FlatRow;

sealed partial class LibraryCompiler
{
    void Add(string id, string category, string bookId, string chapterId,
        string book, string chapter, string title, IEnumerable<long> groups,
        string art = "", string icon = "", string? kind = null, string? bannerKey = null,
        int episodeNumber = 0, string? description = null, string? chapterDescription = null)
    {
        long[] actual = groups.Where(available.Contains).Distinct().ToArray();
        if (actual.Length == 0) return;
        linked.UnionWith(actual);
        library.Add(new(id, category, bookId, chapterId, Clean(book), Clean(chapter),
            Clean(Pick(title, titles.GetValueOrDefault(actual[0]), $"Scene {actual[0]}")),
            actual, art, icon, kind, null, bannerKey, episodeNumber, string.IsNullOrWhiteSpace(description) ? null : description,
            string.IsNullOrWhiteSpace(chapterDescription) ? null : chapterDescription));
    }
    void Modes()
    {
        foreach (var r in Rows("ScenarioMode"))
        {
            int id = r.Id(1), v = r.Id(5), ch = r.Id(6), ep = r.Id(7);
            if (v == 0) continue; // alternate tutorial records
            var (kind, category) = r.Id(2) switch
            {
                1 => ("Main", Categories.MainStory),
                2 => ("Sub", Categories.GroupStories),
                4 => ("Mini", Categories.MiniStories),
                5 => ("SpecialOperation", Categories.MainStory),
                6 => ("Prologue", Categories.MainStory),
                _ => ("Other", Categories.TaskStories)
            };
            var second = r.Id(3) == 3;
            var volume = (second ? "Series2_" : "") + v;
            string book = Pick(Loc($"{kind}_Volume_Title_{volume}"), kind == "Prologue" ? "Prologue" : null,
                kind == "SpecialOperation" ? second ? "Lore Pursuit" : "Decagrammaton" : null, $"Volume {v}");
            string? bannerKey = kind switch
            {
                "Main" => v == 100 ? "act1-final" : $"act{(second ? 2 : 1)}-volume{v}",
                "Prologue" => $"act{(second ? 2 : 1)}-prologue",
                "SpecialOperation" => $"special-operation-act{(second ? 2 : 1)}-volume{v}",
                "Sub" or "Mini" => Asset("covers", $"{kind.ToLowerInvariant()}_chapter_{volume.ToLowerInvariant()}_{ch}", "webp") is { Length: > 0 } f ? f : null,
                _ => null
            };
            string chapter = Loc($"{kind}_Chapter_Title_{volume}_{ch}");
            chapter = chapter != "" ? $"Chapter {ch} · {chapter}" : $"Chapter {ch}";
            var ids = r.Ids(15).Concat(r.Ids(21)).ToArray();
            // The tutorial's in-battle dialogue is separate from the mode replay.
            if (id == 10002) ids = [11002, 11003, 11004, 11006, 11007, 11005, 11008];
            Add($"m{id}", category, $"{kind}:{volume}", ch.ToString(), book, chapter,
                Pick(Loc($"{kind}_Episode_Title_{volume}_{ch}_{ep}"),
                titles.GetValueOrDefault(ids.FirstOrDefault()), $"Episode {ep}"), ids, Cover($"{kind}_Volume_{volume}"),
                bannerKey: bannerKey, episodeNumber: ep,
                description: category switch
                {
                    Categories.MainStory => Clean(Loc($"{kind}_Volume_Description_{volume}")).Replace("\n", " "),
                    Categories.GroupStories or Categories.MiniStories => Clean(Loc($"{kind}_Volume_Description_{volume}")),
                    _ => null
                },
                chapterDescription: category == Categories.MainStory ? Clean(Loc($"{kind}_Chapter_Description_{volume}_{ch}")) : null);
        }
        // Column 7 marks Afterwords and column 6 numbers them separately.
        // Later ordinary episodes can follow the last Afterword.
        var scenarios = Rows("EventContentScenario").ToArray();
        var withAfterwords = scenarios.Where(r => r.Flag(7)).Select(r => r.Id(2)).ToHashSet();
        var story = Pick(Loc("UI_EventArchive_Tab_Event"), "Event Story");
        var afterword = Pick(Loc("Event_Button_Recollection"), "Afterword");
        foreach (var r in scenarios.OrderBy(r => r.Id(2)).ThenBy(r => r.Flag(7))
                     .ThenBy(r => r.Flag(7) ? r.Id(6) : r.Id(5)))
        {
            int ev = r.Id(2), ep = r.Id(5);
            var groups = r.Ids(10).ToArray();
            // These sets have no English volume title in the supplied release.
            var fallback = ev switch
            {
                50822 => "Ark Conquest",
                80000 or 80001 => "Valentine Stories",
                _ => $"Event {ev}"
            };
            var book = Pick(Loc($"Event_Title_{ev}"), Loc($"Event_Name_{ev}"), fallback);
            var (sectionId, section) = !withAfterwords.Contains(ev) ? ("default", $"Event {ev}")
                : r.Flag(7) ? ("afterword", afterword) : ("story", story);
            Add($"e{ev}-{r.Id(1)}", Categories.Events, $"e{ev}", sectionId,
                book, section, Pick(titles.GetValueOrDefault(groups.FirstOrDefault()),
                Loc($"Event_Episode_Title_{ev}_{ep}"), $"Episode {ep}"), groups, Cover($"Event_Image_{ev}"));
        }
    }

    // Schema fallback for Resource-only installations without IL2CPP metadata.
    enum ScenarioContentType
    {
        Prologue, WeekDungeon, Raid, Arena, Favor, Shop, EventContent, Craft, Chaser,
        EventContentMeetup, TimeAttack, Mission, EventContentPermanentPrologue,
        EventContentReturnSeason, MiniEvent, EliminateRaid, MultiFloorRaid, EventContentPermanent
    }

    void BuildLibrary(bool preview = false)
    {
        Modes();
        Students(preview);
        // ContentsScenario is the game's Replay list; its scene group is field 5.
        const string typeFile = ".import/ScenarioContentType.json";
        var types = File.Exists(typeFile)
            ? JsonSerializer.Deserialize<Dictionary<int, string>>(File.ReadAllText(typeFile)) ?? []
            : new Dictionary<int, string>();
        var contents = new Dictionary<long, (int Type, string Book, string Art, string Banner, string Description)>();
        var sectionNames = new Dictionary<long, string>();
        if (File.Exists(".import/ContentsScenario.bin"))
            foreach (var r in Rows("ContentsScenario"))
            {
                int type = r.Id(4);
                var token = types.Count > 0 ? types.GetValueOrDefault(type) : Enum.GetName((ScenarioContentType)type);
                var stem = "replay_contents_" + token;
                var art = Cover(stem);
                var banner = Cover(stem + "_episodeselect");
                // Use the section title fallback only when the localized row name is missing.
                var fallback = type switch
                {
                    1 => "Commissions",
                    8 => "Bounty",
                    7 => "Crafting",
                    2 => "Total Assault",
                    3 => "Tactical Challenge",
                    5 => "Shop",
                    10 => "Joint Firing Drill",
                    11 => "Tasks",
                    14 => "Balancing Schale's Books",
                    15 => "Grand Assault",
                    16 => "Final Restriction Release",
                    _ => null
                };
                if (fallback != null || art.Length > 0 || banner.Length > 0)
                {
                    // Section names come from the game's localized row name, e.g. "Total Assault - Binah" -> "Total Assault".
                    var title = local.GetValueOrDefault((int)r.Id(2), "").Split(" - ")[0].Trim();
                    if (!sectionNames.TryGetValue(r.Id(4), out var book)) sectionNames[r.Id(4)] = book = title != "" ? title : fallback ?? token!;
                    var description = token is null ? "" : Clean(Loc($"Replay_Contents_{token}_Text"));
                    foreach (long g in r.Ids(5)) contents[g] = (type, book, art, banner, description);
                }
            }
        var fieldEvents = FieldLayout.Gates().Select(r => (long)r.Id(14) / 100).ToHashSet();
        var fieldModes = FieldLayout.Embedded();
        var parents = library.Where(e => fieldModes.ContainsValue(e.Id)).ToDictionary(e => e.Id);
        foreach (long id in available.Except(linked).Order().ToArray())
        {
            if (fieldEvents.Contains(id / 100000000))
            {
                var ev = id / 100000000;
                var book = Pick(Loc($"Event_Title_{ev}"), Loc($"Event_Name_{ev}"), $"Event {ev}");
                Add($"x{id}", Categories.Events, $"e{ev}", $"area:{id / 100000 % 1000}",
                    book, $"Field stories · Area {id / 100000 % 1000}", $"Scene {id % 100000:00000}", [id], Cover($"Event_Image_{ev}"));
                continue;
            }
            if (fieldModes.TryGetValue(id / 10000, out var mode) && parents.TryGetValue(mode, out var parent))
            {
                Add($"x{id}", parent.Category, parent.BookId, "field", parent.Book, "Field stories", $"Scene {id % 10000000:0000000}",
                    [id], parent.Art, bannerKey: parent.BannerKey);
                continue;
            }
            if (contents.TryGetValue(id, out var content))
            {
                Add($"x{id}", Categories.TaskStories, $"task:{content.Type}", "episodes", content.Book, "Episodes", "",
                    [id], content.Art, bannerKey: content.Banner, description: content.Description);
                continue;
            }
            var (bookId, label) = id switch
            {
                < 100 => ("other", "Other scenes"),
                < 1000 => ("activities", "Activities"),
                >= 80000000000 and < 90000000000 or >= 10000000 and < 20000000 => ("event-extras", "Event extras"),
                _ => ("", "")
            };
            if (bookId == "") continue; // "Additional scenes" are intentionally hidden
            Add($"x{id}", Categories.TaskStories, bookId,
                $"range:{id / 100000}", label, $"Scenes {id / 100000 * 100000}–{id / 100000 * 100000 + 99999}", "", [id]);
        }
        // Task Stories follow the order of the game's Replay list; anything else is generic.
        long[] order = [1, 8, 7, 2, 3, 5, 10, 11, 14, 15, 16];
        string[] bookOrder = [.. order.Select(o => $"task:{o}")];
        var extras = library.Where(e => e.Category == Categories.TaskStories).OrderBy(e => Array.IndexOf(bookOrder, e.BookId) + 1).ToList();
        library.RemoveAll(e => e.Category == Categories.TaskStories);
        library.AddRange(extras);
    }
}
