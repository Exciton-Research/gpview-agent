"""Angular factors copied from ReadG09wfx.cpp. Unknown shell types follow the C++ default."""
from __future__ import annotations

def anglp0(shell: int, x: float, y: float, z: float, e: float = 0.0) -> float:
    if shell == 1:
        return 1.0
    elif shell == 2:
        return x
    elif shell == 3:
        return y
    elif shell == 4:
        return z
    elif shell == 5:
        return x*x
    elif shell == 6:
        return y*y
    elif shell == 7:
        return z*z
    elif shell == 8:
        return x*y
    elif shell == 9:
        return x*z
    elif shell == 10:
        return y*z
    elif shell == 11:
        return x*x*x
    elif shell == 12:
        return y*y*y
    elif shell == 13:
        return z*z*z
    elif shell == 14:
        return x*x*y
    elif shell == 15:
        return x*x*z
    elif shell == 16:
        return y*y*z
    elif shell == 17:
        return x*y*y
    elif shell == 18:
        return x*z*z
    elif shell == 19:
        return y*z*z
    elif shell == 20:
        return x*y*z
    return 1.0

def anglpdx(shell: int, x: float, y: float, z: float, e: float = 0.0) -> float:
    if shell == 1:
        return 2.0*e*x
    elif shell == 2:
        return 1.0 + 2.0*e*x*x
    elif shell == 3:
        return 2.0*e*x*y
    elif shell == 4:
        return 2.0*e*x*z
    elif shell == 5:
        return 2.0*x + 2.0*e*x*x*x
    elif shell == 6:
        return 2.0*e*x*y*y
    elif shell == 7:
        return 2.0*e*x*z*z
    elif shell == 8:
        return y + 2.0*e*x*x*y
    elif shell == 9:
        return z + 2.0*e*x*x*z
    elif shell == 10:
        return 2.0*e*x*y*z
    elif shell == 11:
        return 3.0*x*x + 2.0*e*x*x*x*x
    elif shell == 12:
        return 2.0*e*x*y*y*y
    elif shell == 13:
        return 2.0*e*x*z*z*z
    elif shell == 14:
        return 2.0*x*y + 2.0*e*x*x*x*y
    elif shell == 15:
        return 2.0*x*z + 2.0*e*x*x*x*z
    elif shell == 16:
        return 2.0*e*x*y*y*z
    elif shell == 17:
        return y*y + 2.0*e*x*x*y*y
    elif shell == 18:
        return z*z + 2.0*e*x*x*z*z
    elif shell == 19:
        return 2.0*e*x*y*z*z
    elif shell == 20:
        return y*z + 2.0*e*x*x*y*z
    return 1.0

def anglpdy(shell: int, x: float, y: float, z: float, e: float = 0.0) -> float:
    if shell == 1:
        return 2.0*e*y
    elif shell == 2:
        return 2.0*e*y*x
    elif shell == 3:
        return 1.0 + 2.0*e*y*y
    elif shell == 4:
        return 2.0*e*y*z
    elif shell == 5:
        return 2.0*e*y*x*x
    elif shell == 6:
        return 2.0*y + 2.0*e*y*y*y
    elif shell == 7:
        return 2.0*e*y*z*z
    elif shell == 8:
        return x + 2.0*e*y*x*y
    elif shell == 9:
        return 2.0*e*y*x*z
    elif shell == 10:
        return z + 2.0*e*y*y*z
    elif shell == 11:
        return 2.0*e*y*x*x*x
    elif shell == 12:
        return 3.0*y*y + 2.0*e*y*y*y*y
    elif shell == 13:
        return 2.0*e*y*z*z*z
    elif shell == 14:
        return x*x + 2.0*e*y*x*x*y
    elif shell == 15:
        return 2.0*e*y*x*x*z
    elif shell == 16:
        return 2.0*y*z + 2.0*e*y*y*y*z
    elif shell == 17:
        return 2.0*x*y + 2.0*e*y*x*y*y
    elif shell == 18:
        return 2.0*e*y*x*z*z
    elif shell == 19:
        return z*z + 2.0*e*y*y*z*z
    elif shell == 20:
        return x*z + 2.0*e*y*x*y*z
    return 1.0

