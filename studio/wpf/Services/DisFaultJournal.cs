using System;
using System.Collections.Generic;
using System.Linq;

namespace MotronicStudio.Wpf.Services;

/// <summary>
/// In-memory timestamped BMW DIS fault &amp; short-test event journal.
/// Preserves honest firmware statuses (OK / READ / ACK / REPLY / NAK_0x0A / UNAVAILABLE).
/// </summary>
public sealed class DisFaultJournal
{
    public sealed record Entry(DateTime TimestampLocal, string Code, string Status, string Detail);

    private readonly object _sync = new();
    private readonly List<Entry> _entries = new();
    private const int MaxEntries = 200;

    public void Add(string code, string status, string detail)
    {
        lock (_sync)
        {
            _entries.Add(new Entry(DateTime.Now, code, status, detail));
            if (_entries.Count > MaxEntries) _entries.RemoveAt(0);
        }
    }

    public void Clear()
    {
        lock (_sync) _entries.Clear();
    }

    public IReadOnlyList<Entry> Snapshot()
    {
        lock (_sync) return _entries.ToArray();
    }

    public string FormatRecent(int maxCount = 6)
    {
        lock (_sync)
        {
            if (_entries.Count == 0) return "Журнал пуст.";
            var tail = _entries.Skip(Math.Max(0, _entries.Count - maxCount)).Reverse();
            return string.Join("\n", tail.Select(e => $"{e.TimestampLocal:HH:mm:ss} [{e.Status}] {e.Code}: {e.Detail}"));
        }
    }
}
