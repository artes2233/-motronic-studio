"""Russian names of the Bosch M5.2 tables (engines M44 and M62). Standard names and scalings come from
GT-Drones/ECUuntoucher (MIT, docs/blocks/LICENSE-ECUuntoucher.txt), which builds on github.com/ba114/M5.2; the
Russian names and notes here are our own. See docs/blocks/SOURCE-M5.2.md. Used by build_blocks.py."""

F, Z, I, S, K, L, C, X = 'Топливо', 'Зажигание', 'Холостой ход', 'Датчики и нагрузка', 'Детонация', 'Лямбда-зонд', 'Сброс газа и дроссель', 'Служебные'
P, A, H, V, M, U, J = 'Пуск и прогрев', 'Разгон', 'Катализатор и выхлоп', 'Вентиляция бака', 'Момент', 'Пропуски зажигания', 'Момент впрыска'
G = dict(F=F, Z=Z, I=I, S=S, K=K, L=L, C=C, X=X, P=P, A=A, H=H, V=V, M=M, U=U, J=J)
LEAD = [F, Z, I, P, C, A, S, L, K, J, M, H, V, U, X]
SURE = 'Назначение определено по программе блока, но не до конца.'
FROM44 = 'Название перенесено с M5.2 мотора M44: таблица стоит на том же месте списка, и программа читает её в том же месте.'
FROM44T = 'Название перенесено с M5.2 мотора M44 по месту в списке, осям и числам; по программе не подтверждено.'
UNKNOWN = 'Что делает эта таблица, пока не разобрано. Числа сырые, как в файле.'

