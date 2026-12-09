"""Bounded reads of ordinary files in the operator's evidence directory."""
import os
import re
import stat


SHA256 = re.compile(r"[a-f0-9]{64}")


def read_saved_file(path, maximum):
    original = path.lstat()
    if (not stat.S_ISREG(original.st_mode) or original.st_nlink != 1
            or getattr(original, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        raise OSError("ARTIFACT_UNREADABLE")
    flags = os.O_RDONLY | getattr(os, "O_BINARY", 0) | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(path, flags), "rb") as stream:
        opened = os.fstat(stream.fileno())
        if ((opened.st_dev, opened.st_ino) != (original.st_dev, original.st_ino)
                or not stat.S_ISREG(opened.st_mode) or opened.st_nlink != 1):
            raise OSError("ARTIFACT_UNREADABLE")
        return stream.read(maximum + 1)
