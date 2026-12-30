!> Tests of the functions in module_sample.
module test_module_sample
    use, intrinsic :: iso_fortran_env, only : real32
    use fortest_assertions, only : assert_equal, assert_false, assert_true
    use module_sample, only : add_integers, divide_integer, is_positive, multiply_real
    implicit none

contains

    !> Integers are added.
    subroutine test_add_integers()
        call assert_equal(add_integers(2, 3), 5, "2 + 3")
    end subroutine


    !> Real numbers are equal within a tolerance.
    subroutine test_multiply_real()
        call assert_equal(multiply_real(0.1_real32, 3.0_real32), 0.3_real32, "0.1 * 3.0", tol=1.0e-6_real32)
    end subroutine


    !> A test can have several assertions.
    subroutine test_is_positive()
        call assert_true(is_positive(42), "42 is positive")
        call assert_false(is_positive(0), "0 is not positive")
        call assert_false(is_positive(-7), "-7 is not positive")
    end subroutine


    !> Integers are divided.
    subroutine test_divide_integer()
        call assert_equal(divide_integer(4, 2), 2, "4 / 2")
    end subroutine


    !> Division by zero stops the program with a message.
    !@error_stop message="Zero division"
    subroutine test_zero_division()
        call assert_equal(divide_integer(4, 0), 0, "not reached")
    end subroutine


    !> The exit code after the message is 1.
    !@error_stop code=1
    !@x_fail compiler=ifx: error stop with a string ends with exit code 128
    subroutine test_exit_code_of_zero_division()
        call assert_equal(divide_integer(4, 0), 0, "not reached")
    end subroutine

end module
