using System.Text.Json.Serialization;

// Radio: seen over a transmission, drawn blue with moving lines.
sealed record Actor(string Name, string Club, string Model, bool Radio);
// Effect: the emote beside a character (action "em"), or what to set off at one (action "fx"), or at X, Y from the middle of the screen if there is no slot.
sealed record Cue(int Slot, string Model, string Face, string Action, bool Radio, string? Effect = null, int X = 0, int Y = 0);
// How one background gives way to the next: the screen fades to black or white and back, or one picture melts into
// the other, or a black sheet is drawn across the screen: 1 to the right, -1 to the left. In milliseconds.
sealed record Fade(bool White, bool Cross, int Out, int In, int? Swipe);
// Where the script points the camera on an ordinary picture: the middle and the width of the view, in units of which every
// picture is 3160 wide, y up. It gets there evenly in Time milliseconds, or at once.
sealed record Camera(int X, int Y, int Width, int Time);
// A timed subtitle: pause for Wait milliseconds, then type Text, white unless it has a colour. Position is its left end, or the middle or right end
// by Align. A smooth one fades in and an instant one is simply there, instead of being typed.
sealed record Part(int Wait, string Text, string? Colour, bool Bold, bool Italic);
sealed record LogEntry(string Text, string? Name);
sealed record Subtitle(int X, int Y, int Size, List<Part> Parts, string? Align, string? Style, LogEntry[]? Log);
// A song can have a second version for Korean.
sealed record Song(string File, string? Korean);
sealed record TouchArea(int X, int Y, int Width, int Height);
sealed class Step
{
    public int FontSize { get; set; }
    [JsonIgnore] public int Pivot { get; set; }
    [JsonIgnore] public int Jump { get; set; }
    [JsonIgnore] public bool Question { get; set; }
    public TouchArea? Touch { get; set; }
    public int Retry { get; set; }
    public int Branch { get; set; }
    public string? Bg { get; set; }
    public string? Anim { get; set; }
    public double Zoom { get; set; }
    public Fade? Fade { get; set; }
    public string[]? Weather { get; set; } // Effects over the picture from here on, such as rain. Empty: none.
    public Camera? Camera { get; set; }
    public bool Shake { get; set; }
    // The script hides or brings back the menu around passages that play by themselves.
    public string? Menu { get; set; }
    // The script takes the last line's box away during a pause.
    public bool Boxless { get; set; }
    public string? Music { get; set; }
    public string? MusicKorean { get; set; }
    public string? Popup { get; set; }
    public string? Sound { get; set; }
    public string? Video { get; set; }
    public string? Type { get; set; }
    public string? Text { get; set; }
    public string? Name { get; set; }
    public string? Club { get; set; }
    public string? Korean { get; set; }
    public string? Japanese { get; set; }
    public int Speaker { get; set; }
    public List<Cue>? Cues { get; set; }
    public int Wait { get; set; }
    public Subtitle? Timed { get; set; }
    public bool Clear { get; set; }
    public void Cue(int slot, string model = "", string face = "", string action = "", bool radio = false) =>
        (Cues ??= []).Add(new(slot, model, face, action, radio));
}
