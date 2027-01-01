// IDs are scoped by category and then by book. A student's book ID is the
// conversation ID (t + CharacterId), shared by all their relationship stories.
sealed record Episode(string Id, string Category, string BookId, string ChapterId,
    string Book, string Chapter, string Title,
    long[] Groups, string Art, string Icon = "", string? Kind = null, Battle? Battle = null, string? BannerKey = null,
    int EpisodeNumber = 0, string? VolumeDescription = null, string? ChapterDescription = null, string? MomoStatus = null, string? Birthday = null);

static class Categories
{
    public const string MainStory = "Main Story";
    public const string Events = "Events";
    public const string GroupStories = "Group Stories";
    public const string MiniStories = "Mini Stories";
    public const string MomoTalk = "MomoTalk";
    public const string TaskStories = "Task Stories";
}