def anglpdz(shell: int, x: float, y: float, z: float, e: float = 0.0) -> float:
    if shell == 1:
        return 2.0*e*z
    elif shell == 2:
        return 2.0*e*z*x
    elif shell == 3:
        return 2.0*e*z*y
    elif shell == 4:
        return 1.0 + 2.0*e*z*z
    elif shell == 5:
        return 2.0*e*z*x*x
    elif shell == 6:
        return 2.0*e*z*y*y
    elif shell == 7:
        return 2.0*z + 2.0*e*z*z*z
    elif shell == 8:
        return 2.0*e*z*x*y
    elif shell == 9:
        return x + 2.0*e*z*x*z
    elif shell == 10:
        return y + 2.0*e*z*y*z
    elif shell == 11:
        return 2.0*e*z*x*x*x
    elif shell == 12:
        return 2.0*e*z*y*y*y
    elif shell == 13:
        return 3.0*z*z + 2.0*e*z*z*z*z
    elif shell == 14:
        return 2.0*e*z*x*x*y
    elif shell == 15:
        return x*x + 2.0*e*z*x*x*z
    elif shell == 16:
        return y*y + 2.0*e*z*y*y*z
    elif shell == 17:
        return 2.0*e*z*x*y*y
    elif shell == 18:
        return x*z*2.0 + 2.0*e*z*x*z*z
    elif shell == 19:
        return y*z*2.0 + 2.0*e*z*y*z*z
    elif shell == 20:
        return x*y + 2.0*e*z*x*y*z
    return 1.0

def anglpdxdx(shell: int, x: float, y: float, z: float, e: float = 0.0) -> float:
    if shell == 1:
        return 2.0*e + (2.0*e*x)*2.0*e*x
    elif shell == 2:
        return 2.0*e*2.0*x + (1.0 + 2.0*e*x*x)*2.0*e*x
    elif shell == 3:
        return 2.0*e*y + (2.0*e*x*y)*2.0*e*x
    elif shell == 4:
        return 2.0*e*z + (2.0*e*x*z)*2.0*e*x
    elif shell == 5:
        return 2.0 + 2.0*e*3.0*x*x + (2.0*x + 2.0*e*x*x*x)*2.0*e*x
    elif shell == 6:
        return 2.0*e*y*y + (2.0*e*x*y*y)*2.0*e*x
    elif shell == 7:
        return 2.0*e*z*z + (2.0*e*x*z*z)*2.0*e*x
    elif shell == 8:
        return 2.0*e*2.0*x*y + (y + 2.0*e*x*x*y)*2.0*e*x
    elif shell == 9:
        return 2.0*e*2.0*x*z + (z + 2.0*e*x*x*z)*2.0*e*x
    elif shell == 10:
        return 2.0*e*y*z + (2.0*e*x*y*z)*2.0*e*x
    elif shell == 11:
        return 3.0*2.0*x + 2.0*e*4.0*x*x*x + (3.0*x*x + 2.0*e*x*x*x*x)*2.0*e*x
    elif shell == 12:
        return 2.0*e*y*y*y + (2.0*e*x*y*y*y)*2.0*e*x
    elif shell == 13:
        return 2.0*e*z*z*z + (2.0*e*x*z*z*z)*2.0*e*x
    elif shell == 14:
        return 2.0*y + 2.0*e*3.0*x*x*y + (2.0*x*y + 2.0*e*x*x*x*y)*2.0*e*x
    elif shell == 15:
        return 2.0*z + 2.0*e*3.0*x*x*z + (2.0*x*z + 2.0*e*x*x*x*z)*2.0*e*x
    elif shell == 16:
        return 2.0*e*y*y*z + (2.0*e*x*y*y*z)*2.0*e*x
    elif shell == 17:
        return 2.0*e*2.0*x*y*y + (y*y + 2.0*e*x*x*y*y)*2.0*e*x
    elif shell == 18:
        return 2.0*e*2.0*x*z*z + (z*z + 2.0*e*x*x*z*z)*2.0*e*x
    elif shell == 19:
        return 2.0*e*y*z*z + (2.0*e*x*y*z*z)*2.0*e*x
    elif shell == 20:
        return 2.0*e*2.0*x*y*z + (y*z + 2.0*e*x*x*y*z)*2.0*e*x
    return 2.0*e + (2.0*e*x)*2.0*e*x

