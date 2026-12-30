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
