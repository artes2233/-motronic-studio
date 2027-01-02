using System.Security.Cryptography;

namespace MotronicApp;

/// <summary>Independent read-only image inventory. Never opens a project, starts
/// an ECU, repairs a checksum, or turns a chosen candidate into a recognized block.</summary>
public static class RawInspector
{
    public const int MaxBytes = 16 * 1024 * 1024;
    public sealed record Profile(string Id, string Title, int Size, string Family, string Cpu, string Board);
    /// <summary>A separate module found by exact archive identity, never an ECU catalogue profile.</summary>
    public sealed record AuxiliaryModule(string Kind, string Manufacturer, string Hardware, string Bmw,
        string RawIdentifier, string Architecture, string Board, string Provenance, string NativeStatus);
    private const string EmlHash = "b83c1ac95daab21272f8cfdf8b0133c75ec2471c72b9c47c90eff5a5ac1120d0";
    private const string EmlIdentifier = "020500002325373553861403274M06";

    private static AuxiliaryModule? IdentifyAuxiliary(byte[] input, string hash) =>
        input.Length == 32768 && hash == EmlHash &&
        input.AsSpan(0x4b7a, EmlIdentifier.Length).SequenceEqual(System.Text.Encoding.ASCII.GetBytes(EmlIdentifier))
            ? new AuxiliaryModule("EML", "Bosch", "0205000023", "1403274", EmlIdentifier,
                "MCS-51 / 8052-compatible (ISA evidence; exact MCU unknown)", "UNKNOWN",
                "EXACT_ARCHIVE_MATCH_NOT_OEM_CERTIFIED", "UNAVAILABLE")
            : null;
    public sealed record Report(int Size, string Sha256, string Format, string Recognition, Profile? Detected,
        Profile? Selected, string Selection, Profile[] Candidates, string Integrity, int? ValidSums,
        int? TotalSums, string Reference, string? HeaderHardware, string? HeaderSoftware, string? HeaderBmw, bool ReadOnly, bool CanExecute, bool CanWrite, bool CanTransport, AuxiliaryModule? Auxiliary);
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
        var auxiliary = IdentifyAuxiliary(input, hash);
        Block? detected = null;
        string recognition = "UNKNOWN", integrity = "UNAVAILABLE", reference = "UNAVAILABLE";
        int? valid = null, total = null;
        // Never feed a large arbitrary file to the normal loader. It is deliberately
        // left untouched; Detect receives only a private copy with a known size.
        // An exact stand-alone EML is not a DME at any point in this path.
        // Keep candidate inventory for same-sized DME layouts unchanged; the
        // identified module is deliberately separate from the runtime catalogue.
        if(auxiliary != null)
        {
            recognition = "EXACT_AUXILIARY_ARCHIVE";
            reference = auxiliary.Provenance;
        }
        else if(choices.Length > 0)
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
                        integrity = valid==total ? detected.Id == "ms45_4570lg23_ref" ? "PARTIAL_CHECKSUM_EVIDENCE" : "PASS" : "FAIL";
                    }
                    reference = (detected.Id=="m17_660" && M173Image.Inspect(input) is {ExactArchive:true}) || detected.MatchesCalibrationReference(input) || ((detected.Id is "m17_277_7982" or "m17_277b" or "ms45_4570lg23_ref") && detected.ReferenceOnly && detected.Factory(input)) || (detected.HasRef && detected.Ref.AsSpan().SequenceEqual(input)) ? "EXACT_REFERENCE"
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
            reference,header?.Hw,header?.Sw,header?.Bmw,true,false,false,false,auxiliary);
    }
}
