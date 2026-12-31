namespace MotronicApp;

/// <summary>
/// The immobiliser (EWS) switched off in the file: the program then lets the engine start without an answer of the EWS module. One entry for a block, each found in the program of that block and tried on its bench.
/// Siemens MS41, 1429861 and MS41.3: byte 8 of the calibration, 14008 in the file, bit 80. The program copies it into its RAM at every ignition (26830 in 1429861, 29ECE in MS41.3) and with the bit set
/// passes by the place that locks the start (269D8 and 2A05A). Only the file changes here: nothing is written into a box.
/// </summary>
public static class Ews
{
    /// <param name="Mask">The bits of the byte that decide.</param> <param name="Off">What they are when the immobiliser is off.</param>
    private sealed record Switch(int Addr, byte Mask, byte Off);
    private static Switch? Of(Block b) => b.Id switch { "ms41" or "ms41_3" => new(0x14008, 0x80, 0x80), _ => null };
    public static bool Fits(Block b) => Of(b) != null;
    /// <summary>For the window: is it off, and the byte before and after the change. Null: this block has no immobiliser here.</summary>
    public static object? View(Firmware fw)
    {
        if (Of(fw.Block) is not { } s) return null; byte v = fw.At(s.Addr); bool off = (v & s.Mask) == s.Off;
        return new { off, addr = s.Addr, now = v, next = Next(s, v, !off) };
    }
    private static byte Next(Switch s, byte v, bool off) => (byte)(v & ~s.Mask | (off ? s.Off : ~s.Off & s.Mask));
    public static Firmware.Edit[] Edits(Firmware fw, bool off)
    {
        var s = Of(fw.Block) ?? throw new InvalidOperationException($"Отключения EWS для {fw.Block.Title} здесь нет."); byte v = fw.At(s.Addr), n = Next(s, v, off);
        return n == v ? Array.Empty<Firmware.Edit>() : new[] { fw.Prepare(s.Addr, new[] { v }, new[] { n }) };
    }
}
