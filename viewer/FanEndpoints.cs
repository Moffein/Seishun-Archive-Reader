using Microsoft.AspNetCore.Http;
using System.Text.RegularExpressions;

sealed class FanEndpoints(string assets, Dictionary<string, FanPack> fanPacks)
{
    // Only expose the two named slots in an installed pack. Never serve a
    // request path or a manifest-supplied path as a local file.
    static FileInfo? FontFile(string id, bool bold)
    {
        var folder = new DirectoryInfo(Path.Combine("UserAssets", "Translations", "Packs", id, "Fonts"));
        if (!folder.Exists || folder.Attributes.HasFlag(FileAttributes.ReparsePoint)
            || folder.Parent!.Attributes.HasFlag(FileAttributes.ReparsePoint)) return null;
        foreach (var extension in new[] { ".woff2", ".ttf", ".otf" })
        {
            // Compare names here, since Linux would only find the exact letter case.
            string name = (bold ? "Bold" : "Regular") + extension;
            var file = folder.EnumerateFiles().Where(f => f.Name.Equals(name, StringComparison.OrdinalIgnoreCase)
                && !f.Attributes.HasFlag(FileAttributes.ReparsePoint)).MinBy(f => f.Name, StringComparer.Ordinal);
            if (file != null) return file;
        }
        return null;
    }

    public async Task Serve(HttpContext context, string path)
    {
        var request = context.Request;
        var response = context.Response;
        response.Headers["Cache-Control"] = "no-store";
        if (path == "/fan.json")
        {
            await response.WriteAsJsonAsync(fanPacks.Values.Select(p => new
            {
                p.Id, p.Name, p.ImportFolder, p.Language, p.Fallback, p.Typography,
                regular = FontFile(p.Id, false) != null, bold = FontFile(p.Id, true) != null
            }));
            return;
        }
        var font = Regex.Match(path, @"\A/fan/([a-z0-9_-]+)/fonts/(regular|bold)\z");
        if (font.Success)
        {
            if (!fanPacks.TryGetValue(font.Groups[1].Value, out var fontPack)
                || FontFile(fontPack.Id, font.Groups[2].Value == "bold") is not { } face)
            {
                response.StatusCode = 404;
                return;
            }
            response.ContentType = "font/" + face.Extension[1..];
            response.ContentLength = face.Length;
            response.Headers["X-Content-Type-Options"] = "nosniff";
            if (request.Method == "GET") await response.SendFileAsync(face.FullName);
            return;
        }
        var menu = Regex.Match(path, @"^/fan/([a-z0-9_-]+)/library\.json$");
        if (menu.Success && fanPacks.TryGetValue(menu.Groups[1].Value, out var selectedPack))
        {
            await response.WriteAsJsonAsync(new { selectedPack.Entries, selectedPack.Labels, selectedPack.Items, selectedPack.Students });
            return;
        }
        var match = Regex.Match(path, @"\A/fan/([a-z0-9_-]+)/(t?[0-9]+)\.json\z");
        if (match.Success && fanPacks.TryGetValue(match.Groups[1].Value, out var pack))
        {
            var id = match.Groups[2].Value;
            FanScene? scene = null;
            if (id.StartsWith('t')) scene = pack.Chats?.GetValueOrDefault(id);
            else if (long.TryParse(id, out var group))
            {
                scene = pack.Scenes.GetValueOrDefault(group);
                id = group.ToString();
            }
            if (scene != null && FanCache.Matches(assets, id, scene))
            {
                await response.WriteAsJsonAsync(scene.Lines);
                return;
            }
        }
        response.StatusCode = 204;
    }
}
