; Zero Cal R4: онлайн-настройка карт в ОЗУ, обмен по прерыванию порта. Ассемблер в build_zero_cal_m31_r4.py
; 4800 A5: копия карт снята   4801 1: карты в ОЗУ, 0: в ПЗУ   4802 сырой код ДМРВ   4813 осталось кадров   4814 1: онлайн, 2: KW71
; 4804/4805 голова и хвост кольца приёма (80..FF, байты в 4880..48FF)   480C время последнего байта (старший байт таймера)
; 4806 передача: 2 идёт, 1 ловим эхо последнего байта, 0 свободно   4807 осталось байт   4808 указатель   480A время отправки байта
; 4821 разобранная команда   4850 передаваемый кадр
.block CORE
BOOT:
    LDB R0A,#1E
    LDB R0A,#E1
    PUSH R1C
    PUSH R1E
    PUSH R20
    PUSH R22
    LCALL PORT_INIT         ; и после неожиданного сброса: незаконченных передач быть не должно
    LDB R1C,4800
    CMPB R1C,#A5
    JE BOOT_POP
    LDB R1C,#A5
    STB R1C,4800
    STB R00,4801
    STB R00,4813
    ST R00,4802
    LD R20,4F9C             ; есть ли верхние 4 КБ ОЗУ
    LD R1C,#55AA
    ST R1C,5F9C
    LD R1E,4F9C
    CMP R1E,R20
    JNE BOOT_BAD
    LD R1E,5F9C
    CMP R1E,R1C
    JNE BOOT_BAD
    LD R1C,#ROM68
    LD R1E,#RAM68
    LD R20,#NCOPY
COPY1:
    LD R22,[R1C]+
    ST R22,[R1E]+
    DEC R20
    JNE COPY1
    LJMP RELOC
BOOT_OK:
    LDB R1C,#01
    STB R1C,4801
    SJMP BOOT_END
BOOT_BAD:
    ST R20,4F9C
    STB R00,4800
BOOT_END:
    LDB R1C,#02
    STB R1C,4814
    ANDB R08,#BF
    ANDB RC7,#DE
    ORB RC7,#04
BOOT_POP:
    POP R22
    POP R20
    POP R1E
    POP R1C
    LJMP boot_ret
PORT_INIT:
    STB R00,4806
    STB R00,4807
    LDB R1C,#80
    STB R1C,4804
    STB R1C,4805
    RET
STOPPED:
    LCALL M_HDR
    LCALL SET_BASES         ; глубина стека отличает этот вызов от главного цикла
    RET
MAF_TAP:
    ST R46,4802
    ADD R46,R46
    LJMP maf_ret
IGN_OFF:
    LD R68,#ROM68
    LD R6A,#ROM6A
    LJMP M_RAMTEST
SER:                        ; прерывание порта; PUSHF уже сделан в таблице 8018
    PUSH R1C
    LDB R1C,4814
    CMPB R1C,#01
    JE SER_ON
    POP R1C
    LJMP M_SERIAL           ; не онлайн: заводская обработка KW71
SER_ON:
    PUSH R1E
    LDB R1D,R11
    JBC R1D.6,SER_TX
    LDB R1C,R07
    CMPB R00,4806
    JE SER_STORE
    LD R1E,R0A              ; своё эхо приходит не позже ECHO после отправки
    SUB R1E,480A
    CMP R1E,#ECHO
    JNC SER_TX
SER_STORE:
    LDBZE R1E,4804
    STB R1C,4800[R1E]
    INCB R1E
    ORB R1E,#80
    STB R1E,4804
    LDB R1C,R0B
    STB R1C,480C
SER_TX:
    JBC R1D.5,SER_END
    LDB R1C,4807
    CMPB R1C,R00
    JNE SER_MORE
    LDB R1C,#01
    STB R1C,4806
    SJMP SER_END
SER_MORE:
    DECB R1C
    STB R1C,4807
    LD R1E,4808
    LDB R1C,[R1E]+
    ST R1E,4808
    LD R1E,R0A
    ST R1E,480A
    LDB R07,R1C
SER_END:
    POP R1E
    POP R1C
    POPF
    RET
ONLINE:                     ; раз в проход заводского цикла
    PUSH R22
    PUSH R24
    ORB R08,#40
    LDB R1C,4806
    CMPB R1C,R00
    JE TX_FREE
    LD R20,480A             ; сначала время отправки, потом таймер: между ними может пройти прерывание
    LD R22,R0A
    SUB R22,R20
    CMP R22,#LOST
    JNC TX_WAIT
    STB R00,4807            ; эхо кончилось; сюда же попадаем, если передача оборвалась
    STB R00,4806
    SJMP TX_FREE
TX_WAIT:
    CMPB R1C,#02
    JE NO_WORK
    SJMP TX_FREE
NO_WORK:
    LJMP EXIT
TX_FREE:
    LDB R1C,4813
    CMPB R1C,R00
    JE RX_CMD
    DECB R1C
    STB R1C,4813
    LJMP FRAME
RX_CMD:
    LDBZE R20,4805
    LDB R22,4804
    SUBB R22,R20
    ANDB R22,#7F            ; сколько байт ждёт
    JE NO_WORK
    LDB R1C,4800[R20]
    LDB R1D,#05
    CMPB R1C,#52
    JE HAVE_LEN
    CMPB R1C,#57
    JE HAVE_LEN
    DECB R1D
    CMPB R1C,#43
    JE HAVE_LEN
    CMPB R1C,#42
    JNE SKIP1
    CMPB R22,#05
    JNC RX_WAIT
    LDBZE R24,R20
    ADDB R24,#03
    ORB R24,#80
    LDB R1D,4800[R24]
    DECB R1D
    CMPB R1D,#20
    JC SKIP1
    ADDB R1D,#06
