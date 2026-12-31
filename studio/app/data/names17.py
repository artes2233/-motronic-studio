"""Russian names of the Motronic 1.3 and 1.7 tables (M40, M42, M43): by what the published description calls the table. Used by build_blocks.py."""
import re
F, Z, I, P, S, A, C, L, B, K, X = 'Топливо', 'Зажигание', 'Холостой ход', 'Пуск и прогрев', 'Датчики и нагрузка', 'Разгон', 'Сброс газа', 'Лямбда-зонд', 'АКПП, ASC и вентиляция бака', 'Датчики детонации', 'Служебные'
# name in the description | group, * = main | Russian name | note
T = """
Rev Limit|F*|Отсечка по оборотам|Выше этих оборотов ЭБУ отключает топливо. Вторая копия стоит рядом: какая работает, решает кодировка блока, поэтому меняйте обе. Чем больше число в файле, тем ниже обороты. Масштаб чужой, измерен в симуляторе на одной программе, точность примерная.
Rev Limit With a Fault|F|Отсечка по оборотам при ошибке|Действует, пока в блоке стоит определённая ошибка.
Fuel - Part Load|F*|Топливо: обычная езда|Главная топливная карта. 1,00 = расчётная подача, 1,05 = на 5% больше.
Fuel - Full Load|F*|Топливо: полный газ|Педаль нажата до упора. 1,10 = на 10% богаче расчётного.
Fuel - Idle|F*|Топливо: холостой ход|Педаль отпущена. 1,00 = расчётная подача.
Fuel - Idle, Alternative|F|Топливо: холостой ход, запасная|Работает вместо обычной по флагу внутри программы, что его включает, неизвестно.
Fuel - Injector Dead Time|F*|Время открытия форсунок|Сколько форсунка открывается, не давая топлива, по напряжению сети. Единица неизвестна.
Fuel - CO Adjuster Trim|F|Топливо: регулировка CO|Для машин без лямбда-зонда.
Fuel - Intake Air Temperature Correction|F|Топливо: поправка на температуру воздуха|
Fuel - Injection Position|F|Момент впрыска: езда|Где в цикле двигателя стоит впрыск.
Fuel - Injection Position, Idle|F|Момент впрыска: холостой ход|Где в цикле двигателя стоит впрыск.
Fuel - Maximum Load|S|Предел нагрузки|Измеренная нагрузка не поднимается выше этого.
Fuel - Load Filter, Driving|S|Сглаживание нагрузки: езда|Больше = быстрее следует за датчиком.
Fuel - Load Filter, Idle Standing|S|Сглаживание нагрузки: ХХ на месте|Больше = быстрее следует за датчиком.
Fuel - Load Filter, Idle Moving|S|Сглаживание нагрузки: педаль отпущена на ходу|Больше = быстрее следует за датчиком.
Fuel - Load Filter, After Start|S|Сглаживание нагрузки: сразу после пуска|Больше = быстрее следует за датчиком.
Fuel - Acceleration Enrichment|A|Разгон: добавка топлива|Умножается на таблицу по температуре.
Fuel - Acceleration Enrichment by Coolant|A|Разгон: поправка на температуру|
Fuel - Acceleration Enrichment Decay Step|A|Разгон: скорость спада добавки|Сколько добавки снимается за один шаг.
Fuel - Acceleration Enrichment First Drop|A|Разгон: первый спад добавки|Какая доля добавки снимается сразу.
Fuel - Acceleration Enrichment Hold Time|A|Разгон: сколько держать добавку|Число шагов до начала спада.
Fuel - Extra Injection by Coolant|A|Резкое нажатие газа: внеочередной впрыск|По температуре двигателя.
Fuel - Extra Injection by Load|A|Резкое нажатие газа: поправка на нагрузку|
Fuel - Extra Injection by Throttle Step|A|Резкое нажатие газа: поправка на рывок педали|По оборотам и величине движения дросселя.
Fuel - Engine Temperature Enrichment|P*|Прогрев: добавка топлива|Главная карта прогрева. Работает в паре с таблицей доли.
Fuel - Engine Temperature Enrichment Weight|P|Прогрев: доля по оборотам и нагрузке|Какая часть добавки прогрева действует.
Fuel - Engine Temperature Enrichment, Idle|P|Прогрев: добавка топлива на холостом ходу|
Fuel - Engine Temperature Enrichment Weight, Idle|P|Прогрев на ХХ: доля по нагрузке|
Fuel - Engine Temperature Enrichment, After Start|P|Прогрев сразу после пуска: добавка топлива|
Fuel - Engine Temperature Enrichment Weight, After Start|P|Прогрев сразу после пуска: доля по оборотам и нагрузке|
Fuel - After-Start Warm-Up Duration|P|Прогрев сразу после пуска: сколько длится|
Fuel - After-Start Enrichment|P*|После пуска: добавка топлива|Дальше добавка сама сходит на нет.
Fuel - After-Start Enrichment Decay Rate|P|После пуска: скорость спада добавки|
Fuel - Hot Restart Enrichment by Intake Air|P|Горячий пуск: добавка по воздуху|
Fuel - Hot Restart Enrichment by Time|P|Горячий пуск: добавка по времени|
Fuel - Start Fuel|P*|Пуск: доза топлива|Подача, пока крутит стартер, по температуре двигателя.
Fuel - Start Fuel by Engine Speed|P|Пуск: доля дозы по оборотам|
Fuel - Start Fuel by Engine Turns|P|Пуск: спад дозы по числу оборотов вала|
Fuel - Hot Start Fuel by Intake Air|P|Горячий пуск: доза топлива|По температуре воздуха.
Fuel - Hot Start Fuel by Time|P|Горячий пуск: доля дозы|
Start - Speed Below Which Start Mode Returns|P|Обороты, ниже которых включается режим пуска|
Start - Speed Where Start Fuel Is Reduced|P|Пуск: обороты, с которых доза уменьшается|
Start - Speed Where Start Mode Ends|P|Обороты, с которых двигатель считается запущенным|
Start - Load Value|P|Пуск: нагрузка вместо измеренной|
Ignition - Part Load|Z*|Угол зажигания: обычная езда|Главная карта зажигания, градусы до верхней мёртвой точки. Больше = раньше искра.
Ignition - Full Load|Z*|Угол зажигания: полный газ|Самая опасная карта: лишние градусы на полном газе вызывают детонацию и ломают поршни.
Ignition - Idle|Z*|Угол зажигания: холостой ход|Угол при отпущенной педали. Поверх него ЭБУ сам подправляет угол, чтобы держать обороты.
Ignition - Idle, Alternative|Z|Угол зажигания: холостой ход, запасная|Работает вместо обычной по флагу внутри программы, что его включает, неизвестно.
Ignition - Part Load Without Knock Control|Z|Угол зажигания: обычная езда, датчики детонации не работают|
Ignition - Full Load Without Knock Control|Z|Угол зажигания: полный газ, датчики детонации не работают|
Ignition - Weight of the Hot Intake Air Maps|Z|Угол зажигания: доля карт для горячего воздуха|0 = только карта для холодного воздуха, 1 = только для горячего.
Ignition - Correction by Engine Speed|Z|Угол зажигания: общая поправка по оборотам|
Ignition - Coolant Correction at Low Speed and Load|Z|Угол зажигания: холодный двигатель, малый газ|
Ignition - Intake Air Temperature Correction|Z|Угол зажигания: поправка на температуру воздуха|Действует при большой нагрузке.
Ignition - Start|Z|Угол зажигания: пуск стартером|
Ignition - Start Correction by Coolant|Z|Угол зажигания: пуск, поправка на температуру|
Ignition - After-Start Correction Duration|Z|Угол зажигания после пуска: сколько длится поправка|
Ignition - After-Start Correction, Idle|Z|Угол зажигания после пуска: поправка на холостом ходу|
Ignition - After-Start Correction, Part Load|Z|Угол зажигания после пуска: поправка на ходу|
Ignition - After-Start Correction Weight, Part Load|Z|Угол зажигания после пуска: доля поправки на ходу|
Ignition - Idle and Overrun Correction by Coolant|Z|Угол зажигания: педаль отпущена, поправка на температуру|
Ignition - Idle and Overrun Correction by Speed|Z|Угол зажигания: педаль отпущена, поправка по оборотам|
Ignition - Idle Correction, Speed Too Low|I|Угол на ХХ: обороты ниже нужных|
Ignition - Idle Correction, Speed Too High|I|Угол на ХХ: обороты выше нужных|
Ignition - Delay After Start Before Idle Correction|I|Угол на ХХ: пауза после пуска|
Ignition - Hot Engine Retard|Z|Защита от детонации: насколько позже искра|Горячий двигатель и горячий воздух. Умножается на таблицы доли.
Ignition - Hot Engine Retard Weight, Part Load|Z|Защита от детонации: доля, обычная езда|
Ignition - Hot Engine Retard Weight, Full Load|Z|Защита от детонации: доля, полный газ|
Ignition - Retard Limit Before Enrichment|Z|Поздний угол, с которого ЭБУ добавляет топливо|Чтобы не перегреть выпуск.
Ignition - Retard Limit Before Enrichment, Part Load|Z|Поздний угол, с которого ЭБУ добавляет топливо: обычная езда|Чтобы не перегреть выпуск.
Ignition - Retard Limit Before Enrichment, Full Load|Z|Поздний угол, с которого ЭБУ добавляет топливо: полный газ|Чтобы не перегреть выпуск.
Ignition - Acceleration Correction Trigger|Z|Резкое нажатие газа: с какого скачка воздуха сдвигать угол|
Ignition - Coil Dwell|Z|Время накопления катушек|По оборотам и напряжению сети. Единица неизвестна.
Ignition - Gear Change 1|B|Угол при запросе АКПП, вариант 1|
Ignition - Gear Change 2|B|Угол при запросе АКПП, вариант 2|
Overrun Cut - Fuel Resume Speed|C|Сброс газа: обороты возврата топлива|
Overrun Cut - Earlier Resume on Fast Speed Drop|C|Сброс газа: вернуть топливо раньше|Когда обороты падают быстро.
Overrun Cut - Load Limit|C|Сброс газа: нагрузка для отключения топлива|
Overrun Cut - Ignition Retard on Resume|C|Сброс газа: смягчить толчок|Насколько позже искра при возврате топлива.
Idle Speed Target|I*|Обороты ХХ|Таких таблиц в этой программе несколько: для какой коробки и для кондиционера ли каждая, не разобрано.
Idle Speed Target - Manual or Neutral|I*|Обороты ХХ|Какие обороты ЭБУ держит при отпущенной педали: механика или АКПП в P/N.
Idle Speed Target - Automatic in Drive|I*|Обороты ХХ: АКПП в D|
Idle Speed Target - Automatic in Drive, A/C On|I|Обороты ХХ: АКПП в D и кондиционер|
Idle Control - Start Speed|I|Обороты, с которых включается регулятор ХХ|При пуске.
Idle Control - Target Fall Rate After Start|I|Скорость снижения оборотов к ХХ|После пуска.
Idle Control - Integral Step, Speed Too Low|I|Регулятор ХХ: плавный шаг, обороты ниже нужных|
Idle Control - Integral Step, Speed Too High|I|Регулятор ХХ: плавный шаг, обороты выше нужных|
Idle Control - Proportional Step, Speed Too Low|I|Регулятор ХХ: быстрая добавка, обороты ниже нужных|
Idle Control - Load Limit|I|Регулятор ХХ: предел нагрузки|
Idle Control - Delay After Start|I|Регулятор ХХ: пауза после пуска|В это время регулятор не убавляет воздух.
Idle Control - Extra Air on Stability Request|B|Клапан ХХ: добавка по запросу MSR|Что это запрос системы устойчивости, автор описания предполагает.
Idle Air - Base|I*|Клапан ХХ: открытие|По оборотам и температуре двигателя.
Idle Air - Overrun|I|Клапан ХХ: открытие на сбросе газа|
Idle Air - Extra for A/C|I|Клапан ХХ: добавка для кондиционера|
Idle Air - Extra in Drive|I|Клапан ХХ: добавка для АКПП в D|
Idle Air - Rate of the Drive Change|I|Клапан ХХ: скорость добавки для АКПП|
Idle Air - Rate Into Drive|I|Клапан ХХ: скорость добавки, включение D|
Idle Air - Rate Out of Drive|I|Клапан ХХ: скорость добавки, выключение D|
Idle Air - Extra by Load|I|Клапан ХХ: добавка по нагрузке|
Idle Air - Extra by Vehicle Speed|I|Клапан ХХ: добавка по скорости машины|
Idle Air - Extra After Start|I|Клапан ХХ: добавка после пуска|
Idle Air - Start|I|Клапан ХХ при пуске: основная|Складывается с таблицей по температуре.
Idle Air - Start by Coolant|I|Клапан ХХ при пуске: по температуре|
Idle Air - Battery Voltage Factor|I|Клапан ХХ: поправка на напряжение сети|
Idle Air - Learned Value at Start|I|Клапан ХХ: выученное значение при пуске|
Idle Air - Learning Limit|I|Клапан ХХ: предел обучения|
Lambda Control - Load Limit|L|Лямбда: нагрузка, выше которой регулирование выключается|
Lambda Control - Delay After Step|L|Лямбда: задержка после переключения|
Lambda Adaptation - Load Limit|L|Лямбда: нагрузка, выше которой нет обучения|
Canister Purge - Load Limit|B|Вентиляция бака: предел нагрузки|
Canister Purge - Valve Opening|B|Вентиляция бака: открытие клапана|
Air Flow Meter - Factors|S*|Расходомер: множители по участкам|Кривая расходомера из трёх частей. Воздух = множитель × тонкий множитель × 2 в степени. Старшие 3 бита сигнала выбирают участок, младшие 5 тонкий множитель.
Air Flow Meter - Exponents|S|Расходомер: степени двойки по участкам|Часть кривой расходомера.
Air Flow Meter - Fine Factors|S|Расходомер: тонкие множители внутри участка|Часть кривой расходомера.
Temperature Sensor Curve|S|Датчики температуры: сигнал в градусы|Для двигателя и воздуха.
Temperature Sensor Curve - Coolant|S|Датчик температуры двигателя: сигнал в градусы|
Temperature Sensor Curve - Intake Air|S|Датчик температуры воздуха: сигнал в градусы|
Throttle - Idle Limit|S|Дроссель: ниже этого педаль считается отпущенной|
Throttle - Full Load Limit|S|Дроссель: выше этого полный газ|
Switched Output 1 - Load Limit|X|Выход блока 1: предел нагрузки|Что подключено к выходу, неизвестно.
Switched Output 2 - Speed Limit|X|Выход блока 2: предел оборотов|Что подключено к выходу, неизвестно. Автор описания предполагает заслонку впуска.
Knock Control - Load Threshold|K|Датчики детонации: работают с нагрузки|255 выключает.
Knock Control - Lowest Coolant Temperature|K|Датчики детонации: работают с температуры|
Knock Control - Listening Window 1|K|Датчики детонации: окно прослушивания 1|Похоже на начало окна, автор описания не уверен.
Knock Control - Listening Window 2|K|Датчики детонации: окно прослушивания 2|Похоже на длину окна, автор описания не уверен.
Knock Control - Retard Step|K|Детонация: на сколько позже искра за один стук|
Knock Control - Maximum Retard|K|Детонация: наибольший сдвиг угла|Для каждого цилиндра.
Knock Control - Recovery Time|K|Детонация: сколько искр без стука до возврата угла|
Knock Control - Recovery Time, Alternative|K|Детонация: сколько искр без стука до возврата угла, запасная|Работает по флагу внутри программы.
Knock Control - Throttle Step for the Acceleration Correction|K|Резкое нажатие газа: с какого рывка дросселя сдвигать угол|
Knock Control - Lowest Reference Level|K|Датчики детонации: наименьший уровень шума|
Knock Control - Highest Reference Level Below Threshold|K|Датчики детонации: наибольший уровень шума, пока регулятор не работает|
Knock Control - Reference Range 1|K|Датчики детонации: граница шума 1|
Knock Control - Reference Range 2|K|Датчики детонации: граница шума 2|
Knock Control - Reference Range 3|K|Датчики детонации: граница шума 3|
Knock Control - Sensor Check Level 1|K|Датчики детонации: порог проверки датчика 1|
Knock Control - Sensor Check Level 2|K|Датчики детонации: порог проверки датчика 2|
Knock Control - Sensor Voltage, Highest|K|Датчики детонации: ошибка, если сигнал покоя выше|
Knock Control - Sensor Voltage, Lowest|K|Датчики детонации: ошибка, если сигнал покоя ниже|
"""
G = dict(F=F, Z=Z, I=I, P=P, S=S, A=A, C=C, L=L, B=B, K=K, X=X)
R = {}
for n, l in enumerate(x for x in T.strip().split('\n')):
    k, g, t, q = l.split('|'); assert k not in R, k; R[k] = (G[g[0]], '*' in g, t, q, n)
