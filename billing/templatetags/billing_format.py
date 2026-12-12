from django import template

register = template.Library()


@register.filter(name="fcfa")
def format_fcfa(value):
    try:
        amount = int(value)
    except (TypeError, ValueError):
        return "—"
    formatted = f"{amount:,}".replace(",", "\N{NO-BREAK SPACE}")
    return f"{formatted} FCFA"
