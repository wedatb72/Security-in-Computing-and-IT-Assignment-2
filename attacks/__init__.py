"""Attack scripts for the five threats analysed in the project."""

from .cmdi import CommandInjection
from .sqli import SQLInjection
from .stuffing import CredentialStuffing
from .tampering import InsiderTampering
from .xss import StoredXSS

# Order follows the numbering used in the report (attacks 1 to 5).
ALL_ATTACKS = [SQLInjection(), StoredXSS(), CommandInjection(), CredentialStuffing(), InsiderTampering()]

__all__ = ["ALL_ATTACKS"]
