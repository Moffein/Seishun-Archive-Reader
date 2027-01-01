using Microsoft.AspNetCore.Http;
using System.Text.Json;

sealed partial class UserFiles
{
    public async Task Settings(HttpContext ctx, bool put)
    {
        var response = ctx.Response;
        if (put)
        {
            var buffer = new byte[16384];
            int size = await ctx.Request.Body.ReadAtLeastAsync(buffer, buffer.Length, false);
            if (ctx.Request.ContentType != "application/json" || size == buffer.Length) { response.StatusCode = 400; return; }
            string text;
            try
            {
                using var sent = JsonDocument.Parse(buffer.AsMemory(0, size));
                if (sent.RootElement.ValueKind != JsonValueKind.Object) { response.StatusCode = 400; return; }
                text = JsonSerializer.Serialize(sent.RootElement, new JsonSerializerOptions
                { WriteIndented = true, Encoder = System.Text.Encodings.Web.JavaScriptEncoder.UnsafeRelaxedJsonEscaping });
            }
            catch (JsonException) { response.StatusCode = 400; return; }
            await writing.WaitAsync();
            try
            {
                // Written beside the old file first, so that a crash cannot leave half of one.
                Directory.CreateDirectory(Path.GetDirectoryName(settings)!);
                await File.WriteAllTextAsync(settings + ".tmp", text + "\n");
                File.Move(settings + ".tmp", settings, true);
                response.StatusCode = 204;
            }
            catch (Exception e) when (e is IOException or UnauthorizedAccessException)
            {
                Console.Error.WriteLine($"Cannot save {settings}: {e.Message}");
                response.StatusCode = 500;
            }
            finally { writing.Release(); }
            return;
        }
        string stored = "{}";
        if (!Path.Exists(settings)) { response.StatusCode = 204; return; }
        try
        {
            // Forgiving about the slips that people make in a text editor.
            using var file = JsonDocument.Parse(await File.ReadAllTextAsync(settings),
                new JsonDocumentOptions { AllowTrailingCommas = true, CommentHandling = JsonCommentHandling.Skip });
            stored = JsonSerializer.Serialize(file.RootElement);
        }
        catch (Exception e) when (e is JsonException or IOException or UnauthorizedAccessException)
        { Console.Error.WriteLine($"Using default settings, cannot read {settings}: {e.Message}"); }
        response.ContentType = "application/json";
        if (ctx.Request.Method == "GET") await response.WriteAsync(stored);
    }
}
