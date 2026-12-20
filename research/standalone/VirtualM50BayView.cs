using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Threading;
using System.Windows.Forms;

namespace MotronicNative
{
    /// <summary>Read-only, hand-drawn M50 bay. The caller owns the source and run/epoch.</summary>
    public sealed class VirtualM50BayView : Control
    {
        private sealed class Reading
        {
            internal readonly string Text, Provenance;
            internal Reading(string text, string provenance) { Text = text; Provenance = provenance; }
        }

        private sealed class Callout
        {
            internal readonly string Key, Label;
            internal readonly RectangleF Box;
            internal readonly PointF Anchor;
            internal Callout(string key, string label, float x, float y, float w, float ax, float ay)
            {
                Key = key; Label = label; Box = new RectangleF(x, y, w, 50); Anchor = new PointF(ax, ay);
            }
        }

        private struct DrawingFit
        {
            internal float X, Y, Scale;
            internal PointF ToDrawing(Point pt) { return new PointF((pt.X - X) / Scale, (pt.Y - Y) / Scale); }
        }

        private const float BayWidth = 900, BayHeight = 490;
        private const string Missing = "не наблюдается";
        private static readonly Callout[] Callouts = {
            new Callout("coil",     "Катушки зажигания", 84, 150, 181, 344, 204),
            new Callout("injector", "Форсунки", 608, 101, 170, 533, 169),
            new Callout("throttle", "Дроссель", 684, 200, 167, 600, 257),
            new Callout("maf",      "ДМРВ", 718, 288, 158, 689, 330),
            new Callout("crank",    "ДПКВ", 253, 424, 155, 434, 403),
            new Callout("coolant",  "Температура ОЖ", 489, 424, 169, 475, 377),
        };

        private readonly object gate = new object();
        private readonly Reading[] readings = new Reading[Callouts.Length];
        private readonly ToolTip hints;
        private int repaintQueued;
        private int hovered = -1;

        public VirtualM50BayView()
        {
            SetStyle(ControlStyles.UserPaint | ControlStyles.AllPaintingInWmPaint |
                     ControlStyles.OptimizedDoubleBuffer | ControlStyles.ResizeRedraw, true);
            BackColor = C(0xf4f7fa);
            ForeColor = C(0x192b3a);
            AccessibleName = "Подкапотное пространство BMW E34 M50B25";
            AccessibleDescription = "Схематическая модель. Показания поступают только от выбранного источника.";
            TabStop = false;
            hints = new ToolTip { ShowAlways = true, AutoPopDelay = 20000, InitialDelay = 450 };
        }

        protected override Size DefaultSize { get { return new Size(900, 526); } }

        /// <summary>Pass both strings from the current confirmed source. Blank input clears the value.</summary>
        public void SetReading(string key, string display, string provenance)
        {
            int idx = FindKey(key);
            if (idx < 0) throw new ArgumentException("Unknown M50 bay reading key.", "key");
            Reading input = String.IsNullOrWhiteSpace(display) || String.IsNullOrWhiteSpace(provenance)
                ? null : new Reading(display, provenance);
            lock (gate)
            {
                Reading previous = readings[idx];
                if (previous == null && input == null) return;
                if (previous != null && input != null &&
                    previous.Text == input.Text && previous.Provenance == input.Provenance) return;
                readings[idx] = input;
            }
            Repaint();
        }

        /// <summary>Call when switching source/run, on disconnect, or when a session is invalidated.</summary>
        public void ClearReadings()
        {
            lock (gate) Array.Clear(readings, 0, readings.Length);
            Repaint();
        }

        private static int FindKey(string key)
        {
            for (int i = 0; i < Callouts.Length; i++)
                if (String.Equals(Callouts[i].Key, key, StringComparison.Ordinal)) return i;
            return -1;
        }

        private void Repaint()
        {
            if (!IsHandleCreated || IsDisposed || Disposing) return;
            if (!InvokeRequired) { Invalidate(); UpdateHint(); return; }
            if (Interlocked.Exchange(ref repaintQueued, 1) != 0) return;
            try
            {
                BeginInvoke((MethodInvoker)delegate {
                    Interlocked.Exchange(ref repaintQueued, 0);
                    if (!IsDisposed && !Disposing) { Invalidate(); UpdateHint(); }
                });
            }
            catch (InvalidOperationException) { Interlocked.Exchange(ref repaintQueued, 0); }
        }

