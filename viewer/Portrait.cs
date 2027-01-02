using System.Runtime.InteropServices;
using System.Text.Json;
using System.Text.RegularExpressions;

// Render the visible area at a resolution chosen for the display. Model and
// texture coordinates stay in the game's original coordinate system.
sealed class Portrait(string folder, bool still = false)
{
    record Layer(string Page, float[] Xy, float[] Uv, int[] Triangles, float Opacity, bool Add, string? Blend = null);
    record Model(Dictionary<string, int[]> Poses, Layer[] Layers);
    record Sheet(byte[] Pixels, int Width, int Height)
    {
        // Pixels of this sheet for one of the page that the atlas describes.
        public float AcrossScale { get; init; } = 1;
        public float DownScale { get; init; } = 1;
    }
    const string Lib = "libwebp";
    [DllImport(Lib)] public static extern int WebPGetDecoderVersion();
    [DllImport(Lib)] static extern IntPtr WebPDecodeRGBA(byte[] bytes, nuint len, out int w, out int h);
    [DllImport(Lib)] static extern nuint WebPEncodeRGBA(byte[] pixels, int w, int h, int stride, float quality, out IntPtr output);
    [DllImport(Lib)] static extern nuint WebPEncodeLosslessRGBA(byte[] pixels, int w, int h, int stride, out IntPtr output);
    [DllImport(Lib)] static extern void WebPFree(IntPtr p);
    readonly Dictionary<string, Sheet> sheets = [];
    readonly Dictionary<string, Model> models = [];
    readonly Dictionary<string, byte[]> cache = [];
    readonly JsonSerializerOptions options = new(JsonSerializerDefaults.Web);
    // Drawing takes seconds and a lot of memory, so readers take turns. A page asks for a
    // few characters at a time, far below the limit.
    const int MaxQueue = 64;
    readonly SemaphoreSlim turn = new(1);
    int queued;
    static byte[] Copy(IntPtr ptr, int count)
    {
        if (ptr == IntPtr.Zero) throw new InvalidDataException("WebP image unavailable");
        try
        {
            byte[] data = new byte[count];
            Marshal.Copy(ptr, data, 0, count);
            return data;
        }
        finally { WebPFree(ptr); }
    }
    Sheet Texture(string page)
    {
        if (sheets.TryGetValue(page, out var sheet)) return sheet;
        if (still)
        {
            using var file = new BinaryReader(File.OpenRead(Path.Join(folder, page + ".rgba")));
            int width = file.ReadInt32(), height = file.ReadInt32();
            return sheets[page] = new(file.ReadBytes(checked(width * height * 4)), width, height);
        }
        var b = File.ReadAllBytes(Path.Combine(folder, page + ".webp"));
        var ptr = WebPDecodeRGBA(b, (nuint)b.Length, out int w, out int h);
        if (sheets.Count >= 3) sheets.Remove(sheets.Keys.First());
        var (across, down) = Shrunk(page, w, h);
        return sheets[page] = new(Copy(ptr, checked(w * h * 4)), w, h) { AcrossScale = across, DownScale = down };
    }
    // The game stores a few sheets at half the size that their atlas states. Texture coordinates are for the full size.
    (float, float) Shrunk(string page, int width, int height)
    {
        var atlas = Path.Combine(folder, page + ".atlas");
        if (!File.Exists(atlas)) return (1, 1);
        var size = Regex.Match(File.ReadAllText(atlas), @"^size:\s*(\d+)\s*,\s*(\d+)", RegexOptions.Multiline);
        if (!size.Success) return (1, 1);
        return (width / float.Parse(size.Groups[1].Value), height / float.Parse(size.Groups[2].Value));
    }
    // Find the picture that a request stands for, and its bytes if it was drawn recently.
    (Model Rig, string Expression, int Height, string Key, byte[]? Drawn) Find(string model, string expression, int requestedHeight)
    {
        lock (cache)
        {
            if (!models.TryGetValue(model, out var rig))
            {
                var json = File.ReadAllText(Path.Combine(folder, model + ".json"));
                rig = models[model] = JsonSerializer.Deserialize<Model>(json, options)!;
            }
            if (!rig.Poses.ContainsKey(expression)) expression = rig.Poses.ContainsKey("01") ? "01" : "default";
            int height = still ? 864 : SelectHeight(requestedHeight);
            var key = model + "/" + expression + "/" + height;
            return (rig, expression, height, key, cache.GetValueOrDefault(key));
        }
    }

