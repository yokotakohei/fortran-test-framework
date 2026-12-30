"""
Module providing the discovery of test procedures and their directives.
"""

# Fortran is not parsed completely. The statements that open and close program units,
# interfaces, and types are counted, and the others are ignored. No test may disappear
# silently, so everything that could hide a test is an error or a warning.

import os
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from fortest.source_reader import Comment, SourceError, Statement, decode_source, read_source

# File names of test files, and names that are probably meant to be one.
_TARGET_FILE: re.Pattern[str] = re.compile(r"(module_)?test_.*\.f90", re.DOTALL)
_SIMILAR_FILE: re.Pattern[str] = re.compile(
    r"(module_)?test_.*\.(f90|f95|f03|f08|f18|f|for|ftn)", re.DOTALL | re.IGNORECASE
)

# Start of the names that the generated program defines.
_RESERVED_PREFIX: str = "fortest_"

# Largest exit code that can be written as a default integer.
_MAX_CODE: int = 2**31 - 1


def _pattern(text: str) -> re.Pattern[str]:
    """
    Compile a pattern for Fortran statements, which ignores the case and knows only ASCII names.
    """
    return re.compile(text, re.IGNORECASE | re.ASCII)


# Parentheses with up to three further levels inside.
_PARENTHESES: str = r"\([^()]*\)"
for _ in range(3):
    _PARENTHESES = rf"\((?:[^()]|{_PARENTHESES})*\)"

# Start of a procedure: attributes and the type of the result, in any order.
_PREFIX: str = (
    r"(?P<prefix>(?:(?:"
    r"(?:pure|impure|elemental|recursive|non_recursive|module)\b"
    r"|double\s*precision\b"
    rf"|(?:integer|real|complex|logical|character)\b(?:\s*\*\s*(?:\d+|{_PARENTHESES}))?(?:\s*{_PARENTHESES})?"
    rf"|(?:type|class)\s*{_PARENTHESES}"
    r")\s*)*)"
)
_PROCEDURE_START: re.Pattern[str] = _pattern(rf"{_PREFIX}(?P<kind>subroutine|function)\b\s*[^\s(=%]")
_SUBROUTINE: re.Pattern[str] = _pattern(
    rf"{_PREFIX}subroutine\s+(?P<name>[a-z]\w*)\s*(?P<arguments>\([^()]*\))?\s*(?P<bind>bind\s*{_PARENTHESES})?"
)
_FUNCTION: re.Pattern[str] = _pattern(
    rf"{_PREFIX}function\s+(?P<name>[a-z]\w*)\s*(?P<arguments>\([^()]*\))"
    rf"(?:\s*(?:bind|result)\s*{_PARENTHESES})*"
)
_MODULE_PROCEDURE: re.Pattern[str] = _pattern(r"module\s+procedure\s+(?P<name>[a-z]\w*)")
_ENTRY: re.Pattern[str] = _pattern(rf"entry\s+(?P<name>[a-z]\w*)\s*(?:{_PARENTHESES}.*)?")

# Anything that seems to define a test, for statements that are not recognized.
_POSSIBLE_TEST: re.Pattern[str] = _pattern(r"\b(?:subroutine|function|procedure|entry)\s+test_")

