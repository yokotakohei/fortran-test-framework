"""
Module providing the execution of programs that can be stopped with all their children.
"""

import os
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

# Time between two checks of a running program, in seconds. It also limits the delay after
# Ctrl+C on Windows, where a longer wait cannot be interrupted.
_CHECK_INTERVAL: float = 0.05

# Time that programs have for ending by themselves before they are killed, in seconds.
# A build system uses it to delete incomplete files.
_GRACE_PERIOD: float = 0.3

# Signals that ask the command to end. Some exist only on some systems.
_SIGNAL_NAMES: tuple[str, ...] = ("SIGINT", "SIGTERM", "SIGHUP", "SIGBREAK")


class TimeLimitExceeded(Exception):
    """
    A program that was stopped because it ran too long.
    """


class _Interruption:
    """
    State of the handling of signals.

    Attributes
    ----------
    is_deferred : bool
        Whether a program is being started, so that it could not be stopped yet
    is_pending : bool
        Whether a signal has arrived in this time
    """
    is_deferred: bool = False
    is_pending: bool = False


@contextmanager
def handle_interruptions() -> Iterator[None]:
    """
    Convert the first request to end into KeyboardInterrupt, and ignore the following ones.

    Without this, a second signal could stop the command before it has stopped the
    programs and deleted its files.
    """
    def interrupt(*_: object) -> None:
        """
        Handle a signal.
        """
        for number in previous:
            signal.signal(number, signal.SIG_IGN)
        if _Interruption.is_deferred:
            _Interruption.is_pending = True
        else:
            raise KeyboardInterrupt

    # Keep signals that the caller has chosen to ignore, for example with nohup.
    previous: dict[int, object] = {}
    for name in _SIGNAL_NAMES:
        number: int | None = getattr(signal, name, None)
        if number is not None and signal.getsignal(number) != signal.SIG_IGN:
            previous[number] = signal.getsignal(number)
    for number in previous:
        signal.signal(number, interrupt)
    try:
        yield
    finally:
        for number, handler in previous.items():
            signal.signal(number, handler)


if os.name == "nt":
    import ctypes
    from ctypes import wintypes

    _CREATE_SUSPENDED: int = 0x4
    _KILL_ON_JOB_CLOSE: int = 0x2000
    _EXTENDED_LIMIT_INFORMATION: int = 9

    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _kernel32.CreateJobObjectW.restype = wintypes.HANDLE
    _kernel32.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    _kernel32.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    _kernel32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    _kernel32.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
    _kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    _ntdll = ctypes.WinDLL("ntdll")
    _ntdll.NtResumeProcess.argtypes = [wintypes.HANDLE]


    class _ExtendedLimitInformation(ctypes.Structure):
        """
        JOBOBJECT_EXTENDED_LIMIT_INFORMATION of Windows.
        """
        _fields_ = [
            ("process_time_limit", ctypes.c_int64),
            ("job_time_limit", ctypes.c_int64),
            ("limit_flags", wintypes.DWORD),
            ("minimum_working_set_size", ctypes.c_size_t),
            ("maximum_working_set_size", ctypes.c_size_t),
            ("active_process_limit", wintypes.DWORD),
            ("affinity", ctypes.c_size_t),
            ("priority_class", wintypes.DWORD),
            ("scheduling_class", wintypes.DWORD),
            ("io_counters", ctypes.c_uint64 * 6),
            ("process_memory_limit", ctypes.c_size_t),
            ("job_memory_limit", ctypes.c_size_t),
            ("peak_process_memory_used", ctypes.c_size_t),
            ("peak_job_memory_used", ctypes.c_size_t),
        ]


