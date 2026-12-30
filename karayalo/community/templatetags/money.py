from django import template

from karayalo.community.money import format_money

register = template.Library()


@register.filter
def money(minor, currency):
    return format_money(minor, currency)