        protected override void OnMouseMove(MouseEventArgs e)
        {
            base.OnMouseMove(e);
            DrawingFit l = Fit(ClientRectangle);
            int hit = -1;
            if (l.Scale > 0)
            {
                PointF p = l.ToDrawing(e.Location);
                for (int i = 0; i < Callouts.Length; i++)
                    if (Callouts[i].Box.Contains(p)) { hit = i; break; }
            }
            if (hit != hovered) { hovered = hit; UpdateHint(); }
        }

        private void UpdateHint()
        {
            if (hovered < 0) { hints.SetToolTip(this, null); return; }
            Reading value;
            lock (gate) value = readings[hovered];
            hints.SetToolTip(this, Callouts[hovered].Label + "\n" +
                (value == null ? Missing : value.Text + "\n" + value.Provenance));
        }

        protected override void OnMouseLeave(EventArgs e)
        {
            hovered = -1;
            UpdateHint();
            base.OnMouseLeave(e);
        }

        protected override void Dispose(bool disposing)
        {
            if (disposing && hints != null) hints.Dispose();
            base.Dispose(disposing);
        }

        protected override void OnPaint(PaintEventArgs e)
        {
            Reading[] snapshot;
            lock (gate) snapshot = (Reading[])readings.Clone();
            DrawView(e.Graphics, ClientRectangle, BackColor, ForeColor, snapshot);
            base.OnPaint(e);
        }

        // Paint the exact same renderer offscreen without creating a Form, a handle or a display session.
        internal static Bitmap RenderOfflineSnapshot(int width, int height)
        {
            Bitmap frame = new Bitmap(width, height);
            using (Graphics g = Graphics.FromImage(frame))
                DrawView(g, new Rectangle(0, 0, width, height), C(0xf4f7fa), C(0x192b3a),
                         new Reading[Callouts.Length]);
            return frame;
        }

        private static DrawingFit Fit(Rectangle bounds)
        {
            float pad = 8, title = 34;
            float s = Math.Min((bounds.Width - 2 * pad) / BayWidth,
                               (bounds.Height - title - pad) / BayHeight);
            if (s <= 0) return new DrawingFit();
            return new DrawingFit {
                Scale = s,
                X = bounds.Left + (bounds.Width - s * BayWidth) / 2,
                Y = bounds.Top + title + Math.Max(0, (bounds.Height - title - pad - s * BayHeight) / 2),
            };
        }

        private static void DrawView(Graphics g, Rectangle bounds, Color background, Color foreground, Reading[] data)
        {
            if (bounds.Width <= 0 || bounds.Height <= 0) return;
            GraphicsState before = g.Save();
            try
            {
                g.SmoothingMode = SmoothingMode.AntiAlias;
                g.PixelOffsetMode = PixelOffsetMode.HighQuality;
                g.TextRenderingHint = System.Drawing.Text.TextRenderingHint.AntiAliasGridFit;
                using (Brush back = new SolidBrush(background)) g.FillRectangle(back, bounds);
                Label(g, "Подкапотное пространство BMW E34 M50B25", foreground, 15f, FontStyle.Bold,
                    new RectangleF(bounds.Left + 12, bounds.Top + 6, Math.Max(1, bounds.Width - 24), 24));
                DrawingFit layout = Fit(bounds);
                if (layout.Scale <= 0) return;
                g.TranslateTransform(layout.X, layout.Y);
                g.ScaleTransform(layout.Scale, layout.Scale);
                using (GraphicsPath clip = Rounded(new RectangleF(0, 0, BayWidth, BayHeight), 8))
                {
                    g.SetClip(clip, CombineMode.Intersect);
                    DrawBody(g);
                    DrawEngine(g);
                    DrawAccessories(g);
                    for (int i = 0; i < Callouts.Length; i++) DrawLeader(g, Callouts[i], data[i] != null);
                    for (int i = 0; i < Callouts.Length; i++) DrawCallout(g, Callouts[i], data[i], layout.Scale);
                }
            }
            finally { g.Restore(before); }
        }

