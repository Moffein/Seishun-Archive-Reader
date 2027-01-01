using Microsoft.AspNetCore.Http;
using System.Text.Json;

sealed partial class UserFiles
{
    // Progress is a set of independent entries. Merge updates under the write lock so
    // two readers saving different stories cannot replace each other's checkpoints.
    public async Task Progress(HttpContext ctx, bool put)
    {
        var response = ctx.Response;
        Dictionary<string, JsonElement>? changes = null;
        if (put)
        {
            if (ctx.Request.ContentType != "application/json" ||
                ctx.Request.ContentLength is not long length || length < 2 || length > 8 * 1024 * 1024)
            { response.StatusCode = 400; return; }
            try
            {
                changes = await JsonSerializer.DeserializeAsync<Dictionary<string, JsonElement>>(ctx.Request.Body);
                if (changes is null) { response.StatusCode = 400; return; }
            }
            catch (JsonException) { response.StatusCode = 400; return; }
        }
        string? result = null;
        await writing.WaitAsync();
        try
        {
            Dictionary<string, JsonElement> entries = new();
            if (File.Exists(progress))
            {
                if (put && ctx.Request.Headers.IfNoneMatch == "*") { response.StatusCode = 412; return; }
                entries = JsonSerializer.Deserialize<Dictionary<string, JsonElement>>(
                    await File.ReadAllTextAsync(progress)) ?? throw new JsonException("Expected progress entries.");
            }
            else if (!put) { response.StatusCode = 204; return; }
            if (changes != null)
            {
                foreach (var (key, value) in changes) entries[key] = value;
                Directory.CreateDirectory(Path.GetDirectoryName(progress)!);
                await File.WriteAllTextAsync(progress + ".tmp", JsonSerializer.Serialize(entries,
                    new JsonSerializerOptions { WriteIndented = true }) + "\n");
                File.Move(progress + ".tmp", progress, true);
                response.StatusCode = 204;
            }
            else result = JsonSerializer.Serialize(entries);
        }
        catch (Exception e) when (e is JsonException or IOException or UnauthorizedAccessException)
        {
            Console.Error.WriteLine($"Cannot access {progress}: {e.Message}");
            response.StatusCode = 500;
        }
        finally { writing.Release(); }
        if (result != null && ctx.Request.Method == "GET")
        {
            response.ContentType = "application/json";
            await response.WriteAsync(result);
        }
    }
}