class _ProcessTree:
    """
    A running program with the programs that it starts.
    """

    def __init__(self, command: list[str], directory: Path, environment: dict[str, str] | None, output: int | None):
        """
        Start the program.

        Parameters
        ----------
        command : list[str]
            Program and its arguments. No shell is used
        directory : Path
            Working directory
        environment : dict[str, str] | None
            Environment, or None for the present one
        output : int | None
            subprocess.PIPE, or None to share the standard output

        Raises
        ------
        OSError
            If the program cannot be started
        """
        # A program that is stopped must be known, so an interruption has to wait until then.
        _Interruption.is_deferred = True
        try:
            self._start(command, directory, environment, output)
        finally:
            _Interruption.is_deferred = False
        if _Interruption.is_pending:
            _Interruption.is_pending = False
            self.stop()
            raise KeyboardInterrupt


    if os.name == "nt":
        def _start(
            self, command: list[str], directory: Path, environment: dict[str, str] | None, output: int | None
        ) -> None:
            """
            Start the program in a job object, which contains all its children.
            """
            # The job also ends if the command itself is killed.
            self.job = _kernel32.CreateJobObjectW(None, None)
            information = _ExtendedLimitInformation(limit_flags=_KILL_ON_JOB_CLOSE)
            if not self.job or not _kernel32.SetInformationJobObject(
                self.job, _EXTENDED_LIMIT_INFORMATION, ctypes.byref(information), ctypes.sizeof(information)
            ):
                raise ctypes.WinError(ctypes.get_last_error())

            # The program must belong to the job before it can start a child.
            self.process = subprocess.Popen(
                command, cwd=directory, env=environment, stdout=output, creationflags=_CREATE_SUSPENDED
            )
            handle: int = int(self.process._handle)
            if not _kernel32.AssignProcessToJobObject(self.job, handle):
                error: OSError = ctypes.WinError(ctypes.get_last_error())
                self.process.kill()
                raise error
            _ntdll.NtResumeProcess(handle)


        def stop(self) -> None:
            """
            Stop the program and all its children.
            """
            _kernel32.TerminateJobObject(self.job, 1)
            self.process.wait()


        def close(self) -> None:
            """
            Release the job object.
            """
            _kernel32.CloseHandle(self.job)

    else:
        def _start(
            self, command: list[str], directory: Path, environment: dict[str, str] | None, output: int | None
        ) -> None:
            """
            Start the program as the leader of a new session, which contains all its children.
            """
            self.process = subprocess.Popen(
                command, cwd=directory, env=environment, stdout=output, start_new_session=True
            )


        def stop(self) -> None:
            """
            Stop the program and all its children.
            """
            # The number of the group is certain only until the program is reaped, so do not wait before.
            if self.process.returncode is not None:
                return
            for number in [signal.SIGTERM, signal.SIGKILL]:
                try:
                    os.killpg(self.process.pid, number)
                except (ProcessLookupError, PermissionError):
                    # On macOS, a group that has only ended processes gives PermissionError.
                    break
                if number == signal.SIGTERM:
                    time.sleep(_GRACE_PERIOD)
            self.process.wait()


        def close(self) -> None:
            """
            Release nothing, because a session needs no handle.
            """


class _OutputReader(threading.Thread):
    """
    Thread that reads the standard output of a program until it ends.
    """

    def __init__(self, process: subprocess.Popen, is_shown: bool) -> None:
        super().__init__(daemon=True)
        self.process: subprocess.Popen = process
        self.is_shown: bool = is_shown
        self.output: bytearray = bytearray()
        self.start()


    def run(self) -> None:
        """
        Read each part when it arrives.
        """
        assert self.process.stdout is not None
        while part := os.read(self.process.stdout.fileno(), 65536):
            self.output += part
            if not self.is_shown:
                continue

            # Go on reading after an error. Otherwise, the program would wait forever.
            try:
                sys.stdout.buffer.write(part)
                sys.stdout.buffer.flush()
            except OSError:
                self.is_shown = False


def run_program(
    command: list[str],
    directory: Path,
    time_limit: float | None = None,
    environment: dict[str, str] | None = None,
    is_captured: bool = False,
    is_shown: bool = True,
) -> tuple[int, bytes]:
    """
    Run a program until it ends.

    If the time limit is exceeded or any exception occurs, the program is stopped
    together with all programs that it has started.

    Parameters
    ----------
    command : list[str]
        Program and its arguments. No shell is used
    directory : Path
        Working directory
    time_limit : float | None
        Limit in seconds
    environment : dict[str, str] | None
        Environment, or None for the present one
    is_captured : bool
        Whether to return the standard output. Otherwise, it is not redirected
    is_shown : bool
        Whether a captured output is also shown

    Returns
    -------
    tuple[int, bytes]
        Exit code, which is 128 plus the number of the signal that ended the program, and the
        captured output

    Raises
    ------
    OSError
        If the program cannot be started
    TimeLimitExceeded
        If the program was stopped because of the limit
    """
    # Keep the order of the own output and that of the program.
    sys.stdout.flush()
    end: float = time.monotonic() + time_limit if time_limit is not None else float("inf")
    tree = _ProcessTree(command, directory, environment, subprocess.PIPE if is_captured else None)
    try:
        # The output ends when no program can write to it any more.
        reader: _OutputReader | None = _OutputReader(tree.process, is_shown) if is_captured else None
        while reader is not None and reader.is_alive():
            if time.monotonic() >= end:
                raise TimeLimitExceeded
            reader.join(_CHECK_INTERVAL)
        while True:
            try:
                exit_code: int = tree.process.wait(_CHECK_INTERVAL)
                break
            except subprocess.TimeoutExpired:
                if time.monotonic() >= end:
                    raise TimeLimitExceeded from None
    except BaseException:
        tree.stop()
        raise
    finally:
        tree.close()
    return (exit_code if exit_code >= 0 else 128 - exit_code), bytes(reader.output) if reader else b""
