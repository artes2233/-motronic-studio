using System;
using System.Collections.Generic;
using System.Globalization;
using System.IO;
using System.Linq;
using System.Security.Cryptography;
using System.Xml.Linq;

namespace MotronicStudio.Wpf.Models;

public sealed class XdfLoadResult
{
    public required List<CalibrationMap> Maps { get; init; }
    public required string Title { get; init; }
    public required int SkippedCount { get; init; }
    public required List<string> Warnings { get; init; }
}

public static class XdfBinaryLoader
{
    public const int ExpectedBinSize = 32768; // 32 KB (0x8000)
    public const string Stock7951Sha256 = "57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822";

    public static byte[] LoadBinary(string path, out string sha256Hex, out bool isStock7951)
    {
        byte[] bytes = File.ReadAllBytes(path);
        if (bytes.Length != ExpectedBinSize)
            throw new InvalidDataException($"Ожидался файл ровно 32 КБ ({ExpectedBinSize} байт), получено {bytes.Length} байт.");

        sha256Hex = Convert.ToHexString(SHA256.HashData(bytes)).ToLowerInvariant();
        isStock7951 = sha256Hex == Stock7951Sha256;
        return bytes;
    }

    public static XdfLoadResult LoadXdf(string xdfPath, byte[] binData)
    {
        var doc = XDocument.Load(xdfPath, LoadOptions.None);
        var root = doc.Root;
        if (root == null || root.Name.LocalName != "XDFFORMAT")
            throw new InvalidDataException("Файл не является корректным TunerPro XDF (отсутствует XDFFORMAT).");

        var header = root.Element("XDFHEADER");
        string defTitle = header?.Element("deftitle")?.Value?.Trim() ?? Path.GetFileName(xdfPath);

        int baseOffset = 0;
        int subtract = 0;
        var baseNode = header?.Element("BASEOFFSET");
        if (baseNode != null)
        {
            baseOffset = ParseInt(baseNode.Attribute("offset")?.Value, 0);
            subtract = ParseInt(baseNode.Attribute("subtract")?.Value, 0);
        }
        int ToFileOffset(int addr) => subtract == 1 ? addr - baseOffset : addr + baseOffset;

        var defNode = header?.Element("DEFAULTS");
        int defBits = ParseInt(defNode?.Attribute("datasizeinbits")?.Value, 8);
        int defLsb = ParseInt(defNode?.Attribute("lsbfirst")?.Value, 0);
        int defSigned = ParseInt(defNode?.Attribute("signed")?.Value, 0);
        int defDecimals = ParseInt(defNode?.Attribute("sigdigits")?.Value, 2);

        var maps = new List<CalibrationMap>();
        var warnings = new List<string>();
        int skipped = 0;

        foreach (var node in root.Elements())
        {
            bool isTable = node.Name.LocalName == "XDFTABLE";
            bool isConst = node.Name.LocalName == "XDFCONSTANT";
            if (!isTable && !isConst) continue;

            string title = node.Element("title")?.Value?.Trim() ?? node.Attribute("uniqueid")?.Value ?? "Unnamed";
            string desc = node.Element("description")?.Value?.Trim() ?? "";

            XElement? zAxis = isTable
                ? node.Elements("XDFAXIS").FirstOrDefault(e => e.Attribute("id")?.Value == "z")
                : node;
            var emb = zAxis?.Element("EMBEDDEDDATA");
            if (emb == null) { skipped++; continue; }

            int rawAddr = ParseInt(emb.Attribute("mmedaddress")?.Value, -1);
            if (rawAddr < 0) { skipped++; continue; }
            int fileOffset = ToFileOffset(rawAddr);

            int bits = ParseInt(emb.Attribute("mmedelementsizebits")?.Value, defBits);
            if (bits is not (8 or 16 or 32))
            {
                skipped++;
                warnings.Add($"{title}: не поддерживаемая разрядность {bits} бит.");
                continue;
            }

            int rows = isConst ? 1 : ParseInt(emb.Attribute("mmedrowcount")?.Value, 1);
            int cols = isConst ? 1 : ParseInt(emb.Attribute("mmedcolcount")?.Value, 1);
            if (rows < 1 || cols < 1) { skipped++; continue; }

            int byteSize = bits / 8;
            int totalBytes = rows * cols * byteSize;
            if (fileOffset < 0 || fileOffset + totalBytes > binData.Length)
            {
                skipped++;
                warnings.Add($"{title}: адрес 0x{fileOffset:X4} (+{totalBytes} Б) выходит за пределы 32 КБ.");
                continue;
            }

            int flags = ParseInt(emb.Attribute("mmedtypeflags")?.Value, defSigned + 2 * defLsb);
            bool isSigned = (flags & 0x01) != 0;
            bool isLittleEndian = (flags & 0x02) != 0;

            string unit = zAxis?.Element("units")?.Value?.Trim() ?? "RAW";
            int dec = Math.Clamp(ParseInt(zAxis?.Element("decimalpl")?.Value, defDecimals), 0, 4);
            string equation = zAxis?.Element("MATH")?.Attribute("equation")?.Value?.Trim() ?? "X";

            double rawMin = bits switch
            {
                8 => isSigned ? sbyte.MinValue : byte.MinValue,
                16 => isSigned ? short.MinValue : ushort.MinValue,
                _ => isSigned ? int.MinValue : 0
            };
            double rawMax = bits switch
            {
                8 => isSigned ? sbyte.MaxValue : byte.MaxValue,
                16 => isSigned ? short.MaxValue : ushort.MaxValue,
                _ => isSigned ? int.MaxValue : uint.MaxValue
            };

            double dMin = ParseDouble(zAxis?.Element("min")?.Value, Math.Min(EvalEquation(equation, rawMin), EvalEquation(equation, rawMax)));
            double dMax = ParseDouble(zAxis?.Element("max")?.Value, Math.Max(EvalEquation(equation, rawMin), EvalEquation(equation, rawMax)));
            if (dMax <= dMin) { dMin = 0; dMax = Math.Max(1, rawMax); }

            // Read axis labels
            double[] xAxis = ReadAxisLabels(node, "x", cols, out string xUnit, out bool xLabelsComplete);
            double[] yAxis = ReadAxisLabels(node, "y", rows, out string yUnit, out bool yLabelsComplete);

            var stock = new double[rows, cols];
            var vals = new double[rows, cols];
            for (int r = 0; r < rows; r++)
            {
                for (int c = 0; c < cols; c++)
                {
                    int off = fileOffset + (r * cols + c) * byteSize;
                    double raw = ReadRaw(binData, off, bits, isSigned, isLittleEndian);
                    double eng = Math.Round(EvalEquation(equation, raw), dec);
                    stock[r, c] = eng;
                    vals[r, c] = eng;
                }
            }

            double step = dec == 0 ? 1 : Math.Pow(10, -dec);
            string group = isConst ? "Константы XDF" : (rows == 1 ? "Кривые и таблицы XDF" : "3D-карты XDF");

            maps.Add(new CalibrationMap
            {
                Id = $"xdf_{rawAddr:X4}_{maps.Count}",
                Group = group,
                Name = title,
                Description = desc,
                Unit = unit,
                Step = step,
                Decimals = dec,
                Min = dMin,
                Max = dMax,
                Is1D = rows == 1,
                XLabel = string.IsNullOrWhiteSpace(xUnit) ? "X" : xUnit,
                YLabel = string.IsNullOrWhiteSpace(yUnit) ? (rows == 1 ? unit : "Y") : yUnit,
                XAxis = xAxis,
                YAxis = yAxis,
                XAxisLabelsComplete = xLabelsComplete,
                YAxisLabelsComplete = yLabelsComplete,
                Stock = stock,
                Values = vals,
                BinOffset = fileOffset,
                Bits = bits,
                IsSigned = isSigned,
                IsLittleEndian = isLittleEndian,
                Equation = equation
            });
        }

        return new XdfLoadResult
        {
            Maps = maps,
            Title = defTitle,
            SkippedCount = skipped,
            Warnings = warnings
        };
    }

