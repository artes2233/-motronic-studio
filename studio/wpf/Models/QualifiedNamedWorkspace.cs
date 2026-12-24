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

// A receipt for an unrelated channel must not light a gauge. Indices match the
// permanent workspace strip; local-only fields (including TPS % / AFR) stay blank.
// In particular, an angle reported by diagnostics is not the plant's final spark.
internal sealed record NamedStripReadout(string? Rpm, string? Coolant, string? Battery)
{
    internal int Count => (Rpm is null ? 0 : 1) + (Coolant is null ? 0 : 1) + (Battery is null ? 0 : 1);
    internal string ValueAt(int index) => (index switch { 0 => Rpm, 6 => Coolant, 8 => Battery, _ => null }) ?? "—";

    internal static NamedStripReadout Project(NamedWorkspaceSnapshot shot)
    {
        string? rpm = null, coolant = null, battery = null;
        if (shot.Diagnostics.Identity is not null &&
            shot.Status is NamedSessionViewStatus.AcceptedNew or NamedSessionViewStatus.CurrentUnchanged)
        {
            foreach (var row in shot.Diagnostics.Rows)
            {
                if (!row.HasValue || row.Observation is not { } value) continue;
                string number = value.Value.ToString("R", System.Globalization.CultureInfo.InvariantCulture);
                switch (value.Name, value.Unit)
                {
                    case ("STATUS_MOTORDREHZAHL", "1/min") when value.Value >= 0: rpm = number; break;
                    case ("STATUS_MOTORTEMPERATUR", "Grad C"): coolant = number + " °C"; break;
                    case ("STATUS_UBATT", "V") when value.Value >= 0: battery = number + " В"; break;
                }
            }
        }
        return new(rpm, coolant, battery);
    }
}