# Other statements that open or close a scope.
_ASSIGNMENT: re.Pattern[str] = _pattern(
    rf"[a-z]\w*\s*(?:{_PARENTHESES}\s*)*(?:%\s*[a-z]\w*\s*(?:{_PARENTHESES}\s*)*)*=(?!=)"
)
_MODULE: re.Pattern[str] = _pattern(r"module\s+(?P<name>[a-z]\w*)")
_SUBMODULE: re.Pattern[str] = _pattern(r"submodule\s*\([^()]*\)\s*(?P<name>[a-z]\w*)")
_BLOCK_DATA: re.Pattern[str] = _pattern(r"block\s*data(?:\s+(?P<name>[a-z]\w*))?")
_INTERFACE: re.Pattern[str] = _pattern(r"(?:abstract\s+)?interface\b.*")
_TYPE: re.Pattern[str] = _pattern(rf"type(?:\s*,.*?::\s*|\s*::\s*|\s+)[a-z]\w*\s*(?:{_PARENTHESES})?")
_TYPE_GUARD: re.Pattern[str] = _pattern(r"type\s+is\s*\(.*")
_ENUM: re.Pattern[str] = _pattern(r"enum\s*,.*")
_END: re.Pattern[str] = _pattern(
    r"end(?:\s*(?P<kind>subroutine|function|procedure|submodule|module|interface|type|enum|block\s*data)"
    r"\b\s*(?P<name>.*))?"
)
_END_OF_CONSTRUCT: re.Pattern[str] = _pattern(
    r"end\s*(?:if|do|select|where|forall|associate|block|critical|team|file)\b.*"
)
_UNKNOWN_END: re.Pattern[str] = _pattern(r"end\s+\w.*")
_INCLUDE: re.Pattern[str] = _pattern(r"include\s*['\"].*")
_ACCESS: re.Pattern[str] = _pattern(r"(?P<access>public|private)(?:(?:\s*::\s*|\s+)(?P<names>.+))?")

# Start of a line that is code only with OpenMP. A continued line may have "&" instead of the blank.
_OPENMP_START: re.Pattern[str] = re.compile(r"^([ \t]*)!\$(?=[ \t&])", re.MULTILINE)

# Directives. The names and the arguments are case-sensitive.
_DIRECTIVE_NAMES: tuple[str, ...] = ("skip", "x_fail", "error_stop")
_OTHER_FORM: re.Pattern[str] = re.compile(
    rf"[!>\s]*@\s*({'|'.join(_DIRECTIVE_NAMES)})\b", re.IGNORECASE
)
_CONDITION: re.Pattern[str] = re.compile(r"compiler=(gfortran|ifx): +(\S.*)", re.DOTALL)
_CONDITION_START: re.Pattern[str] = re.compile(r"compiler\s*=", re.IGNORECASE)
_ERROR_STOP_ARGUMENT: re.Pattern[str] = re.compile(
    r"(?:code=(?P<code>[+-]?[0-9]+)|message=\"(?P<message>(?:[^\"]|\"\")+)\")(?:\s+|$)"
)


@dataclass(frozen=True)
class Problem:
    """
    Error or warning with its place.

    Attributes
    ----------
    path : Path
        File or directory
    line : int | None
        Number of the line, or None if the problem concerns the whole file
    message : str
        Description
    """
    path: Path
    line: int | None
    message: str

    def __str__(self) -> str:
        """
        Return the place and the description.
        """
        place: str = str(self.path) if self.line is None else f"{self.path}:{self.line}"
        return f"{place}: {self.message}"


@dataclass
class DiscoveredTest:
    """
    Test procedure with its directives.

    Attributes
    ----------
    module : str
        Name of the module
    procedure : str
        Name of the procedure
    line : int
        Number of the line in which the procedure starts
    needs_wrapper : bool
        Whether the procedure must not be passed as an argument, because it has
        bind(c) or elemental
    description : str | None
        First line of the documentation
    skip, x_fail : str | None
        Reason of the directive, or None without the directive
    skip_compiler, x_fail_compiler : str | None
        Compiler to which the directive is limited
    is_error_stop : bool
        Whether the test is expected to end with error stop
    error_stop_code : int | None
        Required exit code
    error_stop_message : str | None
        Text that the standard error must contain
    """
    module: str
    procedure: str
    line: int
    needs_wrapper: bool = False
    description: str | None = None
    skip: str | None = None
    skip_compiler: str | None = None
    x_fail: str | None = None
    x_fail_compiler: str | None = None
    is_error_stop: bool = False
    error_stop_code: int | None = None
    error_stop_message: str | None = None

    @property
    def name(self) -> str:
        """
        Name in the form module_name.procedure_name.
        """
        return f"{self.module}.{self.procedure}"


@dataclass
class Discovery:
    """
    Result of the discovery.

    Attributes
    ----------
    tests : list[DiscoveredTest]
        Tests in the order of execution
    warnings : list[Problem]
        Problems that do not prevent the generation
    errors : list[Problem]
        Problems that prevent the generation
    modules : dict[str, str]
        Place of each module that was found, by its name in lowercase
    """
    tests: list[DiscoveredTest] = field(default_factory=list)
    warnings: list[Problem] = field(default_factory=list)
    errors: list[Problem] = field(default_factory=list)
    modules: dict[str, str] = field(default_factory=dict)


