#pragma once
// Include the unmodified, pinned core58.inc first. Passive host-only adapter.
#include <array>
#include <cstdint>
#include <string_view>
#include <utility>

namespace motronic405_f0fc {
inline constexpr std::string_view rom_sha = "57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822";
inline constexpr std::string_view mask_sha = "5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8";
inline constexpr std::string_view core_sha = "9b187a44bfdc9a9ef85ead280b9c55b713756470071bd056a277cbcff9e7c963";
inline constexpr std::string_view board_sha = "43dccd6ef6a438e6463002542cb2c17f35a0d325111331a8c3b0534151f07a9b";
inline constexpr std::string_view read_source = "NATIVE_EXECUTED_OPERAND_RECOVERY";
struct VerifiedDigests {std::string_view rom,mask,core,board;}; // from loader, never from UI/user profile label
struct ByteRead {
    u64 tick=0,step=0;
    u16 pc=0,address=0,geometry_num=0,geometry_den=1;
    u8 raw=0,row=0,col=0,pass=0;
    bool native_zero_outer_pass=false;
};
struct Call {
    u64 id=0,begin_tick=0,end_tick=0,begin_step=0,end_step=0;
    u64 descriptor_tick=0,pointer_tick=0,cd_read_tick=0,d2_read_tick=0,outer_mul_tick=0;
    u16 descriptor_address=0,pointer_address=0,table_address=0;
    u16 returned_q8=0,outer_num=0,outer_den=0,mul_pc=0,mul_left=0;
    u32 outer_product=0;
    u8 cd=0,d2=0,read_count=0;
    std::array<u16,2> row_q8{};
    std::array<ByteRead,6> reads{};
};
struct Before {
    u64 tick=0,step=0;
    u16 pc=0,sp=0,r1a=0,r48=0,r58=0,r5a=0;
    unsigned faults_reset=0,faults_watchdog=0;
    bool tracked=false;
};
class Probe {
    static constexpr std::array<u8,16> cd_axis{20,25,33,43,55,63,74,84,94,103,113,125,135,144,150,160};
    static constexpr std::array<u8,12> d2_axis{20,30,40,52,64,78,92,106,120,134,148,162};
    static constexpr u16 table=0xf0fc, body=0xf11c, end=0xf1dc;
    enum class Stage {idle,descriptor,pointer,cd,d2,row0_call,row0,row1_call,row1,multiply,finish};
    Stage stage_=Stage::idle;
    std::array<u8,192> rom_cells_{};
    Call call_{};
    bool armed_=false;
    u16 sp_=0;
    u8 row_start_[2]{};
    u64 next_id_=0,last_step_=0,last_tick_=0;
    unsigned interrupted_=0,rejected_=0;
    static u16 r(const mcs96_device& c, u16 known_reg) noexcept {
        // No machine read accessor, MMIO, or external/read-request API. Only fixed
        // register-frame slots are supplied by this compiled source.
        return u16(c.mem[known_reg] | u16(c.mem[known_reg+1])<<8);
    }
    static unsigned gcd(unsigned a,unsigned b) noexcept {
        while(b){auto v=a%b;a=b;b=v;} return a?a:1;
    }
    template<std::size_t N> static std::pair<unsigned,unsigned> weight(const std::array<u8,N>& a,
                                                                       u8 x,u8 knot) noexcept {
        if(x<=a.front())return {knot==0?1u:0u,1};
        if(x>=a.back())return {std::size_t(knot)==N-1?1u:0u,1};
        for(std::size_t i=0;i+1<N;++i){
            if(x<a[i+1]){
                const unsigned den=a[i+1]-a[i];
                if(i==knot) return {a[i+1]-x,den};
                if(i+1==knot) return {x-a[i],den};
                return {0,1};
            }
        }
        return {0,1};
    }
    template<std::size_t N> static bool encoded_axis(const mcs96_device& c,u16 start,u8 code,
                                                        const std::array<u8,N>& a) noexcept {
        if(c.mem[start]!=code || c.mem[start+1]!=N) return false;
        unsigned sum=256;
        for(std::size_t i=N;i>0;--i){
            sum-=c.mem[start+1+i]; if(sum!=a[i-1])return false;
        }
        return true;
    }
    bool fail() noexcept {stage_=Stage::idle;++rejected_;return false;}
    static bool edge(const Before& b,const mcs96_device& c,u16 next,unsigned ticks,u16 target_sp) noexcept {
        return c.PPC==b.pc && c.PC==next && c.cycles==b.tick+ticks && r(c,0x18)==target_sp;
    }
    bool row_valid(unsigned pass) const noexcept {
        const auto k=row_start_[pass];
        const unsigned n=call_.read_count-k;
        const auto& v=call_.reads;
        if(n==1) return v[k].pc==0x36f0;
        return n==3 && v[k].pc==0x36fc && v[k+1].pc==0x3703 &&
            (v[k+2].pc==0x3710||v[k+2].pc==0x3722) &&
            v[k+2].address==v[k+1].address && v[k+2].raw==v[k+1].raw &&
            v[k].row==v[k+1].row && unsigned(v[k].col)==unsigned(v[k+1].col)+1;
    }
    bool append(const Before& b,const mcs96_device& c,unsigned pass) noexcept {
        u16 next=0;u8 raw=0;
        switch(b.pc){
            case 0x36f0:next=0x36f3;raw=c.mem[0x49];break;
            case 0x36fc:next=0x3700;raw=c.mem[0x49];break;
            case 0x3703:next=0x3706;raw=u8(unsigned(b.r48>>8)-c.mem[0x49]);break;
            case 0x3710:next=0x3713;raw=c.mem[0x51];break;
            case 0x3722:next=0x3725;raw=u8(unsigned(c.mem[0x49])-(b.r48>>8));break;
            default:return false;
        }
        // All five byte ops keep the exact effective argument of any_r8 in OP1.
        // They read before next(6); require exactly that 12-model-tick retirement.
        const u16 address=c.OP1;
        if(call_.read_count==call_.reads.size() || !edge(b,c,next,12,u16(sp_-4)) ||
           address<body || address>=end || rom_cells_[address-body]!=raw) return fail();
        const auto off=unsigned(address-body);
        ByteRead v{};v.tick=b.tick;v.step=b.step;v.pc=b.pc;v.address=address;
        v.raw=raw;v.row=u8(off/12);v.col=u8(off%12);v.pass=u8(pass);
        call_.reads[call_.read_count++]=v;
        return false;
    }
    bool publish(Call& out) noexcept {
        for(unsigned i=0;i<call_.read_count;++i){
            auto& v=call_.reads[i];
            auto x=weight(cd_axis,call_.cd,v.row);
            auto y=weight(d2_axis,call_.d2,v.col);
            const unsigned n=x.first*y.first,d=x.second*y.second,g=gcd(n,d);
            v.geometry_num=u16(n/g);v.geometry_den=u16(d/g);
            v.native_zero_outer_pass=(v.pass==1 && call_.outer_num==0 && call_.outer_product==0);
        }
        out=call_;stage_=Stage::idle;return true;
    }
public:
    Probe(const mcs96_device& loaded,const VerifiedDigests& from_host) noexcept {
        armed_=(from_host.rom==rom_sha && from_host.mask==mask_sha && from_host.core==core_sha &&
                from_host.board==board_sha &&
                encoded_axis(loaded,table,0xcd,cd_axis) && encoded_axis(loaded,0xf10e,0xd2,d2_axis) &&
                r(loaded,0x8228)==0x2036 && r(loaded,0xf904)==table);
        if(armed_) for(unsigned i=0;i<rom_cells_.size();++i)rom_cells_[i]=loaded.mem[body+i];
    }
    bool armed() const noexcept {return armed_;}
    unsigned rejected() const noexcept {return rejected_;}
    unsigned interrupted_steps() const noexcept {return interrupted_;}
    void discard_incomplete() noexcept {stage_=Stage::idle;} // host may discard at own session boundary
    Before observe_before(const mcs96_device& c,u64 ordinal) const noexcept {
        Before b{};
        if(!armed_ || (stage_==Stage::idle && c.PC!=0x9a52))return b;
        b.tracked=true;b.tick=c.cycles;b.step=ordinal;b.pc=c.PC;b.sp=r(c,0x18);
        b.faults_reset=c.resets;b.faults_watchdog=c.wd_resets;
        if(b.pc==0x9a52)b.r1a=r(c,0x1a);
        if(b.pc==0x3703||b.pc==0x3722||b.pc==0x3691||b.pc==0x369c)b.r48=r(c,0x48);
        if(b.pc==0x3691||b.pc==0x369c){b.r58=r(c,0x58);b.r5a=r(c,0x5a);}
        return b;
    }
    bool observe_after(const Before& b,const mcs96_device& c,Call& complete) noexcept {
        if(!armed_)return false;
        if(!b.tracked)return stage_==Stage::idle?false:fail();
        if(stage_!=Stage::idle) {
            if(b.step!=last_step_+1 || b.tick!=last_tick_ || b.tick-call_.begin_tick>250000 ||
               b.step-call_.begin_step>4096 || c.resets!=b.faults_reset || c.wd_resets!=b.faults_watchdog) return fail();
            last_step_=b.step;last_tick_=c.cycles;
            if(c.PPC!=b.pc){++interrupted_;return false;} // intended PC was preempted; never emit it
        }
        if(b.pc==0x9a52 && b.r1a==0x8228 && edge(b,c,0x363d,26,u16(b.sp-2)) &&
           c.resets==b.faults_reset && c.wd_resets==b.faults_watchdog){
            if(stage_!=Stage::idle)return fail(); // don't guess reentrant association
            call_={}; call_.id=++next_id_; call_.begin_tick=b.tick; call_.begin_step=b.step;
            last_step_=b.step;last_tick_=c.cycles;sp_=b.sp;stage_=Stage::descriptor;return false;
        }
        if(stage_==Stage::idle)return false;
        const bool parent=b.sp==u16(sp_-2), child=b.sp==u16(sp_-4);
        if(stage_==Stage::descriptor && parent && b.pc==0x3640){
            if(!edge(b,c,0x3643,14,b.sp) || c.OP1!=0x8228 || r(c,0x48)!=0x2036)return fail();
            call_.descriptor_address=c.OP1;call_.descriptor_tick=b.tick;stage_=Stage::pointer;
        } else if(stage_==Stage::pointer && parent && b.pc==0x3657){
            if(!edge(b,c,0x365a,12,b.sp)||c.OP1!=0xf904||r(c,0x4c)!=table)return fail();
            call_.pointer_address=c.OP1;call_.pointer_tick=b.tick;call_.table_address=r(c,0x4c);stage_=Stage::cd;
        } else if((stage_==Stage::cd||stage_==Stage::d2)&&child&&b.pc==0x36a9){
            const bool cd=stage_==Stage::cd;
            if(!edge(b,c,0x36ac,12,b.sp)||c.OP1!=(cd?0xcd:0xd2))return fail();
            if(cd){call_.cd=c.mem[0x51];call_.cd_read_tick=b.tick;stage_=Stage::d2;}
            else{call_.d2=c.mem[0x51];call_.d2_read_tick=b.tick;stage_=Stage::row0_call;}
        } else if(parent&&((stage_==Stage::row0_call&&b.pc==0x367d)||
                          (stage_==Stage::row1_call&&b.pc==0x3688))){
            if(!edge(b,c,0x36e8,26,u16(sp_-4)))return fail();
            const bool second=b.pc==0x3688;
            row_start_[second]=call_.read_count;stage_=second?Stage::row1:Stage::row0;
        } else if(child&&(stage_==Stage::row0||stage_==Stage::row1)){
            const bool second=stage_==Stage::row1;
            if(b.pc==0x3725){
                if(!edge(b,c,second?0x368a:0x367f,24,u16(sp_-2))||!row_valid(second))return fail();
                call_.row_q8[second]=r(c,0x48);stage_=second?Stage::multiply:Stage::row1_call;
            } else if(b.pc==0x36f0||b.pc==0x36fc||b.pc==0x3703||b.pc==0x3710||b.pc==0x3722) {
                return append(b,c,second);
            }
        } else if(parent&&stage_==Stage::multiply&&(b.pc==0x3691||b.pc==0x369c)){
            if(!edge(b,c,b.pc==0x3691?0x3694:0x369f,50,b.sp)||!b.r5a || b.r58>b.r5a)
                return fail();
            call_.outer_num=b.r58;call_.outer_den=b.r5a;call_.mul_pc=b.pc;call_.mul_left=b.r48;
            call_.outer_mul_tick=b.tick;call_.outer_product=r(c,0x48)|(u32(r(c,0x4a))<<16);
            if(call_.outer_product!=u32(b.r48)*b.r58)return fail();
            stage_=Stage::finish;
        } else if(parent&&(b.pc==0x369b||b.pc==0x36a5) && c.PC==0x9a55){
            if(stage_!=Stage::finish || !edge(b,c,0x9a55,24,sp_) ||
               (b.pc==0x369b)!=(call_.mul_pc==0x3691))return fail();
            call_.returned_q8=r(c,0x48);call_.end_tick=c.cycles;call_.end_step=b.step;
            return publish(complete);
        }
        return false;
    }
};
} // namespace motronic405_f0fc
