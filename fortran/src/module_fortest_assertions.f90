! The modules are in one file, because the fortest command compiles only this file.

!> Comparison of values and conversion of values to strings.
!>
!> The procedures have no side effects.
module fortest_comparison
    use, intrinsic :: iso_fortran_env, only : int8, int16, int32, int64, real32, real64
    implicit none
    private

    public :: is_nan
    public :: is_valid_tolerance
    public :: is_close
    public :: is_same_string
    public :: to_string

    ! NaN and infinity are recognized from their bits. In optimized code, compilers
    ! may assume that they do not occur, and remove ieee_is_nan and comparisons.
    ! Apart from the sign, the bits of NaN are larger than those of infinity.

    !> Bits of positive infinity in real32.
    integer(int32), parameter :: infinity_bits_real32 = int(z"7F800000", int32)
    !> Bits of positive infinity in real64.
    integer(int64), parameter :: infinity_bits_real64 = int(z"7FF0000000000000", int64)

    !> Whether a real number is NaN.
    interface is_nan
        module procedure is_nan_real32
        module procedure is_nan_real64
    end interface

    !> Whether a real number is positive or negative infinity.
    interface is_infinite
        module procedure is_infinite_real32
        module procedure is_infinite_real64
    end interface

    !> Whether a tolerance is finite and not negative.
    interface is_valid_tolerance
        module procedure is_valid_tolerance_real32
        module procedure is_valid_tolerance_real64
    end interface

    !> Whether two values are equal within the tolerances.
    !>
    !> Numbers are equal if their difference is at most max(tol, rtol * abs(expected)).
    !> NaN is equal to nothing. Infinity is equal only to infinity of the same sign.
    !> The parts of complex numbers are compared separately.
    interface is_close
        module procedure is_close_real32
        module procedure is_close_real64
        module procedure is_close_complex32
        module procedure is_close_complex64
    end interface

    !> Convert a value to a string that distinguishes it from other values.
    interface to_string
        module procedure to_string_int8
        module procedure to_string_int16
        module procedure to_string_int32
        module procedure to_string_int64
        module procedure to_string_real32
        module procedure to_string_real64
        module procedure to_string_complex32
        module procedure to_string_complex64
        module procedure to_string_logical
        module procedure to_string_character
    end interface

