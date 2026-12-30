!> Assertions for tests.
!>
!> Every assertion shows its name and whether it passed, and is counted.
!> A failed assertion also shows the reason, and the test continues.
module fortest_assertions
    use, intrinsic :: iso_fortran_env, only : int8, int16, int32, int64, real32, real64
    use fortest_ansi, only : color_green, color_red, color_reset
    use fortest_array_assertions, only : assert_array_equal
    use fortest_comparison, only : is_close, is_nan, is_same_string, to_string
    use fortest_report, only : get_tolerances, label_fail, label_pass, report_comparison, report_fail, report_pass
    use fortest_state, only : get_failed_count, get_passed_count, request_skip, reset_state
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

    !> Line around the summary.
    character(len=*), parameter :: separation_line = repeat("=", 50)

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

    !> Assert that a real number is NaN.
    interface assert_nan
        module procedure assert_nan_real32
        module procedure assert_nan_real64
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
