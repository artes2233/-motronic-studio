// Independent C167CR ADC contract. Infineon User Manual V3.1 chapter 17,
// Data Sheet V3.3 tables 13/14. No ECU wiring, real I/O or native CPU hook.
#pragma once
#include <array>
#include <cstdint>
#include <limits>
#include <optional>
#include <stdexcept>

namespace me72_adc {
constexpr std::uint16_t ADST=0x0080, ADBSY=0x0100, ADWR=0x0200;
constexpr std::uint16_t CONFIG=0xf23f;
constexpr std::uint16_t ADCON_ADDR=0xffa0, ADDAT_ADDR=0xfea0;

struct Timing {
    unsigned divider, sample_clocks, complete_clocks;
};
inline Timing timing(std::uint16_t config, unsigned cpu_hz) {
    constexpr unsigned divs[]={4,2,16,8}, samples[]={8,16,32,64};
    const auto div=divs[(config>>14)&3], samp=samples[(config>>12)&3];
    // fBC 0.5..6.25 MHz under Table 13, exact integer bounds.
    if(cpu_hz<500000u*div || cpu_hz>6250000u*div || cpu_hz>33000000u)
        throw std::invalid_argument("ADCTC/CPU clock outside C167CR model range");
    return {div,samp*div,(samp+40)*div+2};
}
struct Rails {
    // Explicit, illustrative analog fixture supply (not measured ECU rails).
    std::int32_t vdd_uv, ref_uv, ground_uv;
    void validate() const {
        if(vdd_uv<4500000 || vdd_uv>5500000 || ref_uv<4000000 ||
           ref_uv>vdd_uv+100000 || ground_uv < -100000 || ground_uv>200000 ||
           ref_uv<=ground_uv)
            throw std::invalid_argument("analog reference rails outside model range");
    }
    // Ideal uniform bins, not electrical error, source impedance or calibration.
    std::optional<std::uint16_t> code(std::optional<std::int32_t> input_uv) const {
        if(!input_uv || *input_uv<ground_uv || *input_uv>ref_uv)return std::nullopt;
        const auto raw=std::uint64_t(*input_uv-ground_uv)*1024u/std::uint64_t(ref_uv-ground_uv);
        return static_cast<std::uint16_t>(raw>1023u?1023u:raw);
    }
};
struct Result {
    unsigned channel;
    std::uint16_t code;
    std::uint64_t sampled_clock, completed_clock;
    std::uint16_t word() const {return static_cast<std::uint16_t>((channel<<12)|code);}
};
enum class Stage {Idle, Sampling, Converting, WaitForRead, InputUnavailable};

class Adc {
    unsigned cpu_hz_;
    Rails rails_;
    std::array<std::optional<std::int32_t>,16> inputs_{};
    std::uint16_t config_=0;
    bool start_=false;
    Stage stage_=Stage::Idle;
    unsigned channel_=0;
    std::uint64_t clock_=0, sample_clock_=0, finish_clock_=0;
    std::optional<std::uint16_t> held_;
    std::optional<Result> reg_,pending_;
    bool unread_=false, conversion_irq_=false, overrun_irq_=false;
    std::uint64_t publications_=0, overruns_=0;

