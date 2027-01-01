using static FlatRow;

sealed partial class LibraryCompiler
{
    Step Decode(FlatRow row, ScenarioText source)
    {
        var step = new Step { Branch = row.Id(2) };
        if (row.Text(4) != "")
        {
            string sound = Asset("effects", Leaf(row.Text(4)), "wav");
            if (sound != "") step.Sound = sound;
        }
        if (row.Id(6) != 0)
        {
            step.Bg = backgrounds.GetValueOrDefault(row.Id(6));
            step.Anim = animations.GetValueOrDefault(row.Id(6));
        }
        step.Weather = weathers.GetValueOrDefault(row.Id(7), []);
        if (row.Id(5) != 0) step.Fade = fades.GetValueOrDefault(row.Id(5));
        if (row.Id(3) != 0)
        {
            var song = music.GetValueOrDefault(row.Id(3));
            step.Music = song?.File ?? "";
            step.MusicKorean = song?.Korean;
        }
        if (row.Text(8) != "") step.Popup = Asset("images", Leaf(row.Text(8)), "png");
        var voice = unchecked((uint)row.Id(14)).ToString();
        if (voice != "0")
        {
            if (files.Contains($"kr/{voice}.ogg")) step.Korean = $"kr/{voice}.ogg";
            if (files.Contains($"jp/{voice}.ogg")) step.Japanese = $"jp/{voice}.ogg";
        }
        var text = Clean(row.Text(EnglishColumn));
        if (text != "") step.Text = text;
        foreach (var line in row.Text(ScriptColumn).Split('\n', StringSplitOptions.TrimEntries))
        {
            var fields = line.Split(';', StringSplitOptions.TrimEntries);
            var cmd = fields[0].ToLowerInvariant();
            string arg = fields.ElementAtOrDefault(1) ?? "";
            if (int.TryParse(cmd, out int slot) && fields.Length >= 3)
            {
                var actorId = Hash(arg);
                var actor = actors.GetValueOrDefault(actorId);
                step.Cue(slot, actor?.Model ?? "", fields[2], radio: actor?.Radio ?? false);
                if (fields.Length > 3 && fields[3] != "")
                {
                    source.ActorId = actorId;
                    source.Append(fields, 3);
                    step.Speaker = slot;
                    step.Name = actor?.Name;
                    step.Club = actor?.Club;
                }
            }
            // Some rows name a character without a face. The player keeps the one it had.
            else if (fields.Length == 2 && int.TryParse(cmd, out slot) && actors.GetValueOrDefault(Hash(arg)) is { Model: not "" } plain)
                step.Cue(slot, plain.Model, radio: plain.Radio);
            else if (cmd.StartsWith('#') && (cmd == "#fx" || int.TryParse(cmd.AsSpan(1), out _)
                && arg.Equals("fx", StringComparison.OrdinalIgnoreCase)))
            {
                // #3;fx;{shot} or #fx;Shot_Center;-600;0
                var own = cmd == "#fx";
                var which = fields.ElementAtOrDefault(own ? 1 : 2)?.Trim('{', '}').ToLowerInvariant() ?? "";
                if (!Bursts.TryGetValue(which, out var burst)) continue;
                _ = int.TryParse(own ? fields.ElementAtOrDefault(2) : "", out int x);
                _ = int.TryParse(own ? fields.ElementAtOrDefault(3) : "", out int y);
                (step.Cues ??= []).Add(new(own ? 0 : int.Parse(cmd.AsSpan(1)), "", "", "fx", false, burst, x, y));
            }
            else if (cmd.StartsWith('#') && int.TryParse(cmd.AsSpan(1), out slot) && arg.Equals("em", StringComparison.OrdinalIgnoreCase))
            {
                // #3;em;[!]
                if (emotes.TryGetValue(Hash(fields.ElementAtOrDefault(2) ?? ""), out var emote))
                    (step.Cues ??= []).Add(new(slot, "", "", "em", false, emote));
            }
            else if (cmd.StartsWith('#') && int.TryParse(cmd.AsSpan(1), out slot))
                step.Cue(slot, action: arg.ToLowerInvariant());
            else if (ChoiceMarker.Match(line) is { Success: true, Index: 0 })
                source.Append(fields, 0);
            else switch (cmd)
                {
                    case "#all": if (arg.Equals("hide", StringComparison.OrdinalIgnoreCase)) step.Cue(0, action: "hide"); break;
                    case "#touch":
                        if (fields.Length >= 5 && int.TryParse(arg, out int tx) && int.TryParse(fields[2], out int ty)
                            && int.TryParse(fields[3], out int tw) && int.TryParse(fields[4], out int th) && tw > 0 && th > 0)
                            step.Touch = new(tx, ty, tw, th);
                        break;
                    case "#jumppivot":
                        if (int.TryParse(arg, out int pivot)) step.Pivot = pivot;
                        break;
                    case "#jump":
                        if (int.TryParse(arg, out int jump)) step.Jump = jump;
                        break;
                    case "#q":
                    case "#na":
                        if (fields.Length > 2) source.ActorId = Hash(arg);
                        source.Append(fields, fields.Length > 2 ? 2 : 1);
                        if (cmd == "#q")
                        {
                            step.Question = true;
                            step.Name = actors.GetValueOrDefault(Hash(arg))?.Name;
                            step.Text = QuestionText(text);
                        }
                        else
                        {
                            step.Speaker = 0;
                            var speaker = fields.Length > 2 ? actors.GetValueOrDefault(Hash(arg)) : null;
                            step.Name = speaker?.Name ?? (fields.Length > 2 && arg.Contains('?') ? "???" : null);
                            step.Club = speaker?.Club;
                        }
                        break;
                    case "#title":
                        source.Append(fields, 1);
                        if (text != "") titles.TryAdd(row.Group(1), TitleText(text));
                        step.Type = "title"; break;
                    // These are beats, not exits. A video, teaser or another scene can follow.
                    case "#continued":
                        step.Type = "continued";
                        step.Text = "To Be Continued...";
                        break;
                    case "#ending":
                        source.Append(fields, 1);
                        step.Type = "ending";
                        step.Text = Pick(text, Clean(arg));
                        break;
                    case "#nextepisode":
                        source.Append(fields, 1);
                        step.Type = "next"; break;
                    case "#place":
                        source.Append(fields, 1);
                        step.Type = "place"; break;
                    case "#st": case "#stm": case "#str":
                        source.Caption = fields;
                        source.Append(fields, 4);
                        step.Type = "caption";
                        step.Timed = Timing(fields, row.Text(EnglishColumn));
                        break;
                    case "#zmlt": case "#zmrt": case "#zmlb": case "#zmrb":
                        step.Camera = View(fields);
                        break;
                    // Animated scenes use a separate centered zoom.
                    case "#zmc":
                        if (!string.IsNullOrEmpty(step.Anim) && double.TryParse(fields.ElementAtOrDefault(3), out double span) && span > 0)
                            step.Zoom = Math.Round(3141 / span, 3);
                        else if (string.IsNullOrEmpty(step.Anim) && View(fields) is { } view)
                            step.Camera = view;
                        break;
                    case "#bgshake": step.Shake = true; break;
                    case "#hidemenu": step.Menu = "hide"; break;
                    case "#showmenu": step.Menu = "show"; break;
                    case "#clearst": step.Clear = true; break;
                    case "#hidetextbox": step.Boxless = true; break;
                    case "#fontsize":
                        if (step.Text != null && int.TryParse(arg, out int size) && size > 0) step.FontSize = size;
                        break;
                    case "#wait": if (int.TryParse(arg, out int ms)) step.Wait = ms; break;
                    case "#video": case "#videons": case "#videons2":
                    // Scenes that the game draws in 3D, such as ScCutScene_13000_01. The player shows a recording instead.
                    // Some of these rows repeat the command as their text.
                    case "#timeline": case "#timelinens": step.Video = Leaf(arg); step.Text = null; break;
                }
        }
        return step;
    }
    static readonly Camera Whole = new(0, 0, 3160, 0);
    // What scripts call the effects they set off, and their files.
    static readonly Dictionary<string, string> Bursts = new()
    {
        ["nkultra"] = "nk_ultra", ["nkultrabreak"] = "nk_ultra_break",
        ["shot"] = "p_shot", ["shot_center"] = "p_shot_center", ["glitch"] = "p_glitch", ["kei"] = "kei_emotion",
        ["aronatouch"] = "arona_touch", ["planatouch"] = "plana_touch",
    };
    static Camera? View(string[] fields)
    {
        var point = fields.ElementAtOrDefault(2)?.Split(',');
        if (point is not { Length: 2 } || !int.TryParse(point[0], out int x) || !int.TryParse(point[1], out int y)
            || !int.TryParse(fields.ElementAtOrDefault(3), out int width) || width <= 0)
            return null;
        // Corner anchors refer to the full 1280 x 900 backdrop, before the 16:9 screen crop.
        var anchor = fields[0].ToLowerInvariant();
        if (anchor is "#zmlt" or "#zmrt" or "#zmlb" or "#zmrb")
        {
            int halfWidth = (int)Math.Round(width / 2.0);
            int halfHeight = (int)Math.Round(width * 900.0 / (2 * 1280));
            x += anchor[3] == 'l' ? halfWidth : -halfWidth;
            y += anchor[4] == 't' ? -halfHeight : halfHeight;
        }
        // Some scripts misspell "instant"; in the game that changes nothing.
        _ = int.TryParse(fields.ElementAtOrDefault(4), out int time);
        return new(x, y, width, fields[1].Equals("move", StringComparison.OrdinalIgnoreCase) ? time : 0);
    }
    // Scripts repeat the camera on every row, and a row without it shows the whole picture again. Keep only the changes.
    static void Aim(Step step, ref Camera now, ref int branch, ref bool animated, ref bool used)
    {
        if (step.Bg != null) animated = !string.IsNullOrEmpty(step.Anim);
        var next = animated ? Whole : step.Camera ?? Whole;
        bool same = next with { Time = 0 } == now && step.Branch == branch;
        used |= next != Whole;
        step.Camera = same || !used ? null : next;
        (now, branch) = (next with { Time = 0 }, step.Branch);
    }
    // Every row names its effects too, and one that names none ends them.
    static void Blow(Step step, ref string[] now, ref int branch)
    {
        var next = step.Weather!;
        bool same = next.SequenceEqual(now) && step.Branch == branch;
        (now, branch) = (next, step.Branch);
        if (same) step.Weather = null;
    }

