"""Normal DME31 display overlay. No physical code, no new writes."""
from dataclasses import dataclass
from decimal import Decimal as D
import json
from pathlib import Path
from types import MappingProxyType
from dme31 import DME31, QUERY, Query, Value

META=json.loads(Path(__file__).with_name('normal_dme31.json').read_text())
NTC=tuple(META['ntc'])
DTO={
 'ignition_ae':('ZW',0x01,0xfe,0x00ae,2),
 'tps_adc2':('DKP_V',0x08,0xfb,2,2),
 'ubatt_adc3':('Ubatt',0x08,0xfb,3,2),
 'o2_adc6':('L_Sonde',0x08,0xfb,6,2),
 'iat_selector7':('Ansauglufttemp',0x08,0xfb,7,2),
 'ect_selector8':('Motortemperatur',0x08,0xfb,8,2),
 'speed_prg_candidate':('Geschwindigkeit',0x01,0xfe,0x0842,2),
}
FLAG_KEYS={'flags_b6_candidate':(0,0x00b6),'flags_9e_candidate':(1,0x009e),'flags_8cf_candidate':(2,0x08cf)}
NONLIVE=frozenset((*FLAG_KEYS,'speed_prg_candidate'))
LIVE=MappingProxyType({**QUERY,**{k:Query(cmd,addr,size,typ) for k,(_,cmd,typ,addr,size) in DTO.items() if k not in NONLIVE}})
@dataclass(frozen=True)
class Decoded:
    payload: bytes
    quality: tuple[str,...]
    values: MappingProxyType

def _raw(v):return Value(v,'count','stock-format raw value; physical quantity not measured')
def decode_payload(key,payload):
    p=bytes(payload)
    if key in FLAG_KEYS:
        if len(p)!=1:raise ValueError('expected one CMD01 FE data byte for this source')
        i,a=FLAG_KEYS[key]
        fields={f'raw_{a:04x}':_raw(p[0])}
        for row in META['bits']:
            if int(row['BYTE'])==i:
                bit=int((p[0]&int(row['MASK'],16))==int(row['VALUE'],16))
                fields[row['NAME']]=Value(bit,'bool','DIOLUM label; vehicle signal/polarity unverified')
        return Decoded(p,('PRG_ONLY','NO_NATIVE_ADDRESS_WITNESS','NON_ATOMIC'),MappingProxyType(fields))
    name,cmd,_typ,addr,n=DTO[key]
    if len(p)!=n:raise ValueError('wrong status payload length')
    row=META['matrix'][name]
    value=(int.from_bytes(p,'big') if row['ORD']=='HL' else p[0])
    if cmd==8 and value>1023:raise ValueError('ADC value outside verified raw10 range')
    out={'raw':_raw(value)}
    quality=['AUTHORED_DISPLAY_UNCALIBRATED']
    if key in NONLIVE:quality.extend(('PRG_ONLY','NO_NATIVE_ADDRESS_WITNESS'))
    else:quality.append('ARCHIVED_NATIVE_FRAME_SHAPE')
    if cmd==8 and value in (0,1023):quality.append('ADC_RAIL_NO_PHYSICAL_VALIDITY')
    if row['TYP']=='2':
        assert row['FAKT_A']=='T_NTC'
        scaled=NTC[value];quality.append('MUX_CHANNEL_SENSOR_ID_UNVERIFIED')
    else:scaled=D(value)*D(row['FAKT_A'])+D(row['FAKT_B'])
    out['display']=Value(scaled,row['EINH'],'DIOLUM DME31 display convention only; not a calibrated measurement')
    return Decoded(p,tuple(quality),MappingProxyType(out))

def decode_candidate_frame(key,wire,seq):
    """Exact published PRG read shape for offline analysis; this never queues TX."""
    if key not in NONLIVE:raise ValueError('candidate-only entry point')
    p=bytes(wire)
    expected=1 if key in FLAG_KEYS else 2
    if len(p)!=expected+4 or p[:3]!=bytes((expected+3,seq,0xfe)) or p[-1]!=3:
        raise ValueError('not the expected unmodified FE response')
    return decode_payload(key,p[3:-1])

class NormalDME31(DME31):
    queries=LIVE
    def decode(self,key,payload):
        if key in DTO:
            d=decode_payload(key,payload)
            # Preserve immutable Value shape. Quality flags are explicit values,
            # not substituted for transport freshness from observation().
            return dict(d.values,quality=Value('|'.join(d.quality).encode(),'flags','display provenance and bounds'))
        return super().decode(key,payload)
