#include "harness2/platform/platform.hpp"

#include <array>
#include <string_view>

namespace harness2::platform {

struct RtlOsVersionInfoW {
    ULONG size;
    ULONG major;
    ULONG minor;
    ULONG build;
    ULONG platform_id;
    WCHAR service_pack[128];
};

namespace {

constexpr LONG kStatusSuccess = 0;

std::vector<ToolStatus> missing_tool_statuses() {
    return {
        {"Python", false, ""},
        {"Git", false, ""},
        {"VS Build Tools", false, ""},
        {"winget", false, ""},
    };
}

std::wstring path_environment() {
    const DWORD required = GetEnvironmentVariableW(L"PATH", nullptr, 0);
    if (required == 0) {
        return L"";
    }

    std::wstring value(static_cast<std::size_t>(required), L'\0');
    const DWORD written = GetEnvironmentVariableW(L"PATH", value.data(), required);
    if (written == 0 || written >= required) {
        return L"";
    }
    value.resize(static_cast<std::size_t>(written));
    return value;
}

bool is_file(const std::wstring& path) {
    const DWORD attributes = GetFileAttributesW(path.c_str());
    return attributes != INVALID_FILE_ATTRIBUTES &&
           (attributes & FILE_ATTRIBUTE_DIRECTORY) == 0;
}

std::wstring full_path(const std::wstring& path) {
    const DWORD required = GetFullPathNameW(path.c_str(), 0, nullptr, nullptr);
    if (required == 0) {
        return L"";
    }

    std::vector<wchar_t> buffer(static_cast<std::size_t>(required));
    const DWORD written = GetFullPathNameW(
        path.c_str(), required, buffer.data(), nullptr);
    if (written == 0 || written >= required) {
        return L"";
    }
    return std::wstring(buffer.data(), static_cast<std::size_t>(written));
}

std::wstring find_on_path(const std::wstring& path, std::wstring_view executable) {
    std::size_t start = 0;
    while (start <= path.size()) {
        const std::size_t end = path.find(L';', start);
        const std::size_t length = (end == std::wstring::npos) ? path.size() - start : end - start;
        if (length != 0) {
            std::wstring candidate = path.substr(start, length);
            if (candidate.back() != L'\\' && candidate.back() != L'/') {
                candidate += L'\\';
            }
            candidate.append(executable);
            if (is_file(candidate)) {
                const std::wstring normalized = full_path(candidate);
                if (!normalized.empty()) {
                    return normalized;
                }
            }
        }
        if (end == std::wstring::npos) {
            break;
        }
        start = end + 1;
    }
    return L"";
}

std::string utf8_path(const std::wstring& value) {
    if (value.empty()) {
        return "";
    }

    const int required = WideCharToMultiByte(
        CP_UTF8, 0, value.data(), static_cast<int>(value.size()), nullptr, 0, nullptr, nullptr);
    if (required <= 0) {
        return "";
    }

    std::string utf8(static_cast<std::size_t>(required), '\0');
    const int written = WideCharToMultiByte(
        CP_UTF8, 0, value.data(), static_cast<int>(value.size()), utf8.data(), required, nullptr, nullptr);
    if (written != required) {
        return "";
    }
    return utf8;
}

}  // namespace

bool is_windows() {
    return true;
}

WindowsVersion windows_version_with(RtlGetVersionFn fn) {
    if (fn == nullptr) {
        return {0, 0, 0};
    }

    RtlOsVersionInfoW version{};
    version.size = static_cast<ULONG>(sizeof(version));
    if (fn(&version) != kStatusSuccess) {
        return {0, 0, 0};
    }
    return {version.major, version.minor, version.build};
}

WindowsVersion windows_version() {
    const HMODULE ntdll = GetModuleHandleW(L"ntdll.dll");
    if (ntdll == nullptr) {
        return {0, 0, 0};
    }

    const auto function = reinterpret_cast<RtlGetVersionFn>(GetProcAddress(ntdll, "RtlGetVersion"));
    return windows_version_with(function);
}

std::vector<ToolStatus> check_development_environment() {
    try {
        std::vector<ToolStatus> statuses = missing_tool_statuses();
        const std::wstring path = path_environment();
        if (path.empty()) {
            return statuses;
        }

        constexpr std::array<std::wstring_view, 4> executables = {
            L"python.exe", L"git.exe", L"cl.exe", L"winget.exe"};
        for (std::size_t index = 0; index < statuses.size(); ++index) {
            const std::wstring found = find_on_path(path, executables[index]);
            if (!found.empty()) {
                statuses[index].found = true;
                statuses[index].source = utf8_path(found);
            }
        }
        return statuses;
    } catch (...) {
        return missing_tool_statuses();
    }
}

}  // namespace harness2::platform
