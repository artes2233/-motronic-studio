// Bounded diagnostic execution of the ordinary reset prefix only.
// Neither this entry point nor the prefix admits arbitrary code execution,
// external device effects, engine commands, memory access commands, or I/O.
// It deliberately excludes the first external write and every subsequent path.
namespace late_m173_reset {
using Board=motronic::m43::Board;
using Q=motronic::m43::board661::QualifiedCpu535;
struct OrdinaryInstruction { u16 pc, next; unsigned length; };
// Independently verified common ordinary reset path of the three known
// stock originals. Only the internal CPU initialization is included.
// The final successor is intentionally never executed.
static constexpr array<OrdinaryInstruction,12> ordinary{{
    {0x0000,0x0073,3},{0x0073,0x0075,2},{0x0075,0x0077,2},
    {0x0077,0x0079,2},{0x0079,0x007b,2},
    {0x007b,0x20e0,3},{0x20e0,0x6600,3},
    {0x6600,0x6602,2},{0x6602,0x6604,2},{0x6604,0x6607,3},
    {0x6607,0x660a,3},{0x660a,0x660c,2}
}};
static int run(const string& romPath,const string& maskPath,const string& board,
               const string& referencePath) {
    try {
        if(board!="660"&&board!="661")throw runtime_error("explicit board is required");
        const auto mask=load_file(maskPath,8192);
        if(f17::idle_observation_sha256(mask)!="7091b4dea15a6c35b52609a3ac5db0f4f8196629f0bd2cd388b112c7e2396e62")
            throw runtime_error("unqualified mask identity");
        const auto image=load_file(romPath,65536);
        const auto code=motronic::m43::cpu::assemble(image,mask);
        const auto imageSha=f17::idle_observation_sha256(image);
        bool externalEqual=false;
        if(!referencePath.empty()){
            const auto reference=load_file(referencePath,65536);
            const auto id=late_m173::identify(reference);
            if(!id||board!=id->board)throw runtime_error("unqualified stock reference or wrong board");
            (void)motronic::m43::cpu::assemble(reference,mask);
            externalEqual=true;
            // Require byte-for-byte agreement of all executable external
            // instructions in the bounded list before leaving the stock mask.
            for(size_t i=6;i<ordinary.size();++i){
                const auto r=ordinary[i];
                if(!equal(code.begin()+r.pc,code.begin()+r.pc+r.length,reference.begin()+r.pc)){
                    externalEqual=false;break;
                }
            }
        }
        const size_t count=externalEqual?ordinary.size():5;
        auto q=make_unique<Q>(board=="660"?Board::M173_660:Board::M173_661,
                              code,motronic::m43::PlantInputs{},false);
        for(size_t i=0;i<count;++i){
            const auto r=ordinary[i];
            // No arbitrary jump, fetched-code range, expanding instruction
            // budget, or externally supplied PC. Compare before every step.
            if(q->cpuState().pc!=r.pc||!q->step()||q->cpuState().pc!=r.next||
               q->halted()!=Q::Halt::Ready||q->adcSamples()!=0)
                throw runtime_error("ordinary prefix diverged");
        }
        if(!q->imageUnchanged()||f17::idle_observation_sha256(load_file(romPath,65536))!=imageSha)
            throw runtime_error("ROM changed");
        cout<<"M173_RESET_PREFIX status=UNQUALIFIED source=DIAGNOSTIC_ONLY"
            <<" board_requested="<<board<<" cpu=SAB80C535 instructions="<<q->instructions()
            <<" cycles="<<q->machineCycles()<<" mask=EXACT"
            <<" external_prefix="<<(externalEqual?"STOCK_BYTE_MATCH":referencePath.empty()?"REFERENCE_NOT_SUPPLIED":"MISMATCH")
            <<" stop="<<(externalEqual?"BEFORE_FIRST_EXTERNAL_EFFECT":"BEFORE_EXTERNAL_ROM")
            <<" ROM=UNCHANGED engine=NOT_RUN\n"<<flush;
        // One-shot by design: stdin is never read and no external state is queried.
        return 0;
    }catch(const std::exception& e){cerr<<"ERR late_m173_reset_prefix: "<<e.what()<<"\n";return 2;}
}
} // namespace late_m173_reset
