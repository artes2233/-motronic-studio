using MotronicStudio.Wpf.Models;

int assertions = 0;
void Check(bool condition, string description)
{
    if (!condition) throw new InvalidOperationException(description);
    assertions++;
}

void ExpectArgumentError(Action action, string description)
{
    try { action(); }
    catch (ArgumentException) { Check(true, description); return; }
    throw new InvalidOperationException(description + ": invalid input accepted");
}

void NoFrame(NamedSessionView view, NamedSessionViewStatus status, string description)
{
    Check(view.Status == status && view.Frame is null && !view.HasCurrentPresentation, description);
}

var now = new DateTimeOffset(2026, 1, 1, 0, 0, 0, TimeSpan.Zero);
var maximumAge = TimeSpan.FromSeconds(2);
DateTimeOffset Clock() => now;
var owner = new NamedSessionOwner("neutral-session", NamedSampleOrigin.Virtual);
var other = new NamedSessionOwner("neutral-session", NamedSampleOrigin.Virtual);
var neutral = new[] { new NamedDisplayObservation("alpha", 1.25, "u"), new NamedDisplayObservation("beta", 2.5, "") };

NamedObservationFrame Frame(NamedSessionOwner token, long sequence, DateTimeOffset at,
    NamedSampleOrigin origin = NamedSampleOrigin.Virtual) =>
    new(token, origin, sequence, at, neutral);

void Publish(NeutralFixtureProvider provider, NamedSessionOwner token, NamedObservationFrame? frame) =>
    provider.Publication = new NamedObservationPublication(token, frame);

var noProvider = new QualifiedReadOnlySessionView(owner, null, maximumAge, Clock);
NoFrame(noProvider.Read(), NamedSessionViewStatus.Unavailable, "missing provider remains unavailable");
ExpectArgumentError(() => new QualifiedReadOnlySessionView(
    new NamedSessionOwner("neutral-model", NamedSampleOrigin.Model), null, maximumAge, Clock), "nonvirtual owner rejected");
ExpectArgumentError(() => new QualifiedReadOnlySessionView(owner, null, TimeSpan.Zero, Clock), "invalid age rejected");
ExpectArgumentError(() => new NamedObservationFrame(owner, NamedSampleOrigin.Virtual, 0, now, neutral), "invalid sequence rejected");
ExpectArgumentError(() => new NamedObservationFrame(owner, NamedSampleOrigin.Virtual, 1, now,
    Array.Empty<NamedDisplayObservation>()), "empty display frame rejected");
ExpectArgumentError(() => new NamedObservationFrame(owner, NamedSampleOrigin.Virtual, 1, now,
    new[] { neutral[0], neutral[0] }), "duplicate display name rejected");
ExpectArgumentError(() => new NamedObservationFrame(owner, NamedSampleOrigin.Virtual, 1, now,
    new[] { new NamedDisplayObservation("alpha", double.NaN, "u") }), "nonfinite observation rejected");

var fixture = new NeutralFixtureProvider();
var gate = new QualifiedReadOnlySessionView(owner, fixture, maximumAge, Clock);
NoFrame(gate.Read(), NamedSessionViewStatus.Unavailable, "empty publication cannot produce a result");

// No device or model/ECU session exists in this test. Virtual is solely a neutral
// test input for the acceptance branch of an application presentation contract.
var sourceList = new[] { new NamedDisplayObservation("alpha", 1.25, "u") };
var f1 = new NamedObservationFrame(owner, NamedSampleOrigin.Virtual, 1, now.AddSeconds(-1), sourceList);
sourceList[0] = new NamedDisplayObservation("alpha", 99, "u");
Check(f1.Observations.Count == 1 && f1.Observations[0].Value == 1.25, "publication values copied immutably");
Check(f1.Observations is IList<NamedDisplayObservation> readOnly && readOnly.IsReadOnly, "publication collection read-only");
Publish(fixture, owner, f1);
var first = gate.Read();
Check(first.Status == NamedSessionViewStatus.AcceptedNew && first.HasCurrentPresentation &&
      ReferenceEquals(first.Frame, f1), "current owner, origin, sequence and age accepted by fixture gate");
var unchanged = gate.Read();
Check(unchanged.Status == NamedSessionViewStatus.CurrentUnchanged && ReferenceEquals(unchanged.Frame, f1),
    "unchanged current immutable frame is not a new result");

Publish(fixture, owner, Frame(owner, 1, now.AddSeconds(-.1)));
NoFrame(gate.Read(), NamedSessionViewStatus.Replay, "equal sequence with different frame rejected");
Publish(fixture, owner, f1);
NoFrame(gate.Read(), NamedSessionViewStatus.Replay, "cleared current frame cannot reappear as new");
var f2 = Frame(owner, 2, now.AddSeconds(-.5));
Publish(fixture, owner, f2);
Check(gate.Read().Status == NamedSessionViewStatus.AcceptedNew, "next sequence accepted");
Publish(fixture, owner, Frame(owner, 1, now));
NoFrame(gate.Read(), NamedSessionViewStatus.OutOfOrder, "older sequence rejected despite fresh timestamp");
Publish(fixture, owner, f2);
NoFrame(gate.Read(), NamedSessionViewStatus.Replay, "order failure clears current without resetting boundary");

