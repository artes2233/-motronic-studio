# Stock virtual fuel view
Application-only pure reducer. No arbitrary memory read, receiver access, or write. Feed only prequalified events from the trusted native worker bridge; do not expose these methods as an untrusted request API. Archives must never be promoted to STOCK_B25_NATIVE.

Use createStockFuelView() per UI session. Call start({run,epoch,slot,start,end}), observe(kind,sample), then finish({run,epoch,slot,end,source:'STOCK_B25_NATIVE'}). Call off() on power off, worker loss or gap, expired freshness lease, and disconnect. Start the next capture before rendering new values; it clears the old projection. All times are VM ticks.

* word44D8: {kind:'GUEST_W16',address:0x44d8,raw,tick}.
* byte4649: independent guest operand {kind:'GUEST_OPERAND_U8',address:0x4649,raw,tick}. Do not substitute a parameter inferred just from startup or working frame positions.
* receiver6040: prequalified virtual working {kind:'BOARD_WORKING_5',address:0x6040,bytes:[5 octets],tick:final data latch tick,ackTick,complete:true,ackVerified:true}. Requires actual board-model ACK evidence, not just a TX buffer or a physical claim.
All events carry source, run, epoch and slot. One qualified sample per channel; duplicates fail closed instead of overwriting. SAME_WINDOW_VALUE_MATCH only means ordered equal RAW values, not proof one event caused another. No coil measurement, physical pulse, or conversion to milliseconds.

Test: node stockFuelView.test.cjs (38 fixture assertions). No live Studio endpoint integration, no new VM/ECU execution, no Windows test.

## DOT50 replay limits
Read-only independent offline check of Motronic_405_DOT50_FullWord6040.zip SHA-256 d424a7b746db2ac52765d75a12bb410aaaf3d2b46e5434c531088be91185bdbb: 314/314 stock B25 working frames matched the two qualified byte strobes, reconstructed W44D8 and low/high/ACK order. Its ram4649 column is a memory sample at acknowledgment, not an independent fresh guest operand read. No archive file, raw trace, ROM or executable is included.
