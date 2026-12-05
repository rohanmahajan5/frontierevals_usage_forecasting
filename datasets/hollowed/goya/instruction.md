# Job: implement `goya`

This repository is `goya-lang` 0.1.0: گویا — زبان برنامه‌نویسی فارسی | Goya: a Persian programming language. Its code has been
removed; the documentation and other files remain. Implement the package `goya/`
at the repository root so that it behaves as the documentation describes.

## Public contract

The package must provide this public API. Everything else, including internal modules,
helpers and data structures, is up to you.

```python
# goya.errors

class GoyaPropError(GoyaError):
    """ویژگی ناشناخته روی کنترل/شیء GUI"""
    kind = 'خطای ویژگی'

class GoyaRuntimeError(GoyaError):
    kind = 'خطای اجرا'

class GoyaSyntaxError(GoyaError):
    kind = 'خطای نگارشی'

class IncompleteInput(GoyaSyntaxError):
    """ورودی هنوز تموم نشده — REPL از این استفاده می\u200cکنه تا چند سطری بخونه"""

    def __init__(self, message='ورودی ناتمام است', line=None):
        ...

def show_error(err, source=''):
    """نمایش خطا به شکل خوانا: شماره سطر + پیام فارسی + خود سطر خطادار"""
    ...



# goya.gui

STATE = {'active': False, 'forms': [], 'controls': [], 'current_form': None}

class GoyaTimer(GoyaControl):
    """تایمر نامرئی — هر «فاصله» میلی\u200cثانیه یک\u200cبار تابع {نام}_تیک صدا زده می\u200cشه"""
    kind = 'تایمر'
    _PROPS = {'فاصله': 'interval'}
    _EVENTS = ['تیک']

    def __init__(self, interval):
        ...

    def bind_event(self, evt, fn):
        ...

    def start(self, win):
        ...

def reset_state():
    ...

class GoyaCheckBox(GoyaControl):
    kind = 'چک\u200cباکس'
    _PROPS = {'متن': 'text', 'انتخاب\u200cشده': 'checked'}
    _EVENTS = ['تغییر']

    def __init__(self, form, text, x, y):
        ...

    def bind_event(self, evt, fn):
        ...

    def fire(self):
        ...

class GoyaCombo(GoyaControl):
    """لیست بازشو"""
    kind = 'کامبو'
    _PROPS = {'آیتم\u200cها': 'items', 'انتخاب\u200cشده': 'selected'}
    _EVENTS = ['انتخاب', 'تغییر']

    def __init__(self, form, items, x, y):
        ...

    def bind_event(self, evt, fn):
        ...

class GoyaList(GoyaControl):
    """لیست انتخابی — آیتم\u200cها با کلیک انتخاب می\u200cشن"""
    kind = 'لیست'
    _PROPS = {'آیتم\u200cها': 'items', 'انتخاب\u200cشده': 'selected'}
    _EVENTS = ['انتخاب']

    def __init__(self, form, items, x, y):
        ...

    def bind_event(self, evt, fn):
        ...

class GoyaSlider(GoyaControl):
    kind = 'لغزنده'
    _PROPS = {'مقدار': 'value', 'کمینه': 'low', 'بیشینه': 'high'}
    _EVENTS = ['تغییر']

    def __init__(self, form, low, high, x, y):
        ...

    def bind_event(self, evt, fn):
        ...

class GoyaMultiline(GoyaControl):
    kind = 'چندخطی'
    _PROPS = {'متن': 'text'}
    _EVENTS = ['تغییر']

    def __init__(self, form, text, x, y):
        ...

    def bind_event(self, evt, fn):
        ...

class GoyaImage(GoyaControl):
    kind = 'تصویر'
    _PROPS = {'فایل': 'file'}
    _EVENTS = ['کلیک']

    def __init__(self, form, path, x, y):
        ...

    def set_file(self, path):
        ...

    def set_on_click(self, fn):
        ...

    def fire(self):
        ...

class GoyaForm:
    """پنجره\u200cی برنامه"""
    is_goya_widget = True

    def __init__(self, title, width, height):
        ...

    def goya_get(self, name):
        ...

    def goya_set(self, name, value):
        ...

    def run(self):
        ...

class GoyaButton(GoyaControl):
    kind = 'دکمه'
    _PROPS = {'متن': 'text'}
    _EVENTS = ['کلیک', 'دبل\u200cکلیک']

    def __init__(self, form, text, x, y):
        ...

    def set_on_click(self, fn):
        ...

    def bind_event(self, evt, fn):
        ...

    def click(self):
        ...

class GoyaLabel(GoyaControl):
    kind = 'برچسب'
    _PROPS = {'متن': 'text'}
    _EVENTS = ['کلیک']

    def __init__(self, form, text, x, y):
        ...

class GoyaTextBox(GoyaControl):
    kind = 'کادر'
    _PROPS = {'متن': 'text'}
    _EVENTS = ['تغییر']

    def __init__(self, form, placeholder, x, y):
        ...

    def bind_event(self, evt, fn):
        ...

class GoyaRadio(GoyaControl):
    """دکمه رادیو — رادیوهای یک فرم یک گروه\u200cاند (انتخاب یکی، بقیه خاموش)"""
    kind = 'رادیو'
    _PROPS = {'متن': 'text', 'انتخاب\u200cشده': 'checked'}
    _EVENTS = ['تغییر']

    def __init__(self, form, text, x, y):
        ...

    def select(self):
        ...

    def bind_event(self, evt, fn):
        ...

class GoyaSwitch(GoyaControl):
    kind = 'کلید'
    _PROPS = {'متن': 'text', 'روشن': 'on'}
    _EVENTS = ['تغییر']

    def __init__(self, form, text, x, y):
        ...

    def bind_event(self, evt, fn):
        ...

class GoyaProgress(GoyaControl):
    kind = 'نوار پیشرفت'
    _PROPS = {'مقدار': 'value'}
    _EVENTS = []

    def __init__(self, form, x, y):
        ...



# goya.interpreter

class Interpreter:

    def __init__(self, input_fn=None, time_limit=10.0):
        ...

    def reset_clock(self):
        """شروع دوباره\u200cی ساعت محافظ — برای REPL که با یک مفسر چند ورودی اجرا می\u200cشه"""
        ...

    def run(self, program):
        ...

    def evaluate(self, expr, env=None):
        ...

    def exec_stmt(self, st, env):
        ...

    def eval_expr(self, e, env):
        ...

    def call_function(self, func, args, line=None):
        """فراخوانی مستقیم یک مقدار تابع — موتور GUI برای رویدادها استفاده می\u200cکنه"""
        ...



# goya.lexer

class Lexer:

    def __init__(self, source):
        ...

    def lex(self):
        ...



# goya.normalize

def to_latin_digits(text):
    ...



# goya.parser

@dataclass
class Attr:
    """دسترسی به ویژگی: کادر۱.متن"""
    obj: object
    name: str
    line: int

@dataclass
class AttrAssign:
    """انتساب به ویژگی: کادر۱.متن = «سلام»"""
    obj: object
    name: str
    expr: object
    line: int

class Parser:

    def __init__(self, tokens):
        ...

    def peek(self, offset=0):
        ...

    def advance(self):
        ...

    def kw(self, tok):
        """کلیدواژه\u200cی یک توکن NAME (بدون نیم\u200cفاصله)"""
        ...

    def at_kw(self, word):
        ...

    def eat_kw(self, word):
        ...

    def at_op(self, op):
        ...

    def eat_op(self, op):
        ...

    def error(self, msg, tok=None):
        ...

    def parse(self):
        ...

    def statement(self):
        ...

    def if_statement(self):
        ...

    def while_statement(self):
        ...

    def for_statement(self):
        ...

    def func_statement(self):
        ...

    def return_statement(self):
        ...

    def expression(self):
        ...

@dataclass
class Assign:
    name: str
    expr: object
    line: int

@dataclass
class Call:
    func: 'Name'
    args: List[object]
    line: int

@dataclass
class ExprStmt:
    expr: object

@dataclass
class ForRange:
    var: str
    start: object
    end: object
    body: List[object]
    line: int

@dataclass
class FuncDef:
    name: str
    params: List[str]
    body: List[object]
    line: int

@dataclass
class If:
    cond: object
    then: List[object]
    elifs: List[Tuple[object, List[object]]]
    els: Optional[List[object]]

@dataclass
class While:
    cond: object
    body: List[object]
```

## Working in the repo

- Python 3.12. Installed in the image: `pytest`, `customtkinter`, `Pillow`.
- `pytest tests_visible` runs a minimal smoke test (also available through
  `run_visible_tests()`). It does not check everything.
