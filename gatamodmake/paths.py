"""Resolve Windows known folders used by GTA tools."""
import ctypes
from pathlib import Path


def documents_directory():
    buffer=ctypes.create_unicode_buffer(32768)
    result=ctypes.windll.shell32.SHGetFolderPathW(None,5,None,0,buffer)
    if result:
        raise OSError(f'Could not resolve the Windows Documents folder: {result}')
    return Path(buffer.value)
