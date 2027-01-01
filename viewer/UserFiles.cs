// Serialize settings writes and progress read/modify/write operations.
sealed partial class UserFiles(string directory)
{
    readonly string settings = Path.Combine(directory, "settings.json");
    readonly string progress = Path.Combine(directory, "progress.json");
    readonly SemaphoreSlim writing = new(1);
}
