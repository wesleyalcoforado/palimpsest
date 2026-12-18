"""macOS: the menu bar shows the bundle name, which is "Python" when running from source."""
import ctypes
import ctypes.util
import sys


def set_app_name(name: str) -> bool:
    """Rename the running process's bundle (call before creating the QApplication). Never raises."""
    if sys.platform != "darwin":
        return False
    try:
        objc = ctypes.cdll.LoadLibrary(ctypes.util.find_library("objc"))
        ctypes.cdll.LoadLibrary(ctypes.util.find_library("Foundation"))
        objc.objc_getClass.restype = ctypes.c_void_p
        objc.objc_getClass.argtypes = [ctypes.c_char_p]
        objc.sel_registerName.restype = ctypes.c_void_p
        objc.sel_registerName.argtypes = [ctypes.c_char_p]
        send = objc.objc_msgSend

        def msg(obj, sel, *args, restype=ctypes.c_void_p):
            send.restype = restype
            send.argtypes = [ctypes.c_void_p, ctypes.c_void_p] + [ctypes.c_void_p] * len(args)
            return send(obj, objc.sel_registerName(sel), *args)

        def nsstring(text: str):
            send.restype = ctypes.c_void_p
            send.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_char_p]
            return send(objc.objc_getClass(b"NSString"), objc.sel_registerName(b"stringWithUTF8String:"),
                        text.encode())

        bundle = msg(objc.objc_getClass(b"NSBundle"), b"mainBundle")
        info = msg(bundle, b"infoDictionary")
        if not info:
            return False
        for key in ("CFBundleName", "CFBundleDisplayName"):
            msg(info, b"setObject:forKey:", nsstring(name), nsstring(key))
        return True
    except Exception:
        return False


def set_display_name(name: str) -> bool:
    """The name the Dock shows on hover (otherwise "python3" when running from source). Call after
    the QApplication exists, because the process must have checked in with the system. Never raises."""
    if sys.platform != "darwin":
        return False
    try:
        cf = ctypes.cdll.LoadLibrary(ctypes.util.find_library("CoreFoundation"))
        services = ctypes.cdll.LoadLibrary(ctypes.util.find_library("ApplicationServices"))
        cf.CFStringCreateWithCString.restype = ctypes.c_void_p
        cf.CFStringCreateWithCString.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_uint32]
        services._LSGetCurrentApplicationASN.restype = ctypes.c_void_p
        services._LSSetApplicationInformationItem.argtypes = [ctypes.c_int] + [ctypes.c_void_p] * 4
        services._LSSetApplicationInformationItem.restype = ctypes.c_int
        key = ctypes.c_void_p.in_dll(services, "_kLSDisplayNameKey")
        value = cf.CFStringCreateWithCString(None, name.encode(), 0x08000100)   # kCFStringEncodingUTF8
        asn = services._LSGetCurrentApplicationASN()
        return services._LSSetApplicationInformationItem(-2, asn, key, value, None) == 0
    except Exception:
        return False