contains

    !> Whether a real32 number is NaN.
    pure function is_nan_real32(value) result(is_true)
        !> Value to examine.
        real(real32), intent(in) :: value
        !> Whether the value is NaN.
        logical :: is_true

        ! Remove the sign bit, and compare with infinity.
        is_true = iand(transfer(value, 0_int32), huge(0_int32)) > infinity_bits_real32
    end function


    !> Whether a real32 number is positive or negative infinity.
    pure function is_infinite_real32(value) result(is_true)
        !> Value to examine.
        real(real32), intent(in) :: value
        !> Whether the value is positive or negative infinity.
        logical :: is_true

        ! Remove the sign bit, and compare with infinity.
        is_true = iand(transfer(value, 0_int32), huge(0_int32)) == infinity_bits_real32
    end function


    !> Whether a real32 tolerance is finite and not negative.
    pure function is_valid_tolerance_real32(tolerance) result(is_valid)
        !> Tolerance to examine.
        real(real32), intent(in) :: tolerance
        !> Whether the tolerance can be used.
        logical :: is_valid

        ! NaN and infinity are examined first, because optimized code may compare them wrongly.
        if (is_nan(tolerance) .or. is_infinite(tolerance)) then
            is_valid = .false.
        else
            is_valid = tolerance >= 0.0_real32
        end if
    end function


    !> Whether two real32 numbers are equal within the tolerances.
    pure function is_close_real32(actual, expected, tol, rtol) result(is_true)
        !> Actual value.
        real(real32), intent(in) :: actual
        !> Expected value.
        real(real32), intent(in) :: expected
        !> Absolute tolerance.
        real(real32), intent(in) :: tol
        !> Tolerance relative to the expected value.
        real(real32), intent(in) :: rtol
        !> Whether the values are regarded as equal.
        logical :: is_true

        if (is_nan(actual) .or. is_nan(expected)) then
            ! NaN is not equal to anything, including NaN.
            is_true = .false.
        else if (is_infinite(actual) .or. is_infinite(expected)) then
            ! Infinity is equal only to infinity of the same sign.
            is_true = is_infinite(actual) .and. is_infinite(expected) &
                .and. ((actual > 0.0_real32) .eqv. (expected > 0.0_real32))
        else
            ! The limit is included, so that equal values pass with zero tolerance.
            is_true = abs(actual - expected) <= max(tol, rtol * abs(expected))
        end if
    end function


    !> Whether a real64 number is NaN.
    pure function is_nan_real64(value) result(is_true)
        !> Value to examine.
        real(real64), intent(in) :: value
        !> Whether the value is NaN.
        logical :: is_true

        ! Remove the sign bit, and compare with infinity.
        is_true = iand(transfer(value, 0_int64), huge(0_int64)) > infinity_bits_real64
    end function


    !> Whether a real64 number is positive or negative infinity.
    pure function is_infinite_real64(value) result(is_true)
        !> Value to examine.
        real(real64), intent(in) :: value
        !> Whether the value is positive or negative infinity.
        logical :: is_true

        ! Remove the sign bit, and compare with infinity.
        is_true = iand(transfer(value, 0_int64), huge(0_int64)) == infinity_bits_real64
    end function


    !> Whether a real64 tolerance is finite and not negative.
    pure function is_valid_tolerance_real64(tolerance) result(is_valid)
        !> Tolerance to examine.
        real(real64), intent(in) :: tolerance
        !> Whether the tolerance can be used.
        logical :: is_valid

        ! NaN and infinity are examined first, because optimized code may compare them wrongly.
        if (is_nan(tolerance) .or. is_infinite(tolerance)) then
            is_valid = .false.
        else
            is_valid = tolerance >= 0.0_real64
        end if
    end function


    !> Whether two real64 numbers are equal within the tolerances.
    pure function is_close_real64(actual, expected, tol, rtol) result(is_true)
        !> Actual value.
        real(real64), intent(in) :: actual
        !> Expected value.
        real(real64), intent(in) :: expected
        !> Absolute tolerance.
        real(real64), intent(in) :: tol
        !> Tolerance relative to the expected value.
        real(real64), intent(in) :: rtol
        !> Whether the values are regarded as equal.
        logical :: is_true

        if (is_nan(actual) .or. is_nan(expected)) then
            ! NaN is not equal to anything, including NaN.
            is_true = .false.
        else if (is_infinite(actual) .or. is_infinite(expected)) then
            ! Infinity is equal only to infinity of the same sign.
            is_true = is_infinite(actual) .and. is_infinite(expected) &
                .and. ((actual > 0.0_real64) .eqv. (expected > 0.0_real64))
        else
            ! The limit is included, so that equal values pass with zero tolerance.
            is_true = abs(actual - expected) <= max(tol, rtol * abs(expected))
        end if
    end function


    !> Whether both parts of two complex(real32) numbers are equal within the tolerances.
    pure function is_close_complex32(actual, expected, tol, rtol) result(is_true)
        !> Actual value.
        complex(real32), intent(in) :: actual
        !> Expected value.
        complex(real32), intent(in) :: expected
        !> Absolute tolerance.
        real(real32), intent(in) :: tol
        !> Tolerance relative to each part of the expected value.
        real(real32), intent(in) :: rtol
        !> Whether the values are regarded as equal.
        logical :: is_true

        ! Compare the real parts and the imaginary parts separately.
        is_true = is_close(real(actual), real(expected), tol, rtol) &
            .and. is_close(aimag(actual), aimag(expected), tol, rtol)
    end function


    !> Whether both parts of two complex(real64) numbers are equal within the tolerances.
    pure function is_close_complex64(actual, expected, tol, rtol) result(is_true)
        !> Actual value.
        complex(real64), intent(in) :: actual
        !> Expected value.
        complex(real64), intent(in) :: expected
        !> Absolute tolerance.
        real(real64), intent(in) :: tol
        !> Tolerance relative to each part of the expected value.
        real(real64), intent(in) :: rtol
        !> Whether the values are regarded as equal.
        logical :: is_true

        ! Compare the real parts and the imaginary parts separately.
        is_true = is_close(real(actual), real(expected), tol, rtol) &
            .and. is_close(aimag(actual), aimag(expected), tol, rtol)
    end function


    !> Whether two strings are equal, including their lengths and trailing blanks.
    pure function is_same_string(actual, expected) result(is_true)
        !> Actual string.
        character(len=*), intent(in) :: actual
        !> Expected string.
        character(len=*), intent(in) :: expected
        !> Whether the strings are equal.
        logical :: is_true

        ! The comparison of Fortran ignores trailing blanks, so compare the lengths, too.
        is_true = len(actual) == len(expected) .and. actual == expected
    end function


    !> Convert an int8 integer to a string.
    pure function to_string_int8(value) result(string)
        !> Value to convert.
        integer(int8), intent(in) :: value
        !> Decimal digits.
        character(len=:), allocatable :: string
        character(len=20) :: buffer

        ! Write it to a buffer that is long enough for int64, and remove the blanks.
        write (buffer, "(I0)") value
        string = trim(buffer)
    end function


    !> Convert an int16 integer to a string.
    pure function to_string_int16(value) result(string)
        !> Value to convert.
        integer(int16), intent(in) :: value
        !> Decimal digits.
        character(len=:), allocatable :: string
        character(len=20) :: buffer

        ! Write it to a buffer that is long enough for int64, and remove the blanks.
        write (buffer, "(I0)") value
        string = trim(buffer)
    end function


    !> Convert an int32 integer to a string.
    pure function to_string_int32(value) result(string)
        !> Value to convert.
        integer(int32), intent(in) :: value
        !> Decimal digits.
        character(len=:), allocatable :: string
        character(len=20) :: buffer

        ! Write it to a buffer that is long enough for int64, and remove the blanks.
        write (buffer, "(I0)") value
        string = trim(buffer)
    end function


    !> Convert an int64 integer to a string.
    pure function to_string_int64(value) result(string)
        !> Value to convert.
        integer(int64), intent(in) :: value
        !> Decimal digits.
        character(len=:), allocatable :: string
        character(len=20) :: buffer

        ! Write it to a buffer that is long enough for int64, and remove the blanks.
        write (buffer, "(I0)") value
        string = trim(buffer)
    end function


    !> Convert a real32 number to a string.
    pure function to_string_real32(value) result(string)
        !> Value to convert.
        real(real32), intent(in) :: value
        !> Decimal number with 9 significant digits, which distinguish all values.
        character(len=:), allocatable :: string
        character(len=30) :: buffer

        ! Write it to a buffer, and remove the blanks on both sides.
        write (buffer, "(ES16.8E3)") value
        string = trim(adjustl(buffer))
    end function


    !> Convert a real64 number to a string.
    pure function to_string_real64(value) result(string)
        !> Value to convert.
        real(real64), intent(in) :: value
        !> Decimal number with 17 significant digits, which distinguish all values.
        character(len=:), allocatable :: string
        character(len=30) :: buffer

        ! Write it to a buffer, and remove the blanks on both sides.
        write (buffer, "(ES24.16E3)") value
        string = trim(adjustl(buffer))
    end function


    !> Convert a complex(real32) number to a string.
    pure function to_string_complex32(value) result(string)
        !> Value to convert.
        complex(real32), intent(in) :: value
        !> Real part and imaginary part in parentheses.
        character(len=:), allocatable :: string

        ! Convert each part.
        string = "(" // to_string(real(value)) // ", " // to_string(aimag(value)) // ")"
    end function


    !> Convert a complex(real64) number to a string.
    pure function to_string_complex64(value) result(string)
        !> Value to convert.
        complex(real64), intent(in) :: value
        !> Real part and imaginary part in parentheses.
        character(len=:), allocatable :: string

        ! Convert each part.
        string = "(" // to_string(real(value)) // ", " // to_string(aimag(value)) // ")"
    end function


    !> Convert a logical value to a string.
    pure function to_string_logical(value) result(string)
        !> Value to convert.
        logical, intent(in) :: value
        !> TRUE or FALSE.
        character(len=:), allocatable :: string

        ! Use the same words as the messages of assert_true.
        if (value) then
            string = "TRUE"
        else
            string = "FALSE"
        end if
    end function


    !> Convert a string to a form that shows its trailing blanks.
    pure function to_string_character(value) result(string)
        !> Value to convert.
        character(len=*), intent(in) :: value
        !> Quoted string and its length.
        character(len=:), allocatable :: string

        ! Add the length, because blanks are hard to count.
        string = """" // value // """ (length " // to_string(len(value)) // ")"
    end function
end module fortest_comparison


!> ANSI escape sequences that color the output.
module fortest_ansi
    implicit none
    private

    public :: set_color_enabled
    public :: color_red
    public :: color_green
    public :: color_yellow
    public :: color_reset

    !> Whether the output is colored.
    logical :: is_color_enabled = .true.

