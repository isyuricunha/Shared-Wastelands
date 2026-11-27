// Linux build of the original Windows-compatible rule headers.
// These two CRT functions are the only non-portable calls in this helper.
#include <cmath>
#include <cstdio>
#ifndef _WIN32
#define _snprintf std::snprintf
#define _finite std::isfinite
#endif
#include "rulesfile.h"
#include "optionvalue.h"
#include <fstream>
#include <iostream>
#include <iterator>

int main(int argc, char** argv) {
    if (argc != 3) return 2;
    const std::string mode = argv[2];
    if (mode == "--read-password-0" || mode == "--read-password-1" || mode == "--read-password-2") {
        std::ifstream file(argv[1], std::ios::binary);
        if (!file) return 3;
        std::string old((std::istreambuf_iterator<char>(file)), {});
        if (file.bad()) return 3;
        const rulesfile::Parsed cfg = rulesfile::Parse(old, worldopt::ValueOk);
        const int index = mode.back() - '0';
        std::cout << (cfg.pwThere[index] ? "1" : "0");
        if (cfg.pwThere[index]) std::cout << cfg.pw[index];
        return std::cout.good() ? 0 : 3;
    }
    if (mode == "--read") {
        std::ifstream file(argv[1], std::ios::binary);
        if (!file) return 3;
        std::string old((std::istreambuf_iterator<char>(file)), {});
        if (file.bad()) return 3;
        const rulesfile::Parsed cfg = rulesfile::Parse(old, worldopt::ValueOk);
        for (int i=0;i<rulesfile::kRuleCount;++i) {
            const auto& rule=rulesfile::Rules()[i];
            const auto it=cfg.rules.find(rule.key);
            std::cout << rule.key << '\t' << rule.label << '\t'
                      << (it==cfg.rules.end() ? "" : rulesfile::Shown(rule.key,it->second))
                      << '\t' << rule.note << '\n';
        }
        return std::cout.good() ? 0 : 3;
    }
    std::string input((std::istreambuf_iterator<char>(std::cin)), {});
    if (input.size() > 65536 || input.find('\0') != std::string::npos) {
        std::cerr << "Invalid configuration size or NUL byte\n"; return 2;
    }
    rulesfile::Parsed cfg = rulesfile::Parse(input, worldopt::ValueOk);
    for (const auto& e : cfg.bad) std::cerr << "Invalid rule at line " << e.line << "\n";
    for (const auto& e : cfg.unknown) std::cerr << "Unknown rule at line " << e.line << "\n";
    if (!cfg.bad.empty() || !cfg.unknown.empty() || cfg.duplicates) return 2;
    std::set<std::string> keys;
    for (const auto& e : cfg.rules) {
        if (rulesfile::IsRaceKey(e.first)) {
            std::cerr << "Race rules require kenshi_api.cfg\n"; return 2;
        }
        keys.insert(e.first);
    }
    std::map<int,std::string> passwords;
    for (int i=0;i<rulesfile::kPwCount;++i) {
        if (cfg.pwThere[i]) passwords[i]=cfg.pw[i];
    }
    std::ifstream file(argv[1], std::ios::binary);
    if (!file) { std::cerr << "Cannot read existing rules\n"; return 3; }
    std::string old((std::istreambuf_iterator<char>(file)), {});
    if (file.bad()) return 3;
    std::string out = old;
    if (!keys.empty()) out = rulesfile::WriteBack(out,cfg.rules,&keys,argv[2],7);
    if (!passwords.empty()) out = rulesfile::WritePasswords(out,passwords,argv[2],7);
    std::cout << out;
    return std::cout.good() ? 0 : 3;
}