        private static Color C(int rgb) { return Color.FromArgb(255, (rgb >> 16) & 255, (rgb >> 8) & 255, rgb & 255); }
        private static PointF Pt(float x, float y) { return new PointF(x, y); }

        private static GraphicsPath Polygon(float[] xy)
        {
            if (xy.Length < 6 || xy.Length % 2 != 0) throw new ArgumentException("polygon");
            PointF[] pts = new PointF[xy.Length / 2];
            for (int i = 0; i < pts.Length; i++) pts[i] = Pt(xy[2 * i], xy[2 * i + 1]);
            GraphicsPath p = new GraphicsPath();
            p.AddPolygon(pts);
            return p;
        }

        private static GraphicsPath Rounded(RectangleF r, float radius)
        {
            GraphicsPath p = new GraphicsPath();
            float d = Math.Min(radius * 2f, Math.Min(r.Width, r.Height));
            p.AddArc(r.Left, r.Top, d, d, 180f, 90f);
            p.AddArc(r.Right - d, r.Top, d, d, 270f, 90f);
            p.AddArc(r.Right - d, r.Bottom - d, d, d, 0f, 90f);
            p.AddArc(r.Left, r.Bottom - d, d, d, 90f, 90f);
            p.CloseFigure();
            return p;
        }

        private static void FillShape(Graphics g, GraphicsPath p, int top, int bottom, int edge, float border)
        {
            using (LinearGradientBrush shading = new LinearGradientBrush(p.GetBounds(), C(top), C(bottom), LinearGradientMode.Vertical))
            using (Pen rim = new Pen(C(edge), border))
            {
                rim.LineJoin = LineJoin.Round;
                g.FillPath(shading, p);
                if (border > 0) g.DrawPath(rim, p);
            }
        }

        private static void Poly(Graphics g, int top, int bottom, int edge, float border, params float[] xy)
        {
            using (GraphicsPath p = Polygon(xy)) FillShape(g, p, top, bottom, edge, border);
        }

        private static void Round(Graphics g, RectangleF r, float radius, int top, int bottom, int edge, float border)
        {
            using (GraphicsPath p = Rounded(r, radius)) FillShape(g, p, top, bottom, edge, border);
        }

        private static void Ellipse(Graphics g, float x, float y, float w, float h, int top, int bottom, int edge, float border)
        {
            using (GraphicsPath p = new GraphicsPath())
            {
                p.AddEllipse(x, y, w, h);
                FillShape(g, p, top, bottom, edge, border);
            }
        }

        private static void Line(Graphics g, int color, float width, params PointF[] pts)
        {
            using (Pen p = new Pen(C(color), width) { StartCap = LineCap.Round, EndCap = LineCap.Round, LineJoin = LineJoin.Round })
                g.DrawLines(p, pts);
        }

        private static void Pipe(Graphics g, PointF start, PointF a, PointF b, PointF end,
                                 float width, int edge, int baseColor, int highlight)
        {
            using (GraphicsPath shape = new GraphicsPath())
            using (Pen outer = new Pen(C(edge), width + 4))
            using (Pen middle = new Pen(C(baseColor), width))
            using (Pen inner = new Pen(C(highlight), Math.Max(1, width * 0.25f)))
            {
                shape.AddBezier(start, a, b, end);
                outer.StartCap = middle.StartCap = inner.StartCap = LineCap.Round;
                outer.EndCap = middle.EndCap = inner.EndCap = LineCap.Round;
                g.DrawPath(outer, shape);
                g.DrawPath(middle, shape);
                g.DrawPath(inner, shape);
            }
        }

        private static void Bolt(Graphics g, float x, float y, float r)
        {
            Ellipse(g, x - r, y - r, 2 * r, 2 * r, 0xc0c6cb, 0x5b656d, 0x1b2330, 1f);
            Line(g, 0x36404a, 0.9f, Pt(x - r * 0.38f, y), Pt(x + r * 0.38f, y));
        }

