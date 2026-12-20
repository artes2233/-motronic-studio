using System;
using System.Drawing;
using System.IO;
using System.Linq;
using System.Windows.Forms;
using MotronicNative;

internal static class ClosedLoopProofPanelTests {
    private const string TapeA = "cf6de92c8c66c2087e796e9fc604cfe5fc00d7f20bd1b38ee8baa7f220d87766";
    private const string TapeI = "8bfa3d007fc6ff3ff018b6daf8b6a6297fdccbf29623abdb628275dc4bea8166";
    private const long AtActive = 4108936, AtInhibited = 4109520, AtRawOnly = 4149016;
    private static int count;
    private static void Is(bool yes, string name) {
        if (!yes) throw new InvalidOperationException("FAIL " + name);
        ++count;
        Console.WriteLine("PASS " + name);
    }
    private static ClosedLoopProofContext Context(string lane, string tape,
        string epoch = ClosedLoopProofArchive.OfflineEpoch, string source = ClosedLoopProofArchive.Source,
        string rom = ClosedLoopProofArchive.Rom, string mask = ClosedLoopProofArchive.Mask) {
        return new ClosedLoopProofContext(source, rom, mask, lane, tape, epoch);
    }
    private static bool IsUnknown(ClosedLoopProofReading r) {
        return r.State == ClosedLoopProofState.Unknown && r.Provenance == "";
    }
    private static void Pure(byte[] bytes) {
        var a = new ClosedLoopProofArchive(bytes);
        var good = Context("adc6_ABA", TapeA);
        var inhibitor = Context("inhibit_ADC6_450", TapeI);
        var active = a.Resolve(good, AtActive);
        Is(active.State == ClosedLoopProofState.Active && active.Provenance.Contains(":219") &&
            active.Provenance.Contains(":135"), "active only at witnessed CA24 calculation and commit");
        var inhibited = a.Resolve(inhibitor, AtInhibited);
        Is(inhibited.State == ClosedLoopProofState.Inhibited && inhibited.Provenance.Contains(":192") &&
            inhibited.Provenance.Contains(":115"), "inhibited only at gate and neutral commit");
        Is(IsUnknown(a.Resolve(good, AtRawOnly)), "44E2 alone from active lane UNKNOWN");
        Is(IsUnknown(a.Resolve(inhibitor, AtRawOnly)), "44E2 alone from inhibited lane UNKNOWN at same tick");
        Is(IsUnknown(a.Resolve(good, 4047864)), "ADC6 sample alone UNKNOWN");
        Is(IsUnknown(a.Resolve(inhibitor, AtActive)) && IsUnknown(a.Resolve(good, AtInhibited)), "different lane never joined on tick");
        Is(IsUnknown(a.Resolve(good, AtActive + 1)) && IsUnknown(a.Resolve(good, AtActive - 1)), "no stale or future hold");
        Is(IsUnknown(a.Resolve(Context("adc6_ABA", TapeA, epoch:"DIAG_EPOCH_2"), AtActive)), "foreign epoch rejected");
        Is(IsUnknown(a.Resolve(Context("adc6_ABA", TapeA, source:"LIVE_VM"), AtActive)), "archive never accepted as live");
        Is(IsUnknown(a.Resolve(Context("adc6_ABA", TapeI), AtActive)), "wrong tape digest rejected");
        Is(IsUnknown(a.Resolve(Context("adc6_ABA", TapeA, rom:new string('0',64)), AtActive)), "wrong ROM rejected");
        Is(IsUnknown(a.Resolve(Context("adc6_ABA", TapeA, mask:new string('0',64)), AtActive)), "wrong mask rejected");
        Is(IsUnknown(a.Resolve(null, AtActive)), "no trusted context is UNKNOWN");
        var tamper = (byte[])bytes.Clone();
        tamper[tamper.Length - 1] ^= 1;
        bool rejected = false;
        try { new ClosedLoopProofArchive(tamper); } catch (InvalidDataException) { rejected = true; }
        Is(rejected, "tampered QA rejected by pin");
        var later = a.Resolve(good, AtActive);
        Is(!later.Text.Contains("AFR") && !later.Text.Contains("λ"), "no physical units presented");
    }
    private static string Status(Control p) {
        foreach (Control child in p.Controls) {
            if (child.AccessibleName == "Статус краткой лямбда-коррекции") return child.Text;
            var value = Status(child);
            if (value != null) return value;
        }
        return null;
    }
    private static void Ui(byte[] bytes, string screenshot) {
        Application.EnableVisualStyles();
        using (var form = new Form { Text = "ClosedLoopProofPanel QA", Size = new Size(760, 235) })
        using (var panel = new ClosedLoopProofPanel { Dock = DockStyle.Fill }) {
            form.Controls.Add(panel);
            form.Show();
            Application.DoEvents();
            Is(Status(panel).StartsWith("UNKNOWN"), "visible default UNKNOWN");
            Is(panel.LoadPinnedArchive(bytes) && panel.Reading.State == ClosedLoopProofState.Unknown, "archive import does not auto-select");
            panel.SelectTick(Context("adc6_ABA", TapeA), AtActive);
            Application.DoEvents();
            Is(Status(panel).StartsWith("ACTIVE"), "panel entry renders ACTIVE");
            if (screenshot != null) using (var bmp = new Bitmap(panel.Width, panel.Height)) {
                panel.DrawToBitmap(bmp, panel.ClientRectangle); bmp.Save(screenshot);
            }
            panel.SelectTick(Context("inhibit_ADC6_450", TapeI), AtInhibited);
            Is(Status(panel).StartsWith("INHIBITED"), "panel entry renders INHIBITED");
            panel.SelectTick(Context("inhibit_ADC6_450", TapeI), AtRawOnly);
            Is(Status(panel).StartsWith("UNKNOWN"), "prior rendering clears on RAW-only selection");
            panel.SelectTick(Context("adc6_ABA", TapeA), AtActive);
            panel.SelectTick(Context("adc6_ABA", TapeA, epoch:"DIAG_EPOCH_2"), AtActive);
            Is(Status(panel).StartsWith("UNKNOWN"), "foreign epoch clears last visible proof");
            panel.SelectTick(Context("adc6_ABA", TapeA), AtActive);
            panel.ClearSelection();
            Is(Status(panel).StartsWith("UNKNOWN"), "explicit disconnect/clear resets panel");
            panel.SelectTick(Context("adc6_ABA", TapeA), AtActive);
            var tamper = (byte[])bytes.Clone();tamper[0] ^= 1;
            Is(!panel.LoadPinnedArchive(tamper) && Status(panel).StartsWith("UNKNOWN"), "broken re-import cannot retain active state");
            panel.SelectTick(Context("adc6_ABA", TapeA), AtActive);
            Is(Status(panel).StartsWith("UNKNOWN"), "broken re-import cannot revive previous archive");
        }
    }
    [STAThread] public static int Main(string[] args) {
        if (args.Length < 1 || args.Length > 3) return 2;
        byte[] bytes = File.ReadAllBytes(args[0]);
        Pure(bytes);
        if (args.Length > 1 && args[1] == "--ui") Ui(bytes, args.Length == 3 ? args[2] : null);
        Console.WriteLine("PASS " + count + " assertions");
        return 0;
    }
}
