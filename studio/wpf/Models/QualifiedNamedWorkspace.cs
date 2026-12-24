using System;
using System.Collections.Generic;
using System.Linq;

namespace MotronicStudio.Wpf.Models;

// Display history only. Each entry contains only channels admitted by the existing
// strict name/unit projection, never the frame, commands, or an acquisition interface.
internal sealed record NamedHistorySample(
    NamedPresentationIdentity Identity, IReadOnlyList<NamedDisplayObservation> Values);

internal sealed record NamedWorkspaceSnapshot(
    NamedSessionViewStatus Status, NamedDiagnosticPresentation Diagnostics,
    JobStatusDisplay Jobs, IReadOnlyList<NamedHistorySample> History);

// A single UI-dispatcher owner reads the existing gate exactly once per selected refresh.
// Give all consumers the same returned snapshot; do not poll separately for each window.
// History is explicitly historical, not a fallback for absent channels in Diagnostics.
internal sealed class QualifiedNamedWorkspace
{
    private readonly QualifiedReadOnlySessionView? _gate;
    private readonly int _capacity;
    private readonly Queue<NamedHistorySample> _samples = new();
    private IReadOnlyList<NamedHistorySample> _history = Array.Empty<NamedHistorySample>();
    private bool _selected;
    private bool _closed;

    internal QualifiedNamedWorkspace(QualifiedReadOnlySessionView? gate, int capacity = 128)
    {
        if (capacity < 1 || capacity > 2048) throw new ArgumentOutOfRangeException(nameof(capacity));
        _gate = gate;
        _capacity = capacity;
    }

    internal void Select(bool virtualSelected)
    {
        if (_closed) return;
        _selected = virtualSelected;
        _gate?.SetPresentationEnabled(virtualSelected);
        if (!virtualSelected) ClearHistory();
    }

    internal NamedWorkspaceSnapshot Refresh()
    {
        NamedSessionView? view = _closed ? new NamedSessionView(NamedSessionViewStatus.Closed, null)
            : _selected ? _gate?.Read() : null;
        var diagnostics = QualifiedNamedDiagnosticsPresentation.Build(_selected, view);
        var jobs = QualifiedNamedDiagnosticsPresentation.BuildJobStatuses(_selected, view);

        if (view is not { HasCurrentPresentation: true })
        {
            ClearHistory();
        }
        else if (view.Value.Status == NamedSessionViewStatus.AcceptedNew &&
                 diagnostics.Identity is { } identity)
        {
            // A just-accepted frame with only statuses or invalid units does not
            // manufacture a numeric sample. Polling CurrentUnchanged never appends.
            var values = diagnostics.Rows.Where(r => r.Observation.HasValue)
                .Select(r => r.Observation.GetValueOrDefault()).ToArray();
            if (_samples.Count == _capacity) _samples.Dequeue();
            _samples.Enqueue(new NamedHistorySample(identity, Array.AsReadOnly(values)));
            _history = Array.AsReadOnly(_samples.ToArray());
        }
        return new(view?.Status ?? NamedSessionViewStatus.Unavailable, diagnostics, jobs, _history);
    }

    internal void Close()
    {
        _closed = true;
        _gate?.Close();
        ClearHistory();
    }

    private void ClearHistory()
    {
        _samples.Clear();
        _history = Array.Empty<NamedHistorySample>();
    }
}
