import unittest
from decimal import Decimal

from tools.personal_economy_lab import repair_example
from xblago.domain.collective_calculator import AccountingError, OfflineRateProvider, Quote, ValueEngine
from xblago.domain.personal_economy import SourcedAmount, estimate_case


def rub(ref, amount):
    return SourcedAmount(ref, amount, "RUB")


def case(**changes):
    inputs = dict(currency="RUB", alternative=rub("quote", "3000"),
                  expense_lines=(rub("part", "400"), rub("tokens", "20")),
                  income_lines=(), dedicated_budget_before=None, work_minutes=40,
                  effective_at=1000, now=1000)
    return estimate_case(**(inputs | changes))


class PersonalEconomyTests(unittest.TestCase):
    def test_repair_keeps_saving_cash_and_time_separate(self):
        result = repair_example("3000")
        self.assertEqual((result.income, result.expenses, result.cash_change), (0, 420, -420))
        self.assertEqual((result.estimated_saving, result.saving_available_from_budget), (2580, 2580))
        self.assertEqual((result.work_minutes, result.saving_sats), (40, 25800))
        self.assertEqual([line.ref for line in result.expense_lines], ["part-receipt", "model-usage-bill"])
        valuation = result.magnitude_valuation
        self.assertEqual((valuation.currency, valuation.original_price), ("RUB", "2580"))
        self.assertEqual(valuation.effective_at, result.effective_at)
        self.assertEqual(len(valuation.quotes), 2)
        self.assertIsNone(result.valuation_issue)
        self.assertEqual(result, repair_example("3000"))

    def test_budget_is_independent_and_attributable_saving_is_capped(self):
        for budget, expected in [(None, None), ("0", 0), ("250", 0), ("1000", 580), ("5000", 2580)]:
            with self.subTest(budget=budget):
                result = repair_example(budget)
                self.assertEqual(result.estimated_saving, 2580)
                self.assertEqual(result.saving_available_from_budget, expected)

    def test_income_changes_cash_but_not_saving(self):
        result = case(income_lines=(rub("income", "150.05"),))
        self.assertEqual(result.cash_change, Decimal("-269.95"))
        self.assertEqual(result.estimated_saving, 2580)
        unknown = case(income_lines=None)
        self.assertIsNone(unknown.cash_change)
        self.assertEqual(unknown.estimated_saving, 2580)

    def test_unknown_alternative_leaves_actual_spending_visible(self):
        for alternative in (None, rub("quote", None)):
            with self.subTest(alternative=alternative):
                result = case(alternative=alternative)
                self.assertEqual(result.expenses, 420)
                self.assertIsNone(result.estimated_saving)
                self.assertIsNone(result.saving_available_from_budget)
                self.assertIsNone(result.saving_sats)
                self.assertEqual(result.valuation_issue, "INCOMPLETE_COMPARISON")

    def test_unpriced_or_unreported_expenses_are_distinct_from_confirmed_zero(self):
        for lines in (None, (rub("part", "400"), rub("tokens", None))):
            with self.subTest(lines=lines):
                result = case(expense_lines=lines)
                self.assertEqual(result.expense_lines, lines)
                self.assertIsNone(result.expenses)
                self.assertIsNone(result.estimated_saving)
                self.assertIsNone(result.cash_change)
        self.assertEqual(case(expense_lines=()).estimated_saving, 3000)

    def test_identical_replays_count_once_and_conflicts_are_reported(self):
        result = case(expense_lines=(rub("part", "400"), rub("part", "400.00")))
        self.assertEqual(result.expenses, 400)
        self.assertEqual(len(result.expense_lines), 1)
        with self.assertRaises(AccountingError):
            case(expense_lines=(rub("part", "400"), rub("part", "401")))
        with self.assertRaises(AccountingError):
            case(income_lines=(rub("part", "400"),))

    def test_overrun_keeps_its_sign_in_sats_and_frees_no_budget(self):
        quotes = [Quote("RUB", "10000000", 1000, source, source) for source in ("a", "b")]
        engine = ValueEngine(OfflineRateProvider(quotes), {"a": "a", "b": "b"})
        result = case(alternative=rub("quote", "300"), dedicated_budget_before=rub("budget", "1000"),
                      rate_engine=engine)
        self.assertEqual((result.estimated_saving, result.saving_sats), (-120, -1200))
        self.assertEqual(result.saving_available_from_budget, 0)
        self.assertEqual(result.magnitude_valuation.original_price, "120")

    def test_stale_or_missing_quotes_preserve_the_original_local_result(self):
        quotes = [Quote("RUB", "10000000", 1, source, source) for source in ("a", "b")]
        stale = ValueEngine(OfflineRateProvider(quotes), {"a": "a", "b": "b"})
        for engine in (None, stale):
            with self.subTest(engine=engine):
                result = case(rate_engine=engine)
                self.assertEqual(result.estimated_saving, 2580)
                self.assertIsNone(result.saving_sats)
                self.assertIsNone(result.magnitude_valuation)
                self.assertTrue(result.valuation_issue)

    def test_invalid_facts_do_not_become_estimates(self):
        for changes in ({"expense_lines": (SourcedAmount("part", "4", "USD"),)},
                        {"alternative": rub("", "3000")}, {"alternative": rub("quote", 3.5)},
                        {"alternative": rub("quote", "3.001")}, {"work_minutes": -1},
                        {"now": 999}, {"currency": "XXX"}):
            with self.subTest(changes=changes), self.assertRaises(AccountingError):
                case(**changes)
