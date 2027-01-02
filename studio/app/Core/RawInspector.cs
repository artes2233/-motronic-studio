using System.Security.Cryptography;

namespace MotronicApp;

/// <summary>Independent read-only image inventory. Never opens a project, starts
/// an ECU, repairs a checksum, or turns a chosen candidate into a recognized block.</summary>
public static class RawInspector
{
    public const int MaxBytes = 16 * 1024 * 1024;
    public sealed record Profile(string Id, string Title, int Size, string Family, string Cpu, string Board);
    public sealed record Report(int Size, string Sha256, string Format, string Recognition, Profile? Detected,
        Profile? Selected, string Selection, Profile[] Candidates, string Integrity, int? ValidSums,
        int? TotalSums, string Reference, string? HeaderHardware, string? HeaderSoftware, string? HeaderBmw, bool ReadOnly, bool CanExecute, bool CanWrite, bool CanTransport);
    private static Profile Describe(Block b)
    {
        // Only architecture candidates supported by existing repository evidence.
        // The exact physical board is never inferred from a calibration signature.
        var cpu = b.Full ? "MCS-96 / 80C196KB (candidate)"
            : b.Id == "m17_660" ? "SAB80C535 / 8051 (candidate)"
            : b.Id is "m17_277b" or "m17_277_7982" or "m17_276" ? "80C515 / 8051 (candidate)"
            : b.Id.StartsWith("m52_", StringComparison.Ordinal) && !b.Id.StartsWith("m52_474", StringComparison.Ordinal)
                ? "87C196KN / MCS-96 (candidate)" : "UNKNOWN";
        return new Profile(b.Id, b.Title, b.Size, b.Family, cpu, "UNKNOWN");
    }
    public static Report Inspect(byte[] input, string? profile = null)
    {
        if(input.Length > MaxBytes) throw new InvalidOperationException("RAW: максимум 16 МиБ.");
        string hash = Convert.ToHexString(SHA256.HashData(input)).ToLowerInvariant();
        var choices = Block.All.Where(x => x.Size == input.Length).OrderBy(x => x.Id, StringComparer.Ordinal).ToArray();
        var chosen = string.IsNullOrEmpty(profile) ? null : Block.All.FirstOrDefault(x => x.Id == profile);
        if(!string.IsNullOrEmpty(profile) && chosen == null) throw new InvalidOperationException("Неизвестный профиль RAW.");
        Block? detected = null;
        string recognition = "UNKNOWN", integrity = "UNAVAILABLE", reference = "UNAVAILABLE";
        int? valid = null, total = null;
        // Never feed a large arbitrary file to the normal loader. It is deliberately
        // left untouched; Detect receives only a private copy with a known size.
        if(choices.Length > 0)
        {
            try
            {
                var hit = Block.Detect((byte[])input.Clone());
                detected = hit.Block;
                bool exactLengthAndBytes = hit.File.AsSpan().SequenceEqual(input);
                recognition = exactLengthAndBytes ? "SUPPORTED_LAYOUT" : "NORMALIZED_CANDIDATE";
                if(exactLengthAndBytes)
                {
                    if(detected.Sums.Length > 0)
                    {
                        total = detected.Sums.Length;
                        valid = detected.Sums.Count(s => Block.Total(input,s)==Block.Stored(input,s));
                        integrity = valid==total ? "PASS" : "FAIL";
                    }
                    reference = (detected.Id=="m17_660" && M173Image.Inspect(input) is {ExactArchive:true}) || ((detected.Id is "m17_277_7982" or "m17_277b") && detected.ReferenceOnly && detected.Factory(input)) || (detected.HasRef && detected.Ref.AsSpan().SequenceEqual(input)) ? "EXACT_REFERENCE"
                        : detected.HasRef ? "DIFFERS_FROM_REFERENCE" : "UNAVAILABLE";
                }
            }
            catch(Exception e) when(e is InvalidOperationException or ArgumentException or IndexOutOfRangeException or OverflowException)
            {
                // An arbitrary file may fail normal layout/shape validation. RAW
                // remains readable; the ordinary loader and its gates are unchanged.
                detected = null; recognition = "UNKNOWN"; integrity = "UNAVAILABLE";
                valid = total = null; reference = "UNAVAILABLE";
            }
        }
        string selection = chosen == null ? "AUTO" : chosen.Size != input.Length ? "SIZE_MISMATCH"
            : detected?.Id == chosen.Id && recognition=="SUPPORTED_LAYOUT" ? "MATCHES_LAYOUT" : "HYPOTHESIS_ONLY";
        var header = Block.M17Header(input);
        return new Report(input.Length,hash,"RAW",recognition,detected == null ? null : Describe(detected),
            chosen == null ? null : Describe(chosen),selection,choices.Select(Describe).ToArray(),integrity,valid,total,
            reference,header?.Hw,header?.Sw,header?.Bmw,true,false,false,false);
    }
}