        private static void DrawBody(Graphics g)
        {
            using (LinearGradientBrush b = new LinearGradientBrush(new RectangleF(0, 0, BayWidth, BayHeight),
                C(0xeef3f7), C(0xd8e3ec), LinearGradientMode.Vertical))
                g.FillRectangle(b, 0, 0, BayWidth, BayHeight);

            // Recess, blue wings, firewall and radiator support.
            Poly(g, 0x313942, 0x0d151f, 0x162231, 3, 117,7, 788,7, 815,65, 880,465, 871,490,
                 28,490, 17,470, 86,69);
            Poly(g, 0x496d96, 0x182b4a, 0x142135, 3, 120,7, 142,7, 114,70, 84,159, 47,423,
                 49,476, 86,488, 33,488, 19,470, 57,209, 86,76);
            Poly(g, 0x496d96, 0x182b4a, 0x142135, 3, 760,7, 789,7, 814,70, 853,228, 881,464,
                 869,489, 825,489, 854,474, 853,432, 813,175, 786,73);
            Line(g, 0x6d8dac, 2, Pt(130,10), Pt(98,79), Pt(68,193), Pt(34,430), Pt(36,466));
            Line(g, 0x5a7ea6, 2, Pt(779,10), Pt(807,80), Pt(829,193), Pt(865,441), Pt(865,469));
            Poly(g, 0x66707b, 0x272d34, 0x10151c, 2.2f, 141,8, 759,8, 785,49, 154,51, 123,38);
            for (int i = 0; i < 27; i++)
            {
                float x = 154 + i * 7;
                Line(g, 0x161c23, 1.2f, Pt(x, 13), Pt(x - 4, 33));
                float q = 553 + i * 7;
                Line(g, 0x161c23, 1.2f, Pt(q, 13), Pt(q + 4, 33));
            }
            Pipe(g, Pt(149,45), Pt(313,37), Pt(612,47), Pt(770,44), 12, 0x151a1e, 0x26303b, 0x637182);
            Round(g, new RectangleF(345, 40, 237, 56), 9, 0x434e59, 0x161d29, 0x12161c, 2);
            Bolt(g, 372, 64, 4); Bolt(g, 551, 64, 4);
            Poly(g, 0x565d65, 0x20262c, 0x171f28, 2, 133,57, 250,58, 271,84, 236,150, 101,144);
            Line(g, 0x76808b, 2, Pt(139,61), Pt(247,63), Pt(261,85), Pt(231,146));
            Poly(g, 0x626b75, 0x2d343a, 0x121c24, 2, 633,60, 689,54, 720,86, 713,115, 640,109);
            Poly(g, 0x565c67, 0x2c323c, 0x161c23, 2, 730,62, 788,65, 806,140, 743,137);
            Line(g, 0x757d86, 2, Pt(730,71), Pt(783,73), Pt(797,127));
            DrawStrut(g, 176, 238);
            DrawStrut(g, 747, 218);
            for (int i = 0; i < 5; i++)
            {
                Bolt(g, 83 - i * 8, 212 + i * 57, 3.4f);
                Bolt(g, 823 + i * 8, 201 + i * 58, 3.4f);
            }
            Poly(g, 0x515a60, 0x1e242b, 0x0d131a, 3, 184,464, 272,440, 641,442, 748,464, 760,488, 161,489);
            Poly(g, 0x929aa1, 0x555f69, 0x1b2228, 2, 123,476, 241,465, 652,464, 787,476, 791,488, 117,488);
            Round(g, new RectangleF(199, 478, 495, 10), 3, 0x69757f, 0x39434c, 0x17222d, 1);
            for (int i = 0; i < 47; i++)
            {
                float x = 207 + i * 10.4f;
                Line(g, 0x242e36, 1, Pt(x, 480), Pt(x, 486));
            }
            Bolt(g, 127, 479, 5); Bolt(g, 772, 479, 5);
        }

        private static void DrawStrut(Graphics g, float x, float y)
        {
            Ellipse(g, x - 81, y - 53, 163, 101, 0x5d85ac, 0x182e50, 0x0e1b2b, 3);
            Ellipse(g, x - 61, y - 46, 121, 82, 0x668fc0, 0x253c59, 0x2e4b6a, 2);
            Ellipse(g, x - 30, y - 36, 61, 54, 0x597a9f, 0x1d2d40, 0x111c27, 2);
            Ellipse(g, x - 18, y - 27, 37, 33, 0x747e88, 0x2d353e, 0x151c22, 2);
            Ellipse(g, x - 9, y - 21, 18, 20, 0x505b6a, 0x212b34, 0x172431, 1);
            Bolt(g, x - 42, y - 20, 4); Bolt(g, x + 41, y - 21, 4); Bolt(g, x, y + 24, 4);
        }

