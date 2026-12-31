"""
Tests of the execution and the judgment of tests (RESULT, RUN, and DIRECTIVE-9).

The compiler is taken from the environment variable FC (default: gfortran).
"""

# All cases are compiled into one main program that is written by hand, as a user
# without the fortest command would do. The results are judged from outside, by the
# exit code and the file of --report. The environment variable FORTEST_SAMPLE selects
# another list of tests for the cases that must not be in the list of the others.

import os
import re
import shutil
import subprocess
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

import pytest
from projects import LIBRARY_SOURCES

# Compiler under test, and the other one that directives can name.
COMPILER: str = os.environ.get("FC", "gfortran")
OTHER_COMPILER: str = {"gfortran": "ifx", "ifx": "gfortran"}[COMPILER]

# Flags that report every warning and code outside the standard.
WARNING_FLAGS: dict[str, list[list[str]]] = {
    "gfortran": [
        ["-std=f2018", "-Wall", "-Wextra"],
        ["-std=f2008", "-Wall", "-Wextra"],
    ],
    "ifx": [["-stand", "f18", "-warn", "all"]],
}

# Sets of flags with which all cases are executed. With -g, the backtrace of gfortran
# contains the names of procedures and files.
OPTIMIZATION_FLAGS: dict[str, list[list[str]]] = {
    "gfortran": [["-O0", "-g", "-fcheck=all"], ["-O2"]],
    "ifx": [["-O0", "-g", "-traceback"], ["-O2"]],
}

# Exit code of the runtime error that occurs when a file does not exist.
RUNTIME_ERROR_CODE: int = {"gfortran": 2, "ifx": 29}[COMPILER]

# Exit code if the memory is not sufficient.
ALLOCATION_ERROR_CODE: int = {"gfortran": 1, "ifx": 41}[COMPILER]

# Exit code after abort. Windows has no signals that end another program or that a shell reports.
IS_WINDOWS: bool = os.name == "nt"
ABORT_CODE: int = 3 if IS_WINDOWS else 134

# Name of a directory with blanks and special characters. Windows does not allow quotation marks.
UNUSUAL_NAME: str = "it's $HOME (a) &  b" if IS_WINDOWS else "it's $HOME \"a\"  b"

# Command that succeeds if the current directory contains files of a run.
FIND_FILES_OF_A_RUN: str = "dir /b fortest-* > nul 2>&1" if IS_WINDOWS else "ls -d fortest-* > /dev/null 2>&1"

# Upper limit for one compilation or execution.
COMMAND_TIMEOUT_SECONDS: int = 120

# Header of the report file.
REPORT_HEADER: list[str] = [
    "name", "result", "check_count", "failure_count", "exit_code", "message"
]

# Results that make the whole run fail.
FAILURE_RESULTS: set[str] = {"FAIL", "ERROR", "X_PASS"}

# Statements used in several cases.
PASSING: str = 'call assert_true(.true., "passing")'
FAILING: str = 'call assert_true(.false., "failing")'
UNFINISHED: str = 'write (*, "(A)", advance="no") "unfinished"'
OPEN_MISSING_FILE: str = 'open (newunit=unit, file="missing/file", status="old")'


@dataclass(frozen=True)
class Case:
    """
    One test procedure and its required line in the report.

    Attributes
    ----------
    name : str
        Name of the procedure without "test_"
    body : list[str]
        Statements of the procedure
    result : str
        Required result
    checks : int | None
        Required number of assertions, or None if it must be empty
    failures : int
        Required number of failed assertions
    code : int | str | None
        Required exit code, None if it must be empty, or "any" if it depends on the compiler
    options : str
        Optional arguments of the registration
    message : str
        Text that the message must contain. An empty string requires an empty message
        for PASS, and any message for the others
    """
    name: str
    body: list[str]
    result: str
    checks: int | None = None
    failures: int = 0
    code: int | str | None = None
    options: str = ""
    message: str = ""


ERROR_STOP: str = "error_stop=.true."

