using System;
using System.Collections.Generic;

namespace MotronicStudio.Wpf.Models;

// Read-only numeric projection of the already published B25 display fixture.
// The ordinal identifies a catalogue row only; it is not a machine location.
// No file loader, controller, editing or calibration conversion is present.
internal sealed class PublishedStockMapTable
{
    public int Ordinal { get; }
    public int Rows { get; }
    public int Columns { get; }
    public IReadOnlyList<byte> RowNodes { get; }
    public IReadOnlyList<byte> ColumnNodes { get; }
    public IReadOnlyList<byte> Cells { get; }
    public bool IsCurve => ColumnNodes.Count == 0;
    public string Shape => $"{Rows}×{Columns}";

    internal PublishedStockMapTable(int ordinal, int rows, int columns,
        byte[] rowNodes, byte[] columnNodes, byte[] cells)
    {
        if (ordinal is < 1 or > 99 || rows <= 0 || columns <= 0 ||
            rowNodes.Length != rows || (columns == 1 ? columnNodes.Length != 0 : columnNodes.Length != columns) ||
            cells.Length != checked(rows * columns))
            throw new ArgumentException("Invalid published reference table.");
        Ordinal = ordinal; Rows = rows; Columns = columns;
        RowNodes = Array.AsReadOnly((byte[])rowNodes.Clone());
        ColumnNodes = Array.AsReadOnly((byte[])columnNodes.Clone());
        Cells = Array.AsReadOnly((byte[])cells.Clone());
    }

    public byte Cell(int row, int column)
    {
        if ((uint)row >= (uint)Rows || (uint)column >= (uint)Columns)
            throw new ArgumentOutOfRangeException();
        return Cells[row * Columns + column];
    }
}

internal static class PublishedStockMapCatalog
{
    internal const string Source = "Studio 1.3.6 / Alpha6 catalog fixture (B25), commit 09e54beb97aa6cb7101d3b993f726fd199db87d8";
    internal const string SourcePath = "studio/windows/v1.3.6/tests/fixtures/data/catalog.json";
    internal const string Scope = "PINNED_ROM_RAW_ONLY";