    bool converting() const {return stage_==Stage::Sampling || stage_==Stage::Converting;}
    unsigned mode() const {return (config_>>4)&3;}
    void begin(unsigned ch) {
        const auto t=timing(config_,cpu_hz_);
        if(clock_>std::numeric_limits<std::uint64_t>::max()-t.complete_clocks)
            throw std::overflow_error("model clock overflow");
        channel_=ch;
        held_.reset();
        sample_clock_=clock_+t.sample_clocks;
        finish_clock_=clock_+t.complete_clocks;
        stage_=Stage::Sampling;
    }
    void publish(Result value) {
        if(unread_){overrun_irq_=true;++overruns_;}
        reg_=value;
        unread_=true;
        conversion_irq_=true;
        ++publications_;
    }
    void after_result() {
        // Auto-scan descends to channel 0 even after software clears ADST.
        if((mode()&2) && channel_>0){begin(channel_-1);return;}
        if((mode()&1) && start_){begin(config_&15);return;}
        start_=false;
        stage_=Stage::Idle;
    }
    void finish() {
        Result value{channel_,held_.value(),sample_clock_,finish_clock_};
        if(unread_ && (config_&ADWR)){
            pending_=value;
            stage_=Stage::WaitForRead;
            return;
        }
        publish(value);
        after_result();
    }
public:
    explicit Adc(unsigned cpu_hz,Rails rails):cpu_hz_(cpu_hz),rails_(rails) {
        if(cpu_hz_<1000000u || cpu_hz_>33000000u)
            throw std::invalid_argument("explicit valid CPU clock required");
        rails_.validate();
    }
    void set_input(unsigned channel,std::optional<std::int32_t> input_uv) {
        if(channel>=inputs_.size())throw std::invalid_argument("AN channel out of range");
        inputs_[channel]=input_uv;
    }
    // ADBSY is read-only. Injection/unknown bit behavior and live config field
    // changes are not part of this subset, explicitly rejected rather than guessed.
    void write_adcon(std::uint16_t value) {
        if(value&std::uint16_t(~(CONFIG|ADST|ADBSY)))
            throw std::invalid_argument("unsupported ADCON reserved/injection bits");
        const auto cfg=std::uint16_t(value&CONFIG);
        const bool start=(value&ADST)!=0;
        (void)timing(cfg,cpu_hz_);
        if(stage_==Stage::InputUnavailable)
            throw std::logic_error("model input unavailable; new component run required");
        if(busy() && cfg!=config_ && !(converting() && start && !start_))
            throw std::logic_error("live ADC config changes outside qualified subset");
        if(start && !start_) {
            if(stage_==Stage::WaitForRead)
                throw std::logic_error("restart while result buffered outside qualified subset");
            config_=cfg;
            start_=true;
            begin(config_&15);
        }else{
            config_=cfg;
            start_=start;
        }
    }
    void advance(std::uint64_t clocks) {
        if(clocks>1000000u || clock_>std::numeric_limits<std::uint64_t>::max()-clocks)
            throw std::invalid_argument("bounded model clock step required");
        if(stage_==Stage::InputUnavailable)
            throw std::logic_error("model input unavailable");
        const auto target=clock_+clocks;
        while(converting()) {
            const auto at=stage_==Stage::Sampling?sample_clock_:finish_clock_;
            if(at>target)break;
            clock_=at;
            if(stage_==Stage::Sampling){
                held_=rails_.code(inputs_[channel_]);
                if(!held_){
                    // Stop the *model* at first missing/out-of-domain observation.
                    // No claim this is hardware error behavior or DME failsafe.
                    stage_=Stage::InputUnavailable;
                    return;
                }
                stage_=Stage::Converting;
            }else finish();
        }
        clock_=target;
    }
    bool busy() const {return converting() || stage_==Stage::WaitForRead;}
    std::uint16_t adcon() const {return config_|(start_?ADST:0)|(busy()?ADBSY:0);}
    // Hardware result register retains its word until another publication.
    // Use read_fresh() for provenance; never infer freshness from word==0.
    std::uint16_t peek_addat_word() const {return reg_?reg_->word():0;}
    std::optional<Result> read_fresh() {
        if(!unread_)return std::nullopt;
        const auto out=reg_;
        unread_=false;
        if(stage_==Stage::WaitForRead){
            publish(pending_.value());
            pending_.reset();
            after_result();
        }
        return out;
    }
    Stage stage() const {return stage_;}
    std::optional<std::uint64_t> next_deadline() const {
        if(stage_==Stage::Sampling)return sample_clock_;
        if(stage_==Stage::Converting)return finish_clock_;
        return std::nullopt;
    }
    bool adcir() const {return conversion_irq_;}
    bool adeir() const {return overrun_irq_;}
    void clear_requests(){conversion_irq_=overrun_irq_=false;}
    bool has_unread() const {return unread_;}
    std::uint64_t clock() const{return clock_;}
    std::uint64_t publications() const{return publications_;}
    std::uint64_t overruns() const{return overruns_;}
    unsigned active_channel() const{return channel_;}
};
} // namespace me72_adc
