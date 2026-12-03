/* "Wifi ProMax.exe": the program the Start menu entry opens.
 *
 * It sits in the same folder as the Python it was installed with, and runs app\wifi_promax.py
 * with it, the way pythonw.exe would. Being its own program, Windows shows the Wifi ProMax name
 * and picture for it, and no black console window.
 *
 * Built by windows/build.sh. It uses only what Windows itself provides.
 */
#include <windows.h>

#define PATH_LEN 2048

typedef int (*py_main)(int, wchar_t **);

static void fail(const wchar_t *what) {
    MessageBoxW(NULL, what, L"Wifi ProMax", MB_OK | MB_ICONERROR);
}

int WINAPI WinMain(HINSTANCE instance, HINSTANCE previous, LPSTR command, int show) {
    static wchar_t exe[PATH_LEN], dll[PATH_LEN], script[PATH_LEN];
    wchar_t *argv[] = { exe, L"-I", L"-B", script, NULL };
    DWORD length = GetModuleFileNameW(NULL, exe, PATH_LEN);
    DWORD folder = length;
    HMODULE python;
    py_main run;

    if (length == 0 || length > PATH_LEN - 64) {
        fail(L"Wifi ProMax is installed in a folder with a name that is too long.");
        return 1;
    }
    while (folder > 0 && exe[folder - 1] != L'\\') folder--;      /* keep "C:\...\" */
    lstrcpynW(dll, exe, folder + 1);
    lstrcatW(dll, L"python312.dll");
    lstrcpynW(script, exe, folder + 1);
    lstrcatW(script, L"app\\wifi_promax.py");

    python = LoadLibraryExW(dll, NULL, LOAD_WITH_ALTERED_SEARCH_PATH);
    run = python ? (py_main)(void *)GetProcAddress(python, "Py_Main") : NULL;
    if (!run || GetFileAttributesW(script) == INVALID_FILE_ATTRIBUTES) {
        fail(L"Wifi ProMax could not start because some of its files are missing.\n\nInstall it again.");
        return 1;
    }
    return run(4, argv);
}
