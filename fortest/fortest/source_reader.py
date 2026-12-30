"""
Module providing a reader that divides free-form Fortran source into statements.
"""

# The source is read character by character, because the meaning of "!", "&", ";", and
# quotation marks depends on whether they stand inside a string, which can continue on
# the next line.

from dataclasses import dataclass


class SourceError(Exception):
    """
    Source that cannot be read reliably.

    Attributes
    ----------
    line : int
        Number of the line
    message : str
        Description of the problem
    """

    def __init__(self, line: int, message: str) -> None:
        super().__init__(message)
        self.line: int = line
        self.message: str = message


@dataclass(frozen=True)
class Statement:
    """
    One statement without comments, with joined continuation lines.

    Attributes
    ----------
    line : int
        Number of the line in which the statement starts
    text : str
        Statement. All strings are empty, so that only their quotation marks remain
    is_first_in_line : bool
        Whether no other statement precedes it in the same line
    """
    line: int
    text: str
    is_first_in_line: bool


@dataclass(frozen=True)
class Comment:
    """
    One comment.

    Attributes
    ----------
    line : int
        Number of the line
    text : str
        Text after the exclamation mark
    is_between_statements : bool
        Whether the comment has its own line, which is not inside a continued statement
    """
    line: int
    text: str
    is_between_statements: bool


def decode_source(data: bytes) -> str:
    """
    Convert the content of a source file to a string.

    Parameters
    ----------
    data : bytes
        Content of the file

    Returns
    -------
    str
        Text without a byte order mark. Bytes that are not UTF-8 are kept as
        surrogates, and can be restored with the error handler "surrogateescape"
    """
    return data.removeprefix(b"\xef\xbb\xbf").decode("utf-8", "surrogateescape")


class _Reader:
    """
    State of the reader while it goes through the lines.
    """

    def __init__(self) -> None:
        self.statements: list[Statement] = []
        self.comments: list[Comment] = []

        # Statement that is being read.
        self.characters: list[str] = []
        self.start_line: int | None = None

        # Line in which the preceding statement ended.
        self.last_line: int = 0

        # Quotation mark of the open string. A doubled one inside a string is read as the end
        # of one string and the start of another, which gives the same statements.
        self.quotation: str = ""

        # Line that ended with "&", or None if the statement is not continued.
        self.continued_line: int | None = None


    def read_line(self, number: int, line: str) -> None:
        """
        Read one line.

        Parameters
        ----------
        number : int
            Number of the line
        line : str
            Text without the line break

        Raises
        ------
        SourceError
            If the line cannot be read reliably
        """
        # Lines of the preprocessor decide which other lines exist.
        content: str = line.lstrip()
        if content.startswith("#"):
            raise SourceError(number, "a line of the preprocessor (#) is not supported in a test file")

        # Blank lines and comments may also stand between continued lines.
        if not content:
            return
        if content.startswith("!"):
            self.comments.append(Comment(number, content[1:], self.continued_line is None))
            return

        # Continue the previous line directly after a leading "&", or otherwise with a new word.
        position: int = len(line) - len(content)
        if content.startswith("&"):
            rest: str = content[1:].lstrip()
            if self.continued_line is None or not rest or rest.startswith("!"):
                raise SourceError(number, "unexpected &")
            position += 1
        elif self.continued_line is not None and not self.quotation:
            self._add(" ", number)
        self.continued_line = None

        # Read the characters until a comment or a continuation.
        while position < len(line):
            position = self._read_character(number, line, position)

        # A string or a statement that is not continued ends with the line.
        if self.continued_line is None:
            if self.quotation:
                raise SourceError(number, "a string has no end")
            self._finish_statement(number)


    def finish(self) -> None:
        """
        Check that the last statement is complete.

        Raises
        ------
        SourceError
            If the file ends within a statement
        """
        if self.continued_line is not None:
            raise SourceError(self.continued_line, "the continued statement has no end")


    def _read_character(self, number: int, line: str, position: int) -> int:
        """
        Read one character, and return the position of the next one to read.
        """
        # Only the meaning of "&" depends on the rest of the line.
        character: str = line[position]
        rest: str = line[position + 1:].strip() if character == "&" else ""

        # Inside a string, only its end and a continuation have a meaning.
        if self.quotation:
            if character == self.quotation:
                self._add(character, number)
                self.quotation = ""
            elif character == "&" and not rest:
                self.continued_line = number
                return len(line)
            return position + 1

        if character == "!":
            self.comments.append(Comment(number, line[position + 1:], False))
            return len(line)
        if character == "&":
            if rest and not rest.startswith("!"):
                raise SourceError(number, "unexpected &")
            if rest:
                self.comments.append(Comment(number, rest[1:], False))
            self.continued_line = number
            return len(line)
        if character == ";":
            self._finish_statement(number)
            return position + 1

        self._add(character, number)
        if character in "'\"":
            self.quotation = character
        return position + 1


    def _add(self, character: str, number: int) -> None:
        """
        Add a character to the statement.
        """
        self.characters.append(character)
        if self.start_line is None and not character.isspace():
            self.start_line = number


    def _finish_statement(self, number: int) -> None:
        """
        Store the statement, unless it is empty.
        """
        if self.start_line is not None:
            text: str = "".join(self.characters).strip()
            self.statements.append(Statement(self.start_line, text, self.start_line != self.last_line))
            self.last_line = number
        self.characters = []
        self.start_line = None


def read_source(text: str) -> tuple[list[Statement], list[Comment]]:
    """
    Divide free-form source into statements and comments.

    Parameters
    ----------
    text : str
        Source with LF or CRLF line endings

    Returns
    -------
    tuple[list[Statement], list[Comment]]
        Statements and comments, both in their order in the source

    Raises
    ------
    SourceError
        If the source cannot be read reliably
    """
    # Do not use splitlines, which also divides at characters that end no line in Fortran.
    reader = _Reader()
    for number, line in enumerate(text.split("\n"), 1):
        reader.read_line(number, line.removesuffix("\r"))
    reader.finish()
    return reader.statements, reader.comments
