// Windows front end for the same read-only cold runs, without a serial interface.
#define NOMINMAX
#include "trace.hpp"
#include <windows.h>
#include <commdlg.h>
#include <shellapi.h>
#include <bcrypt.h>
#include <filesystem>
#include <iomanip>

namespace {
struct Profile { const char* digest; int family; const wchar_t* sw; };
constexpr Profile profiles[]{
#include "siemens_index.inc"
};
struct UnlistedSiemensImage {};
std::string fingerprint(const trace::Bytes& rom) {
    BCRYPT_ALG_HANDLE provider=nullptr;
    if (BCryptOpenAlgorithmProvider(&provider,BCRYPT_SHA256_ALGORITHM,nullptr,0)<0)
        throw std::runtime_error("SHA-256 provider");
    unsigned char hash[32]{};
    BCRYPT_HASH_HANDLE h=nullptr;
    auto status=BCryptCreateHash(provider,&h,nullptr,0,nullptr,0,0);
    if(status>=0) {
        status=BCryptHashData(h,const_cast<PUCHAR>(rom.data()),ULONG(rom.size()),0);
        if(status>=0) status=BCryptFinishHash(h,hash,sizeof(hash),0);
        BCryptDestroyHash(h);
    }
    BCryptCloseAlgorithmProvider(provider,0);
    if(status<0) throw std::runtime_error("SHA-256 hash");
    std::ostringstream out;
    for(auto byte:hash) out<<std::hex<<std::setw(2)<<std::setfill('0')<<unsigned(byte);
    return out.str();
}
std::wstring check(const std::filesystem::path& path) {
    std::ifstream input(path,std::ios::binary|std::ios::ate);
    if(!input) throw std::runtime_error("open");
    auto size=input.tellg();
    if(size!=262144 && size!=524288) throw UnlistedSiemensImage{};
    input.seekg(0);
    trace::Bytes image(static_cast<std::size_t>(size));
    if(!input.read(reinterpret_cast<char*>(image.data()),size) || input.peek()!=EOF)
        throw std::runtime_error("read");
    const auto digest=fingerprint(image);
    const auto* info=std::find_if(std::begin(profiles),std::end(profiles),
                                  [&](auto& p){return digest==p.digest;});
    if(info==std::end(profiles)) throw UnlistedSiemensImage{};
    const int family=info->family;
    auto trial=[&](const char* mode,unsigned pins=0) {
        auto a=trace::run(image,family,mode,pins);
        if(!(a==trace::run(image,family,mode,pins))) throw std::runtime_error("repeat");
        return a;
    };
    std::wostringstream out;
    out<<L"Siemens MS"<<family<<L"   /   "<<info->sw<<L"\n"
       <<L"SHA-256   "<<std::wstring(digest.begin(),digest.begin()+12)<<L"…\n\n";
    auto line=[&](const wchar_t* title,const trace::Result& r) {
        out<<title<<L"   ·   "<<std::dec<<r.steps<<L" инструкций\n"
           <<L"Остановка   "<<std::wstring(r.stop.begin(),r.stop.end())<<L"   0x"
           <<std::uppercase<<std::hex<<r.address<<L"\n\n";
    };
    auto strict=trial("strict"), board=trial("ram8");
    line(L"Исходная модель",strict);
    line(L"Экспериментальная модель",board);
    if(family==41) {
        auto a=trial("cold00"), b=trial("cold00",4096);
        out<<L"При нулевом заполнении окна CAN переключение P3.12\n"
           <<L"меняет число инструкций до остановки с "<<std::dec<<a.steps<<L" до "<<b.steps
           <<L".\nРеакция внешнего контроллера CAN неизвестна.";
    } else if(family==42) {
        if(board.stop!="SSC_REPLY_REQUIRED") throw std::runtime_error("SSC");
        out<<L"Передано в модели SSC   0x"<<std::hex<<board.txWord
           <<L"\nНет подтверждённого ответа внешней микросхемы.";
    } else {
        auto r=trial("adcRamp");
        line(L"Разные уровни на входах АЦП",r);
        if(r.readMask!=0xffff) throw std::runtime_error("ADC");
        out<<L"Код прочитал все 16 каналов АЦП.\nНачальное содержимое XRAM неизвестно.";
    }
    out<<L"\n\nЗапуски повторены. Двигатель и физический ЭБУ не проверялись.";
    return out.str();
}
}
int WINAPI wWinMain(HINSTANCE,HINSTANCE,PWSTR,int) {
    wchar_t filename[32768]{};
    OPENFILENAMEW dialog{};
    dialog.lStructSize=sizeof(dialog);
    dialog.lpstrTitle=L"Выберите полный образ Siemens MS41, MS42 или MS43";
    dialog.lpstrFilter=L"BIN (*.bin)\0*.bin\0Все файлы\0*.*\0";
    dialog.lpstrFile=filename;
    dialog.nMaxFile=32768;
    dialog.Flags=OFN_FILEMUSTEXIST|OFN_PATHMUSTEXIST|OFN_NOCHANGEDIR;
    int count=0;
    auto args=CommandLineToArgvW(GetCommandLineW(),&count);
    if(!args) return 1;
    const bool test=count==3 && std::wstring(args[1])==L"--check";
    std::wstring path=test?args[2]:L"";
    LocalFree(args);
    if(count>1 && !test) return 1;
    if(!test && !GetOpenFileNameW(&dialog)) return CommDlgExtendedError()?1:0;
    const wchar_t* title=L"Motronic Studio   /   Siemens · Проверка на стенде";
    try {
        auto report=check(test?path:std::wstring(filename));
        if(!test) MessageBoxW(nullptr,report.c_str(),title,MB_OK|MB_ICONINFORMATION);
        return 0;
    } catch(const UnlistedSiemensImage&) {
        if(!test) MessageBoxW(nullptr,L"Нет точного совпадения SHA-256 среди 15 образов. Нужен проверенный полный BIN. Исполнение не начато.",title,MB_ICONWARNING);
        return 2;
    } catch(...) {
        if(!test) MessageBoxW(nullptr,L"Не удалось прочитать файл или воспроизвести проверку. Результат не подтверждён.",title,MB_ICONERROR);
        return 1;
    }
}