# standard name (RomRaider) | group, * = main | Russian name | note
T = """
Configuration Byte|X|Байт настроек|Отдельные биты включают и выключают функции ЭБУ. Меняйте, только если знаете, что делает бит.
Ignition Timing - Part Load - Variant 1|Z|Угол зажигания: обычная езда, вариант 1 (холодный мотор)|Градусы до верхней мёртвой точки. Больше = раньше искра. Между вариантами 1 и 2 ЭБУ переходит по температуре мотора.
Ignition Timing - Part Load - Variant 2|Z*|Угол зажигания: обычная езда, вариант 2 (прогретый мотор)|Главная карта угла: работает на прогретом моторе. Градусы до верхней мёртвой точки, больше = раньше искра.
Ignition Timing - Part Load - Knock Limited - Variant 1|Z|Угол зажигания: предел по детонации, вариант 1 (холодный мотор)|Потолок угла, на который ЭБУ опускается, когда слышит детонацию.
Ignition Timing - Part Load - Knock Limited - Variant 2|Z|Угол зажигания: предел по детонации, вариант 2 (прогретый мотор)|Потолок угла, на который ЭБУ опускается, когда слышит детонацию.
Ignition Timing - Full Load|Z*|Угол зажигания: полный газ|Самая опасная карта: лишние градусы на полном газе вызывают детонацию.
Ignition Timing - Optimal|Z|Угол зажигания: оптимальный|Угол без ограничения по детонации, для хорошего бензина.
Ignition Timing - Base - ECT/IAT Compensation - Multiplicative|Z|Угол зажигания: поправка по температуре, доля|Какая часть поправки действует.
Ignition Timing - Base - ECT/IAT Compensation - Nominal|Z|Угол зажигания: поправка по температуре|По температуре мотора и воздуха.
Injector Dead Time|F*|Время открытия форсунок|Сколько форсунка открывается, не давая топлива, по напряжению сети.
Fuel Scalar - Idle|F|Топливо: холостой ход|1,00 = расчётная подача.
Fuel Scalar - Part Throttle|F*|Топливо: обычная езда|Главная топливная карта. 1,05 = на 5% богаче расчётного.
Fuel Scalar - Part Throttle - 1|F*|Топливо: обычная езда, набор 1 (холодный мотор)|Топливная карта для холодного мотора. 1,05 = на 5% богаче расчётного. Между наборами 1 и 2 ЭБУ переходит по температуре мотора.
Fuel Scalar - Part Throttle - 2|F*|Топливо: обычная езда, набор 2 (прогретый мотор)|Главная топливная карта: работает на прогретом моторе. 1,05 = на 5% богаче расчётного.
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
Fuel Restore - RPM|C|Сброс газа: обороты возврата топлива|Выше отключает топливо на сбросе газа, ниже возвращает.
RPM limiter|F*|Отсечка оборотов|Выше этих оборотов ЭБУ отключает топливо.
RPM limiter (VSS Error)|F|Отсечка оборотов при ошибке датчика скорости|Действует, пока стоит ошибка датчика скорости.
MAF Scaling|S*|ДМРВ: расход по сигналу|Кривая расходомера: сколько воздуха на каждый отсчёт сигнала.
ECT Sensor Scaling|S|Датчик температуры мотора: сигнал в градусы|
IAT Sensor Scaling|S|Датчик температуры воздуха: сигнал в градусы|
Engine torque at optimal ignition angle|M|Момент при оптимальном угле|Справочная карта момента, которую ЭБУ использует в расчётах.
Minimum Knock Retard|K|Детонация: наименьшее запаздывание угла|
Maximum Knock Retard|K|Детонация: наибольшее запаздывание угла|
Knock Detection Factor|K|Детонация: порог обнаружения|По строке на цилиндр. Цилиндры стоят в порядке, в каком их хранит программа, возможно, в порядке работы.
Ignition Timing - Part Load|Z*|Угол зажигания: обычная езда|Главная карта угла, градусы до верхней мёртвой точки. Больше = раньше искра.
Ignition Timing - Part Load - Knock Limited|Z|Угол зажигания: предел по детонации|Потолок угла, на который ЭБУ опускается, когда слышит детонацию.
OBD2 Readiness Monitors|X|Готовность OBD2, по байту на проверку|Значение чисел не подтверждено.
Fuel Scalar - Full Load|F*|Топливо: полный газ|Поправка топлива на полном газе. 1,05 = на 5% богаче расчётного.
Fuel Scalar - Idle, Fallback|F|Топливо: холостой ход, запасная кривая|
Fuel Scalar - Part Throttle - Warm Blend|F|Топливо: доля набора 2 по температуре мотора|0% = работает набор 1 (холодный), 100% = набор 2 (прогретый).
Late Ignition Enrichment - Threshold, Part Load|F|Обогащение при позднем угле: порог, обычная езда|?
Late Ignition Enrichment - Threshold, Full Load|F|Обогащение при позднем угле: порог, полный газ|?
After-start Enrichment - IAT Factor|P|После пуска: множитель по температуре воздуха|
After-start Enrichment - Coolant|P|После пуска: обогащение по температуре мотора|
After-start Enrichment - Hot Start|P|После пуска: обогащение при горячем пуске|
Warm-up Enrichment - Idle|P|Прогрев: обогащение на холостом ходу|
Warm-up Enrichment - Idle, Set 2|P|Прогрев: обогащение на холостом ходу, набор 2|Набор 2, вероятно, работает при прогреве катализатора.
Warm-up Enrichment - Idle Speed Factor, Below Target|P|Прогрев: множитель, обороты ниже нужных|?
Warm-up Enrichment - Idle Speed Factor, Above Target|P|Прогрев: множитель, обороты выше нужных|?
Warm-up Enrichment - Speed and Load Factor|P|Прогрев: множитель по оборотам и нагрузке|
Warm-up Enrichment - Speed and Load Factor, Set 2|P|Прогрев: множитель по оборотам и нагрузке, набор 2|
Warm-up Enrichment - Speed and Load Factor, Late|P|Прогрев: множитель по оборотам и нагрузке, поздний набор|
Warm-up Enrichment - Coolant|P|Прогрев: обогащение по температуре мотора|
Warm-up Enrichment - Coolant, Set 2|P|Прогрев: обогащение по температуре мотора, набор 2|
Warm-up Enrichment - Coolant, Late|P|Прогрев: обогащение по температуре мотора, поздний набор|
Warm-up Enrichment - Third Factor, Late|P|Прогрев: третий множитель, поздний набор|Что стоит на второй оси, не разобрано.
Warm-up Enrichment - Switch Time|P|Прогрев: время перехода на поздний набор|
Start Injection - Base Quantity|P|Пуск: основная подача топлива|
Start Injection - IAT Addition|P|Пуск: добавка по температуре воздуха|
Start Injection - Factor Cold Start|P|Пуск: множитель холодного пуска|
Start Injection - Factor Hot Start|P|Пуск: множитель горячего пуска|
Start Injection - Factor Repeated Start|P|Пуск: множитель повторного пуска|?
Start Injection - Factor by Ignition Count|P|Пуск: множитель по числу искр|Чем дольше крутит стартер, тем меньше топлива.
Start Injection - Factor by Engine Speed|P|Пуск: множитель по оборотам|
Start Injection - First Pulse|P|Пуск: первый впрыск|?
Start Injection - First Pulse, Repeated Start|P|Пуск: первый впрыск при повторном пуске|?
Start Injection - Speed and IAT Correction|P|Пуск: поправка по оборотам и температуре воздуха|?
Start - End Speed|P|Пуск: обороты, с которых пуск закончен|
Start - Restart Speed|P|Пуск: обороты повторного пуска|
Start - Falling Back Speed|P|Пуск: обороты возврата в пуск|?
Idle Valve - Starting Air, Coolant|I|Клапан холостого хода: воздух при пуске, по температуре|
Idle Valve - Starting Air, Speed|I|Клапан холостого хода: воздух при пуске, по оборотам|
Idle Valve - Base Air|I|Клапан холостого хода: основной воздух|Больше = больше воздуха.
Idle Valve - Base Air During Fuel Cut|I|Клапан холостого хода: воздух при отключённом топливе|
Idle Valve - Road Speed Correction, AT in D/R|I|Клапан холостого хода: поправка по скорости, АКПП в D или R|Вычитается из основного воздуха.
Idle Valve - A/C Addition|I|Клапан холостого хода: добавка на кондиционер|?
Idle Valve - Catalyst Heating Addition|I|Клапан холостого хода: добавка на прогрев катализатора|
Idle Valve - Retard Compensation|I|Клапан холостого хода: добавка при позднем угле|
Idle Valve - Air Filter|I|Клапан холостого хода: сглаживание|
Idle Valve - Air Filter After Start|I|Клапан холостого хода: сглаживание после пуска|
Idle Valve - Drive Engaged Addition|I|Клапан холостого хода: добавка при включении D или R|
Idle Valve - Drive Engaged Timer|I|Клапан холостого хода: время добавки при включении D или R|?
Idle Valve - Throttle Closing Air|I|Клапан холостого хода: воздух при закрытии дросселя|
Idle Valve - Starting Position|I|Клапан холостого хода: начальное положение|
Idle Valve - Learning Load Limit|I|Клапан холостого хода: предел нагрузки для обучения|?
Idle Valve - Battery Voltage Correction|I|Клапан холостого хода: поправка по напряжению сети|
Idle Valve - Air by Torque Demand|I|Клапан холостого хода: воздух по нужному моменту|?
Idle Speed - Target Ramp|I|Обороты холостого хода: скорость перехода к нужным|
Idle Speed - MT or AT in P/N (A/C on)|I|Обороты холостого хода: механика или АКПП в P/N, кондиционер|
Idle Speed - While Starting|I|Обороты холостого хода: во время пуска|
Idle Speed - Start Air Threshold|I|Обороты холостого хода: порог для пускового воздуха|
Fuel Restore - RPM - Drop Rate Addition|C|Сброс газа: добавка к оборотам возврата, если обороты падают быстро|Топливо вернётся раньше.
Overrun Fuel Cut - Maximum Load|C|Сброс газа: наибольшая нагрузка для отключения топлива|
Overrun Fuel Cut - Catalyst Temperature Limit|C|Сброс газа: предел по температуре катализатора|
Overrun Fuel Cut - Delay|C|Сброс газа: задержка отключения топлива|
Overrun Fuel Cut - Delay, Set 2|C|Сброс газа: задержка отключения топлива, набор 2|Когда работает набор 2, не разобрано.
Overrun Fuel Cut - Ignition Step 1|C|Сброс газа: ступень угла 1|?
Overrun Fuel Cut - Ignition Step 2|C|Сброс газа: ступень угла 2|?
Overrun Fuel Cut - Ignition Step 1, Set 2|C|Сброс газа: ступень угла 1, набор 2|?
Overrun Fuel Cut - Ignition Step 2, Set 2|C|Сброс газа: ступень угла 2, набор 2|?
Ignition Timing - IAT Correction|Z|Угол зажигания: поправка по температуре воздуха|
Ignition Timing - Speed Correction|Z|Угол зажигания: поправка по оборотам|Прибавляется к любому углу.
Ignition Timing - Cranking - Speed|Z|Угол зажигания при пуске: по оборотам|
Ignition Timing - Cranking - Coolant|Z|Угол зажигания при пуске: по температуре мотора|
Ignition Timing - Cranking - IAT|Z|Угол зажигания при пуске: по температуре воздуха|
Ignition Timing - Idle - MT or AT in P/N|Z|Угол зажигания: холостой ход, механика или АКПП в P/N|Работает и на сбросе газа.
Ignition Timing - Idle - AT in D/R|Z|Угол зажигания: холостой ход, АКПП в D или R|Работает и на сбросе газа.
Ignition Timing - Idle - Coolant Correction, MT or AT in P/N|Z|Угол зажигания: холостой ход, поправка по температуре мотора|Для механики или АКПП в P/N.
Ignition Timing - Idle - Coolant Correction, AT in D/R|Z|Угол зажигания: холостой ход, поправка по температуре мотора, АКПП в D или R|
Ignition Timing - Idle - Fallback|Z|Угол зажигания: холостой ход, запасная кривая|
Ignition Timing - Idle - Special|Z|Угол зажигания: холостой ход, особый случай|
Ignition Timing - Part Load - Coolant Correction|Z|Угол зажигания: обычная езда, поправка по температуре мотора|
Ignition Timing - Part Load - Warm Blend|Z|Угол зажигания: доля варианта 2 по температуре мотора|0% = работает вариант 1 (холодный), 100% = вариант 2 (прогретый).
Catalyst Heating - Ignition, Idle, MT or AT in P/N|H|Прогрев катализатора: угол на холостом ходу|Для механики или АКПП в P/N.
Catalyst Heating - Ignition, Idle, AT in D/R|H|Прогрев катализатора: угол на холостом ходу, АКПП в D или R|
Catalyst Heating - Ignition, Part Load|H|Прогрев катализатора: угол, обычная езда|
Catalyst Heating - Ignition, Part Load, Set 2|H|Прогрев катализатора: угол, обычная езда, набор 2|
Catalyst Heating - Ignition, Speed and Load Factor|H|Прогрев катализатора: множитель угла по оборотам и нагрузке|
Catalyst Heating - Ignition, Speed and Load Factor, Set 2|H|Прогрев катализатора: множитель угла по оборотам и нагрузке, набор 2|
Catalyst Heating - Ignition Hold Time|H|Прогрев катализатора: сколько держать поздний угол|
Knock Control - Minimum Load|K|Детонация: нагрузка, с которой ЭБУ слушает мотор|
Knock Retard - Recovery Delay|K|Детонация: пауза перед возвратом угла|
Knock Sensor - Signal Too High Limit|K|Датчик детонации: слишком сильный сигнал|?
Knock Sensor - Signal Too Low Limit|K|Датчик детонации: слишком слабый сигнал|?
Knock Adaptation - Lower Load Boundary|K|Детонация, обучение: нижняя граница нагрузки|
Knock Adaptation - Upper Load Boundary|K|Детонация, обучение: верхняя граница нагрузки|
Injection Timing - Coolant Correction|J|Момент впрыска: поправка по температуре мотора|?
Injection Timing - Idle|J|Момент впрыска: холостой ход|?
Injection Timing - Full Load|J|Момент впрыска: полный газ|?
Injection Timing - Part Load|J|Момент впрыска: обычная езда|?
Injection Timing - Part Load, Second Map|J|Момент впрыска: обычная езда, вторая карта|?
Injection Timing - Part Load, Blend|J|Момент впрыска: доля второй карты|?
O2 Sensor Heater - Front|L|Подогрев лямбда-зонда: до катализатора|?
O2 Sensor Heater - Rear|L|Подогрев лямбда-зонда: после катализатора|?
Closed Loop - Speed and Load Map 1|L|Лямбда: карта регулирования 1|?
Closed Loop - Speed and Load Map 2|L|Лямбда: карта регулирования 2|?
Closed Loop - Load Window, Upper|L|Лямбда: верхняя граница нагрузки|?
Closed Loop - Load Window, Lower|L|Лямбда: нижняя граница нагрузки|?
Rear O2 Trim - Target|L|Задний лямбда-зонд: нужный сигнал|?
Rear O2 Trim - Step|L|Задний лямбда-зонд: шаг поправки|?
Rear O2 Trim - Maximum Load|L|Задний лямбда-зонд: наибольшая нагрузка|?
Rear O2 Trim - Minimum Load|L|Задний лямбда-зонд: наименьшая нагрузка|?
Catalyst Temperature - Base|H|Температура катализатора, расчёт: основа по воздуху|
Catalyst Temperature - Gas Share|H|Температура катализатора, расчёт: доля тепла газов|?
Catalyst Temperature - Mixture Correction|H|Температура катализатора, расчёт: поправка по смеси|
Catalyst Temperature - Road Speed Cooling|H|Температура катализатора, расчёт: охлаждение на ходу|
Catalyst Temperature - Ignition Correction|H|Температура катализатора, расчёт: поправка по углу|
Catalyst Temperature - Reaction Heat, Mixture|H|Температура катализатора, расчёт: тепло реакции по смеси|?
Catalyst Temperature - Reaction Heat, Ignition|H|Температура катализатора, расчёт: тепло реакции по углу|?
Catalyst Temperature - Correction Factor|H|Температура катализатора, расчёт: общий множитель|
Catalyst Temperature - Time Constant 1|H|Температура катализатора, расчёт: сглаживание 1|
Catalyst Temperature - Time Constant 2|H|Температура катализатора, расчёт: сглаживание 2|
Manifold Pressure Ratio|V|Разрежение во впуске, расчёт|?
Purge Valve - Flow by Pressure Ratio|V|Клапан вентиляции бака: расход по разрежению|?
Purge Valve - Speed and Load Map|V|Клапан вентиляции бака: карта по оборотам и нагрузке|?
Air Flow Correction by Speed and Throttle|S|ДМРВ: поправка по оборотам и дросселю|
Air Flow Correction by Air Flow and IAT|S|ДМРВ: поправка по расходу и температуре воздуха|
Load Limit - Base|S|Предел нагрузки|Выше этого ЭБУ нагрузку не считает.
Load Limit - Coolant Factor|S|Предел нагрузки: множитель по температуре мотора|
Load Filter|S|Нагрузка: сглаживание|?
Alpha-N - Full Throttle Threshold|S|Альфа-N: порог полного газа|
Alpha-N - Filter, Rising Load|S|Альфа-N: сглаживание при росте нагрузки|
Alpha-N - Filter, Falling Load|S|Альфа-N: сглаживание при падении нагрузки|
Alpha-N Learning - Maximum Throttle|S|Альфа-N, обучение: наибольший дроссель|
Alpha-N Learning - Minimum Throttle|S|Альфа-N, обучение: наименьший дроссель|
Calculated TPS - Speed Factor|C|Расчёт положения дросселя: множитель по оборотам|
Transient Fuel - Acceleration|A|Разгон: добавка топлива|
Transient Fuel - Deceleration|A|Сброс газа: убавление топлива|
Transient Fuel - Acceleration 2, Speed Factor|A|Разгон: вторая добавка, множитель по оборотам|?
Transient Fuel - Acceleration 2, Coolant Factor|A|Разгон: вторая добавка, множитель по температуре|?
Transient Fuel - Deceleration 2, Speed Factor|A|Сброс газа: второе убавление, множитель по оборотам|?
Transient Fuel - Deceleration 2, Coolant Factor|A|Сброс газа: второе убавление, множитель по температуре|?
Transient Fuel - Initial Boost|A|Разгон: первый толчок топлива|?
Intake Flap (DISA) - Switch Speed|S|Заслонка впуска DISA: обороты переключения|?
Ignition Efficiency|M|Момент: доля от позднего угла|Какая часть момента остаётся, когда угол позже оптимального.
Ignition Retard for Wanted Efficiency|M|Момент: насколько убавить угол для нужной доли|
Torque Loss - Coolant Addition|M|Потери момента: добавка на холодный мотор|?
Torque Loss - Friction and Pumping|M|Потери момента: трение и насосные|?
Torque Loss - A/C Compressor|M|Потери момента: компрессор кондиционера|?
Torque Reduction - Ignition Limit 1|M|Убавление момента: предел угла 1|?
Torque Reduction - Ignition Limit 2|M|Убавление момента: предел угла 2|?
Misfire - Threshold Limit|U|Пропуски зажигания: наибольший порог|?
Misfire - Minimum Load|U|Пропуски зажигания: наименьшая нагрузка для проверки|?
Misfire - Roughness Threshold 1|U|Пропуски зажигания: порог неровности 1|?
Misfire - Roughness Threshold 2|U|Пропуски зажигания: порог неровности 2|?
Misfire - Coolant Addition|U|Пропуски зажигания: добавка на холодный мотор|?
"""
R, _order = {}, {}
for n, line in enumerate(x for x in T.strip().split('\n')):
    std, grp, ru, note = line.split('|')
    assert std not in R, std
    R[std] = (G[grp.rstrip('*')], grp.endswith('*'), ru, SURE if note == '?' else note)
    _order[std] = n

