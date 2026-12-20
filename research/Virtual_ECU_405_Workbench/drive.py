HZ=8000000
START=20000000
STOP=START+HZ*30
# s, half slot duration, ADC0, ADC2, ADC3, MUX1
phases=[(0,3000,400,333,444,852),(5,2600,555,465,590,710),(10,2200,720,730,810,510),(15,2500,600,470,740,380),(20,3300,280,180,610,300),(25,3000,400,333,444,852)]
def generate(path):
    rows=[(0,'BOARD',0,32),(0,'P23',0,1)]
    rows.extend((0,'ADC',i,v) for i,v in enumerate([400,222,333,444,555,666,777,888]))
    for sec,step,a,b,c,d in phases:
        t=START+sec*HZ
        rows.extend([(t,'ADC',0,a),(t,'ADC',2,b),(t,'ADC',3,c),(t,'MUX',1,d)])
    t=180000;g=0
    while t<STOP+4000000:
        for k in range(1,121):
            idx=max(0,min(5,(t-START)//(5*HZ)))
            step=phases[idx][1]
            if idx:
                r=min(1,(t-START-phases[idx][0]*HZ)/HZ)
                step=round(step*r+phases[idx-1][1]*(1-r))
            t+=step
            if k<=116:rows.append((t,'HSI',1,k%2))
            if k==3 and g%2:rows.extend([(t,'P23',0,0),(t+7500,'P23',0,1)])
        g+=1
    path.write_text(''.join(f'{t};{k};{i};{v}\n' for t,k,i,v in sorted(rows,key=lambda x:x[0])))
