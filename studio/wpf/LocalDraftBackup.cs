using System;
using System.IO;

namespace MotronicStudio.Wpf;

// Local text export only. No project, engine or transport dependencies.
internal static class LocalDraftBackup
{
    internal static void SaveText(string destination, string contents)
    {
        var target = Path.GetFullPath(destination);
        var folder = Path.GetDirectoryName(target) ?? throw new ArgumentException("Недопустимый путь локального экспорта.", nameof(destination));
        var candidate = Path.Combine(folder, ".motronic-draft-" + Guid.NewGuid().ToString("N") + ".tmp");
        string? staging = null;
        try
        {
            // CreateNew also prevents accidentally treating an existing file as our staging file.
            using (var stream = new FileStream(candidate, FileMode.CreateNew, FileAccess.Write, FileShare.None))
            {
                staging = candidate;
                using var writer = new StreamWriter(stream);
                writer.Write(contents);
            }
            // The complete text is closed before replacing the destination in the same folder.
            File.Move(candidate, target, overwrite: true);
            staging = null;
        }
        finally
        {
            if (staging != null)
                try { File.Delete(staging); } catch (IOException) { } catch (UnauthorizedAccessException) { }
        }
    }
}
