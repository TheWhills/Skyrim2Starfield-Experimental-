// S2SCrashLog: writes what faulted when the game crashes, so a crash names its cause instead of being bisected.
//
// Our in-game crashes (docs/spikes/dragon-expected-behaviour.md) left no crash log and no Windows error event. This
// registers a vectored exception handler (it runs before any other handler, including the game's and other crash
// catchers') and, for the exception codes that end a process, writes to SFSE/Logs/S2SCrashLog.log: the code, the
// faulting module + offset (Starfield.exe also as its Ghidra address), the memory address it read or wrote, the
// registers, and the call stack unwound from the faulting context. It only logs; the exception goes on to the game's
// handlers unchanged. A first-chance exception the game handles itself is logged too (marked "first chance"): the
// last entry before the game closes is the crash. At most kMaxEntries entries per run.
//
// Written with Win32 calls on a pre-opened file and a stack buffer, so it still works on a stack overflow.
#include <Windows.h>

#include <atomic>
#include <cstdarg>
#include <cstdio>
#include <cstring>

namespace {

constexpr int kMaxEntries = 40;
constexpr int kSameSite = 2;             // entries per faulting address (a handled one can repeat)
constexpr std::uintptr_t kImageBase = 0x140000000;
HANDLE g_file = INVALID_HANDLE_VALUE;
std::atomic<int> g_entries{ 0 };
std::uintptr_t g_sites[kMaxEntries] = {};
SRWLOCK g_lock = SRWLOCK_INIT;

void Write(const char* a_text, int a_len) {
    if (g_file == INVALID_HANDLE_VALUE || a_len <= 0) return;
    DWORD done = 0;
    WriteFile(g_file, a_text, static_cast<DWORD>(a_len), &done, nullptr);
}

void Line(const char* a_fmt, ...) {
    char buf[512];
    va_list args;
    va_start(args, a_fmt);
    const int n = vsnprintf(buf, sizeof(buf) - 2, a_fmt, args);
    va_end(args);
    if (n <= 0) return;
    const int len = n < static_cast<int>(sizeof(buf)) - 2 ? n : static_cast<int>(sizeof(buf)) - 3;
    buf[len] = '\r';
    buf[len + 1] = '\n';
    Write(buf, len + 2);
}

// "Starfield.exe+0x1a2b3c (0x141a2b3c)" or "S2SBehavior.dll+0x1234"
void Where(std::uintptr_t a_addr, char* a_out, std::size_t a_size) {
    HMODULE mod = nullptr;
    if (!GetModuleHandleExA(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
                            reinterpret_cast<LPCSTR>(a_addr), &mod) || !mod) {
        snprintf(a_out, a_size, "0x%llx (no module)", static_cast<unsigned long long>(a_addr));
        return;
    }
    char path[MAX_PATH] = {};
    GetModuleFileNameA(mod, path, MAX_PATH);
    const char* name = strrchr(path, '\\');
    name = name ? name + 1 : path;
    const auto off = a_addr - reinterpret_cast<std::uintptr_t>(mod);
    if (mod == GetModuleHandleA(nullptr))
        snprintf(a_out, a_size, "%s+0x%llx (0x%llx)", name, static_cast<unsigned long long>(off),
                 static_cast<unsigned long long>(kImageBase + off));
    else
        snprintf(a_out, a_size, "%s+0x%llx", name, static_cast<unsigned long long>(off));
}

const char* Name(DWORD a_code) {
    switch (a_code) {
    case EXCEPTION_ACCESS_VIOLATION: return "access violation";
    case EXCEPTION_STACK_OVERFLOW: return "stack overflow";
    case EXCEPTION_ILLEGAL_INSTRUCTION: return "illegal instruction";
    case EXCEPTION_PRIV_INSTRUCTION: return "privileged instruction";
    case EXCEPTION_INT_DIVIDE_BY_ZERO: return "integer divide by zero";
    case EXCEPTION_IN_PAGE_ERROR: return "in-page error";
    case EXCEPTION_ARRAY_BOUNDS_EXCEEDED: return "array bounds";
    case EXCEPTION_NONCONTINUABLE_EXCEPTION: return "noncontinuable";
    case 0xC0000374: return "heap corruption";
    default: return nullptr;
    }
}

LONG CALLBACK Handler(EXCEPTION_POINTERS* a_info) {
    const auto* rec = a_info->ExceptionRecord;
    const char* what = Name(rec->ExceptionCode);
    if (!what || g_entries.load() >= kMaxEntries) return EXCEPTION_CONTINUE_SEARCH;
    AcquireSRWLockExclusive(&g_lock);
    const auto site = reinterpret_cast<std::uintptr_t>(rec->ExceptionAddress);
    int same = 0;
    for (int i = 0; i < g_entries.load(); ++i) same += g_sites[i] == site;
    if (same >= kSameSite || g_entries.load() >= kMaxEntries) {
        ReleaseSRWLockExclusive(&g_lock);
        return EXCEPTION_CONTINUE_SEARCH;
    }
    g_sites[g_entries.fetch_add(1)] = site;
    const auto* c = a_info->ContextRecord;
    SYSTEMTIME t;
    GetLocalTime(&t);
    char at[200];
    Where(reinterpret_cast<std::uintptr_t>(rec->ExceptionAddress), at, sizeof(at));
    Line("[%02d:%02d:%02d.%03d] thread %lu: %s (0x%08lX, first chance) at %s", t.wHour, t.wMinute, t.wSecond,
         t.wMilliseconds, GetCurrentThreadId(), what, rec->ExceptionCode, at);
    if (rec->ExceptionCode == EXCEPTION_ACCESS_VIOLATION && rec->NumberParameters >= 2)
        Line("  %s address 0x%llx", rec->ExceptionInformation[0] == 0 ? "reading" : rec->ExceptionInformation[0] == 1 ? "writing" : "executing",
             static_cast<unsigned long long>(rec->ExceptionInformation[1]));
    Line("  rax %016llx rbx %016llx rcx %016llx rdx %016llx", c->Rax, c->Rbx, c->Rcx, c->Rdx);
    Line("  rsi %016llx rdi %016llx rbp %016llx rsp %016llx", c->Rsi, c->Rdi, c->Rbp, c->Rsp);
    Line("  r8  %016llx r9  %016llx r10 %016llx r11 %016llx", c->R8, c->R9, c->R10, c->R11);
    Line("  r12 %016llx r13 %016llx r14 %016llx r15 %016llx", c->R12, c->R13, c->R14, c->R15);
    if (rec->ExceptionCode != EXCEPTION_STACK_OVERFLOW) {
        // unwind from the faulting context; a frame without unwind data ends it (leaf function: pop the return
        // address)
        CONTEXT ctx = *c;
        for (int i = 0; i < 24 && ctx.Rip; ++i) {
            char fr[200];
            Where(ctx.Rip, fr, sizeof(fr));
            Line("  #%02d %s", i, fr);
            DWORD64 base = 0;
            auto* fn = RtlLookupFunctionEntry(ctx.Rip, &base, nullptr);
            if (!fn) {
                ctx.Rip = *reinterpret_cast<DWORD64*>(ctx.Rsp);
                ctx.Rsp += 8;
                continue;
            }
            void* handler_data = nullptr;
            DWORD64 frame = 0;
            RtlVirtualUnwind(UNW_FLAG_NHANDLER, base, ctx.Rip, fn, &ctx, &handler_data, &frame, nullptr);
        }
    } else {
        Line("  (stack overflow: no unwind; rip %016llx)", c->Rip);
    }
    FlushFileBuffers(g_file);
    ReleaseSRWLockExclusive(&g_lock);
    return EXCEPTION_CONTINUE_SEARCH;
}

}  // namespace

SFSE_PLUGIN_LOAD(const SFSE::LoadInterface* a_sfse) {
    SFSE::Init(a_sfse);
    char docs[MAX_PATH];
    if (GetEnvironmentVariableA("USERPROFILE", docs, MAX_PATH)) {
        char path[MAX_PATH];
        snprintf(path, MAX_PATH, "%s\\Documents\\My Games\\Starfield\\SFSE\\Logs\\S2SCrashLog.log", docs);
        g_file = CreateFileA(path, GENERIC_WRITE, FILE_SHARE_READ, nullptr, CREATE_ALWAYS, FILE_ATTRIBUTE_NORMAL, nullptr);
    }
    SYSTEMTIME t;
    GetLocalTime(&t);
    Line("[%02d:%02d:%02d] S2SCrashLog: watching for crashes (access violations, stack overflows, ...)", t.wHour,
         t.wMinute, t.wSecond);
    FlushFileBuffers(g_file);
    AddVectoredExceptionHandler(1, Handler);
    REX::INFO("S2SCrashLog: vectored exception handler installed");
    return true;
}
