# Виртуальные ЭБУ владельца для 413, 404, 484 и MS40
Исходники взяты из его архивов Zero Cal без изменений: `vm413.cpp` (413, 0800, 506), `vm404.cpp` (404, 404 EWS, 484), `ms40/` (MS40.0, MS40.1).
Модели мотора в них нет: обороты и датчики задаются командами. Нужны для проверок `studio/app/tests/activity_frame.cjs` и `car_frame.cjs`. Те же файлы включает стенд программы: `tools/worker12/frame196.inc` и `ms40.inc` добавляют к ним мотор.

    g++ -O2 -std=c++17 -w -o vm413 vm413.cpp && g++ -O2 -std=c++17 -w -o vm404 vm404.cpp
    gcc -O2 -shared -fPIC -o ms40/emu196.so ms40/emu196.c
