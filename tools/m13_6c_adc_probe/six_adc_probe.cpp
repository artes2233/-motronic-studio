// Closed component observation for 19 exact public archive images.
// Only ordinary ADC acquisition code in their external EPROM is executed.
// No reset program, internal mask, unknown external read, engine, transport or write command.
#include <algorithm>
#include <array>
#include <cassert>
#include <cmath>
#include <cstdint>
#include <cstdlib>
#include <fstream>
#include <functional>
#include <iomanip>
#include <iostream>
#include <limits>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>
using namespace std;
using u8=uint8_t;using u16=uint16_t;using u32=uint32_t;using u64=uint64_t;
static string to_hex(const vector<u8>& data){ostringstream s;for(auto b:data)s<<hex<<setw(2)<<setfill('0')<<unsigned(b);return s.str();}
#include "../worker12/core51.inc"
#include "../worker12/m17_idle_observation.inc" // existing SHA-256 helper; the 520 observer is not used

struct Image {const char* sha;bool internalAdc;};
static const Image Exact[]={
    {"02f3832d89e780c97d0e58de98da9500c5f545738dd262e4de8f78f39c9bb51f",true},
    {"7dce252898b752221e19e9a6d2fb89c3ac8ece3406cafc812c8c3d9b5c11a539",true},
    {"e2c502bd661fddcf5f2cfd2a3752cc7bbf773d54f76582d7ff9c4b824affacaf",true},
    {"349a0feac9db8610e6ccc6dad7ca6656a7e4202b39b4491aaed6de8ce29100db",true},
    {"82bb95e768dccae4f7f20f96b6aad246026e957472451b117d903fcec7920ccc",true},
    {"1b1fb05347e265cf5f623244e47fa9d29655f7ac6b5526ef9bcd3f60b6a3cea4",true},
    {"b0002fb2014120bb29c9c01ad83a5648af9c3d7c52b98e3eb707634a1f6bb633",true},
    {"213c67461ae168ba58296b98373ba2a64dd971b14de3610562741e865e060b4f",true},
    {"c3ad1120c67aa14e98c1f5af89e2596dff67955ea742717165e9fd424f3b3444",true},
    {"a93e862ae5c4aa627dbc47a669c725157dc3f5cc3dcfd49beae5be7efed80fff",false},
    {"d37f97d7298954f895544173f4784d42b2b89db4076ad22fe0bac161b4c0fb60",false},
    {"c635bf97e6030f5d6339ec6e7f4e7c6dc35569c258f903e7f1c2d34e19550a00",false},
    {"085fb67f854433f11a14c60c8480503dbb37efcf4e7977531631f66c85089440",false},
    {"51c577c9ab86a2302c90dad8548d22c53807baa273646e35314c524fd3691000",false},
    {"93dceec0c3bd4eddaaaa3c751445f1b8ea288a411515ff86afcd9d5df754fe6f",false},
    {"b4abde414ad0122e8428c5cd8261ec995d754a2656bcac26ed04fe525c4a8cc0",false},
    {"a7cf7186c0c4775b09a0b6914ebd51bf863fb7d6d396bb733517d41f29001e8d",false},
    {"da9695cfc8323e275397621b3c6e8ffd54008798be0fa5efb5ec45e1f70017f2",false},
    {"d3aac28f486366dc8b177eada469d5240f7669cf4d05cec1107e2b8aeebbbefe",false},
};
static void check(bool pass,const char* message){if(!pass)throw runtime_error(message);}
static vector<u8> read(const string& path){ifstream f(path,ios::binary);check(bool(f),"open");vector<u8> d((istreambuf_iterator<char>(f)),{});check(d.size()==0x8000,"image_size");return d;}
static u16 word(const vector<u8>& d,size_t a){return u16(d.at(a)<<8|d.at(a+1));}
static bool bytes(const vector<u8>& d,size_t a,const vector<u8>& want){return a+want.size()<=d.size()&&equal(want.begin(),want.end(),d.begin()+a);}
struct Program {u16 scan,stop,helper,end;bool internalAdc;};
static Program locate(const vector<u8>& d,bool internalAdc){
    const vector<u8> prefix={0x85,0x38,0x2e,0x85,0x37,0x2f,0x90,0xbe,0x01,0x78,0x36,0x7b,0x04,0x12};
    vector<u16> found;for(size_t a=0x2000;a+32<d.size();++a)if(bytes(d,a,prefix))found.push_back(u16(a));
    check(found.size()==1,"unique_adc_scan");const u16 a=found[0],h=word(d,a+14);
    check(bytes(d,a+16,{0xf6,0x08,0x05,0x82,0xdb,0xf7}),"adc_scan_shape");
    if(internalAdc)check(bytes(d,a+22,{0x90,0xbe,0x05,0x78,0x3a,0x12})
          &&word(d,a+28)==h&&d[a+30]==0xf6&&d[a+31]==0x12,"adc_channel5_shape");
    else check(bytes(d,a+22,{0x12,0x20,0xe5}),"external_adc_scan_boundary");
    const vector<u8> helper=internalAdc?
        vector<u8>{0xd2,0x2a,0x74,0xf8,0x55,0xd8,0x45,0x82,0xf5,0xd8,0x75,0xda,0x00,0x20,0xdc,0xfd,0xe5,0xd9,0x30,0x2a,0xeb,0x60,0x01,0x14,0x22}:
        vector<u8>{0xd2,0x2a,0xe0,0x7a,0x46,0xe0,0xda,0xfe,0xe0,0x30,0x2a,0xf4,0x22};
    check(h>=0x2000&&bytes(d,h,helper),"adc_helper_shape");
    return {a,u16(a+(internalAdc?31:22)),h,u16(h+helper.size()),internalAdc};
}
using Five=array<u8,5>;
struct Result{Five raw{};u64 cycles=0;unsigned instructions=0,conversions=0;bool blocked=false;u16 address=0;};
static Result run(const vector<u8>& image,const Program& p,const Five& input){
    Cpu51 c;
    // Only actual external EPROM at its directly addressed image offsets.
    // No candidate mask is installed. The alternate bank is not needed.
    copy(image.begin()+0x2000,image.end(),c.code.begin()+0x2000);
    c.reset();c.timed_adc=true;c.standard_timer01=true;c.pc=p.scan;
    c.ram[0x37]=0xd1;c.ram[0x38]=0xe2; // previous RAW samples are preserved by the native code
    vector<unsigned> channels;
    c.onAdcSource=[&](unsigned ch,u8 dapr){
        check(p.internalAdc&&ch>=1&&ch<=5&&dapr==0,"unexpected_ADC_request");
        channels.push_back(ch);return input[ch-1];
    };
    // There is no fallback input. Any external, serial, or output access is a bug.
    c.onIn=[](u16)->u8{throw runtime_error("unexpected_external_read");};
    c.onOut=[](u16,u8){throw runtime_error("unexpected_external_write");};
    c.onRamRead=[](u16)->u8{throw runtime_error("unexpected_RAM_read");};
    c.onRamWrite=[](u16,u8){throw runtime_error("unexpected_RAM_write");};
    c.onPin=[](int,bool){throw runtime_error("unexpected_pin_transition");};
    c.onSerial=[](u8){throw runtime_error("unexpected_serial_write");};
    c.onSerialRead=[]()->u8{throw runtime_error("unexpected_serial_read");};
    Result r;
    while(c.pc!=p.stop){
        // M1.1 external ADC response/model is unqualified; stop BEFORE MOVX.
        if(!p.internalAdc&&c.pc==u16(p.helper+2)){
            check(c.code[c.pc]==0xe0&&c.dptr()==0xbe01,"external_ADC_boundary");
            r.blocked=true;r.address=c.dptr();break;
        }
        check((c.pc>=p.scan&&c.pc<p.stop)||(c.pc>=p.helper&&c.pc<p.end),"outside_closed_ADC_component");
        check(r.instructions++<400,"instruction_budget");
        c.step();check(!c.bad,"invalid_instruction");
    }
    r.cycles=c.now;r.conversions=unsigned(c.adc_completed);
    copy_n(c.ram.begin()+0x36,5,r.raw.begin());
    check(c.ram[0x2f]==0xd1&&c.ram[0x2e]==0xe2,"previous_samples_not_preserved");
    if(p.internalAdc){
        check(!r.blocked&&c.pc==p.stop&&c.sfr[Cpu51::SP]==7,"ADC_scan_did_not_finish");
        check(channels==vector<unsigned>{1,2,3,4,5}&&r.conversions==5,"ordinary_ADC_sequence");
        check(!c.adc_pending&&!c.adc_remaining&&!(c.sfr[Cpu51::ADCON]&0x10),"ADC_incomplete");
        for(unsigned i=0;i<5;++i)
            // The exact ROM decrements a nonzero result, and retains zero.
            check(r.raw[i]==(input[i]?input[i]-1:0),"RAW_ADC_transform_mismatch");
    }else check(r.blocked&&channels.empty()&&r.conversions==0,"external_response_must_not_be_fabricated");
    return r;
}
static string rawhex(const Five& a){return to_hex(vector<u8>(a.begin(),a.end()));}
int main(int argc,char** argv){
 try{
    check(argc==2,"usage: six_adc_probe <exact_archive.bin>");
    const auto image=read(argv[1]);const auto sha=idle_observation_sha256(image);
    const auto e=find_if(begin(Exact),end(Exact),[&](const Image& x){return sha==x.sha;});
    check(e!=end(Exact),"unqualified_image");
    const auto p=locate(image,e->internalAdc);const Five baseline={0,1,64,128,255};
    auto first=run(image,p,baseline);
    cout<<"sha="<<sha<<" family="<<(e->internalAdc?"M1.3":"M1.1")
        <<" scan="<<hex<<p.scan<<" stop="<<p.stop<<" helper="<<p.helper<<dec;
    if(!e->internalAdc){
        cout<<" status=BLOCKED_EXTERNAL_ADC address="<<hex<<first.address<<dec
            <<" steps="<<first.instructions<<" cycles="<<first.cycles<<" conversions=0"
            <<" ENGINE=NOT_RUN MASK=NOT_USED\n";return 0;
    }
    u64 cyclesMin=first.cycles,cyclesMax=first.cycles,conversions=first.conversions;
    unsigned stepsMin=first.instructions,stepsMax=first.instructions,cases=1;
    for(unsigned channel=0;channel<5;++channel){
        for(unsigned x=0;x<256;++x){
            auto input=baseline;input[channel]=u8(x);auto r=run(image,p,input);
            ++cases;conversions+=r.conversions;cyclesMin=min(cyclesMin,r.cycles);cyclesMax=max(cyclesMax,r.cycles);
            stepsMin=min(stepsMin,r.instructions);stepsMax=max(stepsMax,r.instructions);
            for(unsigned k=0;k<5;++k)if(k!=channel)check(r.raw[k]==first.raw[k],"mixed_ADC_channels");
        }
        const auto after=run(image,p,baseline);++cases;conversions+=after.conversions;
        check(after.raw==first.raw,"ADC_baseline_return");
    }
    cout<<" status=RAW_ADC_COMPONENT_PASS cases="<<cases<<" conversions="<<conversions
        <<" sample_in="<<rawhex(baseline)<<" sample_out="<<rawhex(first.raw)
        <<" steps_min="<<stepsMin<<" steps_max="<<stepsMax<<" cycles_min="<<cyclesMin<<" cycles_max="<<cyclesMax
        <<" ENGINE=NOT_RUN MASK=NOT_USED\n";
    return 0;
 }catch(const exception& e){cerr<<"ERR "<<e.what()<<'\n';return 2;}
}

