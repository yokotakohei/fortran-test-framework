!> Recording and display of the results of assertions.
module fortest_report
    use, intrinsic :: iso_fortran_env, only : int64, real32, real64
    use fortest_ansi, only : color_green, color_red, color_reset
    use fortest_comparison, only : is_valid_tolerance, to_string
    use fortest_state, only : is_test_running, record_assertion
    implicit none
    private

    public :: label_pass
    public :: label_fail
    public :: array_comparison_type
    public :: get_tolerances
    public :: has_same_shape
    public :: report_comparison
    public :: report_array_comparison
    public :: report_pass
    public :: report_fail

    !> Label of a passed assertion.
    character(len=*), parameter :: label_pass = "[PASS] "
    !> Label of a failed assertion.
    character(len=*), parameter :: label_fail = "[FAIL] "
    !> Indentation of the reason of a failure.
    character(len=*), parameter :: indentation = repeat(" ", 7)

    !> Default absolute tolerance of real32.
    real(real32), parameter :: default_tolerance_real32 = 1.0e-6_real32
    !> Default absolute tolerance of real64.
    real(real64), parameter :: default_tolerance_real64 = 1.0e-12_real64

    !> Result of the comparison of two arrays, of which a part may have been compared so far.
    type :: array_comparison_type
        !> Number of compared elements.
        integer(int64) :: element_count = 0
        !> Number of different elements.
        integer(int64) :: mismatch_count = 0
        !> Position of the first different element in array element order, or 0.
        integer(int64) :: first_mismatch = 0
        !> First different actual element as a string.
        character(len=:), allocatable :: actual
        !> First different expected element as a string.
        character(len=:), allocatable :: expected
    end type

    !> Determine the tolerances from the optional arguments, and check them.
    interface get_tolerances
        module procedure get_tolerances_real32
        module procedure get_tolerances_real64
    end interface

contains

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


    !> Whether two arrays have the same shape. A difference is reported as a failure.
    function has_same_shape(actual_shape, expected_shape, test_name) result(is_same)
        !> Shape of the actual array.
        integer(int64), intent(in) :: actual_shape(:)
        !> Shape of the expected array, with the same number of dimensions.
        integer(int64), intent(in) :: expected_shape(:)
        !> Name of the assertion.
        character(len=*), intent(in) :: test_name
        !> Whether the shapes are equal.
        logical :: is_same
        character(len=:), allocatable :: noun

        ! Compare, and report only a difference.
        is_same = all(actual_shape == expected_shape)
        if (.not. is_same) then
            noun = "shapes"
            if (size(actual_shape) == 1) noun = "sizes"
            call report_fail(test_name, "Array " // noun // " differ: expected = " &
                // to_index_string(expected_shape) // " vs actual = " // to_index_string(actual_shape))
        end if
    end function


    !> Convert an index or a shape to a string.
    pure function to_index_string(numbers) result(string)
        !> One number for each dimension.
        integer(int64), intent(in) :: numbers(:)
        !> The number itself for one dimension, and otherwise a list in parentheses.
        character(len=:), allocatable :: string
        integer :: dimension

        ! Separate the numbers by commas.
        string = to_string(numbers(1))
        do dimension = 2, size(numbers)
            string = string // ", " // to_string(numbers(dimension))
        end do
        if (size(numbers) > 1) string = "(" // string // ")"
    end function


    !> Get the subscripts of an element, counted from 1.
    pure function get_subscripts(position, array_shape) result(subscripts)
        !> Position in array element order, counted from 1.
        integer(int64), intent(in) :: position
        !> Shape of the array, which must not be empty.
        integer(int64), intent(in) :: array_shape(:)
        !> One subscript for each dimension.
        integer(int64) :: subscripts(size(array_shape))
        integer(int64) :: remaining
        integer :: dimension

        ! The leftmost subscript changes fastest.
        remaining = position - 1
        do dimension = 1, size(array_shape)
            subscripts(dimension) = mod(remaining, array_shape(dimension)) + 1
            remaining = remaining / array_shape(dimension)
        end do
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


    !> Record the result of the comparison of two arrays, and show the first mismatch.
    subroutine report_array_comparison(test_name, array_shape, comparison)
        !> Name of the assertion.
        character(len=*), intent(in) :: test_name
        !> Shape of the arrays.
        integer(int64), intent(in) :: array_shape(:)
        !> Result for all elements.
        type(array_comparison_type), intent(in) :: comparison

        ! Show one element and the number of mismatches, because arrays may be large.
        if (comparison%mismatch_count == 0) then
            call report_pass(test_name)
        else
            call report_fail(test_name, "Arrays differ at index " &
                // to_index_string(get_subscripts(comparison%first_mismatch, array_shape)) &
                // ": expected = " // comparison%expected // " vs actual = " // comparison%actual &
                // " (" // to_string(comparison%mismatch_count) // " of " // to_string(comparison%element_count) &
                // " elements differ)")
        end if
    end subroutine


    !> Record and show a passed assertion.
    subroutine report_pass(test_name)
        !> Name of the assertion.
        character(len=*), intent(in) :: test_name

        ! Count it, and show its name.
        call record_assertion(is_passed=.true., test_name=test_name)
        print "(A)", get_margin() // color_green() // label_pass // color_reset() // trim(test_name)
    end subroutine


    !> Record and show a failed assertion.
    subroutine report_fail(test_name, reason)
        !> Name of the assertion.
        character(len=*), intent(in) :: test_name
        !> Reason of the failure.
        character(len=*), intent(in) :: reason

        ! Count it, and show its name and the reason.
        call record_assertion(is_passed=.false., test_name=test_name)
        print "(A)", get_margin() // color_red() // label_fail // color_reset() // trim(test_name)
        print "(A)", get_margin() // indentation // reason
    end subroutine


    !> Get the text before the results of assertions.
    function get_margin() result(margin)
        !> Two blanks below the heading of a test, or an empty string without fortest_runner.
        character(len=:), allocatable :: margin

        ! A main program that calls the assertions itself shows no headings.
        margin = ""
        if (is_test_running()) margin = "  "
    end function
end module fortest_report