SETS = 'Наборов несколько, блок выбирает один по своей кодировке. Помеченный как основной работает при обычной кодировке (80 или C0).'
RAW12 = 'Блок V12: единица этой карты не подтверждена, числа показаны как в файле. Сколько это градусов, не проверено.'
UNREAD = 'Описание этой программы сверено его автором с прочитанным блоком. У нас такого файла нет, поэтому сами мы его не проверяли.'
FROM17 = 'Название перенесено с Motronic 1.7: у этой программы таблица стоит на том же месте списка и с теми же осями.'
AX = {'Engine speed': ('Обороты, об/мин', 40, 0, 0), 'Load': ('Нагрузка, числа ЭБУ', 1, 0, 0), 'Coolant temperature': ('Температура двигателя, °C', .633, -31.6, 0), 'Intake air temperature': ('Температура воздуха, °C', .633, -31.6, 0),
      'Battery voltage': ('Напряжение сети, В', .0667, .67, 1), 'Sensor reading': ('Сигнал датчика, числа ЭБУ', 1, 0, 0), 'Vehicle speed': ('Скорость машины, числа ЭБУ', 1, 0, 0), 'Engine turns since start': ('Обороты вала после пуска', 1, 0, 0),
      'Counter that runs after the start': ('Счётчик после пуска', 1, 0, 0), 'Difference from the target speed': ('Отличие от нужных оборотов, об/мин', 10, 0, 0), 'Fall in engine speed': ('Падение оборотов, числа ЭБУ', 1, 0, 0),
      'Throttle movement': ('Движение дросселя, числа ЭБУ', 1, 0, 0), 'Analogue input 5': ('Регулятор CO, числа ЭБУ', 1, 0, 0)}
