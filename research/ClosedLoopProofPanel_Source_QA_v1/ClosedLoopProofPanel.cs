using System;
using System.Collections.Generic;
using System.Drawing;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Text;
using System.Web.Script.Serialization;
using System.Windows.Forms;

namespace MotronicNative {
    public enum ClosedLoopProofState { Unknown, Active, Inhibited }

    // Native Lambda01 is an archive without a UART session. Do not assign it a
    // live epoch, and do not use its tape SHA as a live/physical run identifier.
    public sealed class ClosedLoopProofContext {
        public readonly string Source, RomSha256, MaskSha256, Lane, TapeSha256, Epoch;
        public ClosedLoopProofContext(string source, string rom, string mask, string lane, string tape, string epoch) {
            Source = source; RomSha256 = rom; MaskSha256 = mask; Lane = lane; TapeSha256 = tape; Epoch = epoch;
        }
    }

    public sealed class ClosedLoopProofReading {
        public readonly ClosedLoopProofState State;
        public readonly long Tick;
        public readonly string Text, Provenance;
        internal ClosedLoopProofReading(ClosedLoopProofState state, long tick, string text, string provenance) {
            State = state; Tick = tick; Text = text; Provenance = provenance;
        }
    }

    // Entirely read-only: no timer, transport, background task, hardware or VM.
    // The embedded trust policy accepts only the reviewed Lambda01 QA fixture.
    // Future live status requires independent integration with a verified native
    // event producer; this archive is never accepted as that producer.
    internal sealed class ClosedLoopProofArchive {
        internal const string FixtureSha256 = "27c80d663a75e93972cd9183a738f1883c9d61caa499ff086a85b68fab59bc08";
        internal const string Rom = "57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822";
        internal const string Mask = "5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8";
        internal const string Source = "LAMBDA01_PINNED_ARCHIVE";
        internal const string OfflineEpoch = "NO_UART_ARCHIVE";
        private readonly Dictionary<string, LaneProof> lanes = new Dictionary<string, LaneProof>(StringComparer.Ordinal);

        private sealed class LaneProof {
            internal string Tape, Evidence;
            internal long Tick;
            internal ClosedLoopProofState State;
        }

