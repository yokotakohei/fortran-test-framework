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
