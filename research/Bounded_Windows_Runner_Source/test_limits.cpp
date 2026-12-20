#include <filesystem>
#include <fstream>
#include <cassert>
#include <string>
#include <memory>
#include <vector>
#include "bounded.inc"
int main(){
 std::string d(bounded::per_file,'x');
 std::vector<std::unique_ptr<bounded::File>> fs;
 for(int i=0;i<8;++i){
   fs.emplace_back(std::make_unique<bounded::File>("quota-"+std::to_string(i)));
   auto& f=*fs.back(); f.write(d.data(),d.size());
   bool hit=false;try {f.put('\n');}catch(const std::exception&){hit=true;} assert(hit);
   f.clear(); f.finish(); assert(std::filesystem::file_size("quota-"+std::to_string(i))==bounded::per_file);
 }
 bounded::File last("quota-8");bool hit=false;try{last.put('x');}catch(const std::exception&){hit=true;} assert(hit);
 last.clear(); last.finish(); assert(std::filesystem::file_size("quota-8")==0);
}
