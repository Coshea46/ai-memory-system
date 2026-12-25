"""Linux-only local inference guard. Deny socket creation and connects before imports."""

import ctypes as c
import errno
import os
import runpy
import socket
import sys

lib = c.CDLL("libseccomp.so.2")
lib.seccomp_init.restype = c.c_void_p
ctx = c.c_void_p(lib.seccomp_init(0x7FFF0000))
if not ctx:
    raise RuntimeError("no seccomp")
for name in (
    b"socket",
    b"connect",
    b"sendto",
    b"sendmsg",
    b"sendmmsg",
    b"io_uring_setup",
):
    nr = lib.seccomp_syscall_resolve_name(name)
    if nr < 0 or lib.seccomp_rule_add(ctx, 0x50000 | errno.EPERM, nr, 0):
        raise RuntimeError("cannot install network guard")
if lib.seccomp_load(ctx):
    raise RuntimeError("cannot enforce network guard")
lib.seccomp_release(ctx)
try:
    socket.socket()
except PermissionError:
    pass
else:
    raise RuntimeError("network guard missing")
os.environ.update(
    HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1"
)
import onnxruntime

onnxruntime.disable_telemetry_events()
sys.argv = sys.argv[1:]
runpy.run_path(sys.argv[0], run_name="__main__")
