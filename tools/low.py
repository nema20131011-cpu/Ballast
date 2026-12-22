"""Runs another tool politely, so that a game that is open at the same time does not stutter. py -3 tools/low.py tools/try_x.py ARGS"""
import ctypes, runpy, sys
k = ctypes.WinDLL("kernel32"); k.GetCurrentProcess.restype = ctypes.c_void_p; k.SetPriorityClass.argtypes = [ctypes.c_void_p, ctypes.c_uint]; k.SetPriorityClass(k.GetCurrentProcess(), 0x4000)
sys.argv = sys.argv[1:]; runpy.run_path(sys.argv[0], run_name="__main__")
