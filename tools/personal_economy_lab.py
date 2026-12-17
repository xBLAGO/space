"""Reproduce the personal calculator example using synthetic, offline inputs."""
import argparse
from dataclasses import asdict
import json

from xblago.domain.collective_calculator import AccountingError, OfflineRateProvider, Quote, ValueEngine
from xblago.domain.personal_economy import SourcedAmount, estimate_case


def repair_example(budget_rub=None):
    at = 1_800_000_000
    pins = {"synthetic-a": "fixture-a-v1", "synthetic-b": "fixture-b-v1"}
    rates = OfflineRateProvider(
        Quote("RUB", "10000000", at, name, pin) for name, pin in pins.items()
    )
    budget = None if budget_rub is None else SourcedAmount("case-budget", budget_rub, "RUB")
    return estimate_case(
        currency="RUB",
        alternative=SourcedAmount("comparable-repair-quote", "3000", "RUB"),
        income_lines=(),
        expense_lines=(SourcedAmount("part-receipt", "400", "RUB"),
                       SourcedAmount("model-usage-bill", "20", "RUB")),
        dedicated_budget_before=budget, work_minutes=40,
        effective_at=at, now=at, rate_engine=ValueEngine(rates, pins),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--synthetic", required=True, action="store_true",
                        help="run the isolated example with fictional inputs")
    parser.add_argument("--budget-rub", help="fictional amount set aside before this repair")
    parser.add_argument("--json", action="store_true", help="include sources and valuation evidence")
    args = parser.parse_args()
    try:
        result = repair_example(args.budget_rub)
    except AccountingError as error:
        parser.error(str(error))
    if args.json:
        print(json.dumps({"synthetic": True, "case": asdict(result)}, ensure_ascii=False,
                         indent=2, default=str))
        return
    print("Учебный пример · самостоятельный ремонт · условный курс BTC")
    print(f"Цена сопоставимого ремонта у мастера — {result.alternative.amount} ₽")
    print(f"Личный труд — {result.work_minutes} мин.")
    print(f"Доходы — {result.income} ₽. Расходы — {result.expenses} ₽.")
    print(f"Изменение денег — {result.cash_change} ₽.")
    print(f"Расчётная экономия — {result.estimated_saving} ₽ ({result.saving_sats} сатоши).")
    available = result.saving_available_from_budget
    if available is None:
        print("Сколько из экономии доступно для другой цели — неизвестно. Бюджет не указан.")
    else:
        print(f"Из экономии доступно для другой цели в рамках бюджета дела — {available} ₽.")


if __name__ == "__main__":
    main()
