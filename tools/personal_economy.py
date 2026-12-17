"""Offline, single-currency projection for one synthetic personal case."""
from dataclasses import dataclass
from decimal import Decimal

from xblago.domain.collective_calculator import (
    AccountingError, CURRENCIES, SATOSHI, Valuation, ValueEngine, exact_arithmetic, number,
)


@dataclass(frozen=True)
class SourcedAmount:
    """ref identifies one source line; None is an explicitly unknown amount."""

    ref: str
    amount: str | None
    currency: str

    def value(self, currency: str) -> Decimal | None:
        if not isinstance(self.ref, str) or not self.ref.strip():
            raise AccountingError("A source reference is required")
        if self.currency != currency:
            raise AccountingError("Use one currency per case calculation")
        if self.amount is None:
            return None
        value = number(self.amount)
        if value.as_tuple().exponent < -CURRENCIES[currency]:
            raise AccountingError("Amount exceeds currency minor-unit precision")
        return value


def _sum_lines(lines, currency):
    """None means incomplete coverage; an empty sequence confirms a zero total."""
    if lines is None:
        return None, None
    unique = {}
    values = {}
    for line in lines:
        value = line.value(currency)
        if line.ref in values and values[line.ref] != value:
            raise AccountingError("Conflicting amounts for the same source line")
        if line.ref not in values:
            values[line.ref] = value
            unique[line.ref] = line
    total = None if None in values.values() else sum(values.values(), Decimal(0))
    return tuple(unique.values()), total


@dataclass(frozen=True)
class CaseEstimate:
    currency: str
    effective_at: int
    assessed_at: int
    alternative: SourcedAmount | None
    income_lines: tuple[SourcedAmount, ...] | None
    expense_lines: tuple[SourcedAmount, ...] | None
    dedicated_budget_before: SourcedAmount | None
    work_minutes: int | None
    income: Decimal | None
    expenses: Decimal | None
    cash_change: Decimal | None
    estimated_saving: Decimal | None
    saving_available_from_budget: Decimal | None
    saving_sats: int | None
    magnitude_valuation: Valuation | None
    valuation_issue: str | None


@exact_arithmetic
def estimate_case(*, currency: str, alternative: SourcedAmount | None,
                  income_lines, expense_lines, dedicated_budget_before: SourcedAmount | None,
                  work_minutes: int | None, effective_at: int, now: int,
                  rate_engine: ValueEngine | None = None) -> CaseEstimate:
    """Compare equivalent outcomes at case close. All inputs are read-only.

    The budget is money actually set aside for this case before its expenses.
    The available saving is the part of it freed by this choice. It does not
    authorize a payment or change any wallet, reserve or ledger.
    """
    if currency not in CURRENCIES:
        raise AccountingError("Unsupported currency")
    if type(effective_at) is not int or type(now) is not int or not 0 <= effective_at <= now:
        raise AccountingError("Invalid case or assessment time")
    if work_minutes is not None and (type(work_minutes) is not int or work_minutes < 0):
        raise AccountingError("Expected whole nonnegative work minutes or unknown")

    receipts, income = _sum_lines(income_lines, currency)
    costs, expenses = _sum_lines(expense_lines, currency)
    if {line.ref for line in receipts or ()}.intersection(line.ref for line in costs or ()):
        raise AccountingError("One source line cannot be both an income and an expense")
    price = alternative.value(currency) if alternative is not None else None
    budget = dedicated_budget_before.value(currency) if dedicated_budget_before is not None else None
    cash_change = income - expenses if income is not None and expenses is not None else None
    saving = price - expenses if price is not None and expenses is not None else None
    available = None
    if saving is not None and budget is not None:
        available = max(Decimal(0), min(saving, budget - expenses))

    valuation = sats = None
    issue = None
    if saving is None:
        issue = "INCOMPLETE_COMPARISON"
    elif rate_engine is None:
        issue = "NO_HISTORICAL_RATE"
    else:
        try:
            valuation = rate_engine.evaluate(format(abs(saving), "f"), currency,
                                             effective_at=effective_at, now=now)
        except AccountingError as error:
            issue = str(error)
        else:
            sats = int(Decimal(valuation.btc) / SATOSHI)
            if saving < 0:
                sats = -sats

    return CaseEstimate(
        currency=currency, effective_at=effective_at, assessed_at=now,
        alternative=alternative, income_lines=receipts, expense_lines=costs,
        dedicated_budget_before=dedicated_budget_before, work_minutes=work_minutes,
        income=income, expenses=expenses, cash_change=cash_change, estimated_saving=saving,
        saving_available_from_budget=available, saving_sats=sats,
        magnitude_valuation=valuation, valuation_issue=issue,
    )
