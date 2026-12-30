"""Decimal rules of the calculator, the same as the k8s version."""

from decimal import Decimal, localcontext
from enum import Enum

# Bounding the magnitude and the decimal places keeps every result small: without the second
# limit, 1e-5000000 would be printed as a string of 5 million digits.
MAX_ABS_OPERAND = Decimal("1e15")
MAX_DECIMAL_PLACES = 15
# A valid operand has at most 31 digits (16 integer, 15 decimal), so a product has at most 62.
# The default precision (28) would round add, sub and mul.
EXACT_PRECISION = 64


class InvalidInputError(Exception):
    """The request was rejected. Translated to 400; the message is safe for the caller."""

    code = "VALIDATION_ERROR"


class DivisionByZeroError(InvalidInputError):
    code = "DIVISION_BY_ZERO"

    def __init__(self) -> None:
        super().__init__("Division by zero is not allowed.")


def validate_operand(value: Decimal) -> None:
    """An operand must be finite, within range and not overly precise."""
    if not value.is_finite():
        raise InvalidInputError("Operands must be finite numbers.")
    # copy_abs never signals, unlike abs(), which overflows for exponents such as 1e1000000.
    if value.copy_abs() > MAX_ABS_OPERAND:
        raise InvalidInputError(
            f"Operands must be between -{MAX_ABS_OPERAND} and {MAX_ABS_OPERAND}."
        )
    exponent = value.as_tuple().exponent
    if isinstance(exponent, int) and exponent < -MAX_DECIMAL_PLACES:
        raise InvalidInputError(f"Operands must have at most {MAX_DECIMAL_PLACES} decimal places.")


class Operation(Enum):
    ADD = "add"
    SUB = "sub"
    MUL = "mul"
    DIV = "div"

    def calculate(self, a: Decimal, b: Decimal) -> Decimal:
        validate_operand(a)
        validate_operand(b)
        if self is Operation.DIV:
            if b == 0:
                raise DivisionByZeroError()
            # A quotient may not terminate: 28 significant digits, as in the k8s version.
            return a / b
        with localcontext(prec=EXACT_PRECISION):
            match self:
                case Operation.ADD:
                    return a + b
                case Operation.SUB:
                    return a - b
                case Operation.MUL:
                    return a * b
