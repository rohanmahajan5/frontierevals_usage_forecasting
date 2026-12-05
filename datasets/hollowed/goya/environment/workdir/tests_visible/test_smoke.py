"""Smoke test: the public API is importable. Not the grading tests."""


def test_import_0():
    from goya.errors import GoyaPropError, GoyaRuntimeError, GoyaSyntaxError, IncompleteInput, show_error  # noqa: F401


def test_import_1():
    from goya.gui import STATE, GoyaTimer, reset_state, GoyaCheckBox, GoyaCombo, GoyaList, GoyaSlider, GoyaMultiline, GoyaImage, GoyaForm, GoyaButton, GoyaLabel, GoyaTextBox, GoyaRadio, GoyaSwitch, GoyaProgress  # noqa: F401


def test_import_2():
    from goya.interpreter import Interpreter  # noqa: F401


def test_import_3():
    from goya.lexer import Lexer  # noqa: F401


def test_import_4():
    from goya.normalize import to_latin_digits  # noqa: F401


def test_import_5():
    from goya.parser import Attr, AttrAssign, Parser, Assign, Call, ExprStmt, ForRange, FuncDef, If, While  # noqa: F401