contains

    !> Enable or disable the colors of the output.
    subroutine set_color_enabled(is_enabled)
        !> Whether the output is colored.
        logical, intent(in) :: is_enabled

        ! The functions below use this setting.
        is_color_enabled = is_enabled
    end subroutine


    !> Get the text that starts red output.
    function color_red() result(sequence)
        !> ANSI escape sequence, or an empty string without colors.
        character(len=:), allocatable :: sequence

        sequence = get_escape_sequence("31")
    end function


    !> Get the text that starts green output.
    function color_green() result(sequence)
        !> ANSI escape sequence, or an empty string without colors.
        character(len=:), allocatable :: sequence

        sequence = get_escape_sequence("32")
    end function


    !> Get the text that starts yellow output.
    function color_yellow() result(sequence)
        !> ANSI escape sequence, or an empty string without colors.
        character(len=:), allocatable :: sequence

        sequence = get_escape_sequence("33")
    end function


    !> Get the text that ends colored output.
    function color_reset() result(sequence)
        !> ANSI escape sequence, or an empty string without colors.
        character(len=:), allocatable :: sequence

        sequence = get_escape_sequence("0")
    end function


    !> Get an ANSI escape sequence for the display.
    function get_escape_sequence(code) result(sequence)
        !> Number of the attribute.
        character(len=*), intent(in) :: code
        !> ANSI escape sequence, or an empty string without colors.
        character(len=:), allocatable :: sequence

        ! Only this function depends on the setting.
        sequence = ""
        if (is_color_enabled) sequence = achar(27) // "[" // code // "m"
    end function
end module fortest_ansi


!> State of the running test, and its records.
module fortest_state
    use, intrinsic :: iso_fortran_env, only : error_unit, int32
    implicit none
    private

    public :: record_assertion
    public :: get_passed_count
    public :: get_failed_count
    public :: reset_state
    public :: start_test
    public :: get_test_check_count
    public :: get_test_failure_count
    public :: request_skip
    public :: is_skip_requested
    public :: get_skip_reason
    public :: append_record
    public :: record_error_text

    !> Message on the standard error if a record cannot be written.
    character(len=*), parameter :: record_error_text = "fortest: internal error: a record cannot be written"

    !> Number of passed assertions since the last reset.
    integer(int32) :: passed_count = 0
    !> Number of failed assertions since the last reset.
    integer(int32) :: failed_count = 0

    ! These counts are separate, so that a test cannot hide its failures with a reset.

    !> Number of assertions of the running test.
    integer(int32) :: test_check_count = 0
    !> Number of failed assertions of the running test.
    integer(int32) :: test_failure_count = 0

    !> Reason for skipping the running test. It is allocated only after a request.
    character(len=:), allocatable :: skip_reason
    !> File for the records. If it is not allocated, nothing is recorded.
    character(len=:), allocatable :: record_path

contains

    !> Count one assertion, and record a failure.
    subroutine record_assertion(is_passed)
        !> Whether the assertion passed.
        logical, intent(in) :: is_passed

        ! Every assertion is counted exactly once in both pairs of counts.
        test_check_count = test_check_count + 1
        if (is_passed) then
            passed_count = passed_count + 1
        else
            failed_count = failed_count + 1
            test_failure_count = test_failure_count + 1

            ! Record it at once, because the test may end before its end.
            call append_record("failure")
        end if
    end subroutine


    !> Get the number of passed assertions since the last reset.
    function get_passed_count() result(count)
        !> Number of passed assertions.
        integer(int32) :: count

        ! Return a copy, so that the state is changed only in this module.
        count = passed_count
    end function


    !> Get the number of failed assertions since the last reset.
    function get_failed_count() result(count)
        !> Number of failed assertions.
        integer(int32) :: count

        ! Return a copy, so that the state is changed only in this module.
        count = failed_count
    end function


    !> Clear the numbers of passed and failed assertions.
    !>
    !> The numbers of the running test are not affected.
    subroutine reset_state()
        ! Start counting again.
        passed_count = 0
        failed_count = 0
    end subroutine


    !> Prepare the state for the next test.
    subroutine start_test(record_file)
        !> Existing file to which records are appended (default: nothing is recorded).
        character(len=*), intent(in), optional :: record_file

        ! Forget the previous test.
        test_check_count = 0
        test_failure_count = 0
        if (allocated(skip_reason)) deallocate (skip_reason)

        ! Set the file for the records.
        if (allocated(record_path)) deallocate (record_path)
        if (present(record_file)) record_path = record_file
    end subroutine


    !> Get the number of assertions of the running test.
    function get_test_check_count() result(count)
        !> Number of passed and failed assertions.
        integer(int32) :: count

        ! Return a copy, so that the state is changed only in this module.
        count = test_check_count
    end function


    !> Get the number of failed assertions of the running test.
    function get_test_failure_count() result(count)
        !> Number of failed assertions.
        integer(int32) :: count

        ! Return a copy, so that the state is changed only in this module.
        count = test_failure_count
    end function


    !> Request that the result of the running test is SKIP.
    subroutine request_skip(reason)
        !> Reason for skipping.
        character(len=*), intent(in) :: reason

        ! The request takes effect only when the test has run to its end.
        skip_reason = reason
    end subroutine


    !> Whether the running test has requested to be skipped.
    function is_skip_requested() result(is_requested)
        !> Whether a request exists.
        logical :: is_requested

        ! The reason exists only after a request.
        is_requested = allocated(skip_reason)
    end function


    !> Get the reason for skipping the running test.
    function get_skip_reason() result(reason)
        !> Reason, or an empty string without a request.
        character(len=:), allocatable :: reason

        ! Return a copy, so that the state is changed only in this module.
        reason = ""
        if (allocated(skip_reason)) reason = skip_reason
    end function


    !> Append a line to the file for the records, if there is one.
    !>
    !> The program ends if the line cannot be written.
    subroutine append_record(record)
        !> Line to append.
        character(len=*), intent(in) :: record
        integer :: io_status
        integer :: unit

        ! Without a file, the counts of this process are sufficient.
        if (.not. allocated(record_path)) return

        ! Close the file every time, so that the record survives abnormal termination.
        open (newunit=unit, file=record_path, status="old", position="append", action="write", iostat=io_status)
        if (io_status == 0) write (unit, "(A)", iostat=io_status) record
        if (io_status == 0) close (unit, iostat=io_status)
        if (io_status == 0) return

        ! A failure may be lost. The text distinguishes this from an expected error stop.
        write (error_unit, "(A)") record_error_text
        error stop 2
    end subroutine