# The order matters: some cases check that the preceding one does not affect them.
CASES: list[Case] = [
    # RESULT-1 to RESULT-3 Tests that run to their end.
    Case("all_pass", [PASSING, PASSING], "PASS", 2, options='description="ITEM-1 A description."'),
    Case("pass_then_fail", [PASSING, FAILING], "FAIL", 2, 1),
    Case("fail_then_pass", [FAILING, PASSING], "FAIL", 2, 1),
    Case("two_failures", ['call assert_true(.false., "first of two")', PASSING,
                          'call assert_true(.false., "second of two")'], "FAIL", 3, 2),
    Case("no_assertion", ["continue"], "FAIL", 0, message="No assertion"),

    # RESULT-4 and RESULT-5 Tests that end before their end, and the tests after them.
    Case("error_ends_after_pass", [PASSING, "error stop 3"], "ERROR", code=3),
    Case("error_ends_after_failure", [FAILING, FAILING, "error stop 3"], "ERROR", failures=2, code=3),
    Case("plain_stop_before_assertion", ["stop", FAILING], "ERROR", code=0),
    Case("plain_stop_after_pass", [PASSING, "stop"], "ERROR", code=0),
    Case("follows_early_end", [PASSING], "PASS", 1),
    Case("segmentation_fault", [PASSING, "call cause_segmentation_fault()"], "ERROR", code="any"),
    Case("follows_segmentation_fault", [PASSING, FAILING], "FAIL", 2, 1),
    Case("killed", [PASSING, "call raise_signal(9_c_int)"], "ERROR", code=137),
    Case("runtime_error", [PASSING, OPEN_MISSING_FILE], "ERROR", code=RUNTIME_ERROR_CODE),

    # The output of a test does not affect its result.
    Case("writes_pass_label", ['print "(A)", "[PASS] text"', FAILING], "FAIL", 1, 1),
    Case("writes_fail_label", ['print "(A)", "[FAIL] text"', 'print "(A)", "failure"', PASSING], "PASS", 1),
    Case("writes_much", ["do unit = 1, 20000", 'print "(A)", repeat("x", 100)', "end do", PASSING], "PASS", 1),
    Case("writes_unfinished_line", [PASSING, UNFINISHED], "PASS", 1),
    Case("follows_unfinished_line", [FAILING], "FAIL", 1, 1),

    # RESULT-14 reset_stats does not hide a failure.
    Case("reset_after_failure", [FAILING, "call reset_stats()", PASSING], "FAIL", 2, 1),
    Case("reset_at_end", [PASSING, "call reset_stats()"], "PASS", 1),

    # RESULT-8 and RESULT-9 error_stop tests.
    Case("expected_stop", ["error stop"], "PASS", code="any", options=ERROR_STOP),
    Case("expected_code", [PASSING, "error stop 3"], "PASS", code=3, options=f"{ERROR_STOP}, error_stop_code=3"),
    Case("other_code", ["error stop 4"], "FAIL", code=4, options=f"{ERROR_STOP}, error_stop_code=3", message="3"),
    Case("expected_stop_after_failure", [FAILING, "error stop 3"], "FAIL", failures=1, code=3,
         options=f"{ERROR_STOP}, error_stop_code=3"),
    Case("expected_stop_missing", [PASSING], "FAIL", 1, options=ERROR_STOP),
    Case("expected_stop_missing_with_failure", [FAILING], "FAIL", 1, 1, options=ERROR_STOP),
    Case("expected_message", ['error stop "disk is full"'], "PASS", code="any",
         options=f'{ERROR_STOP}, error_stop_message="is full"'),
    Case("other_message", ['error stop "disk is full"'], "FAIL", code="any",
         options=f'{ERROR_STOP}, error_stop_message="is empty"', message="is empty"),
    Case("code_and_message", ['write (error_unit, "(A)") "disk is full"', "error stop 3"], "PASS", code=3,
         options=f'{ERROR_STOP}, error_stop_code=3, error_stop_message="is full"'),
    Case("code_and_other_message", ['write (error_unit, "(A)") "disk is full"', "error stop 3"], "FAIL", code=3,
         options=f'{ERROR_STOP}, error_stop_code=3, error_stop_message="is empty"'),
    Case("other_code_and_message", ['write (error_unit, "(A)") "disk is full"', "error stop 4"], "FAIL", code=4,
         options=f'{ERROR_STOP}, error_stop_code=3, error_stop_message="is full"'),
    # The text that the runtime library adds is not the message of the test.
    *[
        Case(f"library_text_{number}", [*statements, "error stop 3"], "FAIL", code=3,
             options=f'{ERROR_STOP}, error_stop_code=3, error_stop_message="{message}"', message=message)
        for number, (statements, message) in enumerate([
            ([], "test_library_text_0"),
            ([], "sample.f90"),
            ([], "ERROR"),
            ([], "STOP"),
            ([], "Error"),
            ([], "Backtrace"),
            (["call cause_invalid_operation()"], "IEEE"),
        ])
    ],
    Case("library_text_of_stop", ["stop 3"], "FAIL", code=3, options=f'{ERROR_STOP}, error_stop_message="STOP"'),
    # The text of the test is kept, also if it looks similar.
    *[
        Case(f"kept_text_{number}", [f'write (error_unit, "(A)") {text}', "error stop 3"], "PASS", code=3,
             options=f'{ERROR_STOP}, error_stop_message="{message}"')
        for number, (text, message) in enumerate([
            ('"the ERROR STOP was expected"', "ERROR STOP was"),
            ('"# comment"', "# comment"),
            ('achar(9) // "at the end"', "at the end"),
            ('"first" // new_line("a") // "second"', "second"),
        ])
    ],
    # The standard error is larger than the usual stack, in many lines and in one line.
    Case("large_error_output", ["do unit = 1, 100000", 'write (error_unit, "(A)") repeat("x", 100)', "end do",
                                'error stop "the end"'], "PASS", code="any",
         options=f'{ERROR_STOP}, error_stop_message="the end"'),
    Case("long_error_line", ["do unit = 1, 100000", 'write (error_unit, "(A)", advance="no") repeat("x", 100)',
                             "end do", 'write (error_unit, "(A)") "the end"', "error stop 3"], "PASS", code=3,
         options=f'{ERROR_STOP}, error_stop_message="the end"'),
    # The shell uses 126 and 127 for programs that were not started.
    Case("code_126", ["error stop 126"], "PASS", code=126, options=f"{ERROR_STOP}, error_stop_code=126"),
    Case("code_127", ["error stop 127"], "PASS", code=127, options=f"{ERROR_STOP}, error_stop_code=127"),

    # RESULT-10 Ends that no error_stop test expects.
    Case("expected_stop_is_plain", ["stop"], "ERROR", code=0, options=ERROR_STOP),
    Case("expected_stop_is_plain_after_failure", [FAILING, "stop"], "ERROR", failures=1, code=0, options=ERROR_STOP),
    Case("expected_stop_is_runtime_error", [OPEN_MISSING_FILE], "ERROR", code=RUNTIME_ERROR_CODE,
         options=ERROR_STOP),
    Case("expected_code_is_runtime_error", [OPEN_MISSING_FILE], "ERROR", code=RUNTIME_ERROR_CODE,
         options=f"{ERROR_STOP}, error_stop_code={RUNTIME_ERROR_CODE}"),
    Case("expected_message_is_runtime_error", [OPEN_MISSING_FILE], "ERROR", code=RUNTIME_ERROR_CODE,
         options=f'{ERROR_STOP}, error_stop_message="missing/file"'),
    Case("expected_stop_is_segmentation_fault", ["call cause_segmentation_fault()"], "ERROR", code="any",
         options=ERROR_STOP),
    Case("expected_stop_is_abort", ["call raise_signal(6_c_int)"], "ERROR", code=ABORT_CODE, options=ERROR_STOP),
    Case("expected_code_is_abort", ["call raise_signal(6_c_int)"], "ERROR", code=ABORT_CODE,
         options=f"{ERROR_STOP}, error_stop_code={ABORT_CODE}"),
    Case("expected_stop_is_termination", ["call raise_signal(15_c_int)"], "ERROR", code="any", options=ERROR_STOP),
    Case("expected_stop_is_allocation", ["call allocate_too_much()"], "ERROR", code="any", options=ERROR_STOP),
    Case("expected_code_is_allocation", ["call allocate_too_much()"], "ERROR", code="any",
         options=f"{ERROR_STOP}, error_stop_code={ALLOCATION_ERROR_CODE}"),
    # A text of the user is not mistaken for a failed allocation, and does not hide one.
    Case("allocation_text", ['error stop "Error allocating the work array"'], "PASS", code="any",
         options=f'{ERROR_STOP}, error_stop_message="work array"'),
    Case("allocation_after_text", ['write (error_unit, "(A)") "Error allocating the work array"',
                                   "flush (error_unit)", "call allocate_too_much()"], "ERROR", code="any",
         options=ERROR_STOP),
    # No runtime library can write a message for this signal.
    Case("expected_stop_is_kill", ["call raise_signal(9_c_int)"], "ERROR", code=137, options=ERROR_STOP),
    Case("expected_code_of_signal", ["error stop 137"], "PASS", code=137,
         options=f"{ERROR_STOP}, error_stop_code=137"),
    # Every string is recognized with every compiler.
    *[
        Case(f"error_output_{number}", [f'write (error_unit, "(A)") "{text}"', "error stop 3"], result, code=3,
             options=f"{ERROR_STOP}, error_stop_code=3")
        for number, (text, result) in enumerate([
            ("Fortran runtime error: text", "ERROR"),
            ("forrtl: severe (24): text", "ERROR"),
            ("text Program received signal SIGSEGV", "ERROR"),
            ("text Fortran runtime error: text", "PASS"),
            ("text forrtl: severe", "PASS"),
            ("Operating system error: text", "ERROR"),
            ("Internal Error: text", "ERROR"),
            ("forrtl: error (78): text", "ERROR"),
            ("In file 'a.f90', around line 6: Error allocating 8 bytes", "ERROR"),
            ("Error allocating text, Error allocating 8 bytes", "ERROR"),
            ("8 Error allocating text 8", "PASS"),
            ("text Error allocating", "PASS"),
            ("text Operating system error: text", "PASS"),
            ("text Internal Error: text", "PASS"),
            ("text forrtl: error", "PASS"),
        ])
    ],

    # RESULT-12 stop with a nonzero exit code is the same as error stop.
    Case("stop_with_code", ["stop 3"], "PASS", code=3, options=f"{ERROR_STOP}, error_stop_code=3"),
    Case("stop_with_other_code", ["stop 3"], "FAIL", code=3, options=f"{ERROR_STOP}, error_stop_code=4"),

    # RESULT-13 The standard error of other tests is not used.
    Case("noise_before_stop", ['write (error_unit, "(A)") "noise of another test"',
                               'write (error_unit, "(A)") "Fortran runtime error: noise"', PASSING], "PASS", 1),
    Case("quiet_stop", ["error stop 3"], "PASS", code=3, options=ERROR_STOP),
    Case("noise_before_message", ['write (error_unit, "(A)") "noise of another test"', PASSING], "PASS", 1),
    Case("message_only_in_noise", ["error stop 3"], "FAIL", code=3,
         options=f'{ERROR_STOP}, error_stop_message="noise of another"'),
    Case("noise_in_unstopped", ['write (error_unit, "(A)") "noise of another test"'], "FAIL", 0, options=ERROR_STOP),
    Case("message_only_in_unstopped", ["error stop 3"], "FAIL", code=3,
         options=f'{ERROR_STOP}, error_stop_message="noise of another"'),

    # DIRECTIVE-2 and DIRECTIVE-5 skip.
    Case("directive_skip", ["error stop 3"], "SKIP", 0, options='skip="reason of skip"', message="reason of skip"),
    Case("directive_skip_here", ["error stop 3"], "SKIP", 0,
         options=f'skip="reason of skip", skip_compiler="{COMPILER}"', message="reason of skip"),
    Case("directive_skip_elsewhere", [FAILING], "FAIL", 1, 1,
         options=f'skip="reason of skip", skip_compiler="{OTHER_COMPILER}"'),

    # RESULT-11 skip_test.
    Case("skip_call", ['call skip_test("reason of call")'], "SKIP", 0, message="reason of call"),
    Case("skip_call_after_pass", [PASSING, 'call skip_test("reason of call")'], "SKIP", 1, message="reason of call"),
    Case("skip_call_after_failure", [FAILING, 'call skip_test("reason of call")'], "FAIL", 1, 1),
    Case("skip_call_before_failure", ['call skip_test("reason of call")', FAILING], "FAIL", 1, 1),
    Case("skip_call_then_early_stop", ['call skip_test("reason of call")', "error stop 3"], "ERROR", code=3),
    Case("skip_call_then_plain_stop", ['call skip_test("reason of call")', "stop"], "ERROR", code=0),
    Case("skip_call_in_stop_test", ['call skip_test("reason of call")'], "SKIP", 0, options=ERROR_STOP,
         message="reason of call"),
    Case("skip_call_in_stop_test_after_failure", [FAILING, 'call skip_test("reason of call")'], "FAIL", 1, 1,
         options=ERROR_STOP),
    Case("skip_call_then_expected_stop", ['call skip_test("reason of call")', "error stop 3"], "PASS", code=3,
         options=ERROR_STOP),
    Case("skip_call_in_x_fail", ['call skip_test("reason of call")'], "SKIP", 0, options='x_fail="known"',
         message="reason of call"),
    Case("skip_call_in_x_fail_after_failure", [FAILING, 'call skip_test("reason of call")'], "X_FAIL", 1, 1,
         options='x_fail="known"', message="known"),
    Case("skip_call_with_line_break", ['call skip_test("tab" // achar(9) // "and" // new_line("a") // "end 1 1 0")'],
         "SKIP", 0, message="tab and end 1 1 0"),
    Case("skip_call_with_long_reason", ['call skip_test(repeat("long ", 200) // "reason")'], "SKIP", 0,
         message="long " * 200 + "reason"),
    Case("follows_skip_call", ["continue"], "FAIL", 0),

    # DIRECTIVE-1, DIRECTIVE-5, and RESULT-6 x_fail.
    Case("x_fail_failure", [FAILING], "X_FAIL", 1, 1, options='x_fail="known defect"', message="known defect"),
    Case("x_fail_error", ["error stop 3"], "X_FAIL", code=3, options='x_fail="known defect"', message="known defect"),
    Case("x_fail_segmentation_fault", ["call cause_segmentation_fault()"], "X_FAIL", code="any",
         options='x_fail="known defect"', message="known defect"),
    Case("x_fail_no_assertion", ["continue"], "X_FAIL", 0, options='x_fail="known defect"', message="known defect"),
    Case("x_fail_pass", [PASSING], "X_PASS", 1, options='x_fail="known defect"', message="known defect"),
    Case("x_fail_here", [FAILING], "X_FAIL", 1, 1,
         options=f'x_fail="known defect", x_fail_compiler="{COMPILER}"', message="known defect"),
    Case("x_fail_elsewhere_failure", [FAILING], "FAIL", 1, 1,
         options=f'x_fail="known defect", x_fail_compiler="{OTHER_COMPILER}"'),
    Case("x_fail_elsewhere_pass", [PASSING], "PASS", 1,
         options=f'x_fail="known defect", x_fail_compiler="{OTHER_COMPILER}"'),

    # DIRECTIVE-9 Several directives.
    Case("both_stop", ["error stop 3"], "X_PASS", code=3, options=f'{ERROR_STOP}, x_fail="known defect"'),
    Case("both_no_stop", [PASSING], "X_FAIL", 1, options=f'{ERROR_STOP}, x_fail="known defect"'),
    Case("both_other_code", ["error stop 4"], "X_FAIL", code=4,
         options=f'{ERROR_STOP}, error_stop_code=3, x_fail="known defect"'),
    Case("both_runtime_error", [OPEN_MISSING_FILE], "X_FAIL", code=RUNTIME_ERROR_CODE,
         options=f'{ERROR_STOP}, x_fail="known defect"'),
    Case("all_directives", ["error stop 3"], "SKIP", 0,
         options=f'{ERROR_STOP}, skip="reason of skip", x_fail="known defect"', message="reason of skip"),

    # RUN-14 The previous report is deleted before the tests are executed.
    Case("report_is_deleted", ['inquire (file="report.tsv", exist=is_found)',
                               'call assert_false(is_found, "report exists")'], "PASS", 1),

    # The last tests end before their end.
    Case("final_first", ["error stop 3"], "ERROR", code=3),
    Case("final_second", ["call cause_segmentation_fault()"], "ERROR", code="any"),
    Case("final_third", ["stop"], "ERROR", code=0),
]

