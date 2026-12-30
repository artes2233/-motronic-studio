"""Russian names of the tables of BMS43 and BMS46 (M43), by the name in the published description. Used by build_blocks.py; the name of the description stays in brackets."""
import names17 as N
G = dict(F=N.F, Z=N.Z, I=N.I, P=N.P, S=N.S, A=N.A, C=N.C, L=N.L, B='Вентиляция бака и продув выпуска', K=N.K, X=N.X, O='Предел оборотов и скорости', M='Момент', V='Пропуски зажигания', H='Охлаждение', D='Заслонка впуска DISA', E='Модель температуры выпуска')
T = """
Rev limiter|O*|Отсечка по оборотам|Выше этих оборотов ЭБУ отключает топливо.
Rev limiter hysteresis|O|Отсечка: насколько ниже вернуть топливо
Rev limiter with stored fault|O|Отсечка при записанной ошибке|Какая именно ошибка, автор описания не установил.
Rev limiter without road speed signal|O|Отсечка без сигнала скорости
Over-rev recording threshold|O|Запись превышения оборотов|Это не отсечка: блок только считает случаи и запоминает наибольшие обороты.
Speed limiter|O|Ограничитель скорости
Speed limiter upper margin|O|Ограничитель скорости: запас вверх|Выше ограничителя на столько он действует при любой нагрузке.
Speed limiter lower margin|O|Ограничитель скорости: насколько ниже отпустить
Fuel Vmax Limiter Load Threshold|O|Ограничитель скорости: порог нагрузки
Fuel Vmax Limiter Injection Factor|O|Ограничитель скорости: множитель топлива
Injection Normal|F*|Топливо: обычная езда|Главная топливная карта, поправка к расчётной подаче в процентах. 0 = расчётная.
Injection WOT|F*|Топливо: полный газ|Педаль нажата до упора. Поправка к расчётной подаче в процентах.
Injection Idle|F*|Топливо: холостой ход|Поправка к расчётной подаче в процентах.
Injection Idle No ICV|F|Топливо: холостой ход без клапана ХХ
Injector Latency|F*|Время открытия форсунок|Сколько форсунка открывается, не давая топлива, по напряжению сети. Единица неизвестна.
Fuel scaling (injector constant)|F*|Константа форсунок|1,000 = штатные форсунки. Умножает каждый впрыск. Форсунки вдвое больше: 0,500.
Injection Correction IAT|F|Топливо: поправка на температуру воздуха
Injector Crank Period|F|Пуск: период впрыска
Desired Injection|F|Топливо: желаемая подача
Injection Timing Base|F|Момент впрыска: езда
Injection Timing Idle|F|Момент впрыска: холостой ход
Injection Timing Idle Coolant|F|Момент впрыска на ХХ: по температуре двигателя
Injection Timing Coolant|F|Момент впрыска: поправка на температуру двигателя
Injection Timing Crank|F|Момент впрыска: пуск
Injection Timing Crank Coolant|F|Момент впрыска при пуске: поправка на температуру
Injection Enrich Ignition Threshold|F|Поздний угол, с которого ЭБУ добавляет топливо: обычная езда|Чтобы не перегреть выпуск.
Injection Enrich Ignition Threshold WOT|F|Поздний угол, с которого ЭБУ добавляет топливо: полный газ|Чтобы не перегреть выпуск.
Injection Enrich Ignition Gain|F|Добавка топлива за поздний угол
Manifold Drying Delay|P|Пуск: сколько сохнут стенки впуска
Injection DryWall Priming|P|Пуск: первый впрыск, стенки сухие
Injection WetWall Priming|P|Пуск: первый впрыск, стенки мокрые
Injection Crank Priming|P|Пуск: самый первый впрыск
Start Crank Fuel Coolant|P*|Пуск: доза топлива|Подача, пока крутит стартер, по температуре двигателя.
Start Crank Fuel RPM Factor|P|Пуск: доля дозы по оборотам
Start Crank Fuel Time Factor|P|Пуск: доля дозы по времени
Start Crank Fuel Restart Factor|P|Повторный пуск: доля дозы
Start Crank Detect RPM|P|Пуск: обороты, с которых считается пуск
Crank End RPM Threshold|P|Обороты, с которых двигатель считается запущенным
Start AfterStart Enrich Coolant|P*|После пуска: добавка топлива|Дальше добавка сама сходит на нет.
Start AfterStart Enrich Restart Factor|P|После повторного пуска: доля добавки
Start AfterStart Enrich RPM Load|P|После пуска: доля добавки по оборотам и нагрузке
Start AfterStart Decay Rate|P|После пуска: скорость спада добавки
Warmup Enrich Coolant|P*|Прогрев: добавка топлива|Главная карта прогрева. Работает в паре с таблицей доли.
Warmup Enrich RPM Load|P|Прогрев: доля по оборотам и нагрузке
Warmup Enrich Coolant Phase1|P|Прогрев сразу после пуска: добавка топлива
Warmup Enrich RPM Load Phase1|P|Прогрев сразу после пуска: доля по оборотам и нагрузке
Warmup Enrich Idle Coolant|P|Прогрев: добавка топлива на холостом ходу
Warmup Enrich Idle Load|P|Прогрев на ХХ: доля по нагрузке
Warmup Phase1 Duration|P|Прогрев сразу после пуска: сколько длится
Warmup Ignition Offset Idle|P|Прогрев катализатора: насколько позже искра, холостой ход
Warmup Ignition Offset Idle Base|P|Прогрев: угол на холостом ходу, основа
Warmup Ignition Offset Idle Duration|P|Прогрев катализатора: сколько длится, холостой ход
Warmup Ignition Offset PartLoad|P|Прогрев катализатора: насколько позже искра, езда
Warmup Ignition Offset PartLoad Base|P|Прогрев: угол на ходу, основа
Warmup Ignition Offset PartLoad Duration|P|Прогрев катализатора: сколько длится, езда
Warmup Ignition Offset PartLoad Weight|P|Прогрев катализатора: доля по оборотам и нагрузке
Ignition Normal|Z*|Угол зажигания: обычная езда|Главная карта зажигания, градусы до верхней мёртвой точки. Больше = раньше искра.
Ignition Normal (cool intake air)|Z*|Угол зажигания: обычная езда, холодный воздух|Главная карта зажигания. Блок смешивает её с картой для горячего воздуха, поэтому меняйте обе.
Ignition Normal (hot intake air)|Z*|Угол зажигания: обычная езда, горячий воздух|Блок смешивает её с картой для холодного воздуха, поэтому меняйте обе.
Ignition WOT|Z*|Угол зажигания: полный газ|Самая опасная карта: лишние градусы на полном газе вызывают детонацию и ломают поршни.
Ignition WOT (cool intake air)|Z*|Угол зажигания: полный газ, холодный воздух|Самая опасная карта: лишние градусы на полном газе вызывают детонацию и ломают поршни. Меняйте вместе с картой для горячего воздуха.
Ignition WOT (hot intake air)|Z*|Угол зажигания: полный газ, горячий воздух|Меняйте вместе с картой для холодного воздуха.
Ignition Idle|Z*|Угол зажигания: холостой ход|Поверх него ЭБУ сам подправляет угол, чтобы держать обороты.
Ignition Hot Air Map Share|Z|Угол зажигания: доля карт для горячего воздуха|0 % = только карты для холодного воздуха, 100 % = только для горячего.
Ignition Knock Prevention|Z|Угол зажигания: обычная езда, после ошибки по детонации
Ignition Knock Prevention WOT|Z|Угол зажигания: полный газ, после ошибки по детонации
Ignition Correction IAT|Z|Угол зажигания: поправка на температуру воздуха
Ignition IAT|Z|Угол зажигания: поправка на температуру воздуха
Ignition Coolant Temp|Z|Угол зажигания: поправка на температуру двигателя
Ignition Normal IAT|Z|Угол зажигания: доля поправки по воздуху, обычная езда
Ignition WOT IAT|Z|Угол зажигания: доля поправки по воздуху, полный газ
Ignition Normal Coolant|Z|Угол зажигания: доля поправки по двигателю, обычная езда
Ignition WOT Coolant|Z|Угол зажигания: доля поправки по двигателю, полный газ
Ignition Crank RPM|Z|Угол зажигания: пуск стартером
Ignition Crank Temp|Z|Угол зажигания: пуск, поправка на температуру
Ignition Edge|Z|Угол зажигания: общая поправка по оборотам
Dwell Angle|Z|Время накопления катушек|Единица неизвестна.
Ignition Idle No ICV|I|Угол на ХХ без клапана ХХ
Ignition Idle Trim Rising|I|Угол на ХХ: поправка, обороты растут
Ignition Idle Trim Falling|I|Угол на ХХ: поправка, обороты падают
Ignition Efficiency|M|Момент: отдача при позднем угле
Torque|M*|Момент двигателя|Сколько момента блок ждёт от двигателя.
Torque Ignition Optimum|M|Момент: наилучший угол
Torque Ignition Min Limit|M|Момент: самый поздний угол
Torque Ignition Min FuelCut|M|Момент: самый поздний угол вместе с отключением топлива
Torque Ignition Retard Efficiency|M|Момент: угол под нужную отдачу
Torque FuelCut Min Steps|M|Момент: наименьшее число ступеней отключения топлива
Torque Loss Friction|M|Момент: потери на трение
Torque Loss Coolant|M|Момент: добавка потерь на холодном двигателе
Torque Loss AC Compressor|M|Момент: потери на компрессор кондиционера
Torque Loss AC CAN RPM Factor|M|Момент: потери на кондиционер, множитель по оборотам
Torque Coolant Factor Unused|M|Момент: множитель по температуре, не используется
RPM AntiJerk RPM|M|Гашение рывков: по оборотам
RPM AntiJerk Speed|M|Гашение рывков: по скорости машины
MAF Sensor Curve|S*|Характеристика ДМРВ|Какой расход воздуха соответствует сигналу датчика. Единица расхода неизвестна.
MAF Filter Idle|S|Сглаживание ДМРВ: холостой ход
MAF Filter Normal|S|Сглаживание ДМРВ: езда
MAF Load Max RPM|S|Предел нагрузки
MAF Correction IAT Airmass|S|ДМРВ: поправка на температуру и расход воздуха
MAF Correction IAT|S|ДМРВ: поправка на температуру воздуха
MAF Correction|S|ДМРВ: поправка по расходу и дросселю
MAF AlphaN Load|S|Нагрузка по дросселю и оборотам
MAF AlphaN Load IAT Correction|S|Нагрузка по дросселю: поправка на температуру воздуха
MAF Crank Load|S|Пуск: нагрузка вместо измеренной
MAF Limp Mode|S|Нагрузка по дросселю, если ДМРВ отключён
Load from Throttle (air meter fault)|S|Нагрузка по дросселю, если ДМРВ отключён
PeakAirflow WOT|S|Наибольший расход воздуха на полном газу
Throttle Angle Idle|S|Дроссель: ниже этого холостой ход
Throttle Angle WOT|S|Дроссель: выше этого полный газ
Throttle Angle Max|S|Дроссель: наибольший угол
TPS Temp Gain|S|Нагрев двигателя по расходу воздуха
Baro Correction Throttle Min|S|Поправка на высоту: наименьший дроссель
Baro Correction Throttle Max|S|Поправка на высоту: наибольший дроссель
Throttle Correction IAT|S|Дроссель: поправка на температуру воздуха
Throttle Correction AFR|S|Дроссель: поправка на смесь
Throttle Response Time|S|Дроссель: время отклика
Coolant Temp|S|Датчик температуры двигателя: сигнал в градусы
Radiator Temp|S|Датчик температуры радиатора: сигнал в градусы
Engine IAT|S|Датчик температуры воздуха: сигнал в градусы
Coolant Temperature Sensor Curve|S|Датчик температуры двигателя: сигнал в градусы
Intake Air Temperature Sensor Curve|S|Датчик температуры воздуха: сигнал в градусы
ICV Base Duty|I*|Обороты ХХ|В описании таблица названа по-другому, без единиц. Числа × 10 дают обычные обороты холостого хода (холодный 1200, горячий 720–900), и у Motronic 1.7 стоит такая же таблица. На блоке не проверено.
ICV InGear Duty|I*|Обороты ХХ: АКПП в D|В описании таблица названа по-другому, без единиц. Числа × 10 дают обычные обороты холостого хода (холодный 1200, горячий 720–900), и у Motronic 1.7 стоит такая же таблица. На блоке не проверено.
ICV InGear AC Duty|I|Обороты ХХ: АКПП в D и кондиционер|В описании таблица названа по-другому, без единиц. Числа × 10 дают обычные обороты холостого хода (холодный 1200, горячий 720–900), и у Motronic 1.7 стоит такая же таблица. На блоке не проверено.
ICV Neutral Min Duty|I|Клапан ХХ: наименьшее открытие без передачи
ICV Warm|I*|Клапан ХХ: открытие|По оборотам и температуре двигателя.
ICV Cutoff Duty|I|Клапан ХХ: открытие на сбросе газа
ICV Correction AC|I|Клапан ХХ: добавка для кондиционера
ICV Correction No AC|I|Клапан ХХ: поправка без кондиционера, по температуре воздуха
ICV AC Correction Throttle|I|Клапан ХХ: добавка для кондиционера по дросселю
ICV Correction AFR|I|Клапан ХХ: поправка на нужный воздух
ICV Correction Voltage|I|Клапан ХХ: поправка на напряжение сети
ICV Correction Speed|I|Клапан ХХ: добавка по скорости машины
ICV CatHeat Min Duty|I|Клапан ХХ: наименьшее открытие при прогреве катализатора
ICV CatHeat Retard Duty|I|Клапан ХХ: добавка за поздний угол при прогреве
Unconfirmed: ICV CatHeat Retard Duty|I|Клапан ХХ: добавка за поздний угол при прогреве, предположительно|Другого размера и на другом месте, чем в программе F000.
ICV RPM Slew Rate|I|Скорость снижения оборотов к ХХ
ICV Crank Max RPM|I|Клапан ХХ при пуске: до каких оборотов
ICV Crank Coolant|I|Клапан ХХ при пуске: по температуре
ICV Crank RPM|I|Клапан ХХ при пуске: по оборотам
ICV Gear Duty Base|I|Клапан ХХ: добавка для АКПП в D
ICV Gear Slew Neutral|I|Клапан ХХ: скорость добавки, выключение D
ICV Gear Slew InGear|I|Клапан ХХ: скорость добавки, включение D
ICV EFAN Duty|I|Клапан ХХ: добавка для вентилятора радиатора
ICV Base PGain|I|Регулятор ХХ: быстрая добавка
ICV Base IGain StepUp|I|Регулятор ХХ: плавный шаг вверх
ICV Base IGain StepDown|I|Регулятор ХХ: плавный шаг вниз
ICV Base DGain Falling|I|Регулятор ХХ: ответ на падение оборотов
ICV Base DGain Rising|I|Регулятор ХХ: ответ на рост оборотов
ICV Base DGain 1|I|Регулятор ХХ: ответ на изменение оборотов 1|Какая из двух для роста, а какая для падения, не установлено.
ICV Base DGain 2|I|Регулятор ХХ: ответ на изменение оборотов 2|Какая из двух для роста, а какая для падения, не установлено.
ICV Overrun Min Load|I|Регулятор ХХ: наименьшая нагрузка на сбросе газа
ICV Crank HoldOff Time|I|Регулятор ХХ: пауза при пуске
ICV PostCrank HoldOff Time|I|Регулятор ХХ: пауза после пуска
ICV Added Min Duty|I|Клапан ХХ: наименьшая добавка
ICV IdlePulse Duty Ramp|I|Клапан ХХ: добавка при периодической проверке
ICV IdlePulse Ignition Duty|I|Клапан ХХ: добавка за угол при периодической проверке
Idle Periodic Ignition Offset|I|Периодическая проверка на ХХ: угол
Idle Periodic Pulse Interval|I|Периодическая проверка на ХХ: как часто
Idle Periodic Pulse Duration|I|Периодическая проверка на ХХ: сколько длится
ICV Duty ASC|I|Клапан ХХ: добавка по запросу ASC
Injection Transient Load Film|A|Разгон: плёнка топлива по нагрузке
Injection Transient Accel FastFraction|A|Разгон: доля быстрой добавки
Injection Transient Decel FastFraction|A|Сброс нагрузки: доля быстрого убавления
Injection Transient Decay Neg|A|Сброс нагрузки: скорость спада убавления
Injection Transient Decay Pos|A|Разгон: скорость спада добавки
Injection Transient Accel Gain|A|Разгон: добавка топлива
Injection Transient Decel Gain|A|Сброс нагрузки: убавление топлива
Injection Async RPM Factor|A|Резкое нажатие газа: внеочередной впрыск, по оборотам
Injection Async Coolant Factor|A|Резкое нажатие газа: внеочередной впрыск, по температуре
Injection Transient AfterStart Gain|A|Разгон сразу после пуска: добавка
Injection Transient AfterStart Delay|A|Разгон сразу после пуска: сколько держать добавку
Injection Async AfterStart Gain|A|Резкое нажатие газа сразу после пуска: добавка
Injection Async AfterStart Delay|A|Резкое нажатие газа сразу после пуска: сколько держать добавку
Decel Cut Load Threshold|C|Сброс газа: нагрузка для отключения топлива
Decel Cut Resume RPM Coolant|C|Сброс газа: обороты возврата топлива
Decel Cut Resume RPM Delta|C|Сброс газа: вернуть топливо раньше|Когда обороты падают быстро.
Decel Cut Resume RPM Speed|C|Сброс газа: обороты возврата, добавка по скорости машины
Deceleration Delay|C|Сброс газа: задержка отключения
Decel Reinstate Fuel Factor|C|Сброс газа: возврат топлива по шагам, мягкий
Decel Reinstate Fuel Factor Dyn|C|Сброс газа: возврат топлива по шагам, быстрый
Decel Reinstate Ignition Retard|C|Сброс газа: насколько позже искра при возврате топлива
Lambda1|L|Передний зонд: включение после пуска
Lambda2|L|Задний зонд: включение после пуска
Lambda1 Heating|L|Подогрев переднего зонда: по напряжению сети
Lambda2 Heating|L|Подогрев заднего зонда: по напряжению сети
Lambda OL Load Threshold|L|Лямбда: нагрузка, выше которой регулирование выключается
Lambda Load Threshold|L|Лямбда: порог нагрузки
Min Closed Loop Load|L|Лямбда: наименьшая нагрузка для регулирования
Lambda IGain|L|Лямбда: плавный шаг
Lambda PGain|L|Лямбда: скачок при переключении зонда
Lambda DGain|L|Лямбда: уменьшение скачка
Lambda Crossing Delay|L|Лямбда: задержка после переключения
Lambda Trans Delay Throttle|L|Лямбда: задержка от мотора до зонда
Lambda2 Diag Load Max|L|Задний зонд: наибольшая нагрузка для проверки
Lambda2 Trim Step|L|Задний зонд: шаг подстройки
Lambda2 Trim Voltage Target|L|Задний зонд: нужное напряжение
Lambda2 Trim Gain|L|Задний зонд: сила подстройки
Catalyst Monitor Ratio Threshold|L|Проверка катализатора: порог
Catalyst Monitor Cell Adapt Init|L|Проверка катализатора: начальные поправки
ExhTemp Model Base|E|Температура выпуска: основа
ExhTemp Model IgnEff Increase|E|Температура выпуска: рост от позднего угла
ExhTemp Model Enrich Decrease|E|Температура выпуска: падение от богатой смеси
ExhTemp Model Speed Cooling|E|Температура выпуска: охлаждение на ходу
ExhTemp Model Rate|E|Температура выпуска: скорость изменения
ExhTemp Model Overrun|E|Температура выпуска: на сбросе газа
CatTemp Model Rate|E|Температура катализатора: скорость изменения
CatTemp Model Exotherm Enrich|E|Температура катализатора: нагрев от смеси
CatTemp Model Exotherm IgnEff|E|Температура катализатора: нагрев от угла
EVAP Purge Duty Max|B|Вентиляция бака: наибольшее открытие клапана
EVAP Load Threshold|B|Вентиляция бака: предел нагрузки
SAI Pump Max RunTime|B|Насос вторичного воздуха: работает не дольше
SAI Pump Min RunTime|B|Насос вторичного воздуха: работает не меньше
SAI Valve Open Time|B|Клапан вторичного воздуха: сколько открыт
SAI Enrich Start Time|B|Вторичный воздух: когда начать добавку топлива
SAI Enrich End Time|B|Вторичный воздух: когда закончить добавку топлива
SAI Enrich Max|B|Вторичный воздух: наибольшая добавка топлива
SAI Enrich Ramp Up|B|Вторичный воздух: скорость роста добавки
SAI Enrich Ramp Down|B|Вторичный воздух: скорость спада добавки
SAI Diag Max AirMass Altitude|B|Вторичный воздух: предел расхода для проверки, по высоте
DISA Enable|D|DISA: нагрузка включения
DISA Disable|D|DISA: нагрузка выключения
DISA Switch Speed|D|DISA: обороты переключения|Что это выход на заслонку впуска, автор описания предполагает.
EFAN Correction AC|H|Вентилятор: добавка для кондиционера
EFAN Correction Temp|H|Вентилятор: по температуре радиатора
EFAN Correction Speed|H|Вентилятор: поправка по скорости машины
Thermostat PTerm TempError|H|Термостат с подогревом: ответ на отклонение температуры
Thermostat HotStart IPreload|H|Термостат с подогревом: начало после горячего пуска
Thermostat target, eco|H|Термостат: температура, экономный режим
Thermostat target, load or speed, with A/C fitted|H|Термостат: температура под нагрузкой, с кондиционером
Thermostat target, load or speed|H|Термостат: температура под нагрузкой, без кондиционера
Misfire Detection RPM Delta Max|V|Пропуски: наибольшее изменение оборотов для проверки
Misfire Detection Load Min|V|Пропуски: наименьшая нагрузка для проверки
Misfire Roughness Threshold|V|Пропуски: порог неровности
Misfire Roughness Threshold EGS|V|Пропуски: порог неровности, АКПП
Misfire Roughness Mean Limit|V|Пропуски: предел средней неровности
Misfire Threshold Coolant Offset|V|Пропуски: поправка порога по температуре
Misfire Threshold Unadapted Offset|V|Пропуски: запас порога, пока не выучен венец
Misfire Threshold Reduction Factor|V|Пропуски: снижение порога
Misfire CatDamage Weight|V|Пропуски: вес для катализатора
Misfire RoughRoad Threshold|V|Пропуски: порог плохой дороги
Misfire CatTemp Class Unused|V|Пропуски: класс температуры катализатора, не используется
Knock Control Load Min|K|Датчики детонации: работают с нагрузки
Knock1|K|Детонация 1|Что именно, в описании не сказано.
Knock2|K|Детонация 2|Что именно, в описании не сказано.
Knock3|K|Детонация 3|Что именно, в описании не сказано.
Knock4|K|Детонация 4|Что именно, в описании не сказано.
Knock Window Start|K|Датчики детонации: начало окна
Knock Window Length|K|Датчики детонации: длина окна
Knock Retard Step|K|Детонация: на сколько позже искра за один стук
Knock Retard Max|K|Детонация: наибольший сдвиг угла|Для каждого цилиндра.
Knock Retard Max Sensor Fault|K|Детонация: наибольший сдвиг угла при ошибке датчиков
Knock Retard Max Above Mean|K|Детонация: насколько один цилиндр может быть позже остальных
Knock Retard Recovery Count|K|Детонация: сколько искр без стука до возврата угла
Knock Retard Recovery Count Dyn|K|Детонация: сколько искр без стука до возврата угла, при разгоне
Knock Safety Retard Base|K|Датчики детонации неисправны: насколько позже искра
Knock Safety Retard Temp Factor|K|Датчики детонации неисправны: доля по температурам
Knock TipIn Throttle Rate Threshold|K|Резкое нажатие газа: с какого рывка дросселя сдвигать угол
Knock TipIn Ignition Retard IAT|K|Резкое нажатие газа: насколько позже искра
Knock TipIn Hold Time|K|Резкое нажатие газа: сколько держать сдвиг
Knock RPM Dynamic Hold Time|K|Детонация: сколько держать режим разгона
Knock RPM Dynamic Threshold|K|Детонация: с какого роста оборотов режим разгона
Knock IC Config RPM|K|Датчики детонации: настройка микросхемы
Knock Adapt Load Breakpoint1|K|Детонация, обучение: граница нагрузки 1
Knock Adapt Load Breakpoint2|K|Детонация, обучение: граница нагрузки 2
Knock Adaptation Cell|K|Детонация, обучение: номер ячейки|Это номера, а не настройка.
Knock Sensor Diag Noise Max|K|Датчики детонации: ошибка, если шум выше
Knock Sensor Diag Signal Min|K|Датчики детонации: ошибка, если сигнал ниже
Knock Noise Level Band1|K|Датчики детонации: граница шума 1
Knock Noise Level Band2|K|Датчики детонации: граница шума 2
Knock Noise Level Band3|K|Датчики детонации: граница шума 3
Knock Reference Adapt Rate|K|Датчики детонации: скорость привыкания к шуму
Knock Reference Adapt Rate Dyn|K|Датчики детонации: скорость привыкания к шуму, при разгоне
"""
R = {}
for n, l in enumerate(x for x in T.strip().split('\n')):
    k, g, t, *q = l.split('|'); assert k not in R, k; R[k] = (G[g[0]], '*' in g, t, q[0] if q else '', n)
