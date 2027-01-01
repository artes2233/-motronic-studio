#pragma once
#include <array>
#include <cstdint>
#include <fstream>
#include <stdexcept>
#include <string>

namespace motronic::m43 {
// Physical chip image abstraction ONLY. File offsets are not CPU addresses.
// Board-specific decode, mask ROM and CPU wiring require separate evidence.
class Rom64 {
    std::array<std::uint8_t,65536> bytes_{};
public:
    explicit Rom64(const std::string& path) {
        std::ifstream in(path,std::ios::binary);
        if(!in) throw std::runtime_error("cannot open ROM");
        in.read(reinterpret_cast<char*>(bytes_.data()),bytes_.size());
        if(in.gcount()!=static_cast<std::streamsize>(bytes_.size()))
            throw std::runtime_error("M1.7.3 requires a complete 64 KiB image");
        if(in.peek()!=std::char_traits<char>::eof())
            throw std::runtime_error("oversized ROM");
        if(in.bad()) throw std::runtime_error("ROM read error");
    }
    static constexpr std::size_t size(){return 65536;}
    std::uint8_t at(std::size_t offset)const{return bytes_.at(offset);}
};
}
