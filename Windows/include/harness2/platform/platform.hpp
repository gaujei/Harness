#pragma once

#ifndef WIN32_LEAN_AND_MEAN
#define WIN32_LEAN_AND_MEAN
#endif
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <Windows.h>

#include <string>
#include <vector>

namespace harness2::platform {

bool is_windows();

struct WindowsVersion {
    unsigned long major;
    unsigned long minor;
    unsigned long build;
};

struct RtlOsVersionInfoW;
using RtlGetVersionFn = LONG(WINAPI*)(RtlOsVersionInfoW*);

WindowsVersion windows_version();
WindowsVersion windows_version_with(RtlGetVersionFn fn);

struct ToolStatus {
    std::string name;
    bool found;
    std::string source;
};

std::vector<ToolStatus> check_development_environment();

}  // namespace harness2::platform