    public static void ApplyMapsToBinary(IEnumerable<CalibrationMap> maps, byte[] targetBin)
    {
        foreach (var m in maps)
        {
            if (!m.BinOffset.HasValue) continue;
            int byteSize = m.Bits / 8;
            for (int r = 0; r < m.Rows; r++)
            {
                for (int c = 0; c < m.Cols; c++)
                {
                    int off = m.BinOffset.Value + (r * m.Cols + c) * byteSize;
                    if (off < 0 || off + byteSize > targetBin.Length) continue;
                    double raw = InvertEquation(m.Equation, m.Values[r, c], m.Bits, m.IsSigned);
                    WriteRaw(targetBin, off, m.Bits, m.IsSigned, m.IsLittleEndian, raw);
                }
            }
        }
    }

    private static double[] ReadAxisLabels(XElement tableNode, string id, int count, out string unit, out bool complete)
    {
        unit = "";
        complete = false;
        var axisNode = tableNode.Elements("XDFAXIS").FirstOrDefault(e => e.Attribute("id")?.Value == id);
        if (axisNode == null) return Enumerable.Range(0, count).Select(i => (double)i).ToArray();

        unit = axisNode.Element("units")?.Value?.Trim() ?? "";
        var result = Enumerable.Range(0, count).Select(i => (double)i).ToArray();
        var explicitLabel = new bool[count];
        foreach (var lbl in axisNode.Elements("LABEL"))
        {
            int idx = ParseInt(lbl.Attribute("index")?.Value, -1);
            if (idx >= 0 && idx < count && double.TryParse(lbl.Attribute("value")?.Value?.Replace(',', '.'),
                    NumberStyles.Float, CultureInfo.InvariantCulture, out double v))
            {
                result[idx] = v;
                explicitLabel[idx] = double.IsFinite(v);
            }
        }
        complete = explicitLabel.All(x => x);
        return result;
    }