# On Windows, these signals do not exist, or end a program like error stop with exit code 3.
if IS_WINDOWS:
    CASES = [
        case for case in CASES
        if case.name not in ("killed", "expected_stop_is_termination", "expected_stop_is_kill")
    ]

# Names of the tests in the report. One more module has a test with the same name.
OTHER_MODULE_CASES: list[Case] = [
    Case("all_pass", [FAILING, PASSING, PASSING, PASSING], "FAIL", 4, 1),
]
EXPECTED: dict[str, Case] = {
    **{f"test_other.test_{case.name}": case for case in OTHER_MODULE_CASES},
    **{f"test_cases.test_{case.name}": case for case in CASES},
}

# Lists of tests that are selected with FORTEST_SAMPLE.
# They damage the records in the working directory, or are registered wrongly.
SAMPLES: dict[str, list[Case]] = {
    # The record of the end cannot be written.
    "records_deleted": [Case("one", ['call run_shell("rm $f")', PASSING], "")],
    # The failure cannot be recorded, because the relative path of the records is not
    # valid in another directory. The test then ends as expected.
    "failure_not_recorded": [
        Case("one", ['unit = change_directory("/" // c_null_char)', FAILING, "error stop 3"], "", options=ERROR_STOP),
    ],
    "records_unreadable": [
        Case("one", ["call run_shell(\"echo unknown >> $f\")", PASSING], ""),
    ],
    # The failure of the first test disappears. sed of macOS needs a suffix for the original file.
    "failure_lost": [
        Case("one", [FAILING, PASSING], ""),
        Case("two", ["call run_shell(\"sed -i.old '/^failure/d' $f && rm $f.old\")", PASSING], ""),
    ],
    # The whole first test disappears.
    "test_lost": [
        Case("one", [FAILING], ""),
        Case("two", ["call run_shell(\"sed -i.old '/^start 1$/d;/^failure/d;/^end 1 /d' $f && rm $f.old\")",
                     PASSING], ""),
    ],
    # The child fails after the end of its last test.
    "failure_at_exit": [Case("one", ["call fail_at_exit()", PASSING], "")],
    # RUN-13 No file of the run is in the current directory.
    "other_directory": [
        Case("one", [f'call execute_command_line("{FIND_FILES_OF_A_RUN}", exitstat=unit)',
                     'call assert_true(unit /= 0, "nothing in the current directory")'], "PASS", 1),
    ],
    "empty": [],
    "unknown_compiler": [Case("one", [PASSING], "", options='x_fail="reason", x_fail_compiler="gfotran"')],
    "unknown_skip_compiler": [Case("one", [PASSING], "", options='skip="reason", skip_compiler="gcc"')],
    "no_x_fail_reason": [Case("one", [PASSING], "", options='x_fail=" "')],
    "no_skip_reason": [Case("one", [PASSING], "", options='skip=""')],
    "compiler_without_directive": [Case("one", [PASSING], "", options=f'skip_compiler="{COMPILER}"')],
    "code_without_error_stop": [Case("one", ["error stop 3"], "", options="error_stop_code=3")],
    "message_without_error_stop": [Case("one", [PASSING], "", options='error_stop_message="text"')],
    # Tests that --no-isolation can execute.
    "one_process": [
        Case("good", [PASSING], "PASS", 1),
        Case("bad", [FAILING, "call reset_stats()", PASSING], "FAIL", 2, 1),
        Case("empty", ["continue"], "FAIL", 0),
        Case("stops", ["error stop 3"], "SKIP", 0, options=ERROR_STOP),
        Case("known", [FAILING], "X_FAIL", 1, 1, options='x_fail="known defect"', message="known defect"),
        Case("omitted", ["error stop 3"], "SKIP", 0, options='skip="reason of skip"', message="reason of skip"),
        Case("called", ['call skip_test("reason of call")'], "SKIP", 0, message="reason of call"),
    ],
    # The whole output is compared with DISPLAY. The messages are complete. The names of the failed
    # assertions of one test must not appear in the next one, which has fewer of them.
    "display": [
        Case("described", [PASSING], "PASS", 1,
             options='description="first" // achar(9) // "second" // new_line("a") // "third"'),
        Case("eleven", ["do unit = 1, 11", "call assert_true(.false., achar(64 + unit))", "end do"], "FAIL", 11, 11,
             message="11 of 11 assertions failed"),
        Case("one", [PASSING, FAILING, UNFINISHED], "FAIL", 2, 1, options='description="Only one fails."',
             message="1 of 2 assertions failed"),
        Case("ten", ["do unit = 1, 10", "call assert_true(.false., achar(64 + unit))", "end do"], "FAIL", 10, 10,
             message="10 of 10 assertions failed"),
        Case("fifteen", ["do unit = 1, 15", "call assert_true(.false., achar(64 + unit))", "end do"], "FAIL", 15, 15,
             message="15 of 15 assertions failed"),
        # Names that look like other records, or that would be divided into several ones.
        Case("names", ['call assert_true(.false., "")', 'call assert_true(.false., "end 1 1 0")',
                       'call assert_true(.false., "skip reason")', 'call assert_true(.false., "failure  ")',
                       'call assert_true(.false., "a" // achar(9) // "b" // new_line("a") // "end 6 5 5")', PASSING],
             "FAIL", 6, 5, message="5 of 6 assertions failed"),
        Case("kinds", ['call assert_array_equal([1, 2], [1, 3], "values")',
                       'call assert_array_equal([1, 2], [1], "sizes")',
                       'call assert_equal(1.0, 1.0, "tolerance", tol=-1.0)',
                       'call assert_equal(1, 2, "scalar")'], "FAIL", 4, 4, message="4 of 4 assertions failed"),
        Case("empty", ["continue"], "FAIL", 0, message="No assertion was executed"),
        Case("known", [FAILING], "X_FAIL", 1, 1, options='x_fail="known defect"',
             message="known defect (1 of 1 assertions failed)"),
        Case("fixed", [PASSING], "X_PASS", 1, options='x_fail="known defect"',
             message="The test passed, although it is marked as x_fail: known defect"),
        Case("omitted", [FAILING], "SKIP", 0, options='description="Omitted.", skip="reason of skip"',
             message="reason of skip"),
        Case("called", ['call skip_test("reason of call")'], "SKIP", 0, message="reason of call"),
        Case("last", [PASSING], "PASS", 1),
    ],
    # The same for tests that need child processes.
    "early_ends": [
        Case("stops", [FAILING, PASSING, 'call assert_true(.false., "second")', "error stop 3"], "ERROR", failures=2,
             code=3, message="The test ended before its end with exit code 3"),
        Case("stops_later", ["do unit = 1, 11", "call assert_true(.false., achar(64 + unit))", "end do", "stop"],
             "ERROR", failures=11, code=0, message="The test ended before its end with exit code 0"),
        Case("expected_after_failure", [FAILING, "error stop 3"], "FAIL", failures=1, code=3, options=ERROR_STOP,
             message="1 assertions failed before the end"),
        # The heading is a line of its own, also if the previous process has not finished its line.
        Case("unfinished_stop", [PASSING, UNFINISHED, "error stop 3"], "PASS", code=3, options=ERROR_STOP),
        Case("unfinished_end", [PASSING, UNFINISHED], "PASS", 1),
        Case("expected", ["error stop 3"], "PASS", code=3, options=ERROR_STOP),
        Case("unfinished_error", [PASSING, UNFINISHED, "error stop 3"], "ERROR", code=3,
             message="The test ended before its end with exit code 3"),
        Case("known", [FAILING, "error stop 3"], "X_FAIL", failures=1, code=3, options='x_fail="known defect"',
             message="known defect (The test ended before its end with exit code 3)"),
    ],
    "long_name": [
        Case("one", ['call assert_true(.false., repeat("long ", 20000) // "name")', PASSING], "FAIL", 2, 1),
    ],
    "all_pass": [Case("one", [PASSING], "PASS", 1), Case("two", [PASSING], "PASS", 1)],
}