        private static void DrawEngine(Graphics g)
        {
            // Struts and wiring behind the longitudinal cover; not live signal indicators.
            Pipe(g, Pt(259,104), Pt(258,175), Pt(226,204), Pt(242,341), 11, 0x141a20, 0x4b555d, 0x788087);
            Pipe(g, Pt(599,93), Pt(548,106), Pt(576,184), Pt(645,205), 8, 0x121720, 0x6a3c34, 0xb57165);
            Pipe(g, Pt(218,363), Pt(187,417), Pt(267,428), Pt(329,447), 17, 0x101821, 0x313c45, 0x4b5962);
            Pipe(g, Pt(290,99), Pt(293,171), Pt(292,274), Pt(275,349), 11, 0x111921, 0x9aa2a5, 0xcad0d0);
            Poly(g, 0x737d87, 0x2a333d, 0x080e16, 3, 304,105, 453,94, 494,110, 511,330,
                 481,383, 438,414, 308,411, 274,375, 268,343);
            Poly(g, 0xb9c5cb, 0x606d77, 0x151c23, 2.3f, 284,338, 457,331, 483,350,
                 478,373, 444,412, 315,408, 280,380);
            Poly(g, 0x58616b, 0x242a31, 0x121922, 2.5f, 317,100, 404,96, 407,333, 369,353, 292,348, 282,335);
            Poly(g, 0x636d79, 0x282f39, 0x141b22, 2.5f, 412,95, 469,97, 487,317, 480,348, 412,363, 398,349);
            for (int i = 0; i < 8; i++)
            {
                float x = 322 + i * 4.5f;
                Line(g, 0xb1b8bb, 2.0f, Pt(x, 108), Pt(x - 28 + i * 0.25f, 332));
            }
            for (int i = 0; i < 10; i++)
            {
                float x = 416 + i * 4.5f;
                Line(g, 0xc9d0d6, 1.8f, Pt(x, 105), Pt(x - 5 + i * 0.7f, 343));
            }
            Round(g, new RectangleF(359, 122, 36, 31), 6, 0x77808a, 0x292e34, 0x18212a, 2);
            Line(g, 0x919da6, 1.4f, Pt(368, 129), Pt(387, 129));
            GraphicsState gs = g.Save();
            g.TranslateTransform(351, 171);
            g.RotateTransform(96);
            Label(g, "BMW • M50", C(0xe4e8ed), 17, FontStyle.Bold, new RectangleF(0, -2, 123, 24));
            g.Restore(gs);

            // Six separately drawn intake runners and six rail details.
            Poly(g, 0x4b535d, 0x252b31, 0x11161b, 3, 535,111, 564,124, 574,332, 567,357,
                 510,354, 511,337, 530,317);
            for (int i = 0; i < 6; i++)
            {
                float y = 118 + i * 37;
                float x = 471 - i * 1.3f;
                using (GraphicsPath runner = new GraphicsPath())
                {
                    runner.StartFigure();
                    runner.AddBezier(x, y, x + 19, y - 8, x + 57, y - 8, x + 68, y + 2);
                    runner.AddBezier(x + 68, y + 2, x + 79, y + 13, x + 77, y + 30, x + 61, y + 28);
                    runner.AddBezier(x + 61, y + 28, x + 43, y + 16, x + 16, y + 21, x, y + 22);
                    runner.CloseFigure();
                    FillShape(g, runner, 0x777e86, 0x353c45, 0x222831, 2);
                }
                Pipe(g, Pt(x + 4, y + 3), Pt(x + 20, y - 1), Pt(x + 52, y - 3), Pt(x + 63, y + 4),
                     2, 0x4f5760, 0x737c85, 0x9aa1a7);
                Ellipse(g, x + 44, y + 20, 11, 7, 0xb6a48a, 0x625344, 0x262826, 1);
            }
            Line(g, 0x77634d, 3.3f, Pt(531,121), Pt(533,173), Pt(535,336));
            for (int i = 0; i < 6; i++) Bolt(g, 531 + i * 0.72f, 128 + i * 37, 3);
            Bolt(g, 310, 361, 4.7f); Bolt(g, 355, 366, 4); Bolt(g, 405, 386, 4);
            Bolt(g, 455, 369, 4.5f); Bolt(g, 299, 326, 3.5f); Bolt(g, 454, 105, 3);
            DrawPulley(g, 435, 398, 26);
            DrawPulley(g, 506, 361, 28);
            Pipe(g, Pt(507,392), Pt(499,419), Pt(486,433), Pt(483,444), 17, 0x0d1319, 0x293742, 0x485562);
        }

