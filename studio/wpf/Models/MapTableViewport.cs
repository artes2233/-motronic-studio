using System;

namespace MotronicStudio.Wpf.Models;

// All quantities are display coordinates only. Grid coordinates are unscaled;
// the scroll viewer's offsets and viewport are in scaled device-independent units.
internal static class MapTableViewport
{
    internal static double UnscaledPan(double offset, double scale) =>
        double.IsFinite(offset) && offset > 0 && double.IsFinite(scale) && scale > 0
            ? offset / scale : 0;

    // At extreme scale/narrow layouts, let that axis scroll normally rather
    // than cover the whole viewport with a pinned header.
    internal static double EffectivePinned(double header, double scale, double viewport) =>
        double.IsFinite(header) && header > 0 && double.IsFinite(scale) && scale > 0 &&
        double.IsFinite(viewport) && header * scale <= viewport - 48 ? header : 0;

    internal static double RevealOffset(double start, double size, double pinned, double scale,
        double offset, double viewport, double scrollable)
    {
        if (!double.IsFinite(start) || !double.IsFinite(size) || !double.IsFinite(pinned) ||
            !double.IsFinite(scale) || !double.IsFinite(offset) || !double.IsFinite(viewport) ||
            !double.IsFinite(scrollable) || start < 0 || size <= 0 || pinned < 0 || scale <= 0 ||
            viewport <= 0 || scrollable <= 0) return 0;
        double left = start * scale, right = (start + size) * scale, header = pinned * scale;
        if (!double.IsFinite(left) || !double.IsFinite(right) || !double.IsFinite(header)) return offset;
        double destination = offset;
        if (right - left > viewport - header || left < offset + header)
            destination = left - header;
        else if (right > offset + viewport)
            destination = right - viewport;
        return Math.Clamp(destination, 0, scrollable);
    }
}
