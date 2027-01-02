using Microsoft.AspNetCore.Builder;
using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Http;
using Microsoft.Extensions.Hosting;
using Microsoft.Extensions.Logging;
using System.Diagnostics;
using System.Net;
using Microsoft.Extensions.Configuration;
using System.Runtime.InteropServices;
using System.Text.RegularExpressions;

if (args.Contains("--check-runtime"))
{
    Console.WriteLine($"WebP codec ready ({Portrait.WebPGetDecoderVersion():x}).");
    return;
}
if (args.Contains("--help"))
{
    Console.WriteLine("Usage: run.sh / run.bat [--no-browser] [--port=48931] [Assets folder]");
    Console.WriteLine("  Local access only at http://127.0.0.1:<port>/");
    Console.WriteLine("  --no-browser   Run in the foreground without opening a browser or terminal.");
    return;
}
if (args.Contains("--lan") || args.Contains("--proxy"))
{
    Console.Error.WriteLine("Seishun Archive Reader now runs only on this computer. Remove --lan and --proxy from your launch options.");
    Environment.ExitCode = 1;
    return;
}
if (args.Contains("--memories"))
{
    const string dir = ".import/memories";
    Parallel.ForEach(Directory.GetFiles(dir, "*_home.json").Concat(Directory.GetFiles(dir, "sc*.json")), new ParallelOptions { MaxDegreeOfParallelism = 3 }, file =>
    {
        var model = Path.GetFileNameWithoutExtension(file);
        var path = "Assets/images/" + model + ".webp";
        if (File.Exists(path)) return;
        var image = new Portrait(dir, true).Render(model, "default");
        File.WriteAllBytes(path, image);
    });
    return;
}
if (args.Contains("--fields"))
{
    FieldLayout.Refresh();
    return;
}
if (args.Contains("--battles"))
{
    BattleIndex.Refresh();
    return;
}
if (args is ["--translations"] or ["--translations", _])
{
    new LibraryCompiler().Translations(args.Length == 2 ? args[1] : "Assets/scenes");
    return;
}
if (args is ["--compile-fan", var inputFile, var outputFile])
{
    new LibraryCompiler().CompileFan(inputFile, outputFile);
    return;
}
if (args.Contains("--compile"))
{
    new LibraryCompiler().Compile();
    return;
}
// Recordings of the in-game cutscenes, supplied by the user.
string cutscenes = Path.GetFullPath(Path.Combine("UserAssets", "Cutscenes"));
string battleVideos = Path.GetFullPath(Path.Combine("UserAssets", "BattleVideos"));

var userFiles = new UserFiles(Path.GetFullPath("UserAssets"));
string assets = Path.GetFullPath(args.FirstOrDefault(x => !x.StartsWith("--")) ?? "Assets");
if (!File.Exists(Path.Combine(assets, "library.json")))
{
    Console.Error.WriteLine("Missing Assets/library.json. Run install.sh or install.bat, or pass your imported Assets folder.");
    Environment.ExitCode = 1;
    return;
}
// The offline compiler uses the default Assets and .import pair.
if (Path.GetFullPath("Assets") == Path.TrimEndingDirectorySeparator(assets))
    FanCache.Refresh();
var fanEndpoints = new FanEndpoints(assets, FanCache.Load(assets));
var userVideos = new UserVideos(battleVideos, cutscenes);
UserVideos.RefreshGuides(assets);
var cast = new Portrait(Path.Combine(assets, "cast"));
var web = Path.Join(AppContext.BaseDirectory, "web");
int port = 48931;
string? portOption = args.FirstOrDefault(a => a.StartsWith("--port="));
if (portOption != null && (!int.TryParse(portOption[7..], out port) || port is < 1 or > 65535))
{
    Console.Error.WriteLine("--port must be a number from 1 through 65535.");
    Environment.ExitCode = 1;
    return;
}
string url = $"http://127.0.0.1:{port}/";
var builder = WebApplication.CreateSlimBuilder(new WebApplicationOptions
{
    Args = [],
    ContentRootPath = AppContext.BaseDirectory
});
builder.Logging.ClearProviders();
builder.WebHost.ConfigureKestrel(options =>
{
    // Ignore additional Kestrel endpoints supplied through host configuration.
    options.Configure(new ConfigurationBuilder().Build(), reloadOnChange: false);
    options.Listen(IPAddress.Loopback, port);
});
await using var server = builder.Build();
server.Run(Serve);
try { await server.StartAsync(); }
catch (IOException e)
{
    Console.Error.WriteLine($"Cannot start {url} ({e.Message}). If the viewer is already open, use its existing tab.");
    Environment.ExitCode = 1;
    return;
}
Console.WriteLine($"Seishun Archive Reader  {url}   •   Press Ctrl+C to close");
using var hangup = OperatingSystem.IsWindows() ? null :
    PosixSignalRegistration.Create(PosixSignal.SIGHUP, signal =>
    {
        signal.Cancel = true;
        server.Lifetime.StopApplication();
    });