    // Wait without holding a server thread, and stop once the reader has left.
    // Returns null if too many pictures are waiting.
    public async Task<byte[]?> RenderAsync(string model, string expression, int requestedHeight, CancellationToken cancel)
    {
        if (Find(model, expression, requestedHeight).Drawn is { } drawn) return drawn;
        if (Interlocked.Increment(ref queued) > MaxQueue)
        {
            Interlocked.Decrement(ref queued);
            return null;
        }
        try
        {
            await turn.WaitAsync(cancel);
            try { return Render(model, expression, requestedHeight, cancel); }
            finally { turn.Release(); }
        }
        finally { Interlocked.Decrement(ref queued); }
    }

    // Draws one picture at a time. The server goes through RenderAsync.
    public byte[] Render(string model, string expression, int requestedHeight = 1664, CancellationToken cancel = default)
    {
        (var rig, expression, int height, var key, var drawn) = Find(model, expression, requestedHeight);
        if (drawn != null) return drawn;
        float scale = still ? .5f : height / 1664f;
        // Some characters reach far to the side, for instance with a weapon. Nothing past 2200 is ever on the screen.
        float reach = 1024;
        if (!still)
            foreach (int i in rig.Poses[expression])
                for (int x = 0; x < rig.Layers[i].Xy.Length; x += 2) reach = Math.Max(reach, Math.Abs(rig.Layers[i].Xy[x]));
        int width = still ? 1536 : 2 * (int)MathF.Round(Math.Min(reach, 2200) * scale);
        var pixels = new byte[width * height * 4];
        var light = still ? new float[pixels.Length] : null;
        if (still)
        {
            // The same names as in live2d_voices.py.
            string[] names = model.EndsWith("_home") ? [model[..^5] + "_bg", model + "_background", model[..^5] + "bg_home"] : [];
            if (names.Select(name => Path.Join(folder, name + ".json")).FirstOrDefault(File.Exists) is { } bg)
                Draw(JsonSerializer.Deserialize<Model>(File.ReadAllText(bg), options)!);
        }
        Draw(rig);
        if (light != null) Develop(light, pixels);
        void Draw(Model data)
        {
            foreach (int i in data.Poses[expression])
            {
                var layer = data.Layers[i];
                var sheet = Texture(layer.Page);
                cancel.ThrowIfCancellationRequested();
                for (int t = 0; t < layer.Triangles.Length; t += 3)
                    Triangle(pixels, light, width, height, scale, sheet, layer, layer.Triangles[t] * 2, layer.Triangles[t + 1] * 2, layer.Triangles[t + 2] * 2);
            }
        }
        cancel.ThrowIfCancellationRequested();
        IntPtr output;
        var size = still
            ? WebPEncodeRGBA(pixels, width, height, width * 4, 90, out output)
            : WebPEncodeLosslessRGBA(pixels, width, height, width * 4, out output);
        var image = Copy(output, checked((int)size));
        lock (cache)
        {
            if (cache.Count >= 60) cache.Remove(cache.Keys.First());
            return cache[key] = image;
        }
    }

    public static int SelectHeight(int requested) => requested switch
    {
        <= 832 => 832,
        <= 1248 => 1248,
        <= 1664 => 1664,
        <= 2496 => 2496,
        _ => 3328
    };

    // Sample in premultiplied alpha so transparent atlas padding cannot leave
    // dark or colored fringes on the character's outline.
    static void Sample(Sheet src, float x, float y, float[] levels, Span<float> rgba)
    {
        x = Math.Clamp(x - .5f, 0, src.Width - 1);
        y = Math.Clamp(y - .5f, 0, src.Height - 1);
        int x0 = (int)x, y0 = (int)y;
        int x1 = Math.Min(x0 + 1, src.Width - 1), y1 = Math.Min(y0 + 1, src.Height - 1);
        float dx = x - x0, dy = y - y0;
        rgba.Clear();
        Accumulate(src.Pixels, (x0 + y0 * src.Width) * 4, (1 - dx) * (1 - dy), levels, rgba);
        Accumulate(src.Pixels, (x1 + y0 * src.Width) * 4, dx * (1 - dy), levels, rgba);
        Accumulate(src.Pixels, (x0 + y1 * src.Width) * 4, (1 - dx) * dy, levels, rgba);
        Accumulate(src.Pixels, (x1 + y1 * src.Width) * 4, dx * dy, levels, rgba);
    }
    static void Accumulate(byte[] pixels, int p, float weight, float[] levels, Span<float> rgba)
    {
        float alpha = pixels[p + 3] * weight / 255;
        rgba[0] += levels[pixels[p]] * alpha;
        rgba[1] += levels[pixels[p + 1]] * alpha;
        rgba[2] += levels[pixels[p + 2]] * alpha;
        rgba[3] += alpha;
    }