HAVE_LEN:
    CMPB R22,R1D
    JNC RX_WAIT
    LD R24,#4821
    CLRB R1E
CMD_COPY:
    LDB R1F,4800[R20]
    STB R1F,[R24]+
    XORB R1E,R1F
    INCB R20
    ORB R20,#80
    DJNZ R1D,CMD_COPY
    STB R20,4805
    CMPB R1E,R00
    JNE EXIT
    LJMP COMMAND
SKIP1:
    INCB R20
    ORB R20,#80
    STB R20,4805
    SJMP EXIT
RX_WAIT:                    ; команда не закончена: через 68 мс тишины забываем её
    LDB R1D,480C
    LDB R1E,R0B
    SUBB R1E,R1D
    CMPB R1E,#C8
    JNC EXIT
    LDB R1C,4804
    STB R1C,4805
EXIT:
    POP R24
    POP R22
EXIT3:
    POP R20
    POP R1E
    POP R1C
    CMP R18,#00FE
    JNE LB_RET
    LJMP loop_ret
LB_RET:
    RET
COMMAND:
    LD R20,4822             ; адрес либо выбор и число
    LDBZE R22,4824
    CMPB R1C,#43
    JE CMD_C
    CMPB R1C,#52
    JE CMD_R
    LD R24,#4825
    CMPB R1C,#42
    JE WRITE
    DEC R24
    LDB R22,#01
WRITE:
    CMP R20,#RAM68
    JNC DONE
    CMP R20,#WEND
    JH DONE
    ADD R1E,R20,R22
    DEC R1E
    CMP R1E,#WEND
    JH DONE
WRITE1:
    LDB R1C,[R24]+
    STB R1C,[R20]+
    DJNZ R22,WRITE1
    SJMP DONE
CMD_C:
    CMPB R20,#03
    JE CMD_FRAMES
    LDB R1C,4800            ; без исправного ОЗУ карты не переключаем
    CMPB R1C,#A5
    JNE DONE
    DECB R20
    XORB R20,#01            ; 1 -> 1, 2 -> 0; базы карт сменит SET_BASES на следующем проходе
    CMPB R20,#02
    JC DONE
    STB R20,4801
    SJMP DONE
CMD_FRAMES:
    STB R21,4813
DONE:
    LJMP EXIT
CMD_R:
    CMPB R22,R00
    JE DONE
    CMPB R22,#20
    JNH READ_N
    LDB R22,#20
READ_N:
    LCALL HEAD
    LDB R1C,#5B
    LCALL PUT
    CLRB R1E
    LDB R1C,R20
    LCALL PUT
    LDB R1C,R21
    LCALL PUT
    LDB R1C,R22
    LCALL PUT
READ1:
    LDB R1C,[R20]+
    LCALL PUT
    DJNZ R22,READ1
    SJMP SEND
FRAME:                      ; кадр телеметрии
    LCALL HEAD
    LDB R1C,#55
    LCALL PUT
    CLRB R1E
    LDB R1D,#17
    LD R20,#TELE
FRAME1:
    LD R22,[R20]+
    LDB R1C,[R22]
    LCALL PUT
    DJNZ R1D,FRAME1
SEND:
    LDB R1C,R1E
    LCALL PUT
    SUBB R24,#51            ; байт после первого
    STB R24,4807
    LD R20,#4851
    ST R20,4808
    LD R20,R0A
    ST R20,480A
    LDB R1C,#02
    STB R1C,4806
    LDB R07,#AA
    LJMP EXIT
HEAD:
    LD R24,#4850
    LDB R1C,#AA
PUT:
    STB R1C,[R24]+
    ADDB R1E,R1C
    RET
DIAG:                       ; заводская диагностика KW71, пока онлайн не включён
    PUSH R1C
    LDB R1C,4814
    CMPB R1C,#02
    JNE DIAG_END
    LCALL M_KW1
    LCALL M_KW2
DIAG_END:
    POP R1C
    RET
RELOC:                      ; указатели карт в копии ОЗУ
    LD R1C,#RDIR
    LD R20,#NPTR
RELOC1:
    LD R22,[R1C]
    SUB R22,#SHIFT
    ST R22,[R1C]+
    DEC R20
    JNE RELOC1
    LJMP BOOT_OK
LOOP_HOOK:
    LDB R0A,#1E
    LDB R0A,#E1
SET_BASES:                  ; базы карт: ОЗУ, если проверка прошла, иначе ПЗУ
    PUSH R1C
    PUSH R1E
    PUSH R20
    LDB R1C,4801
    CMPB R1C,#01
    JNE BASES_ROM
    LJMP BASES_RAM
BASES_ROM:
    LD R68,#ROM68
    LD R6A,#ROM6A
    LD R6C,#ROM6C
    LD R6E,#DIR
    LJMP LOOP
BASES_RAM:
    LD R68,#RAM68
    LD R6A,#RAM6A
    LD R6C,#RAM6C
    LD R6E,#RDIR
LOOP:                       ; развилка: онлайн или ожидание A5
    LDB R1E,4814
    CMPB R1E,#01
    JNE POLL_A5
    LJMP ONLINE
POLL_A5:                    ; порт в покое; A5 не ищем, если идёт KW71
    JBS RC7.0,POLL_EXIT
    JBS R08.6,POLL_EXIT
    LDB R1E,R11
    JBC R1E.6,POLL_EXIT
    LDB R1E,R07
    CMPB R1E,#A5
    JE ENTER
    ORB RA2,#40
POLL_EXIT:
    LJMP EXIT3
ENTER:
    LCALL PORT_INIT
    LDB R1C,#01
    STB R1C,4814
    STB R1C,4813            ; в ответ на A5 один кадр
    SJMP POLL_EXIT
