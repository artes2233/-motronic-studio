using System;
using System.Collections.Generic;
using System.Collections.ObjectModel;

namespace MotronicStudio.Wpf.Models;

// Application presentation only. No transport, launcher, device or simulation implementation.
// The caller may supply an already-qualified named snapshot provider, not a way to qualify one.
internal enum NamedSampleOrigin
{
    Unknown = 0,
    Model,
    Virtual,
    Fixture,
    Archive
}

// A token belongs to one existing application session. The label is for display only;
// equality is deliberately reference identity, not the reusable textual label.
internal sealed class NamedSessionOwner
{
    internal string Label { get; }
    internal NamedSampleOrigin Origin { get; }

    internal NamedSessionOwner(string label, NamedSampleOrigin origin)
    {
        if (string.IsNullOrWhiteSpace(label) || label.Length > 128)
            throw new ArgumentException("Missing or overlong session display label.", nameof(label));
        if (!Enum.IsDefined(origin) || origin == NamedSampleOrigin.Unknown)
            throw new ArgumentOutOfRangeException(nameof(origin));
        Label = label;
        Origin = origin;
    }
}

// Already-decoded display values only. No commands, addresses, mutable buffers or raw payloads.
internal readonly record struct NamedDisplayObservation(string Name, double Value, string Unit);

// Passive status receipt, not an operation or a dispatcher key. The receipt is
// eligible only in the exact immutable publication in which it was observed.
internal readonly record struct NamedJobStatusObservation(
    string Name, string Status, NamedSessionOwner Owner, long Sequence, DateTimeOffset ObservedUtc);

internal sealed class NamedObservationFrame
{
    internal NamedSessionOwner Owner { get; }
    internal NamedSampleOrigin Origin { get; }
    internal long Sequence { get; }
    internal DateTimeOffset ObservedUtc { get; }
    internal IReadOnlyList<NamedDisplayObservation> Observations { get; }
    internal IReadOnlyList<NamedJobStatusObservation> JobStatuses { get; }

    internal NamedObservationFrame(
        NamedSessionOwner owner,
        NamedSampleOrigin origin,
        long sequence,
        DateTimeOffset observedUtc,
        IEnumerable<NamedDisplayObservation> observations)
        : this(owner, origin, sequence, observedUtc, observations, Array.Empty<NamedJobStatusObservation>()) { }

    internal NamedObservationFrame(
        NamedSessionOwner owner, NamedSampleOrigin origin, long sequence, DateTimeOffset observedUtc,
        IEnumerable<NamedDisplayObservation> observations, IEnumerable<NamedJobStatusObservation> jobStatuses)
    {
        Owner = owner ?? throw new ArgumentNullException(nameof(owner));
        if (!Enum.IsDefined(origin) || origin == NamedSampleOrigin.Unknown)
            throw new ArgumentOutOfRangeException(nameof(origin));
        if (sequence <= 0) throw new ArgumentOutOfRangeException(nameof(sequence));
        ArgumentNullException.ThrowIfNull(observations);
        var copy = new List<NamedDisplayObservation>();
        var names = new HashSet<string>(StringComparer.Ordinal);
        foreach (var item in observations)
        {
            if (copy.Count >= 64 || string.IsNullOrWhiteSpace(item.Name) || item.Name.Length > 64 ||
                item.Name != item.Name.Trim() || item.Unit is null || item.Unit.Length > 32 ||
                !double.IsFinite(item.Value) || !names.Add(item.Name))
                throw new ArgumentException("Invalid or duplicate named display observation.", nameof(observations));
            copy.Add(item);
        }
        ArgumentNullException.ThrowIfNull(jobStatuses);
        var statuses = new List<NamedJobStatusObservation>();
        var statusNames = new HashSet<string>(StringComparer.Ordinal);
        foreach (var item in jobStatuses)
        {
            if (statuses.Count >= 34 || !ValidToken(item.Name, 64) || !ValidToken(item.Status, 32)
                || !statusNames.Add(item.Name) || !ReferenceEquals(item.Owner, Owner)
                || item.Sequence != sequence || item.ObservedUtc != observedUtc)
                throw new ArgumentException("Invalid, duplicate or mismatched status receipt.", nameof(jobStatuses));
            statuses.Add(item);
        }
        if (copy.Count == 0 && statuses.Count == 0)
            throw new ArgumentException("No named display observations.", nameof(observations));
        JobStatuses = statuses.AsReadOnly();
        Origin = origin;
        Sequence = sequence;
        ObservedUtc = observedUtc.ToUniversalTime();
        // The caller's mutable collection is never exposed or retained.
        Observations = new ReadOnlyCollection<NamedDisplayObservation>(copy);
    }

    private static bool ValidToken(string? text, int limit)
    {
        if (string.IsNullOrEmpty(text) || text.Length > limit) return false;
        foreach (char c in text)
            if (!(char.IsAsciiLetterOrDigit(c) || c == '_')) return false;
        return true;
    }
}

// One atomic, immutable publication. A null frame indicates unavailable current data.
// Both the publication owner and the frame's own owner must match the existing session token.
internal sealed class NamedObservationPublication
{
    internal NamedSessionOwner Owner { get; }
    internal NamedObservationFrame? Frame { get; }

    internal NamedObservationPublication(NamedSessionOwner owner, NamedObservationFrame? frame)
    {
        Owner = owner ?? throw new ArgumentNullException(nameof(owner));
        Frame = frame;
    }
}

// The only allowed dependency is the latest already-produced immutable publication.
// Implementing this interface is NOT evidence of a real source or its qualification.
// This module neither discovers nor registers a provider and never triggers acquisition.
internal interface IQualifiedNamedSnapshotProvider
{
    NamedObservationPublication? LatestPublication { get; }
}

