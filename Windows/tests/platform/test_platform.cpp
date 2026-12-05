#include "harness2/platform/platform.hpp"

#include <cstdlib>
#include <iostream>
#include <string>
#include <vector>

namespace {

LONG WINAPI failing_version(harness2::platform::RtlOsVersionInfoW*) {
    return -1;
}

bool is_zero_version(const harness2::platform::WindowsVersion& version) {
    return version.major == 0 && version.minor == 0 && version.build == 0;
}

bool restore_path(const std::wstring& original_path, bool path_existed) {
    return SetEnvironmentVariableW(
               L"PATH", path_existed ? original_path.c_str() : nullptr) != FALSE;
}

bool read_path(std::wstring& path, bool& path_existed) {
    SetLastError(ERROR_SUCCESS);
    const DWORD required = GetEnvironmentVariableW(L"PATH", nullptr, 0);
    if (required == 0) {
        if (GetLastError() == ERROR_ENVVAR_NOT_FOUND) {
            path_existed = false;
            path.clear();
            return true;
        }
        path_existed = true;
        path.clear();
        return true;
    }
    std::vector<wchar_t> value(static_cast<std::size_t>(required));
    const DWORD written = GetEnvironmentVariableW(L"PATH", value.data(), required);
    if (written == 0 || written >= required) {
        return false;
    }
    path.assign(value.data(), static_cast<std::size_t>(written));
    path_existed = true;
    return true;
}

int detects_windows() {
    if (!harness2::platform::is_windows()) {
        std::cerr << "is_windows() returned false\n";
        return 1;
    }
    if (harness2::platform::windows_version().major < 10) {
        std::cerr << "windows_version().major was less than 10\n";
        return 1;
    }
    return 0;
}

int version_api_failure() {
    if (!is_zero_version(harness2::platform::windows_version_with(nullptr))) {
        std::cerr << "nullptr version function did not return zero version\n";
        return 1;
    }
    if (!is_zero_version(harness2::platform::windows_version_with(failing_version))) {
        std::cerr << "failing version function did not return zero version\n";
        return 1;
    }
    return 0;
}

bool all_tools_missing(const std::vector<harness2::platform::ToolStatus>& statuses) {
    if (statuses.size() != 4) {
        std::cerr << "expected four tool statuses\n";
        return false;
    }
    for (const auto& status : statuses) {
        if (status.found || !status.source.empty()) {
            std::cerr << "expected missing tool: " << status.name << '\n';
            return false;
        }
    }
    return true;
}

int check_env_missing_tools() {
    std::wstring original_path;
    bool path_existed = false;
    if (!read_path(original_path, path_existed)) {
        std::cerr << "could not preserve PATH for restoration\n";
        return 1;
    }

    bool passed = false;
    if (_putenv_s("PATH", "") != 0) {
        std::cerr << "could not clear PATH\n";
    } else if (!all_tools_missing(harness2::platform::check_development_environment())) {
        std::cerr << "tools were found with an empty PATH\n";
    } else if (_putenv_s("PATH", "Z:\\harness2_missing_path") != 0) {
        std::cerr << "could not set PATH to a missing directory\n";
    } else if (!all_tools_missing(harness2::platform::check_development_environment())) {
        std::cerr << "tools were found in a missing PATH directory\n";
    } else {
        passed = true;
    }

    if (!restore_path(original_path, path_existed)) {
        std::cerr << "could not restore PATH\n";
        return 1;
    }
    return passed ? 0 : 1;
}

bool is_absolute_path(const std::string& path) {
    return (!path.empty() && path[0] == '\\') ||
           (path.size() >= 3 && path[1] == ':' && path[2] == '\\');
}

bool ends_with(const std::string& value, const std::string& suffix) {
    return value.size() >= suffix.size() &&
           value.compare(value.size() - suffix.size(), suffix.size(), suffix) == 0;
}

int check_env_found_returns_full_path() {
    std::wstring original_path;
    bool path_existed = false;
    if (!read_path(original_path, path_existed)) {
        std::cerr << "could not preserve PATH for restoration\n";
        return 1;
    }

    const std::wstring directory = L"harness2_platform_test_" +
                                   std::to_wstring(GetCurrentProcessId()) + L"_" +
                                   std::to_wstring(GetTickCount64());
    const std::wstring executable = directory + L"\\git.exe";
    bool directory_created = false;
    bool file_created = false;
    bool passed = false;

    if (!CreateDirectoryW(directory.c_str(), nullptr)) {
        std::cerr << "could not create temporary test directory\n";
    } else {
        directory_created = true;
        const HANDLE file = CreateFileW(executable.c_str(), GENERIC_WRITE, 0, nullptr,
                                        CREATE_NEW, FILE_ATTRIBUTE_NORMAL, nullptr);
        if (file == INVALID_HANDLE_VALUE) {
            std::cerr << "could not create temporary git.exe\n";
        } else {
            CloseHandle(file);
            file_created = true;
            if (!SetEnvironmentVariableW(L"PATH", directory.c_str())) {
                std::cerr << "could not set PATH to temporary relative directory\n";
            } else {
                const auto statuses = harness2::platform::check_development_environment();
                if (statuses.size() != 4) {
                    std::cerr << "expected four tool statuses\n";
                } else if (!statuses[1].found) {
                    std::cerr << "Git was not found in temporary relative PATH directory\n";
                } else if (!is_absolute_path(statuses[1].source)) {
                    std::cerr << "Git source was not an absolute path: " << statuses[1].source << '\\n';
                } else if (!ends_with(statuses[1].source, "git.exe")) {
                    std::cerr << "Git source did not end with git.exe: " << statuses[1].source << '\\n';
                } else if (statuses[0].found || statuses[2].found || statuses[3].found) {
                    std::cerr << "a non-Git tool was unexpectedly found\n";
                } else {
                    passed = true;
                }
            }
        }
    }

    bool cleanup_succeeded = true;
    if (!restore_path(original_path, path_existed)) {
        std::cerr << "could not restore PATH\n";
        cleanup_succeeded = false;
    }
    if (file_created && !DeleteFileW(executable.c_str())) {
        std::cerr << "could not remove temporary git.exe\n";
        cleanup_succeeded = false;
    }
    if (directory_created && !RemoveDirectoryW(directory.c_str())) {
        std::cerr << "could not remove temporary test directory\n";
        cleanup_succeeded = false;
    }
    return passed && cleanup_succeeded ? 0 : 1;
}

}  // namespace

int main(int argc, char* argv[]) {
    if (argc != 2) {
        std::cerr << "expected one test-case argument\n";
        return 1;
    }

    const std::string test_case = argv[1];
    if (test_case == "detects_windows") {
        return detects_windows();
    }
    if (test_case == "version_api_failure") {
        return version_api_failure();
    }
    if (test_case == "check_env_missing_tools") {
        return check_env_missing_tools();
    }
    if (test_case == "check_env_found_returns_full_path") {
        return check_env_found_returns_full_path();
    }

    std::cerr << "unknown test case: " << test_case << '\n';
    return 1;
}
