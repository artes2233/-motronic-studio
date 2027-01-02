#include "trace.hpp"
int main(int argc,char** argv) try {
    if(argc!=3) throw std::runtime_error("usage: trace MS41|MS42|MS43 image.bin");
    const std::string name=argv[1];
    int family=name=="MS41"?41:name=="MS42"?42:name=="MS43"?43:0;
    if(!family) throw std::runtime_error("unknown target");
    std::ifstream file(argv[2],std::ios::binary|std::ios::ate);
    if (!file || file.tellg()!=(family==41?262144:524288)) throw std::runtime_error("requires full image");
    file.seekg(0);
    const trace::Bytes image{std::istreambuf_iterator<char>(file),{}};
    if (image.size()!=(family==41?262144:524288) ||
        std::all_of(image.begin(),image.begin()+32768,[](auto x){return x==0xff;}) ||
        std::all_of(image.begin(),image.begin()+32768,[](auto x){return x==0;}))
        throw std::runtime_error("short read or blank prefix");
    for (std::string mode:{"strict","ports","memory","ram8","ram16","adcLow","adcHigh","adcRamp","cold00","coldFF"}) {
        if (((mode=="cold00" || mode=="coldFF") && family!=41) ||
            ((mode=="ram16" || mode=="adcLow" || mode=="adcHigh" || mode=="adcRamp") && family!=43) ||
            (family==41 && (mode=="ports" || mode=="memory"))) continue;
        std::vector<unsigned> stimuli{0u,65535u};
        if (family==41 && mode=="cold00")
            for(unsigned i=0;i<16;i++) stimuli.push_back(1u<<i);
        for (unsigned pins:stimuli) {
            const auto a=trace::run(image,family,mode,pins);
            const auto b=trace::run(image,family,mode,pins);
            if (!(a==b)) throw std::runtime_error("different cold runs");
            std::cout<<name<<','<<mode<<','<<pins<<','<<trace::format(a)<<'\n';
        }
    }
    return 0;
} catch(const std::exception& e) {std::cerr<<e.what()<<'\n';return 1;}