        private static void DrawPulley(Graphics g, float x, float y, float r)
        {
            Ellipse(g, x - r - 4, y - r - 4, 2 * r + 8, 2 * r + 8, 0x303a43, 0x121820, 0x0a1017, 2);
            Ellipse(g, x - r, y - r, 2 * r, 2 * r, 0x929da3, 0x3f4851, 0x111920, 2);
            Ellipse(g, x - r * .87f, y - r * .87f, 1.74f * r, 1.74f * r, 0x495362, 0x646d76, 0x283541, 1.4f);
            for (int i = 0; i < 7; i++)
            {
                double a = i * Math.PI * 2 / 7;
                float dx = (float)Math.Cos(a), dy = (float)Math.Sin(a);
                Line(g, 0xabb2b4, 1.4f, Pt(x + dx * r * .25f, y + dy * r * .25f),
                     Pt(x + dx * r * .82f, y + dy * r * .82f));
            }
            Bolt(g, x, y, r * .23f);
        }

        private static void DrawAccessories(Graphics g)
        {
            // Throttle, bellows, MAF body and air box.
            Poly(g, 0xb9c2c7, 0x555f66, 0x151c22, 2, 560,218, 591,221, 603,244, 598,270,
                 571,282, 559,267);
            Bolt(g, 568,229,3.5f); Bolt(g, 568,267,3.5f);
            Ellipse(g, 577, 229, 39, 47, 0x687580, 0x242e39, 0x141e28, 2.5f);
            Pipe(g, Pt(598,253), Pt(656,266), Pt(649,308), Pt(684,331), 36, 0x11191f, 0x3e4854, 0x5f6a73);
            for (int i = 0; i < 7; i++)
            {
                float x = 616 + i * 8, y = 264 + i * 7.5f;
                Line(g, 0x202a32, 2.8f, Pt(x + 13, y - 10), Pt(x - 10, y + 11));
                Line(g, 0x737d86, 1.15f, Pt(x + 17, y - 9), Pt(x - 6, y + 12));
            }
            Poly(g, 0xa5b1b8, 0x505b63, 0x17222b, 2.3f, 656,308, 693,305, 715,318,
                 717,349, 686,362, 652,345);
            Poly(g, 0x838d96, 0x3f4a53, 0x24313b, 1.4f, 665,315, 692,313, 706,322,
                 707,343, 680,351, 661,341);
            Bolt(g, 667, 320, 3); Bolt(g, 702, 341, 3);
            Poly(g, 0x59636a, 0x282e34, 0x131b23, 2.5f, 638,360, 724,347, 741,371,
                 741,426, 701,449, 635,435, 621,406);
            Poly(g, 0x626a70, 0x383f47, 0x141c24, 2, 644,365, 721,356, 735,373,
                 723,414, 637,421, 629,401);
            for (int i = 0; i < 7; i++)
                Line(g, 0x48535a, 1.8f, Pt(641 + 2 * i, 376 + i * 5), Pt(720 - i, 367 + i * 5));
            Ellipse(g, 752, 402, 56, 45, 0x5e6670, 0x222b32, 0x141d22, 2);
            Ellipse(g, 765, 406, 29, 23, 0x485760, 0x2c363f, 0x131b23, 1.4f);

            // Coolant neck, hose, reservoir and left-side equipment.
            Pipe(g, Pt(472,375), Pt(452,390), Pt(485,433), Pt(594,457), 18, 0x121a22, 0x38444d, 0x61707b);
            Ellipse(g, 456, 364, 35, 27, 0xb2bbc2, 0x65717b, 0x192228, 2);
            Bolt(g, 475, 377, 5);
            Poly(g, 0xe8f0de, 0x8bb7bb, 0x293d45, 2, 114,357, 156,350, 174,370, 169,419,
                 142,457, 87,453, 70,427, 81,386);
            Round(g, new RectangleF(110,354,34,12), 3, 0x697b85, 0x354753, 0x203743, 1.5f);
            Poly(g, 0xdbe7d5, 0x8aa4a1, 0x39575c, 2, 153,430, 208,420, 254,428, 268,458,
                 232,471, 172,467, 143,454);
            Round(g, new RectangleF(178, 421, 32, 12), 4, 0xda684b, 0x813622, 0x41262f, 1.2f);
            Ellipse(g, 207, 383, 39, 40, 0x646b6e, 0x293136, 0x222a2d, 2);
            Pipe(g, Pt(218,301), Pt(241,290), Pt(224,271), Pt(202,267), 6, 0x1a2530, 0x3b5974, 0x7c9eb7);
        }