internal enum NamedSessionViewStatus
{
    Unavailable,
    AcceptedNew,
    CurrentUnchanged,
    WrongOwner,
    WrongOrigin,
    Stale,
    FutureTimestamp,
    OutOfOrder,
    Replay,
    NonMonotonicTime,
    ProviderFault,
    Closed
}

internal readonly record struct NamedSessionView(NamedSessionViewStatus Status, NamedObservationFrame? Frame)
{
    // A presentation acceptance flag, NOT a native execution/qualification claim.
    internal bool HasCurrentPresentation => Frame != null &&
        (Status == NamedSessionViewStatus.AcceptedNew || Status == NamedSessionViewStatus.CurrentUnchanged);
}

internal sealed class QualifiedReadOnlySessionView
{
    private readonly NamedSessionOwner _owner;
    private readonly IQualifiedNamedSnapshotProvider? _provider;
    private readonly TimeSpan _maximumAge;
    private readonly Func<DateTimeOffset> _utcNow;
    private readonly object _sync = new();
    private long? _lastAcceptedSequence;
    private DateTimeOffset? _lastAcceptedObservationUtc;
    private NamedObservationFrame? _current;
    private bool _enabled = true;
    private bool _closed;

    // No default provider or dynamic registration: bind only an existing owner and a
    // provider that has already been qualified elsewhere. Null always means unavailable.
    internal QualifiedReadOnlySessionView(
        NamedSessionOwner existingVirtualOwner,
        IQualifiedNamedSnapshotProvider? alreadyQualifiedProvider,
        TimeSpan maximumAge,
        Func<DateTimeOffset>? utcNow = null)
    {
        _owner = existingVirtualOwner ?? throw new ArgumentNullException(nameof(existingVirtualOwner));
        if (_owner.Origin != NamedSampleOrigin.Virtual)
            throw new ArgumentException("Expected an existing virtual session owner.", nameof(existingVirtualOwner));
        if (maximumAge <= TimeSpan.Zero || maximumAge > TimeSpan.FromMinutes(5))
            throw new ArgumentOutOfRangeException(nameof(maximumAge));
        _provider = alreadyQualifiedProvider;
        _maximumAge = maximumAge;
        _utcNow = utcNow ?? (() => DateTimeOffset.UtcNow);
    }

    // Disable presentation during a source switch or known absence. This is only a
    // local view state; it neither starts nor stops an external source. Re-enabling
    // does not reset the accepted sequence or restore any previous frame.
    internal void SetPresentationEnabled(bool enabled)
    {
        lock (_sync)
        {
            if (_closed) return;
            _enabled = enabled;
            if (!enabled) _current = null;
        }
    }

    internal void Close()
    {
        lock (_sync)
        {
            _closed = true;
            _enabled = false;
            _current = null;
        }
    }

    // Each UI refresh must ask for a fresh view result. A previous returned object
    // is not a source of current truth once this method reports no current data.
    internal NamedSessionView Read()
    {
        lock (_sync)
        {
            if (_closed) return Clear(NamedSessionViewStatus.Closed);
            if (!_enabled || _provider is null) return Clear(NamedSessionViewStatus.Unavailable);

            NamedObservationPublication? publication;
            DateTimeOffset now;
            try
            {
                // Contract: this property reads already-available immutable data only.
                publication = _provider.LatestPublication;
                now = _utcNow().ToUniversalTime();
            }
            catch (Exception ex) when (ex is InvalidOperationException || ex is TimeoutException)
            {
                return Clear(NamedSessionViewStatus.ProviderFault);
            }

            if (publication is null) return Clear(NamedSessionViewStatus.Unavailable);
            if (!ReferenceEquals(publication.Owner, _owner)) return Clear(NamedSessionViewStatus.WrongOwner);
            var frame = publication.Frame;
            if (frame is null) return Clear(NamedSessionViewStatus.Unavailable);
            if (!ReferenceEquals(frame.Owner, _owner)) return Clear(NamedSessionViewStatus.WrongOwner);
            if (frame.Origin != NamedSampleOrigin.Virtual)
                return Clear(NamedSessionViewStatus.WrongOrigin);
            if (frame.ObservedUtc > now) return Clear(NamedSessionViewStatus.FutureTimestamp);
            if (now - frame.ObservedUtc > _maximumAge) return Clear(NamedSessionViewStatus.Stale);

            if (_lastAcceptedSequence is long lastSequence)
            {
                if (frame.Sequence < lastSequence) return Clear(NamedSessionViewStatus.OutOfOrder);
                if (frame.Sequence == lastSequence)
                {
                    // Polling an unchanged immutable current object within the freshness
                    // window is allowed but is NOT a newly received result.
                    if (ReferenceEquals(frame, _current))
                        return new NamedSessionView(NamedSessionViewStatus.CurrentUnchanged, frame);
                    return Clear(NamedSessionViewStatus.Replay);
                }
                if (_lastAcceptedObservationUtc is DateTimeOffset lastTime && frame.ObservedUtc < lastTime)
                    return Clear(NamedSessionViewStatus.NonMonotonicTime);
            }

            _lastAcceptedSequence = frame.Sequence;
            _lastAcceptedObservationUtc = frame.ObservedUtc;
            _current = frame;
            return new NamedSessionView(NamedSessionViewStatus.AcceptedNew, frame);
        }
    }

    private NamedSessionView Clear(NamedSessionViewStatus status)
    {
        // Keep the sequence/time boundary for this owner; a temporary loss must not
        // make its previously accepted or older data eligible again.
        _current = null;
        return new NamedSessionView(status, null);
    }
}
