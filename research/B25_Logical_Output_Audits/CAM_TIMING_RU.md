# CAM timing: model regression and Intel boundaries

- [Intel 270651-003 §1.3](https://www.syndex.org/kernels/196/27065103.pdf#page=6): one state time spans two oscillator periods.
- [§§7, 9.2, 9.5](https://www.syndex.org/kernels/196/27065103.pdf#page=46): Timer1 increments once per eight state times. The CAM reviews one entry per state; transfer from holding requires a vacancy. The guide warns that rapidly changing Timer2 can miss events. It does not specify the exact boundary precedence between promotion, compare, and a sampled external edge.
- The existing B25 compatibility model, intentionally not a bit-for-bit hardware calibration, uses 24 oscillator ticks for Timer1 versus 16 for the reference profile. At 12 MHz these are 2 µs and 1.333 µs respectively.
- The actual virtual failure archived in `bd9e_trace_result.json` used E83F and a late equality. Three states elapsed from insertion until the target. A full sweep is eight; the trace shows the model comparison had not armed. This is compatible with a timing concern, not proof of the behavior of a real 405.

The ROM-independent C++ test freezes the existing model's 144 slot/edge cases, checks a full holding register cannot trigger HSO0, and measures both Timer1 policies. It neither changes the guest nor moves the equality boundary. Reproduce in a disposable directory with C++17, -O2 and `-I /path/to/studio/windows/v1.3.6/monitor`, once normally and once with `-DMOTRONIC_B25_COMPAT`. No firmware, mask, command traffic, or connected device is used.