def anglpdydy(shell: int, x: float, y: float, z: float, e: float = 0.0) -> float:
    if shell == 1:
        return 2.0*e + (2.0*e*y)*2.0*e*y
    elif shell == 2:
        return 2.0*e*x + (2.0*e*y*x)*2.0*e*y
    elif shell == 3:
        return 2.0*e*2.0*y + (1.0 + 2.0*e*y*y)*2.0*e*y
    elif shell == 4:
        return 2.0*e*z + (2.0*e*y*z)*2.0*e*y
    elif shell == 5:
        return 2.0*e*x*x + (2.0*e*y*x*x)*2.0*e*y
    elif shell == 6:
        return 2.0 + 2.0*e*3.0*y*y + (2.0*y + 2.0*e*y*y*y)*2.0*e*y
    elif shell == 7:
        return 2.0*e*z*z + (2.0*e*y*z*z)*2.0*e*y
    elif shell == 8:
        return 2.0*e*2.0*x*y + (x + 2.0*e*y*x*y)*2.0*e*y
    elif shell == 9:
        return 2.0*e*x*z + (2.0*e*y*x*z)*2.0*e*y
    elif shell == 10:
        return 2.0*e*2.0*y*z + (z + 2.0*e*y*y*z)*2.0*e*y
    elif shell == 11:
        return 2.0*e*x*x*x + (2.0*e*y*x*x*x)*2.0*e*y
    elif shell == 12:
        return 3.0*2.0*y + 2.0*e*4.0*y*y*y + (3.0*y*y + 2.0*e*y*y*y*y)*2.0*e*y
    elif shell == 13:
        return 2.0*e*z*z*z + (2.0*e*y*z*z*z)*2.0*e*y
    elif shell == 14:
        return 2.0*e*2.0*x*x*y + (x*x + 2.0*e*y*x*x*y)*2.0*e*y
    elif shell == 15:
        return 2.0*e*x*x*z + (2.0*e*y*x*x*z)*2.0*e*y
    elif shell == 16:
        return 2.0*z + 2.0*e*3.0*y*y*z + (2.0*y*z + 2.0*e*y*y*y*z)*2.0*e*y
    elif shell == 17:
        return 2.0*x + 2.0*e*3.0*x*y*y + (2.0*x*y + 2.0*e*y*x*y*y)*2.0*e*y
    elif shell == 18:
        return 2.0*e*x*z*z + (2.0*e*y*x*z*z)*2.0*e*y
    elif shell == 19:
        return 2.0*e*2.0*y*z*z + (z*z + 2.0*e*y*y*z*z)*2.0*e*y
    elif shell == 20:
        return 2.0*e*2.0*x*y*z + (x*z + 2.0*e*y*x*y*z)*2.0*e*y
    return 2.0*e + (2.0*e*y)*2.0*e*y

def anglpdzdz(shell: int, x: float, y: float, z: float, e: float = 0.0) -> float:
    if shell == 1:
        return 2.0*e + (2.0*e*z)*2.0*e*z
    elif shell == 2:
        return 2.0*e*x + (2.0*e*z*x)*2.0*e*z
    elif shell == 3:
        return 2.0*e*y + (2.0*e*z*y)*2.0*e*z
    elif shell == 4:
        return 2.0*e*2.0*z + (1.0 + 2.0*e*z*z)*2.0*e*z
    elif shell == 5:
        return 2.0*e*x*x + (2.0*e*z*x*x)*2.0*e*z
    elif shell == 6:
        return 2.0*e*y*y + (2.0*e*z*y*y)*2.0*e*z
    elif shell == 7:
        return 2.0 + 2.0*e*3.0*z*z + (2.0*z + 2.0*e*z*z*z)*2.0*e*z
    elif shell == 8:
        return 2.0*e*x*y + (2.0*e*z*x*y)*2.0*e*z
    elif shell == 9:
        return 2.0*e*2.0*x*z + (x + 2.0*e*z*x*z)*2.0*e*z
    elif shell == 10:
        return 2.0*e*2.0*y*z + (y + 2.0*e*z*y*z)*2.0*e*z
    elif shell == 11:
        return 2.0*e*x*x*x + (2.0*e*z*x*x*x)*2.0*e*z
    elif shell == 12:
        return 2.0*e*y*y*y + (2.0*e*z*y*y*y)*2.0*e*z
    elif shell == 13:
        return 3.0*2.0*z + 2.0*e*4.0*z*z*z + (3.0*z*z + 2.0*e*z*z*z*z)*2.0*e*z
    elif shell == 14:
        return 2.0*e*x*x*y + (2.0*e*z*x*x*y)*2.0*e*z
    elif shell == 15:
        return 2.0*e*2.0*x*x*z + (x*x + 2.0*e*z*x*x*z)*2.0*e*z
    elif shell == 16:
        return 2.0*e*2.0*y*y*z + (y*y + 2.0*e*z*y*y*z)*2.0*e*z
    elif shell == 17:
        return 2.0*e*x*y*y + (2.0*e*z*x*y*y)*2.0*e*z
    elif shell == 18:
        return x*2.0 + 2.0*e*3.0*x*z*z + (x*z*2.0 + 2.0*e*z*x*z*z)*2.0*e*z
    elif shell == 19:
        return y*2.0 + 2.0*e*3.0*y*z*z + (y*z*2.0 + 2.0*e*z*y*z*z)*2.0*e*z
    elif shell == 20:
        return 2.0*e*2.0*x*y*z + (x*y + 2.0*e*z*x*y*z)*2.0*e*z
    return 2.0*e + (2.0*e*z)*2.0*e*z