    // Only ordinal, dimensions and displayed numeric RAW cells/nodes are
    // retained from variants.b25.maps. The fixture's other fields are omitted.
    internal static IReadOnlyList<PublishedStockMapTable> All { get; } =
        Array.AsReadOnly(new PublishedStockMapTable[]
        {
            new(1, 15, 1, new byte[] { 15, 20, 25, 34, 50, 79, 111, 159, 201, 227, 240, 246, 250, 251, 252 }, Array.Empty<byte>(), new byte[] { 255, 237, 224, 207, 183, 156, 134, 106, 80, 58, 40, 28, 15, 9, 0 }),
            new(2, 3, 1, new byte[] { 90, 117, 144 }, Array.Empty<byte>(), new byte[] { 4, 5, 6 }),
            new(3, 4, 1, new byte[] { 24, 51, 104, 171 }, Array.Empty<byte>(), new byte[] { 23, 20, 16, 16 }),
            new(4, 2, 1, new byte[] { 51, 104 }, Array.Empty<byte>(), new byte[] { 5, 8 }),
            new(5, 8, 1, new byte[] { 77, 78, 87, 108, 109, 188, 208, 209 }, Array.Empty<byte>(), new byte[] { 0, 94, 70, 70, 41, 41, 41, 0 }),
            new(6, 8, 1, new byte[] { 51, 64, 77, 86, 87, 108, 109, 117 }, Array.Empty<byte>(), new byte[] { 0, 0, 0, 0, 70, 70, 0, 0 }),
            new(7, 3, 1, new byte[] { 103, 128, 153 }, Array.Empty<byte>(), new byte[] { 83, 128, 173 }),
            new(8, 4, 1, new byte[] { 20, 50, 75, 100 }, Array.Empty<byte>(), new byte[] { 200, 200, 200, 200 }),
            new(9, 5, 1, new byte[] { 117, 147, 176, 206, 235 }, Array.Empty<byte>(), new byte[] { 179, 108, 68, 44, 22 }),
            new(10, 4, 6, new byte[] { 20, 30, 50, 100 }, new byte[] { 10, 24, 45, 90, 140, 200 }, new byte[] { 255, 240, 224, 128, 80, 48, 255, 240, 224, 160, 96, 48, 255, 240, 224, 160, 64, 32, 255, 240, 224, 160, 64, 16 }),
            new(11, 6, 1, new byte[] { 14, 16, 40, 50, 75, 125 }, Array.Empty<byte>(), new byte[] { 253, 253, 253, 253, 253, 253 }),
            new(12, 6, 1, new byte[] { 14, 16, 40, 50, 100, 125 }, Array.Empty<byte>(), new byte[] { 253, 41, 41, 253, 253, 253 }),
            new(13, 4, 4, new byte[] { 90, 118, 145, 171 }, new byte[] { 23, 63, 118, 177 }, new byte[] { 19, 24, 41, 193, 19, 24, 41, 193, 19, 24, 41, 193, 19, 24, 41, 193 }),
            new(14, 8, 5, new byte[] { 5, 13, 25, 50, 75, 100, 150, 200 }, new byte[] { 23, 64, 104, 144, 184 }, new byte[] { 137, 133, 128, 125, 123, 137, 133, 128, 125, 123, 134, 132, 128, 126, 125, 132, 131, 128, 127, 127, 131, 130, 128, 127, 127, 131, 130, 128, 127, 127, 128, 128, 128, 128, 128, 128, 128, 128, 128, 128 }),
            new(15, 6, 1, new byte[] { 24, 51, 64, 77, 104, 171 }, Array.Empty<byte>(), new byte[] { 179, 99, 64, 45, 26, 0 }),
            new(16, 5, 1, new byte[] { 101, 108, 116, 123, 152 }, Array.Empty<byte>(), new byte[] { 141, 136, 133, 133, 139 }),
            new(17, 4, 4, new byte[] { 20, 30, 50, 125 }, new byte[] { 40, 60, 100, 140 }, new byte[] { 77, 89, 122, 154, 54, 64, 92, 128, 42, 50, 69, 102, 17, 19, 26, 45 }),
            new(18, 6, 6, new byte[] { 28, 38, 55, 75, 81, 88 }, new byte[] { 20, 40, 60, 80, 100, 120 }, new byte[] { 205, 220, 224, 228, 232, 255, 205, 220, 224, 228, 232, 255, 205, 220, 224, 228, 232, 255, 205, 220, 224, 228, 232, 255, 205, 220, 224, 228, 232, 255, 255, 255, 255, 255, 255, 255 }),
            new(19, 6, 1, new byte[] { 24, 51, 64, 77, 104, 171 }, Array.Empty<byte>(), new byte[] { 169, 88, 53, 37, 26, 0 }),
            new(20, 4, 1, new byte[] { 4, 8, 16, 24 }, Array.Empty<byte>(), new byte[] { 90, 115, 141, 154 }),
            new(21, 4, 1, new byte[] { 8, 16, 24, 32 }, Array.Empty<byte>(), new byte[] { 90, 77, 64, 51 }),
            new(22, 6, 1, new byte[] { 23, 50, 76, 103, 144, 177 }, Array.Empty<byte>(), new byte[] { 128, 87, 65, 44, 15, 0 }),
            new(23, 4, 1, new byte[] { 90, 117, 144, 170 }, Array.Empty<byte>(), new byte[] { 0, 0, 0, 0 }),
            new(24, 4, 1, new byte[] { 23, 46, 61, 69 }, Array.Empty<byte>(), new byte[] { 0, 64, 64, 0 }),
            new(25, 6, 3, new byte[] { 13, 15, 20, 25, 38, 45 }, new byte[] { 20, 30, 52 }, new byte[] { 128, 128, 128, 128, 128, 128, 128, 128, 128, 128, 128, 128, 128, 128, 128, 115, 115, 116 }),
            new(26, 16, 1, new byte[] { 20, 25, 33, 43, 55, 63, 74, 84, 94, 103, 113, 125, 135, 144, 150, 160 }, Array.Empty<byte>(), new byte[] { 139, 138, 138, 143, 140, 140, 140, 141, 142, 142, 143, 141, 142, 140, 141, 140 }),
            new(27, 16, 12, new byte[] { 20, 25, 33, 43, 55, 63, 74, 84, 94, 103, 113, 125, 135, 144, 150, 160 }, new byte[] { 20, 30, 40, 52, 64, 78, 92, 106, 120, 134, 148, 162 }, new byte[] { 128, 128, 128, 128, 128, 128, 128, 128, 129, 129, 129, 129, 128, 128, 128, 129, 129, 129, 129, 129, 133, 133, 133, 133, 128, 128, 128, 129, 129, 129, 129, 128, 128, 128, 128, 128, 129, 129, 129, 129, 129, 129, 129, 130, 131, 131, 131, 131, 129, 129, 129, 130, 130, 131, 131, 131, 129, 129, 129, 129, 130, 130, 130, 130, 130, 131, 131, 130, 129, 129, 129, 129, 130, 130, 130, 131, 131, 131, 131, 130, 129, 129, 129, 129, 130, 130, 131, 131, 132, 132, 131, 131, 131, 131, 131, 131, 130, 130, 131, 132, 132, 132, 131, 131, 132, 132, 132, 132, 131, 132, 132, 132, 132, 131, 131, 132, 132, 132, 132, 132, 131, 132, 133, 133, 132, 131, 131, 132, 132, 132, 132, 132, 131, 132, 133, 133, 132, 132, 132, 131, 131, 131, 131, 131, 129, 130, 133, 133, 132, 132, 132, 131, 131, 135, 141, 143, 129, 130, 133, 133, 132, 132, 131, 130, 136, 138, 140, 140, 129, 130, 133, 132, 132, 132, 130, 133, 137, 140, 141, 141, 129, 130, 132, 132, 132, 132, 130, 136, 138, 140, 140, 140 }),
            new(28, 4, 1, new byte[] { 24, 51, 91, 184 }, Array.Empty<byte>(), new byte[] { 168, 82, 28, 6 }),
            new(29, 3, 1, new byte[] { 1, 5, 30 }, Array.Empty<byte>(), new byte[] { 218, 166, 102 }),
            new(30, 3, 1, new byte[] { 4, 9, 18 }, Array.Empty<byte>(), new byte[] { 243, 192, 128 }),
            new(31, 4, 1, new byte[] { 90, 117, 144, 170 }, Array.Empty<byte>(), new byte[] { 48, 44, 40, 36 }),
            new(32, 4, 1, new byte[] { 23, 46, 61, 69 }, Array.Empty<byte>(), new byte[] { 16, 16, 16, 16 }),
            new(33, 6, 7, new byte[] { 20, 30, 45, 65, 90, 125 }, new byte[] { 0, 8, 16, 32, 64, 96, 160 }, new byte[] { 19, 46, 78, 109, 123, 124, 125, 14, 33, 61, 95, 114, 116, 116, 9, 23, 44, 85, 114, 117, 118, 6, 16, 31, 68, 110, 116, 118, 4, 11, 21, 51, 111, 122, 126, 3, 8, 15, 37, 107, 135, 147 }),
            new(34, 4, 4, new byte[] { 20, 30, 50, 100 }, new byte[] { 20, 50, 98, 140 }, new byte[] { 128, 128, 128, 192, 96, 96, 96, 160, 64, 64, 64, 128, 16, 16, 16, 32 }),
            new(35, 5, 1, new byte[] { 24, 51, 103, 143, 177 }, Array.Empty<byte>(), new byte[] { 250, 205, 160, 77, 0 }),
            new(36, 4, 4, new byte[] { 20, 30, 50, 100 }, new byte[] { 20, 50, 98, 140 }, new byte[] { 230, 230, 230, 179, 192, 192, 192, 154, 128, 128, 128, 102, 72, 72, 72, 51 }),
            new(37, 4, 1, new byte[] { 51, 104, 144, 171 }, Array.Empty<byte>(), new byte[] { 128, 102, 61, 12 }),
            new(38, 4, 4, new byte[] { 20, 30, 50, 100 }, new byte[] { 24, 64, 117, 171 }, new byte[] { 9, 9, 9, 6, 9, 9, 9, 3, 4, 4, 4, 1, 3, 3, 3, 1 }),
            new(39, 4, 4, new byte[] { 20, 30, 50, 100 }, new byte[] { 64, 112, 144, 176 }, new byte[] { 2, 3, 5, 7, 2, 4, 7, 7, 2, 5, 8, 8, 3, 7, 8, 8 }),
            new(40, 4, 1, new byte[] { 23, 64, 103, 157 }, Array.Empty<byte>(), new byte[] { 35, 30, 27, 23 }),
            new(41, 4, 1, new byte[] { 20, 30, 50, 200 }, Array.Empty<byte>(), new byte[] { 0, 0, 5, 8 }),
            new(42, 4, 1, new byte[] { 25, 50, 75, 125 }, Array.Empty<byte>(), new byte[] { 10, 10, 10, 10 }),
            new(43, 4, 1, new byte[] { 94, 104, 124, 130 }, Array.Empty<byte>(), new byte[] { 25, 255, 255, 25 }),
            new(44, 4, 1, new byte[] { 25, 37, 50, 75 }, Array.Empty<byte>(), new byte[] { 20, 20, 0, 0 }),
            new(45, 4, 1, new byte[] { 25, 37, 50, 75 }, Array.Empty<byte>(), new byte[] { 0, 0, 0, 0 }),
            new(46, 4, 1, new byte[] { 16, 62, 100, 150 }, Array.Empty<byte>(), new byte[] { 29, 30, 31, 32 }),
            new(47, 3, 1, new byte[] { 4, 9, 18 }, Array.Empty<byte>(), new byte[] { 37, 47, 54 }),
            new(48, 3, 1, new byte[] { 24, 77, 171 }, Array.Empty<byte>(), new byte[] { 37, 30, 25 }),
            new(49, 4, 1, new byte[] { 23, 74, 91, 164 }, Array.Empty<byte>(), new byte[] { 42, 38, 30, 30 }),
            new(50, 5, 1, new byte[] { 101, 108, 116, 144, 148 }, Array.Empty<byte>(), new byte[] { 30, 30, 0, 0, 0 }),
            new(51, 6, 1, new byte[] { 70, 79, 91, 109, 117, 120 }, Array.Empty<byte>(), new byte[] { 36, 36, 36, 36, 36, 30 }),
            new(52, 5, 1, new byte[] { 91, 108, 113, 137, 148 }, Array.Empty<byte>(), new byte[] { 0, 17, 27, 27, 20 }),
            new(53, 4, 1, new byte[] { 64, 191, 204, 224 }, Array.Empty<byte>(), new byte[] { 30, 30, 29, 26 }),
            new(54, 6, 6, new byte[] { 24, 43, 55, 63, 78, 84 }, new byte[] { 30, 40, 64, 84, 100, 110 }, new byte[] { 77, 77, 77, 46, 0, 0, 179, 205, 205, 136, 60, 0, 179, 215, 215, 205, 68, 0, 179, 222, 222, 222, 68, 0, 179, 205, 205, 205, 68, 0, 0, 0, 0, 0, 0, 0 }),
            new(55, 8, 1, new byte[] { 15, 16, 21, 25, 33, 43, 55, 74 }, Array.Empty<byte>(), new byte[] { 48, 43, 43, 47, 50, 55, 56, 64 }),
            new(56, 4, 1, new byte[] { 50, 70, 90, 110 }, Array.Empty<byte>(), new byte[] { 30, 30, 30, 30 }),
            new(57, 16, 6, new byte[] { 20, 25, 38, 51, 62, 75, 81, 94, 101, 110, 118, 127, 135, 144, 151, 162 }, new byte[] { 100, 116, 132, 148, 164, 180 }, new byte[] { 38, 33, 32, 31, 30, 30, 44, 38, 36, 34, 34, 34, 56, 49, 46, 43, 42, 42, 59, 57, 52, 48, 46, 46, 64, 60, 56, 55, 54, 54, 68, 63, 60, 59, 58, 58, 70, 67, 65, 63, 62, 62, 70, 66, 63, 61, 60, 60, 69, 66, 60, 59, 56, 56, 68, 64, 58, 54, 52, 52, 68, 64, 60, 55, 52, 52, 68, 65, 61, 56, 53, 53, 68, 65, 60, 56, 53, 53, 68, 64, 60, 56, 53, 53, 68, 64, 60, 55, 54, 53, 70, 66, 62, 58, 58, 58 }),
            new(58, 16, 12, new byte[] { 20, 25, 33, 43, 55, 63, 74, 84, 94, 103, 110, 125, 135, 144, 152, 160 }, new byte[] { 20, 30, 40, 52, 64, 78, 92, 106, 120, 132, 148, 164 }, new byte[] { 43, 43, 53, 61, 50, 45, 42, 34, 33, 32, 31, 30, 43, 47, 53, 61, 55, 49, 47, 42, 37, 36, 34, 34, 47, 50, 56, 62, 58, 51, 50, 47, 44, 41, 39, 38, 50, 56, 63, 63, 59, 58, 56, 53, 48, 45, 43, 42, 55, 64, 64, 66, 63, 60, 58, 57, 55, 54, 52, 51, 60, 66, 66, 67, 64, 63, 62, 60, 57, 56, 55, 54, 64, 72, 72, 70, 69, 66, 65, 64, 62, 60, 59, 58, 72, 77, 77, 75, 72, 69, 68, 67, 66, 65, 63, 62, 77, 87, 82, 79, 74, 73, 71, 68, 66, 65, 63, 62, 77, 88, 82, 79, 77, 73, 72, 68, 65, 60, 58, 57, 77, 86, 82, 79, 76, 72, 70, 67, 63, 59, 56, 53, 77, 86, 81, 77, 75, 72, 70, 67, 63, 60, 57, 54, 87, 87, 81, 78, 75, 72, 70, 67, 63, 60, 57, 54, 86, 86, 81, 78, 75, 73, 70, 66, 62, 59, 56, 53, 84, 84, 81, 78, 75, 73, 70, 65, 62, 58, 55, 53, 84, 84, 84, 81, 78, 74, 72, 68, 65, 62, 61, 60 }),
            new(59, 3, 4, new byte[] { 184, 197, 211 }, new byte[] { 104, 124, 137, 151 }, new byte[] { 0, 5, 8, 10, 3, 7, 10, 12, 6, 10, 13, 15 }),
            new(60, 12, 5, new byte[] { 25, 35, 50, 63, 75, 88, 94, 100, 113, 125, 138, 150 }, new byte[] { 52, 92, 112, 130, 148 }, new byte[] { 0, 179, 255, 255, 255, 0, 179, 205, 205, 205, 0, 128, 128, 128, 128, 0, 205, 255, 255, 255, 0, 205, 255, 255, 255, 0, 77, 77, 77, 77, 0, 128, 128, 180, 180, 51, 90, 205, 205, 205, 51, 189, 189, 189, 189, 51, 192, 205, 192, 192, 51, 182, 205, 182, 182, 51, 255, 255, 255, 255 }),
            new(61, 16, 1, new byte[] { 25, 33, 43, 50, 63, 69, 75, 88, 94, 100, 113, 125, 135, 144, 155, 160 }, Array.Empty<byte>(), new byte[] { 255, 205, 128, 128, 255, 205, 255, 77, 180, 205, 189, 192, 179, 182, 255, 255 }),
            new(62, 12, 7, new byte[] { 1, 4, 8, 11, 16, 22, 26, 55, 88, 119, 144, 175 }, new byte[] { 88, 117, 147, 176, 206, 235, 242 }, new byte[] { 41, 20, 12, 9, 8, 6, 5, 47, 23, 14, 10, 9, 7, 5, 61, 30, 18, 14, 11, 9, 7, 75, 36, 23, 17, 14, 11, 9, 101, 49, 30, 22, 18, 15, 12, 133, 64, 40, 30, 24, 20, 15, 152, 75, 47, 34, 28, 23, 18, 152, 152, 96, 71, 59, 48, 37, 152, 152, 152, 113, 93, 76, 59, 152, 152, 152, 152, 126, 103, 80, 152, 152, 152, 152, 152, 124, 97, 152, 152, 152, 152, 152, 151, 118 }),
            new(63, 6, 1, new byte[] { 8, 18, 25, 50, 100, 150 }, Array.Empty<byte>(), new byte[] { 85, 85, 101, 117, 149, 165 }),
            new(64, 6, 6, new byte[] { 20, 30, 50, 75, 100, 125 }, new byte[] { 10, 20, 32, 60, 100, 130 }, new byte[] { 46, 46, 121, 121, 107, 64, 46, 46, 121, 121, 107, 72, 46, 46, 121, 121, 107, 85, 54, 61, 121, 121, 107, 102, 75, 100, 121, 121, 85, 64, 107, 121, 121, 121, 66, 26 }),
            new(65, 6, 1, new byte[] { 20, 30, 50, 75, 100, 125 }, Array.Empty<byte>(), new byte[] { 64, 72, 85, 102, 64, 26 }),
            new(66, 6, 1, new byte[] { 24, 77, 91, 104, 141, 148 }, Array.Empty<byte>(), new byte[] { 78, 78, 75, 78, 78, 128 }),
            new(67, 4, 1, new byte[] { 51, 77, 104, 184 }, Array.Empty<byte>(), new byte[] { 0, 8, 8, 4 }),
            new(68, 5, 1, new byte[] { 44, 64, 91, 177, 184 }, Array.Empty<byte>(), new byte[] { 224, 255, 211, 255, 46 }),
            new(69, 5, 1, new byte[] { 4, 8, 17, 30, 38 }, Array.Empty<byte>(), new byte[] { 1, 2, 7, 12, 18 }),
            new(70, 6, 6, new byte[] { 20, 25, 35, 50, 65, 80 }, new byte[] { 20, 40, 60, 80, 100, 120 }, new byte[] { 7, 8, 10, 13, 19, 21, 9, 13, 16, 19, 26, 28, 16, 21, 31, 33, 36, 39, 19, 27, 36, 43, 49, 55, 24, 36, 55, 63, 74, 80, 30, 44, 63, 74, 80, 90 }),
            new(71, 4, 6, new byte[] { 20, 35, 50, 75 }, new byte[] { 20, 40, 60, 80, 100, 120 }, new byte[] { 39, 43, 45, 48, 51, 57, 58, 59, 60, 60, 60, 60, 60, 60, 60, 60, 60, 60, 60, 60, 60, 39, 39, 39 }),
            new(72, 4, 6, new byte[] { 20, 35, 50, 75 }, new byte[] { 20, 40, 60, 80, 100, 120 }, new byte[] { 0, 0, 0, 0, 0, 0, 0, 0, 0, 3, 12, 24, 0, 3, 19, 35, 51, 57, 12, 33, 36, 39, 39, 39 }),
            new(73, 4, 6, new byte[] { 20, 35, 50, 75 }, new byte[] { 20, 40, 60, 80, 100, 120 }, new byte[] { 33, 21, 12, 9, 3, 1, 9, 3, 3, 2, 1, 1, 3, 3, 2, 1, 1, 1, 1, 1, 1, 0, 0, 0 }),
            new(74, 6, 1, new byte[] { 25, 113, 125, 135, 144, 150 }, Array.Empty<byte>(), new byte[] { 194, 194, 120, 106, 92, 92 }),
            new(75, 4, 1, new byte[] { 113, 125, 144, 160 }, Array.Empty<byte>(), new byte[] { 194, 120, 92, 92 }),
            new(76, 4, 1, new byte[] { 25, 75, 100, 150 }, Array.Empty<byte>(), new byte[] { 194, 194, 120, 120 }),
            new(77, 4, 1, new byte[] { 24, 30, 50, 75 }, Array.Empty<byte>(), new byte[] { 16, 20, 32, 48 }),
            new(78, 4, 1, new byte[] { 21, 30, 50, 75 }, Array.Empty<byte>(), new byte[] { 16, 20, 32, 32 }),
            new(79, 6, 6, new byte[] { 13, 16, 23, 40, 88, 125 }, new byte[] { 25, 51, 105, 130, 171, 184 }, new byte[] { 255, 160, 104, 78, 64, 60, 160, 104, 76, 62, 48, 44, 160, 104, 76, 62, 48, 44, 160, 104, 76, 62, 48, 44, 160, 112, 84, 70, 60, 56, 160, 112, 96, 96, 96, 96 }),
            new(80, 4, 6, new byte[] { 23, 40, 88, 125 }, new byte[] { 25, 51, 105, 130, 171, 184 }, new byte[] { 168, 112, 80, 66, 48, 44, 168, 112, 80, 66, 48, 44, 168, 120, 88, 74, 60, 60, 168, 120, 112, 112, 112, 112 }),
            new(81, 4, 1, new byte[] { 31, 64, 97, 171 }, Array.Empty<byte>(), new byte[] { 255, 152, 80, 48 }),
            new(82, 4, 1, new byte[] { 9, 13, 15, 18 }, Array.Empty<byte>(), new byte[] { 255, 128, 35, 0 }),
            new(83, 4, 1, new byte[] { 23, 51, 105, 130 }, Array.Empty<byte>(), new byte[] { 8, 6, 6, 8 }),
            new(84, 6, 1, new byte[] { 23, 25, 37, 50, 65, 75 }, Array.Empty<byte>(), new byte[] { 0, 16, 40, 56, 72, 144 }),
            new(85, 10, 1, new byte[] { 1, 2, 4, 7, 10, 13, 15, 17, 21, 26 }, Array.Empty<byte>(), new byte[] { 0, 2, 6, 12, 18, 24, 25, 26, 26, 26 }),
            new(86, 4, 1, new byte[] { 36, 63, 90, 145 }, Array.Empty<byte>(), new byte[] { 22, 18, 13, 7 }),
            new(87, 4, 1, new byte[] { 24, 51, 104, 171 }, Array.Empty<byte>(), new byte[] { 96, 84, 68, 66 }),
            new(88, 4, 1, new byte[] { 23, 51, 105, 130 }, Array.Empty<byte>(), new byte[] { 104, 82, 82, 68 }),
            new(89, 4, 1, new byte[] { 23, 51, 105, 130 }, Array.Empty<byte>(), new byte[] { 104, 84, 84, 72 }),
            new(90, 4, 1, new byte[] { 25, 51, 105, 177 }, Array.Empty<byte>(), new byte[] { 250, 230, 180, 176 }),
            new(91, 4, 1, new byte[] { 23, 51, 105, 130 }, Array.Empty<byte>(), new byte[] { 120, 90, 90, 70 }),
            new(92, 4, 1, new byte[] { 23, 50, 117, 170 }, Array.Empty<byte>(), new byte[] { 50, 40, 30, 20 }),
            new(93, 8, 8, new byte[] { 15, 25, 30, 37, 50, 75, 125, 155 }, new byte[] { 30, 55, 80, 91, 104, 120, 133, 157 }, new byte[] { 16, 16, 16, 16, 16, 22, 22, 22, 16, 16, 16, 16, 26, 32, 32, 32, 32, 48, 57, 57, 64, 80, 80, 80, 80, 96, 112, 112, 136, 159, 159, 159, 160, 176, 176, 176, 212, 255, 255, 255, 208, 224, 224, 224, 224, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255 }),
            new(94, 6, 1, new byte[] { 15, 25, 38, 63, 88, 100 }, Array.Empty<byte>(), new byte[] { 255, 255, 255, 255, 255, 255 }),
            new(95, 4, 1, new byte[] { 45, 60, 75, 100 }, Array.Empty<byte>(), new byte[] { 36, 40, 32, 25 }),
            new(96, 4, 1, new byte[] { 45, 60, 75, 100 }, Array.Empty<byte>(), new byte[] { 35, 35, 31, 28 }),
            new(97, 4, 1, new byte[] { 50, 70, 90, 110 }, Array.Empty<byte>(), new byte[] { 34, 38, 41, 42 }),
            new(98, 5, 1, new byte[] { 24, 51, 77, 104, 171 }, Array.Empty<byte>(), new byte[] { 6, 7, 13, 17, 20 }),
            new(99, 4, 1, new byte[] { 3, 8, 13, 125 }, Array.Empty<byte>(), new byte[] { 37, 37, 53, 53 }),
        });
}