@dataclass
class _Scope:
    """
    Program unit, interface, or type whose end has not been read yet.

    Attributes
    ----------
    kind : str
        Keyword of its end statement
    name : str
        Name in lowercase, or an empty string
    line : int
        Number of the line in which it starts
    has_contains : bool
        Whether its contains statement has been read
    is_private : bool
        Whether names are private by default (only for modules)
    access : dict[str, str]
        "public" or "private" for the names with a statement of their own
    tests : list[DiscoveredTest]
        Tests of the module
    declared : list[tuple[int, str]]
        Line and name of each test whose body must stand elsewhere
    bodies : set[str]
        Names in lowercase of the procedures directly inside the scope
    """
    kind: str
    name: str
    line: int
    has_contains: bool = False
    is_private: bool = False
    access: dict[str, str] = field(default_factory=dict)
    tests: list[DiscoveredTest] = field(default_factory=list)
    declared: list[tuple[int, str]] = field(default_factory=list)
    bodies: set[str] = field(default_factory=set)

    @property
    def is_procedure(self) -> bool:
        """
        Whether the scope is a procedure.
        """
        return self.kind in ("subroutine", "function", "procedure")


class _FileExaminer:
    """
    Examination of one test file.
    """

    def __init__(self, path: Path, discovery: Discovery) -> None:
        self.path: Path = path
        self.discovery: Discovery = discovery
        self.scopes: list[_Scope] = []
        self.tests: list[DiscoveredTest] = []
        self.warnings: list[Problem] = []
        self.errors: list[Problem] = []

        # Comments by line, and the directives that belong to no test so far.
        self.comments: dict[int, Comment] = {}
        self.unused_directives: set[int] = set()

        # Name of the last module that was opened, with its case.
        self.module_name: str = ""


    def examine(self) -> None:
        """
        Read the file, and add its tests and problems to the discovery.
        """
        # After an error in the structure, the rest of the file has no reliable meaning.
        try:
            text: str = decode_source(self.path.read_bytes())
            statements, comments = read_source(text)
            self._read_comments(comments)
            for statement in statements:
                self._examine_statement(statement)
            if self.scopes:
                raise SourceError(self.scopes[-1].line, f"the {self.scopes[-1].kind} has no end")
            self._report_unused_directives()
            self._examine_openmp(text, statements)
        except OSError as error:
            self.errors.append(Problem(self.path, None, f"the file cannot be read: {error.strerror}"))
        except SourceError as error:
            self._add_error(error.line, error.message)

        # A file without tests was probably meant to have some.
        if not self.tests and not self.errors:
            self.warnings.append(Problem(self.path, None, "the file contains no tests that can be run"))

        # Show the problems in the order of the source.
        self.discovery.tests += self.tests
        self.discovery.warnings += sorted(self.warnings, key=lambda problem: problem.line or 0)
        self.discovery.errors += sorted(self.errors, key=lambda problem: problem.line or 0)


    def _add_error(self, line: int, message: str) -> None:
        """
        Add an error of this file.
        """
        self.errors.append(Problem(self.path, line, message))


    def _add_warning(self, line: int, message: str) -> None:
        """
        Add a warning of this file.
        """
        self.warnings.append(Problem(self.path, line, message))


    def _read_comments(self, comments: list[Comment]) -> None:
        """
        Store the comments, and find the directives among them.
        """
        for comment in comments:
            self.comments[comment.line] = comment
            other_form: re.Match[str] | None = _OTHER_FORM.match(comment.text)
            if comment.text.startswith("@"):
                self.unused_directives.add(comment.line)
            elif other_form:
                name: str = other_form.group(1).lower()
                self._add_error(comment.line, f"a directive must be written as !@{name}")


    def _examine_openmp(self, text: str, statements: list[Statement]) -> None:
        """
        Add a warning for each test that exists only with OpenMP.

        Parameters
        ----------
        text : str
            Source of the file
        statements : list[Statement]
            Statements without OpenMP
        """
        # Read the source as a compiler with OpenMP does.
        openmp_text, count = _OPENMP_START.subn(r"\1  ", text)
        if count == 0:
            return
        try:
            openmp_statements, _ = read_source(openmp_text)
        except SourceError as error:
            self._add_warning(error.line, f"tests in lines for OpenMP (!$) are not found: {error.message}")
            return

        # Only the additional statements matter.
        additional = Counter((statement.line, statement.text) for statement in openmp_statements)
        additional -= Counter((statement.line, statement.text) for statement in statements)
        for line, statement_text in additional:
            if _POSSIBLE_TEST.search(statement_text) and not _END.fullmatch(statement_text):
                self._add_warning(line, f"'{statement_text}' is not run, because it depends on lines for OpenMP (!$)")


    def _report_unused_directives(self) -> None:
        """
        Add an error for each directive that would be ignored.
        """
        for line in self.unused_directives:
            self._add_error(
                line,
                f"the directive '!{self.comments[line].text.rstrip()}' does not belong to a test."
                " It must stand in the comments directly before a test procedure",
            )


    def _examine_statement(self, statement: Statement) -> None:
        """
        Update the scopes for one statement, and find tests.

        Raises
        ------
        SourceError
            If the statement cannot stand here, or may hide a test
        """
        # A label has no meaning here. Keywords are also valid names of variables.
        text: str = re.sub(r"^\d+\s*", "", statement.text)
        scope: _Scope | None = self.scopes[-1] if self.scopes else None
        if scope is not None and _ASSIGNMENT.match(text):
            return

        # Statements that are allowed in several places.
        if _INCLUDE.fullmatch(text):
            if scope is None or not scope.is_procedure:
                self._add_warning(statement.line, "tests in a file of an include line are not found")
        elif end := _END.fullmatch(text):
            self._close_scope(statement, end)
        elif scope is not None and scope.kind in ("type", "enum"):
            return
        elif _PROCEDURE_START.match(text):
            self._open_procedure(statement, text)
        elif scope is None:
            self._open_unit(statement, text)
        elif scope.kind == "interface":
            return
        elif re.fullmatch(r"contains", text, re.IGNORECASE):
            scope.has_contains = True
        else:
            self._examine_other_statement(statement, text, scope)


    def _examine_other_statement(self, statement: Statement, text: str, scope: _Scope) -> None:
        """
        Examine a statement inside a program unit that is neither its end nor a usual procedure.
        """
        line: int = statement.line
        if _END_OF_CONSTRUCT.fullmatch(text):
            return
        if _UNKNOWN_END.fullmatch(text):
            raise SourceError(line, f"the statement '{text}' is not understood")

        # Interfaces and types may contain names that look like tests.
        if _INTERFACE.fullmatch(text):
            self.scopes.append(_Scope("interface", "", line))
        elif _TYPE.fullmatch(text) and not (scope.is_procedure and _TYPE_GUARD.fullmatch(text)):
            self.scopes.append(_Scope("type", "", line))
        elif _ENUM.fullmatch(text):
            self.scopes.append(_Scope("enum", "", line))

        # The body of a procedure whose interface stands elsewhere.
        elif scope.has_contains and (procedure := _MODULE_PROCEDURE.fullmatch(text)):
            self._warn_about_test(line, procedure["name"], "is a module procedure body")
            scope.bodies.add(procedure["name"].lower())
            self.scopes.append(_Scope("procedure", procedure["name"].lower(), line))
        elif scope.is_procedure and (entry := _ENTRY.fullmatch(text)):
            if not self._is_internal(self.scopes[:-1]):
                self._warn_about_test(line, entry["name"], "is an entry statement")

        # Statements about the accessibility of the names of a module.
        elif scope.kind == "module" and not scope.has_contains and (access := _ACCESS.fullmatch(text)):
            if access["names"] is None:
                scope.is_private = access["access"].lower() == "private"
            else:
                for name in access["names"].split(","):
                    scope.access[name.strip().lower()] = access["access"].lower()

        elif _POSSIBLE_TEST.search(text):
            raise SourceError(line, f"the statement '{text}' is not understood, but may define a test")


    @staticmethod
    def _is_internal(parents: list[_Scope]) -> bool:
        """
        Return whether a procedure with these surrounding scopes is an internal one.
        """
        return any(parent.is_procedure for parent in parents)


    def _warn_about_test(self, line: int, name: str, reason: str, subject: str = "it") -> None:
        """
        Add a warning if a procedure that is not run has the name of a test.
        """
        if name.lower().startswith("test_"):
            self._add_warning(line, f"{name} is not run, because {subject} {reason}")


    def _open_unit(self, statement: Statement, text: str) -> None:
        """
        Open a module, a submodule, or a block data unit outside all scopes.

        Raises
        ------
        SourceError
            If the statement belongs to a main program
        """
        # The statement of a main program is optional, so any other one starts it.
        for kind, pattern in [("module", _MODULE), ("submodule", _SUBMODULE), ("blockdata", _BLOCK_DATA)]:
            if unit := pattern.fullmatch(text):
                name: str = unit["name"] or ""
                self.scopes.append(_Scope(kind, name.lower(), statement.line))
                self.module_name = name
                if kind == "module":
                    self._check_module_name(statement.line, name)
                return
        if _POSSIBLE_TEST.search(text):
            raise SourceError(statement.line, f"the statement '{text}' is not understood, but may define a test")
        raise SourceError(
            statement.line,
            "a test file must not contain a main program. Rewrite it as a module procedure whose name"
            " starts with test_, or rename the file so that its name does not start with test_ or module_test_",
        )


    def _check_module_name(self, line: int, name: str) -> None:
        """
        Add an error if another module of the directory has the same name.
        """
        place: str = f"{self.path}:{line}"
        other: str = self.discovery.modules.setdefault(name.lower(), place)
        if other != place:
            self._add_error(line, f"the module {name} already exists in {other}")


    def _open_procedure(self, statement: Statement, text: str) -> None:
        """
        Open a subroutine or a function, and add it to the tests if it is one.

        Raises
        ------
        SourceError
            If the statement is not understood or cannot stand here
        """
        # Without the exact form, neither the name nor the arguments are known.
        line: int = statement.line
        procedure: re.Match[str] | None = _SUBROUTINE.fullmatch(text) or _FUNCTION.fullmatch(text)
        if procedure is None:
            raise SourceError(line, f"the procedure statement '{text}' is not understood")
        kind: str = "subroutine" if _SUBROUTINE.fullmatch(text) else "function"
        name: str = procedure["name"]
        parents: list[_Scope] = list(self.scopes)
        parent: _Scope | None = parents[-1] if parents else None
        self.scopes.append(_Scope(kind, name.lower(), line))

        # Procedures in an interface are only declared, and internal ones are only visible inside.
        if parent is not None and parent.kind != "interface" and not parent.has_contains:
            raise SourceError(line, f"unexpected procedure. The {parent.kind} in line {parent.line} has no end yet")
        if any(scope.kind == "interface" for scope in parents) or self._is_internal(parents):
            self._store_declaration(line, procedure, kind, parents)
            return
        if parent is not None:
            parent.bodies.add(name.lower())

        # Find the reason if the main program cannot call it.
        if not name.lower().startswith("test_"):
            return
        if kind == "function":
            self._warn_about_test(line, name, "is a function")
        elif (procedure["arguments"] or "()")[1:-1].strip():
            self._warn_about_test(line, name, "has arguments")
        elif parent is None:
            self._warn_about_test(line, name, "is not inside a module")
        elif parent.kind != "module":
            self._warn_about_test(line, name, f"is inside a {parent.kind} and not directly inside a module")
        else:
            attributes: list[str] = procedure["prefix"].lower().split()
            test = DiscoveredTest(
                self.module_name, name, line,
                needs_wrapper=procedure["bind"] is not None or "elemental" in attributes,
                is_error_stop="error_stop" in name.lower(),
            )
            self._read_directives(test, statement)
            parent.tests.append(test)


    @staticmethod
    def _store_declaration(line: int, procedure: re.Match[str], kind: str, parents: list[_Scope]) -> None:
        """
        Store the declaration of a test whose body may stand in a submodule.

        Parameters
        ----------
        line : int
            Number of the line
        procedure : re.Match[str]
            Statement that starts the declaration
        kind : str
            "subroutine" or "function"
        parents : list[_Scope]
            Scopes around the declaration
        """
        is_test: bool = (
            kind == "subroutine"
            and procedure["name"].lower().startswith("test_")
            and "module" in procedure["prefix"].lower().split()
            and not (procedure["arguments"] or "()")[1:-1].strip()
        )
        if is_test and len(parents) == 2 and parents[1].kind == "interface":
            parents[0].declared.append((line, procedure["name"]))


    def _close_scope(self, statement: Statement, end: re.Match[str]) -> None:
        """
        Close the innermost scope.

        Raises
        ------
        SourceError
            If the statement does not end this scope
        """
        # A statement without a keyword ends only program units and procedures.
        if not self.scopes:
            raise SourceError(statement.line, "unexpected end")
        scope: _Scope = self.scopes[-1]
        kind: str = re.sub(r"\s", "", end["kind"] or "").lower()
        is_matching: bool = kind == scope.kind or (not kind and scope.kind not in ("interface", "type", "enum"))

        # The name of an interface has other forms, such as operator(+), and is not needed.
        name: str = (end["name"] or "").strip().lower()
        if name and scope.name and name != scope.name:
            is_matching = False
        if not is_matching:
            raise SourceError(
                statement.line, f"'{statement.text}' does not end the {scope.kind} in line {scope.line}"
            )
        self.scopes.pop()

        # A body in another file may not be examined at all.
        for line, test_name in scope.declared:
            if test_name.lower() not in scope.bodies:
                self._warn_about_test(line, test_name, f"body is not in this {scope.kind}", "its")

        # The compiler would show an error that does not explain the reason.
        if scope.tests and scope.name.startswith(_RESERVED_PREFIX):
            self._add_error(
                scope.line,
                f"the name of the module {scope.tests[0].module} starts with {_RESERVED_PREFIX},"
                " which is reserved for the generated program. Rename the module",
            )

        # The accessibility is known only after the whole module has been read.
        for test in scope.tests:
            access: str = scope.access.get(test.procedure.lower(), "private" if scope.is_private else "public")
            if access == "private":
                self._add_error(
                    test.line,
                    f"{test.procedure} is private, so that the main program cannot call it."
                    f" Remove private, or add 'public :: {test.procedure}'",
                )
            self.tests.append(test)


    def _read_directives(self, test: DiscoveredTest, statement: Statement) -> None:
        """
        Read the comments directly before a test.

        Parameters
        ----------
        test : DiscoveredTest
            Test to complete
        statement : Statement
            Statement that starts the procedure
        """
        # Collect the comments from the statement upwards. They belong to the first statement of the line.
        if not statement.is_first_in_line:
            return
        lines: list[int] = []
        line: int = statement.line - 1
        while line in self.comments and self.comments[line].is_between_statements:
            lines.insert(0, line)
            line -= 1

        # Read them in the order of the source.
        names: set[str] = set()
        for line in lines:
            text: str = self.comments[line].text
            if line in self.unused_directives:
                self.unused_directives.remove(line)
                try:
                    self._read_directive(test, text[1:], names)
                except ValueError as error:
                    self._add_error(line, str(error))
            elif text.startswith(">") and test.description is None:
                test.description = text[1:].strip() or None


    @staticmethod
    def _read_directive(test: DiscoveredTest, text: str, names: set[str]) -> None:
        """
        Read one directive.

        Parameters
        ----------
        test : DiscoveredTest
            Test to complete
        text : str
            Text after "!@"
        names : set[str]
            Names of the directives that the test already has. The new one is added

        Raises
        ------
        ValueError
            If the directive is wrong
        """
        # Separate the name.
        name: str = re.split(r"\s", text, maxsplit=1)[0]
        value: str = text[len(name):].strip()
        if name not in _DIRECTIVE_NAMES:
            raise ValueError(
                f"unknown directive '!@{name}'. The directives are "
                + ", ".join(f"!@{known}" for known in _DIRECTIVE_NAMES)
            )
        if name in names:
            raise ValueError(f"!@{name} is written more than once for {test.procedure}")
        names.add(name)

        # Read the arguments of error_stop from left to right.
        if name == "error_stop":
            test.is_error_stop = True
            position: int = 0
            while position < len(value):
                argument = _ERROR_STOP_ARGUMENT.match(value, position)
                if argument is None:
                    raise ValueError(
                        f"'{value[position:]}' is not understood. The form is"
                        ' !@error_stop code=integer message="string", where both arguments are optional'
                    )
                position = argument.end()
                if argument["code"] is not None:
                    if test.error_stop_code is not None or abs(int(argument["code"])) > _MAX_CODE:
                        raise ValueError("code of !@error_stop is written twice or too large")
                    test.error_stop_code = int(argument["code"])
                else:
                    if test.error_stop_message is not None:
                        raise ValueError("message of !@error_stop is written twice")
                    test.error_stop_message = argument["message"].replace('""', '"')
            return

        # Separate the condition from the reason.
        compiler: str | None = None
        if _CONDITION_START.match(value):
            condition: re.Match[str] | None = _CONDITION.fullmatch(value)
            if condition is None:
                raise ValueError(
                    f"'{value}' is not understood. The form is !@{name} compiler=gfortran: reason"
                    f" or !@{name} compiler=ifx: reason"
                )
            compiler, value = condition.groups()
        if not value:
            raise ValueError(f"!@{name} needs a reason")
        if name == "skip":
            test.skip, test.skip_compiler = value, compiler
        else:
            test.x_fail, test.x_fail_compiler = value, compiler


