"""Janela SDL3 de teste (Windows): imita a janela do scrcpy 5.x (mesma SDL3.dll, sem moldura, redimensionável,
com renderer). Uso: sdl_window.py <SDL3.dll> <título> [largura altura]. Escreve eventos no stdout:
READY, SIZE w h, DOWN x y, KEY, FOCUS; lê comandos do stdin: ROTATE, QUIT."""
import ctypes
import sys
import threading
import time

dll, title = sys.argv[1], sys.argv[2]
W = int(sys.argv[3]) if len(sys.argv) > 3 else 360
H = int(sys.argv[4]) if len(sys.argv) > 4 else 800
sdl = ctypes.CDLL(dll)
sdl.SDL_Init.argtypes = [ctypes.c_uint32]
sdl.SDL_Init.restype = ctypes.c_bool
sdl.SDL_CreateWindow.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_int, ctypes.c_uint64]
sdl.SDL_CreateWindow.restype = ctypes.c_void_p
sdl.SDL_CreateRenderer.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
sdl.SDL_CreateRenderer.restype = ctypes.c_void_p
sdl.SDL_PollEvent.argtypes = [ctypes.c_void_p]
sdl.SDL_PollEvent.restype = ctypes.c_bool
sdl.SDL_GetWindowSize.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_int), ctypes.POINTER(ctypes.c_int)]
sdl.SDL_SetWindowSize.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int]
sdl.SDL_SetRenderDrawColor.argtypes = [ctypes.c_void_p, ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8, ctypes.c_uint8]
sdl.SDL_RenderClear.argtypes = [ctypes.c_void_p]
sdl.SDL_RenderPresent.argtypes = [ctypes.c_void_p]
sdl.SDL_GetError.restype = ctypes.c_char_p

if not sdl.SDL_Init(0x20):
    print("ERR", sdl.SDL_GetError(), flush=True)
    sys.exit(2)
win = sdl.SDL_CreateWindow(title.encode(), W, H, 0x10 | 0x20)  # BORDERLESS | RESIZABLE (como --window-borderless)
if not win:
    print("ERR", sdl.SDL_GetError(), flush=True)
    sys.exit(3)
ren = sdl.SDL_CreateRenderer(win, None)
RESET = len(sys.argv) > 5 and sys.argv[5] == "reset"  # imita um SDL que repõe o estilo: tira o WS_CHILD logo que o vê


def _style_guard():
    u = ctypes.WinDLL("user32", use_last_error=True)
    u.FindWindowW.restype = ctypes.c_void_p
    u.GetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int]
    u.GetWindowLongPtrW.restype = ctypes.c_ssize_t
    u.SetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_ssize_t]
    u.SetParent.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    while True:
        time.sleep(0.1)
        h = u.FindWindowW(None, title)
        if not h:
            continue
        st = u.GetWindowLongPtrW(h, -16) & 0xFFFFFFFF
        if st & 0x40000000:
            u.SetWindowLongPtrW(h, -16, (st & ~0x40000000) | 0x80000000)
            u.SetParent(h, None)


if RESET:
    threading.Thread(target=_style_guard, daemon=True).start()
cmds: list = []


def reader():
    for line in sys.stdin:
        cmds.append(line.strip())


threading.Thread(target=reader, daemon=True).start()
print("READY", flush=True)
ev = ctypes.create_string_buffer(128)
last = (0, 0)
seen: set = set()
t_end = time.time() + 90
col = 0
while time.time() < t_end:
    while sdl.SDL_PollEvent(ev):
        t = ctypes.c_uint32.from_buffer(ev, 0).value
        if t == 0x100:
            sys.exit(0)
        if t == 0x401:  # SDL_EVENT_MOUSE_BUTTON_DOWN
            x = ctypes.c_float.from_buffer(ev, 28).value
            y = ctypes.c_float.from_buffer(ev, 32).value
            print("DOWN %d %d" % (x, y), flush=True)
        elif t == 0x300:
            print("KEY", flush=True)
        elif t == 0x400:
            print("MOVE", flush=True)
        elif t not in seen:
            seen.add(t)
            print("EVT %#x" % t, flush=True)
    w, h = ctypes.c_int(), ctypes.c_int()
    sdl.SDL_GetWindowSize(win, ctypes.byref(w), ctypes.byref(h))
    if (w.value, h.value) != last:
        last = (w.value, h.value)
        print("SIZE %d %d" % last, flush=True)
    while cmds:
        c = cmds.pop(0)
        if c == "ROTATE":
            sdl.SDL_SetWindowSize(win, last[1], last[0])
        elif c == "QUIT":
            sys.exit(0)
    if ren:
        col = (col + 3) % 255
        sdl.SDL_SetRenderDrawColor(ren, col, 80, 160, 255)
        sdl.SDL_RenderClear(ren)
        sdl.SDL_RenderPresent(ren)
    time.sleep(0.02)
