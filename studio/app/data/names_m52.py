"""Russian names of the Bosch M5.2 tables (engine M44). Facts (addresses, sizes, scalings) come from the
RomRaider definition in github.com/MSkjel/M5.2 (no licence stated — only facts used); the Russian names and
notes here are our own. Used by build_blocks.py."""

F, Z, I, S, K, L, C, X = 'Топливо', 'Зажигание', 'Холостой ход', 'Датчики и нагрузка', 'Детонация', 'Лямбда-зонд', 'Сброс газа и дроссель', 'Служебные'
G = dict(F=F, Z=Z, I=I, S=S, K=K, L=L, C=C, X=X)
LEAD = [F, Z, I, C, S, L, K, X]

# standard name (RomRaider) | group, * = main | Russian name | note
T = """
Configuration Byte|X|Байт настроек|Отдельные биты включают и выключают функции ЭБУ. Меняйте, только если знаете, что делает бит.
Ignition Timing - Part Load - Variant 1|Z*|Угол зажигания: обычная езда, вариант 1|Главная карта угла, градусы до верхней мёртвой точки. Больше = раньше искра. Какой из вариантов работает, решает кодировка блока.
Ignition Timing - Part Load - Variant 2|Z|Угол зажигания: обычная езда, вариант 2|Запасной набор, работает по флагу в кодировке.
Ignition Timing - Part Load - Knock Limited - Variant 1|Z|Угол зажигания: предел по детонации, вариант 1|Потолок угла, на который ЭБУ опускается, когда слышит детонацию.
Ignition Timing - Part Load - Knock Limited - Variant 2|Z|Угол зажигания: предел по детонации, вариант 2|
Ignition Timing - Full Load|Z*|Угол зажигания: полный газ|Самая опасная карта: лишние градусы на полном газе вызывают детонацию.
Ignition Timing - Optimal|Z|Угол зажигания: оптимальный|Угол без ограничения по детонации, для хорошего бензина.
Ignition Timing - Base - ECT/IAT Compensation - Multiplicative|Z|Угол зажигания: поправка по температуре, доля|Какая часть поправки действует.
Ignition Timing - Base - ECT/IAT Compensation - Nominal|Z|Угол зажигания: поправка по температуре|По температуре мотора и воздуха.
Injector Dead Time|F*|Время открытия форсунок|Сколько форсунка открывается, не давая топлива, по напряжению сети.
Fuel Scalar - Idle|F|Топливо: холостой ход|1,00 = расчётная подача.
Fuel Scalar - Part Throttle - 1|F*|Топливо: обычная езда, набор 1|Главная топливная карта. 1,05 = на 5% богаче расчётного. Какой из наборов работает, решает кодировка блока.
Fuel Scalar - Part Throttle - 2|F|Топливо: обычная езда, набор 2|Запасной набор, работает по флагу в кодировке.
Closed Loop - Maximum Load|L|Лямбда: предел нагрузки для замкнутой петли|Выше этой нагрузки ЭБУ перестаёт держать лямбду по зонду.
Calculated Load|S*|Нагрузка по дросселю (альфа-N)|Нагрузка, которую ЭБУ считает по оборотам и дросселю.
Alpha-N IAT Compensation|S|Альфа-N: поправка по температуре воздуха|
Idle Detection|C|Дроссель: порог холостого хода|Ниже этого ЭБУ считает педаль отпущенной.
Full Load Detection|C|Дроссель: порог полного газа|
Calculated TPS|C|Расчёт положения дросселя|
Idle Speed - AT in D/R|I|Обороты холостого хода: АКПП в D или R|
Idle Speed - AT in D/R (A/C on)|I|Обороты холостого хода: АКПП в D или R, кондиционер|
Idle Speed - MT or AT in P/N|I*|Обороты холостого хода: механика или АКПП в P/N|Какие обороты ЭБУ держит при отпущенной педали.
Idle Speed - Catalyst Heating|I|Обороты холостого хода: прогрев катализатора|Повышенные обороты сразу после пуска, чтобы быстрее грелся катализатор.
Idle Speed - Unknown A|I|Обороты холостого хода: вариант A|Назначение этого варианта точно не разобрано.
Idle Speed - Unknown B|I|Обороты холостого хода: вариант B|Назначение этого варианта точно не разобрано.
Idle Speed - Unknown C|I|Обороты холостого хода: вариант C|Назначение этого варианта точно не разобрано.
Fuel Restore - RPM|C|Сброс газа: обороты возврата топлива|Выше отключает топливо на сбросе газа, ниже возвращает.
RPM limiter|F*|Отсечка оборотов|Выше этих оборотов ЭБУ отключает топливо.
RPM limiter (VSS Error)|F|Отсечка оборотов при ошибке датчика скорости|Действует, пока стоит ошибка датчика скорости.
MAF Scaling|S*|ДМРВ: расход по сигналу|Кривая расходомера: сколько воздуха на каждый отсчёт сигнала.
ECT Sensor Scaling|S|Датчик температуры мотора: сигнал в градусы|
IAT Sensor Scaling|S|Датчик температуры воздуха: сигнал в градусы|
Engine torque at optimal ignition angle|S|Момент при оптимальном угле|Справочная карта момента, которую ЭБУ использует в расчётах.
Minimum Knock Retard|K|Детонация: наименьшее запаздывание угла|
Maximum Knock Retard|K|Детонация: наибольшее запаздывание угла|
Knock Detection Factor|K|Детонация: порог обнаружения|
"""
R, _order = {}, {}
for n, line in enumerate(x for x in T.strip().split('\n')):
    std, grp, ru, note = line.split('|')
    R[std] = (G[grp.rstrip('*')], grp.endswith('*'), ru, note)
    _order[std] = n

