using System.Security.Cryptography;
using System.Text;
using System.Text.Json.Nodes;

namespace MotronicApp;

/// <summary>
/// Display-only corrections for the exact public Q28G image and two verified
/// calibration windows. Does not change the Block, addresses, bytes, scales,
/// permissions, detection or checksum. See BMS46_Q28G_CATALOG_RU.md.
/// </summary>
internal static class Bms46Q28gCatalog
{
    internal const string Variant = "BMS46_Q28G_THERMAL_EVIDENCE";
    private sealed record Layout(int Base, int Size, string Sha);
    private static readonly Dictionary<string, Layout> Layouts = new()
    {
        ["bms46_f000"] = new(0, 262144, "d3c3abb5236240906a9d8851b31802e0751c233ebe0bba58d2c51f66e137679d"),
        ["bms46_f000_8000"] = new(0x8000, 32768, "cf291dd1b497fdc55fbe165327680d34d75debf86134242e7d98b354c504885f"),
        ["bms46_f000_8010"] = new(0x8010, 32768, "709a4c3e15ea865d6d597a507e894a8d337c5efa0e47ee065dbaf168dbdfbe4b")
    };
    private sealed record Label(int Addr, int Rows, string OldName, byte[] Data, string Title, string Note, int Axis = 0, byte[]? X = null);
    // Bounded published Q28G code evidence, not our bench execution or measured sensor calibration.
    private static readonly Label[] Labels = {
        new(0x8225, 1, "Thermostat target, eco", new byte[]{216},
            "Термостат: порог высокой температуры ОЖ и цель",
            "Q28G: порог состояния высокой температуры ОЖ и его цель, не экономичный режим. Штатный код выбирает этот источник по приоритетному состоянию. Температура в известном расчётном домене RAW×0,75−48, не измеренная температура."),
        new(0x8226, 1, "Thermostat target, load or speed, with A/C fitted", new byte[]{177},
            "Термостат: цель запроса, кондиционер обнаружен",
            "Q28G: при активном запросе цель для обнаруженного оборудования кондиционера. Это сохранённый признак комплектации, не положение кнопки A/C и не факт включения компрессора. RAW×0,75−48."),
        new(0x8227, 1, "Thermostat target, load or speed", new byte[]{197},
            "Термостат: цель запроса, кондиционер не обнаружен",
            "Q28G: при активном запросе цель без обнаруженного оборудования кондиционера. Две цели не являются независимыми порогами скорости и нагрузки. RAW×0,75−48."),
        new(0x8270, 6, "Throttle Angle Max", new byte[]{75,103,109,118,51,39},
            "Термостат: порог запроса по дросселю (RAW)",
            "Q28G: порог запроса охлаждения в зависимости от оборотов, не максимальный угол дросселя. Ось ×40 об/мин подтверждена; значения порога оставлены RAW, шкала градусов не установлена.",
            0x826A, new byte[]{18,50,90,117,122,128}),
        new(0x81E2, 4, "EFAN Correction Speed", new byte[]{205,255,255,0},
            "Вентилятор: множитель запроса по скорости",
            "Q28G: множитель объединённого запроса вентилятора по скорости автомобиля. Не конечный ШИМ, не цель термостата. Ось км/ч, шкала каталога сохранена.",
            0x81DE, new byte[]{0,20,160,170})
    };

    internal static byte[]? TryApply(Block block, byte[] original)
    {
        if (!block.FileOnly || !Layouts.TryGetValue(block.Id, out var layout) || original.Length != layout.Size)
            return null;
        if (!string.Equals(Convert.ToHexString(SHA256.HashData(original)), layout.Sha, StringComparison.OrdinalIgnoreCase))
            return null;
        var json = JsonNode.Parse(block.Json)!.AsObject();
        if ((int?)json["base"] != layout.Base) return null;
        var changes = new List<(JsonNode Map, Label Label)>();
        bool Bytes(int abs, byte[] expected)
        {
            int at=abs-layout.Base;
            return at >= 0 && at <= original.Length-expected.Length && original.AsSpan(at, expected.Length).SequenceEqual(expected);
        }
        foreach (var label in Labels)
        {
            int at=label.Addr-layout.Base;
            var matches=json["maps"]!.AsArray().Where(m => (int?)m?["addr"] == at && (int?)m?["id"] == 100000+label.Addr).ToArray();
            if (matches.Length != 1 || matches[0] is not JsonNode map ||
                (int?)map["rows"] != label.Rows || (int?)map["cols"] != 1 || (int?)map["bits"] != 8 ||
                (string?)map["std"] != label.OldName || !Bytes(label.Addr,label.Data)) return null;
            if (label.X is { } x)
            {
                if (!Bytes(label.Axis,x) || map["axes"] is not JsonArray axes || axes.Count!=1 ||
                    (int?)axes[0]?["at"] != label.Axis-layout.Base ||
                    (string?)axes[0]?["enc"] != "byte" || axes[0]?["raw"] is not JsonArray raw || raw.Count != x.Length)
                    return null;
            }
            changes.Add((map,label));
        }
        foreach (var (map,label) in changes)
        {
            map["title"]=label.Title;
            map["note"]=label.Note+" Источник: опубликованное исследование конкретного Q28G (9fefaad), физическая проверка не проводилась.";
        }
        json["catalogVariant"]=Variant;
        return Encoding.UTF8.GetBytes(json.ToJsonString());
    }
}