def _examine_subdirectories(directory: Path, build_directory: Path | None, discovery: Discovery) -> None:
    """
    Add a warning for each test file below the directory.

    Parameters
    ----------
    directory : Path
        Directory whose subdirectories are searched
    build_directory : Path | None
        Directory to omit
    discovery : Discovery
        Result to complete
    """
    def report(error: OSError) -> None:
        """
        Add a warning for a directory that cannot be read.
        """
        discovery.warnings.append(
            Problem(Path(error.filename), None, f"the subdirectory cannot be read: {error.strerror}")
        )

    # os.walk does not follow symbolic links. The names are sorted to give a fixed order.
    # The build systems place copies of the test files of dependencies in their directories,
    # which are recognized by CMakeCache.txt and by the manifest of fpm next to "build".
    omitted: Path | None = build_directory.resolve() if build_directory is not None else None
    for parent, directories, names in os.walk(directory, onerror=report):
        path = Path(parent)
        if path != directory and "CMakeCache.txt" in names:
            directories.clear()
            continue
        directories[:] = sorted(
            name for name in directories
            if not name.startswith(".") and (path / name).resolve() != omitted
            and not (name == "build" and "fpm.toml" in names)
        )
        if path == directory:
            continue
        for name in sorted(names):
            if _TARGET_FILE.fullmatch(name):
                discovery.warnings.append(Problem(
                    path / name, None,
                    "the tests are not run, because the file is in a subdirectory."
                    " Move it, or specify its directory",
                ))