        private static void DrawLeader(Graphics g, Callout c, bool present)
        {
            RectangleF b = c.Box;
            PointF a = c.Anchor;
            float cy = b.Top + b.Height * .52f;
            PointF end;
            if (a.Y < b.Top && a.X >= b.Left - 10 && a.X <= b.Right + 10)
                end = Pt(Math.Max(b.Left + 12, Math.Min(b.Right - 12, a.X)), b.Top);
            else
                end = Pt(a.X > b.Right ? b.Right : b.Left, cy);
            PointF bend = end.Y == b.Top ? Pt(end.X, end.Y - 13)
                : Pt(end.X + (a.X > end.X ? 13 : -13), end.Y);
            Line(g, 0x182431, 3.5f, a, bend, end);
            Line(g, present ? 0x8ce0f3 : 0xd4e4ed, 1.6f, a, bend, end);
            Ellipse(g, a.X - 3.6f, a.Y - 3.6f, 7.2f, 7.2f,
                present ? 0xb1fbff : 0xf1f6f7, present ? 0x58a4ba : 0xb1c6d6, 0x25404f, 1.2f);
        }

        private static void DrawCallout(Graphics g, Callout c, Reading r, float scale)
        {
            RectangleF b = c.Box;
            Round(g, new RectangleF(b.X + 2, b.Y + 3, b.Width, b.Height), 5, 0x172535, 0x172535, 0x172535, 1);
            Round(g, b, 5, 0xf7fbfd, 0xdceaf2, r == null ? 0x8da5b6 : 0x38829a, 1.2f);
            Line(g, r == null ? 0x8ea5b1 : 0x3b8fa9, 2.5f, Pt(b.Left + 5, b.Top + 7), Pt(b.Left + 5, b.Bottom - 7));
            float font = Math.Min(16, Math.Max(12.6f, 8f / scale));
            Label(g, c.Label, C(0x172d3d), font, FontStyle.Bold,
                new RectangleF(b.Left + 11, b.Top + 4, b.Width - 17, 18));
            Label(g, r == null ? Missing : r.Text, C(r == null ? 0x526671 : 0x173842),
                Math.Min(15, Math.Max(12.3f, 8f / scale)), r == null ? FontStyle.Regular : FontStyle.Bold,
                new RectangleF(b.Left + 11, b.Top + 21, b.Width - 17, r == null ? 22 : 15));
            if (r != null)
                Label(g, r.Provenance, C(0x516575), 10.2f, FontStyle.Regular,
                    new RectangleF(b.Left + 11, b.Top + 36, b.Width - 17, 11.8f));
        }

        private static void Label(Graphics g, string text, Color c, float size, FontStyle style, RectangleF b)
        {
            using (Font font = new Font(FontFamily.GenericSansSerif, size, style, GraphicsUnit.Pixel))
            using (Brush ink = new SolidBrush(c))
            using (StringFormat f = new StringFormat {
                Trimming = StringTrimming.EllipsisCharacter, FormatFlags = StringFormatFlags.NoWrap
            })
                g.DrawString(text, font, ink, b, f);
        }
    }
}