        private static Dictionary<string, object> Obj(object o) {
            var d = o as Dictionary<string, object>;
            if (d == null) throw new InvalidDataException("Ожидался объект");
            return d;
        }
        private static string Text(Dictionary<string, object> d, string key) {
            object v;
            if (!d.TryGetValue(key, out v) || !(v is string)) throw new InvalidDataException(key);
            return (string)v;
        }
        private static long Number(Dictionary<string, object> d, string key) {
            object v;
            long n;
            if (!d.TryGetValue(key, out v) || !(v is string || v is int || v is long) ||
                !long.TryParse(Convert.ToString(v, CultureInfo.InvariantCulture), NumberStyles.Integer,
                    CultureInfo.InvariantCulture, out n)) throw new InvalidDataException(key);
            return n;
        }
        private static object[] List(Dictionary<string, object> d, string key) {
            var a = d[key] as object[];
            if (a == null) throw new InvalidDataException(key);
            return a;
        }
        private static void Need(bool condition, string reason) {
            if (!condition) throw new InvalidDataException(reason);
        }
        private static bool HexHash(string s) {
            return s.Length == 64 && s.All(c => c >= '0' && c <= '9' || c >= 'a' && c <= 'f');
        }
        private static string Sha(byte[] b) {
            using (var s = SHA256.Create()) { return BitConverter.ToString(s.ComputeHash(b)).Replace("-", "").ToLowerInvariant(); }
        }
        private static string Anchor(Dictionary<string, object> w) {
            return Text(w, "member") + ":" + Number(w, "line").ToString(CultureInfo.InvariantCulture);
        }
        internal ClosedLoopProofArchive(byte[] original) {
            Need(original != null && original.Length <= 65536, "Размер архива");
            var b = (byte[])original.Clone();
            Need(Sha(b) == FixtureSha256, "Не совпал SHA-256 исходного архива");
            var j = new JavaScriptSerializer { MaxJsonLength = 65536, RecursionLimit = 24 };
            var root = Obj(j.DeserializeObject(new UTF8Encoding(false, true).GetString(b)));
            Need(Text(root, "schema") == "motronic405.b25_closed_loop_status_qa.v1", "Схема");
            var p = Obj(root["profile"]);
            Need(Text(p, "rom_sha256") == Rom && Text(p, "mask_sha256") == Mask, "Профиль");
            var cases = List(root, "cases");
            Need(cases.Length == 3, "Число случаев");
            foreach (var item in cases) {
                var c = Obj(item);
                string expected = Text(c, "expected");
                if (expected == "UNKNOWN") continue; // ADC6/44E2 have no positive branch proof.
                bool active = expected == "ACTIVE_OBSERVED_FOR_UPDATE";
                Need(active || expected == "INHIBITED_OBSERVED_FOR_UPDATE", "Состояние");
                string lane = Text(c, "lane");
                var entries = List(c, "witnesses").Select(Obj).ToDictionary(x => Text(x, "witness"), StringComparer.Ordinal);
                var gate = entries["C637_gate"];
                var write = entries["C689_44DE_write"];
                var gateRow = Obj(gate["row"]);
                var writeRow = Obj(write["row"]);
                string tape = Text(gate, "tape_sha256");
                long gateTick = Number(gate, "tick"), writeTick = Number(write, "tick");
                Need(HexHash(tape) && writeTick > gateTick && gateTick > 0 &&
                     Text(gateRow, "executed") == "c637" && Text(writeRow, "pc") == "c689" &&
                     Text(writeRow, "addr") == "44de" && Text(writeRow, "kind") == "W" &&
                     Number(writeRow, "width") == 16 && Number(writeRow, "tick_access") == writeTick, "Ветка/запись");
                foreach (var e in entries.Values) {
                    Need(Text(e, "lane") == lane && Text(e, "tape_sha256") == tape &&
                         Text(e, "member").StartsWith("evidence/lambda01/capture/" + lane + "/", StringComparison.Ordinal) &&
                         HexHash(Text(e, "member_sha256")) && Number(e, "line") >= 2, "Разные прогоны");
                }
                string detail = Anchor(gate) + " → " + Anchor(write);
                if (active) {
                    var call = entries["C64C_CA24_call"];
                    var change = entries["CA24_signed_change"];
                    var callRow = Obj(call["row"]);
                    var changeRow = Obj(change["row"]);
                    Need(Text(gateRow, "next") == "c63a" && (Number(gateRow, "c1_before") & 1) == 1 &&
                         Text(callRow, "executed") == "c64c" && Text(callRow, "next") == "ca24" &&
                         Text(changeRow, "executed") == "ca96" && Number(call, "tick") > gateTick &&
                         Number(change, "tick") > Number(call, "tick") && Number(change, "tick") < writeTick &&
                         Number(changeRow, "r26_after") != Number(changeRow, "r26_before") &&
                         Number(changeRow, "r26_after") == Number(writeRow, "value"), "Коррекция не подтверждена");
                    detail = Anchor(gate) + " → " + Anchor(call) + " → " + Anchor(change) + " → " + Anchor(write);
                } else {
                    Need(Text(gateRow, "next") == "c651" && (Number(gateRow, "c1_before") & 1) == 0 &&
                         Number(writeRow, "value") == 32768, "Запрет не подтверждён");
                }
                lanes.Add(lane, new LaneProof { Tape = tape, Tick = writeTick, Evidence = detail,
                    State = active ? ClosedLoopProofState.Active : ClosedLoopProofState.Inhibited });
            }
            Need(lanes.Count == 2, "Нужны обе проверенные дорожки");
        }