end module fortest_state


!> Assertions for tests.
!>
!> Every assertion shows its name and whether it passed, and is counted.
!> A failed assertion also shows the reason, and the test continues.
module fortest_assertions
    use, intrinsic :: iso_fortran_env, only : int8, int16, int32, int64, real32, real64
    use fortest_ansi, only : color_green, color_red, color_reset
    use fortest_comparison, only : is_close, is_nan, is_same_string, is_valid_tolerance, to_string
    use fortest_state, only : get_failed_count, get_passed_count, record_assertion, request_skip, reset_state
    implicit none
    private

    public :: assert_equal
    public :: assert_array_equal
    public :: assert_true
    public :: assert_false
    public :: assert_nan
    public :: print_summary
    public :: reset_stats
    public :: skip_test

    !> Label of a passed assertion.
    character(len=*), parameter :: label_pass = "[PASS] "
    !> Label of a failed assertion.
    character(len=*), parameter :: label_fail = "[FAIL] "
    !> Indentation of the reason of a failure.
    character(len=*), parameter :: indentation = repeat(" ", 7)
    !> Line around the summary.
    character(len=*), parameter :: separation_line = repeat("=", 50)

    !> Default absolute tolerance of real32.
    real(real32), parameter :: default_tolerance_real32 = 1.0e-6_real32
    !> Default absolute tolerance of real64.
    real(real64), parameter :: default_tolerance_real64 = 1.0e-12_real64

    !> Assert that two scalars are equal.
    !>
    !> Real numbers are equal if their difference is at most
    !> max(tol, rtol * abs(expected)). NaN is equal to nothing, and infinity only to
    !> infinity of the same sign. The parts of complex numbers are compared separately.
    !> A tolerance that is negative, NaN, or infinite makes the assertion fail.
    !> Strings are equal only if their lengths are equal, too.
    interface assert_equal
        module procedure assert_equal_int8
        module procedure assert_equal_int16
        module procedure assert_equal_int32
        module procedure assert_equal_int64
        module procedure assert_equal_real32
        module procedure assert_equal_real64
        module procedure assert_equal_complex32
        module procedure assert_equal_complex64
        module procedure assert_equal_logical
        module procedure assert_equal_character
    end interface

    !> Assert that two one-dimensional arrays are equal.
    !>
    !> The sizes must be equal, and the elements are compared as by assert_equal.
    !> A failure shows the first mismatch, with an index counted from 1, and the
    !> number of mismatches.
    interface assert_array_equal
        module procedure assert_array_equal_int8
        module procedure assert_array_equal_int16
        module procedure assert_array_equal_int32
        module procedure assert_array_equal_int64
        module procedure assert_array_equal_real32
        module procedure assert_array_equal_real64
        module procedure assert_array_equal_complex32
        module procedure assert_array_equal_complex64
        module procedure assert_array_equal_logical
        module procedure assert_array_equal_character
    end interface

    !> Assert that a real number is NaN.
    interface assert_nan
        module procedure assert_nan_real32
        module procedure assert_nan_real64
    end interface

    !> Determine the tolerances from the optional arguments, and check them.
    interface get_tolerances
        module procedure get_tolerances_real32
        module procedure get_tolerances_real64
    end interface

