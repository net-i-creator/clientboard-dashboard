def format_money(value: int | None) -> str:
    amount = int(value or 0)
    return f"{amount:,}".replace(",", " ") + " ₽"


def format_compact_money(value: int | None) -> str:
    amount = int(value or 0)
    if amount >= 1_000_000:
        formatted = f"{amount / 1_000_000:.1f}".replace(".", ",")
        return f"{formatted} млн ₽"
    if amount >= 100_000:
        return f"{round(amount / 1_000)} тыс. ₽"
    return format_money(amount)
