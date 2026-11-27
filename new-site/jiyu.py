# -*- coding: utf-8 -*-
"""
极域广播窗口化/隐藏 - 常驻监控版 (Python 3.6+, 仅 Windows)
用法: python mini.py              常驻监控, 广播窗口一出现就窗口化
      python mini.py --hide       常驻监控, 广播窗口一出现就彻底隐藏
      python mini.py --hwnd N     只处理指定 HWND(需该窗口已存在)
说明: 不写恢复文件, 不装钩子, Ctrl+C 退出后不自动恢复。
"""
import sys, time, ctypes, argparse
import ctypes.wintypes as wt

if sys.platform != 'win32':
    sys.exit("仅支持 Windows")

u = ctypes.WinDLL('user32', use_last_error=True)

u.EnumWindows.argtypes = [ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM), wt.LPARAM]
u.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
u.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
u.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
u.GetSystemMetrics.argtypes = [ctypes.c_int]
u.SetWindowPos.argtypes = [wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int,
                           ctypes.c_int, ctypes.c_int, wt.UINT]
u.IsWindowVisible.argtypes = [wt.HWND]
u.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
u.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]

if hasattr(u, 'GetWindowLongPtrW'):
    _Get, _Set = u.GetWindowLongPtrW, u.SetWindowLongPtrW
    _Get.argtypes = [wt.HWND, ctypes.c_int]; _Get.restype = ctypes.c_ssize_t
    _Set.argtypes = [wt.HWND, ctypes.c_int, ctypes.c_ssize_t]
    _Set.restype = ctypes.c_ssize_t
else:
    _Get, _Set = u.GetWindowLongW, u.SetWindowLongW

k = ctypes.WinDLL('kernel32', use_last_error=True)
k.OpenProcess.restype = wt.HANDLE
k.OpenProcess.argtypes = [wt.DWORD, wt.BOOL, wt.DWORD]
k.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR,
                                          ctypes.POINTER(wt.DWORD)]
k.CloseHandle.argtypes = [wt.HANDLE]

WS_POPUP = 0x80000000
WS_VISIBLE = 0x10000000
WS_OVERLAPPEDWINDOW = 0x00CF0000
GWL_STYLE = -16
SWP_SHOWWINDOW = 0x0040
SWP_FRAMECHANGED = 0x0020
SWP_NOZORDER = 0x0004
SW_HIDE = 0
PROC_QUERY_LIMITED = 0x1000
EXCLUDE = {"Progman", "WorkerW", "Shell_TrayWnd",
           "Shell_SecondaryTrayWnd", "Windows.UI.Core.CoreWindow"}


def proc_name(hwnd):
    pid = wt.DWORD()
    u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    if not pid.value:
        return None
    h = k.OpenProcess(PROC_QUERY_LIMITED, False, pid.value)
    if not h:
        return None
    try:
        buf = ctypes.create_unicode_buffer(1024)
        n = wt.DWORD(1024)
        if k.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)):
            return buf.value.split("\\")[-1]
        return None
    finally:
        k.CloseHandle(h)


def is_fullscreen(hwnd):
    sw, sh = u.GetSystemMetrics(0), u.GetSystemMetrics(1)
    r = wt.RECT()
    if not u.GetWindowRect(hwnd, ctypes.byref(r)):
        return False
    return (r.left <= 0 and r.top <= 0 and
            r.right - r.left >= sw - 5 and r.bottom - r.top >= sh - 5)


def find_targets(hwnd_filter, target_proc):
    found = []

    def cb(hwnd, _):
        try:
            if hwnd_filter and hwnd != hwnd_filter:
                return True
            # 隐藏后 IsWindowVisible 为 False, 天然跳过
            if not u.IsWindowVisible(hwnd):
                return True
            if not is_fullscreen(hwnd):
                return True
            cls_buf = ctypes.create_unicode_buffer(256)
            u.GetClassNameW(hwnd, cls_buf, 256)
            if cls_buf.value in EXCLUDE:
                return True
            name = proc_name(hwnd)
            if target_proc and (not name or name.lower() != target_proc.lower()):
                return True
            t_buf = ctypes.create_unicode_buffer(256)
            u.GetWindowTextW(hwnd, t_buf, 256)
            found.append((hwnd, name, cls_buf.value, t_buf.value))
        except Exception:
            pass
        return True

    u.EnumWindows(ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)(cb), 0)
    return found


def windowize(hwnd):
    """全屏 → 普通窗口; 已是普通窗口返回 False"""
    style = _Get(hwnd, GWL_STYLE)
    if not (style & WS_POPUP) and (style & WS_OVERLAPPEDWINDOW) == WS_OVERLAPPEDWINDOW:
        return False
    new_style = (style & ~WS_POPUP) | WS_OVERLAPPEDWINDOW | WS_VISIBLE
    _Set(hwnd, GWL_STYLE, new_style)
    sw, sh = u.GetSystemMetrics(0), u.GetSystemMetrics(1)
    u.SetWindowPos(hwnd, None, 80, 80, sw * 2 // 3, sh * 2 // 3,
                   SWP_SHOWWINDOW | SWP_NOZORDER | SWP_FRAMECHANGED)
    return True


def hide_window(hwnd):
    """彻底隐藏窗口; 隐藏后 IsWindowVisible 为 False, 下轮自动跳过"""
    u.ShowWindow(hwnd, SW_HIDE)
    return True


def main():
    ap = argparse.ArgumentParser(description="极域广播窗口化/隐藏 - 常驻监控版")
    ap.add_argument("--hwnd", type=int, default=0, help="只处理指定 HWND(需已存在)")
    ap.add_argument("--proc", default="StudentMain.exe",
                    help="目标进程名, 默认 StudentMain.exe")
    ap.add_argument("--hide", action="store_true",
                    help="彻底隐藏窗口而不是窗口化(更激进, 可能被极域检测)")
    ap.add_argument("--interval", type=float, default=0.5,
                    help="扫描间隔秒, 默认 0.5")
    args = ap.parse_args()

    action = "隐藏" if args.hide else "窗口化"
    print("[*] 常驻监控启动, 等待 %s 的全屏窗口并%s (间隔 %.1fs, Ctrl+C 退出)"
          % (args.proc, action, args.interval))
    if args.hwnd:
        print("[*] 只处理 HWND=%d; 注意该 HWND 必须已存在" % args.hwnd)

    try:
        while True:
            try:
                for h, name, cls, title in find_targets(args.hwnd, args.proc):
                    ok = hide_window(h) if args.hide else windowize(h)
                    if ok:
                        print("[+] 已%s HWND=%d proc=%r title=%r"
                              % (action, h, name, title))
            except Exception as e:
                print("[-] 扫描异常: %r" % e)
            time.sleep(args.interval)
    except KeyboardInterrupt:
        print("\n[*] 退出")


if __name__ == "__main__":
    sys.exit(main())