    private static double ReadRaw(byte[] data, int off, int bits, bool signed, bool le)
    {
        if (bits == 8) return signed ? (sbyte)data[off] : data[off];
        if (bits == 16)
        {
            ushort u = le
                ? (ushort)(data[off] | (data[off + 1] << 8))
                : (ushort)((data[off] << 8) | data[off + 1]);
            return signed ? (short)u : u;
        }
        uint u32 = le
            ? (uint)(data[off] | (data[off + 1] << 8) | (data[off + 2] << 16) | (data[off + 3] << 24))
            : (uint)((data[off] << 24) | (data[off + 1] << 16) | (data[off + 2] << 8) | data[off + 3]);
        return signed ? (int)u32 : u32;
    }

    private static void WriteRaw(byte[] data, int off, int bits, bool signed, bool le, double rawVal)
    {
        if (bits == 8)
        {
            if (signed) data[off] = unchecked((byte)(sbyte)Math.Clamp(Math.Round(rawVal), sbyte.MinValue, sbyte.MaxValue));
            else data[off] = (byte)Math.Clamp(Math.Round(rawVal), byte.MinValue, byte.MaxValue);
            return;
        }
        if (bits == 16)
        {
            ushort u = signed
                ? unchecked((ushort)(short)Math.Clamp(Math.Round(rawVal), short.MinValue, short.MaxValue))
                : (ushort)Math.Clamp(Math.Round(rawVal), ushort.MinValue, ushort.MaxValue);
            if (le) { data[off] = (byte)(u & 0xFF); data[off + 1] = (byte)(u >> 8); }
            else { data[off] = (byte)(u >> 8); data[off + 1] = (byte)(u & 0xFF); }
            return;
        }
        uint u32 = signed
            ? unchecked((uint)(int)Math.Clamp(Math.Round(rawVal), int.MinValue, int.MaxValue))
            : (uint)Math.Clamp(Math.Round(rawVal), 0, uint.MaxValue);
        if (le)
        {
            data[off] = (byte)(u32 & 0xFF);
            data[off + 1] = (byte)((u32 >> 8) & 0xFF);
            data[off + 2] = (byte)((u32 >> 16) & 0xFF);
            data[off + 3] = (byte)((u32 >> 24) & 0xFF);
        }
        else
        {
            data[off] = (byte)((u32 >> 24) & 0xFF);
            data[off + 1] = (byte)((u32 >> 16) & 0xFF);
            data[off + 2] = (byte)((u32 >> 8) & 0xFF);
            data[off + 3] = (byte)(u32 & 0xFF);
        }
    }