VAR = {'Coolant temperature': 'температура двигателя', 'Engine speed': 'обороты', 'Load': 'нагрузка', 'Intake air temperature': 'температура воздуха', 'Battery voltage': 'напряжение сети'}
def name(title):
    """(group, main, title, note, order) for a name of the description; the parts after ' - ' tell variant, set and half."""
    if title.startswith('Map '): return X, False, None, 'Что делает эта таблица, пока не разобрано. Числа сырые, как в файле.', 9999
    t, tail, note = title, '', ''
    if m := re.search(r' - Set (\d)( \(default\))?$', t): tail, note, t = f', набор {m[1]}' + (' (основной)' if m[2] else ''), SETS, t[:m.start()]
    elif m := re.search(r' - Variant (\d)$', t): tail, t = f', вариант {m[1]}', t[:m.start()]
    elif (m := re.search(r' ([1-4])$', t)) and t[:m.start()] in ('Rev Limit', 'Rev Limit With a Fault'): tail, t = f', копия {m[1]}', t[:m.start()]
    for e, r in ((' - High Load', ', большая нагрузка'), (' - Low Load', ', малая нагрузка'), (' - Hot Intake Air', ', горячий воздух'), (' - Cool Intake Air', ', холодный воздух')):
        if t.endswith(e) and t[:-len(e)] in R: tail, t = r + tail, t[:-len(e)]
    if 'нагрузка' in tail: note = 'Карта разрезана пополам по нагрузке, у половин один общий столбец: меняйте его в обеих. ' + note
    g, main, ru, q, n = R[t]
    return g, main and 'вариант' not in tail.replace('вариант 1', ''), ru + tail, ' '.join(x for x in (q, note) if x), n
