"""Coordinate POS and restore processes using the same local database."""
from contextlib import contextmanager
import errno
import os
from pathlib import Path


class ProfileInUse(RuntimeError):
    pass


@contextmanager
def lock_profile(database_path):
    path = Path(database_path).resolve().with_name(".cafepos.lock")
    path.parent.mkdir(parents=True, exist_ok=True)
    # Keep the file in place. The OS releases the lock even after a crash.
    with path.open("a+b") as handle:
        try:
            if os.name == "nt":
                import msvcrt
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            if error.errno in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                raise ProfileInUse("این پایگاه داده در صندوق دیگری باز است یا در حال بازیابی است.") from error
            raise
        # Closing this handle releases the OS lock on both platforms.
        yield