    // The game mixes the layers of a lobby in linear light. Mixing the plain values instead makes every glow
    // far too strong. The characters in stories keep the plain values.
    static readonly float[] Plain = [.. Enumerable.Range(0, 256).Select(v => (float)v)];
    static readonly float[] Linear = [.. Plain.Select(v => v / 255).Select(v => v <= .04045f ? v / 12.92f : MathF.Pow((v + .055f) / 1.055f, 2.4f))];

    // Premultiplied, from 0 to 1. Added light may go past that.
    static void Mix(Span<float> to, Span<float> rgba, Layer l)
    {
        float alpha = rgba[3] * l.Opacity;
        for (int k = 0; k < 3; k++)
        {
            float color = rgba[k] * l.Opacity;
            to[k] = l.Blend switch
            {
                "multiply" => to[k] * (1 - alpha + color),
                "screen" => to[k] + color * (1 - Math.Min(to[k], 1)),
                _ => l.Add ? to[k] + color : to[k] * (1 - alpha) + color
            };
        }
        if (l.Blend != "multiply") to[3] += alpha * (1 - to[3]);
    }
    static void Develop(float[] light, byte[] pixels)
    {
        for (int p = 0; p < pixels.Length; p += 4)
        {
            float alpha = light[p + 3];
            if (alpha <= 0) continue;
            for (int k = 0; k < 3; k++)
            {
                float v = Math.Min(light[p + k] / alpha, 1);
                pixels[p + k] = (byte)(255 * (v <= .0031308f ? v * 12.92f : 1.055f * MathF.Pow(v, 1 / 2.4f) - .055f) + .5f);
            }
            pixels[p + 3] = (byte)(255 * alpha + .5f);
        }
    }

    // Each shared mesh edge belongs to one triangle. This avoids drawing
    // translucent pixels twice along the diagonal between adjacent triangles.
    static bool Covers(float edge, float dx, float dy) =>
        edge > 0 || (edge == 0 && (dy < 0 || (dy == 0 && dx > 0)));

    static void Triangle(byte[] dst, float[]? light, int width, int height, float scale, Sheet src, Layer l, int a, int b, int c)
    {
        float X(int i) => width / 2 + l.Xy[i] * scale;
        float Y(int i) => height - l.Xy[i + 1] * scale;
        float x0 = X(a), y0 = Y(a), x1 = X(b), y1 = Y(b), x2 = X(c), y2 = Y(c);
        float det = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2);
        if (Math.Abs(det) < .001f) return;
        if (det < 0)
        {
            (b, c) = (c, b);
            (x1, x2) = (x2, x1);
            (y1, y2) = (y2, y1);
            det = -det;
        }
        int left = Math.Max(0, (int)Math.Min(x0, Math.Min(x1, x2))), right = Math.Min(width - 1, (int)Math.Max(x0, Math.Max(x1, x2)));
        int top = Math.Max(0, (int)Math.Min(y0, Math.Min(y1, y2))), bottom = Math.Min(height - 1, (int)Math.Max(y0, Math.Max(y1, y2)));
        Span<float> rgba = stackalloc float[4];
        for (int y = top; y <= bottom; y++)
            for (int x = left; x <= right; x++)
            {
                float e0 = (y1 - y2) * (x + .5f - x2) + (x2 - x1) * (y + .5f - y2);
                float e1 = (y2 - y0) * (x + .5f - x2) + (x0 - x2) * (y + .5f - y2);
                float e2 = (y0 - y1) * (x + .5f - x1) + (x1 - x0) * (y + .5f - y1);
                if (!Covers(e0, x2 - x1, y2 - y1) || !Covers(e1, x0 - x2, y0 - y2) || !Covers(e2, x1 - x0, y1 - y0)) continue;
                float u = e0 / det, v = e1 / det, w = e2 / det;
                Sample(src, (l.Uv[a] * u + l.Uv[b] * v + l.Uv[c] * w) * src.AcrossScale,
                    (l.Uv[a + 1] * u + l.Uv[b + 1] * v + l.Uv[c + 1] * w) * src.DownScale, light == null ? Plain : Linear, rgba);
                int to = (x + y * width) * 4;
                float alpha = rgba[3] * l.Opacity;
                if (alpha <= 0) continue;
                if (light != null)
                {
                    Mix(light.AsSpan(to, 4), rgba, l);
                    continue;
                }
                float old = dst[to + 3] * (1 - alpha) / 255, total = alpha + old;
                for (int k = 0; k < 3; k++)
                {
                    float color = rgba[k] * l.Opacity;
                    dst[to + k] = (byte)Math.Clamp(l.Add ? dst[to + k] + color : (color + dst[to + k] * old) / total, 0, 255);
                }
                dst[to + 3] = (byte)(255 * total + .5f);
            }
    }
}