# axis standard name -> short Russian label (the unit comes from the item, so it is appended there)
AXNAME = {'Engine Speed': 'Обороты', 'Load': 'Нагрузка', 'Voltage': 'Напряжение', 'Air Temperature': 'Температура воздуха',
          'Coolant Temperature': 'Температура мотора', 'Throttle Position': 'Положение дросселя',
          'Mass Air Flow': 'Расход воздуха', 'X Axis': 'По оси', 'Y Axis': 'По оси'}
# raw unit (from the source expression) -> (Russian unit for display, decimals)
UNIT = {'°': ('°', 1), '°BTDC': ('°', 1), '%': ('%', 0), 'об/мин': ('об/мин', 0), 'мс': ('мс', 2), 'ms': ('мс', 2),
        'В': ('В', 2), 'V': ('В', 2), 'Volts': ('В', 2), '°C': ('°C', 0), 'Н·м': ('Н·м', 0), 'kg/h': ('кг/ч', 1),
        'kg/hr': ('кг/ч', 1), 'км/ч': ('км/ч', 0), '×': ('×', 3), '': ('', 0)}


def unit(u):
    """(Russian unit, decimals) for a data scaling unit; unknown/odd units fall back to a factor-like display."""
    if u in UNIT:
        return UNIT[u]
    if u == 'raw':
        return (None, 0)
    if u.startswith('°'):
        return ('°', 1)
    return ('×', 3)


def axis(std, u):
    """(Russian label with unit) for an axis given its standard name and the item's unit."""
    base = AXNAME.get(std, 'По оси')
    ru_u = UNIT.get(u, (u, 0))[0] if u else ''
    return f'{base}, {ru_u}' if ru_u else base


def name(std):
    """(group, main, Russian title, note, order) for a standard table name; unknown names are shown as unparsed."""
    if std not in R:
        return X, False, None, 'Что делает эта таблица, пока не разобрано. Числа сырые, как в файле.', 9999
    g, main, ru, note = R[std]
    return g, main, ru, note, _order[std]
