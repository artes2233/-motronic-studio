#pragma once
#include <cmath>
#include <cstdint>
#include <stdexcept>
namespace motronic::m43 {
// Functional ideal 8-bit conversion, C515 not C515A. Reference programming
// follows the Siemens 80(C)515 manual table 7-7. Board analog gains, offset,
// filter and reference accuracy are separate properties.
inline std::uint8_t adc515Ideal(double vin,std::uint8_t dapr,double refLow=0,double refHigh=5){
    if(!std::isfinite(vin)||!std::isfinite(refLow)||!std::isfinite(refHigh)||refHigh<=refLow)
        throw std::invalid_argument("ADC reference");
    const unsigned low=dapr&15,high=dapr>>4;
    if(low>12||(high!=0&&high<4))throw std::invalid_argument("unavailable DAPR range");
    const double range=refHigh-refLow;
    const double vmin=refLow+range*low/16.0,vmax=high?refLow+range*high/16.0:refHigh;
    if(vmax-vmin<1)throw std::invalid_argument("ADC active range below 1 V");
    if(vin<=vmin)return 0;
    if(vin>=vmax)return 255;
    return static_cast<std::uint8_t>(std::floor((vin-vmin)*256/(vmax-vmin)));
}
}
