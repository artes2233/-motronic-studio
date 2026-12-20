from bench import *
from drive import *
import json
def capture():
    rows,wire,end=run(long=True)
    assert len(rows)==120 and len({x[3] for x in rows})==6
    assert [w[1] for w in wire[:3]]==[0x55,0,0x81]
    assert bytes(w[1] for w in wire[6:16])==b'5040021620'
    blocks=[i for i,x in enumerate(wire) if x[3]>3200]
    assert len(blocks)==121 and sum(wire[blocks[-1]][::3])==STOP
    out=[]
    for n,r in enumerate(rows):
        start,stop=blocks[n:n+2]
        t=wire[start][0]+wire[start][3]
        assert t==START+n*2000000 and t<r[1]<t+2000000
        request=bytes(x[2] for x in wire[start:stop-5])
        response=bytes(x[1] for x in wire[stop-5:stop+1])
        assert request[1]==2*n+2 and request[0]+1==len(request) and request[-1]==3
        assert response==bytes([5,2*n+3,254 if request[2]==1 else 251])+bytes.fromhex(r[4])+b'\x03'
        assert all(wire[start+1+i][1]==255-b for i,b in enumerate(request[:-1]))
        assert all(wire[stop-5+i][2]==255-b for i,b in enumerate(response[:-1]))
        phase=phases[n//20]
        x={1:phase[5],2:phase[2],3:phase[3],4:phase[4]}.get(n%6)
        out.append([r[0],(t-START)/HZ,(r[1]-START)/HZ,t,r[1],r[2],r[3],request.hex(' '),response.hex(' '),r[5],r[6],r[7],x,None if x is None else r[5]-x])
    return dict(rows=out,wire=wire,end=end,inputs=phases,hz=HZ,start=START,stop=STOP,sha256=pins,prg=META['sha256'])
if __name__=='__main__':
    z=capture()
    assert z==capture()
    folder=ROOT/'evidence';folder.mkdir(exist_ok=True)
    (folder/'run30.json').write_text(json.dumps(z))
    def save(name,header,rows):
        with (folder/name).open('w',newline='') as f:
            w=csv.writer(f,delimiter=';');w.writerow(header.split());w.writerows(rows)
    save('diagnostic30.csv','source request_s response_s request_tick response_tick seq job request_hex response_hex raw display unit input_at_request delta_raw',z['rows'])
    save('wire30.csv','ecu_byte_end_tick ecu_byte_decimal client_byte_decimal_or_minus1 delay_ticks',z['wire'])
    save('inputs30.csv','second half_slot_target_ticks ADC0 ADC2 ADC3 MUX1',phases)
    print('Two identical runs. F6, schedule, sequence, ACK, payloads PASS. Close:',z['end'])
    for i in range(6):
        a=z['rows'][i::6]
        print(a[0][6],len(a),sorted({float(x[10]) for x in a}),sum(x[13]==0 for x in a),'exact raw matches')
        print([(x[1],x[9],x[12]) for x in a if x[13]])
