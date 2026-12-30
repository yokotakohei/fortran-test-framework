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