def show_failures(count: int) -> str:
    """
    Create the lines of failed assertions whose names are the first letters.
    """
    return "".join(f"  [FAIL] {chr(65 + number)}\n         Expected TRUE, got FALSE\n" for number in range(count))


# The ten names that are listed at most.
TEN_NAMES: str = "".join(f"    - {letter}\n" for letter in "ABCDEFGHIJ")

# Outputs of the samples "display" and "early_ends" (RUN-2, RUN-12, RUN-15, and RESULT-15).
DISPLAY: str = f"""
test_display.test_described: first second third
  [PASS] passing

test_display.test_eleven
{show_failures(11)}
test_display.test_one: Only one fails.
  [PASS] passing
  [FAIL] failing
         Expected TRUE, got FALSE
unfinished
test_display.test_ten
{show_failures(10)}
test_display.test_fifteen
{show_failures(15)}
test_display.test_names
  [FAIL] 
         Expected TRUE, got FALSE
  [FAIL] end 1 1 0
         Expected TRUE, got FALSE
  [FAIL] skip reason
         Expected TRUE, got FALSE
  [FAIL] failure
         Expected TRUE, got FALSE
  [FAIL] a\tb
end 6 5 5
         Expected TRUE, got FALSE
  [PASS] passing

test_display.test_kinds
  [FAIL] values
         Arrays differ at index 2: expected = 3 vs actual = 2 (1 of 2 elements differ)
  [FAIL] sizes
         Array sizes differ: expected = 1 vs actual = 2
  [FAIL] tolerance
         Invalid tolerance (negative, NaN, or infinite): tol = -1.00000000E+000, rtol = 0.00000000E+000
  [FAIL] scalar
         expected = 2 vs actual = 1

test_display.test_empty

test_display.test_known
  [FAIL] failing
         Expected TRUE, got FALSE

test_display.test_fixed
  [PASS] passing

test_display.test_called

test_display.test_last
  [PASS] passing

Results
[FAIL] test_display.test_eleven
    11 of 11 assertions failed
{TEN_NAMES}    - and 1 more
[FAIL] test_display.test_one: Only one fails.
    1 of 2 assertions failed
    - failing
[FAIL] test_display.test_ten
    10 of 10 assertions failed
{TEN_NAMES}[FAIL] test_display.test_fifteen
    15 of 15 assertions failed
{TEN_NAMES}    - and 5 more
[FAIL] test_display.test_names
    5 of 6 assertions failed
    - 
    - end 1 1 0
    - skip reason
    - failure
    - a b end 6 5 5
[FAIL] test_display.test_kinds
    4 of 4 assertions failed
    - values
    - sizes
    - tolerance
    - scalar
[FAIL] test_display.test_empty
    No assertion was executed
[X_FAIL] test_display.test_known
    known defect (1 of 1 assertions failed)
[X_PASS] test_display.test_fixed
    The test passed, although it is marked as x_fail: known defect
[SKIP] test_display.test_omitted: Omitted.
    reason of skip
[SKIP] test_display.test_called
    reason of call

Total: 13
PASS: 2
FAIL: 7
ERROR: 0
X_FAIL: 1
X_PASS: 1
SKIP: 2
"""
EARLY_ENDS: str = f"""
test_early_ends.test_stops
  [FAIL] failing
         Expected TRUE, got FALSE
  [PASS] passing
  [FAIL] second
         Expected TRUE, got FALSE

test_early_ends.test_stops_later
{show_failures(11)}
test_early_ends.test_expected_after_failure
  [FAIL] failing
         Expected TRUE, got FALSE

test_early_ends.test_unfinished_stop
  [PASS] passing
unfinished
test_early_ends.test_unfinished_end
  [PASS] passing
unfinished
test_early_ends.test_expected

test_early_ends.test_unfinished_error
  [PASS] passing
unfinished
test_early_ends.test_known
  [FAIL] failing
         Expected TRUE, got FALSE

Results
[ERROR] test_early_ends.test_stops
    The test ended before its end with exit code 3
    - failing
    - second
[ERROR] test_early_ends.test_stops_later
    The test ended before its end with exit code 0
{TEN_NAMES}    - and 1 more
[FAIL] test_early_ends.test_expected_after_failure
    1 assertions failed before the end
    - failing
[ERROR] test_early_ends.test_unfinished_error
    The test ended before its end with exit code 3
[X_FAIL] test_early_ends.test_known
    known defect (The test ended before its end with exit code 3)

Total: 8
PASS: 3
FAIL: 1
ERROR: 3
X_FAIL: 1
X_PASS: 0
SKIP: 0
"""

