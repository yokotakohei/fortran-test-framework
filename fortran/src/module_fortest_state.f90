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