contains

    !> Assert that two int8 integers are equal.
    subroutine assert_equal_int8(actual, expected, test_name)
        !> Actual value.
        integer(int8), intent(in) :: actual
        !> Expected value.
        integer(int8), intent(in) :: expected
        !> Name of the assertion.
        character(len=*), intent(in) :: test_name

        ! Compare and record.
        call report_comparison(actual == expected, test_name, to_string(actual), to_string(expected))
    end subroutine


    !> Assert that two int16 integers are equal.
    subroutine assert_equal_int16(actual, expected, test_name)
        !> Actual value.
        integer(int16), intent(in) :: actual
        !> Expected value.
        integer(int16), intent(in) :: expected
        !> Name of the assertion.
        character(len=*), intent(in) :: test_name

        ! Compare and record.
        call report_comparison(actual == expected, test_name, to_string(actual), to_string(expected))
    end subroutine


    !> Assert that two int32 integers are equal.
    subroutine assert_equal_int32(actual, expected, test_name)
        !> Actual value.
        integer(int32), intent(in) :: actual
        !> Expected value.
        integer(int32), intent(in) :: expected
        !> Name of the assertion.
        character(len=*), intent(in) :: test_name

        ! Compare and record.
        call report_comparison(actual == expected, test_name, to_string(actual), to_string(expected))
    end subroutine


    !> Assert that two int64 integers are equal.
    subroutine assert_equal_int64(actual, expected, test_name)
        !> Actual value.
        integer(int64), intent(in) :: actual
        !> Expected value.
        integer(int64), intent(in) :: expected
        !> Name of the assertion.
        character(len=*), intent(in) :: test_name

        ! Compare and record.
        call report_comparison(actual == expected, test_name, to_string(actual), to_string(expected))
    end subroutine


    !> Assert that two real32 numbers are equal within the tolerances.
    subroutine assert_equal_real32(actual, expected, test_name, tol, rtol)
        !> Actual value.
        real(real32), intent(in) :: actual
        !> Expected value.
        real(real32), intent(in) :: expected
        !> Name of the assertion.
        character(len=*), intent(in) :: test_name
        !> Absolute tolerance (default: 1e-6, or 0 if only rtol is given).
        real(real32), intent(in), optional :: tol
        !> Tolerance relative to the expected value (default: 0).
        real(real32), intent(in), optional :: rtol
        real(real32) :: absolute
        real(real32) :: relative
        logical :: is_valid

        ! If a tolerance is invalid, get_tolerances has recorded the failure.
        call get_tolerances(test_name, absolute, relative, is_valid, tol, rtol)
        if (.not. is_valid) return

        ! Compare and record.
        call report_comparison(is_close(actual, expected, absolute, relative), &
            test_name, to_string(actual), to_string(expected))
    end subroutine


    !> Assert that two real64 numbers are equal within the tolerances.
    subroutine assert_equal_real64(actual, expected, test_name, tol, rtol)
        !> Actual value.
        real(real64), intent(in) :: actual
        !> Expected value.
        real(real64), intent(in) :: expected
        !> Name of the assertion.
        character(len=*), intent(in) :: test_name
        !> Absolute tolerance (default: 1e-12, or 0 if only rtol is given).
        real(real64), intent(in), optional :: tol
        !> Tolerance relative to the expected value (default: 0).
        real(real64), intent(in), optional :: rtol
        real(real64) :: absolute
        real(real64) :: relative
        logical :: is_valid

        ! If a tolerance is invalid, get_tolerances has recorded the failure.
        call get_tolerances(test_name, absolute, relative, is_valid, tol, rtol)
        if (.not. is_valid) return

        ! Compare and record.
        call report_comparison(is_close(actual, expected, absolute, relative), &
            test_name, to_string(actual), to_string(expected))
    end subroutine


    !> Assert that two complex(real32) numbers are equal within the tolerances.
    subroutine assert_equal_complex32(actual, expected, test_name, tol, rtol)
        !> Actual value.
        complex(real32), intent(in) :: actual
        !> Expected value.
        complex(real32), intent(in) :: expected
        !> Name of the assertion.
        character(len=*), intent(in) :: test_name
        !> Absolute tolerance (default: 1e-6, or 0 if only rtol is given).
        real(real32), intent(in), optional :: tol
        !> Tolerance relative to the expected value (default: 0).
        real(real32), intent(in), optional :: rtol
        real(real32) :: absolute
        real(real32) :: relative
        logical :: is_valid

        ! If a tolerance is invalid, get_tolerances has recorded the failure.
        call get_tolerances(test_name, absolute, relative, is_valid, tol, rtol)
        if (.not. is_valid) return

        ! Compare and record.
        call report_comparison(is_close(actual, expected, absolute, relative), &
            test_name, to_string(actual), to_string(expected))
    end subroutine


    !> Assert that two complex(real64) numbers are equal within the tolerances.
    subroutine assert_equal_complex64(actual, expected, test_name, tol, rtol)
        !> Actual value.
        complex(real64), intent(in) :: actual
        !> Expected value.
        complex(real64), intent(in) :: expected
        !> Name of the assertion.
        character(len=*), intent(in) :: test_name
        !> Absolute tolerance (default: 1e-12, or 0 if only rtol is given).
        real(real64), intent(in), optional :: tol
        !> Tolerance relative to the expected value (default: 0).
        real(real64), intent(in), optional :: rtol
        real(real64) :: absolute
        real(real64) :: relative
        logical :: is_valid

        ! If a tolerance is invalid, get_tolerances has recorded the failure.
        call get_tolerances(test_name, absolute, relative, is_valid, tol, rtol)
        if (.not. is_valid) return

        ! Compare and record.
        call report_comparison(is_close(actual, expected, absolute, relative), &
            test_name, to_string(actual), to_string(expected))
    end subroutine


    !> Assert that two logical values are equal.
    subroutine assert_equal_logical(actual, expected, test_name)
        !> Actual value.
        logical, intent(in) :: actual
        !> Expected value.
        logical, intent(in) :: expected
        !> Name of the assertion.
        character(len=*), intent(in) :: test_name

        ! Compare and record.
        call report_comparison(actual .eqv. expected, test_name, to_string(actual), to_string(expected))
    end subroutine


    !> Assert that two strings are equal.
    subroutine assert_equal_character(actual, expected, test_name)
        !> Actual value.
        character(len=*), intent(in) :: actual
        !> Expected value.
        character(len=*), intent(in) :: expected
        !> Name of the assertion.
        character(len=*), intent(in) :: test_name

        ! Compare and record.
        call report_comparison(is_same_string(actual, expected), test_name, to_string(actual), to_string(expected))
    end subroutine


    !> Assert that two arrays of int8 integers are equal.
    subroutine assert_array_equal_int8(actual, expected, test_name)
        !> Actual array.
        integer(int8), intent(in) :: actual(:)
        !> Expected array.
        integer(int8), intent(in) :: expected(:)
        !> Name of the assertion.
        character(len=*), intent(in) :: test_name
        integer :: first_mismatch
        integer :: mismatch_count
        integer :: position

        ! If the sizes differ, has_same_size has recorded the failure.
        if (.not. has_same_size(size(actual), size(expected), test_name)) return

        ! Find the mismatches. A loop needs no temporary array, which could exhaust the stack.
        first_mismatch = 0
        mismatch_count = 0
        do position = 1, size(actual)
            if (actual(position) == expected(position)) cycle
            if (first_mismatch == 0) first_mismatch = position
            mismatch_count = mismatch_count + 1
        end do

        ! Record the result with the first mismatch.
        if (mismatch_count == 0) then
            call report_pass(test_name)
        else
            call report_array_mismatch(test_name, first_mismatch, mismatch_count, size(actual), &
                to_string(actual(first_mismatch)), to_string(expected(first_mismatch)))
        end if
    end subroutine


    !> Assert that two arrays of int16 integers are equal.
    subroutine assert_array_equal_int16(actual, expected, test_name)
        !> Actual array.
        integer(int16), intent(in) :: actual(:)
        !> Expected array.
        integer(int16), intent(in) :: expected(:)
        !> Name of the assertion.
        character(len=*), intent(in) :: test_name
        integer :: first_mismatch
        integer :: mismatch_count
        integer :: position

        ! If the sizes differ, has_same_size has recorded the failure.
        if (.not. has_same_size(size(actual), size(expected), test_name)) return

        ! Find the mismatches. A loop needs no temporary array, which could exhaust the stack.
        first_mismatch = 0
        mismatch_count = 0
        do position = 1, size(actual)
            if (actual(position) == expected(position)) cycle
            if (first_mismatch == 0) first_mismatch = position
            mismatch_count = mismatch_count + 1
        end do

        ! Record the result with the first mismatch.
        if (mismatch_count == 0) then
            call report_pass(test_name)
        else
            call report_array_mismatch(test_name, first_mismatch, mismatch_count, size(actual), &
                to_string(actual(first_mismatch)), to_string(expected(first_mismatch)))
        end if
    end subroutine


    !> Assert that two arrays of int32 integers are equal.
    subroutine assert_array_equal_int32(actual, expected, test_name)
        !> Actual array.
        integer(int32), intent(in) :: actual(:)
        !> Expected array.
        integer(int32), intent(in) :: expected(:)
        !> Name of the assertion.
        character(len=*), intent(in) :: test_name
        integer :: first_mismatch
        integer :: mismatch_count
        integer :: position

        ! If the sizes differ, has_same_size has recorded the failure.
        if (.not. has_same_size(size(actual), size(expected), test_name)) return

        ! Find the mismatches. A loop needs no temporary array, which could exhaust the stack.
        first_mismatch = 0
        mismatch_count = 0
        do position = 1, size(actual)
            if (actual(position) == expected(position)) cycle
            if (first_mismatch == 0) first_mismatch = position
            mismatch_count = mismatch_count + 1
        end do

        ! Record the result with the first mismatch.
        if (mismatch_count == 0) then
            call report_pass(test_name)
        else
            call report_array_mismatch(test_name, first_mismatch, mismatch_count, size(actual), &
                to_string(actual(first_mismatch)), to_string(expected(first_mismatch)))
        end if
    end subroutine


    !> Assert that two arrays of int64 integers are equal.
    subroutine assert_array_equal_int64(actual, expected, test_name)
        !> Actual array.
        integer(int64), intent(in) :: actual(:)
        !> Expected array.
        integer(int64), intent(in) :: expected(:)
        !> Name of the assertion.
        character(len=*), intent(in) :: test_name
        integer :: first_mismatch
        integer :: mismatch_count
        integer :: position

        ! If the sizes differ, has_same_size has recorded the failure.
        if (.not. has_same_size(size(actual), size(expected), test_name)) return

        ! Find the mismatches. A loop needs no temporary array, which could exhaust the stack.
        first_mismatch = 0
        mismatch_count = 0
        do position = 1, size(actual)
            if (actual(position) == expected(position)) cycle
            if (first_mismatch == 0) first_mismatch = position
            mismatch_count = mismatch_count + 1
        end do

        ! Record the result with the first mismatch.
        if (mismatch_count == 0) then
            call report_pass(test_name)
        else
            call report_array_mismatch(test_name, first_mismatch, mismatch_count, size(actual), &
                to_string(actual(first_mismatch)), to_string(expected(first_mismatch)))
        end if
    end subroutine


    !> Assert that two arrays of real32 numbers are equal within the tolerances.
    subroutine assert_array_equal_real32(actual, expected, test_name, tol, rtol)
        !> Actual array.
        real(real32), intent(in) :: actual(:)
        !> Expected array.
        real(real32), intent(in) :: expected(:)
        !> Name of the assertion.
        character(len=*), intent(in) :: test_name
        !> Absolute tolerance (default: 1e-6, or 0 if only rtol is given).
        real(real32), intent(in), optional :: tol
        !> Tolerance relative to each expected element (default: 0).
        real(real32), intent(in), optional :: rtol
        real(real32) :: absolute
        real(real32) :: relative
        logical :: is_valid
        integer :: first_mismatch
        integer :: mismatch_count
        integer :: position

        ! If a tolerance is invalid, get_tolerances has recorded the failure.
        call get_tolerances(test_name, absolute, relative, is_valid, tol, rtol)
        if (.not. is_valid) return

        ! If the sizes differ, has_same_size has recorded the failure.
        if (.not. has_same_size(size(actual), size(expected), test_name)) return

        ! Find the mismatches. A loop needs no temporary array, which could exhaust the stack.
        first_mismatch = 0
        mismatch_count = 0
        do position = 1, size(actual)
            if (is_close(actual(position), expected(position), absolute, relative)) cycle
            if (first_mismatch == 0) first_mismatch = position
            mismatch_count = mismatch_count + 1
        end do

        ! Record the result with the first mismatch.
        if (mismatch_count == 0) then
            call report_pass(test_name)
        else
            call report_array_mismatch(test_name, first_mismatch, mismatch_count, size(actual), &
                to_string(actual(first_mismatch)), to_string(expected(first_mismatch)))
        end if
    end subroutine


    !> Assert that two arrays of real64 numbers are equal within the tolerances.
    subroutine assert_array_equal_real64(actual, expected, test_name, tol, rtol)
        !> Actual array.
        real(real64), intent(in) :: actual(:)
        !> Expected array.
        real(real64), intent(in) :: expected(:)
        !> Name of the assertion.
        character(len=*), intent(in) :: test_name
        !> Absolute tolerance (default: 1e-12, or 0 if only rtol is given).
        real(real64), intent(in), optional :: tol
        !> Tolerance relative to each expected element (default: 0).
        real(real64), intent(in), optional :: rtol
        real(real64) :: absolute
        real(real64) :: relative
        logical :: is_valid
        integer :: first_mismatch
        integer :: mismatch_count
        integer :: position

        ! If a tolerance is invalid, get_tolerances has recorded the failure.
        call get_tolerances(test_name, absolute, relative, is_valid, tol, rtol)
        if (.not. is_valid) return

        ! If the sizes differ, has_same_size has recorded the failure.
        if (.not. has_same_size(size(actual), size(expected), test_name)) return

        ! Find the mismatches. A loop needs no temporary array, which could exhaust the stack.
        first_mismatch = 0
        mismatch_count = 0
        do position = 1, size(actual)
            if (is_close(actual(position), expected(position), absolute, relative)) cycle
            if (first_mismatch == 0) first_mismatch = position
            mismatch_count = mismatch_count + 1
        end do

        ! Record the result with the first mismatch.
        if (mismatch_count == 0) then
            call report_pass(test_name)
        else
            call report_array_mismatch(test_name, first_mismatch, mismatch_count, size(actual), &
                to_string(actual(first_mismatch)), to_string(expected(first_mismatch)))
        end if
    end subroutine


    !> Assert that two arrays of complex(real32) numbers are equal within the tolerances.
    subroutine assert_array_equal_complex32(actual, expected, test_name, tol, rtol)
        !> Actual array.
        complex(real32), intent(in) :: actual(:)
        !> Expected array.
        complex(real32), intent(in) :: expected(:)
        !> Name of the assertion.
        character(len=*), intent(in) :: test_name
        !> Absolute tolerance (default: 1e-6, or 0 if only rtol is given).
        real(real32), intent(in), optional :: tol
        !> Tolerance relative to each expected element (default: 0).
        real(real32), intent(in), optional :: rtol
        real(real32) :: absolute
        real(real32) :: relative
        logical :: is_valid
        integer :: first_mismatch
        integer :: mismatch_count
        integer :: position

        ! If a tolerance is invalid, get_tolerances has recorded the failure.
        call get_tolerances(test_name, absolute, relative, is_valid, tol, rtol)
        if (.not. is_valid) return

        ! If the sizes differ, has_same_size has recorded the failure.
        if (.not. has_same_size(size(actual), size(expected), test_name)) return

        ! Find the mismatches. A loop needs no temporary array, which could exhaust the stack.
        first_mismatch = 0
        mismatch_count = 0
        do position = 1, size(actual)
            if (is_close(actual(position), expected(position), absolute, relative)) cycle
            if (first_mismatch == 0) first_mismatch = position
            mismatch_count = mismatch_count + 1
        end do

        ! Record the result with the first mismatch.
        if (mismatch_count == 0) then
            call report_pass(test_name)
        else
            call report_array_mismatch(test_name, first_mismatch, mismatch_count, size(actual), &
                to_string(actual(first_mismatch)), to_string(expected(first_mismatch)))
        end if
    end subroutine


    !> Assert that two arrays of complex(real64) numbers are equal within the tolerances.
    subroutine assert_array_equal_complex64(actual, expected, test_name, tol, rtol)
        !> Actual array.
        complex(real64), intent(in) :: actual(:)
        !> Expected array.
        complex(real64), intent(in) :: expected(:)
        !> Name of the assertion.
        character(len=*), intent(in) :: test_name
        !> Absolute tolerance (default: 1e-12, or 0 if only rtol is given).
        real(real64), intent(in), optional :: tol
        !> Tolerance relative to each expected element (default: 0).
        real(real64), intent(in), optional :: rtol
        real(real64) :: absolute
        real(real64) :: relative
        logical :: is_valid
        integer :: first_mismatch
        integer :: mismatch_count
        integer :: position

        ! If a tolerance is invalid, get_tolerances has recorded the failure.
        call get_tolerances(test_name, absolute, relative, is_valid, tol, rtol)
        if (.not. is_valid) return

        ! If the sizes differ, has_same_size has recorded the failure.
        if (.not. has_same_size(size(actual), size(expected), test_name)) return

        ! Find the mismatches. A loop needs no temporary array, which could exhaust the stack.
        first_mismatch = 0
        mismatch_count = 0
        do position = 1, size(actual)
            if (is_close(actual(position), expected(position), absolute, relative)) cycle
            if (first_mismatch == 0) first_mismatch = position
            mismatch_count = mismatch_count + 1
        end do

        ! Record the result with the first mismatch.
        if (mismatch_count == 0) then
            call report_pass(test_name)
        else
            call report_array_mismatch(test_name, first_mismatch, mismatch_count, size(actual), &
                to_string(actual(first_mismatch)), to_string(expected(first_mismatch)))
        end if
    end subroutine


    !> Assert that two arrays of logical values are equal.
    subroutine assert_array_equal_logical(actual, expected, test_name)
        !> Actual array.
        logical, intent(in) :: actual(:)
        !> Expected array.
        logical, intent(in) :: expected(:)
        !> Name of the assertion.
        character(len=*), intent(in) :: test_name
        integer :: first_mismatch
        integer :: mismatch_count
        integer :: position

        ! If the sizes differ, has_same_size has recorded the failure.
        if (.not. has_same_size(size(actual), size(expected), test_name)) return

        ! Find the mismatches. A loop needs no temporary array, which could exhaust the stack.
        first_mismatch = 0
        mismatch_count = 0
        do position = 1, size(actual)
            if (actual(position) .eqv. expected(position)) cycle
            if (first_mismatch == 0) first_mismatch = position
            mismatch_count = mismatch_count + 1
        end do

        ! Record the result with the first mismatch.
        if (mismatch_count == 0) then
            call report_pass(test_name)
        else
            call report_array_mismatch(test_name, first_mismatch, mismatch_count, size(actual), &
                to_string(actual(first_mismatch)), to_string(expected(first_mismatch)))
        end if
    end subroutine


    !> Assert that two arrays of strings are equal.
    subroutine assert_array_equal_character(actual, expected, test_name)
        !> Actual array.
        character(len=*), intent(in) :: actual(:)
        !> Expected array.
        character(len=*), intent(in) :: expected(:)
        !> Name of the assertion.
        character(len=*), intent(in) :: test_name
        integer :: first_mismatch
        integer :: mismatch_count
        integer :: position

        ! If the sizes differ, has_same_size has recorded the failure.
        if (.not. has_same_size(size(actual), size(expected), test_name)) return

        ! Find the mismatches. A loop needs no temporary array, which could exhaust the stack.
        first_mismatch = 0
        mismatch_count = 0
        do position = 1, size(actual)
            if (is_same_string(actual(position), expected(position))) cycle
            if (first_mismatch == 0) first_mismatch = position
            mismatch_count = mismatch_count + 1
        end do

        ! Record the result with the first mismatch.
        if (mismatch_count == 0) then
            call report_pass(test_name)
        else
            call report_array_mismatch(test_name, first_mismatch, mismatch_count, size(actual), &
                to_string(actual(first_mismatch)), to_string(expected(first_mismatch)))
        end if
    end subroutine


    !> Assert that a real32 number is NaN.
    subroutine assert_nan_real32(actual, test_name)
        !> Actual value.
        real(real32), intent(in) :: actual
        !> Name of the assertion.
        character(len=*), intent(in) :: test_name

        ! Examine and record.
        call report_comparison(is_nan(actual), test_name, to_string(actual), "NaN")
    end subroutine


    !> Assert that a real64 number is NaN.
    subroutine assert_nan_real64(actual, test_name)
        !> Actual value.
        real(real64), intent(in) :: actual
        !> Name of the assertion.
        character(len=*), intent(in) :: test_name

        ! Examine and record.
        call report_comparison(is_nan(actual), test_name, to_string(actual), "NaN")
    end subroutine


    !> Assert that a condition is true.
    subroutine assert_true(condition, test_name)
        !> Condition to examine.
        logical, intent(in) :: condition
        !> Name of the assertion.
        character(len=*), intent(in) :: test_name

        ! Record the condition itself.
        if (condition) then
            call report_pass(test_name)
        else
            call report_fail(test_name, "Expected TRUE, got FALSE")
        end if
    end subroutine


    !> Assert that a condition is false.
    subroutine assert_false(condition, test_name)
        !> Condition to examine.
        logical, intent(in) :: condition
        !> Name of the assertion.
        character(len=*), intent(in) :: test_name

        ! Record the opposite of the condition.
        if (.not. condition) then
            call report_pass(test_name)
        else
            call report_fail(test_name, "Expected FALSE, got TRUE")
        end if
    end subroutine


    !> Determine the real32 tolerances, and report invalid ones as a failure.
    subroutine get_tolerances_real32(test_name, absolute, relative, is_valid, tol, rtol)
        !> Name of the assertion.
        character(len=*), intent(in) :: test_name
        !> Absolute tolerance to use.
        real(real32), intent(out) :: absolute
        !> Relative tolerance to use.
        real(real32), intent(out) :: relative
        !> Whether both tolerances can be used.
        logical, intent(out) :: is_valid
        !> Absolute tolerance given by the user.
        real(real32), intent(in), optional :: tol
        !> Relative tolerance given by the user.
        real(real32), intent(in), optional :: rtol

        ! The default applies only if the user gives no tolerance at all.
        absolute = 0.0_real32
        relative = 0.0_real32
        if (.not. present(tol) .and. .not. present(rtol)) absolute = default_tolerance_real32
        if (present(tol)) absolute = tol
        if (present(rtol)) relative = rtol

        ! An assertion with an invalid tolerance fails, because it cannot be judged.
        is_valid = is_valid_tolerance(absolute) .and. is_valid_tolerance(relative)
        if (.not. is_valid) then
            call report_fail(test_name, "Invalid tolerance (negative, NaN, or infinite): tol = " &
                // to_string(absolute) // ", rtol = " // to_string(relative))
        end if
    end subroutine


    !> Determine the real64 tolerances, and report invalid ones as a failure.
    subroutine get_tolerances_real64(test_name, absolute, relative, is_valid, tol, rtol)
        !> Name of the assertion.
        character(len=*), intent(in) :: test_name
        !> Absolute tolerance to use.
        real(real64), intent(out) :: absolute
        !> Relative tolerance to use.
        real(real64), intent(out) :: relative
        !> Whether both tolerances can be used.
        logical, intent(out) :: is_valid
        !> Absolute tolerance given by the user.
        real(real64), intent(in), optional :: tol
        !> Relative tolerance given by the user.
        real(real64), intent(in), optional :: rtol

        ! The default applies only if the user gives no tolerance at all.
        absolute = 0.0_real64
        relative = 0.0_real64
        if (.not. present(tol) .and. .not. present(rtol)) absolute = default_tolerance_real64
        if (present(tol)) absolute = tol
        if (present(rtol)) relative = rtol

        ! An assertion with an invalid tolerance fails, because it cannot be judged.
        is_valid = is_valid_tolerance(absolute) .and. is_valid_tolerance(relative)
        if (.not. is_valid) then
            call report_fail(test_name, "Invalid tolerance (negative, NaN, or infinite): tol = " &
                // to_string(absolute) // ", rtol = " // to_string(relative))
        end if
    end subroutine


    !> Whether two arrays have the same size. A difference is reported as a failure.
    function has_same_size(actual_size, expected_size, test_name) result(is_same)
        !> Size of the actual array.
        integer, intent(in) :: actual_size
        !> Size of the expected array.
        integer, intent(in) :: expected_size
        !> Name of the assertion.
        character(len=*), intent(in) :: test_name
        !> Whether the sizes are equal.
        logical :: is_same

        ! Compare, and report only a difference.
        is_same = actual_size == expected_size
        if (.not. is_same) then
            call report_fail(test_name, "Array sizes differ: expected = " &
                // to_string(expected_size) // " vs actual = " // to_string(actual_size))
        end if
    end function


    !> Record the result of a comparison, and show the values if it failed.
    subroutine report_comparison(is_passed, test_name, actual, expected)
        !> Whether the assertion passed.
        logical, intent(in) :: is_passed
        !> Name of the assertion.
        character(len=*), intent(in) :: test_name
        !> Actual value as a string.
        character(len=*), intent(in) :: actual
        !> Expected value as a string.
        character(len=*), intent(in) :: expected

        ! The values are of interest only after a failure.
        if (is_passed) then
            call report_pass(test_name)
        else
            call report_fail(test_name, "expected = " // expected // " vs actual = " // actual)
        end if
    end subroutine


    !> Record a mismatch of arrays, and show the first one.
    subroutine report_array_mismatch(test_name, first_mismatch, mismatch_count, array_size, &
            actual, expected)
        !> Name of the assertion.
        character(len=*), intent(in) :: test_name
        !> Index of the first mismatch, counted from 1.
        integer, intent(in) :: first_mismatch
        !> Number of mismatches.
        integer, intent(in) :: mismatch_count
        !> Number of elements.
        integer, intent(in) :: array_size
        !> First different actual element as a string.
        character(len=*), intent(in) :: actual
        !> First different expected element as a string.
        character(len=*), intent(in) :: expected

        ! Show one element and the number of mismatches, because arrays may be large.
        call report_fail(test_name, "Arrays differ at index " // to_string(first_mismatch) &
            // ": expected = " // expected // " vs actual = " // actual &
            // " (" // to_string(mismatch_count) // " of " // to_string(array_size) &
            // " elements differ)")
    end subroutine


    !> Record and show a passed assertion.
    subroutine report_pass(test_name)
        !> Name of the assertion.
        character(len=*), intent(in) :: test_name

        ! Count it, and show its name.
        call record_assertion(is_passed=.true.)
        print "(A)", color_green() // label_pass // color_reset() // trim(test_name)
    end subroutine


    !> Record and show a failed assertion.
    subroutine report_fail(test_name, reason)
        !> Name of the assertion.
        character(len=*), intent(in) :: test_name
        !> Reason of the failure.
        character(len=*), intent(in) :: reason

        ! Count it, and show its name and the reason.
        call record_assertion(is_passed=.false.)
        print "(A)", color_red() // label_fail // color_reset() // trim(test_name)
        print "(A)", indentation // reason
    end subroutine


    !> Show the numbers of passed and failed assertions.
    !>
    !> By default, the program ends with exit code 1 if an assertion has failed.
    subroutine print_summary(stop_on_failure)
        !> Whether to end the program with exit code 1 after a failure (default: true).
        logical, intent(in), optional :: stop_on_failure
        logical :: is_stopping

        ! Show the counts.
        print "(A)", ""
        print "(A)", separation_line
        print "(A,I0)", "Total tests: ", get_passed_count() + get_failed_count()
        print "(A,A,I4,A)", color_green(), label_pass, get_passed_count(), color_reset()
        print "(A,A,I4,A)", color_red(), label_fail, get_failed_count(), color_reset()
        print "(A)", separation_line

        ! Without a nonzero exit code, scripts and CI would overlook the failure.
        is_stopping = .true.
        if (present(stop_on_failure)) is_stopping = stop_on_failure
        if (is_stopping .and. get_failed_count() > 0) stop 1
    end subroutine


    !> Clear the numbers that print_summary shows.
    !>
    !> The result of a test that is run by fortest_runner is not affected.
    subroutine reset_stats()
        ! The counts are kept in fortest_state.
        call reset_state()
    end subroutine


    !> Skip the running test.
    !>
    !> The result becomes SKIP when the test has run to its end, unless an assertion
    !> has failed. This procedure returns, so the test must return by itself.
    subroutine skip_test(reason)
        !> Reason, which is shown in the results.
        character(len=*), intent(in) :: reason

        ! The request is kept in fortest_state.
        call request_skip(reason)
    end subroutine
end module fortest_assertions