# Number of tests of the sample "many".
MANY_COUNT: int = 1000


def remove_colors(output: str) -> str:
    """
    Remove the escape sequences of the colors from an output.
    """
    return re.sub(r"\x1b\[[0-9;]*m", "", output)


def create_module(name: str, cases: list[Case]) -> str:
    """
    Create a module with one test procedure for each case.

    Parameters
    ----------
    name : str
        Name of the module
    cases : list[Case]
        Cases to include

    Returns
    -------
    str
        Source code
    """
    procedures: str = "".join(
        f"\n    subroutine test_{case.name}()\n"
        "        integer :: unit\n"
        "        logical :: is_found\n\n"
        + "".join(f"        {statement}\n" for statement in case.body)
        + "    end subroutine\n"
        for case in cases
    )
    return f"""module {name}
    use, intrinsic :: iso_c_binding, only : c_int, c_null_char
    use, intrinsic :: iso_fortran_env, only : error_unit
    use fortest_assertions
    use sample_tools
    implicit none
contains
{procedures}end module

"""


def create_registration(module: str, cases: list[Case]) -> str:
    """
    Create the statements that register the cases of a module.

    Parameters
    ----------
    module : str
        Name of the module
    cases : list[Case]
        Cases to register

    Returns
    -------
    str
        Source code
    """
    return "".join(
        f'        call tests%add("{module}.test_{case.name}", {module}_{number}'
        + (f", &\n            {case.options}" if case.options else "")
        + ")\n"
        for number, case in enumerate(cases)
    )


def create_program() -> str:
    """
    Create the main program with all lists of tests, and the modules that it uses.

    Returns
    -------
    str
        Source code
    """
    # The two modules of the usual list, and one module for each sample.
    modules: dict[str, list[Case]] = {
        "test_other": OTHER_MODULE_CASES,
        "test_cases": CASES,
        **{f"test_{name}": cases for name, cases in SAMPLES.items() if cases},
    }

    # Rename the procedures, because their names are not unique.
    uses: str = "".join(
        f"    use {module}, only : {module}_{number} => test_{case.name}\n"
        for module, cases in modules.items()
        for number, case in enumerate(cases)
    )
    branches: str = "".join(
        f'    case ("{name}")\n{create_registration(f"test_{name}", cases)}'
        for name, cases in SAMPLES.items()
    )

    return f"""module sample_tools
    use, intrinsic :: iso_c_binding
    implicit none

    interface
        subroutine raise_signal(signal) bind(c, name="raise")
            import :: c_int
            integer(c_int), value :: signal
        end subroutine

        function atexit(handler) result(status) bind(c, name="atexit")
            import :: c_funptr, c_int
            type(c_funptr), value :: handler
            integer(c_int) :: status
        end function

        function change_directory(path) result(status) bind(c, name="chdir")
            import :: c_char, c_int
            character(kind=c_char), intent(in) :: path(*)
            integer(c_int) :: status
        end function

        subroutine exit_at_once(code) bind(c, name="_exit")
            import :: c_int
            integer(c_int), value :: code
        end subroutine
    end interface
contains

    subroutine cause_segmentation_fault()
        integer, pointer :: invalid

        call c_f_pointer(transfer(8_c_intptr_t, c_null_ptr), invalid)
        invalid = 1
    end subroutine

    subroutine cause_invalid_operation()
        real, volatile :: zero

        zero = 0.0
        zero = zero / zero
    end subroutine

    subroutine allocate_too_much()
        integer, allocatable :: large(:)

        allocate (large(100000000000000000_c_int64_t))
        large(1) = 1
        print *, large(1)
    end subroutine

    subroutine run_shell(command)
        character(len=*), intent(in) :: command

        call execute_command_line("for f in fortest-*/records; do " // command // "; done")
    end subroutine

    subroutine exit_handler() bind(c)
        call exit_at_once(5_c_int)
    end subroutine

    subroutine fail_at_exit()
        integer(c_int) :: status

        status = atexit(c_funloc(exit_handler))
    end subroutine
end module

{"".join(create_module(name, cases) for name, cases in modules.items())}
program sample
    use fortest_runner, only : run_tests, test_list_type
{uses}    implicit none

    type(test_list_type) :: tests
    character(len=50) :: sample_name
    character(len=30) :: test_name
    integer :: number

    call get_environment_variable("FORTEST_SAMPLE", sample_name)
    select case (sample_name)
{branches}    case ("many")
        do number = 1, {MANY_COUNT}
            write (test_name, "(A,I0)") "test_many.test_", number
            call tests%add(trim(test_name), test_one_process_0)
        end do
    case default
{create_registration("test_other", OTHER_MODULE_CASES)}{create_registration("test_cases", CASES)}    end select

    call run_tests(tests)
end program
"""


@dataclass(frozen=True)
class Run:
    """
    Result of one execution.

    Attributes
    ----------
    exit_code : int
        Exit code
    output : str
        Standard output
    error_output : str
        Standard error
    report : list[list[str]] | None
        Lines of the report without the header, or None if there is no report
    """
    exit_code: int
    output: str = field(repr=False)
    error_output: str = field(repr=False)
    report: list[list[str]] | None = field(default=None, repr=False)

    @property
    def excerpt(self) -> str:
        """
        End of both outputs, for the message of a failed test.

        The whole outputs have many megabytes, and many tests may fail at once.
        """
        return f"{self.output[-2000:]}\n{self.error_output[-2000:]}"


