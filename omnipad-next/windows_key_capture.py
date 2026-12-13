"""Physical Windows keys for the explicitly focused macro recording field.

The temporary low-level hook prevents Shell shortcuts from consuming key-downs.
It stores nothing outside that field. Tk drains the queue; the hook never calls Tk.
"""
from collections import deque
import ctypes
import os
import threading

DOWN=(0x100,0x104)  # WM_KEYDOWN, WM_SYSKEYDOWN
UP=(0x101,0x105)
SCANS={
    0x01:41,0x0C:45,0x0D:46,0x0E:42,0x0F:43,0x1A:47,0x1B:48,
    0x1C:40,0x1D:224,0x27:51,0x28:52,0x29:53,0x2A:225,0x2B:50,
    0x33:54,0x34:55,0x35:56,0x36:229,0x37:85,0x38:226,0x39:44,
    0x3A:57,0x45:83,0x46:71,0x47:95,0x48:96,0x49:97,0x4A:86,
    0x4B:92,0x4C:93,0x4D:94,0x4E:87,0x4F:89,0x50:90,0x51:91,
    0x52:98,0x53:99,0x56:100,0x57:68,0x58:69,
    **{scan:30+i for i,scan in enumerate(range(0x02,0x0C))},
    **{scan:58+i for i,scan in enumerate(range(0x3B,0x45))},
    **{scan:4+i for i,scan in enumerate((0x1E,0x30,0x2E,0x20,0x12,0x21,0x22,
        0x23,0x17,0x24,0x25,0x26,0x32,0x31,0x18,0x19,0x10,0x13,0x1F,0x14,
        0x16,0x2F,0x11,0x2D,0x15,0x2C))},
}
EXTENDED={0x1C:88,0x1D:228,0x35:84,0x37:70,0x38:230,0x47:74,0x48:82,
          0x49:75,0x4B:80,0x4D:79,0x4F:77,0x50:81,0x51:78,0x52:73,
          0x53:76,0x5B:227,0x5C:231,0x5D:101}
VIRTUAL={0x13:72,0x2C:70,0xAD:0xA8,0xAE:0xAA,0xAF:0xA9,0xB0:0xAB,
         0xB1:0xAC,0xB2:0xAD,0xB3:0xAE,0xA6:0xB6,0xA7:0xB7,0xA8:0xB9,
         0xA9:0xB8,0xAA:0xB4,0xAB:0xBA,0xAC:0xB5,0xB4:0xB1,0xB5:0xAF,
         **{vk:104+i for i,vk in enumerate(range(0x7C,0x88))}}

# Only device keys belong to this recorder. Unicode/IME packets and the
# driver's VK=255 markers can reuse scan values that resemble a Shift key.
NON_PHYSICAL_VKS={0,0xFF,0xE5,0xE7}
SIDE_MODIFIERS={0xA0:225,0xA1:229,0xA2:224,0xA3:228,0xA4:226,0xA5:230,
                0x5B:227,0x5C:231}
MODIFIER_FAMILIES={0x10:(225,229),0x11:(224,228),0x12:(226,230)}

def pseudo_modifier(vk,scan,extended=False):
    if (scan in (0x22A,0x236) or (extended and scan in (0x2A,0x36))):return True
    family={0x2A:(0x10,0xA0,0xA1),0x36:(0x10,0xA0,0xA1),
            0x1D:(0x11,0xA2,0xA3),0x38:(0x12,0xA4,0xA5)}.get(scan)
    return family is not None and vk not in family

def physical_code(vk,scan,extended=False):
    if vk in NON_PHYSICAL_VKS:return None
    if vk in VIRTUAL:return VIRTUAL[vk]
    if pseudo_modifier(vk,scan,extended):return None
    if vk in SIDE_MODIFIERS:return SIDE_MODIFIERS[vk]
    if vk in MODIFIER_FAMILIES:
        if not scan:return None  # Generic VK alone does not identify a side.
        left,right=MODIFIER_FAMILIES[vk]
        return right if (scan==0x36 if vk==0x10 else extended) else left
    return (EXTENDED if extended else SCANS).get(scan)