Publish(fixture, owner, Frame(owner, 3, now.AddSeconds(-.9)));
NoFrame(gate.Read(), NamedSessionViewStatus.NonMonotonicTime, "higher sequence with older observation time rejected");
var f3 = Frame(owner, 3, now.AddSeconds(-.4));
Publish(fixture, owner, f3);
Check(gate.Read().Status == NamedSessionViewStatus.AcceptedNew, "valid unused sequence can be accepted");

// Same label does not make two owner tokens equal; both envelope and frame are checked.
Publish(fixture, other, Frame(owner, 4, now));
NoFrame(gate.Read(), NamedSessionViewStatus.WrongOwner, "wrong publication owner rejected");
Publish(fixture, owner, Frame(other, 4, now));
NoFrame(gate.Read(), NamedSessionViewStatus.WrongOwner, "wrong frame owner rejected");
foreach (var origin in new[] { NamedSampleOrigin.Model, NamedSampleOrigin.Fixture, NamedSampleOrigin.Archive })
{
    Publish(fixture, owner, Frame(owner, 4, now, origin));
    NoFrame(gate.Read(), NamedSessionViewStatus.WrongOrigin, "no fallback from " + origin);
}

var f4 = Frame(owner, 4, now.AddSeconds(-.3));
Publish(fixture, owner, f4);
Check(gate.Read().Status == NamedSessionViewStatus.AcceptedNew, "current virtual-kind fixture advances");
now = now.AddSeconds(3);
NoFrame(gate.Read(), NamedSessionViewStatus.Stale, "aged current result cleared");
Publish(fixture, owner, Frame(owner, 5, now.AddSeconds(1)));
NoFrame(gate.Read(), NamedSessionViewStatus.FutureTimestamp, "future observation rejected");
var f5 = Frame(owner, 5, now.AddSeconds(-.1));
Publish(fixture, owner, f5);
Check(gate.Read().Status == NamedSessionViewStatus.AcceptedNew, "next valid frame resumes presentation");
Publish(fixture, owner, null);
NoFrame(gate.Read(), NamedSessionViewStatus.Unavailable, "unavailable publication clears result");
Publish(fixture, owner, f5);
NoFrame(gate.Read(), NamedSessionViewStatus.Replay, "availability loss cannot restore old result");
var f6 = Frame(owner, 6, now.AddSeconds(-.05));
Publish(fixture, owner, f6);
Check(gate.Read().Status == NamedSessionViewStatus.AcceptedNew, "new frame after absence accepted");
gate.SetPresentationEnabled(false);
int reads = fixture.ReadCount;
NoFrame(gate.Read(), NamedSessionViewStatus.Unavailable, "disabled view has no result");
Check(fixture.ReadCount == reads, "disabled view does not ask provider");
gate.SetPresentationEnabled(true);
NoFrame(gate.Read(), NamedSessionViewStatus.Replay, "reenabling never restores a previously accepted frame");
var f7 = Frame(owner, 7, now);
Publish(fixture, owner, f7);
Check(gate.Read().Status == NamedSessionViewStatus.AcceptedNew, "new frame after reenable accepted");
fixture.ThrowOnRead = true;
NoFrame(gate.Read(), NamedSessionViewStatus.ProviderFault, "provider snapshot fault clears data");
fixture.ThrowOnRead = false;
Publish(fixture, owner, Frame(owner, 8, now));
Check(gate.Read().Status == NamedSessionViewStatus.AcceptedNew, "recovered provider still needs a new sequence");
gate.Close();
reads = fixture.ReadCount;
NoFrame(gate.Read(), NamedSessionViewStatus.Closed, "closed view contains no data");
gate.SetPresentationEnabled(true);
NoFrame(gate.Read(), NamedSessionViewStatus.Closed, "closed view cannot be reopened");
Check(fixture.ReadCount == reads, "closed view never asks provider");

// Independent session token: old publications remain wrong-owner even with the same label.
var newGate = new QualifiedReadOnlySessionView(other, fixture, maximumAge, Clock);
NoFrame(newGate.Read(), NamedSessionViewStatus.WrongOwner, "new session refuses prior session publication");
var newFrame = Frame(other, 1, now.AddSeconds(-2));
Publish(fixture, other, newFrame);
Check(newGate.Read().Status == NamedSessionViewStatus.AcceptedNew, "freshness boundary inclusive in independent session");
now = now.AddMilliseconds(1);
NoFrame(newGate.Read(), NamedSessionViewStatus.Stale, "age beyond boundary rejected");

Console.WriteLine($"PASS: {assertions} neutral application presentation acceptance checks");
Console.WriteLine("NOT_RUN: real/native virtual session, real provider qualification, WPF runtime UI binding, device/hardware. No source implemented or invoked.");

sealed class NeutralFixtureProvider : IQualifiedNamedSnapshotProvider
{
    internal NamedObservationPublication? Publication { get; set; }
    internal bool ThrowOnRead { get; set; }
    internal int ReadCount { get; private set; }
    public NamedObservationPublication? LatestPublication
    {
        get
        {
            ReadCount++;
            if (ThrowOnRead) throw new InvalidOperationException("neutral fixture fault");
            return Publication;
        }
    }
}
