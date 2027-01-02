'use strict';(()=>{
// Workshop page modelled on BMW DIS: a menu on the left, one task on the right. Every answer is what the 7951 code sent over the K-line.
// Fault texts, environment types and scales come from the DME31 job file; status bits and actuator codes were checked on the bench.
const FAULT={ // code: [name, what the two stored values are (default 1 and 2), what to check first]
  1:['Реле бензонасоса'],2:['Клапан холостого хода, обмотка закрытия'],3:['Форсунка 1 цилиндра'],4:['Форсунка 3 цилиндра'],5:['Форсунка 2 цилиндра'],6:['Выходной каскад форсунок'],
  8:['Лампа неисправности (США)',[1,3]],12:['Датчик положения дросселя'],16:['Датчик распредвала'],18:['Выходной каскад, контакт 18'],19:['Выходной каскад'],
  23:['Зажигание 2 цилиндра',[1,3]],24:['Зажигание 3 цилиндра',[1,3]],25:['Зажигание 1 цилиндра',[1,3]],26:['Плюсовое питание ЭБУ',[0,0]],29:['Клапан холостого хода, обмотка открытия'],
  31:['Форсунка 5 цилиндра'],32:['Форсунка 6 цилиндра'],33:['Форсунка 4 цилиндра'],36:['Клапан вентиляции бака'],37:['Реле подогрева лямбда-зонда',[1,5]],41:['Расходомер воздуха (ДМРВ)',[1,6]],
  46:['Выходной каскад'],48:['Отключение компрессора кондиционера'],50:['Зажигание 4 цилиндра',[1,3]],51:['Зажигание 6 цилиндра',[1,3]],52:['Зажигание 5 цилиндра',[1,3]],54:['Питание ЭБУ'],
  55:['Выходной каскад зажигания',[1,3]],62:['Сигнал EML',[1,4]],64:['Вмешательство в угол зажигания',[1,4]],67:['Датчик коленвала'],70:['Лямбда-зонд'],73:['Сигнал скорости',[1,4]],
  77:['Датчик температуры воздуха'],78:['Датчик температуры двигателя'],81:['Сигнализация'],82:['Вмешательство MSR',[1,4]],83:['Вмешательство ASC',[1,4]],85:['Компрессор кондиционера',[1,4]],
  100:['Выходной каскад',[1,4]],200:['Блок управления DME',[0,0]],201:['Лямбда-регулирование',[1,4]],202:['Память ошибок',[0,0]],203:['Контроль цепей зажигания',[1,3]],204:['Шина повышения оборотов ХХ',[2,4]]}
// 413, the M3 and the V8: the numbers are pins of the 88-pin plug. What each one watches was read in the code of 413, the coils and injectors stand there in the firing order.
const FAULT33={1:['Реле бензонасоса'],2:['Клапан холостого хода, контакт 2'],6:['Выходной каскад форсунок'],8:['Лампа неисправности'],15:['Контроль зажигания: не отвечает ни одна катушка',[1,4]],16:['Датчик коленвала'],17:['Датчик распредвала'],19:['Выход, контакт 19'],
  26:['Плюсовое питание ЭБУ',[0,0]],29:['Клапан холостого хода, контакт 29'],36:['Клапан вентиляции бака'],37:['Реле подогрева лямбда-зонда'],38:['Реле подогрева лямбда-зонда'],41:['Расходомер воздуха (ДМРВ)',[1,7]],42:['Датчик скорости',[1,4]],48:['Реле компрессора кондиционера'],54:['Напряжение питания'],
  57:['Сигнал АКПП: переключение слишком долгое',[1,4]],62:['Сигнал ASC, контакт 62',[1,4]],65:['Сигнал АКПП: запрос без включённого хода',[1,4]],66:['Запрет пуска от сигнализации'],67:['Датчик детонации, контакт 67'],68:['Датчик детонации, контакт 68'],69:['Датчик детонации, контакт 69'],70:['Датчик детонации, контакт 70'],73:['Датчик положения дросселя'],
  77:['Датчик температуры воздуха'],78:['Датчик температуры двигателя',[1,8]],82:['Запрос ASC снизить момент',[1,4]],83:['Запрос снизить момент',[1,4]],100:['Выходной каскад',[1,4]],101:['Выходной каскад',[1,4]],200:['Блок управления DME',[0,0]],202:['Память ЭБУ сбилась: снимали аккумулятор',[8,3]],204:['Запросы ASC противоречат друг другу',[1,4]],206:['Проверка датчиков детонации']}
const SIX={7:['Клапан VANOS',[1,4]],13:['Лямбда-зонд'],201:['Лямбда-регулирование'],...cylinders([3,5,4,33,31,32],[25,23,24,50,52,51])}
const EIGHT={12:['Лямбда-зонд, второй ряд'],13:['Лямбда-зонд, первый ряд'],201:['Лямбда-регулирование, первый ряд',[1,4]],203:['Лямбда-регулирование, второй ряд',[1,4]],...cylinders([3,35,33,4,31,5,7,32],[25,49,50,24,52,23,22,51])}
function cylinders(inj,coil){const o={};inj.forEach((c,i)=>o[c]=[`Форсунка ${i+1} цилиндра`]);coil.forEach((c,i)=>o[c]=[`Зажигание ${i+1} цилиндра`,[1,3]]);return o}
const frame=()=>state.file?.block.family==='413'||state.file?.block.family==='404',v8=()=>state.file?.block.family==='404'
// Siemens MS40: pins as well; codes and slots stand in both programs, the names agree with BMW's list for MS40. The stored values are codes of their own.
const FAULT40={1:['Зажигание 1 цилиндра',[9,13]],2:['Зажигание 3 цилиндра',[9,13]],3:['Зажигание 5 цилиндра',[9,13]],29:['Зажигание 2 цилиндра',[9,13]],30:['Зажигание 4 цилиндра',[9,13]],31:['Зажигание 6 цилиндра',[9,13]],
  ...Object.fromEntries([23,50,22,6,33,5].map((c,i)=>[c,[`Форсунка ${i+1} цилиндра`,[9,13]]])),12:['Датчик скорости',[9,10]],14:['Связь с АКПП',[9,16]],24:['Компрессор кондиционера',[10,13]],25:['Клапан VANOS',[9,13]],27:['Клапан холостого хода',[9,6]],
  49:['Питание ЭБУ',[9,10]],51:['Клапан вентиляции бака',[11,13]],52:['Реле бензонасоса',[13,10]],53:['Подогрев лямбда-зонда',[9,13]],62:['Контроль искры, общий провод катушек',[9,0]],63:['Датчик детонации, цилиндры 4–6',[9,10]],64:['Датчик детонации, цилиндры 1–3',[9,10]],
  68:['Расходомер воздуха (ДМРВ)',[9,12]],75:['Лямбда-зонд',[9,12]],77:['Датчик положения дросселя',[9,10]],79:['Датчик коленвала',[9,10]],81:['Датчик температуры двигателя',[9,11]],84:['Датчик распредвала',[9,10]],85:['Датчик температуры воздуха',[9,10]],
  97:['Вентиляция бака: клапан не действует',[11,13]],98:['Холостой ход: регулятор на пределе',[11,14]],99:['Лямбда-регулирование',[9,12]],100:['Блок управления DME',[0,0]],
  200:['Лямбда-регулирование',[9,12]],201:['Холостой ход: регулятор на пределе',[11,14]],203:['Датчик дросселя не сходится с расходом воздуха',[9,10]],204:['Контроль искры',[9,0]],205:['Лямбда-зонд: сигнал',[9,12]],206:['VANOS: распредвал не там, где задано',[9,10]],207:['Датчик скорости',[9,10]]}
// Siemens MS41, the list of its program (25CC in the image of MS41.3, 16 bytes a fault): the number, which is the pin of the plug or a name above 200, and four cells whose values are kept with the fault.
// The names follow from the code that sets each fault and from the P-numbers beside it. What is not named here was not made out; the window then shows the number alone.
// Letters: r speed, l load, c coolant, a air, t throttle V, m air meter V, b supply, o and p oxygen sensors V, w coolant V, n air V, v heater %, s road speed, i idle valve %, k throttle %, f and g correction %, q purge valve %, . not shown
const COIL='rl..',INJ1='rlbf',INJ2='rlbg',FAULT41={1:['Зажигание 2 цилиндра',COIL],2:['Зажигание 4 цилиндра',COIL],3:['Зажигание 6 цилиндра',COIL],29:['Зажигание 1 цилиндра',COIL],30:['Зажигание 3 цилиндра',COIL],31:['Зажигание 5 цилиндра',COIL],
  6:['Форсунка 1 цилиндра',INJ1],5:['Форсунка 2 цилиндра',INJ1],22:['Форсунка 3 цилиндра',INJ1],24:['Форсунка 4 цилиндра',INJ2],33:['Форсунка 5 цилиндра',INJ2],23:['Форсунка 6 цилиндра',INJ2],
  8:['Расходомер воздуха (ДМРВ)','rkim'],10:['Датчик температуры двигателя','rlaw'],11:['Датчик давления в баке','rlq.'],12:['Датчик положения дросселя','rlct'],14:['Датчик температуры воздуха','rlcn'],16:['Сигнал компрессора кондиционера','rbca'],18:['Связь с иммобилайзером','casb'],
  20:['Лампа неисправности двигателя','rscb'],21:['Клапан VANOS','rl.s'],25:['Подогрев лямбда-зонда, первый ряд','rloc'],55:['Подогрев лямбда-зонда, второй ряд','rlpc'],27:['Клапан холостого хода, обмотка закрытия','r.ki'],53:['Клапан холостого хода, обмотка открытия','r.ki'],
  35:['Насос вторичного воздуха','rcab'],50:['Топливный клапан 3/2','rlcb'],51:['Запорный клапан угольного фильтра','rlcb'],52:['Заслонка глушителя','rlcb'],56:['Контроль зажигания: нет обратного сигнала','rlcb'],57:['Датчик детонации 1','rl..'],59:['Датчик детонации 2','rl..'],
  61:['Подогрев зонда за катализатором, второй ряд','rl.c'],62:['Клапан вторичного воздуха','rcab'],65:['Датчик распредвала','r.cb'],68:['Клапан вентиляции бака','rlcq'],69:['Реле бензонасоса','rscb'],74:['Реле компрессора кондиционера','rscb'],75:['Лямбда-зонд, первый ряд','rlvo'],76:['Лямбда-зонд, второй ряд','rlvp'],
  77:['Зонд за катализатором, первый ряд','rl..'],78:['Зонд за катализатором, второй ряд','rl..'],79:['Подогрев зонда за катализатором, первый ряд','rl.c'],83:['Датчик коленвала','r.cb'],100:['Блок управления DME','....'],
  200:['Лямбда-зонд, первый ряд: сигнал не меняется','r.vo'],201:['Лямбда-зонд, второй ряд: сигнал не меняется','r.vp'],202:['Лямбда-регулирование, первый ряд: поправка на пределе','rcvo'],203:['Лямбда-регулирование, второй ряд: поправка на пределе','rcvp'],204:['Холостой ход: обороты не держатся','rkil'],
  209:['Иммобилайзер','casb'],210:['Контроль зажигания: пропали несколько цилиндров','rlcb'],211:['Клапан холостого хода не действует','r.ki'],212:['VANOS: распредвал не там, где задано','rl.s'],214:['Датчик скорости','rl.b'],216:['Селектор АКПП','rl.b'],217:['Сообщения от АКПП','rlcb'],219:['Шина CAN','rlcb'],
  222:['Датчик температуры двигателя: мотор не прогревается','rl.c'],227:['Лямбда-регулирование, первый ряд: средняя поправка на пределе','rlcf'],228:['Лямбда-регулирование, второй ряд: средняя поправка на пределе','rlcg'],229:['Лямбда-зонд, первый ряд: медленно переключается','rl.v'],230:['Лямбда-зонд, второй ряд: медленно переключается','rl.v'],
  231:['Лямбда-зонд, первый ряд: сигнал','rl.v'],232:['Лямбда-зонд, второй ряд: сигнал','rl.v'],233:['Катализатор, первый ряд','rlca'],234:['Катализатор, второй ряд','rlca'],235:['Подогрев зонда за катализатором, первый ряд: регулирование','r...'],236:['Подогрев зонда за катализатором, второй ряд: регулирование','r...'],
  238:['Пропуски зажигания, 1 цилиндр','c...'],239:['Пропуски зажигания, 2 цилиндр','c...'],240:['Пропуски зажигания, 3 цилиндр','c...'],241:['Пропуски зажигания, 4 цилиндр','c...'],242:['Пропуски зажигания, 5 цилиндр','c...'],243:['Пропуски зажигания, 6 цилиндр','c...'],
  245:['Вторичный воздух, первый ряд','....'],246:['Вторичный воздух, второй ряд','....'],247:['Вторичный воздух: неверный поток','rl..'],250:['Вентиляция бака: клапан не действует','rlcq'],251:['Вентиляция бака: маленькая утечка','rlqb'],252:['Вентиляция бака: неверный поток','rlqb'],253:['Вентиляция бака: запорный клапан','rlq.'],254:['Вентиляция бака: большая утечка','rlqb'],255:['Вентиляция бака: система не держит','rlqb']}
const ENV41={r:v=>['обороты',v*32+' об/мин'],l:v=>['нагрузка',Math.round(v*5.427)+' мг'],c:v=>['двигатель',Math.round(v*.747-48)+' °C'],a:v=>['воздух',Math.round(v*.747-48)+' °C'],t:v=>['дроссель',(v*.0195).toFixed(2)+' В'],m:v=>['ДМРВ',(v*.0195).toFixed(2)+' В'],b:v=>['питание',(v*.102).toFixed(1)+' В'],
  o:v=>['зонд',(v*.0195).toFixed(2)+' В'],p:v=>['зонд',(v*.0195).toFixed(2)+' В'],w:v=>['датчик двигателя',(v*.0195).toFixed(2)+' В'],n:v=>['датчик воздуха',(v*.0195).toFixed(2)+' В'],v:v=>['подогрев',Math.round(v/2.55)+' %'],s:v=>['скорость',v+' км/ч'],i:v=>['клапан ХХ',Math.round(v/2.56)+' %'],k:v=>['дроссель',Math.round(v/1.8)+' %'],
  f:v=>['поправка',((v-128)/1.28).toFixed(0)+' %'],g:v=>['поправка',((v-128)/1.28).toFixed(0)+' %'],q:v=>['вентиляция бака',Math.round(v/2.55)+' %']}
// The P-numbers the program itself gives for an OBD scanner.
const P41={5:'0202',6:'0201',8:'0101',10:'0116',11:'0451',12:'0121',14:'0111',20:'1690',21:'1525',22:'0203',23:'0206',24:'0204',25:'0135',27:'1550',33:'0205',35:'1453',50:'1145',51:'1403',53:'1509',55:'0155',57:'0325',59:'0330',61:'0161',62:'0412',65:'0340',68:'0443',75:'0130',76:'0150',77:'0136',78:'0156',79:'0141',83:'0335',100:'0601',200:'0134',201:'0154',202:'0170',203:'0173',204:'0505',212:'1519',214:'0500',217:'0600',222:'0125',227:'1188',228:'1189',229:'0133',230:'0153',231:'1178',232:'1179',233:'0420',234:'0430',235:'1186',236:'1187',238:'0301',239:'0302',240:'0303',241:'0304',242:'0305',243:'0306',245:'1423',246:'1421',247:'1432',250:'0440',251:'0442',252:'0441',253:'0446',254:'0455',255:'0440'}
const KIND41={1:'напряжение выше допустимого или обрыв',2:'нет соединения',4:'напряжение ниже допустимого или замыкание на массу',8:'сигнал неправдоподобен'}
const m41=()=>state.file?.block.family==='ms41',t43=()=>!!state.file?.block.table // Siemens MS42 and MS43 on the table: DS2 as MS41, but what their fault bytes mean is not read yet
// Motronic 1.3 and 1.7 of the four-cylinders. Which numbers a program can store stands in a list of its own after the calibration header; the names follow from the sensors broken on the bench, the outputs that move and BMW's lists of codes.
// The first stored value is the speed, what the second is was read beside each number: 17 coolant, 18 air, 19 load. Where it was not made out only the speed is shown.
const FAULT13={1:['Блок управления DME',[1]],3:['Реле бензонасоса',[1]],4:['Клапан холостого хода',[1]],5:['Клапан вентиляции бака',[1]],7:['Расходомер воздуха',[1,18]],10:['Лямбда-регулирование на пределе',[1,19]],15:['Лампа неисправности',[1]],16:['Форсунки 1 и 3 цилиндров',[1]],17:['Форсунки 2 и 4 цилиндров',[1]],23:['Реле подогрева лямбда-зонда',[1]],28:['Лямбда-зонд',[1,19]],
  29:['Сигнал скорости',[1]],33:['Клапан кикдауна АКПП',[1]],37:['Питание ЭБУ',[1]],38:['Сигнал ASC или EML',[1,19]],40:['Компрессор кондиционера',[1,19]],43:['Регулятор CO',[1]],44:['Датчик температуры воздуха',[1,17]],45:['Датчик температуры двигателя',[1,18]],50:['Запрос снизить момент',[1,19]],51:['Вмешательство АКПП в угол зажигания',[1,19]],52:['Контакт холостого хода на дросселе',[1]],53:['Контакт полного газа на дросселе',[1,17]],54:['Блокировка гидротрансформатора АКПП',[1,19]],100:['Выходной каскад',[1,19]],101:['Блок управления DME',[1]]}
const FAULT17={1:['Реле бензонасоса',[1]],2:['Клапан холостого хода, контакт 2',[1]],3:['Форсунки 1 и 3 цилиндров',[1]],8:['Лампа неисправности',[1]],12:['Датчик положения дросселя',[1,17]],15:['Контроль зажигания или датчик детонации: описания BMW расходятся',[1,17]],16:['Датчик распредвала или коленвала',[1,19]],18:['Выходной каскад, контакт 18',[1]],29:['Клапан холостого хода, контакт 29',[1]],32:['Форсунки 2 и 4 цилиндров',[1]],36:['Клапан вентиляции бака',[1]],37:['Реле подогрева лямбда-зонда',[1]],41:['Расходомер воздуха',[1,18]],
  42:['Сигнал скорости или второй датчик детонации: описания BMW расходятся',[1,17]],48:['Реле компрессора кондиционера',[1]],52:['Контакт холостого хода на дросселе',[1]],53:['Контакт полного газа на дросселе',[1]],54:['Питание ЭБУ',[1,17]],55:['Выходной каскад зажигания',[1,19]],63:['Блокировка гидротрансформатора АКПП',[1,19]],64:['Вмешательство АКПП в угол зажигания',[1,19]],70:['Лямбда-зонд',[1,19]],73:['Сигнал скорости',[1,17]],76:['Регулятор CO',[1,18]],77:['Датчик температуры воздуха',[1,17]],78:['Датчик температуры двигателя',[1,18]],82:['Вмешательство MSR',[1,19]],83:['Вмешательство ASC',[1,19]],85:['Компрессор кондиционера',[1,19]],
  100:['Выходной каскад',[1,19]],200:['Блок управления DME',[1]],201:['Лямбда-регулирование на пределе',[1,19]],206:['Проверка датчиков детонации',[1,19]],207:['Напряжение контроля детонации',[1,17]]}
const old13=()=>old17()&&block.bench17.kind.startsWith('13')
const sie=()=>state.file?.block.family==='ms40',own=()=>frame()||sie()||m41()||old17()
const fault=c=>old17()?(old13()?FAULT13:FAULT17)[c]:m41()?FAULT41[c]:sie()?FAULT40[c]:frame()?(v8()?EIGHT:SIX)[c]||FAULT33[c]:FAULT[c]
/** The functions this program has: no burning of CO outside M3.1, no road speed on the V8 yet, two injectors more there. */
const JOBS=()=>t43()?[1,2,6,7,8]:old17()?[1,2,3,4,5,6,7,8,...TESTS(),...READINGS17(),27,33].sort((a,b)=>a-b):m41()?[1,2,3,4,5,6,7,8,...TESTS(),...READINGS,27,33].sort((a,b)=>a-b):sie()?[1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,19,20,21,22,23,24,25,26,27,33,34,37,38,...late()?[39]:[],40]:[...Array(frame()&&v8()?36:34).keys()].map(i=>i+1).filter(n=>!frame()||![28,29,32,...v8()?[26]:[]].includes(n))
/** 1.3 has contacts at the throttle instead of a potentiometer; with the CO screw there is no oxygen sensor. */
const READINGS17=()=>[22,34,20,23,24,25,18,...old13()?[]:[19],...block.bench17.kind.includes('c')?[]:[21]]
const late=()=>state.file?.block.id==='ms40_1'
const TESTS=()=>old17()?[9,10,15,16,17,old13()?50:38]:m41()?[9,10,11,12,13,14,15,16,37,38,39,...state.file.block.id==='ms41_3'?[45,46,47,48,49]:[]]:sie()?[9,10,11,12,13,14,15,16,37,38,...late()?[39]:[]]:[...Array(6).keys()].map(i=>i+9).concat(frame()&&v8()?[35,36]:[],[15,16,17])
const ENV=[null,v=>['обороты',v*40+' об/мин'],v=>['двигатель',Math.round(v*.75-48)+' °C'],v=>['питание',(v*.0681).toFixed(1)+' В'],v=>['нагрузка',(v*.05).toFixed(2)+' мс'],v=>['напряжение',(v*.0049).toFixed(2)+' В'],v=>['значение',(v*.39063).toFixed(0)+' %'],v=>['дроссель',(v*.392).toFixed(0)+' %'],v=>['воздух',Math.round(v*.75-48)+' °C'],
  v=>['обороты',v*32+' об/мин'],v=>['двигатель',Math.round(ntcAt(v))+' °C'],v=>['воздух',Math.round(ntcAt(v))+' °C'],v=>['зонд',(v*5/256).toFixed(2)+' В'],v=>['питание',(v*.1).toFixed(1)+' В'],v=>['расход',(v*.25).toFixed(1)+' кг/ч'],null,v=>['скорость',v+' км/ч'],v=>['двигатель',Math.round(v*.633-31.6)+' °C'],v=>['воздух',Math.round(v*.633-31.6)+' °C'],v=>['нагрузка',v+' из 255']]
const KIND={1:'сигнал выше допустимого',2:'сигнал ниже допустимого',4:'сигнал не меняется или пропал',8:'сигнала нет или он неправдоподобен'}
// name, DIS name, [unit, decimals] for readings
const J=[null,['Начать связь','INITIALISIERUNG'],['Сведения о файле диагностики','INFO'],['Прочитать ОЗУ','RAM_LESEN'],['Прочитать ПЗУ','ROM_LESEN'],['Прочитать канал АЦП','ADC_LESEN'],['Опознать ЭБУ','IDENT'],['Прочитать ошибки','FS_LESEN'],['Стереть ошибки','FS_LOESCHEN'],
  ...[1,2,3,4,5,6].map(n=>['Форсунка '+n+' цилиндра','STEUERN_EV_'+n]),['Клапан вентиляции бака','STEUERN_TEV'],['Клапан холостого хода','STEUERN_LL_STELLER'],['Реле подогрева лямбда-зонда','STEUERN_LSH'],
  ['Напряжение ДМРВ','STATUS_LMM_VOLT','В',2],['Напряжение датчика дросселя','STATUS_DKP_VOLT','В',2],['Угол зажигания','STATUS_ZUENDWINKEL','°',1],['Напряжение лямбда-зонда','STATUS_L_SONDE','В',2],['Обороты','STATUS_MOTORDREHZAHL','об/мин',0],['Температура двигателя','STATUS_MOTORTEMPERATUR','°C',0],['Температура воздуха','STATUS_AN_LUFTTEMPERATUR','°C',0],['Напряжение бортсети','STATUS_UBATT','В',1],['Скорость','STATUS_GESCHWINDIGKEIT','км/ч',0],
  ['Состояния входов','STATUS_DIGITAL'],['Включить программирование','UPROG_EIN'],['Выключить программирование','UPROG_AUS'],['CO: прочитать','CO_ABGLEICH_LESEN'],['CO: изменить','CO_ABGLEICH_VERSTELLEN'],['CO: сохранить навсегда','CO_ABGLEICH_PROGRAMMIEREN'],['Завершить связь','DIAGNOSE_ENDE'],['Нагрузка','STATUS_LAST','мс',2],['Форсунка 7 цилиндра','STEUERN_EV_7'],['Форсунка 8 цилиндра','STEUERN_EV_8'],['Бензонасос','STEUERN_EKP'],['Муфта компрессора кондиционера','STEUERN_KO'],['Клапан VANOS','STEUERN_VANOS'],['Расход воздуха','STATUS_LMM','кг/ч',1],
  ['Напряжение лямбда-зонда, второй ряд','STATUS_LS_VKAT_SIGNAL_2','В',2],['Поправка по лямбде, первый ряд','STATUS_INT_1','%',1],['Поправка по лямбде, второй ряд','STATUS_INT_2','%',1],['Клапан холостого хода','STATUS_LL_REGLER','%',0],['Насос вторичного воздуха','STEUERN_SLP'],['Клапан вторичного воздуха','STEUERN_SLV'],['Топливный клапан 3/2','STEUERN_RUN_LOSSES'],['Запорный клапан угольного фильтра','STEUERN_AAV'],['Лампа неисправности двигателя','STEUERN_MIL'],['Клапан кикдауна АКПП','STEUERN_KD']]
/** On 1.3 and 1.7 two injectors hang on one output, and the air meter is a flap. */
const NAMES17={9:'Форсунки 1 и 3 цилиндров',10:'Форсунки 2 и 4 цилиндров',17:'Подогрев лямбда-зонда',18:'Напряжение расходомера'},nameOf=n=>old17()&&NAMES17[n]||J[n][0]
/** The load of Siemens is a mass of air, not a time. */
const unit=n=>old17()&&n===34?['из 255',0]:(sie()||m41())&&n===34?['мг',0]:[J[n][2],J[n][3]]
const READINGS=[22,34,40,20,23,24,25,18,19,21,41,42,43,44,26]
const INPUTS=[['S_LL','Педаль отпущена (холостой ход)'],['S_VL','Полный газ'],['S_AC','Кнопка кондиционера'],['S_KO','Компрессор кондиционера'],['S_FS','АКПП: включён ход'],['S_ZWE','АКПП просит убавить угол'],['S_TEV','Клапан вентиляции бака закрыт',],['S_VANOS','VANOS включён'],['S_EKP','Реле бензонасоса включено'],['S_PUC','Сброс газа: топливо отключено'],['S_REG1','Лямбда-регулирование работает, первый ряд'],['S_REG2','Лямбда-регулирование работает, второй ряд'],['S_ASC','ASC просит убавить тягу'],['S_MSR','MSR просит прибавить тягу'],['S_GS','АКПП просит убавить тягу']]
const CO_BIT=4,coByte=()=>maps.find(m=>m.title==='Лямбда-зонд: есть или нет')?.addr??0x6AF8 // bit 2 of this byte, 6AF8 in 7951: set = oxygen sensor version, CO adjustment refused
const CLICK=n=>n>=9&&n<=14||n===35||n===36,NEED=n=>n===39?'idle':n>=9&&n<=17||n>=35&&n<=38||n>=45&&n<=50||n===28?'off':n===31?'idle':n===32?'off':''
const field=(raw,k)=>raw.match(new RegExp('(?:^| )'+k+'=(\\S+)'))?.[1]
let busy=false,panel='ident',ident=[],wire=[],dpoll=0,lastJob=null
async function job(n,a,len){
  const q=new URLSearchParams();if(a!==undefined)q.set('a',a);if(len!==undefined)q.set('n',len)
  const r=await api('job/'+n+(String(q)?'?'+q:''),{});if(r.ident?.length)ident=r.ident
  wire.unshift(`${String(n).padStart(2,'0')} ${J[n][1]}: ${r.raw.replace(/^KW71_\w+ /,'')}`);wire.length=Math.min(wire.length,60);if($('wireBox').open)$('wire').textContent=wire.join('\n')
  return r
}
/** One answer in words. Used by the list of all functions and by the panels. */
function say(n,r){
  const v=Number(field(r.raw,'scaled'))
  if(r.status==='UNAVAILABLE')return 'Нет ответа'
  if(r.status==='NAK_0x0A')return n>=30&&n<=32?(coLocked()?'ЭБУ отказал: в этой прошивке выбран вариант с лямбда-зондом':n===32?'ЭБУ отказал: нужен заглушенный мотор':'ЭБУ отказал: нужен прогретый мотор на холостом ходу'):NEED(n)==='off'?'ЭБУ отказал: заглушите мотор':NEED(n)==='idle'?'ЭБУ отказал: нужен мотор на холостом ходу':'ЭБУ отказал'
  if(n===20&&!running())return 'Мотор стоит, угла нет'
  if(J[n][2])return Number.isFinite(v)?v.toFixed(unit(n)[1])+' '+unit(n)[0]:'Нет ответа'
  if(n===1)return 'Связь есть'
  if(n===2&&own())return `${state.file.block.title}. Функции прочитаны в коде этой прошивки и проверены на стенде`
  if(n===2)return 'DME M3.1, мотор M50 без VANOS. Файл v1.1, автор Diolum, собран по DIS'
  if(n===3||n===4)return 'Адрес '+(n===3?phys(field(r.raw,'addr')):field(r.raw,'addr').slice(2).toUpperCase())+': '+(field(r.raw,'data').match(/../g)||[]).join(' ').toUpperCase()
  if(n===5)return `Канал ${field(r.raw,'ch')}: ${old17()?field(r.raw,'raw8')+' из 255':field(r.raw,'raw10')+' из 1023'}`
  if(n===6)return(m41()||t43()?ident:sie()?[ident[5],ident[2]]:ident.slice(0,3)).join(', ')
  if(n===7){const c=faults(r)?.length;return c?'Ошибок: '+c:c===0?'Ошибок нет':'Ответ ЭБУ не разобран, это не «ошибок нет»'}
  if(n===8)return 'Память ошибок стёрта'
  if(CLICK(n))return old17()?'Форсунки щёлкают, пока идёт проверка':'Форсунка щёлкнула один раз'
  if(n===37&&!m41())return 'Насос работает, пока идёт проверка'
  if(n===39)return 'VANOS включён, пока идёт проверка'
  if(n===37&&m41())return 'Проверка идёт, реле щёлкает'
  if(n===49)return 'Проверка идёт, лампа мигает'
  if(n>=15&&n<=17||n===38||n>=45&&n<=48||n===50)return 'Проверка идёт, устройство переключается'
  if(n===27)return INPUTS.filter(([k])=>field(r.raw,k)==='1').map(x=>x[1].toLowerCase()).join(', ')||'Все входы выключены'
  if(n===28)return 'ЭБУ готов к программированию'
  if(n===29)return 'Команда только для адаптера: снять напряжение программирования. В ЭБУ ничего не уходит'
  if(n===30){const b=coAnswer(r);return b?`Поправка ${b.value-128>0?'+':''}${b.value-128}, свободно ячеек ${b.free}`:'Есть ответ'}
  if(n===31)return 'Поправка принята, действует до выключения зажигания'
  if(n===32)return coBurnt(r)?'Поправка записана в ПЗУ':'ЭБУ попробовал, но ячейка не записалась: нужно напряжение программирования на ПЗУ'
  if(n===33)return 'Связь закрыта'
  return 'Есть ответ'
}
const MEM=()=>old17()?{3:'003B',4:'2000',5:'0'}:m41()?{3:'DA2A',4:'05F28',5:'0'}:sie()?{3:'009A',4:'FD63',5:'0'}:frame()?{3:'00D0',4:'FFBE',5:'0'}:{3:'00CD',4:'F0FC',5:'0'}
const phys=h=>{const a=parseInt(h,16);return (a>=0x200&&!own()?a+0x3E00:a).toString(16).toUpperCase().padStart(4,'0')}
const bytesOf=r=>(field(r.raw,'raw')||'').match(/../g)?.map(x=>parseInt(x,16))||[]
const coAnswer=r=>{const b=bytesOf(r);return b[2]===0xEB?{value:b[4],free:b[5]}:null}
const coBurnt=r=>{const b=bytesOf(r);return b[2]===0xF9&&b[6]===1}
const coLocked=()=>!!(cal[coByte()-calStart]&CO_BIT)
/** The stored faults, or null when the answer is not a whole list. An empty memory is a list without records: nothing at all or one zero after a finished reading. */
const faults=r=>{const x=r.raw.match(/(?:^| )payload=([0-9a-f]*)(?= |$)/i)?.[1];return r.status!=='READ'||x===undefined?null:x===''||x==='00'?[]:m41()||t43()?(/^(?:.{20})+$/.test(x)?x.match(/.{20}/g).map(y=>y.match(/../g).map(z=>parseInt(z,16))):null):/^(?:.{10})+$/.test(x)?x.match(/.{10}/g).map(y=>y.match(/../g).map(z=>parseInt(z,16))):null}
const onCar=()=>state.source==='car'
const running=()=>state.source!=='none'&&state.frame?.rpm>50

const diag=fn=>act(async()=>{if(busy)return;busy=true;$('diagInfo').textContent='Опрашиваю ЭБУ…';try{await fn();$('diagInfo').textContent='Готово.'}catch(e){$('diagInfo').textContent='';throw e}finally{busy=false;diagState()}})
const btn=(text,fn,cls='')=>el('button',{textContent:text,className:cls,onclick:fn})
const p=(text,cls='')=>el('p',{textContent:text,className:cls})
/** Buttons that destroy something ask once more in place. */
function confirmBtn(text,again,fn){const b=btn(text);let t=0;b.onclick=()=>{if(Date.now()-t>4000){t=Date.now();b.textContent=again;setTimeout(()=>b.textContent=text,4000)}else{t=0;b.textContent=text;fn()}};return b}

const PANELS={
  faults:['Память ошибок',box=>{
    const list=el('div',{id:'dtc',className:'muted',textContent:'Нажмите «Прочитать ошибки».'+(onCar()?' Каждое чтение сохраняется в проекте.':'')})
    const read=async()=>{const r=await job(7);list.className='';const f=faults(r);if(!f){list.replaceChildren(p((r.status==='NAK_0x0A'?'ЭБУ отказался показать ошибки.':/reason=(INCOMPLETE|UNKNOWN)/.test(r.raw)||r.status==='READ'?'Список ошибок пришёл не целиком. Прочитайте ещё раз.':'ЭБУ не ответил.')+' Это не значит, что ошибок нет.','warnText'));return}list.replaceChildren(...f.length?f.map(faultCard):[p('Ошибок нет: ЭБУ ответил, память пуста.','good')])}
    const wipe=confirmBtn('Стереть ошибки','Точно стереть?',diag(async()=>{const r=await job(8);if(r.status!=='OK')throw Error('ЭБУ не подтвердил стирание.');await read()}));wipe.id='clearDtc';wipe.dataset.job=8
    box.append(el('div',{className:'tools'},Object.assign(btn('Прочитать ошибки',diag(read),'primary'),{id:'check'}),wipe),list)
  }],
  live:['Показания',box=>{
    const t=el('table',{id:'live'}),on=el('input',{type:'checkbox',id:'livePoll',checked:true}),rows=READINGS.filter(n=>JOBS().includes(n)).map(n=>{const v=el('td',{textContent:'—'}),old=el('td',{className:'muted'});t.append(el('tr',{},el('td',{textContent:nameOf(n)}),v,old));return[n,v,old,0]})
    const ages=()=>{for(const r of rows){const s=Math.round((Date.now()-r[3])/1000),late=r[3]&&s>20;r[2].textContent=late?s<120?s+' с назад':'больше '+Math.floor(s/60)+' мин назад':'';if(late)r[1].className='muted'}} // a value nobody has read again is no longer the present one
    box.append(el('div',{className:'tools'},el('label',{className:'check'},on,' Обновлять постоянно')),t)
    const my=++dpoll;(async()=>{let i=0,sleep=ms=>new Promise(r=>setTimeout(r,ms));while(my===dpoll){ages();if($('diag').hidden||!on.checked||busy||state.source==='none'||state.link&&!onCar()||onCar()&&state.car.stage!=='live'||state.paused){await sleep(300);continue}
      const row=rows[i++%rows.length],[n,v]=row;busy=true;try{const r=await job(n);v.textContent=r.status==='READ'?say(n,r):'нет ответа';v.className='';row[3]=Date.now()}catch(e){v.textContent='нет ответа';$('diagInfo').textContent=e.message;await sleep(1200)}finally{busy=false}await sleep(onCar()?500:30)}})()
  }],
  inputs:['Входы и состояния',box=>{
    const t=el('table',{id:'inputs'}),read=diag(async()=>{const r=await job(27);t.replaceChildren(...INPUTS.filter(([k])=>field(r.raw,k)!==undefined||!own()).filter(([k])=>k!=='S_VANOS'||own()).map(([k,n])=>{const v=field(r.raw,k);return el('tr',{},el('td',{textContent:n}),el('td',{className:v==='1'?'good':'muted',textContent:r.status!=='READ'?'нет ответа':v==='1'?'да':v==='0'?'нет':'ЭБУ не сообщил'}))}))})
    box.append(el('div',{className:'tools'},btn('Прочитать состояния',read,'primary')),t)
  }],
  parts:['Проверка узлов',box=>{
    const note=el('div',{id:'partsNote'}),now=el('p',{id:'partsNow',className:'muted'}),t=el('table',{id:'actuators'})
    const what={9:'Один короткий щелчок.',15:'Щёлкает чаще раза в секунду, пока идёт проверка.',16:'Открывается на 90 % и закрывается до 10 % по очереди. Слышно и видно по шлангу.',17:'Реле щёлкает, на зонд подаётся и снимается подогрев.',37:'Насос включается и работает, пока идёт проверка.',38:'Муфта щёлкает, пока идёт проверка.',39:'Только при работающем моторе, на холостом ходу: обороты заметно меняются.'}
    if(m41())Object.assign(what,{15:'Клапан открывается и закрывается по очереди, раз в секунду.',16:'Открывается и закрывается по очереди. Слышно и видно по шлангу.',37:'Реле включается на полсекунды и выключается, насос слышно у бака.',45:'Насос гудит полсекунды и замолкает. Есть не на всех машинах.',46:'Щёлкает. Есть не на всех машинах.',47:'Щёлкает. Есть только на машинах для США.',48:'Щёлкает. Есть только на машинах для США.',49:'Лампа на щитке мигает, если она есть.'})
    if(old17())Object.assign(what,{9:'Две форсунки щёлкают вместе, раз за разом, пока идёт проверка.',10:'Две форсунки щёлкают вместе, раз за разом, пока идёт проверка.',15:'Щёлкает чаще раза в секунду, пока идёт проверка.',17:'Ток на подогрев подаётся и снимается, реле щёлкает.',38:'Реле компрессора щёлкает, пока идёт проверка.',50:'Клапан в коробке-автомате щёлкает. Есть только с АКПП.'})
    if(sie())what[15]='ЭБУ держит клапан открытым наполовину, он тихо стучит.'
    for(const n of TESTS()){const out=el('td',{className:'muted'}),b=btn('Проверить',diag(async()=>{const was=state.frame?.out?.[3];const r=await job(n);lastJob=r.status==='ACK'?n:null;out.textContent=say(n,r);out.className=r.status==='ACK'?'good':'warnText';if(CLICK(n)&&r.status==='ACK'&&was!==undefined)click()}));b.dataset.job=n;t.append(el('tr',{},el('td',{},el('b',{textContent:nameOf(n)}),el('div',{className:'muted',textContent:what[n]||what[9]})),el('td',{},b),out))}
    box.append(note,t,el('div',{className:'tools'},btn('Остановить проверку',diag(async()=>{await job(33);lastJob=null})),now),p((old17()?'С машиной этот блок программа пока не соединяет, проверка идёт на стенде. Форсунки здесь щёлкают без остановки, пока проверка не закончена.':'На машине: зажигание включено, мотор заглушен. Каждый щелчок форсунки даёт порцию топлива в цилиндр, не повторяйте много раз подряд.')+(m41()?' После проверки узлов ЭБУ не даст завести мотор, пока не выключите и не включите зажигание.':''),'muted'))
  },()=>{
    const f=state.frame,on=$('partsNote');if(!on)return;const need=running();on.hidden=!need;if(need&&!on.childElementCount)on.append(p('Мотор работает, поэтому ЭБУ откажет. Проверка узлов идёт только при включённом зажигании и заглушенном моторе'+(late()||m41()?', кроме VANOS.':'.'),'warnText'),...onCar()?[]:[btn('Заглушить мотор, зажигание оставить',ignition)]);if(!need)on.replaceChildren()
    $('partsNow').textContent=onCar()?/^Идёт проверка/.test(state.car.text)?state.car.text+'.':'':!f?'':old17()&&[15,17,50].includes(lastJob)?`Сейчас ток ${(lastJob===15?f.out[1]:lastJob===17?!f.out[2]:f.out[5])?'подан':'снят'}`:lastJob===16?`Сейчас ЭБУ подаёт на клапан ${f.out[0]} %`:lastJob===15?`Сейчас клапан бака ${f.out[1]?'открыт':'закрыт'}`:lastJob===17?`Сейчас подогрев ${f.out[2]?'выключен':'включён'}`:lastJob===37?`Сейчас насос ${f.out[6]?'работает':'выключен'}`:lastJob===38?`Сейчас муфта ${f.out[7]?'включена':'выключена'}`:lastJob>=45&&lastJob<=49?`Сейчас ${f.out[8]>>lastJob-45&1?'включено':'выключено'}`:lastJob===39?`Сейчас VANOS ${f.out[5]?'включён':'выключен'}`:lastJob?`Форсунка: импульсов с включения зажигания ${f.out[3]}`:''
  }],
  co:['Регулировка CO',box=>{
    const why=el('div',{id:'coWhy'}),val=el('input',{type:'range',id:'coVal',min:0,max:254,value:128}),out=el('output',{id:'coOut',textContent:'0'}),res=el('p',{id:'coRes',className:'muted'})
    val.oninput=()=>out.textContent=(val.value-128>0?'+':'')+(val.value-128)
    const run=(n,a)=>diag(async()=>{const r=await job(n,a?.());res.textContent=say(n,r);const c=n===30&&coAnswer(r);if(c){val.value=c.value;val.oninput()}})
    const burn=confirmBtn('Сохранить навсегда','Точно? Ячейку ПЗУ не стереть',run(32));burn.id='coBurn';burn.dataset.job=32
    box.append(p('Для машин без лямбда-зонда. Поправка делает смесь богаче (плюс) или беднее (минус) на холостом ходу и слабеет с ростом оборотов.'),why,el('div',{id:'coTools'},el('div',{className:'tools'},btn('Прочитать',run(30),'primary'),el('label',{},'Поправка ',out,' ',val),Object.assign(btn('Применить',run(31,()=>+val.value)),{id:'coSet'}),burn),res,
      p('«Применить» действует до выключения зажигания, мотор должен работать на прогретом холостом ходу. «Сохранить навсегда» прожигает одну из 49 ячеек ПЗУ, мотор должен быть заглушен. Обычная микросхема в панельке без напряжения программирования это не примет, для неё проще изменить карту топлива холостого хода.','muted')))
  },()=>{
    const w=$('coWhy');if(!w)return;const l=coLocked(),key=l+'|'+state.file.codeIsStock;if(w.dataset.key===key)return;w.dataset.key=key;$('coTools').hidden=l;$('coBurn').hidden=frame();if(!onCar()){$('coBurn').disabled=!state.file.codeIsStock}$('coSet').dataset.job=31;if(!onCar())$('coBurn').title=state.file.codeIsStock?'':'В этой прошивке на месте ячеек CO лежит чужой код'
    w.replaceChildren(...l?[p('Сейчас ЭБУ отказывает: в прошивке выбран вариант с лямбда-зондом (константа EAF8). Вариант без зонда выключает лямбда-регулирование и разрешает регулировку CO.','warnText'),btn('Включить вариант без лямбда-зонда',act(()=>coVersion(false)),'primary')]:[p('В прошивке включён вариант без лямбда-зонда: регулировка CO разрешена, лямбда-регулирование выключено.','good'),btn('Вернуть вариант с зондом',act(()=>coVersion(true)))])
  }],
  ident:['Опознать ЭБУ',box=>{
    const t=el('table',{id:'identTable'}),show=()=>t.replaceChildren(...(m41()||t43()?[['Номер программы BMW',ident[0]],['Остальные номера одной строкой',ident[1]]]:sie()?[['Номер BMW',ident[5]],['Программа',ident[2]],['Номер Siemens 1',ident[0]],['Номер Siemens 2',ident[1]],['Код',ident[3]],['Код в конце ответа',ident[4]]]:[['Номер блока Bosch',ident[0]],['Номер программы Bosch',ident[1]],['Номер BMW',ident[2]],['Код в конце ответа',ident[3]]]).map(([a,b])=>el('tr',{},el('td',{textContent:a}),el('td',{textContent:b||'—'}))))
    if(onCar()&&state.car?.ident?.length)ident=state.car.ident;show();box.append(el('div',{className:'tools'},btn('Опознать',diag(async()=>{await job(1);await job(6);show()}),'primary')),t,p('Эти номера передаёт сам ЭБУ.'+(own()?'':' 0261200405 и 1267357951 означают Motronic M3.1 с программой 7951.'),'muted'))
  }],
  memory:['Чтение памяти',box=>{
    const kind=el('select',{id:'memKind'},...(m41()?[['3','ОЗУ (D800–F7FF)'],['4','Программа (00000–3FFFF)'],['5','АЦП (вход 0–7)']]:old17()?[['3','ОЗУ (0000–00FF, 0200–05FF)'],['4','ПЗУ (0000–9FFF)'],['5','АЦП (вход 0–7)']]:own()?[['3','ОЗУ (0018–1FFF)'],['4','ПЗУ (2000–FFFF)'],['5',`АЦП (вход 0–${sie()?3:7})`]]:[['3','ОЗУ (0000–00FF, 4000–5FFF)'],['4','ПЗУ (2000–3FFF, 8000–FFFF)'],['5','АЦП (канал 0–14)']]).map(([v,t])=>el('option',{value:v,textContent:t}))),addr=el('input',{id:'memAddr',value:MEM()[3],size:6}),len=el('input',{id:'memLen',type:'number',min:1,max:old17()?12:24,value:old17()?12:16}),out=el('pre',{id:'memOut'})
    kind.onchange=()=>{addr.value=MEM()[kind.value];len.disabled=kind.value==='5'}
    box.append(el('div',{className:'tools'},kind,el('label',{},'Адрес ',addr),el('label',{},'Байт ',len),btn('Прочитать',diag(async()=>{const n=+kind.value,a=parseInt(addr.value,n===5?10:16);if(!Number.isFinite(a))throw Error('Введите адрес.');const r=await job(n,a,n===5?undefined:+len.value);out.textContent=say(n,r)+'\n'+out.textContent}),'primary')),out,p('Только чтение, в ЭБУ ничего не меняется.'+(old17()?' Адреса 8000–9FFF в ПЗУ это начало файла, с нуля. Больше 12 байт за раз эти ЭБУ при работающем моторе не отдают без ошибок.':''),'muted'))
  }],
  all:['Все функции',box=>{
    const t=el('table',{id:'jobs'}),cells=[]
    for(const n of JOBS()){const out=el('td',{className:'muted'}),arg=n===31?()=>128:null,need=NEED(n)
      const run=async()=>{const r=await job(n,arg?.());out.textContent=say(n,r);out.className=r.status==='UNAVAILABLE'||r.status==='NAK_0x0A'?'warnText':'';out.title=r.raw;return r};cells[n]=run
      const b=n===8||n===32?confirmBtn('Выполнить','Точно?',diag(run)):btn('Выполнить',diag(run));b.dataset.job=n
      t.append(el('tr',{},el('td',{textContent:String(n).padStart(2,'0')}),el('td',{},nameOf(n),el('div',{className:'muted',textContent:J[n][1]+(need==='off'?', мотор заглушен':need==='idle'?', мотор на холостом ходу':'')})),el('td',{},b),out))}
    box.append(el('div',{className:'tools'},btn('Выполнить все чтения',diag(async()=>{for(const n of[1,2,3,4,5,6,7,18,19,20,21,22,23,24,25,26,27,30,34,40,41,42,43,44].filter(n=>JOBS().includes(n)))await cells[n]()}),'primary')),t)
  }],
  breaks:['Сломать датчик (стенд)',box=>box.append(p('Отключите датчик, подождите полминуты и прочитайте ошибки. Реакцию и код выдаёт сама прошивка, программа их не рисует. У 413, M3 и V8 обрыв датчика воздуха ЭБУ замечает только после нескольких минут холостого хода, у 1.3 и 1.7 тоже не сразу.','muted'),$('breaks'))]
}
// 7951, B63E: after the ignition is off the program adds up three pieces of memory and leaves the name of the wrong one in the first value.
const SUMS={0xEA:'Не сходится контрольная сумма карт: файл правили и сумму не пересчитали. На работу мотора не влияет. Сохраните файл этой программой, она пересчитает сумму, и запишите его в чип.',0x80:'Не сходится контрольная сумма программы в чипе: изменён код или чип читается с ошибками.',0x20:'Не сходится контрольная сумма ПЗУ процессора.'}
function faultCard(b){
  if(t43())return faultCard43(b)
  if(m41())return faultCard41(b)
  const[c,s,u1,u2,n]=b,f=fault(c),env=f?.[1]||(old17()?[1]:[1,2]),old=s&0x80&&!(s&0x40),val=[u1,u2].map((v,i)=>ENV[env[i]]?.(v)).filter(Boolean)
  return el('div',{className:'fault'},el('b',{textContent:f?.[0]||'Неизвестная ошибка'}),...old||s&0x40?[el('span',{className:'badge '+(old?'old':'now'),textContent:old?'была раньше':'есть сейчас'})]:[],
    el('div',{textContent:[KIND[s&15],old17()&&!(s&0x20)?'ЭБУ её ещё проверяет':'',val.length?'в момент записи: '+val.map(x=>x.join(' ')).join(', '):''].filter(Boolean).join('; ')||'Без подробностей'}),
    el('div',{className:'muted',textContent:`Код ${c.toString(16).toUpperCase().padStart(2,'0')} (${c}), состояние ${s.toString(16).toUpperCase()}, счётчик ${n}`}),
    ...c===200&&!own()&&SUMS[u1]?[p(SUMS[u1])]:[],
    ...c===26&&state.source==='virtual'?[p('На виртуальном ЭБУ эта запись появляется при каждом включении.','muted')]:[])
}
/** MS42 and MS43: ten bytes as the program gives them, the first is the number of the fault. */
function faultCard43(b){return el('div',{className:'fault'},el('b',{textContent:`Код ${b[0]}: что он значит, в программе ЭБУ не разобрано`}),el('div',{className:'muted',textContent:'Байты записи: '+b.map(x=>x.toString(16).toUpperCase().padStart(2,'0')).join(' ')}))}
/** Ten bytes: code, state, how often, warm-ups until it is forgotten, four values of that moment, hours of the engine. */
function faultCard41(b){
  const[c,s,n,left]=b,f=FAULT41[c],old=!(s&0x40),val=[...f?.[1]||''].map((k,i)=>ENV41[k]?.(b[4+i])).filter(Boolean)
  return el('div',{className:'fault'},el('b',{textContent:f?.[0]||`Код ${c}: что он значит, в программе ЭБУ не разобрано`}),el('span',{className:'badge '+(old?'old':'now'),textContent:old?'была раньше':'есть сейчас'}),
    el('div',{textContent:[c===100?'внутренняя проверка блока не сошлась':KIND41[s&15],val.length?'в момент записи: '+val.map(x=>x.join(' ')).join(', '):''].filter(Boolean).join('; ')||'Без подробностей'}),
    el('div',{className:'muted',textContent:`Код ${c}${P41[c]?', P'+P41[c]:''}, состояние ${s.toString(16).toUpperCase()}, раз ${n}, забудется после ${left} прогревов`}),
    ...c===100&&b[6]&0x20?[p('Не сходится контрольная сумма самой программы блока. У файлов MS41.3 так с самого начала, на работу мотора не влияет.','muted')]:[])
}
async function coVersion(lambda){const was=cal[coByte()-calStart],now=lambda?was|CO_BIT:was&~CO_BIT;takeCal(await api('write',{addr:coByte(),expected:hex([was]),next:hex([now])}));diagState()}
function click(){try{const v=volume();if(!v)return;const c=sound?.ctx||(click.ctx??=new AudioContext()),g=c.createGain(),b=c.createBuffer(1,900,c.sampleRate),d=b.getChannelData(0);for(let i=0;i<900;i++)d[i]=(Math.random()*2-1)*Math.exp(-i/110);const s=c.createBufferSource();s.buffer=b;g.gain.value=v*.5;s.connect(g).connect(c.destination);s.start()}catch{}}
/** Ignition on, engine stopped, stock code: what a workshop tester needs for actuator tests. */
const ignition=act(async()=>{if(state.source==='none'||state.link)apply(await api('diag/start',{}));else await api('control',{what:'kill',value:0});await loadState();diagState()})
const loadState=async()=>apply(await api('state'))
let shownFor='';
function openPanel(id){
  shownFor=state.file?.block.id;panel=id;dpoll++;const old=$('breaks');if(old&&id!=='breaks')$('breaksHome').append(old)
  for(const b of $('diagMenu').children)if(b.dataset.panel)b.toggleAttribute('aria-current',b.dataset.panel===id)
  $('diagPanel').replaceChildren(el('h2',{textContent:PANELS[id][0]}));PANELS[id][1]($('diagPanel'));diagState()
}
const FAST=['faults','ident','memory'] // what plain reading of memory can answer
function diagState(){
  if($('diagPanel').childElementCount&&shownFor!==state.file?.block.id){ident=[];return openPanel(panel)} // another block has other functions
  const s=state,car=onCar(),off=s.source==='none'||car&&s.car.stage!=='live',zc=!car&&!!s.link&&!m41(),rot=running(),fast=car&&!!s.car.fast,shut=car&&!s.car.trusted;$('diag').classList.toggle('shut',shut)
  $('dgLink').textContent=car?off?'Жду ЭБУ':'Машина на связи':off?'Зажигание выключено':zc?'Линию держит Full Online':s.diag?'Связь с ЭБУ есть':'Связь откроется сама';$('dgLink').className='badge '+(s.diag?'on':'')
  $('dgEngine').textContent=off?'':rot?`Мотор работает, ${Math.round(s.frame.rpm)} об/мин`:'Зажигание включено, мотор заглушен'
  $('dgIgn').hidden=car||!(off||zc);$('dgIgn').textContent=zc?'Перейти к диагностике':'Включить зажигание';$('dgCrank').hidden=car||off||zc||rot;$('dgKill').hidden=car||off||zc||!rot
  $('dgWhy').textContent=car?s.car.stage!=='live'?s.car.text:fast?'Быстрый режим: линия L не нужна, номера, ошибки и память читаются прямо из ЭБУ. Стирание ошибок и проверка узлов работают только при обычном подключении, «заводская», с линией L.':shut?`Идёт прогон только на чтение, осталось ${s.car.clean} с. Читать можно всё, стирание ошибок и проверка узлов откроются после него.`:'Прогон на чтение пройден. Стирание ошибок и проверка узлов открыты, программирование ПЗУ закрыто.':zc?'Full Online и диагностика не работают одновременно: после входа в онлайн ЭБУ не отвечает тестеру до выключения зажигания. Кнопка выключит и включит зажигание на стоковой программе, правки карт останутся.':off?'Здесь диагностика виртуального ЭБУ. Для машины выберите вверху «Машина».':''
  $('diagPanel').inert=off||zc;for(const b of $('diagPanel').querySelectorAll('[data-job]')){const n=+b.dataset.job,never=car&&([28,29,32].includes(n)||fast&&n>7);b.disabled=never||shut&&(n===8||n>=9&&n<=17||n>=35&&n<=39||n===31);b.title=never&&fast?'Нужно обычное подключение, «заводская», с линией L':never?'На машине закрыто: обычный адаптер не даёт напряжения программирования, а ячейки ПЗУ не стереть':b.disabled?'Откроется после прогона только на чтение':''}
  for(const b of $('diagMenu').children)if(b.dataset.panel)b.hidden=(sie()||m41()||old17())&&b.dataset.panel==='co'||car&&(b.dataset.panel==='breaks'||fast&&!FAST.includes(b.dataset.panel));if((sie()||m41()||old17())&&panel==='co'||car&&(panel==='breaks'||fast&&!FAST.includes(panel)))openPanel('faults')
  let no=0;for(const b of $('diagMenu').children)if(b.dataset.panel&&!b.hidden)b.firstChild.textContent=++no
  $('dgEnd').disabled=!s.diag;$('dgEnd').hidden=fast;PANELS[panel][2]?.()
}
$('diagMenu').prepend(...Object.entries(PANELS).map(([id,x],i)=>{const b=btn('',()=>openPanel(id));b.dataset.panel=id;b.append(el('i',{textContent:i+1}),x[0]);return b}))
$('dgIgn').onclick=ignition;$('dgKill').onclick=act(async()=>{await api('control',{what:'kill',value:0})});$('dgCrank').onclick=act(async()=>{hear();await api('control',{what:'start',value:0})})
$('dgEnd').onclick=diag(async()=>{await job(33);lastJob=null})
$('wireBox').ontoggle=()=>$('wire').textContent=wire.join('\n')||'Пока ничего не передавали.'
diagTick=()=>{if(!$('diag').hidden)diagState()};diagFaults=()=>{go('diag');openPanel('faults');$('check').click()};diagShown=()=>{if(!$('diagPanel').childElementCount)openPanel('faults');diagState()}
})()