class WindowsKeyCapture:
    def __init__(self,window):
        self.window=window
        self.focused=False
        self.active=True
        self.owned={}
        self.queue=deque()
        self._hook=None
        self._thread=None
        self._ready=threading.Event()
        self._failure=None
        self._last_stamp=None
        self._seconds=0.0

    def feed(self,message,vk,scan,flags,stamp,foreground):
        """Fast input filter; return True only for keys owned by this recording."""
        if not self.active or message not in (*DOWN,*UP):return False
        # LLKHF_INJECTED / LLKHF_LOWER_IL_INJECTED must be checked before
        # ownership. Software key-ups must not release real physical owners.
        if flags & 0x12 or vk in NON_PHYSICAL_VKS:return False
        extended=bool(flags&1)
        # Media/function VKeys may legitimately have a reused scan code.
        if vk not in VIRTUAL and pseudo_modifier(vk,scan,extended):return False
        code=physical_code(vk,scan,extended)
        if message in UP and code is None and not scan and vk in MODIFIER_FAMILIES:
            candidates=set(self.owned.values()).intersection(MODIFIER_FAMILIES[vk])
            if len(candidates)==1:code=candidates.pop()
            elif len(candidates)>1:
                self.queue.append((None,'Das Loslassen einer Modifikatortaste konnte nicht eindeutig zugeordnet werden. Aufnahme beendet.',None,self._seconds))
                return False
        # Pair a modifier by its actual side, not a possibly absent/changed
        # scan or E0 bit on key-up. Left/right remain independent owners.
        identity=((0x20000|code),False) if code is not None and 224<=code<=231 else (
            scan or (0x10000|vk),extended)
        if message in DOWN:
            if identity in self.owned:return True  # Auto-repeat is not a new press.
            if not self.focused or foreground!=self.window:return False
            self.owned[identity]=code
        else:
            if identity not in self.owned:return False
            code=self.owned.pop(identity)
        if self._last_stamp is not None:
            self._seconds+=((stamp-self._last_stamp)&0xFFFFFFFF)/1000
        self._last_stamp=stamp
        if code is None:
            if message in DOWN:self.queue.append((None,'Diese zusätzliche Taste wird vom Pad noch nicht unterstützt.',identity,self._seconds))
        else:
            self.queue.append((message in DOWN,code,identity,self._seconds))
            # Pause has no regular break code on some PC keyboards.
            if vk==0x13 and message in DOWN:
                self.owned.pop(identity,None)
                self.queue.append((False,code,identity,self._seconds))
        return True

    def drain(self):
        events=[]
        while True:
            try:events.append(self.queue.popleft())
            except IndexError:return events

    def install(self):
        if os.name!='nt':raise OSError('Windows-Tastaturaufnahme ist hier nicht verfügbar.')
        from ctypes import wintypes
        self._user32=ctypes.WinDLL('user32',use_last_error=True)
        kernel32=ctypes.WinDLL('kernel32',use_last_error=True)
        pointer=ctypes.c_ssize_t
        callback=ctypes.WINFUNCTYPE(pointer,ctypes.c_int,wintypes.WPARAM,wintypes.LPARAM)
        class KeyboardEvent(ctypes.Structure):
            _fields_=[('vkCode',wintypes.DWORD),('scanCode',wintypes.DWORD),
                      ('flags',wintypes.DWORD),('time',wintypes.DWORD),('extra',ctypes.c_size_t)]
        self._user32.GetForegroundWindow.restype=wintypes.HWND
        self._user32.CallNextHookEx.argtypes=[wintypes.HANDLE,ctypes.c_int,wintypes.WPARAM,wintypes.LPARAM]
        self._user32.CallNextHookEx.restype=pointer
        self._user32.SetWindowsHookExW.argtypes=[ctypes.c_int,callback,wintypes.HINSTANCE,wintypes.DWORD]
        self._user32.SetWindowsHookExW.restype=wintypes.HANDLE
        self._user32.UnhookWindowsHookEx.argtypes=[wintypes.HANDLE]
        self._user32.UnhookWindowsHookEx.restype=wintypes.BOOL
        self._user32.GetMessageW.argtypes=[ctypes.POINTER(wintypes.MSG),wintypes.HWND,wintypes.UINT,wintypes.UINT]
        self._user32.GetMessageW.restype=wintypes.BOOL
        self._user32.PeekMessageW.argtypes=[ctypes.POINTER(wintypes.MSG),wintypes.HWND,wintypes.UINT,wintypes.UINT,wintypes.UINT]
        self._user32.PostThreadMessageW.argtypes=[wintypes.DWORD,wintypes.UINT,wintypes.WPARAM,wintypes.LPARAM]
        kernel32.GetCurrentThreadId.restype=wintypes.DWORD
        kernel32.GetModuleHandleW.argtypes=[wintypes.LPCWSTR]
        kernel32.GetModuleHandleW.restype=wintypes.HMODULE
        def hook(code,message,address):
            if code>=0 and message in (*DOWN,*UP):
                event=ctypes.cast(address,ctypes.POINTER(KeyboardEvent)).contents
                if self.feed(message,event.vkCode,event.scanCode,event.flags,event.time,
                             self._user32.GetForegroundWindow()):return 1
            return self._user32.CallNextHookEx(self._hook,code,message,address)
        self._callback=callback(hook)
        def pump():
            message=wintypes.MSG()
            try:
                self._thread_id=kernel32.GetCurrentThreadId()
                self._user32.PeekMessageW(ctypes.byref(message),None,0,0,0)
                if not self.active:return
                self._hook=self._user32.SetWindowsHookExW(13,self._callback,kernel32.GetModuleHandleW(None),0)
                if not self._hook:raise ctypes.WinError(ctypes.get_last_error())
                self._ready.set()
                if not self.active:return
                while True:
                    result=self._user32.GetMessageW(ctypes.byref(message),None,0,0)
                    if result<0:raise ctypes.WinError(ctypes.get_last_error())
                    if not result:break
                    self._user32.TranslateMessage(ctypes.byref(message))
                    self._user32.DispatchMessageW(ctypes.byref(message))
            except OSError as error:
                self._failure=error
                self.queue.append((None,'Die Windows-Tastaturaufnahme wurde unterbrochen.',None,0))
            finally:
                if self._hook:
                    self._user32.UnhookWindowsHookEx(self._hook);self._hook=None
                self._ready.set()
        self._thread=threading.Thread(target=pump,name='OmniPad macro input',daemon=True)
        self._thread.start()
        if not self._ready.wait(3):
            self.close();raise OSError('Die Windows-Tastaturaufnahme antwortet nicht.')
        if self._failure:
            self.close();raise self._failure
        return self

    def close(self):
        self.active=False;self.focused=False
        if self._hook:
            self._user32.UnhookWindowsHookEx(self._hook)
            self._hook=None
        if self._thread and self._thread.is_alive():
            if getattr(self,"_thread_id",None):
                self._user32.PostThreadMessageW(self._thread_id,0x12,0,0)  # WM_QUIT
            self._thread.join(timeout=1)
        self.owned.clear()

def window_handle(widget):
    from ctypes import wintypes
    api=ctypes.WinDLL('user32',use_last_error=True)
    api.GetAncestor.argtypes=[wintypes.HWND,wintypes.UINT]
    api.GetAncestor.restype=wintypes.HWND
    return api.GetAncestor(widget.winfo_id(),2)
