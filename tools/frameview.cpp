// Optional x64 helper for NVIDIA FrameView SDK's public C++ interface.
// The host owns stdin. Losing the pipe also closes our monitoring session.
#define NOMINMAX
#include <windows.h>
#include <shlobj.h>
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <map>
#include <string>
#include <vector>
#include <FvSDK.h>

template <class T>
std::vector<T> samples(FvSession session, FvMetricType type) {
    Samples query;
    query.type = type;
    auto status = FvSDK_ReadData(session, &query, 1);
    if ((status != FV_MORE_DATA && status != FV_INSUFFICIENT_BUFFER)
        || !query.mNumSamples || query.mNumSamples > 4096) return {};
    std::vector<T> items(query.mNumSamples);
    query.mData = items.data();
    if (FvSDK_ReadData(session, &query, 1) != FV_SUCCESS
        || query.mNumSamples > items.size()) return {};
    items.resize(query.mNumSamples);
    return items;
}

static void publish(FvSession session) {
    auto status = FvSDK_SampleData(session, FVSDK_SAMPLEDATA_DONOTWAIT);
    std::printf("{\"status\":%u", static_cast<unsigned>(status));
    if (status == FV_SUCCESS) {
        auto temps = samples<CPUPkgTemp>(session, eCPUPkgTemp);
        if (!temps.empty()) {
            double t = temps.back().mCPUPkgTemp;
            if (t > 0 && t <= 150) std::printf(",\"cpuTemp\":%.1f", t);
        }
        std::map<size_t, double> fans;
        for (const auto& f : samples<GPUFanSpeed>(session, eGPUFanSpeed)) {
            if (f.mGPUIndex == 0 && f.mFanIndex < 8 && f.mFanSpeed >= 0 && f.mFanSpeed <= 40000)
                fans[f.mFanIndex] = f.mFanSpeed;
        }
        std::printf(",\"fans\":[");
        bool sep = false;
        for (auto [i, rpm] : fans) {
            std::printf("%s[%zu,%.0f]", sep ? "," : "", i, rpm);
            sep = true;
        }
        std::printf("],\"frames\":[");
        // Keep the most recent sample per swap chain. A window may have several.
        LARGE_INTEGER now{}, hz{};
        QueryPerformanceCounter(&now);
        QueryPerformanceFrequency(&hz);
        std::map<std::pair<DWORD, unsigned long long>, double> chains;
        for (const auto& frame : samples<AvgFPS>(session, eAvgFPS)) {
            auto age = now.QuadPart - static_cast<LONGLONG>(frame.mTimestamp);
            if (age < 0 || age > 2 * hz.QuadPart) continue;
            auto f = frame.mFPS;
            if (f.PID && f.PID <= MAXDWORD && f.AvgFPS > 0 && f.AvgFPS <= 5000)
                chains[{static_cast<DWORD>(f.PID), f.SwapChain}] = f.AvgFPS;
        }
        std::map<DWORD, double> rates;
        for (auto [id, fps] : chains)
            rates[id.first] = std::max(rates[id.first], fps);
        sep = false;
        for (auto [pid, fps] : rates) {
            std::printf("%s[%lu,%.2f]", sep ? "," : "", pid, fps);
            sep = true;
        }
        std::printf("]");
    }
    std::puts("}");
    std::fflush(stdout);
}

int main() {
    // Do not search user directories or PATH for the vendor DLL.
    if (!SetDefaultDllDirectories(LOAD_LIBRARY_SEARCH_SYSTEM32 | LOAD_LIBRARY_SEARCH_USER_DIRS))
        return 1;
    PWSTR root = nullptr;
    if (FAILED(SHGetKnownFolderPath(FOLDERID_ProgramFiles, 0, nullptr, &root))) return 2;
    std::wstring dir = std::wstring(root) + L"\\NVIDIA Corporation\\FrameViewSDK\\SDK\\Public_Release";
    CoTaskMemFree(root);
    if (!AddDllDirectory(dir.c_str()) || FvSDK_Initialize() != FV_SUCCESS) return 3;
    FvSession session{};
    int result = 4;
    if (FvSDK_CreateSession(&session) == FV_SUCCESS) {
        FvMetricType types[] = {eCPUPkgTemp, eGPUFanSpeed, eAvgFPS};
        // Some SDK versions already start the session on creation.
        auto start = FvSDK_StartSession(session);
        if (start == FV_SUCCESS || start == FV_SDK_SESSION_IN_PROGRESS) {
            if (FvSDK_EnableMetrics(session, types, 3) == FV_SUCCESS) {
                result = 0;
                DWORD pending = 0;
                auto input = GetStdHandle(STD_INPUT_HANDLE);
                while (PeekNamedPipe(input, nullptr, 0, nullptr, &pending, nullptr) && !pending) {
                    publish(session);
                    Sleep(1000);
                }
            }
            FvSDK_StopSession(session);
        }
        FvSDK_DestroySession(session);
    }
    FvSDK_Shutdown();
    return result;
}