AX = {'Engine RPM': 'Обороты', 'Engine RPM Word': 'Обороты', 'Engine Load': 'Нагрузка', 'Engine Coolant Temp': 'Температура двигателя', 'Engine IAT': 'Температура воздуха', 'Engine Intake Air Temp': 'Температура воздуха', 'Vehicle Speed': 'Скорость машины', 'Engine Voltage': 'Напряжение сети', 'Engine Alternator': 'Напряжение сети',
      'Engine Throttle': 'Дроссель', 'Engine Throttle Angle': 'Дроссель', 'Engine Throttle Percentage2': 'Дроссель', 'Sensor Reading': 'Сигнал датчика', 'Engine RPM Change': 'Изменение оборотов', 'Engine RPM Delta': 'Изменение оборотов', 'Engine RPM Idle Error': 'Отличие от нужных оборотов', 'Idle Speed Error': 'Отличие от нужных оборотов', 'RPM Idle Error Scaled': 'Отличие от нужных оборотов',
      'MAF AirFlow Byte': 'Расход воздуха', 'Engine Airflow': 'Расход воздуха', 'Engine Radiator Temp': 'Температура радиатора', 'Vehicle Ambient Temp': 'Температура на улице', 'Mixture': 'Смесь', 'Warmup Ignition Offset': 'Сдвиг угла при прогреве', 'Ignition Efficiency': 'Отдача по углу', 'Ignition Retard': 'Насколько позже искра', 'Torque Ratio Request': 'Нужная доля момента',
      'Cranking Timer': 'Время пуска', 'Crank Time': 'Время пуска', 'Engine Coolant Temp Raw': 'Сигнал датчика', 'Engine Radiator Temp Raw': 'Сигнал датчика', 'Engine IAT Raw': 'Сигнал датчика', 'Engine Cycles': 'Циклы', 'Decel Reinstate Step Counter': 'Шаги', 'Idle Air': 'Воздух на ХХ', 'Engine ICV Target': 'Воздух на ХХ', 'ExhTemp Model Load Mean': 'Средняя нагрузка', 'ExhTemp Model Enrich Mean': 'Средняя смесь',
      'Ignition Advance Mean': 'Средний угол', 'Ignition Angle': 'Угол зажигания', 'ASC Torque Reduction': 'Запрос ASC', 'Vehicle AC Fan Level': 'Ступень кондиционера', 'Altitude Adaptation Factor': 'Поправка на высоту', 'Thermostat Temp Error': 'Отклонение температуры', 'RPM AntiJerk RPM': 'Рывок оборотов', 'Engine EFAN Duty': 'Вентилятор', 'CatTemp Model': 'Температура катализатора', 'Idle Periodic Ignition Offset': 'Сдвиг угла'}
UNIT = {'rpm': 'об/мин', 'mg/stroke': 'мг', 'ms': 'мс', 'kg/h': 'кг/ч', 'km/h': 'км/ч', 'Nm': 'Н·м', '%': '%', '°C': '°C', '°': '°', 'V': 'В', 'x': '×', 's': 'с'}
IDLE = {'ICV Base Duty', 'ICV InGear Duty', 'ICV InGear AC Duty'} # shown as speeds
LEAD = [G[g] for g in 'FZOIPSAMCLKEBDHVX']
