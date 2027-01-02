// JSON contracts shared by the offline compiler and viewer.
sealed record FanLine(string? Text, Subtitle? Timed, string? Name = null, string? Club = null, bool? AdaptedChoices = null);
sealed record FanEntry(string? Book, string? Chapter, string? Title, string? MomoStatus,
    string? VolumeDescription, string? ChapterDescription);
sealed record FanItem(string? Name, string? Description);
// Text of the Student Info popup by student, by the item's localization ID and by row of CharacterDialog.
sealed record FanStudents(Dictionary<string, Dictionary<string, string>>? Profiles, Dictionary<string, FanItem>? Items,
    Dictionary<string, string>? Lines = null);
sealed class FanInput
{
    public required Dictionary<long, Dictionary<int, string>> Groups { get; init; }
    public Dictionary<string, string> Messages { get; init; } = [];
    public Dictionary<int, string> Statuses { get; init; } = [];
    public Dictionary<int, string> Personal { get; init; } = [];
    public required string Fallback { get; init; }
    public Dictionary<int, string> Speakers { get; init; } = [];
    public Dictionary<int, string> Clubs { get; init; } = [];
    public Dictionary<string, int> UiKeys { get; init; } = [];
    public Dictionary<int, string> Labels { get; init; } = [];
    public Dictionary<int, string> Names { get; init; } = [];
}
sealed record FanScene(string Digest, Dictionary<int, FanLine> Lines);
sealed record FanTypography(string? Font, double? DialogueScale, double? CaptionScale);
sealed record FanPack(string Id, string Name, string Language, string Fallback,
    Dictionary<long, FanScene> Scenes, Dictionary<string, FanEntry>? Entries, Dictionary<string, FanScene>? Chats,
    Dictionary<string, string>? Labels, Dictionary<string, FanItem>? Items, FanTypography? Typography,
    string? ImportFolder = null, Dictionary<string, string?>? LibrarySignature = null, FanStudents? Students = null);