def discover_tests(directory: Path, build_directory: Path | None = None) -> Discovery:
    """
    Find the tests in all test files directly inside a directory.

    Parameters
    ----------
    directory : Path
        Directory to search
    build_directory : Path | None
        Directory of the build system, in which test files cause no warning

    Returns
    -------
    Discovery
        Tests in the order of execution, warnings, and errors
    """
    # Compare the names here, because glob ignores the case on some systems.
    discovery = Discovery()
    try:
        names: list[str] = sorted(path.name for path in directory.iterdir() if not path.is_dir())
    except OSError as error:
        discovery.errors.append(Problem(directory, None, f"the directory cannot be read: {error.strerror}"))
        return discovery

    # Examine each file.
    for name in names:
        if _TARGET_FILE.fullmatch(name):
            _FileExaminer(directory / name, discovery).examine()
        elif _SIMILAR_FILE.fullmatch(name):
            discovery.warnings.append(Problem(
                directory / name, None,
                "the file is not examined, because its name does not have the form test_*.f90 or module_test_*.f90",
            ))

    _examine_subdirectories(directory, build_directory, discovery)

    # Success without tests would hide a wrong directory.
    if not discovery.tests and not discovery.errors:
        discovery.errors.append(Problem(directory, None, "there are no tests in this directory"))
    return discovery