if (!args.Contains("--no-browser"))
{
    try { Process.Start(new ProcessStartInfo(url) { UseShellExecute = true }); }
    catch (System.ComponentModel.Win32Exception) { Console.WriteLine($"Open {url} in a browser."); }
}
await server.WaitForShutdownAsync();
Console.WriteLine("Seishun Archive Reader stopped.");

async Task Serve(HttpContext ctx)
{
    var response = ctx.Response;
    var request = ctx.Request;
    try
    {
        bool put = request.Method == "PUT" && (request.Path == "/settings" || request.Path == "/progress");
        if (!(put || request.Method is "GET" or "HEAD")
            || ctx.Connection.RemoteIpAddress is not { } peer || !IPAddress.IsLoopback(peer)
            || request.Host.Value != $"127.0.0.1:{port}" || Forwarded(request))
        { response.StatusCode = 403; return; }
        string path = request.Path.Value ?? "/";
        if (path == "/") path = "/index.html";
        response.Headers["Content-Security-Policy"] = "default-src 'self'; style-src 'self' 'unsafe-inline'; frame-ancestors 'none'";
        response.Headers["Cross-Origin-Resource-Policy"] = "same-origin";
        if (path == "/fan.json" || path.StartsWith("/fan/", StringComparison.Ordinal))
        {
            await fanEndpoints.Serve(ctx, path);
            return;
        }
        if (path is "/settings" or "/progress")
        {
            response.Headers["Cache-Control"] = "no-store";
            if (path == "/progress") await userFiles.Progress(ctx, put);
            else await userFiles.Settings(ctx, put);
            return;
        }
        var pose = Regex.Match(path, @"^/pose/([a-z0-9_-]+)/([a-zA-Z0-9_-]+)\.webp$");
        if (pose.Success)
        {
            if (!File.Exists(Path.Join(assets, "cast", pose.Groups[1].Value + ".json")))
            {
                response.StatusCode = 404;
                return;
            }
            int height = int.TryParse(request.Query["height"].ToString(), out int requested) ? requested : 1664;
            var bytes = await cast.RenderAsync(pose.Groups[1].Value, pose.Groups[2].Value, height, ctx.RequestAborted);
            if (bytes == null)
            {
                response.StatusCode = 503;
                response.Headers["Retry-After"] = "10";
                return;
            }
            response.ContentType = "image/webp";
            response.Headers["Cache-Control"] = "private, max-age=86400";
            response.ContentLength = bytes.Length;
            if (request.Method == "GET") await response.Body.WriteAsync(bytes);
            return;
        }
        string file;
        if (path == "/fonts.css")
        {
            response.ContentType = "text/css; charset=utf-8";
            file = Path.Join(assets, "fonts", "story.css");
            // Older imported libraries can still open without the optional fonts.
            if (!File.Exists(file)) return;
        }
        else if (Regex.IsMatch(path, @"^/fonts/[a-zA-Z0-9_-]+\.ttf$")) file = Path.Join(assets, path);
        else if (Regex.IsMatch(path, @"^/cast/[a-zA-Z0-9_-]+\.(?:atlas|skel|webp)$")) file = Path.Join(assets, path);
        else if (Regex.IsMatch(path, @"^/lobbies/[a-z0-9_-]+\.json$")) file = Path.Join(assets, path);
        else if (Regex.IsMatch(path, @"^/previews/[a-z0-9_-]+\.webp$"))
            file = Path.GetFullPath(Path.Join("UserAssets", "Previews", "MemoLobbies", Path.GetFileName(path)));
        else if (Regex.IsMatch(path, @"^/(?:index\.html|favicon\.svg|style\.css|notices\.txt|[a-z]+\.js)$")) file = Path.Join(web, path);
        else if (Regex.IsMatch(path, @"^/(?:library\.json|ui\.json|(?:scenes|images|music|effects|kr|jp|covers|video|live)/[^/]+\.(?:json|webp|jpg|png|ogg|wav|mp4)|live/[^/]+\.(?:skel|atlas))$"))
        {
            var relative = Uri.UnescapeDataString(path[1..]);
            if (relative.Contains("..") || relative.Count(c => c == '/') > 1) { response.StatusCode = 400; return; }
            file = Path.Join(assets, relative);
        }
        else if (path == "/music-videos.json")
        {
            // Read on every request, so that a reload shows an edit.
            file = Path.GetFullPath(Path.Combine("UserAssets", "music-videos.json"));
            response.Headers["Cache-Control"] = "no-store";
        }
        else if (userVideos.Resolve(path, out file))
        {
            response.Headers["Cache-Control"] = "no-store";
            if (request.Method == "HEAD" && file.Length == 0) { response.StatusCode = 204; return; }
        }
        else { response.StatusCode = 404; return; }
        if (!File.Exists(file)) { response.StatusCode = 404; return; }
        response.ContentType = Path.GetExtension(file).ToLowerInvariant() switch
        {
            ".html" => "text/html; charset=utf-8",
            ".js" => "text/javascript",
            ".css" => "text/css",
            ".svg" => "image/svg+xml",
            ".webp" => "image/webp",
            ".jpg" => "image/jpeg",
            ".png" => "image/png",
            ".wav" => "audio/wav",
            ".ogg" => "audio/ogg",
            ".mp4" => "video/mp4",
            ".webm" => "video/webm",
            ".ttf" => "font/ttf",
            ".txt" or ".atlas" => "text/plain; charset=utf-8",
            ".skel" => "application/octet-stream",
            _ => "application/json"
        };
        await using var stream = File.OpenRead(file);
        long end = stream.Length - 1;
        response.Headers["Accept-Ranges"] = "bytes";
        var range = Regex.Match(request.Headers.Range.ToString(), @"^bytes=(\d+)-(\d*)$");
        if (range.Success)
        {
            long start = long.Parse(range.Groups[1].Value);
            if (long.TryParse(range.Groups[2].Value, out long stop)) end = Math.Min(end, stop);
            if (start > end) { response.StatusCode = 416; return; }
            stream.Position = start;
            response.StatusCode = 206;
            response.Headers["Content-Range"] = $"bytes {start}-{end}/{stream.Length}";
        }
        long left = end - stream.Position + 1;
        response.ContentLength = left;
        if (request.Method == "HEAD") return;
        if (end == stream.Length - 1) await stream.CopyToAsync(response.Body);
        else
        {
            byte[] buffer = new byte[65536];
            while (left > 0)
            {
                int n = await stream.ReadAsync(buffer.AsMemory(0, (int)Math.Min(left, buffer.Length)));
                if (n == 0) break;
                await response.Body.WriteAsync(buffer.AsMemory(0, n));
                left -= n;
            }
        }
    }
    catch (Exception e) when (e is IOException or OperationCanceledException or ObjectDisposedException) { }
    catch (Exception e) { Console.Error.WriteLine(e.Message); if (!response.HasStarted) response.StatusCode = 500; }
}

// Reject common forwarding indicators before serving any resource.
static bool Forwarded(HttpRequest request) =>
    request.Protocol == "HTTP/1.0" || request.Headers.Keys.Any(name =>
        name.StartsWith("X-Forwarded-", StringComparison.OrdinalIgnoreCase)
        || name.ToLowerInvariant() is "forwarded" or "via" or "x-real-ip" or "cf-connecting-ip");
