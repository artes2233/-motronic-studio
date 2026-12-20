#include <streambuf>
namespace bounded {
inline std::size_t total = 0;
inline constexpr std::size_t per_file = 4u*1024u*1024u, per_run = 32u*1024u*1024u;
struct LimitBuffer final : std::streambuf {
    std::filebuf f;
    std::size_t used=0;
    std::streamsize xsputn(const char* p, std::streamsize n) override {
        if (n<0 || static_cast<std::size_t>(n)>per_file-used ||
            static_cast<std::size_t>(n)>per_run-total) throw std::runtime_error("hard output limit");
        // Reserve before touching file; a short underlying write still consumes its budget.
        used+=static_cast<std::size_t>(n); total+=static_cast<std::size_t>(n);
        auto written=f.sputn(p,n);
        if(written!=n) throw std::runtime_error("output write failed");
        return written;
    }
    int_type overflow(int_type c) override {
        if(traits_type::eq_int_type(c,traits_type::eof())) return traits_type::not_eof(c);
        const auto b=traits_type::to_char_type(c);
        xsputn(&b,1); return c;
    }
    int sync() override {return f.pubsync();}
};
struct File final : std::ostream {
    LimitBuffer b;
    File():std::ostream(nullptr) {rdbuf(&b); exceptions(std::ios::badbit|std::ios::failbit);}
    explicit File(const std::filesystem::path& p):File(){open(p);}
    void open(const std::filesystem::path& p) {
        if(std::filesystem::exists(p)) throw std::runtime_error("output exists");
        // Binary mode prevents Windows CRLF translation from exceeding counted physical bytes.
        if(!b.f.open(p,std::ios::binary|std::ios::out)) throw std::runtime_error("output open failed");
    }
    void finish(){flush();if(!b.f.close())throw std::runtime_error("output close failed");}
};
}