# axis standard name -> (Russian label, scale, offset, decimals); the program's own cells
AX = {'Engine speed': ('Обороты, об/мин', 40, 0, 0), 'Load': ('Нагрузка, мс', .05, 0, 2), 'Coolant temperature': ('Температура мотора, °C', .75, -48, 0),
      'Intake air temperature': ('Температура воздуха, °C', .75, -48, 0), 'Battery voltage': ('Напряжение сети, В', .094309, 0, 1),
      'Throttle position': ('Положение дросселя, %', .390625, 0, 1), 'Air flow': ('Расход воздуха, кг/ч', 4, 0, 0),
      'Idle speed error': ('Отличие от нужных оборотов, об/мин', 10, 0, 0), 'Idle speed target': ('Нужные обороты, об/мин', 10, 0, 0),
      'Engine speed drop rate': ('Падение оборотов, числа ЭБУ', 1, 0, 0), 'Mixture factor': ('Поправка смеси, 128 = нет', 1, 0, 0),
      'Manifold pressure ratio': ('Разрежение, доля', .00390625, 0, 2), 'Ignition efficiency': ('Доля момента, %', .390625, 0, 1),
      'Sensor voltage': ('Напряжение датчика, В', .019608, 0, 2), 'Vehicle speed': ('Скорость машины, км/ч', 1.25, 0, 0),
      'Calculated load': ('Расчётная нагрузка, мс', .05, 0, 2), 'Ignition retard from optimal': ('Позже оптимального, °', .75, 0, 1),
      'Ignition retard': ('Запаздывание угла, числа ЭБУ', 1, 0, 0), 'Ignitions since cranking began': ('Искр с начала пуска', 1, 0, 0),
      'Torque demand': ('Нужный момент, числа ЭБУ', 1, 0, 0), 'Fine engine speed': ('Обороты, об/мин', 10, 0, 0), 'Fine air flow': ('Расход воздуха, кг/ч', .5, 0, 0)}
WORD = {'Engine speed': 'обороты', 'Load': 'нагрузка', 'Coolant temperature': 'температура мотора', 'Intake air temperature': 'температура воздуха', 'Battery voltage': 'напряжение сети', 'Air flow': 'расход воздуха', 'Throttle position': 'дроссель'}
# unit of the standard description -> (Russian unit, decimals)
UNIT = {'rpm': ('об/мин', 0), '%': ('%', 1), 'factor': ('×', 3), 'ms': ('мс', 3), '°C': ('°C', 0), '°BTDC': ('°', 1), '° added': ('°', 1), '° crank': ('°', 1),
        '° retard': ('° позже', 1), 'kg/h': ('кг/ч', 1), 'Nm': ('Н·м', 0)}


def axis(name, cell):
    """(Russian label, scale, offset, decimals) of an axis; a cell nobody has named keeps its number."""
    return AX.get(name, ('Ячейка ЭБУ %02X, числа ЭБУ' % cell, 1, 0, 0))


def name(std):
    """(group, main, Russian title, note, order) for a standard table name; no title for a table nobody has named."""
    if std not in R:
        return X, False, None, UNKNOWN, 9999
    g, main, ru, note = R[std]
    return g, main, ru, note, _order[std]