@pytest.fixture(scope="module", params=OPTIMIZATION_FLAGS[COMPILER], ids=" ".join)
def executable(request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory) -> Path:
    """
    Build the program with one set of optimization flags.
    """
    # Write the program.
    directory: Path = tmp_path_factory.mktemp("runner")
    source: Path = directory / "sample.f90"
    source.write_text(create_program())

    # Build it together with the library.
    result: Path = directory / "sample.exe"
    completed = subprocess.run(
        [COMPILER, *request.param, *map(str, LIBRARY_SOURCES), str(source), "-o", str(result)],
        cwd=directory, capture_output=True, encoding="utf-8", errors="backslashreplace", timeout=COMMAND_TIMEOUT_SECONDS,
    )
    if completed.returncode != 0:
        raise RuntimeError(f"The program was not built:\n{completed.stdout}{completed.stderr}")
    return result


def execute(
    executable: Path,
    directory: Path,
    *arguments: str,
    sample: str = "",
    report_name: str = "report.tsv",
    environment: dict[str, str] | None = None,
    shown_path: str | None = None,
) -> Run:
    """
    Execute the program with a report, and check that no other file remains.

    Parameters
    ----------
    executable : Path
        Program to execute
    directory : Path
        Working directory
    *arguments : str
        Arguments of the program
    sample : str
        List of tests, or an empty string for the usual one
    report_name : str
        Name of the report file, or an empty string for no report
    environment : dict[str, str] | None
        Additional environment variables
    shown_path : str | None
        Path that the program receives as its own, if it is not the real one

    Returns
    -------
    Run
        Outputs, exit code, and report
    """
    # The environment of the caller must not affect the colors.
    variables: dict[str, str] = {
        name: value for name, value in os.environ.items() if name != "NO_COLOR"
    }
    variables.update({"FORTEST_SAMPLE": sample}, **(environment or {}))

    # Execute it.
    report_arguments: list[str] = ["--report", report_name] if report_name else []
    completed = subprocess.run(
        [shown_path or str(executable), *arguments, *report_arguments],
        executable=str(executable), cwd=directory, env=variables,
        capture_output=True, encoding="utf-8", errors="backslashreplace", timeout=COMMAND_TIMEOUT_SECONDS,
    )

    # Read the report. Every line must have all columns.
    report: list[list[str]] | None = None
    report_path: Path = directory / report_name
    if report_name and report_path.is_file():
        header, *rows = [
            line.split("\t") for line in report_path.read_text(encoding="utf-8").removesuffix("\n").split("\n")
        ]
        assert header == REPORT_HEADER
        assert all(len(row) == len(REPORT_HEADER) for row in rows), rows
        report = rows
    return Run(completed.returncode, completed.stdout, completed.stderr, report)


def list_temporary_files(directory: Path) -> list[str]:
    """
    List the files that a run has left behind.

    Parameters
    ----------
    directory : Path
        Working directory of the run

    Returns
    -------
    list[str]
        Names of all files except reports
    """
    return [path.name for path in directory.iterdir() if path.suffix != ".tsv"]


def check_row(row: list[str], name: str, case: Case) -> None:
    """
    Compare one line of the report with its case.

    Parameters
    ----------
    row : list[str]
        Columns of the line
    name : str
        Required name
    case : Case
        Required values
    """
    # Compare the columns that have exactly one correct value.
    assert row[0] == name
    assert row[1] == case.result, row
    assert row[2] == ("" if case.checks is None else str(case.checks)), row
    assert row[3] == str(case.failures), row

    # Some exit codes depend on the compiler.
    if case.code == "any":
        assert int(row[4]) != 0, row
    else:
        assert row[4] == ("" if case.code is None else str(case.code)), row

    # Every result except PASS has a reason.
    assert case.message in row[5], row
    assert (row[5] == "") == (case.result == "PASS"), row


def check_counts(run: Run, cases: list[Case]) -> None:
    """
    Check the counts at the end of the output (RUN-2) and the exit code (RUN-1).

    Parameters
    ----------
    run : Run
        Result of the execution
    cases : list[Case]
        All selected cases
    """
    # Read the last lines, which are the total and one line for each result.
    output: str = remove_colors(run.output)
    counts: dict[str, int] = {
        name: int(count)
        for name, count in re.findall(r"^([A-Z_]+|Total): +(\d+)$", "\n".join(output.splitlines()[-9:]), re.M)
    }
    names: list[str] = ["PASS", "FAIL", "ERROR", "X_FAIL", "X_PASS", "SKIP"]
    required: dict[str, int] = {
        name: sum(case.result == name for case in cases) for name in names
    }
    assert counts == {**required, "Total": len(cases)}, output[-1000:]

    # Any failure makes the whole run fail.
    is_failed: bool = any(case.result in FAILURE_RESULTS for case in cases)
    assert run.exit_code == (1 if is_failed else 0)


@pytest.fixture(scope="module")
def full_run(executable: Path, tmp_path_factory: pytest.TempPathFactory) -> Run:
    """
    Execute all cases in one run. A previous report exists.
    """
    directory: Path = tmp_path_factory.mktemp("full")
    (directory / "report.tsv").write_text("previous\n")
    run = execute(executable, directory)

    # RUN-9 No temporary file remains.
    assert list_temporary_files(directory) == []
    return run


@pytest.mark.parametrize("name", EXPECTED)
def test_result(executable: Path, full_run: Run, tmp_path: Path, name: str) -> None:
    """
    RESULT-1 to RESULT-14 Each test has the required result among others and alone.
    """
    # The result among all others.
    assert full_run.report is not None, full_run.excerpt
    rows = [row for row in full_run.report if row[0] == name]
    assert len(rows) == 1
    check_row(rows[0], name, EXPECTED[name])

    # RUN-3 The filter also selects longer names that contain this one.
    selected: list[str] = [other for other in EXPECTED if name in other]
    run = execute(executable, tmp_path, "--filter", name)
    assert run.report is not None, run.excerpt
    assert [row[0] for row in run.report] == selected
    for row in run.report:
        check_row(row, row[0], EXPECTED[row[0]])

    # RUN-1 The exit code depends only on these results.
    check_counts(run, [EXPECTED[other] for other in selected])
    assert list_temporary_files(tmp_path) == []


def test_all_tests_are_executed(full_run: Run) -> None:
    """
    RESULT-5, RUN-2, RUN-8 All tests are reported once, in the order of the list.
    """
    assert full_run.report is not None
    assert [row[0] for row in full_run.report] == list(EXPECTED)
    check_counts(full_run, list(EXPECTED.values()))


def test_each_test_is_executed_once(full_run: Run) -> None:
    """
    RESULT-5, RUN-12 No test is executed twice, and only skipped tests are not executed.
    """
    # The heading is a whole line, also after an unfinished line of another test. The results at
    # the end contain the same lines, but do not show that a test was executed.
    output: str = remove_colors(full_run.output)
    headings: list[str] = re.findall(
        r"^(test_\w+\.test_\w+)(?:: .*)?$", output[:output.rindex("\nResults\n")], re.M
    )

    # skip_test is called by the test itself, so only the directive prevents the execution.
    required: dict[str, int] = {
        name: 0 if case.result == "SKIP" and 'skip="' in case.options else 1
        for name, case in EXPECTED.items()
    }
    counts: Counter[str] = Counter(headings)
    assert {name: counts[name] for name in EXPECTED} == required
    assert 0 in required.values()

    # No other test is executed, and the order is that of the list.
    assert headings == [name for name, count in required.items() if count == 1]


