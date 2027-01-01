// Fixed, read-only observation of the idle comparison on one exact archived
// Bosch 520 SW6585 image. SHA-256 is used solely for image identity, not as a
// security protocol. No CPU state or engine controls are changed.
static string idle_observation_sha256(vector<u8> data) {
    static constexpr u32 K[64]={
        0x428a2f98u,0x71374491u,0xb5c0fbcfu,0xe9b5dba5u,0x3956c25bu,0x59f111f1u,0x923f82a4u,0xab1c5ed5u,
        0xd807aa98u,0x12835b01u,0x243185beu,0x550c7dc3u,0x72be5d74u,0x80deb1feu,0x9bdc06a7u,0xc19bf174u,
        0xe49b69c1u,0xefbe4786u,0x0fc19dc6u,0x240ca1ccu,0x2de92c6fu,0x4a7484aau,0x5cb0a9dcu,0x76f988dau,
        0x983e5152u,0xa831c66du,0xb00327c8u,0xbf597fc7u,0xc6e00bf3u,0xd5a79147u,0x06ca6351u,0x14292967u,
        0x27b70a85u,0x2e1b2138u,0x4d2c6dfcu,0x53380d13u,0x650a7354u,0x766a0abbu,0x81c2c92eu,0x92722c85u,
        0xa2bfe8a1u,0xa81a664bu,0xc24b8b70u,0xc76c51a3u,0xd192e819u,0xd6990624u,0xf40e3585u,0x106aa070u,
        0x19a4c116u,0x1e376c08u,0x2748774cu,0x34b0bcb5u,0x391c0cb3u,0x4ed8aa4au,0x5b9cca4fu,0x682e6ff3u,
        0x748f82eeu,0x78a5636fu,0x84c87814u,0x8cc70208u,0x90befffau,0xa4506cebu,0xbef9a3f7u,0xc67178f2u};
    array<u32,8> H={0x6a09e667u,0xbb67ae85u,0x3c6ef372u,0xa54ff53au,0x510e527fu,0x9b05688cu,0x1f83d9abu,0x5be0cd19u};
    const u64 bits=static_cast<u64>(data.size())*8;
    data.push_back(0x80);
    while(data.size()%64!=56)data.push_back(0);
    for(int i=7;i>=0;--i)data.push_back(static_cast<u8>(bits>>(8*i)));
    auto rot=[](u32 v,unsigned n){return (v>>n)|(v<<(32-n));};
    for(size_t pos=0;pos<data.size();pos+=64){
        u32 W[64];
        for(unsigned i=0;i<16;i++){
            unsigned j=4*i;
            W[i]=(u32(data[pos+j])<<24)|(u32(data[pos+j+1])<<16)|(u32(data[pos+j+2])<<8)|u32(data[pos+j+3]);
        }
        for(unsigned i=16;i<64;i++){
            u32 a=W[i-15],b=W[i-2];
            W[i]=W[i-16]+(rot(a,7)^rot(a,18)^(a>>3))+W[i-7]+(rot(b,17)^rot(b,19)^(b>>10));
        }
        auto V=H;
        for(unsigned i=0;i<64;i++){
            u32 a=V[0],b=V[1],c=V[2],e=V[4],f=V[5],g=V[6];
            u32 t1=V[7]+(rot(e,6)^rot(e,11)^rot(e,25))+((e&f)^(~e&g))+K[i]+W[i];
            u32 t2=(rot(a,2)^rot(a,13)^rot(a,22))+((a&b)^(a&c)^(b&c));
            V={t1+t2,a,b,c,V[3]+t1,e,f,g};
        }
        for(unsigned i=0;i<8;i++) H[i]+=V[i];
    }
    vector<u8> out;out.reserve(32);
    for(u32 v:H) for(int i=3;i>=0;--i)out.push_back(static_cast<u8>(v>>(8*i)));
    return to_hex(out);
}
struct QualifiedIdleTarget520 {
    bool exact=false;
    int rpm=0;
    void configure(const vector<u8>& rom,const vector<u8>& reference,const vector<u8>& mask,const string& profile){
        // Both the executable ROM and static reference must be the exact
        // known archive; altered calibration / other SW / mask is excluded.
        exact=profile=="m40b18,42d0,5ba0,4720,48c8,17h" && rom==reference &&
            idle_observation_sha256(rom)=="9a5a6983dbc9c73b471989e8a9e1f14b35801671b208c300799912d793e8e406" &&
            idle_observation_sha256(mask)=="7091b4dea15a6c35b52609a3ac5db0f4f8196629f0bd2cd388b112c7e2396e62";
        rpm=0;
    }
    void beginSlot(){rpm=0;}
    void invalidate(){exact=false;rpm=0;}
    // At this executed comparison, R2F is the effective request, R3C
    // is fine actual speed. Elsewhere these bytes are reused as scratch.
    void observe(const Cpu51& c){
        if(!exact||c.pc!=0x6cc7)return;
        rpm=(c.ram[0x28]&0x20) && c.ram[0x3b] ? c.ram[0x2f]*10 : 0;
    }
};