        internal ClosedLoopProofReading Resolve(ClosedLoopProofContext context, long requestedTick) {
            LaneProof proof;
            if (context == null || context.Source != Source || context.RomSha256 != Rom || context.MaskSha256 != Mask ||
                context.Epoch != OfflineEpoch || string.IsNullOrEmpty(context.Lane) ||
                !lanes.TryGetValue(context.Lane, out proof) || context.TapeSha256 != proof.Tape)
                return Unknown(requestedTick, "Нет подтверждённого контекста архива");
            // A sparse archive cannot prove the latch was unchanged in its gaps.
            // Never carry an observation forward/backward, even by one tick.
            if (requestedTick != proof.Tick)
                return Unknown(requestedTick, "На выбранном такте нет подтверждения ветки CA24");
            return new ClosedLoopProofReading(proof.State, requestedTick,
                proof.State == ClosedLoopProofState.Active
                    ? "Краткая коррекция сработала в этом расчёте"
                    : "Краткая коррекция запрещена в этом расчёте", proof.Evidence);
        }
        internal static ClosedLoopProofReading Unknown(long tick, string text) {
            return new ClosedLoopProofReading(ClosedLoopProofState.Unknown, tick, text, "");
        }
    }

    public sealed class ClosedLoopProofPanel : UserControl {
        public const string VerifiedArchiveSource = ClosedLoopProofArchive.Source;
        public const string VerifiedArchiveEpoch = ClosedLoopProofArchive.OfflineEpoch;
        private ClosedLoopProofArchive archive;
        private readonly Label status = new Label { AutoSize = true, MaximumSize = new Size(640, 0), AccessibleName = "Статус краткой лямбда-коррекции" };
        private readonly Label provenance = new Label { AutoSize = true, MaximumSize = new Size(640, 0), AccessibleName = "Источник доказательства" };
        public ClosedLoopProofReading Reading { get; private set; }

        public ClosedLoopProofPanel() {
            var stack = new FlowLayoutPanel { Dock = DockStyle.Fill, AutoScroll = true, FlowDirection = FlowDirection.TopDown,
                WrapContents = false, Padding = new Padding(8) };
            stack.Controls.Add(new Label { AutoSize = true, Text = "Лямбда-коррекция · архив виртуального B25" });
            stack.Controls.Add(status);
            stack.Controls.Add(provenance);
            Controls.Add(stack);
            SetReading(ClosedLoopProofArchive.Unknown(-1, "Архив не загружен"));
        }
        public bool LoadPinnedArchive(byte[] bytes) {
            archive = null;
            SetReading(ClosedLoopProofArchive.Unknown(-1, "Архив не проверен"));
            try {
                archive = new ClosedLoopProofArchive(bytes);
            } catch (Exception ex) {
                if (!(ex is InvalidDataException || ex is InvalidOperationException || ex is ArgumentException ||
                    ex is KeyNotFoundException || ex is FormatException)) throw;
                SetReading(ClosedLoopProofArchive.Unknown(-1, "Архив отклонён: " + ex.Message));
                return false;
            }
            SetReading(ClosedLoopProofArchive.Unknown(-1, "Выберите подтверждённый такт"));
            return true;
        }
        public void SelectTick(ClosedLoopProofContext context, long modelTick) {
            SetReading(archive == null ? ClosedLoopProofArchive.Unknown(modelTick, "Архив не загружен")
                                      : archive.Resolve(context, modelTick));
        }
        public void ClearSelection() {
            SetReading(ClosedLoopProofArchive.Unknown(-1, "Нет выбранного наблюдения"));
        }
        private void SetReading(ClosedLoopProofReading reading) {
            Reading = reading;
            string label = reading.State == ClosedLoopProofState.Active ? "ACTIVE" :
                reading.State == ClosedLoopProofState.Inhibited ? "INHIBITED" : "UNKNOWN";
            status.Text = label + " · " + reading.Text;
            status.ForeColor = reading.State == ClosedLoopProofState.Active ? Color.DarkGreen :
                reading.State == ClosedLoopProofState.Inhibited ? Color.Maroon : Color.DimGray;
            provenance.Text = reading.Provenance.Length == 0 ? "Нет подтверждённой ветки для показа" :
                "Модельный такт " + reading.Tick.ToString(CultureInfo.InvariantCulture) + " · " + reading.Provenance;
        }
    }
}
