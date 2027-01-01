#include "m173_661_address_latch.hpp"
#include <cassert>
#include <iostream>

int main() {
    m173_661::S702AddressLatch l;
    assert(!l.address13(0));
    l.observe(false, 0x56); // no witnessed rising/high address phase
    assert(!l.latchedLowAddress());
    for (unsigned a=0; a<65536; ++a) {
        const auto high=static_cast<uint8_t>(a>>8);
        const auto low=static_cast<uint8_t>(a);
        l.observe(true, low);
        assert(!l.latchedLowAddress());
        l.observe(false, low);
        assert(l.latchedLowAddress()==low);
        assert(l.address13(high)==(a & 0x1fff));
        l.observe(false, static_cast<uint8_t>(low^0xff)); // data phase
        assert(l.latchedLowAddress()==low);
        assert(!l.address13(std::nullopt));
    }
    l.observe(true, 0x21);
    l.observe(false, std::nullopt);
    assert(!l.latchedLowAddress());
    l.observe(false, 0x22);
    assert(!l.latchedLowAddress());
    l.observe(true, 0x22);
    l.observe(false, 0x22);
    assert(l.latchedLowAddress()==0x22);
    l.observe(std::nullopt, 0x44);
    assert(!l.latchedLowAddress());
    l.observe(false, 0x44);
    assert(!l.latchedLowAddress());
    l.observe(true, 0x44);
    l.observe(false, 0x44);
    l.invalidate();
    assert(!l.latchedLowAddress());
    std::cout<<"PASS 65536 logical ALE/data phases; unknown samples fail closed; no CE1, no S702 configuration, no CPU integration\n";
}