    void CompileScripts(string? translationsOnly = null, HashSet<long>? fan = null,
        Action<long, List<Step>, Dictionary<int, ScenarioText>>? collect = null,
        Action<long, int, string>? nonDialogue = null)
    {
        string folder = translationsOnly ?? Scenes;
        var originals = new Dictionary<long, Dictionary<int, ScenarioText>>();
        if (fan == null) Directory.CreateDirectory(folder);
        var positions = new Dictionary<long, int>();
        var scenes = new Dictionary<long, List<Step>>();
        var (now, branch, animated, used, last) = (Whole, 0, false, false, 0L);
        var (weather, windy) = (Array.Empty<string>(), 0);
        int pivot = 0, question = -1;
        foreach (var row in Rows("ScenarioScript"))
        {
            long id = row.Group(1);
            if (fan != null && !fan.Contains(id)) continue;
            if (id != last) (pivot, question) = (0, -1);
            if (id != last) (now, branch, animated, used, last, weather, windy) = (Whole, 0, false, false, id, [], 0);
            if (!scenes.TryGetValue(id, out var steps)) scenes[id] = steps = [];
            int line = fan == null ? 0 : positions[id] = positions.GetValueOrDefault(id) + 1;
            var source = new ScenarioText(row) { Line = line };
            var s = Decode(row, source);
            if (string.IsNullOrEmpty(s.Text) || s.Clear)
                nonDialogue?.Invoke(id, line, row.Text(EnglishColumn));
            // Fold quiz jumps into the final pause to keep existing save indices stable.
            // Store the distance back to the question, independent of the group's episode offset.
            if (s.Pivot > 0) (pivot, question) = (s.Pivot, -1);
            if (s.Question && !string.IsNullOrEmpty(s.Text)) question = steps.Count;
            if (s.Jump > 0 && s.Jump == pivot && question >= 0 && steps.Count - 1 > question
                && s.Branch > 0 && steps[^1].Branch == s.Branch && steps[^1].Wait > 0)
                steps[^1].Retry = steps.Count - 1 - question;
            Aim(s, ref now, ref branch, ref animated, ref used);
            bool calm = weather.Length == 0 && s.Weather!.Length == 0;
            Blow(s, ref weather, ref windy);
            if (calm) s.Weather = null;
            if (s.Text != null || s.Bg != null || s.Music != null || s.Sound != null || s.Cues != null || s.Wait > 0 || s.Popup != null || s.Video != null || s.Clear
                || s.Fade != null || s.Camera != null || s.Shake || s.Menu != null || s.Boxless || s.Weather != null || s.Touch != null)
            {
                // Fan imports also need the raw positions of blank caption slots.
                if (!string.IsNullOrEmpty(s.Text) || (fan != null && source.Caption != null))
                {
                    if (!originals.TryGetValue(id, out var lines)) originals[id] = lines = [];
                    lines[steps.Count] = source;
                }
                steps.Add(s);
            }
        }
        foreach (var (id, steps) in scenes)
        {
            if (!steps.Any(s => !string.IsNullOrEmpty(s.Text) || (id >= 100 && s.Video != null))) continue;
            if (collect != null)
            {
                collect(id, steps, originals.GetValueOrDefault(id) ?? []);
                continue;
            }
            available.Add(id);
            if (translationsOnly == null) Write($"{Scenes}/{id}.json", steps);
            var lines = (originals.GetValueOrDefault(id) ?? []).ToDictionary(x => x.Key, x => Translate(id, x.Value, steps[x.Key]));
            Write($"{folder}/text-{id}.json", new { count = steps.Count, lines });
        }
    }
}