    // Minimal recursive-descent evaluator for XDF equations (+ - * / ( ) X)
    public static double EvalEquation(string eq, double x)
    {
        if (string.IsNullOrWhiteSpace(eq) || eq.Trim().Equals("X", StringComparison.OrdinalIgnoreCase))
            return x;
        int pos = 0;
        string s = eq.Replace(" ", "");

        double ParseExpr()
        {
            double v = ParseTerm();
            while (pos < s.Length && (s[pos] == '+' || s[pos] == '-'))
            {
                char op = s[pos++];
                double r = ParseTerm();
                v = op == '+' ? v + r : v - r;
            }
            return v;
        }

        double ParseTerm()
        {
            double v = ParseFactor();
            while (pos < s.Length && (s[pos] == '*' || s[pos] == '/'))
            {
                char op = s[pos++];
                double r = ParseFactor();
                v = op == '*' ? v * r : (Math.Abs(r) < 1e-12 ? 0 : v / r);
            }
            return v;
        }

        double ParseFactor()
        {
            if (pos < s.Length && s[pos] == '-') { pos++; return -ParseFactor(); }
            if (pos < s.Length && s[pos] == '+') { pos++; return ParseFactor(); }
            if (pos < s.Length && s[pos] == '(')
            {
                pos++;
                double v = ParseExpr();
                if (pos < s.Length && s[pos] == ')') pos++;
                return v;
            }
            if (pos < s.Length && (s[pos] == 'X' || s[pos] == 'x')) { pos++; return x; }
            int start = pos;
            while (pos < s.Length && (char.IsDigit(s[pos]) || s[pos] == '.')) pos++;
            if (pos == start) return x;
            return double.TryParse(s[start..pos], NumberStyles.Float, CultureInfo.InvariantCulture, out double num) ? num : 0;
        }

        try { return ParseExpr(); }
        catch { return x; }
    }

    private static double InvertEquation(string eq, double targetEng, int bits, bool signed)
    {
        if (string.IsNullOrWhiteSpace(eq) || eq.Trim().Equals("X", StringComparison.OrdinalIgnoreCase))
            return targetEng;

        // Solve linear monotonic equation accurately using endpoints
        double lo = bits == 8 ? (signed ? sbyte.MinValue : 0) : bits == 16 ? (signed ? short.MinValue : 0) : (signed ? int.MinValue : 0);
        double hi = bits == 8 ? (signed ? sbyte.MaxValue : 255) : bits == 16 ? (signed ? short.MaxValue : 65535) : (signed ? int.MaxValue : uint.MaxValue);
        double fLo = EvalEquation(eq, lo);
        double fHi = EvalEquation(eq, hi);
        if (Math.Abs(fHi - fLo) < 1e-9) return 0;
        double est = lo + (targetEng - fLo) * (hi - lo) / (fHi - fLo);
        return Math.Clamp(Math.Round(est), lo, hi);
    }

    private static int ParseInt(string? raw, int fallback)
    {
        if (string.IsNullOrWhiteSpace(raw)) return fallback;
        string s = raw.Trim();
        if (s.StartsWith("0x", StringComparison.OrdinalIgnoreCase))
            return int.TryParse(s[2..], NumberStyles.HexNumber, CultureInfo.InvariantCulture, out int h) ? h : fallback;
        return int.TryParse(s, NumberStyles.Integer, CultureInfo.InvariantCulture, out int d) ? d : fallback;
    }

    private static double ParseDouble(string? raw, double fallback)
    {
        if (string.IsNullOrWhiteSpace(raw)) return fallback;
        return double.TryParse(raw.Trim().Replace(',', '.'), NumberStyles.Float, CultureInfo.InvariantCulture, out double v) ? v : fallback;
    }
}