def test_shown_results(full_run: Run) -> None:
    """
    RESULT-2, RESULT-7, DIRECTIVE-7 Failures, reasons, and descriptions are shown.
    """
    output, results = remove_colors(full_run.output).rsplit("\nResults\n", 1)

    # All failed assertions of a test are shown.
    assert "[FAIL] first of two" in output
    assert "[FAIL] second of two" in output

    # The heading contains the description, and the results contain the reasons.
    assert re.search(r"^test_cases\.test_all_pass: ITEM-1 A description\.$", output, re.M)
    for reason in ["reason of skip", "reason of call", "known defect"]:
        assert reason in results

    # RUN-2 The results contain all tests except for those with PASS, in the order of the list.
    assert re.findall(r"^\[([A-Z_]+)\] (test_\w+\.test_\w+)$", results, re.M) == [
        (case.result, name) for name, case in EXPECTED.items() if case.result != "PASS"
    ]

    # The standard error of the tests stays visible.
    assert "noise of another test" in full_run.error_output
    assert "disk is full" in full_run.error_output


@pytest.mark.parametrize(("sample", "arguments", "required"), [
    ("display", [], DISPLAY),
    ("display", ["--no-isolation"], DISPLAY),
    ("early_ends", [], EARLY_ENDS),
], ids=["isolation", "no_isolation", "early_ends"])
def test_whole_output(
    executable: Path, tmp_path: Path, sample: str, arguments: list[str], required: str
) -> None:
    """
    RUN-2, RUN-12, RUN-15, RESULT-15 The headings, the assertions, and the results are shown as specified.
    """
    run = execute(executable, tmp_path, *arguments, sample=sample)
    output: str = remove_colors(run.output)
    if arguments:
        notice, output = output.split("\n", 1)
        assert "cannot be detected" in notice

    # A compiler may finish the line itself at the end of a process, which leaves an empty line.
    if sample == "early_ends":
        output = output.replace("\nunfinished\n\n", "\nunfinished\n")
    assert output == required

    # RUN-1, RUN-8 The report and the exit code are not affected by the display.
    cases: list[Case] = SAMPLES[sample]
    assert run.report is not None and len(run.report) == len(cases)
    for row, case in zip(run.report, cases):
        check_row(row, f"test_{sample}.test_{case.name}", case)
        assert row[5] == case.message
    check_counts(run, cases)


@pytest.mark.parametrize(("arguments", "count"), [([], 2), (["--filter", "test_two"], 1)], ids=["all", "one"])
def test_only_passing_tests(executable: Path, tmp_path: Path, arguments: list[str], count: int) -> None:
    """
    RUN-2 The counts follow directly if every test has passed.
    """
    run = execute(executable, tmp_path, *arguments, sample="all_pass")
    assert run.exit_code == 0
    assert remove_colors(run.output).endswith(
        f"\n  [PASS] passing\n\nResults\nTotal: {count}\nPASS: {count}\nFAIL: 0\nERROR: 0\n"
        "X_FAIL: 0\nX_PASS: 0\nSKIP: 0\n"
    )


def test_only_one_failing_test(executable: Path, tmp_path: Path) -> None:
    """
    RUN-2, RESULT-15 A single selected test is shown with its failed assertion.
    """
    run = execute(executable, tmp_path, "--filter", "test_one", sample="display")
    assert remove_colors(run.output) == """
test_display.test_one: Only one fails.
  [PASS] passing
  [FAIL] failing
         Expected TRUE, got FALSE
unfinished
Results
[FAIL] test_display.test_one: Only one fails.
    1 of 2 assertions failed
    - failing

Total: 1
PASS: 0
FAIL: 1
ERROR: 0
X_FAIL: 0
X_PASS: 0
SKIP: 0
"""


@pytest.mark.parametrize("arguments", [[], ["--no-isolation"]], ids=["isolation", "no_isolation"])
def test_long_name(executable: Path, tmp_path: Path, arguments: list[str]) -> None:
    """
    RESULT-15 The name of an assertion can have any length.
    """
    run = execute(executable, tmp_path, *arguments, sample="long_name")
    name: str = "long " * 20000 + "name"
    lines: list[str] = remove_colors(run.output).splitlines()
    assert f"  [FAIL] {name}" in lines
    assert f"    - {name}" in lines
    assert run.report is not None
    check_row(run.report[0], "test_long_name.test_one", SAMPLES["long_name"][0])
    check_counts(run, SAMPLES["long_name"])


@pytest.mark.skipif(IS_WINDOWS, reason="needs a signal that Windows does not have")
def test_name_is_shown_before_execution(executable: Path, tmp_path: Path) -> None:
    """
    RUN-12 The heading is shown, although the test is killed without flushing its output.
    """
    # gfortran writes every line at once to a pipe, but not to a file. Only a file shows a missing flush.
    output_path: Path = tmp_path / "output.txt"
    with output_path.open("wb") as file:
        subprocess.run(
            [str(executable), "--no-color", "--filter", "test_cases.test_killed"],
            cwd=tmp_path, stdout=file, stderr=subprocess.DEVNULL, timeout=COMMAND_TIMEOUT_SECONDS,
        )

    # The heading stands before the results.
    assert output_path.read_text().startswith("\ntest_cases.test_killed\n")


@pytest.mark.parametrize("pattern", ["test_final_", "test_x_fail_error", "test_directive_skip_here"])
def test_only_unusual_ends(executable: Path, tmp_path: Path, pattern: str) -> None:
    """
    RESULT-5, RUN-2 The counts are complete, although no test runs to its end.
    """
    run = execute(executable, tmp_path, "--filter", pattern)

    # Compare with the cases that the filter selects.
    cases: list[Case] = [case for name, case in EXPECTED.items() if pattern in name]
    assert cases
    assert run.report is not None and len(run.report) == len(cases)
    check_counts(run, cases)


def test_list(executable: Path, tmp_path: Path) -> None:
    """
    RUN-4 --list shows the names, also together with --filter, and runs nothing.
    """
    # All names.
    run = execute(executable, tmp_path, "--list")
    assert (run.exit_code, run.output.splitlines()) == (0, list(EXPECTED))
    assert run.report is None

    # Selected names.
    run = execute(executable, tmp_path, "--list", "--filter", "test_other.")
    assert (run.exit_code, run.output.splitlines()) == (0, ["test_other.test_all_pass"])


@pytest.mark.parametrize("arguments", [
    ["--unknown"], ["word"], [""], ["--child"], ["--run-child", "missing"],
    ["--filter"], ["--report"], ["--work-directory"],
    ["--filter", "--list"], ["--filter", "a", "--filter", "b"],
    ["--filter", "no such test"], ["--filter", "test_all_pass "],
    ["--report", "missing/report.tsv"], ["--report", ""], ["--report", "."],
    pytest.param(["--work-directory", "missing"], marks=pytest.mark.xfail(
        IS_WINDOWS, strict=True, reason="mkdir of Windows also creates the missing directory"
    )),
], ids=" ".join)
def test_wrong_arguments(executable: Path, tmp_path: Path, arguments: list[str]) -> None:
    """
    RUN-3, RUN-6 Wrong arguments and a filter without tests give exit code 2.
    """
    run = execute(executable, tmp_path, *arguments, report_name="")

    # The problem is explained, and no test is executed.
    assert run.exit_code == 2
    assert "fortest: " in run.error_output
    assert "passing" not in run.output
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("sample", [
    "empty", "unknown_compiler", "unknown_skip_compiler", "no_x_fail_reason", "no_skip_reason",
    "compiler_without_directive", "code_without_error_stop", "message_without_error_stop",
])
def test_wrong_registration(executable: Path, tmp_path: Path, sample: str) -> None:
    """
    RUN-1 An empty list and contradictory registrations give exit code 2.
    """
    run = execute(executable, tmp_path, sample=sample)

    # The problem is explained, and no test is executed.
    assert run.exit_code == 2
    assert "fortest: " in run.error_output
    assert "passing" not in run.output
    assert run.report is None


