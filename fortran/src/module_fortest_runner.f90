!> Execution, judgment, and summary of tests.
!>
!> A main program adds its tests to a list, and passes the list to run_tests.
module fortest_runner
    use, intrinsic :: ieee_exceptions, only : ieee_all, ieee_set_flag
    use, intrinsic :: iso_fortran_env, only : compiler_version, error_unit, int64, output_unit
    use fortest_ansi, only : color_green, color_red, color_reset, color_yellow, set_color_enabled
    use fortest_state, only : append_record, end_test, get_skip_reason, get_test_check_count, get_test_failure_count, &
        get_test_failure_name, is_skip_requested, maximum_name_count, name_type, record_error_text, start_test, to_one_line
    implicit none
    private

    public :: test_list_type
    public :: run_tests

    ! The program starts itself as a child process, which runs the tests and records
    ! their progress in a file. The parent judges the tests by these records, so a
    ! test that ends the child is noticed, and the remaining tests run in a new child.

    !> Exit code if a test failed.
    integer, parameter :: exit_failure = 1
    !> Exit code of a usage error or an internal error.
    integer, parameter :: exit_error = 2

    !> Argument that makes the program a child. The record file follows.
    character(len=*), parameter :: child_argument = "--run-child"
    !> Name of the record file in the directory of the run.
    character(len=*), parameter :: record_name = "/records"
    !> Name of the file for the standard error of a child.
    character(len=*), parameter :: error_output_name = "/errors"

    ! Results of a test.
    character(len=*), parameter :: result_pass = "PASS"
    character(len=*), parameter :: result_fail = "FAIL"
    character(len=*), parameter :: result_error = "ERROR"
    character(len=*), parameter :: result_x_fail = "X_FAIL"
    character(len=*), parameter :: result_x_pass = "X_PASS"
    character(len=*), parameter :: result_skip = "SKIP"

    ! The following values depend on the compilers and the operating systems.

    !> Starts of lines with which gfortran (the first three) and ifx report a runtime error or a signal.
    character(len=*), parameter :: error_line_starts(5) = [character(len=23) :: "Fortran runtime error:", &
        "Operating system error:", "Internal Error:", "forrtl: severe", "forrtl: error"]
    !> Text inside a line with which gfortran reports a signal.
    character(len=*), parameter :: signal_text = "Program received signal"
    !> Text with which gfortran reports an allocation without enough memory. The size follows.
    character(len=*), parameter :: allocation_text = "Error allocating "
    !> Starts of lines that gfortran adds when a program stops.
    character(len=*), parameter :: added_line_starts(3) = [character(len=62) :: "Error termination.", &
        "Could not print backtrace:", "Note: The following floating-point exceptions are signalling:"]
    !> Texts that gfortran writes before the string of the statement.
    character(len=*), parameter :: stop_prefixes(2) = [character(len=11) :: "ERROR STOP", "STOP"]
    !> The shell adds the number of the signal, which is at most 64, to this exit code.
    integer, parameter :: signal_base = 128
    !> Largest number of a signal.
    integer, parameter :: signal_maximum = 64
    !> Smallest exit code with which Windows reports an exception (C0000000 in hexadecimal).
    integer, parameter :: windows_exception_first = -1073741824
    !> Largest exit code with which Windows reports an exception (CFFFFFFF in hexadecimal).
    integer, parameter :: windows_exception_last = -805306369
    !> Exit code of the shell if a program is not found.
    integer, parameter :: exit_not_found = 127

    abstract interface
        !> Test procedure.
        subroutine test_procedure()
        end subroutine
    end interface

    !> One test with its directives. An unallocated component means that it is not given.
    type :: test_type
        !> Name in the form module_name.procedure_name.
        character(len=:), allocatable :: name
        !> Procedure to call.
        procedure(test_procedure), pointer, nopass :: run => null()
        !> Description shown after the name.
        character(len=:), allocatable :: description
        !> Reason for not executing the test.
        character(len=:), allocatable :: skip
        !> Compiler for which the test is not executed.
        character(len=:), allocatable :: skip_compiler
        !> Reason of a known failure.
        character(len=:), allocatable :: x_fail
        !> Compiler for which the failure is known.
        character(len=:), allocatable :: x_fail_compiler
        !> Whether the test is expected to end with error stop.
        logical :: is_error_stop = .false.
        !> Expected exit code.
        integer, allocatable :: error_stop_code
        !> Text that the standard error is expected to contain.
        character(len=:), allocatable :: error_stop_message
    end type

    !> List of tests, in the order of execution.
    type :: test_list_type
        private
        !> Tests. Only the first ones are used, because the array grows in advance.
        type(test_type), allocatable :: tests(:)
        !> Number of tests.
        integer :: count = 0
    contains
        !> Add a test to the end of the list.
        procedure, public :: add => add_test
    end type

    !> What happened in a test, and its result.
    type :: outcome_type
        !> Whether the test was started.
        logical :: is_started = .false.
        !> Whether the test ran to its end.
        logical :: is_ended = .false.
        !> Number of assertions. It is known only if the test ran to its end.
        integer :: check_count = 0
        !> Number of failed assertions.
        integer :: failure_count = 0
        !> Names of the first failed assertions, as many as there are failures.
        type(name_type) :: failure_names(maximum_name_count)
        !> Reason given to skip_test. It is allocated only after a call.
        character(len=:), allocatable :: skip_reason
        !> Exit code of a test that ended before its end.
        integer :: exit_code = 0
        !> Standard error of a test that ended before its end.
        character(len=:), allocatable :: error_output
        !> Result. It is allocated when the test is judged.
        character(len=:), allocatable :: result
        !> Reason of the result.
        character(len=:), allocatable :: message
    end type

    !> Command line options.
    type :: options_type
        !> Text that the names of the tests must contain.
        character(len=:), allocatable :: filter
        !> File for the results.
        character(len=:), allocatable :: report_path
        !> Directory for temporary files.
        character(len=:), allocatable :: work_directory
        !> Whether only the names are shown.
        logical :: is_list = .false.
        !> Whether the tests run in child processes.
        logical :: is_isolated = .true.
        !> Whether the output is colored.
        logical :: is_colored = .true.
    end type

