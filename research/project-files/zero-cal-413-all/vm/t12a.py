def coil(e):
    c=[x.split(':') for x in e('coil 60').split()]
    d=[(float(x[1])%120) for x in c if int(x[3])==0]
    on={};dw=[]
    for x in c:
        if x[3]!='0': on[x[2]]=int(x[0])
        elif x[2] in on: dw.append(int(x[0])-on[x[2]])
    return round(sum(d)/max(len(d),1),2),round(sum(dw)/max(len(dw),1))