@pytest.mark.parametrize(("sample", "reason"), [
    ("records_deleted", "record cannot be written"),
    ("failure_not_recorded", "has reported an internal error"),
    ("records_unreadable", "records cannot be read"),
    ("failure_lost", "records cannot be read"),
    ("test_lost", "have no result"),
    ("failure_at_exit", "after its last test"),
])
def test_damaged_records(executable: Path, tmp_path: Path, sample: str, reason: str) -> None:
    """
    RUN-1, RUN-14 Missing or damaged records give exit code 2 and no report.
    """
    if IS_WINDOWS and any("run_shell" in statement for case in SAMPLES[sample] for statement in case.body):
        pytest.skip("the test needs a POSIX shell")
    (tmp_path / "report.tsv").write_text("previous\n")
    run = execute(executable, tmp_path, sample=sample)

    # The run is not reported as a success or an ordinary failure.
    assert run.exit_code == 2, run.excerpt
    assert reason in run.error_output
    assert run.report is None
    assert list_temporary_files(tmp_path) == []


def test_child_is_not_started(executable: Path, tmp_path: Path) -> None:
    """
    RUN-1 A child that cannot be started gives exit code 2.
    """
    # The program starts itself by the path that it received, which does not exist here.
    run = execute(executable, tmp_path, shown_path="/missing/program")

    assert run.exit_code == 2
    # The shell of Windows reports this only by an ordinary exit code.
    assert ("before its first test" if IS_WINDOWS else "could not be started") in run.error_output
    assert run.report is None
    assert list_temporary_files(tmp_path) == []


def test_no_isolation(executable: Path, tmp_path: Path) -> None:
    """
    RUN-5 --no-isolation runs the tests in one process, and skips error_stop tests.
    """
    # The program could not start a child with this path.
    run = execute(
        executable, tmp_path, "--no-isolation", sample="one_process", shown_path="/missing/program"
    )

    # The notice stands first.
    assert "cannot be detected" in run.output.splitlines()[0]

    # The results are the same as with child processes, except for error_stop tests.
    cases: list[Case] = SAMPLES["one_process"]
    assert run.report is not None and len(run.report) == len(cases)
    for row, case in zip(run.report, cases):
        check_row(row, f"test_one_process.test_{case.name}", case)
    assert "--no-isolation" in run.report[3][5]
    check_counts(run, cases)


@pytest.mark.parametrize("arguments", [[], ["--no-isolation"]], ids=["isolation", "no_isolation"])
@pytest.mark.parametrize("sample", ["one_process", "display"])
def test_color(executable: Path, tmp_path: Path, arguments: list[str], sample: str) -> None:
    """
    RUN-7 The output is colored, unless NO_COLOR is set or --no-color is given.
    """
    # Execute tests that show passed and failed assertions, and all kinds of messages.
    colored = execute(executable, tmp_path, *arguments, sample=sample)
    by_argument = execute(executable, tmp_path, *arguments, "--no-color", sample=sample)
    by_variable = execute(
        executable, tmp_path, *arguments, sample=sample, environment={"NO_COLOR": "1"}
    )

    # Only the escape sequences differ.
    assert "\x1b[" in colored.output
    assert "\x1b" not in by_argument.output
    assert by_argument.output == remove_colors(colored.output)
    assert by_variable.output == by_argument.output


def test_work_directory(executable: Path, tmp_path: Path) -> None:
    """
    RUN-13 Temporary files are placed in --work-directory, whose name may be unusual.
    """
    current: Path = tmp_path / "current"
    current.mkdir()
    other: Path = tmp_path / UNUSUAL_NAME
    other.mkdir()

    # The test itself looks for files in the current directory. It fails without the option.
    assert execute(executable, current, sample="other_directory").exit_code == 1
    run = execute(executable, current, "--work-directory", str(other), sample="other_directory")
    assert run.exit_code == 0, run.excerpt

    # Nothing remains in either directory.
    assert list_temporary_files(current) == []
    assert list(other.iterdir()) == []


@pytest.mark.skipif(
    IS_WINDOWS or os.geteuid() == 0,
    reason="the permissions of the directory have no effect",
)
def test_unwritable_directory(executable: Path, tmp_path: Path) -> None:
    """
    RUN-13 The current directory need not be writable with --work-directory.
    """
    current: Path = tmp_path / "current"
    current.mkdir(mode=0o555)
    arguments: list[str] = ["--filter", "test_other.", "--report", str(tmp_path / "report.tsv")]

    # Without another directory, the run is impossible.
    assert execute(executable, current, *arguments, report_name="").exit_code == 2

    # With another directory, the tests are executed.
    run = execute(executable, current, *arguments, "--work-directory", str(tmp_path), report_name="")
    assert run.exit_code == 1, run.excerpt
    assert "[FAIL] " in remove_colors(run.output)


def test_unusual_path(executable: Path, tmp_path: Path) -> None:
    """
    RUN-10 The path of the executable contains blanks and special characters.
    """
    directory: Path = tmp_path / UNUSUAL_NAME
    directory.mkdir()
    copy: Path = directory / "my sample.exe"
    shutil.copy2(executable, copy)

    # Start it by its absolute path, and by a relative one.
    for shown_path in [str(copy), "./my sample.exe"]:
        run = execute(copy, directory, "--filter", "test_final_", shown_path=shown_path)
        assert run.exit_code == 1, run.excerpt
        assert run.report is not None and [row[1] for row in run.report] == ["ERROR"] * 3


def test_simultaneous_runs(executable: Path, tmp_path: Path) -> None:
    """
    RUN-9 Runs in the same directory do not affect each other.
    """
    # Every run selects different tests.
    patterns: list[str] = ["test_x_fail_", "test_skip_", "test_expected_", "test_error_output_"] * 6

    def run_pattern(number: int) -> Run:
        """
        Execute the tests of one pattern.
        """
        return execute(
            executable, tmp_path, "--filter", patterns[number], report_name=f"report_{number}.tsv"
        )

    with ThreadPoolExecutor(len(patterns)) as executor:
        runs = list(executor.map(run_pattern, range(len(patterns))))

    # Every run has exactly its own results.
    for pattern, run in zip(patterns, runs):
        cases = {name: case for name, case in EXPECTED.items() if pattern in name}
        assert run.report is not None, run.excerpt
        assert [row[0] for row in run.report] == list(cases)
        for row in run.report:
            check_row(row, row[0], cases[row[0]])
    assert list_temporary_files(tmp_path) == []


def test_many_tests(executable: Path, tmp_path: Path) -> None:
    """
    Many tests are executed quickly, because they share one child process.
    """
    start: float = time.monotonic()
    run = execute(executable, tmp_path, sample="many")
    elapsed: float = time.monotonic() - start

    # All tests are executed within a few seconds.
    assert run.exit_code == 0
    assert run.report is not None and len(run.report) == MANY_COUNT
    assert elapsed < 5.0


@pytest.mark.parametrize("flags", WARNING_FLAGS[COMPILER], ids=" ".join)
def test_library_has_no_warnings(tmp_path: Path, flags: list[str]) -> None:
    """
    The library conforms to the standard and compiles without warnings.
    """
    completed = subprocess.run(
        [COMPILER, *flags, "-c", *map(str, LIBRARY_SOURCES)],
        cwd=tmp_path, capture_output=True, encoding="utf-8", errors="backslashreplace", timeout=COMMAND_TIMEOUT_SECONDS,
    )

    # Any output is a warning or an error.
    assert completed.stdout + completed.stderr == ""
    assert completed.returncode == 0