contains

    !> Add a test to the end of the list.
    !>
    !> The reasons of skip and x_fail must not be blank. Their conditions, and the
    !> code and the message of error_stop, must not be given without the directive.
    subroutine add_test(self, name, run, description, skip, skip_compiler, x_fail, x_fail_compiler, &
            error_stop, error_stop_code, error_stop_message)
        !> List to extend.
        class(test_list_type), intent(inout) :: self
        !> Name in the form module_name.procedure_name.
        character(len=*), intent(in) :: name
        !> Test procedure.
        procedure(test_procedure) :: run
        !> Description shown after the name.
        character(len=*), intent(in), optional :: description
        !> Reason for not executing the test.
        character(len=*), intent(in), optional :: skip
        !> Apply skip only to this compiler, gfortran or ifx.
        character(len=*), intent(in), optional :: skip_compiler
        !> Reason of a known failure.
        character(len=*), intent(in), optional :: x_fail
        !> Apply x_fail only to this compiler, gfortran or ifx.
        character(len=*), intent(in), optional :: x_fail_compiler
        !> Whether the test is expected to end with error stop (default: false).
        logical, intent(in), optional :: error_stop
        !> Exit code with which the test must end.
        integer, intent(in), optional :: error_stop_code
        !> Text that the standard error of the test must contain.
        character(len=*), intent(in), optional :: error_stop_message
        type(test_type), allocatable :: extended(:)

        ! Double the array when it is full, so that long lists are not copied for every test.
        if (.not. allocated(self%tests)) allocate (self%tests(16))
        if (self%count == size(self%tests)) then
            allocate (extended(2 * self%count))
            extended(:self%count) = self%tests
            call move_alloc(extended, self%tests)
        end if
        self%count = self%count + 1

        ! Store the arguments that are present. run_tests checks them.
        associate (test => self%tests(self%count))
            test%name = name
            test%run => run
            if (present(description)) test%description = description
            if (present(skip)) test%skip = skip
            if (present(skip_compiler)) test%skip_compiler = skip_compiler
            if (present(x_fail)) test%x_fail = x_fail
            if (present(x_fail_compiler)) test%x_fail_compiler = x_fail_compiler
            if (present(error_stop)) test%is_error_stop = error_stop
            if (present(error_stop_code)) test%error_stop_code = error_stop_code
            if (present(error_stop_message)) test%error_stop_message = error_stop_message
        end associate
    end subroutine


    !> Run the tests as requested by the command line, and end the program.
    !>
    !> The exit code is 0 if the run succeeds, 1 if it fails, and 2 for a usage error
    !> or an internal error.
    subroutine run_tests(tests)
        !> Tests to run.
        type(test_list_type), intent(in) :: tests
        type(test_type), allocatable :: list(:)
        type(outcome_type), allocatable :: outcomes(:)
        type(options_type) :: options
        integer, allocatable :: selected(:)
        character(len=:), allocatable :: error_message
        logical :: is_successful

        ! Take only the used part of the array.
        allocate (list(tests%count))
        if (tests%count > 0) list = tests%tests(:tests%count)

        ! A child does nothing but run the tests that its parent has chosen.
        if (command_argument_count() == 2) then
            if (get_argument(1) == child_argument) call run_as_child(list, get_argument(2))
        end if

        ! Examine the command line and the list before anything is executed.
        call read_options(options, error_message)
        call stop_on_error(error_message)
        call set_color_enabled(options%is_colored)
        call check_tests(list, error_message)
        call stop_on_error(error_message)

        ! Without this, the report of a previous run could be mistaken for the current one.
        if (allocated(options%report_path) .and. .not. options%is_list) then
            call delete_report(options%report_path, error_message)
            call stop_on_error(error_message)
        end if

        ! Select the tests.
        call select_tests(list, options, selected, error_message)
        call stop_on_error(error_message)
        if (options%is_list) then
            call show_names(list, selected)
            call stop_program(0)
        end if

        ! Execute them, and judge them after all have been executed.
        allocate (outcomes(size(list)))
        if (options%is_isolated) then
            call run_isolated(list, selected, options, outcomes, error_message)
            call stop_on_error(error_message)
        else
            call run_in_this_process(list, selected, outcomes)
        end if
        call judge_tests(list, selected, options%is_isolated, outcomes)
        call check_completeness(selected, outcomes, error_message)
        call stop_on_error(error_message)

        ! Report the results.
        if (allocated(options%report_path)) then
            call write_report(options%report_path, list, selected, outcomes, error_message)
        end if
        call show_results(list, selected, outcomes, is_successful)
        call stop_on_error(error_message)
        if (is_successful) call stop_program(0)
        call stop_program(exit_failure)
    end subroutine


    !> End the program.
    subroutine stop_program(exit_code)
        !> Exit code: 0, exit_failure, or exit_error.
        integer, intent(in) :: exit_code

        ! Otherwise, stop reports the floating-point exceptions that the tests have raised.
        call ieee_set_flag(ieee_all, .false.)

        ! Fortran 2008 requires constants.
        select case (exit_code)
        case (0)
            stop
        case (exit_failure)
            stop exit_failure
        case default
            stop exit_error
        end select
    end subroutine


    !> End the program with exit code 2 if there is an error.
    subroutine stop_on_error(error_message)
        !> Description of the error. It is not allocated if there is none.
        character(len=:), allocatable, intent(in) :: error_message

        ! Show the error, so that exit code 2 is explained.
        if (.not. allocated(error_message)) return
        write (error_unit, "(A)") "fortest: " // error_message
        call stop_program(exit_error)
    end subroutine


    !> Get a command line argument with its full length.
    function get_argument(position) result(argument)
        !> Position, or 0 for the path of the program.
        integer, intent(in) :: position
        !> Argument.
        character(len=:), allocatable :: argument
        integer :: length

        ! Ask for the length first, so that nothing is cut off.
        call get_command_argument(position, length=length)
        allocate (character(len=length) :: argument)
        if (length > 0) call get_command_argument(position, argument)
    end function


    !> Read the options from the command line and the environment.
    subroutine read_options(options, error_message)
        !> Options.
        type(options_type), intent(out) :: options
        !> Description of a wrong argument.
        character(len=:), allocatable, intent(out) :: error_message
        character(len=:), allocatable :: argument
        integer :: position
        integer :: status

        ! The variable has an effect even if its value is empty.
        call get_environment_variable("NO_COLOR", status=status)
        options%is_colored = status == 1

        ! Read the arguments in order.
        position = 1
        do while (position <= command_argument_count() .and. .not. allocated(error_message))
            argument = get_argument(position)
            select case (argument)
            case ("--list")
                options%is_list = .true.
            case ("--no-isolation")
                options%is_isolated = .false.
            case ("--no-color")
                options%is_colored = .false.
            case ("--filter")
                call read_value(argument, position, options%filter, error_message)
            case ("--report")
                call read_value(argument, position, options%report_path, error_message)
            case ("--work-directory")
                call read_value(argument, position, options%work_directory, error_message)
            case default
                error_message = "unknown argument: '" // argument // "'"
            end select
            position = position + 1
        end do

        ! Show what is possible.
        if (allocated(error_message)) then
            error_message = error_message // new_line("a") // "Options: --filter <string>, --list, " &
                // "--no-isolation, --no-color, --report <file>, --work-directory <directory>"
        end if

        ! Temporary files are placed in the current directory by default.
        if (.not. allocated(options%work_directory)) options%work_directory = "."
    end subroutine


    !> Read the value that follows an option.
    subroutine read_value(option, position, value, error_message)
        !> Name of the option.
        character(len=*), intent(in) :: option
        !> Position of the option. It is moved to the value.
        integer, intent(inout) :: position
        !> Value.
        character(len=:), allocatable, intent(inout) :: value
        !> Description of the error if there is not exactly one value.
        character(len=:), allocatable, intent(inout) :: error_message

        ! Using only one of several values would silently ignore the others.
        if (allocated(value)) then
            error_message = option // " is given more than once"
            return
        end if

        ! Another option is not a value, but indicates that the value was forgotten.
        position = position + 1
        if (position <= command_argument_count()) value = get_argument(position)
        if (.not. allocated(value)) then
            error_message = option // " needs a value"
        else if (index(value, "--") == 1) then
            error_message = option // " needs a value, but '" // value // "' follows"
        end if
    end subroutine


    !> Check that the list is not empty, and that no directive would be ignored.
    subroutine check_tests(tests, error_message)
        !> Tests to check.
        type(test_type), intent(in) :: tests(:)
        !> Description of the first error.
        character(len=:), allocatable, intent(out) :: error_message
        character(len=:), allocatable :: problem
        integer :: number

        ! A run without tests must not look like a success.
        if (size(tests) == 0) then
            error_message = "there are no tests"
            return
        end if

        ! Check the arguments of every test.
        do number = 1, size(tests)
            call check_directive("skip", tests(number)%skip, tests(number)%skip_compiler, problem)
            if (.not. allocated(problem)) then
                call check_directive("x_fail", tests(number)%x_fail, tests(number)%x_fail_compiler, problem)
            end if
            if (.not. tests(number)%is_error_stop .and. (allocated(tests(number)%error_stop_code) &
                    .or. allocated(tests(number)%error_stop_message))) then
                problem = "error_stop_code and error_stop_message need error_stop=.true."
            end if

            ! Show the name, so that the wrong statement is found.
            if (allocated(problem)) then
                error_message = tests(number)%name // ": " // problem
                return
            end if
        end do
    end subroutine


    !> Check the reason and the condition of a directive.
    subroutine check_directive(directive, reason, compiler, problem)
        !> Name of the directive.
        character(len=*), intent(in) :: directive
        !> Reason. It is not allocated if the directive is not given.
        character(len=:), allocatable, intent(in) :: reason
        !> Compiler for which the directive holds.
        character(len=:), allocatable, intent(in) :: compiler
        !> Description of the error.
        character(len=:), allocatable, intent(out) :: problem

        ! The reason is required.
        if (allocated(reason)) then
            if (len_trim(reason) == 0) problem = directive // " needs a reason"
        else if (allocated(compiler)) then
            problem = directive // "_compiler needs " // directive
        end if

        ! A directive with a misspelled compiler would never hold.
        if (allocated(compiler)) then
            if (compiler /= "gfortran" .and. compiler /= "ifx") then
                problem = directive // "_compiler must be gfortran or ifx, not '" // compiler // "'"
            end if
        end if
    end subroutine


    !> Delete the report of a previous run, and check that a new one can be written.
    subroutine delete_report(path, error_message)
        !> File for the results.
        character(len=*), intent(in) :: path
        !> Description of the error.
        character(len=:), allocatable, intent(out) :: error_message
        integer :: io_status
        integer :: unit

        ! Create an empty file and delete it, so that a wrong path is noticed before the tests run.
        io_status = 1
        if (len_trim(path) > 0) open (newunit=unit, file=path, status="replace", action="write", iostat=io_status)
        if (io_status == 0) close (unit, status="delete", iostat=io_status)
        if (io_status /= 0) error_message = "the report cannot be written: '" // path // "'"
    end subroutine


    !> Select the tests whose names contain the text of --filter.
    subroutine select_tests(tests, options, selected, error_message)
        !> All tests.
        type(test_type), intent(in) :: tests(:)
        !> Command line options.
        type(options_type), intent(in) :: options
        !> Numbers of the selected tests, in the order of the list.
        integer, allocatable, intent(out) :: selected(:)
        !> Description of the error if there is no such test.
        character(len=:), allocatable, intent(out) :: error_message
        logical :: is_selected(size(tests))
        integer :: number

        ! Without a filter, all tests are selected.
        is_selected = .true.
        if (allocated(options%filter)) then
            do number = 1, size(tests)
                is_selected(number) = index(tests(number)%name, options%filter) > 0
            end do
        end if
        selected = pack([(number, number = 1, size(tests))], is_selected)

        ! A misspelled filter must not look like a success.
        if (size(selected) == 0) error_message = "no test contains '" // options%filter // "'"
    end subroutine


    !> Show the names of the selected tests.
    subroutine show_names(tests, selected)
        !> All tests.
        type(test_type), intent(in) :: tests(:)
        !> Numbers of the selected tests.
        integer, intent(in) :: selected(:)
        integer :: position

        ! One name in each line can be read by other programs.
        do position = 1, size(selected)
            print "(A)", tests(selected(position))%name
        end do
    end subroutine


    !> Whether a directive is given and holds for the current compiler.
    function is_active(reason, compiler) result(is_true)
        !> Reason. It is not allocated if the directive is not given.
        character(len=:), allocatable, intent(in) :: reason
        !> Compiler for which the directive holds, or not allocated for all compilers.
        character(len=:), allocatable, intent(in) :: compiler
        !> Whether the directive has an effect.
        logical :: is_true

        ! Without a condition, the directive always holds.
        is_true = allocated(reason)
        if (is_true .and. allocated(compiler)) is_true = compiler == get_compiler_name()
    end function


    !> Get the name of the compiler that has compiled this module.
    function get_compiler_name() result(name)
        !> gfortran, ifx, or an empty string for another compiler.
        character(len=:), allocatable :: name

        ! The versions are such as "GCC version 13.3.0" and "Intel(R) Fortran Compiler for ...".
        name = ""
        if (index(compiler_version(), "GCC") == 1) name = "gfortran"
        if (index(compiler_version(), "Intel(R) Fortran Compiler") == 1) name = "ifx"
    end function


    !> Run the selected tests in child processes.
    subroutine run_isolated(tests, selected, options, outcomes, error_message)
        !> All tests.
        type(test_type), intent(in) :: tests(:)
        !> Numbers of the selected tests.
        integer, intent(in) :: selected(:)
        !> Command line options.
        type(options_type), intent(in) :: options
        !> Outcomes of all tests.
        type(outcome_type), intent(inout) :: outcomes(:)
        !> Description of an internal error.
        character(len=:), allocatable, intent(out) :: error_message
        character(len=:), allocatable :: run_directory
        integer, allocatable :: queue(:)
        logical :: is_executed(size(selected))
        integer :: first
        integer :: last
        integer :: position

        ! Tests with a skip directive are not executed at all.
        do position = 1, size(selected)
            associate (test => tests(selected(position)))
                is_executed(position) = .not. is_active(test%skip, test%skip_compiler)
            end associate
        end do
        queue = pack(selected, is_executed)

        ! All children use the same two files in this directory, one after another.
        if (size(queue) == 0) return
        call create_run_directory(options%work_directory, run_directory, error_message)

        ! Start children until no test remains.
        first = 1
        do while (first <= size(queue) .and. .not. allocated(error_message))
            ! An error_stop test is always the first one of a child, so that the
            ! standard error up to its end contains nothing of other tests.
            last = first
            do while (last < size(queue))
                if (tests(queue(last + 1))%is_error_stop) exit
                last = last + 1
            end do

            ! Continue after the last test that was started.
            call run_child(queue(first:last), options%is_colored, run_directory // record_name, &
                run_directory // error_output_name, outcomes, position, error_message)
            first = first + position
        end do

        ! Delete the files, also after an error.
        if (allocated(run_directory)) call delete_run_directory(run_directory)
    end subroutine


    !> Create a directory that no other run uses.
    subroutine create_run_directory(work_directory, run_directory, error_message)
        !> Existing directory in which it is created.
        character(len=*), intent(in) :: work_directory
        !> Path of the directory. It is allocated only if the directory was created.
        character(len=:), allocatable, intent(out) :: run_directory
        !> Description of the error.
        character(len=:), allocatable, intent(out) :: error_message
        character(len=:), allocatable :: candidate
        character(len=200) :: command_message
        character(len=8) :: date
        character(len=10) :: time
        integer :: attempt
        integer :: command_status
        integer :: exit_code

        ! mkdir fails if the directory exists, so only one of several simultaneous runs gets it.
        ! open with status="new" does not guarantee this: ifx may let two runs create the same file.
        do attempt = 1, 100
            call date_and_time(date=date, time=time)
            candidate = work_directory // "/fortest-" // date // "-" // time(1:6) // time(8:10) &
                // "-" // to_string(attempt)
            exit_code = exit_not_found
            command_status = 0
            if (is_windows()) then
                call execute_command_line('mkdir "' // candidate // '" 2> nul', &
                    exitstat=exit_code, cmdstat=command_status, cmdmsg=command_message)
            else
                call execute_command_line("mkdir " // quote(candidate) // " 2> /dev/null", &
                    exitstat=exit_code, cmdstat=command_status, cmdmsg=command_message)
            end if
            if (command_status == 0 .and. exit_code == 0) then
                run_directory = candidate
                return
            end if
        end do
        error_message = "temporary files cannot be created in the directory '" // work_directory // "'"
    end subroutine


    !> Delete the directory of this run with the files that this module creates in it.
    subroutine delete_run_directory(run_directory)
        !> Directory to delete.
        character(len=*), intent(in) :: run_directory
        character(len=200) :: command_message
        integer :: command_status
        integer :: exit_code

        ! rmdir deletes only an empty directory, so files of others are never lost.
        call delete_file(run_directory // record_name)
        call delete_file(run_directory // error_output_name)
        if (is_windows()) then
            call execute_command_line('rmdir "' // run_directory // '"', &
                exitstat=exit_code, cmdstat=command_status, cmdmsg=command_message)
        else
            call execute_command_line("rmdir " // quote(run_directory), &
                exitstat=exit_code, cmdstat=command_status, cmdmsg=command_message)
        end if
    end subroutine


    !> Delete a file if it exists.
    subroutine delete_file(path)
        !> File to delete.
        character(len=*), intent(in) :: path
        integer :: io_status
        integer :: unit

        ! A test may have deleted the file already, which is not an error.
        open (newunit=unit, file=path, status="old", iostat=io_status)
        if (io_status == 0) close (unit, status="delete", iostat=io_status)
    end subroutine


    !> Run tests in one child process until one of them ends the process.
    subroutine run_child(batch, is_colored, record_path, error_output_path, outcomes, &
            started_count, error_message)
        !> Numbers of the tests to run.
        integer, intent(in) :: batch(:)
        !> Whether the output is colored.
        logical, intent(in) :: is_colored
        !> File for the records.
        character(len=*), intent(in) :: record_path
        !> File for the standard error of the child.
        character(len=*), intent(in) :: error_output_path
        !> Outcomes of all tests. Those of the started tests are set.
        type(outcome_type), intent(inout) :: outcomes(:)
        !> Position in the batch of the last test that was started, or 0.
        integer, intent(out) :: started_count
        !> Description of an internal error.
        character(len=:), allocatable, intent(out) :: error_message
        character(len=:), allocatable :: error_output
        character(len=200) :: command_message
        integer :: command_status
        integer :: exit_code
        integer :: position

        ! Tell the child what to do.
        started_count = 0
        call write_plan(record_path, batch, is_colored, error_message)
        if (allocated(error_message)) return

        ! Show the output of this process before that of the child.
        flush (output_unit)
        flush (error_unit)

        ! ifx does not set the exit code if it is 127.
        exit_code = exit_not_found
        command_status = 0
        command_message = ""
        call execute_command_line(create_command(get_argument(0), record_path, error_output_path), &
            exitstat=exit_code, cmdstat=command_status, cmdmsg=command_message)

        ! Pass on the standard error, so that the user can see it.
        call read_file(error_output_path, error_output, error_message)
        if (allocated(error_message)) return
        if (len(error_output) > 0) then
            write (error_unit, "(A)", advance="no") error_output
            flush (error_unit)
        end if

        ! The child writes this text if a failure may have been lost.
        if (index(error_output, record_error_text) > 0) then
            error_message = "a child process has reported an internal error"
            return
        end if

        ! Read what has happened.
        call read_records(record_path, batch, outcomes, error_message)
        if (allocated(error_message)) return
        do position = 1, size(batch)
            if (outcomes(batch(position))%is_started) started_count = position
        end do

        ! If no test was started, starting another child would not help. The status of the
        ! command alone is not sufficient, because it also reports the exit codes 126 and 127.
        if (started_count == 0) then
            if (command_status /= 0) then
                error_message = "the child process could not be started: " // trim(command_message)
            else
                error_message = "the child process ended before its first test with exit code " &
                    // to_string(exit_code)
            end if
            return
        end if

        associate (outcome => outcomes(batch(started_count)))
            if (.not. outcome%is_ended) then
                ! The last test has ended the child.
                outcome%exit_code = exit_code
                outcome%error_output = error_output
            else if (started_count < size(batch)) then
                error_message = "the child process ended between two tests"
            else if (exit_code /= 0) then
                error_message = "the child process failed after its last test with exit code " &
                    // to_string(exit_code)
            end if
        end associate
    end subroutine


    !> Write the tests that a child must run to an empty record file.
    subroutine write_plan(record_path, batch, is_colored, error_message)
        !> File for the records.
        character(len=*), intent(in) :: record_path
        !> Numbers of the tests to run.
        integer, intent(in) :: batch(:)
        !> Whether the output is colored.
        logical, intent(in) :: is_colored
        !> Description of the error.
        character(len=:), allocatable, intent(out) :: error_message
        integer :: io_status
        integer :: position
        integer :: unit

        ! Remove the records of the previous child.
        open (newunit=unit, file=record_path, status="replace", action="write", iostat=io_status)

        ! Write one line for each instruction.
        if (io_status == 0 .and. .not. is_colored) write (unit, "(A)", iostat=io_status) "no_color"
        do position = 1, size(batch)
            if (io_status == 0) write (unit, "(A,I0)", iostat=io_status) "run ", batch(position)
        end do
        if (io_status == 0) close (unit, iostat=io_status)
        if (io_status /= 0) error_message = "the record file cannot be written: '" // record_path // "'"
    end subroutine


    !> Create the shell command that starts a child.
    function create_command(program_path, record_path, error_output_path) result(command)
        !> Path of this program.
        character(len=*), intent(in) :: program_path
        !> File for the records.
        character(len=*), intent(in) :: record_path
        !> File for the standard error of the child.
        character(len=*), intent(in) :: error_output_path
        !> Command.
        character(len=:), allocatable :: command

        if (is_windows()) then
            ! The shell removes the outer pair of quotation marks. Names cannot contain them.
            command = '""' // program_path // '" ' // child_argument // ' "' // record_path &
                // '" 2> "' // error_output_path // '""'
        else
            ! With exit, the shell cannot replace itself with the child. It therefore reports a
            ! signal as 128 plus its number, whereas gfortran would return the number itself.
            command = quote(program_path) // " " // child_argument // " " // quote(record_path) &
                // " 2> " // quote(error_output_path) // "; exit $?"
        end if
    end function


    !> Whether commands are interpreted by the shell of Windows.
    function is_windows() result(is_true)
        !> Whether this is Windows.
        logical :: is_true
        character(len=10) :: system_name

        ! Windows always sets this variable.
        call get_environment_variable("OS", system_name)
        is_true = system_name == "Windows_NT"
    end function


    !> Quote a text, so that the POSIX shell does not interpret it.
    pure function quote(text) result(quoted)
        !> Text to quote.
        character(len=*), intent(in) :: text
        !> Quoted text.
        character(len=:), allocatable :: quoted
        integer :: position

        ! Only the quotation mark itself is special between single quotation marks.
        quoted = "'"
        do position = 1, len(text)
            if (text(position:position) == "'") then
                quoted = quoted // "'\''"
            else
                quoted = quoted // text(position:position)
            end if
        end do
        quoted = quoted // "'"
    end function


    !> Read the records of a child into the outcomes.
    subroutine read_records(record_path, batch, outcomes, error_message)
        !> File with the records.
        character(len=*), intent(in) :: record_path
        !> Numbers of the tests that the child had to run.
        integer, intent(in) :: batch(:)
        !> Outcomes of all tests.
        type(outcome_type), intent(inout) :: outcomes(:)
        !> Description of the error if the records are damaged.
        character(len=:), allocatable, intent(out) :: error_message
        character(len=:), allocatable :: content
        character(len=:), allocatable :: line
        integer :: check_count
        integer :: current
        integer :: failure_count
        integer :: io_status
        integer :: number
        integer(int64) :: position

        call read_file(record_path, content, error_message)
        if (allocated(error_message)) return

        ! current is the number of the running test, or 0 between two tests.
        current = 0
        position = 1
        do while (position <= len(content, int64))
            call take_line(content, position, line)

            ! Every line must fit to the preceding ones. Otherwise, a failure may be lost.
            io_status = 1
            select case (line(:scan(line // " ", " ") - 1))
            case ("no_color", "run")
                io_status = 0
            case ("start")
                read (line(6:), *, iostat=io_status) number
                if (io_status == 0) then
                    if (current == 0 .and. any(batch == number)) then
                        current = number
                    else
                        io_status = 1
                    end if
                end if
                if (io_status == 0) outcomes(number)%is_started = .true.
            case ("failure")
                if (current > 0) then
                    io_status = 0
                    failure_count = outcomes(current)%failure_count + 1
                    outcomes(current)%failure_count = failure_count

                    ! The name follows after one blank. Later failures are only counted.
                    if (failure_count <= maximum_name_count) then
                        outcomes(current)%failure_names(failure_count)%text = line(9:)
                    end if
                end if
            case ("skip")
                if (current > 0) then
                    io_status = 0
                    outcomes(current)%skip_reason = line(6:)
                end if
            case ("end")
                read (line(4:), *, iostat=io_status) number, check_count, failure_count
                if (io_status == 0) then
                    if (current == 0 .or. number /= current) then
                        io_status = 1
                    else if (failure_count /= outcomes(current)%failure_count) then
                        io_status = 1
                    end if
                end if
                if (io_status == 0) then
                    outcomes(current)%is_ended = .true.
                    outcomes(current)%check_count = check_count
                    current = 0
                end if
            end select

            ! Do not judge anything by damaged records.
            if (io_status /= 0) then
                error_message = "the records cannot be read at the line '" // line // "'"
                return
            end if
        end do
    end subroutine


    !> Read a whole file.
    subroutine read_file(path, content, error_message)
        !> File to read.
        character(len=*), intent(in) :: path
        !> Content of the file.
        character(len=:), allocatable, intent(out) :: content
        !> Description of the error.
        character(len=:), allocatable, intent(out) :: error_message
        integer(int64) :: file_size
        integer :: io_status
        integer :: unit

        ! Read all bytes at once, because lines can have any length.
        open (newunit=unit, file=path, status="old", action="read", access="stream", &
            form="unformatted", iostat=io_status)
        if (io_status == 0) then
            inquire (unit=unit, size=file_size)
            allocate (character(len=max(file_size, 0_int64)) :: content)
            if (file_size > 0) read (unit, iostat=io_status) content
            close (unit)
        end if
        if (io_status /= 0) error_message = "a temporary file cannot be read: '" // path // "'"
    end subroutine


    !> Take the next line from a text.
    subroutine take_line(text, position, line)
        !> Text that consists of lines.
        character(len=*), intent(in) :: text
        !> Position of the first character of the line. It is moved to the next line.
        integer(int64), intent(inout) :: position
        !> Line without its line break.
        character(len=:), allocatable, intent(out) :: line
        integer(int64) :: first
        integer(int64) :: last

        ! The last line may have no line break.
        first = position
        last = first + index(text(first:), achar(10), kind=int64) - 2
        if (last < first - 1) last = len(text, int64)
        position = last + 2

        ! Windows adds a carriage return.
        if (last >= first) then
            if (text(last:last) == achar(13)) last = last - 1
        end if
        line = text(first:last)
    end subroutine


    !> Run the tests that the parent has written to the record file, and end the program.
    subroutine run_as_child(tests, record_path)
        !> All tests.
        type(test_type), intent(in) :: tests(:)
        !> File with the plan, to which the records are appended.
        character(len=*), intent(in) :: record_path
        character(len=:), allocatable :: content
        character(len=:), allocatable :: error_message
        character(len=:), allocatable :: line
        integer :: io_status
        integer :: number
        integer(int64) :: position

        ! Read the whole plan before the records are appended to it.
        call read_file(record_path, content, error_message)
        call stop_on_error(error_message)

        position = 1
        do while (position <= len(content, int64))
            ! Read the next instruction.
            call take_line(content, position, line)
            if (line == "no_color") then
                call set_color_enabled(.false.)
                cycle
            end if
            io_status = 1
            if (index(line, "run ") == 1) read (line(5:), *, iostat=io_status) number
            if (io_status == 0) then
                if (number < 1 .or. number > size(tests)) io_status = 1
            end if
            if (io_status /= 0) error_message = "the plan cannot be read at the line '" // line // "'"
            call stop_on_error(error_message)

            ! The parent notices a test without the record of its end.
            call start_test(record_path)
            call append_record("start " // to_string(number))
            call call_test(tests(number))
            if (is_skip_requested()) call append_record("skip " // to_one_line(get_skip_reason()))
            call append_record("end " // to_string(number) // " " // to_string(get_test_check_count()) &
                // " " // to_string(get_test_failure_count()))
        end do
        call stop_program(0)
    end subroutine


    !> Get the name of a test with its description, if there is one.
    function get_title(test) result(title)
        !> Test.
        type(test_type), intent(in) :: test
        !> Text in the form "name: description".
        character(len=:), allocatable :: title

        ! A description of several lines would look like several headings or results.
        title = test%name
        if (allocated(test%description)) title = title // ": " // to_one_line(test%description)
    end function


    !> Show the heading of a test, and call the test.
    subroutine call_test(test)
        !> Test to call.
        type(test_type), intent(in) :: test

        ! The empty line also ends an unfinished line of the previous test. After a timeout or
        ! abnormal termination, the last heading is the test that was running.
        print "(A)", ""
        print "(A)", get_title(test)
        flush (output_unit)
        call test%run()
        call end_test()
    end subroutine


    !> Run the selected tests without child processes.
    subroutine run_in_this_process(tests, selected, outcomes)
        !> All tests.
        type(test_type), intent(in) :: tests(:)
        !> Numbers of the selected tests.
        integer, intent(in) :: selected(:)
        !> Outcomes of all tests. Those of the selected tests are set.
        type(outcome_type), intent(inout) :: outcomes(:)
        integer :: number
        integer :: position

        print "(A)", "Note: abnormal termination cannot be detected with --no-isolation."
        do position = 1, size(selected)
            associate (test => tests(selected(position)), outcome => outcomes(selected(position)))
                ! These tests would end the whole run, or must not be executed.
                if (is_active(test%skip, test%skip_compiler) .or. test%is_error_stop) cycle

                ! The counts can be read directly, because this process is still running.
                call start_test()
                outcome%is_started = .true.
                call call_test(test)
                outcome%is_ended = .true.
                outcome%check_count = get_test_check_count()
                outcome%failure_count = get_test_failure_count()
                do number = 1, min(outcome%failure_count, maximum_name_count)
                    outcome%failure_names(number)%text = get_test_failure_name(number)
                end do
                if (is_skip_requested()) outcome%skip_reason = to_one_line(get_skip_reason())
            end associate
        end do
    end subroutine


    !> Determine the results of the selected tests.
    subroutine judge_tests(tests, selected, is_isolated, outcomes)
        !> All tests.
        type(test_type), intent(in) :: tests(:)
        !> Numbers of the selected tests.
        integer, intent(in) :: selected(:)
        !> Whether the tests ran in child processes.
        logical, intent(in) :: is_isolated
        !> Outcomes of all tests. The results of the selected tests are set.
        type(outcome_type), intent(inout) :: outcomes(:)
        integer :: position

        do position = 1, size(selected)
            associate (test => tests(selected(position)), outcome => outcomes(selected(position)))
                ! A skip directive takes precedence over all others.
                if (is_active(test%skip, test%skip_compiler)) then
                    call set_result(outcome, result_skip, test%skip)
                    cycle
                end if
                if (test%is_error_stop .and. .not. is_isolated) then
                    call set_result(outcome, result_skip, "error_stop tests cannot run with --no-isolation")
                    cycle
                end if

                ! A test that was not started gets no result, which is an internal error.
                if (.not. outcome%is_started) cycle
                if (outcome%is_ended) then
                    call judge_ended_test(test, outcome)
                else if (test%is_error_stop) then
                    call judge_error_stop(test, outcome)
                else
                    call set_result(outcome, result_error, &
                        "The test ended before its end with exit code " // to_string(outcome%exit_code))
                end if

                ! A known failure is applied to the result last.
                if (is_active(test%x_fail, test%x_fail_compiler)) call apply_x_fail(test, outcome)
            end associate
        end do
    end subroutine


    !> Set the result of a test.
    subroutine set_result(outcome, result, message)
        !> Outcome to change.
        type(outcome_type), intent(inout) :: outcome
        !> Result.
        character(len=*), intent(in) :: result
        !> Reason of the result.
        character(len=*), intent(in) :: message

        ! The results are shown and reported line by line.
        outcome%result = result
        outcome%message = to_one_line(message)
    end subroutine


    !> Judge a test that ran to its end, without regard to x_fail.
    subroutine judge_ended_test(test, outcome)
        !> Test to judge.
        type(test_type), intent(in) :: test
        !> Outcome whose result is set.
        type(outcome_type), intent(inout) :: outcome

        ! A failed assertion takes precedence over everything else.
        if (outcome%failure_count > 0) then
            call set_result(outcome, result_fail, to_string(outcome%failure_count) // " of " &
                // to_string(outcome%check_count) // " assertions failed")
        else if (allocated(outcome%skip_reason)) then
            call set_result(outcome, result_skip, outcome%skip_reason)
        else if (test%is_error_stop) then
            call set_result(outcome, result_fail, "The test ran to its end without error stop")
        else if (outcome%check_count == 0) then
            call set_result(outcome, result_fail, "No assertion was executed")
        else
            call set_result(outcome, result_pass, "")
        end if
    end subroutine


    !> Judge an error_stop test that ended before its end, without regard to x_fail.
    subroutine judge_error_stop(test, outcome)
        !> Test to judge.
        type(test_type), intent(in) :: test
        !> Outcome whose result is set.
        type(outcome_type), intent(inout) :: outcome

        ! These ends are never expected, even if the code and the message match.
        if (outcome%exit_code == 0) then
            call set_result(outcome, result_error, "The test ended with exit code 0")
            return
        else if (has_runtime_error(outcome%error_output)) then
            call set_result(outcome, result_error, "The test ended with a runtime error and exit code " &
                // to_string(outcome%exit_code))
            return
        else if (.not. allocated(test%error_stop_code) .and. is_signal(outcome%exit_code)) then
            call set_result(outcome, result_error, "The test was ended by a signal with exit code " &
                // to_string(outcome%exit_code))
            return
        end if

        ! Assertions before the end count as well.
        if (outcome%failure_count > 0) then
            call set_result(outcome, result_fail, to_string(outcome%failure_count) &
                // " assertions failed before the end")
            return
        end if

        ! Compare the code and the message if they are given.
        if (allocated(test%error_stop_code)) then
            if (outcome%exit_code /= test%error_stop_code) then
                call set_result(outcome, result_fail, "The exit code is " // to_string(outcome%exit_code) &
                    // " instead of " // to_string(test%error_stop_code))
                return
            end if
        end if
        if (allocated(test%error_stop_message)) then
            if (index(remove_library_text(outcome%error_output), test%error_stop_message) == 0) then
                call set_result(outcome, result_fail, "The standard error does not contain '" &
                    // test%error_stop_message // "'")
                return
            end if
        end if
        call set_result(outcome, result_pass, "")
    end subroutine


    !> Whether the standard error shows a runtime error or a signal.
    function has_runtime_error(error_output) result(is_true)
        !> Standard error of a test.
        character(len=*), intent(in) :: error_output
        !> Whether a text of a runtime library was found.
        logical :: is_true
        integer :: number
        integer(int64) :: found
        integer(int64) :: next

        ! These texts stand at the start of the first line or of another one.
        is_true = .false.
        do number = 1, size(error_line_starts)
            if (index(error_output, trim(error_line_starts(number))) == 1) is_true = .true.
            if (index(error_output, achar(10) // trim(error_line_starts(number))) > 0) is_true = .true.
        end do

        ! This text can stand anywhere in a line.
        if (index(error_output, signal_text) > 0) is_true = .true.

        ! A test may write a similar text itself, but without the size. Examine every occurrence,
        ! because the text of the runtime library may follow that of the test.
        next = 1
        do while (next <= len(error_output, int64))
            found = index(error_output(next:), allocation_text, kind=int64)
            if (found == 0) exit
            next = next + found - 1 + len(allocation_text)
            if (next > len(error_output, int64)) exit
            if (scan(error_output(next:next), "0123456789") == 1) is_true = .true.
        end do
    end function


    !> Remove the text that the runtime library adds when a program stops.
    !>
    !> The string of error stop and everything that the test has written are kept.
    function remove_library_text(error_output) result(text)
        !> Standard error of a test.
        character(len=*), intent(in) :: error_output
        !> Remaining lines, followed by null characters.
        character(len=:), allocatable :: text
        character(len=:), allocatable :: line
        integer :: first
        integer :: number
        integer(int64) :: length
        integer(int64) :: position
        logical :: is_added
        logical :: is_after_frame
        logical :: is_frame

        ! Fill a text of sufficient size in place. ifx creates the results of expressions with
        ! strings on the stack, which is too small for a large output. The last line may get a
        ! line break, so the text is longer by at most one character.
        allocate (character(len=len(error_output, int64) + 1) :: text)
        length = 0

        ! Examine every line, because the text of the test may follow the backtrace.
        is_frame = .false.
        position = 1
        do while (position <= len(error_output, int64))
            call take_line(error_output, position, line)

            ! A frame of the backtrace is "#" with its number, and may have a second line with the file.
            is_after_frame = is_frame
            is_frame = .false.
            if (len(line) >= 2) is_frame = line(1:1) == "#" .and. scan(line(2:2), "0123456789") == 1
            is_added = is_frame .or. (is_after_frame .and. is_source_position(line))
            do number = 1, size(added_line_starts)
                if (index(line, trim(added_line_starts(number))) == 1) is_added = .true.
            end do
            if (is_added) cycle

            ! Keep the string of the statement, which follows on the same line.
            first = 1
            do number = 1, size(stop_prefixes)
                if (index(line, trim(stop_prefixes(number)) // " ") == 1) first = len_trim(stop_prefixes(number)) + 2
            end do
            text(length + 1:length + len(line) - first + 1) = line(first:)
            length = length + len(line) - first + 2
            text(length:length) = achar(10)
        end do

        ! Nothing that a user expects contains a null character.
        do position = length + 1, len(text, int64)
            text(position:position) = achar(0)
        end do
    end function


    !> Whether a line has the form with which gfortran shows the source of a frame.
    pure function is_source_position(line) result(is_true)
        !> Line of the standard error.
        character(len=*), intent(in) :: line
        !> Whether it is a tab, "at ", a file, a colon, and a line number.
        logical :: is_true
        integer :: colon

        ! The name of the file may contain a colon, too.
        colon = index(line, ":", back=.true.)
        is_true = index(line, achar(9) // "at ") == 1 .and. colon > 0 .and. colon < len(line) &
            .and. verify(line(colon + 1:), "0123456789") == 0
    end function


    !> Whether an exit code represents termination by a signal.
    pure function is_signal(exit_code) result(is_true)
        !> Exit code of a child.
        integer, intent(in) :: exit_code
        !> Whether the child was ended by a signal, or by an exception on Windows.
        logical :: is_true

        ! signal_base itself is the exit code of error stop with a string in ifx.
        is_true = (exit_code > signal_base .and. exit_code <= signal_base + signal_maximum) &
            .or. (exit_code >= windows_exception_first .and. exit_code <= windows_exception_last)
    end function


    !> Change the result of a test with a known failure.
    subroutine apply_x_fail(test, outcome)
        !> Test with an x_fail directive that holds.
        type(test_type), intent(in) :: test
        !> Outcome whose result is changed.
        type(outcome_type), intent(inout) :: outcome

        ! A skipped test stays skipped.
        select case (outcome%result)
        case (result_pass)
            call set_result(outcome, result_x_pass, "The test passed, although it is marked as x_fail: " &
                // test%x_fail)
        case (result_fail, result_error)
            call set_result(outcome, result_x_fail, test%x_fail // " (" // outcome%message // ")")
        end select
    end subroutine


    !> Check that every selected test has a result.
    subroutine check_completeness(selected, outcomes, error_message)
        !> Numbers of the selected tests.
        integer, intent(in) :: selected(:)
        !> Outcomes of all tests.
        type(outcome_type), intent(in) :: outcomes(:)
        !> Description of the error if a result is missing.
        character(len=:), allocatable, intent(out) :: error_message
        integer :: missing_count
        integer :: position

        ! A test without a result could hide a failure.
        missing_count = 0
        do position = 1, size(selected)
            if (.not. allocated(outcomes(selected(position))%result)) missing_count = missing_count + 1
        end do
        if (missing_count > 0) then
            error_message = to_string(missing_count) // " of " // to_string(size(selected)) &
                // " tests have no result"
        end if
    end subroutine


    !> Write the results to a file with columns separated by tabs.
    subroutine write_report(path, tests, selected, outcomes, error_message)
        !> File to write.
        character(len=*), intent(in) :: path
        !> All tests.
        type(test_type), intent(in) :: tests(:)
        !> Numbers of the selected tests.
        integer, intent(in) :: selected(:)
        !> Outcomes of all tests.
        type(outcome_type), intent(in) :: outcomes(:)
        !> Description of the error.
        character(len=:), allocatable, intent(out) :: error_message
        character(len=*), parameter :: tab = achar(9)
        character(len=:), allocatable :: check_count
        character(len=:), allocatable :: exit_code
        integer :: io_status
        integer :: position
        integer :: unit

        ! Write the header.
        open (newunit=unit, file=path, status="replace", action="write", iostat=io_status)
        if (io_status == 0) write (unit, "(A)", iostat=io_status) "name" // tab // "result" // tab &
            // "check_count" // tab // "failure_count" // tab // "exit_code" // tab // "message"

        ! Write one line for each test.
        do position = 1, size(selected)
            associate (outcome => outcomes(selected(position)))
                ! Only one of these columns applies to a test that was executed.
                check_count = to_string(outcome%check_count)
                exit_code = ""
                if (outcome%is_started .and. .not. outcome%is_ended) then
                    check_count = ""
                    exit_code = to_string(outcome%exit_code)
                end if
                if (io_status == 0) write (unit, "(A)", iostat=io_status) &
                    to_one_line(tests(selected(position))%name) // tab // outcome%result // tab &
                    // check_count // tab // to_string(outcome%failure_count) // tab // exit_code &
                    // tab // outcome%message
            end associate
        end do

        ! An incomplete report must not be mistaken for a complete one.
        if (io_status == 0) close (unit, iostat=io_status)
        if (io_status /= 0) error_message = "the report cannot be written: '" // path // "'"
    end subroutine


    !> Show the tests whose result is not PASS, and the number of tests for each result.
    subroutine show_results(tests, selected, outcomes, is_successful)
        !> All tests.
        type(test_type), intent(in) :: tests(:)
        !> Numbers of the selected tests.
        integer, intent(in) :: selected(:)
        !> Outcomes of all tests.
        type(outcome_type), intent(in) :: outcomes(:)
        !> Whether the whole run succeeds.
        logical, intent(out) :: is_successful
        character(len=6), parameter :: results(6) = [character(len=6) :: result_pass, result_fail, &
            result_error, result_x_fail, result_x_pass, result_skip]
        integer :: counts(size(results))
        integer :: kind_number
        integer :: position

        ! Count each test, but show only those that need attention. The others would hide them.
        counts = 0
        print "(A)", ""
        print "(A)", "Results"
        do position = 1, size(selected)
            associate (test => tests(selected(position)), outcome => outcomes(selected(position)))
                where (results == outcome%result) counts = counts + 1
                if (outcome%result == result_pass) cycle
                print "(A)", get_color(outcome%result) // "[" // outcome%result // "]" // color_reset() // " " &
                    // get_title(test)
                if (len(outcome%message) > 0) print "(A)", "    " // outcome%message

                ! A known failure needs no details.
                if (outcome%result == result_fail .or. outcome%result == result_error) call show_failures(outcome)
            end associate
        end do

        ! Show the counts last, so that they are easy to find.
        if (counts(1) < size(selected)) print "(A)", ""
        print "(A,I0)", "Total: ", size(selected)
        do kind_number = 1, size(results)
            print "(A,I0)", trim(results(kind_number)) // ": ", counts(kind_number)
        end do

        ! Count the successes, so that an unknown result is a failure.
        is_successful = sum(counts, mask=results == result_pass .or. results == result_x_fail &
            .or. results == result_skip) == size(selected)
    end subroutine


    !> Show the names of the failed assertions of a test.
    subroutine show_failures(outcome)
        !> Outcome of the test.
        type(outcome_type), intent(in) :: outcome
        integer :: number

        ! The values are not repeated, because they may be long.
        do number = 1, min(outcome%failure_count, maximum_name_count)
            print "(A)", "    - " // outcome%failure_names(number)%text
        end do
        if (outcome%failure_count > maximum_name_count) then
            print "(A)", "    - and " // to_string(outcome%failure_count - maximum_name_count) // " more"
        end if
    end subroutine


    !> Get the color of a result.
    function get_color(result) result(color)
        !> Result of a test.
        character(len=*), intent(in) :: result
        !> Text that starts the color.
        character(len=:), allocatable :: color

        ! Red marks the results that make the run fail.
        select case (result)
        case (result_pass)
            color = color_green()
        case (result_x_fail, result_skip)
            color = color_yellow()
        case default
            color = color_red()
        end select
    end function


    !> Convert an integer to a string.
    pure function to_string(value) result(string)
        !> Value to convert.
        integer, intent(in) :: value
        !> Decimal digits.
        character(len=:), allocatable :: string
        character(len=20) :: buffer

        ! Write it to a buffer, and remove the blanks.
        write (buffer, "(I0)") value
        string = trim(buffer)
    end function
end module fortest_runner
